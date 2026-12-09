"""
Timeouts, retries and a circuit breaker for provider calls.

Pure asyncio, no third-party packages. ``sleep`` and ``clock`` can be
injected so tests run instantly.
"""

from __future__ import annotations

import asyncio
import random
import time
from typing import Awaitable, Callable, Optional, TypeVar

from src.domain.errors import ProviderError

T = TypeVar("T")


class CircuitOpen(ProviderError):
    def __init__(self, name: str):
        super().__init__(f"{name} is temporarily disabled after repeated failures.")


class CircuitBreaker:
    """Opens after ``threshold`` consecutive failures; retries after ``cooldown`` seconds."""

    def __init__(
        self,
        threshold: int = 3,
        cooldown: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.threshold = threshold
        self.cooldown = cooldown
        self._clock = clock
        self._failures = 0
        self._opened_at: Optional[float] = None

    def allow(self) -> bool:
        if self._opened_at is None:
            return True

        if self._clock() - self._opened_at >= self.cooldown:
            # Half-open: let one call through to test the provider.
            return True

        return False

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1

        if self._failures >= self.threshold:
            self._opened_at = self._clock()


async def guarded_call(
    name: str,
    factory: Callable[[], Awaitable[T]],
    *,
    timeout: float = 10.0,
    retries: int = 2,
    base_delay: float = 0.5,
    breaker: Optional[CircuitBreaker] = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """
    Call ``factory()`` with a timeout, retrying transient failures.

    Only ``ProviderError(transient=True)`` and timeouts are retried. Any
    other exception is wrapped as a non-transient ProviderError so callers
    deal with one error type.
    """

    if breaker is not None and not breaker.allow():
        raise CircuitOpen(name)

    last_error: Optional[ProviderError] = None

    for attempt in range(retries + 1):
        try:
            result = await asyncio.wait_for(factory(), timeout=timeout)

            if breaker is not None:
                breaker.record_success()

            return result

        except asyncio.TimeoutError:
            last_error = ProviderError(
                f"{name} timed out after {timeout:g}s.", transient=True
            )

        except ProviderError as error:
            last_error = error

        except Exception as error:  # noqa: BLE001 - normalised below
            last_error = ProviderError(f"{name} failed: {error}", transient=False)

        if breaker is not None:
            breaker.record_failure()

        if not last_error.transient or attempt == retries:
            break

        await sleep(base_delay * (2 ** attempt) + random.uniform(0, base_delay / 2))

    assert last_error is not None
    raise last_error
