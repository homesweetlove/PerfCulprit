import itertools
import tempfile
from pathlib import Path

from logs.reader import job

PATH = Path(tempfile.mkdtemp()) / "app.log"
PATH.write_text("".join(f"{'ERROR' if i % 7 == 0 else 'INFO'} message number {i} {'x' * 40}\n" for i in range(12000)))
RUNS = itertools.count()


def bench_job():
    return job(PATH, next(RUNS))
