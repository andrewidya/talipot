from sqlalchemy import inspect


def test_api_key_migration_creates_expected_table(db_session) -> None:
    inspector = inspect(db_session.bind)
    assert "api_keys" in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("api_keys")}
    assert {
        "id",
        "tenant_id",
        "name",
        "prefix",
        "secret_hash",
        "scopes",
        "acl_roles",
        "expires_at",
        "revoked_at",
        "last_used_at",
        "created_at",
        "updated_at",
    }.issubset(columns)
    assert {index["name"] for index in inspector.get_indexes("api_keys")} >= {
        "ix_api_keys_tenant_created",
        "ix_api_keys_tenant_active",
        "ix_api_keys_prefix",
    }
