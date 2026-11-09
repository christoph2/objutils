# Copilot Instructions

## Project overview

`objutils` is a Python library for reading, writing, converting, and inspecting embedded-system binary formats. It supports Python 3.10+ and uses a shared in-memory representation so format implementations can interoperate.

## Build, test, and lint

Install the project and its development tools from the repository root:

```sh
python -m pip install -e ".[dev]"
```

The PEP 517 build uses `scikit-build-core`, CMake, and pybind11 to build the `hexfiles_ext` C++ extension. To build a source distribution, as CI does:

```sh
python -m pip install build
python -m build --sdist
```

Run tests with pytest; the configured test path is `objutils/tests`, and pytest writes `result.xml`:

```sh
python -m pytest
python -m pytest objutils/tests/test_image.py
python -m pytest objutils/tests/test_image.py::test_image_contains_range
```

Formatting, linting, and security checks:

```sh
python -m black objutils
ruff check objutils
bandit -c bandit.yml -r objutils/
pre-commit run --all-files
```

Black and Ruff use a 132-character line length. Ruff's import-order rule is disabled in `pyproject.toml`.

## Architecture

- `Section` (`objutils/section.py`) models one contiguous address range and its mutable bytes. It owns low-level byte, typed-value, array, and string access.
- `Image` (`objutils/image.py`) groups sections and metadata. All format readers produce an `Image`, and writers consume one, making it the common path for format conversion. By default, consecutive sections are joined; use `join=False` when section boundaries must be preserved.
- Hex-format codecs implement the reader/writer interfaces in `objutils/hexfile.py`. `objutils/registry.py` maps format names to those codecs, and `objutils/__init__.py` imports and registers them and exposes `load`, `loads`, `dump`, and `dumps`.
- ELF, PE/COFF, and DWARF handling lives in `objutils/elf/`, `objutils/pecoff/`, and `objutils/dwarf/`. ELF parsing and DWARF queries use SQLite-backed models; `ElfParser` persists a `.prgdb` cache by default and accepts `in_memory=True` to avoid creating one. Close parsers to release database and memory-mapped file handles.
- The native `hexfiles_ext` module accelerates selected operations. `Section` retains a pure-Python `difflib` fallback for sequence matching when the extension is unavailable.

## Repository-specific conventions

- For a new hex-file codec, implement the reader and writer using the shared interfaces in `hexfile.py`, then register the format in `objutils/__init__.py`. Keep file-format parsing and checksums in the codec rather than in `Image`.
- Preserve the image/section model across formats: sections may be non-contiguous, and format-specific metadata belongs in `Image.meta`.
- Numeric access uses the type names defined in `Section.FORMATS`: `uint8`, `int8`, `uint16`, `int16`, `uint32`, `int32`, `uint64`, `int64`, `float32`, and `float64`. Specify `_be` or `_le` for multibyte values; 8-bit types need no endian suffix.
- `AddressSpace` is defined in `image.py` and provides `AS_16`, `AS_24`, `AS_32`, and `AS_64`. Historical hex formats are 16-bit only.
- Public `dumps`-style APIs return a `bytearray`; preserve its mutability when changing serialization code.
- Keep the 132-character line limit and use the project's configured Black and Ruff checks. Console entry points are declared in `[project.scripts]` in `pyproject.toml`.

## Documentation and contributor guidance

The user-facing overview, format examples, and supported Python versions are in `docs/README.rst`; detailed documentation is in `docs/`. Project dependencies, test/lint settings, and CLI entry points are configured in `pyproject.toml`. The CI workflow builds wheels and an sdist; it does not run pytest.

For version updates, the project uses `bumpver` and keeps the version synchronized in `pyproject.toml`, `objutils/__init__.py`, and `objutils/version.py`.
