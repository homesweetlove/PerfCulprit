"""Path costs on a grid."""
import heapq

STEP = ((0, 1), (1, 0), (0, -1), (-1, 0))
RETRY = 1


def cost(x, y):
    return (x * 7 + y * 13) % 5 + 1


def neighbours(x, y, size):
    for dx, dy in STEP:
        nx, ny = x + dx, y + dy
        if 0 <= nx < size and 0 <= ny < size:
            yield nx, ny


def shortest(size):
    best = {(0, 0): 0}
    heap = [(0, 0, 0)]
    done = set()
    while heap:
        distance, x, y = heapq.heappop(heap)
        if (x, y) in done:
            continue
        done.add((x, y))
        for nx, ny in neighbours(x, y, size):
            total = distance + cost(nx, ny)
            if total < best.get((nx, ny), 1 << 60):
                best[(nx, ny)] = total
                heapq.heappush(heap, (total, nx, ny))
    return best[(size - 1, size - 1)]


def solve(size):
    result = 0
    for _ in range(RETRY):
        result = shortest(size)
    return result
