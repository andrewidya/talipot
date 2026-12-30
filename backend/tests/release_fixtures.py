from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from talipot.core.security import hash_password
from talipot.models.acl_label import AclLabel
from talipot.models.api_key import ApiKey
from talipot.models.chunk import Chunk
from talipot.models.collection import Collection
from talipot.models.document import Document
from talipot.models.ingestion_job import IngestionJob
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.api_keys import generate_api_key


@dataclass
class ReleaseTenant:
    tenant: Tenant
    users: dict[str, User]
    collections: list[Collection]
    documents: list[Document]
    chunks: list[Chunk]
    keys: dict[str, ApiKey]
    key_tokens: dict[str, str]


def seed_release_fixtures(db_session) -> dict[str, ReleaseTenant]:
    now = datetime.now(UTC)
    fixtures: dict[str, ReleaseTenant] = {}
    for tenant_index in range(2):
        suffix = "a" if tenant_index == 0 else "b"
        tenant = Tenant(
            name=f"Release Tenant {suffix.upper()}",
            slug=f"release-{suffix}",
        )
        users = {
            role: User(
                email=f"{role}-{suffix}@release.example",
                display_name=f"{role.title()} {suffix.upper()}",
                password_hash=hash_password(f"{role} password {suffix}"),
            )
            for role in ("owner", "admin", "editor", "viewer")
        }
        db_session.add(tenant)
        db_session.add_all(users.values())
        db_session.flush()

        db_session.add_all(
            [
                Membership(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    role=role,
                    acl_roles=["public", "eng"]
                    if role in {"owner", "admin", "editor"}
                    else ["public"],
                )
                for role, user in users.items()
            ]
        )
        db_session.add_all(
            AclLabel(tenant_id=tenant.id, name=name) for name in ("public", "eng", "hr")
        )
        collections = [
            Collection(tenant_id=tenant.id, name=f"Knowledge {suffix.upper()}"),
            Collection(tenant_id=tenant.id, name=f"Restricted {suffix.upper()}"),
        ]
        db_session.add_all(collections)
        db_session.flush()

        documents = [
            Document(
                tenant_id=tenant.id,
                collection_id=collections[0].id,
                title=f"Ready {suffix.upper()}",
                original_filename=f"ready-{suffix}.txt",
                mime_type="text/plain",
                size_bytes=32,
                content_hash=f"{suffix}1" * 32,
                storage_key=f"tenants/{tenant.id}/ready-{suffix}.txt",
                status="ready",
                allowed_roles=["public"],
                document_metadata={"fixture": True},
            ),
            Document(
                tenant_id=tenant.id,
                collection_id=collections[1].id,
                title=f"Queued {suffix.upper()}",
                original_filename=f"queued-{suffix}.txt",
                mime_type="text/plain",
                size_bytes=33,
                content_hash=f"{suffix}2" * 32,
                storage_key=f"tenants/{tenant.id}/queued-{suffix}.txt",
                status="queued",
                allowed_roles=["eng"],
                document_metadata={"fixture": True},
            ),
        ]
        db_session.add_all(documents)
        db_session.flush()
        db_session.add_all(
            [
                IngestionJob(
                    tenant_id=tenant.id,
                    document_id=documents[0].id,
                    status="ready",
                    attempts=1,
                ),
                IngestionJob(
                    tenant_id=tenant.id,
                    document_id=documents[1].id,
                    status="queued",
                    attempts=0,
                ),
            ]
        )
        chunk = Chunk(
            tenant_id=tenant.id,
            document_id=documents[0].id,
            chunk_index=0,
            content=f"Release content for tenant {suffix}.",
            allowed_roles=["public"],
            heading_path=[],
            source_start=0,
            source_end=32,
            block_types=["paragraph"],
            content_token_count=6,
            embedding_token_count=6,
            parser_version="fixture-parser-v1",
            chunker_version="fixture-chunker-v1",
            content_hash=f"{suffix}3" * 32,
            embedding=[0.0] * 384,
            embedding_model="fixture-model",
            embedding_revision="fixture-revision",
            embedding_input_hash=f"{suffix}4" * 32,
        )
        db_session.add(chunk)
        db_session.flush()

        keys: dict[str, ApiKey] = {}
        key_tokens: dict[str, str] = {}
        for key_name, scopes, offset, revoked in (
            ("read", ["read"], None, False),
            ("ingest", ["ingest"], None, False),
            ("revoked", ["read"], None, True),
            ("expired", ["read"], -1, False),
        ):
            token, prefix, secret_hash = generate_api_key()
            key = ApiKey(
                tenant_id=tenant.id,
                name=f"{key_name} key {suffix}",
                prefix=prefix,
                secret_hash=secret_hash,
                scopes=scopes,
                acl_roles=["public"],
                expires_at=now + timedelta(days=offset) if offset else None,
                revoked_at=now if revoked else None,
            )
            db_session.add(key)
            keys[key_name] = key
            key_tokens[key_name] = token

        fixtures[suffix] = ReleaseTenant(
            tenant=tenant,
            users=users,
            collections=collections,
            documents=documents,
            chunks=[chunk],
            keys=keys,
            key_tokens=key_tokens,
        )

    db_session.commit()
    return fixtures
