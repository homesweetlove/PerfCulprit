"""Event queue ordered by time, ties in insertion order."""
import heapq


class EventQueue:
    def __init__(self):
        self._events = []
        self._sequence = 0

    def __len__(self):
        return len(self._events)

    def __repr__(self):
        return f"EventQueue({self._events[:5]}, {len(self)} pending)"

    def push(self, time, kind, payload):
        self._sequence += 1
        self._events.append((time, self._sequence, kind, payload))
        self._events.sort()  # a sorted list is a valid heap, so pop() is unaffected

    def pop(self):
        time, _, kind, payload = heapq.heappop(self._events)
        return time, kind, payload
