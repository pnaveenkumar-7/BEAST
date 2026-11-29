import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Small in-process limiter suitable for a single-user server.

    Replace with a shared store before running multiple application processes.
    """

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, *, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


login_rate_limiter = SlidingWindowRateLimiter()
enrolment_rate_limiter = SlidingWindowRateLimiter()
agent_enrol_rate_limiter = SlidingWindowRateLimiter()


def reset_all_rate_limits() -> None:
    """Clear all in-process rate-limit windows, mainly for isolated tests."""
    login_rate_limiter.reset()
    enrolment_rate_limiter.reset()
    agent_enrol_rate_limiter.reset()
