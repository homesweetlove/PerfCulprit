"""Decode bytes into values."""
import struct

from codec import limits


def decode_value(data, position=0, depth=0):
    """Return (value, next position)."""
    if depth > limits.MAX_DEPTH:
        raise ValueError(f"value is nested deeper than {limits.MAX_DEPTH} levels")
    kind = data[position]
    position += 1
    if kind == 98:
        return data[position] == 1, position + 1
    if kind == 105:
        return struct.unpack_from(">q", data, position)[0], position + 8
    size = struct.unpack_from(">H", data, position)[0]
    position += 2
    if kind == 115:
        return data[position:position + size].decode("utf-8"), position + size
    if kind == 108:
        items = []
        for _ in range(size):
            item, position = decode_value(data, position, depth + 1)
            items.append(item)
        return items, position
    result = {}
    for _ in range(size):
        key, position = decode_value(data, position, depth + 1)
        result[key], position = decode_value(data, position, depth + 1)
    return result, position


def read_exact(stream, size):
    """Read size bytes, also from streams that return less than asked."""
    data = b""
    while len(data) < size:
        chunk = stream.read(min(limits.READ_CHUNK, size - len(data)))
        if not chunk:
            raise EOFError("truncated frame")
        data += chunk
    return data


def read_frames(stream, count):
    frames = []
    for _ in range(count):
        size = struct.unpack(">I", read_exact(stream, 4))[0]
        frames.append(decode_value(read_exact(stream, size))[0])
    return frames
