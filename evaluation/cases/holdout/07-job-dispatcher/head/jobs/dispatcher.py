"""Front end that callers use."""
import time

from jobs.batch import Batch
from jobs.worker import Worker

TIMEOUT = 30.0


class Dispatcher:
    def __init__(self):
        self._worker = Worker()

    def _await_batch(self, batch):
        deadline = time.monotonic() + TIMEOUT
        while not batch.done.is_set():
            if batch.cancelled:
                return
            if time.monotonic() > deadline:
                raise TimeoutError("batch did not finish")
            time.sleep(0.002)

    def run(self, jobs):
        batch = Batch(jobs)
        if batch.size() == 0:
            return []
        self._worker.submit(batch)
        self._await_batch(batch)
        return batch.results

    def close(self):
        self._worker.stop()


def chunked(jobs, size):
    """Split a list of jobs into lists of at most ``size`` jobs."""
    return [jobs[start:start + size] for start in range(0, len(jobs), size)]
