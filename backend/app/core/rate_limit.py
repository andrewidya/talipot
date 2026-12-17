from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class LoginRateLimiter:
    def __init__(
        self, attempts: int = 5, window_seconds: int = 900, max_keys: int = 10_000
    ) -> None:
        self.attempts = attempts
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def retry_after(self, keys: list[str]) -> int | None:
        now = monotonic()
        with self._lock:
            for key, failures in list(self._failures.items()):
                self._prune(failures, now)
                if not failures:
                    self._failures.pop(key, None)
            retry_after: int | None = None
            for key in keys:
                failures = self._failures.get(key)
                if failures is None:
                    continue
                self._prune(failures, now)
                if len(failures) >= self.attempts:
                    wait = max(1, int(self.window_seconds - (now - failures[0])))
                    retry_after = max(retry_after or 0, wait)
            return retry_after

    def record_failure(self, keys: list[str]) -> None:
        now = monotonic()
        with self._lock:
            self._prune_all(now)
            for key in keys:
                failures = self._failures[key]
                failures.append(now)
            while len(self._failures) > self.max_keys:
                self._failures.pop(next(iter(self._failures)))

    def clear(self, keys: list[str]) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)

    def _prune_all(self, now: float) -> None:
        for key, failures in list(self._failures.items()):
            self._prune(failures, now)
            if not failures:
                self._failures.pop(key, None)

    def _prune(self, failures: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while failures and failures[0] <= cutoff:
            failures.popleft()
