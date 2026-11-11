#!/usr/bin/env python
"""Import and inspect DWARF data."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from objutils.dwarf.constants import Tag
from objutils.dwarf.traverser import AttributeParser
from objutils.elf import import_dwarf_to_db, model


def _parse_offset(text: str) -> int:
    try:
        return int(text, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid offset '{text}'") from exc


def _attr_value(die: Any, name: str) -> Any:
    attrs = getattr(die, "attributes_map", {}) or {}
    attr = attrs.get(name)
    return None if attr is None else getattr(attr, "raw_value", None)


def _print_cus(cus: Iterable[Any], *, quiet: bool) -> None:
    if quiet:
        return
    print("Compilation Units:")
    print("-------------------")
    for idx, cu in enumerate(cus, 1):
        name = _attr_value(cu, "name") or ""
        low_pc = _attr_value(cu, "low_pc")
        high_pc = _attr_value(cu, "high_pc")
        low_pc_str = f"0x{int(low_pc):08x}" if low_pc is not None else "-"
        high_pc_str = f"0x{int(high_pc):08x}" if high_pc is not None else "-"
        print(f"[{idx:03d}] off=0x{int(cu.offset):08x} name={name} range={low_pc_str}..{high_pc_str}")


def _print_summary(session, *, quiet: bool) -> None:
    if quiet:
        return
    die_count = session.query(model.DebugInformationEntry).count()
    attr_count = session.query(model.DIEAttribute).count()
    print(f"DIEs: {die_count:,}")
    print(f"Attributes: {attr_count:,}")


def _inspect_database(
    db_path: Path,
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    *,
    list_cus_by_default: bool = False,
    offset_fallback: bool = False,
    validate_extension: bool = True,
) -> int:
    if validate_extension and db_path.suffix.lower() != model.DB_EXTENSION:
        parser.error(f"Expected a '{model.DB_EXTENSION}' database; got '{db_path}'")
    if not db_path.exists():
        parser.error(f"Database not found: {db_path}")

    if list_cus_by_default and not (args.list_cus or args.summary or args.walk_attrs):
        args.list_cus = True
    if not (args.list_cus or args.summary or args.walk_attrs):
        return 0

    try:
        db = model.Model(str(db_path))
    except (OSError, SQLAlchemyError, ValueError) as exc:
        if not args.quiet:
            print(f"Failed to open database '{db_path}': {exc}")
        return 4

    try:
        session = db.session
        if args.summary:
            _print_summary(session, quiet=args.quiet)

        if args.list_cus or args.walk_attrs:
            die_model = model.DebugInformationEntry
            raw_cus = (
                session.query(die_model)
                .filter(die_model.tag == Tag.compile_unit)
                .order_by(die_model.offset, die_model.cu_start)
                .all()
            )
            seen = set()
            cus = []
            for cu in raw_cus:
                key = (cu.offset, cu.cu_start)
                if key not in seen:
                    seen.add(key)
                    cus.append(cu)

            if args.list_cus:
                _print_cus(cus, quiet=args.quiet)

            if args.walk_attrs:
                attribute_parser = AttributeParser(session)
                start_die = None
                if args.offset is not None:
                    start_die = session.query(die_model).filter(die_model.offset == args.offset).first()
                    if start_die is None:
                        message = f"No DIE found at offset 0x{args.offset:08x}"
                        if offset_fallback:
                            message += "; falling back to first entry."
                        else:
                            message += "."
                        if not args.quiet:
                            print(message)
                        if not offset_fallback:
                            return 5

                if start_die is not None:
                    attribute_parser.traverse_tree(start_die)
                elif offset_fallback:
                    start_die = session.query(die_model).first()
                    if start_die is None:
                        if not args.quiet:
                            print("No DebugInformationEntry available in the database to traverse.")
                        return 5
                    attribute_parser.traverse_tree(start_die)
                else:
                    if not cus:
                        if not args.quiet:
                            print("No DebugInformationEntry available in the database to traverse.")
                        return 5
                    for cu in cus:
                        attribute_parser.traverse_tree(cu)
    except (OSError, SQLAlchemyError, RuntimeError, ValueError) as exc:
        if not args.quiet:
            print(f"Database inspection failed: {exc}")
        return 5
    finally:
        try:
            db.close()
        except SQLAlchemyError:
            pass

    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Import and inspect DWARF data.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser("import", help="Import DWARF sections from an ELF file.")
    import_parser.add_argument("elf", help="Path to ELF file with DWARF sections")
    import_parser.add_argument(
        "--out-db",
        "--out",
        "-o",
        dest="out_db",
        help="Output .prgdb path (defaults to <elf>.prgdb)",
    )
    import_parser.add_argument("--force", "-f", action="store_true", help="Overwrite existing database")
    import_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress non-error output")
    import_parser.add_argument("--verbose", "-v", action="store_true", help="Verbose DWARF processing output")
    import_parser.add_argument("--skip-lines", "--no-lines", action="store_true", help="Skip .debug_line processing")
    import_parser.add_argument("--skip-pubnames", "--no-pubnames", action="store_true", help="Skip .debug_pubnames processing")
    import_parser.add_argument("--skip-aranges", "--no-aranges", action="store_true", help="Skip .debug_aranges processing")
    import_parser.add_argument("--mac", dest="run_mac", action="store_true", help="Process .debug_macro")
    import_parser.add_argument("--skip-mac", dest="run_mac", action="store_false", help="Skip .debug_macro processing")
    import_parser.set_defaults(run_mac=False)
    import_parser.add_argument("--list-cus", action="store_true", help="List compile units after import")
    import_parser.add_argument("--summary", action="store_true", help="Print DIE/attribute counts after import")
    import_parser.add_argument("--walk-attrs", action="store_true", help="Traverse DIE attributes after import")
    import_parser.add_argument(
        "--offset",
        type=_parse_offset,
        help="Absolute DIE offset (decimal or 0x-prefixed hex) used for --walk-attrs.",
    )

    info_parser = subparsers.add_parser("info", help="Inspect a .prgdb database.")
    info_parser.add_argument("db", help="Path to .prgdb database")
    info_parser.add_argument("--quiet", "-q", action="store_true", help="Suppress non-error output")
    info_parser.add_argument("--list-cus", action="store_true", help="List compile units")
    info_parser.add_argument("--summary", action="store_true", help="Print DIE/attribute counts")
    info_parser.add_argument("--walk-attrs", action="store_true", help="Traverse DIE attributes")
    info_parser.add_argument(
        "--offset",
        type=_parse_offset,
        help="Absolute DIE offset (decimal or 0x-prefixed hex) used for --walk-attrs.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "import":
        rc = import_dwarf_to_db(
            args.elf,
            args.out_db,
            quiet=args.quiet,
            verbose=args.verbose,
            run_lines=not args.skip_lines,
            run_pubnames=not args.skip_pubnames,
            run_aranges=not args.skip_aranges,
            run_mac=args.run_mac,
            force=args.force,
        )
        if rc != 0:
            return rc
        if not (args.list_cus or args.summary or args.walk_attrs):
            return 0
        db_path = Path(args.out_db) if args.out_db else Path(args.elf).with_suffix(model.DB_EXTENSION)
        return _inspect_database(db_path, args, parser, offset_fallback=True, validate_extension=False)

    return _inspect_database(Path(args.db), args, parser, list_cus_by_default=True)


if __name__ == "__main__":
    raise SystemExit(main())
