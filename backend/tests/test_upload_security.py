import io
from uuid import uuid4

import pytest
from pydantic import ValidationError

from talipot.core.config import DEFAULT_DATABASE_URL, Settings
from talipot.core.errors import AppError
from talipot.core.rbac import Principal
from talipot.services.documents import prepare_upload


def _principal() -> Principal:
    return Principal(uuid4(), uuid4(), "owner", ("public",))


def test_content_settings_have_bounded_defaults() -> None:
    settings = Settings()

    assert settings.storage_backend == "local"
    assert settings.upload_max_bytes == 25 * 1024 * 1024
    assert settings.metadata_max_bytes == 8192
    assert settings.idempotency_ttl_hours == 24
    assert settings.collection_chunk_size_default == 512
    assert settings.collection_chunk_overlap_default == 64


def test_content_settings_reject_values_above_security_limits() -> None:
    with pytest.raises(ValidationError):
        Settings(upload_max_bytes=25 * 1024 * 1024 + 1)

    with pytest.raises(ValidationError):
        Settings(metadata_max_bytes=8193)

    with pytest.raises(ValidationError):
        Settings(idempotency_key_max_length=129)


def test_production_configuration_accepts_private_storage_boundary() -> None:
    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://app:secret@db/app",
        session_secret="x" * 32,
        app_base_url="https://app.example.com",
        api_base_url="https://api.example.com",
        cors_origins="https://app.example.com",
        cookie_secure=True,
        storage_backend="local",
    )

    settings.validate_production()
    assert DEFAULT_DATABASE_URL not in settings.database_url


@pytest.mark.parametrize(
    ("filename", "mime_type", "content"),
    [
        ("policy.pdf", "application/pdf", b"%PDF-1.7 policy"),
        (
            "policy.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            b"PK\x03\x04docx",
        ),
        ("policy.md", "text/markdown", b"# Policy"),
        ("policy.html", "text/html", b"<html>Policy</html>"),
        ("policy.txt", "text/plain", b"Policy"),
    ],
)
def test_supported_upload_formats_are_sniffed(
    filename: str, mime_type: str, content: bytes
) -> None:
    prepared = prepare_upload(
        io.BytesIO(content),
        filename=filename,
        declared_mime=mime_type,
        collection_id=uuid4(),
        title=None,
        metadata=None,
        allowed_roles=None,
        principal=_principal(),
    )
    assert prepared.size_bytes == len(content)
    prepared.source.close()


def test_upload_rejects_malformed_metadata_and_oversized_input(monkeypatch) -> None:
    with pytest.raises(AppError, match="valid JSON"):
        prepare_upload(
            io.BytesIO(b"text"),
            filename="policy.txt",
            declared_mime="text/plain",
            collection_id=uuid4(),
            title=None,
            metadata="not-json",
            allowed_roles=None,
            principal=_principal(),
        )

    settings = Settings()
    monkeypatch.setattr("talipot.services.documents.get_settings", lambda: settings)
    settings.upload_max_bytes = 3
    with pytest.raises(AppError, match="too large"):
        prepare_upload(
            io.BytesIO(b"text"),
            filename="policy.txt",
            declared_mime="text/plain",
            collection_id=uuid4(),
            title=None,
            metadata=None,
            allowed_roles=None,
            principal=_principal(),
        )
