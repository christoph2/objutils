"""Interleave or split raw binary ROM images."""

import argparse
from pathlib import Path

from objutils.memory import deinterleave, interleave


def _check_paths(parser: argparse.ArgumentParser, inputs: list[Path], outputs: list[Path]) -> None:
    def identity(path: Path) -> Path | tuple[int, int]:
        resolved = path.resolve()
        try:
            metadata = resolved.stat()
        except FileNotFoundError:
            return resolved
        return metadata.st_dev, metadata.st_ino

    try:
        input_paths = {identity(path) for path in inputs}
        output_paths = [identity(path) for path in outputs]
    except OSError as exc:
        parser.error(str(exc))
    if len(set(output_paths)) != len(output_paths):
        parser.error("output paths must be distinct")
    if input_paths.intersection(output_paths):
        parser.error("output paths must differ from input paths")


def interleave_main() -> None:
    parser = argparse.ArgumentParser(description="Interleave raw binary ROM lanes in the order provided.")
    parser.add_argument("--lane", type=Path, action="append", required=True, help="Input lane; repeat in physical order.")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output binary file.")
    parser.add_argument("--stride", type=int, default=1, help="Bytes per lane per step (default: 1).")
    parser.add_argument("--verify", action="store_true", help="Verify the reverse transformation before writing.")
    args = parser.parse_args()
    _check_paths(parser, args.lane, [args.output])
    try:
        lanes = tuple(path.read_bytes() for path in args.lane)
        data = interleave(*lanes, stride=args.stride)
        if args.verify and deinterleave(data, len(lanes), args.stride) != lanes:
            parser.error("roundtrip verification failed")
        args.output.write_bytes(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


def deinterleave_main() -> None:
    parser = argparse.ArgumentParser(description="Split a raw binary ROM image into ordered lanes.")
    parser.add_argument("--input", type=Path, required=True, help="Input binary file.")
    parser.add_argument("--lanes", type=int, default=2, help="Number of lanes (default: 2).")
    parser.add_argument("-o", "--output", type=Path, nargs="+", required=True, help="Output files in lane order.")
    parser.add_argument("--stride", type=int, default=1, help="Bytes per lane per step (default: 1).")
    parser.add_argument("--verify", action="store_true", help="Verify the reverse transformation before writing.")
    args = parser.parse_args()
    if args.lanes != len(args.output):
        parser.error("the number of output paths must match --lanes")
    _check_paths(parser, [args.input], args.output)
    try:
        data = args.input.read_bytes()
        lanes = deinterleave(data, args.lanes, args.stride)
        if args.verify and interleave(*lanes, stride=args.stride) != data:
            parser.error("roundtrip verification failed")
        for path, lane in zip(args.output, lanes):
            path.write_bytes(lane)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
