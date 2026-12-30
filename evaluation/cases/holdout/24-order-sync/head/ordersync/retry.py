"""Retry helper."""
import logging
import time

from ordersync.transport import TransportError

ATTEMPTS = 6
FIRST_DELAY = 0.25

log = logging.getLogger(__name__)


def with_retry(func, argument):
    """Call func(argument), double the pause after every transport error."""
    for attempt in range(ATTEMPTS):
        try:
            return func(argument)
        except TransportError as error:
            log.warning("attempt %d of %d failed: %s", attempt + 1, ATTEMPTS, error)
            if attempt == ATTEMPTS - 1:
                raise
            time.sleep(FIRST_DELAY * 2 ** attempt)
