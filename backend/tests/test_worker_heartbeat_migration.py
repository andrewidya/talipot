from pathlib import Path

from sqlalchemy import inspect


def test_worker_heartbeat_migration_declares_expected_table() -> None:
    migration = (
        Path(__file__).parents[1]
        / "alembic/versions/20261225_1200_e9f0a1b2c3d4_phase6_admin_console.py"
    )
    source = migration.read_text()

    assert 'op.create_table(\n        "worker_heartbeats"' in source
    assert 'sa.UniqueConstraint("worker_id"' in source
    assert 'name="ck_worker_heartbeats_status"' in source
    assert 'name="ck_worker_heartbeats_capacity"' in source
    assert '"ix_worker_heartbeats_last_heartbeat_at"' in source


def test_worker_heartbeat_migration_round_trip(db_session) -> None:
    inspector = inspect(db_session.bind)

    assert "worker_heartbeats" in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("worker_heartbeats")}
    assert columns == {
        "id",
        "worker_id",
        "started_at",
        "last_heartbeat_at",
        "stopped_at",
        "capacity",
        "status",
        "role",
        "restart_count",
        "last_failure_code",
        "last_failure_at",
    }
    assert {index["name"] for index in inspector.get_indexes("worker_heartbeats")} >= {
        "ix_worker_heartbeats_status",
        "ix_worker_heartbeats_last_heartbeat_at",
    }
