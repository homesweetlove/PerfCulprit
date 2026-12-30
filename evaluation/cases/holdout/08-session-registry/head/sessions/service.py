"""Handle the requests of one visit."""
from sessions.registry import REGISTRY


def cart_total(items):
    """Sum of price times count over all items."""
    return sum([price * count for _, price, count in items])


def page_section(path):
    """First segment of the path, used for the visit statistics."""
    return path.strip("/").partition("/")[0] or "home"


def visit(user, pages, items):
    token = REGISTRY.open(user)
    try:
        session = REGISTRY.get(token)
        for path in pages:
            REGISTRY.get(token).remember("page", page_section(path))
        for name, price, count in items:
            REGISTRY.get(token).remember(name, f"{count}x{price}")
        session.remember("total", cart_total(items))
        return session.summary()
    finally:
        REGISTRY.close(token)
