"""Encode values into bytes."""
import struct

from codec import limits


def encode_value(value, depth=0):
    if depth > limits.MAX_DEPTH:
        raise ValueError(f"value is nested deeper than {limits.MAX_DEPTH} levels")
    if isinstance(value, bool):
        return b"b\x01" if value else b"b\x00"
    if isinstance(value, int):
        return b"i" + struct.pack(">q", value)
    if isinstance(value, str):
        data = value.encode("utf-8")
        return b"s" + struct.pack(">H", len(data)) + data
    if isinstance(value, list):
        return b"l" + struct.pack(">H", len(value)) + b"".join([encode_value(v, depth + 1) for v in value])
    if isinstance(value, dict):
        parts = [b"d", struct.pack(">H", len(value))]
        for key in value:
            parts.append(encode_value(key, depth + 1))
            parts.append(encode_value(value[key], depth + 1))
        return b"".join(parts)
    raise TypeError(f"cannot encode {type(value).__name__}")


def frame(value):
    """Encode a value and put its length in front."""
    body = encode_value(value)
    return struct.pack(">I", len(body)) + body
