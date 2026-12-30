"""One user session."""
import hashlib


class Session:
    def __init__(self, number, user):
        self.number = number
        self.user = user
        self.closed = False
        self.close_reason = None
        self.data = {}

    def token(self):
        return hashlib.sha256(f"{self.number}:{self.user}".encode()).hexdigest()

    def remember(self, key, value):
        self.data[key] = value

    def summary(self):
        """Stored values in key order, for the access log."""
        return ",".join([f"{key}={self.data[key]}" for key in sorted(self.data)])
