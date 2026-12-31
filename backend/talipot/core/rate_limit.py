from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from talipot.models.rate_limit_bucket import RateLimitBucket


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

    def consume(self, keys: list[str]) -> int | None:
        retry_after = self.retry_after(keys)
        if retry_after is not None:
            return retry_after
        self.record_failure(keys)
        return None


class DatabaseRateLimiter:
    """A fixed-window limiter whose state is shared by all app processes."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        attempts: int,
        window_seconds: int,
    ) -> None:
        self.session_factory = session_factory
        self.attempts = attempts
        self.window_seconds = window_seconds

    def consume(self, keys: list[str]) -> int | None:
        with self.session_factory() as db:
            retry_after = self.consume_in_transaction(db, keys)
            if retry_after is not None:
                db.rollback()
                return retry_after
            db.commit()
        return None

    def consume_in_transaction(self, db: Session, keys: list[str]) -> int | None:
        """Charge quota in the caller's transaction without opening a connection."""
        now = datetime.now(UTC)
        self._ensure_buckets(db, keys, now)
        buckets = self._lock_buckets(db, keys)
        retry_after = self._retry_after(buckets, now)
        if retry_after is not None:
            return retry_after
        for bucket in buckets:
            if now - bucket.window_started >= timedelta(seconds=self.window_seconds):
                bucket.window_started = now
                bucket.attempts = 0
            bucket.attempts += 1
            bucket.updated_at = now
        return None

    def _ensure_buckets(self, db: Session, keys: list[str], now: datetime) -> None:
        for key in keys:
            db.execute(
                insert(RateLimitBucket)
                .values(
                    bucket_key=key,
                    window_started=now,
                    attempts=0,
                    updated_at=now,
                )
                .on_conflict_do_nothing(index_elements=[RateLimitBucket.bucket_key])
            )

    def _lock_buckets(self, db: Session, keys: list[str]) -> list[RateLimitBucket]:
        return list(
            db.scalars(
                select(RateLimitBucket)
                .where(RateLimitBucket.bucket_key.in_(keys))
                .with_for_update()
            ).all()
        )

    def _retry_after(self, buckets: list[RateLimitBucket], now: datetime) -> int | None:
        retry_after: int | None = None
        for bucket in buckets:
            if (
                now - bucket.window_started < timedelta(seconds=self.window_seconds)
                and bucket.attempts >= self.attempts
            ):
                wait = max(
                    1,
                    int(
                        self.window_seconds
                        - (now - bucket.window_started).total_seconds()
                    ),
                )
                retry_after = max(retry_after or 0, wait)
        return retry_after
