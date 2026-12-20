import sys

import pytest

from objutils.memory import byteswap, deinterleave, interleave
from objutils.scripts.oj_rom import deinterleave_main, interleave_main


@pytest.mark.parametrize(
    ("data", "lanes", "stride", "expected"),
    [
        (bytes(range(8)), 2, 1, (b"\x00\x02\x04\x06", b"\x01\x03\x05\x07")),
        (bytes(range(8)), 2, 2, (b"\x00\x01\x04\x05", b"\x02\x03\x06\x07")),
        (bytes(range(16)), 4, 2, (b"\x00\x01\x08\x09", b"\x02\x03\x0a\x0b", b"\x04\x05\x0c\x0d", b"\x06\x07\x0e\x0f")),
        (b"", 2, 3, (b"", b"")),
        (b"abc", 1, 1, (b"abc",)),
    ],
)
def test_interleave_roundtrip(data, lanes, stride, expected):
    assert deinterleave(data, lanes, stride) == expected
    assert interleave(*expected, stride=stride) == data


def test_buffer_inputs_and_explicit_lane_order():
    assert interleave(bytearray(b"\x34\x78"), memoryview(b"\x12\x56")) == b"\x34\x12\x78\x56"
    assert deinterleave(bytearray(b"abcd")) == (b"ac", b"bd")


@pytest.mark.parametrize(
    ("function", "args", "kwargs"),
    [
        (interleave, (), {}),
        (interleave, (b"a", b"bc"), {}),
        (interleave, (b"a", b"b"), {"stride": 2}),
        (interleave, (b"",), {"stride": 0}),
        (deinterleave, (b"a",), {}),
        (deinterleave, (b"abcd",), {"lanes": 2, "stride": 3}),
        (deinterleave, (b"",), {"lanes": 0}),
        (deinterleave, (b"",), {"stride": -1}),
        (byteswap, (b"abc",), {"word_size": 2}),
        (byteswap, (b"",), {"word_size": 0}),
    ],
)
def test_reject_invalid_layouts(function, args, kwargs):
    with pytest.raises(ValueError):
        function(*args, **kwargs)


def test_byteswap_words():
    assert byteswap(b"\x00\x01\x02\x03") == b"\x01\x00\x03\x02"
    assert byteswap(memoryview(b"\x00\x01\x02\x03"), 4) == b"\x03\x02\x01\x00"
    assert byteswap(b"abc", 1) == b"abc"
    assert byteswap(b"", 4) == b""


def test_cli_roundtrip(tmp_path, monkeypatch):
    lane0, lane1 = tmp_path / "a.bin", tmp_path / "b.bin"
    combined, out0, out1 = (tmp_path / name for name in ("combined.bin", "out0.bin", "out1.bin"))
    lane0.write_bytes(b"\x00\x01\x04\x05")
    lane1.write_bytes(b"\x02\x03\x06\x07")
    monkeypatch.setattr(
        sys,
        "argv",
        ["oj-rom-interleave", "--lane", str(lane0), "--lane", str(lane1), "--output", str(combined), "--stride", "2", "--verify"],
    )
    interleave_main()
    assert combined.read_bytes() == bytes(range(8))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "oj-rom-deinterleave",
            "--input",
            str(combined),
            "--lanes",
            "2",
            "--output",
            str(out0),
            str(out1),
            "--stride",
            "2",
            "--verify",
        ],
    )
    deinterleave_main()
    assert (out0.read_bytes(), out1.read_bytes()) == (lane0.read_bytes(), lane1.read_bytes())


def test_cli_rejects_bad_layout_before_writing(tmp_path, monkeypatch):
    lane0, lane1, output = (tmp_path / name for name in ("a.bin", "b.bin", "out.bin"))
    lane0.write_bytes(b"a")
    lane1.write_bytes(b"bc")
    monkeypatch.setattr(sys, "argv", ["oj-rom-interleave", "--lane", str(lane0), "--lane", str(lane1), "--output", str(output)])
    with pytest.raises(SystemExit) as exc:
        interleave_main()
    assert exc.value.code != 0
    assert not output.exists()


def test_cli_rejects_duplicate_or_input_output_paths(tmp_path, monkeypatch):
    source = tmp_path / "input.bin"
    source.write_bytes(b"abcd")
    monkeypatch.setattr(sys, "argv", ["oj-rom-deinterleave", "--input", str(source), "--output", str(source), str(tmp_path / "b")])
    with pytest.raises(SystemExit):
        deinterleave_main()
    monkeypatch.setattr(
        sys, "argv", ["oj-rom-deinterleave", "--input", str(source), "--output", str(tmp_path / "b"), str(tmp_path / "b")]
    )
    with pytest.raises(SystemExit):
        deinterleave_main()
    assert source.read_bytes() == b"abcd"
