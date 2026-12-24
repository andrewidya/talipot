from sqlalchemy import CheckConstraint, UniqueConstraint

from talipot.models.api_key import ApiKey


def test_api_key_model_has_security_constraints_and_indexes() -> None:
    constraints = {
        constraint.name
        for constraint in ApiKey.__table__.constraints
        if isinstance(constraint, (CheckConstraint, UniqueConstraint))
    }
    assert constraints == {
        "ck_api_keys_name",
        "ck_api_keys_prefix",
        "ck_api_keys_scopes",
        "ck_api_keys_acl_roles",
        "uq_api_keys_prefix",
    }
    assert {index.name for index in ApiKey.__table__.indexes} == {
        "ix_api_keys_tenant_created",
        "ix_api_keys_tenant_active",
        "ix_api_keys_prefix",
    }
    assert ApiKey.__table__.c.secret_hash.type.length == 256
    assert not ApiKey.__table__.c.secret_hash.nullable
    assert not ApiKey.__table__.c.tenant_id.nullable


def test_api_key_model_has_no_plaintext_secret_column() -> None:
    assert "secret" not in ApiKey.__table__.columns
