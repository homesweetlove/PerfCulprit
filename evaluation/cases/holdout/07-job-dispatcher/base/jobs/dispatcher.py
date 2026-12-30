"""Front end that callers use."""
from jobs.batch import Batch
from jobs.worker import Worker

TIMEOUT = 30.0


class Dispatcher:
    def __init__(self):
        self._worker = Worker()

    def _await_batch(self, batch):
        if not batch.done.wait(TIMEOUT):
            raise TimeoutError("batch did not finish")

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
    chunks = []
    start = 0
    while start < len(jobs):
        chunks.append(jobs[start:start + size])
        start += size
    return chunks
