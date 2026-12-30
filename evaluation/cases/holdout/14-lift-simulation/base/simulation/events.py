"""Event queue ordered by time, ties in insertion order."""
import heapq


class EventQueue:
    def __init__(self):
        self._events = []
        self._sequence = 0

    def __len__(self):
        return len(self._events)

    def push(self, time, kind, payload):
        self._sequence += 1
        heapq.heappush(self._events, (time, self._sequence, kind, payload))

    def pop(self):
        time, _, kind, payload = heapq.heappop(self._events)
        return time, kind, payload
