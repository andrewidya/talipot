from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, select, text

from talipot.models.password_reset import PasswordReset
from talipot.models.tenant import Tenant
from talipot.models.user import User


@pytest.mark.integration
def test_password_recovery_schema_has_provenance_and_open_token_constraints(
    test_engine,
) -> None:
    inspector = inspect(test_engine)

    assert {"member_removals", "password_resets"} <= set(inspector.get_table_names())
    password_constraints = {
        constraint["name"]
        for constraint in inspector.get_check_constraints("password_resets")
    }
    assert {
        "ck_password_resets_issuance_path",
        "ck_password_resets_provenance",
        "ck_password_resets_invitation_provenance",
        "ck_password_resets_target_role",
        "ck_password_resets_issuer_role",
    } <= password_constraints

    index_names = {index["name"] for index in inspector.get_indexes("password_resets")}
    assert {
        "uq_password_resets_open_user",
        "ix_password_resets_tenant_issuer",
        "ix_password_resets_source_invitation",
    } <= index_names

    foreign_keys = {
        (fk["constrained_columns"][0], fk["referred_table"], fk["options"]["ondelete"])
        for fk in inspector.get_foreign_keys("password_resets")
    }
    assert {
        ("user_id", "users", "CASCADE"),
        ("tenant_id", "tenants", "CASCADE"),
        ("issuer_user_id", "users", "CASCADE"),
        ("source_invitation_id", "invitations", "CASCADE"),
    } <= foreign_keys


@pytest.mark.integration
@pytest.mark.parametrize("deleted_parent", ["workspace", "issuer"])
def test_console_reset_is_removed_when_provenance_is_deleted(
    db_session, deleted_parent
) -> None:
    workspace = Tenant(name="Recovery", slug="recovery")
    issuer = User(
        email="issuer@example.com", display_name="Issuer", password_hash="unused"
    )
    target = User(
        email="target@example.com", display_name="Target", password_hash="unused"
    )
    reset = PasswordReset(
        tenant=workspace,
        issuer=issuer,
        user=target,
        token_hash="a" * 64,
        issuance_path="members",
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    db_session.add(reset)
    db_session.commit()
    reset_id, target_id = reset.id, target.id
    assert reset in workspace.password_resets
    assert reset in issuer.issued_password_resets

    db_session.delete(workspace if deleted_parent == "workspace" else issuer)
    db_session.commit()

    assert (
        db_session.scalar(select(PasswordReset.id).where(PasswordReset.id == reset_id))
        is None
    )
    assert db_session.get(User, target_id) is not None


@pytest.mark.integration
def test_password_recovery_migration_round_trip(test_engine) -> None:
    with test_engine.connect() as connection:
        assert (
            connection.scalar(
                text(
                    """
                SELECT count(*)
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('member_removals', 'password_resets')
                """
                )
            )
            == 2
        )
