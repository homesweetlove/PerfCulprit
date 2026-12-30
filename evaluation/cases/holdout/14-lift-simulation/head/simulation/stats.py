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
        """Mean waiting time in seconds, 0.0 without any calls."""
        return self.total / self.count if self.count else 0.0

    def as_dict(self):
        """Plain dictionary for JSON output."""
        return {"count": self.count, "mean": self.mean(), "longest": self.longest}
