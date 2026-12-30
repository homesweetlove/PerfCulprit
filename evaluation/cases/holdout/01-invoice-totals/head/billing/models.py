"""Plain data objects for invoices."""
from dataclasses import dataclass, field


@dataclass
class LineItem:
    sku: str
    description: str
    quantity: int
    unit_cents: int
    discount_bp: int = 0
    tax_code: str = "standard"


@dataclass
class Invoice:
    number: str
    customer: str
    items: list = field(default_factory=list)

    def add(self, item):
        self.items.append(item)

    def is_empty(self) -> bool:
        """True when no line has been added yet."""
        return not self.items

    def line_count(self) -> int:
        """Number of lines on the invoice."""
        return len(self.items)
