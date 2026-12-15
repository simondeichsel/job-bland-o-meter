"""Small retry helper shared by the source and destination clients."""

from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")

WAIT_SECONDS = (1, 2, 4)


def with_retries(
    call: Callable[[], T],
    is_retryable: Callable[[Exception], bool],
    attempts: int = 3,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Run `call`. If it raises a retryable error, wait 1 s, 2 s, ... and try again, up to `attempts` times.

    A non-retryable error is raised at once. After the last attempt the last error is raised.
    `sleep` is a parameter so tests can run without waiting.
    """
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - the caller decides what is retryable
            if attempt == attempts or not is_retryable(exc):
                raise
            sleep(WAIT_SECONDS[min(attempt - 1, len(WAIT_SECONDS) - 1)])
    raise AssertionError("unreachable")
