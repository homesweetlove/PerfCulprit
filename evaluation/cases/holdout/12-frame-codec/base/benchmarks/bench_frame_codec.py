import io
import random

from codec.decode import read_frames
from codec.encode import frame


def _messages(count):
    rng = random.Random(64)
    return [
        {
            "id": index,
            "ok": rng.random() < 0.8,
            "tags": [rng.choice(["alpha", "beta", "gamma"]) for _ in range(rng.randint(1, 6))],
            "pos": {"x": rng.randrange(5000), "y": rng.randrange(5000)},
            "note": "n" * rng.randrange(200),
        }
        for index in range(count)
    ]


MESSAGES = _messages(220)


def bench_frame_codec():
    data = b"".join([frame(message) for message in MESSAGES])
    decoded = read_frames(io.BytesIO(data), len(MESSAGES))
    return len(data), decoded == MESSAGES
