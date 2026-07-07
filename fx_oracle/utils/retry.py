"""Retry helpers built on tenacity."""
from __future__ import annotations

from typing import Any, Callable

from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

import httpx


RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


class RetryableHTTPError(Exception):
    """Raised for HTTP responses that should be retried."""


def is_retryable_exception(exc: BaseException) -> bool:
    """Return ``True`` if the exception looks transient."""
    if isinstance(exc, (RetryableHTTPError, httpx.TimeoutException, httpx.NetworkError,
                        httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS
    return False


def async_retry(max_attempts: int = 3, base_seconds: float = 0.5,
                max_seconds: float = 8.0) -> AsyncRetrying:
    """Return an :class:`AsyncRetrying` iterator with jittered exponential backoff."""
    return AsyncRetrying(
        reraise=True,
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential_jitter(initial=base_seconds, max=max_seconds),
        retry=retry_if_exception_type(
            (RetryableHTTPError, httpx.TimeoutException, httpx.NetworkError,
             httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError)
        ),
    )


async def run_with_retry(fn: Callable[..., Any], *args: Any,
                         max_attempts: int = 3, **kwargs: Any) -> Any:
    """Execute a coroutine with retry semantics."""
    async for attempt in async_retry(max_attempts=max_attempts):
        with attempt:
            return await fn(*args, **kwargs)
    # unreachable
    return None
