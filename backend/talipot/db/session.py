from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from talipot.core.config import Settings, get_settings

settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def cleanup_session_factory(settings: Settings) -> sessionmaker[Session]:
    capacity = settings.cleanup_worker_concurrency
    # Each slot can hold a storage lock while renewing on a second connection.
    # Leave one more connection for the process heartbeat.
    cleanup_engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=capacity + 1,
        max_overflow=capacity,
    )
    return sessionmaker(bind=cleanup_engine, autoflush=False, expire_on_commit=False)


def worker_failure_session_factory(settings: Settings) -> sessionmaker[Session]:
    failure_engine = create_engine(
        settings.database_url,
        pool_size=1,
        max_overflow=0,
        connect_args={"connect_timeout": 2},
    )
    return sessionmaker(bind=failure_engine)


def get_db() -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
