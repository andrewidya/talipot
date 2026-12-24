from uuid import uuid4

import pytest

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.services.mcp import ingest_text


def test_ingest_text_denies_read_only_keys_before_persistence(db_session) -> None:
    principal = Principal(
        user_id=None,
        tenant_id=uuid4(),
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("read",),
    )
    with pytest.raises(AppError) as error:
        ingest_text(
            db_session,
            principal=principal,
            text="hello",
            collection_id=uuid4(),
            title=None,
            metadata=None,
            acl_roles=["public"],
            idempotency_key=None,
        )
    assert error.value.status_code == 403


def test_ingest_text_rejects_oversized_payload_before_hashing(db_session) -> None:
    principal = Principal(
        user_id=None,
        tenant_id=uuid4(),
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("ingest",),
    )
    with pytest.raises(AppError) as error:
        ingest_text(
            db_session,
            principal=principal,
            text="x" * (25 * 1024 * 1024 + 1),
            collection_id=uuid4(),
            title=None,
            metadata=None,
            acl_roles=["public"],
            idempotency_key=None,
        )
    assert error.value.status_code == 422
