"""Stable percentage buckets."""
import zlib


def bucket(flag, user_id):
    """Bucket from 0 to 99 that never changes for a user and a flag."""
    return zlib.crc32(f"{flag}/{user_id}".encode("utf-8")) % 100


def in_rollout(flag, user_id, percent):
    if percent >= 100:
        return True
    if percent <= 0:
        return False
    return bucket(flag, user_id) < percent
