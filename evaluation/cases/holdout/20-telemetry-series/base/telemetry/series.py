"""Recordings are little endian doubles without a header."""
import struct
import sys
from array import array

SAMPLE = struct.Struct("<d")


def dump_series(values):
    return b"".join([SAMPLE.pack(value) for value in values])


def load_series(raw):
    """Return the samples of a recording."""
    if len(raw) % SAMPLE.size:
        raise ValueError("incomplete sample")
    values = array("d")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    return values
