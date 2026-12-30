"""The background thread."""
import queue
import threading


class Worker:
    def __init__(self):
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self.completed = 0
        self._thread.start()

    def submit(self, batch):
        self._queue.put(batch)

    def _loop(self):
        while True:
            batch = self._queue.get()
            if batch is None:
                return
            batch.run()
            self.completed += 1

    def stop(self):
        self._queue.put(None)
        self._thread.join()
