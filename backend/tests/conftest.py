import os
from collections.abc import Generator
from pathlib import Path
from time import monotonic, sleep

import pytest
from alembic.config import Config
from release_fixtures import seed_release_fixtures
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://talipot:talipot_dev@localhost:5433/talipot_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


def _alembic_config() -> Config:
    return Config(str(Path(__file__).parents[1] / "alembic.ini"))


def _reset_schema(engine) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP SCHEMA public CASCADE")
        connection.exec_driver_sql("CREATE SCHEMA public")


def _ensure_database() -> None:
    database_name = TEST_DATABASE_URL.rsplit("/", 1)[-1]
    maintenance_url = TEST_DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
    engine = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": database_name},
            )
            if not exists:
                connection.exec_driver_sql(f'CREATE DATABASE "{database_name}"')
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def test_engine():
    _ensure_database()
    engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    _reset_schema(engine)
    command.upgrade(_alembic_config(), "head")
    yield engine
    command.downgrade(_alembic_config(), "base")
    engine.dispose()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session]:
    command.downgrade(_alembic_config(), "base")
    command.upgrade(_alembic_config(), "head")
    factory = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def wait_for_database_lock(db_session):
    def wait(*, waiter_pid: int, blocker_pid: int) -> None:
        deadline = monotonic() + 5
        while blocker_pid not in db_session.scalar(
            select(func.pg_blocking_pids(waiter_pid))
        ):
            assert monotonic() < deadline, (
                "Expected transaction did not wait for the lock"
            )
            sleep(0.01)

    return wait


@pytest.fixture()
def release_fixtures(db_session):
    return seed_release_fixtures(db_session)
