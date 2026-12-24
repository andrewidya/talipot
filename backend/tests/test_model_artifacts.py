import hashlib
import json
from pathlib import Path

import pytest

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_REVISION,
    Settings,
)
from talipot.core.model_artifacts import (
    EMBEDDING_ARTIFACT_FILES,
    provision_embedding_artifact,
)


def _write_required_files(directory: Path) -> None:
    for relative_path in EMBEDDING_ARTIFACT_FILES:
        file_path = directory / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(relative_path.encode())


def test_provisioning_pins_revision_and_writes_manifest(tmp_path) -> None:
    artifact_path = tmp_path / "models" / "multilingual-e5-small"
    calls: dict[str, object] = {}

    def downloader(**kwargs: object) -> str:
        calls.update(kwargs)
        _write_required_files(Path(kwargs["local_dir"]))
        return str(kwargs["local_dir"])

    result = provision_embedding_artifact(
        Settings(
            embedding_model_path=str(artifact_path),
            embedding_manifest_path=str(artifact_path / "manifest.json"),
        ),
        downloader=downloader,
    )

    manifest = json.loads((result / "manifest.json").read_text())
    assert result == artifact_path.resolve()
    assert calls["repo_id"] == EMBEDDING_MODEL
    assert calls["revision"] == EMBEDDING_REVISION
    assert manifest["dimension"] == EMBEDDING_DIMENSION
    assert set(manifest["files"]) == set(EMBEDDING_ARTIFACT_FILES)
    assert (
        manifest["files"]["onnx/model.onnx"]
        == hashlib.sha256((result / "onnx/model.onnx").read_bytes()).hexdigest()
    )


def test_provisioning_cleans_staging_after_download_failure(tmp_path) -> None:
    artifact_path = tmp_path / "models" / "multilingual-e5-small"

    def downloader(**_: object) -> str:
        raise RuntimeError("network unavailable")

    with pytest.raises(RuntimeError, match="network unavailable"):
        provision_embedding_artifact(
            Settings(
                embedding_model_path=str(artifact_path),
                embedding_manifest_path=str(artifact_path / "manifest.json"),
            ),
            downloader=downloader,
        )

    assert not artifact_path.exists()
    assert list(artifact_path.parent.glob(f".{artifact_path.name}-*")) == []


def test_provisioning_rejects_existing_artifact(tmp_path) -> None:
    artifact_path = tmp_path / "model"
    artifact_path.mkdir()

    with pytest.raises(FileExistsError):
        provision_embedding_artifact(
            Settings(
                embedding_model_path=str(artifact_path),
                embedding_manifest_path=str(artifact_path / "manifest.json"),
            ),
            downloader=lambda **_: "unused",
        )
