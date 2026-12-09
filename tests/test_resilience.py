import asyncio
import unittest

from src.domain.errors import ProviderError
from src.providers.resilience import CircuitBreaker, CircuitOpen, guarded_call


async def no_sleep(_):
    return None


class GuardedCallTests(unittest.IsolatedAsyncioTestCase):
    async def test_success_passes_through(self):
        async def ok():
            return 5
        self.assertEqual(await guarded_call("x", ok), 5)

    async def test_transient_error_is_retried_then_succeeds(self):
        attempts = []

        async def flaky():
            attempts.append(1)
            if len(attempts) < 3:
                raise ProviderError("503", transient=True)
            return "ok"

        self.assertEqual(await guarded_call("x", flaky, retries=2, sleep=no_sleep), "ok")
        self.assertEqual(len(attempts), 3)

    async def test_permanent_error_is_not_retried(self):
        attempts = []

        async def bad():
            attempts.append(1)
            raise ProviderError("bad key", transient=False)

        with self.assertRaises(ProviderError):
            await guarded_call("x", bad, retries=3, sleep=no_sleep)
        self.assertEqual(len(attempts), 1)

    async def test_retries_are_bounded(self):
        attempts = []

        async def always():
            attempts.append(1)
            raise ProviderError("down", transient=True)

        with self.assertRaises(ProviderError):
            await guarded_call("x", always, retries=2, sleep=no_sleep)
        self.assertEqual(len(attempts), 3)

    async def test_timeout_becomes_provider_error(self):
        async def slow():
            await asyncio.sleep(1)

        with self.assertRaises(ProviderError) as ctx:
            await guarded_call("slowsvc", slow, timeout=0.05, retries=0)
        self.assertIn("timed out", str(ctx.exception))
        self.assertTrue(ctx.exception.transient)

    async def test_unexpected_exception_is_wrapped(self):
        async def boom():
            raise KeyError("x")

        with self.assertRaises(ProviderError):
            await guarded_call("x", boom, retries=0)

    async def test_circuit_opens_after_repeated_failures_then_recovers(self):
        clock = [0.0]
        breaker = CircuitBreaker(threshold=2, cooldown=10, clock=lambda: clock[0])
        calls = []

        async def bad():
            calls.append(1)
            raise ProviderError("down")

        for _ in range(2):
            with self.assertRaises(ProviderError):
                await guarded_call("x", bad, retries=0, breaker=breaker)

        with self.assertRaises(CircuitOpen):
            await guarded_call("x", bad, retries=0, breaker=breaker)
        self.assertEqual(len(calls), 2)  # the third call never reached the provider

        clock[0] = 11.0  # cooldown over: one trial call is allowed

        async def good():
            return "back"

        self.assertEqual(await guarded_call("x", good, retries=0, breaker=breaker), "back")


if __name__ == "__main__":
    unittest.main()
