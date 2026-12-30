"""Retry helper."""
from ordersync.transport import TransportError

ATTEMPTS = 3


def with_retry(func, argument):
    for attempt in range(ATTEMPTS):
        try:
            return func(argument)
        except TransportError:
            if attempt == ATTEMPTS - 1:
                raise
