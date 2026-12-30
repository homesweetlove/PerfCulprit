"""The table object."""
from functools import lru_cache

from tables.cells import cell_text, pad


class Table:
    def __init__(self, columns):
        self.columns = columns
        self.rows = []

    def add(self, *values):
        if len(values) != len(self.columns):
            raise ValueError(f"expected {len(self.columns)} cells, got {len(values)}")
        self.rows.append([cell_text(value) for value in values])

    @lru_cache(maxsize=None)
    def widths(self):
        """Width of each column, header included."""
        return tuple(
            max(len(title), max([len(row[index]) for row in self.rows], default=0))
            for index, title in enumerate(self.columns)
        )

    def header(self):
        return " | ".join(pad(title, width, False) for title, width in zip(self.columns, self.widths()))

    def body(self):
        widths = self.widths()
        lines = []
        for row in self.rows:
            cells = [pad(text, width, index > 0) for index, (text, width) in enumerate(zip(row, widths))]
            lines.append(" | ".join(cells))
        return lines

    def render(self):
        """The whole table as text, call it after the last add()."""
        header = self.header()
        return "\n".join([header, "-" * len(header)] + self.body())
