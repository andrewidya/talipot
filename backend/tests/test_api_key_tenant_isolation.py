from uuid import uuid4

import pytest

from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.models.collection import Collection
from talipot.models.tenant import Tenant
from talipot.services.api_keys import require_api_key_scope
from talipot.services.collections import get_collection, list_collections


def _key_principal(tenant_id):
    return Principal(
        user_id=None,
        tenant_id=tenant_id,
        role=None,
        acl_roles=("public",),
        auth_type="api_key",
        api_key_id=uuid4(),
        scopes=("read",),
    )


def test_api_key_collection_reads_are_tenant_scoped(db_session) -> None:
    tenant_a = Tenant(name="Tenant A", slug="tenant-a")
    tenant_b = Tenant(name="Tenant B", slug="tenant-b")
    db_session.add_all([tenant_a, tenant_b])
    db_session.flush()
    collection_a = Collection(tenant_id=tenant_a.id, name="A")
    collection_b = Collection(tenant_id=tenant_b.id, name="B")
    db_session.add_all([collection_a, collection_b])
    db_session.commit()
    principal = _key_principal(tenant_a.id)

    collections, _ = list_collections(db_session, principal=principal)
    assert [collection.id for collection in collections] == [collection_a.id]
    with pytest.raises(AppError) as error:
        get_collection(db_session, principal=principal, collection_id=collection_b.id)
    assert error.value.status_code == 404


def test_read_key_cannot_perform_ingestion_scope_operation() -> None:
    with pytest.raises(AppError) as error:
        require_api_key_scope(_key_principal(uuid4()), "ingest")
    assert error.value.status_code == 403
