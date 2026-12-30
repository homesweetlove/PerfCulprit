"""SKU helpers."""


def check_digit(digits):
    total = 0
    position = 0
    for digit in digits:
        if position % 2 == 0:
            total += int(digit) * 3
        else:
            total += int(digit)
        position += 1
    return (10 - total % 10) % 10


def make_sku(group, number):
    digits = f"{number:06d}"
    return f"{group}-{digits}-{check_digit(digits)}"
