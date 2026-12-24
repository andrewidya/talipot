from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from huggingface_hub import snapshot_download

from talipot.core.config import (
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
    EMBEDDING_REVISION,
    Settings,
    get_settings,
)

EMBEDDING_ARTIFACT_FILES = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "onnx/model.onnx",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as artifact_file:
        for block in iter(lambda: artifact_file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _manifest(artifact_path: Path) -> dict[str, object]:
    missing = [
        relative_path
        for relative_path in EMBEDDING_ARTIFACT_FILES
        if not (artifact_path / relative_path).is_file()
    ]
    if missing:
        raise RuntimeError(f"Embedding artifact is missing files: {', '.join(missing)}")
    return {
        "model": EMBEDDING_MODEL,
        "revision": EMBEDDING_REVISION,
        "dimension": EMBEDDING_DIMENSION,
        "files": {
            relative_path: _sha256(artifact_path / relative_path)
            for relative_path in EMBEDDING_ARTIFACT_FILES
        },
    }


def provision_embedding_artifact(
    settings: Settings | None = None,
    *,
    downloader: Callable[..., str] = snapshot_download,
) -> Path:
    resolved_settings = settings or get_settings()
    artifact_path = Path(resolved_settings.embedding_model_path).expanduser().resolve()
    manifest_path = (
        Path(resolved_settings.embedding_manifest_path).expanduser().resolve()
    )
    artifact_path.parent.mkdir(parents=True, exist_ok=True)

    if artifact_path.exists() or manifest_path.exists():
        raise FileExistsError(
            "Embedding artifact path already exists; remove the incomplete artifact "
            "before provisioning again."
        )

    staging_path = Path(
        tempfile.mkdtemp(prefix=f".{artifact_path.name}-", dir=artifact_path.parent)
    )
    try:
        downloader(
            repo_id=EMBEDDING_MODEL,
            revision=EMBEDDING_REVISION,
            local_dir=str(staging_path),
            allow_patterns=list(EMBEDDING_ARTIFACT_FILES),
        )
        manifest = _manifest(staging_path)
        staging_manifest = staging_path / "manifest.json"
        manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        staging_manifest.write_text(manifest_text, encoding="utf-8")
        staging_path.rename(artifact_path)
        if manifest_path != artifact_path / "manifest.json":
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(manifest_text, encoding="utf-8")
        return artifact_path
    except Exception:
        shutil.rmtree(staging_path, ignore_errors=True)
        raise


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Provision the pinned FastEmbed embedding artifact."
    )
    return parser.parse_args()


def main() -> int:
    _parse_args()
    artifact_path = provision_embedding_artifact()
    print(f"Provisioned embedding artifact at {artifact_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
