from uuid import uuid4

from sqlalchemy.dialects import postgresql

from talipot.core.rbac import Principal
from talipot.services.chunks import _chunk_query


def test_chunk_query_contains_tenant_and_acl_predicates_before_fetch() -> None:
    principal = Principal(
        user_id=uuid4(),
        tenant_id=uuid4(),
        role="admin",
        acl_roles=("public",),
    )

    sql = str(
        _chunk_query(principal=principal).compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "chunks.tenant_id" in sql
    assert "chunks.allowed_roles &&" in sql
    assert "documents.allowed_roles &&" in sql
    assert "documents.status" in sql
    assert "WHERE" in sql
