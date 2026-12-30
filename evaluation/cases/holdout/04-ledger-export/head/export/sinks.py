"""Targets for the encoded text."""
import zlib


class ChecksumSink:
    """Count and checksum the text without storing it."""

    def __init__(self):
        self.size = 0
        self.checksum = 0

    def write(self, text):
        data = text.encode("utf-8")
        self.size += len(data)
        self.checksum = zlib.crc32(data, self.checksum)

    def result(self):
        """Return (bytes written, crc32)."""
        return self.size, self.checksum

    def reset(self):
        """Forget everything written so far."""
        self.size = 0
        self.checksum = 0
