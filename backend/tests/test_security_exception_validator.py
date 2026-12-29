from __future__ import annotations

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest


def _validator_module():
    path = Path(__file__).parents[2] / "scripts/validate-security-exceptions.py"
    spec = importlib.util.spec_from_file_location("security_exception_validator", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_exception(tmp_path: Path, **changes) -> Path:
    source = (
        Path(__file__).parents[2] / "security/dependency-exceptions.yaml"
    ).read_text(encoding="utf-8")
    for field, value in changes.items():
        prefix = "  - " if field == "package" else "    "
        source = source.replace(
            f"{prefix}{field}: {value['old']}",
            f"{prefix}{field}: {value['new']}",
        )
    path = tmp_path / "exceptions.yaml"
    path.write_text(source, encoding="utf-8")
    return path


def test_approved_finding_matches_exact_exception(tmp_path) -> None:
    validator = _validator_module()
    findings = tmp_path / "findings.json"
    findings.write_text(
        json.dumps(
            [
                {
                    "package": "Pillow",
                    "vulnerability": "CVE-2026-137940",
                    "version": "13.0.0",
                    "severity": "high",
                }
            ]
        ),
        encoding="utf-8",
    )
    exception = validator.validate_exception_file(
        Path(__file__).parents[2] / "security/dependency-exceptions.yaml",
        findings_path=findings,
        today=date(2026, 12, 29),
    )
    assert exception["owner"] == "Engineering Lead"


@pytest.mark.parametrize(
    ("field", "old", "new", "today"),
    [
        ("review_date", "2027-03-29", "2026-12-29", date(2026, 12, 29)),
        ("package", "Pillow", "OtherPackage", date(2026, 12, 29)),
    ],
)
def test_exception_metadata_rejects_expiry_and_package_mismatch(
    tmp_path, field, old, new, today
) -> None:
    validator = _validator_module()
    path = _write_exception(
        tmp_path,
        **{field: {"old": old, "new": new}},
    )
    with pytest.raises(validator.SecurityExceptionError):
        validator.validate_exception_file(path, today=today)


def test_unrelated_finding_is_not_hidden(tmp_path) -> None:
    validator = _validator_module()
    findings = tmp_path / "findings.json"
    findings.write_text(
        json.dumps(
            [
                {
                    "package": "requests",
                    "vulnerability": "CVE-2026-999999",
                    "version": "2.0.0",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(validator.SecurityExceptionError):
        validator.validate_exception_file(
            Path(__file__).parents[2] / "security/dependency-exceptions.yaml",
            findings_path=findings,
            today=date(2026, 12, 29),
        )


def test_pip_audit_finding_shape_is_checked(tmp_path) -> None:
    validator = _validator_module()
    findings = tmp_path / "pip-audit.json"
    findings.write_text(
        json.dumps(
            [
                {
                    "name": "Pillow",
                    "version": "13.0.0",
                    "vulns": [{"id": "CVE-2026-137940"}],
                }
            ]
        ),
        encoding="utf-8",
    )
    validator.validate_exception_file(
        Path(__file__).parents[2] / "security/dependency-exceptions.yaml",
        findings_path=findings,
        today=date(2026, 12, 29),
    )


def test_pip_audit_skipped_dependency_is_not_a_finding(tmp_path) -> None:
    validator = _validator_module()
    findings = tmp_path / "pip-audit.json"
    findings.write_text(
        json.dumps(
            {
                "dependencies": [
                    {
                        "name": "torch",
                        "skip_reason": "not available on the advisory index",
                    },
                    {"name": "Pillow", "version": "13.0.0", "vulns": []},
                ]
            }
        ),
        encoding="utf-8",
    )
    validator.validate_exception_file(
        Path(__file__).parents[2] / "security/dependency-exceptions.yaml",
        findings_path=findings,
        today=date(2026, 12, 29),
    )
