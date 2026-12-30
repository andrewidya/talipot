from io import BytesIO
from uuid import uuid4

import pytest

from talipot.core.errors import AppError
from talipot.services.storage import LocalFileStorage, sanitize_filename


def test_filename_sanitization_removes_paths_and_unsafe_characters() -> None:
    assert sanitize_filename("../../secret\u0000.pdf") == "secret_.pdf"
    assert sanitize_filename("../") == "upload"


def test_local_storage_uses_tenant_content_addressed_keys(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)
    tenant_id = uuid4()

    stored = storage.put(
        tenant_id=tenant_id,
        content_hash="a" * 64,
        source=BytesIO(b"document"),
    )

    assert stored.storage_key == f"{tenant_id}/{'a' * 64}"
    assert stored.created is True
    assert storage.exists(stored.storage_key)
    assert (tmp_path / stored.storage_key).read_bytes() == b"document"

    duplicate = storage.put(
        tenant_id=tenant_id,
        content_hash="a" * 64,
        source=BytesIO(b"document"),
    )
    assert duplicate.created is False


def test_storage_rejects_path_escape(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)

    with pytest.raises(AppError):
        storage.exists("../outside")


def test_storage_failure_is_sanitized(tmp_path, monkeypatch) -> None:
    storage = LocalFileStorage(tmp_path)

    def fail_link(*_args, **_kwargs):
        raise OSError("protected filesystem details")

    monkeypatch.setattr("talipot.services.storage.os.link", fail_link)
    with pytest.raises(AppError, match="storage is unavailable"):
        storage.put(
            tenant_id=uuid4(),
            content_hash="b" * 64,
            source=BytesIO(b"document"),
        )

    assert list(tmp_path.rglob(".upload-*")) == []
