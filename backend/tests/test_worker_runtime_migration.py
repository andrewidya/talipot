from sqlalchemy import inspect


def test_worker_runtime_schema_is_present(db_session) -> None:
    inspector = inspect(db_session.bind)

    heartbeat_columns = {
        column["name"] for column in inspector.get_columns("worker_heartbeats")
    }
    assert {
        "role",
        "restart_count",
        "last_failure_code",
        "last_failure_at",
    } <= heartbeat_columns

    outbox_columns = {
        column["name"] for column in inspector.get_columns("document_cleanup_outbox")
    }
    assert {
        "id",
        "tenant_id",
        "document_id",
        "storage_key",
        "status",
        "attempts",
        "run_after",
        "lease_token",
        "lease_expires_at",
        "failure_code",
        "failure_message",
        "created_at",
        "updated_at",
        "completed_at",
    } <= outbox_columns

    outbox_constraints = inspector.get_check_constraints("document_cleanup_outbox")
    constraint_names = {constraint["name"] for constraint in outbox_constraints}
    assert {
        "ck_document_cleanup_outbox_status",
        "ck_document_cleanup_outbox_attempts",
    } <= constraint_names

    index_names = {
        index["name"] for index in inspector.get_indexes("document_cleanup_outbox")
    }
    assert {
        "ix_document_cleanup_outbox_tenant_status_run_after",
        "ix_document_cleanup_outbox_status_lease_expires",
        "ix_document_cleanup_outbox_tenant_status_created",
    } <= index_names
