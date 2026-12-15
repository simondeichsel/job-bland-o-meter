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
    recover: Callable[[], T | None] | None = None,
) -> T:
    """Run `call`. If it raises a retryable error, wait 1 s, 2 s, ... and try again, up to `attempts` times.

    A non-retryable error is raised at once. After the last attempt the last error is raised.
    For writes, recover() can confirm success after a lost response. It runs after
    each backoff and once on the last failure. A failed check stops retries.
    `sleep` is a parameter so tests can run without waiting.
    """
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - the caller decides what is retryable
            if not is_retryable(exc):
                raise
            if attempt < attempts:
                sleep(WAIT_SECONDS[min(attempt - 1, len(WAIT_SECONDS) - 1)])
            if recover is not None:
                result = recover()
                if result is not None:
                    return result
            if attempt == attempts:
                raise
    raise AssertionError("unreachable")
