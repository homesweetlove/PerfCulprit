"""One user session."""
import hashlib


class Session:
    def __init__(self, number, user):
        self.number = number
        self.user = user
        self.closed = False
        self.data = {}

    def token(self):
        return hashlib.sha256(f"{self.number}:{self.user}".encode()).hexdigest()

    def remember(self, key, value):
        self.data[key] = value

    def summary(self):
        parts = []
        for key in sorted(self.data):
            parts.append(key + "=" + str(self.data[key]))
        return ",".join(parts)
