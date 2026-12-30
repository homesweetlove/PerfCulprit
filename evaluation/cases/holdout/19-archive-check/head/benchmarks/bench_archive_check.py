import io
import random

from archive.verify import failures, verify
from archive.writer import pack


def _archive():
    rng = random.Random(1)
    members = [(f"photos/{index:03d}.raw", rng.randbytes(rng.randint(20000, 160000))) for index in range(26)]
    data = bytearray(pack(members))
    data[-100] ^= 255
    return bytes(data)


ARCHIVE = _archive()


def setup_archive_check():
    return io.BytesIO(ARCHIVE)


def bench_archive_check(stream):
    result = verify(stream)
    return result, failures(result)
