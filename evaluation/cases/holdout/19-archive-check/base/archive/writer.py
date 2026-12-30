"""Create archives, mostly for tests."""
import struct
import zlib

from archive.settings import MAGIC, NAME_LIMIT


def pack(members):
    parts = [MAGIC]
    for name, data in members:
        encoded = name.encode("utf-8")
        if len(encoded) > NAME_LIMIT:
            raise ValueError("name too long")
        parts.append(struct.pack(">BII", len(encoded), len(data), zlib.crc32(data)))
        parts.append(encoded)
        parts.append(data)
    return b"".join(parts)
