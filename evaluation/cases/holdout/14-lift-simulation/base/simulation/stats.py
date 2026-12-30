"""Waiting time statistics."""


class WaitStats:
    def __init__(self):
        self.count = 0
        self.total = 0
        self.longest = 0

    def record(self, seconds):
        self.count += 1
        self.total += seconds
        if seconds > self.longest:
            self.longest = seconds

    def mean(self):
        if self.count == 0:
            return 0.0
        else:
            return self.total / self.count
