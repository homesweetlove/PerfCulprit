"""Block-wise access to a member."""
from archive import settings


def iter_blocks(stream, size):
    """Yield exactly size bytes from the stream in blocks."""
    left = size
    while left > 0:
        block = stream.read(min(left, settings.BLOCK_SIZE))
        if not block:
            raise EOFError("archive is truncated")
        left -= len(block)
        yield block
