"""A batch of jobs with a completion signal."""
import threading


class Batch:
    def __init__(self, jobs):
        self.jobs = list(jobs)
        self.results = []
        self.cancelled = False
        self.done = threading.Event()

    def run(self):
        for func, argument in self.jobs:
            if self.cancelled:
                break
            self.results.append(func(argument))
        self.done.set()

    def cancel(self):
        """Stop after the job that is currently running."""
        self.cancelled = True

    def size(self):
        """Number of jobs, finished or not."""
        return len(self.jobs)
