"""SKU helpers."""
import unicodedata


def canonical_sku(code):
    """Undo full-width letters, odd dashes and stray blanks from spreadsheets."""
    text = unicodedata.normalize("NFKC", code).replace("\u2013", "-")
    return "".join(char for char in text if char.isalnum() or char == "-").upper()


def check_digit(digits):
    """EAN style check digit, the first digit has weight 3."""
    total = sum(int(digit) * (1 if position % 2 else 3) for position, digit in enumerate(digits))
    return (10 - total % 10) % 10


def make_sku(group, number):
    digits = f"{number:06d}"
    return f"{group}-{digits}-{check_digit(digits)}"
