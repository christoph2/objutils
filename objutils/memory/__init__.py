"""Format-independent transformations for contiguous memory data."""

from operator import index

__all__ = ["byteswap", "deinterleave", "interleave"]


def _positive(value: int, name: str) -> int:
    value = index(value)
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


def interleave(*lanes: bytes | bytearray | memoryview, stride: int = 1) -> bytes:
    """Interleave equal-sized lanes in argument order, ``stride`` bytes at a time.

    Every lane must contain a whole number of stride-sized blocks. Lane order
    describes the physical mapping, not the endianness of the stored data.
    """
    stride = _positive(stride, "stride")
    if not lanes:
        raise ValueError("at least one lane is required")
    buffers = tuple(memoryview(lane).tobytes() for lane in lanes)
    size = len(buffers[0])
    if any(len(lane) != size for lane in buffers):
        raise ValueError("lane sizes must match")
    if size % stride:
        raise ValueError("lane size must be divisible by stride")

    result = bytearray(len(buffers) * size)
    step = len(buffers) * stride
    for lane_index, lane in enumerate(buffers):
        for offset in range(min(stride, size)):
            result[lane_index * stride + offset :: step] = lane[offset::stride]
    return bytes(result)


def deinterleave(data: bytes | bytearray | memoryview, lanes: int = 2, stride: int = 1) -> tuple[bytes, ...]:
    """Split contiguous data into ordered lanes of ``stride``-byte blocks."""
    lanes = _positive(lanes, "lanes")
    stride = _positive(stride, "stride")
    data = memoryview(data).tobytes()
    step = lanes * stride
    if len(data) % step:
        raise ValueError("data size must be divisible by lanes * stride")

    size = len(data) // lanes
    result = []
    for lane_index in range(lanes):
        lane = bytearray(size)
        for offset in range(min(stride, size)):
            lane[offset::stride] = data[lane_index * stride + offset :: step]
        result.append(bytes(lane))
    return tuple(result)


def byteswap(data: bytes | bytearray | memoryview, word_size: int = 2) -> bytes:
    """Reverse bytes within each complete word of ``word_size`` bytes."""
    word_size = _positive(word_size, "word_size")
    data = memoryview(data).tobytes()
    if len(data) % word_size:
        raise ValueError("data size must be divisible by word_size")
    result = bytearray(len(data))
    for offset in range(min(word_size, len(data))):
        result[offset::word_size] = data[word_size - offset - 1 :: word_size]
    return bytes(result)
