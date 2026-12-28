import hashlib
import os
import re
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import UUID

from talipot.core.errors import AppError

MAX_FILENAME_LENGTH = 255
_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]")


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    content_hash: str
    size_bytes: int
    created: bool


class DocumentStorage(Protocol):
    def put(
        self, *, tenant_id: UUID, content_hash: str, source: BinaryIO
    ) -> StoredObject: ...

    def delete(self, storage_key: str) -> None: ...

    def exists(self, storage_key: str) -> bool: ...

    def read(self, storage_key: str, *, max_bytes: int) -> bytes: ...


def storage_key_for(*, tenant_id: UUID, content_hash: str) -> str:
    return f"{tenant_id}/{content_hash}"


def sanitize_filename(filename: str | None) -> str:
    candidate = (filename or "upload").replace("\\", "/").rsplit("/", 1)[-1]
    candidate = _UNSAFE_FILENAME.sub("_", candidate).strip(" .")
    if not candidate or candidate in {".", ".."}:
        return "upload"
    return candidate[:MAX_FILENAME_LENGTH]


class LocalFileStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path_for(self, storage_key: str) -> Path:
        path = (self.root / storage_key).resolve()
        if self.root != path and self.root not in path.parents:
            raise AppError("internal_error", "Storage key is invalid.", 500)
        return path

    def put(
        self, *, tenant_id: UUID, content_hash: str, source: BinaryIO
    ) -> StoredObject:
        storage_key = storage_key_for(tenant_id=tenant_id, content_hash=content_hash)
        target = self._path_for(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return StoredObject(storage_key, content_hash, target.stat().st_size, False)

        temporary_path: str | None = None
        size_bytes = 0
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=target.parent, prefix=".upload-", delete=False
            ) as temporary:
                temporary_path = temporary.name
                while chunk := source.read(1024 * 1024):
                    size_bytes += len(chunk)
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())
            try:
                os.link(temporary_path, target)
            except FileExistsError:
                size_bytes = target.stat().st_size
                return StoredObject(storage_key, content_hash, size_bytes, False)
            return StoredObject(storage_key, content_hash, size_bytes, True)
        except OSError as error:
            raise AppError(
                "internal_error", "Document storage is unavailable.", 500
            ) from error
        finally:
            if temporary_path:
                with suppress(FileNotFoundError):
                    os.unlink(temporary_path)

    def delete(self, storage_key: str) -> None:
        try:
            self._path_for(storage_key).unlink(missing_ok=True)
        except OSError as error:
            raise AppError(
                "internal_error", "Document storage is unavailable.", 500
            ) from error

    def exists(self, storage_key: str) -> bool:
        return self._path_for(storage_key).is_file()

    def read(self, storage_key: str, *, max_bytes: int) -> bytes:
        path = self._path_for(storage_key)
        try:
            if path.stat().st_size > max_bytes:
                raise AppError(
                    "resource_limit", "The document exceeds a processing limit.", 422
                )
            return path.read_bytes()
        except AppError:
            raise
        except OSError as error:
            raise AppError(
                "storage_unavailable",
                "Document storage is temporarily unavailable.",
                503,
            ) from error


def read_upload(
    source: BinaryIO, *, max_bytes: int
) -> tuple[BinaryIO, int, str, bytes]:
    temporary = tempfile.SpooledTemporaryFile(max_size=max_bytes)  # noqa: SIM115
    digest = hashlib.sha256()
    size_bytes = 0
    head = bytearray()
    try:
        while chunk := source.read(1024 * 1024):
            size_bytes += len(chunk)
            if size_bytes > max_bytes:
                raise AppError(
                    "payload_too_large", "The uploaded file is too large.", 413
                )
            digest.update(chunk)
            if len(head) < 8192:
                head.extend(chunk[: 8192 - len(head)])
            temporary.write(chunk)
        if size_bytes == 0:
            raise AppError("validation_error", "The uploaded file is empty.", 422)
        temporary.seek(0)
        return temporary, size_bytes, digest.hexdigest(), bytes(head)
    except Exception:
        temporary.close()
        raise


def cleanup_upload(source: BinaryIO | None) -> None:
    if source is not None:
        source.close()
