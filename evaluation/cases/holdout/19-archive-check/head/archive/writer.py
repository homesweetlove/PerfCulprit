"""Create archives, mostly for tests."""
import struct
import zlib

from archive.settings import MAGIC, NAME_LIMIT


def pack(members):
    """Return an archive with the given (name, data) members."""
    parts = [MAGIC]
    for name, data in members:
        encoded = name.encode("utf-8")
        if len(encoded) > NAME_LIMIT:
            raise ValueError(f"name is longer than {NAME_LIMIT} bytes: {name[:40]}...")
        parts.append(struct.pack(">BII", len(encoded), len(data), zlib.crc32(data)))
        parts.append(encoded)
        parts.append(data)
    return b"".join(parts)
