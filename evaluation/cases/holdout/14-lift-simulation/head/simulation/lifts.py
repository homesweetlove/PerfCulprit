"""The simulated building."""
from simulation.events import EventQueue
from simulation.stats import WaitStats

SECONDS_PER_FLOOR = 3
DOOR_SECONDS = 6


def run(calls, lifts):
    """Serve calls given as (time, floor, target)."""
    queue = EventQueue()
    stats = WaitStats()
    free = [(0, number) for number in range(lifts)]
    waiting = []
    for time, floor, target in calls:
        queue.push(time, "call", (time, floor, target))
    while len(queue):
        now, kind, payload = queue.pop()
        if kind == "call":
            waiting.append(payload)
        else:
            free.append(payload)
        if waiting and free:
            called, floor, target = waiting.pop(0)
            position, number = free.pop()
            arrival = now + abs(position - floor) * SECONDS_PER_FLOOR
            stats.record(arrival - called)
            ready = arrival + DOOR_SECONDS + abs(target - floor) * SECONDS_PER_FLOOR
            queue.push(ready, "free", (target, number))
    return stats


def describe(stats):
    """One line summary of a run."""
    return f"served {stats.count}, mean wait {stats.mean():.1f} s, longest {stats.longest} s"
