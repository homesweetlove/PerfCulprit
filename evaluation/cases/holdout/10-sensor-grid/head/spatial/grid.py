"""Uniform grid over points."""


class GridIndex:
    def __init__(self, cell):
        self.cell = cell
        self._cells = {}

    def cell_of(self, x, y):
        return int(x // self.cell), int(y // self.cell)

    def insert(self, name, x, y):
        self._cells.setdefault(self.cell_of(x, y), []).append((name, x, y))

    def candidates(self, x, y, reach=2):
        """Yield the points in the cells around a position."""
        cx, cy = self.cell_of(x, y)
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                yield from self._cells.get((cx + dx, cy + dy), ())

    def occupancy(self):
        """Number of points in the fullest cell."""
        return max(map(len, self._cells.values()), default=0)
