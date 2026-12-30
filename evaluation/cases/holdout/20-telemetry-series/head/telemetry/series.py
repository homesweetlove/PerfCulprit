"""Recordings are little endian doubles without a header."""
import struct

SAMPLE = struct.Struct("<d")


def dump_series(values):
    """Encode samples, the counterpart of load_series."""
    return b"".join([SAMPLE.pack(value) for value in values])


def load_series(raw):
    """Return the samples of a recording."""
    if len(raw) % SAMPLE.size:
        raise ValueError("incomplete sample")
    return list(struct.unpack(f"<{len(raw) // SAMPLE.size}d", raw))
