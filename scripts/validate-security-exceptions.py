from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

EXPECTED = {
    "package": "Pillow",
    "vulnerability": "CVE-2026-137940",
    "affected_version": "13.0.0",
    "owner": "Engineering Lead",
    "approved_at": date(2026, 12, 29),
    "review_date": date(2027, 3, 29),
}
REQUIRED_FIELDS = {
    "package",
    "vulnerability",
    "affected_version",
    "owner",
    "approver",
    "approved_at",
    "review_date",
    "rationale",
    "compensating_controls",
    "removal_condition",
}


class SecurityExceptionError(ValueError):
    pass


def _parse_date(value: Any, field: str) -> date:
    if not isinstance(value, date):
        raise SecurityExceptionError(f"{field} must be an ISO date")
    return value


def _validate_identity(record: dict[str, Any]) -> None:
    for field in ("package", "vulnerability", "affected_version", "owner"):
        if record[field] != EXPECTED[field]:
            raise SecurityExceptionError(
                f"{field} must exactly match {EXPECTED[field]!r}"
            )


def _validate_controls(record: dict[str, Any]) -> None:
    if not isinstance(record["approver"], str) or not record["approver"].strip():
        raise SecurityExceptionError("approver must be recorded")
    if not isinstance(record["rationale"], str) or not record["rationale"].strip():
        raise SecurityExceptionError("rationale must be recorded")
    if (
        not isinstance(record["compensating_controls"], list)
        or not record["compensating_controls"]
        or not all(
            isinstance(control, str) and control.strip()
            for control in record["compensating_controls"]
        )
    ):
        raise SecurityExceptionError("compensating_controls must be a non-empty list")
    if (
        not isinstance(record["removal_condition"], str)
        or not record["removal_condition"].strip()
    ):
        raise SecurityExceptionError("removal_condition must be recorded")


def _validate_dates(record: dict[str, Any], *, today: date) -> None:
    approved_at = _parse_date(record["approved_at"], "approved_at")
    review_date = _parse_date(record["review_date"], "review_date")
    if approved_at != EXPECTED["approved_at"]:
        raise SecurityExceptionError("approved_at must be 2026-12-29")
    if review_date != EXPECTED["review_date"]:
        raise SecurityExceptionError("review_date must be 2027-03-29")
    if review_date <= today:
        raise SecurityExceptionError("security exception is expired")
    if review_date <= approved_at:
        raise SecurityExceptionError("review_date must be after approved_at")


def _validate_record(record: Any, *, today: date) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise SecurityExceptionError("each exception must be a mapping")
    missing = REQUIRED_FIELDS - record.keys()
    if missing:
        raise SecurityExceptionError(
            f"exception is missing fields: {', '.join(sorted(missing))}"
        )
    _validate_identity(record)
    _validate_controls(record)
    _validate_dates(record, today=today)
    return record


def _normalize_findings(findings: Any) -> list[dict[str, Any]]:
    if isinstance(findings, dict):
        findings = findings.get("dependencies")
    if not isinstance(findings, list):
        raise SecurityExceptionError("findings must be a list")
    normalized: list[dict[str, Any]] = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise SecurityExceptionError("each finding must be a mapping")
        if (
            isinstance(finding.get("name"), str)
            and isinstance(finding.get("skip_reason"), str)
            and finding["skip_reason"].strip()
        ):
            # pip-audit uses this record for packages unavailable to its
            # advisory source; it is not a vulnerability finding.
            continue
        if {"package", "vulnerability", "version"} <= finding.keys():
            normalized.append(finding)
            continue
        vulnerabilities = finding.get("vulns")
        if (
            isinstance(finding.get("name"), str)
            and isinstance(finding.get("version"), str)
            and isinstance(vulnerabilities, list)
        ):
            for vulnerability in vulnerabilities:
                if not isinstance(vulnerability, dict) or not isinstance(
                    vulnerability.get("id"), str
                ):
                    raise SecurityExceptionError(
                        "pip-audit finding has invalid vulnerability data"
                    )
                normalized.append(
                    {
                        "package": finding["name"],
                        "vulnerability": vulnerability["id"],
                        "version": finding["version"],
                    }
                )
            continue
        raise SecurityExceptionError("unsupported dependency findings format")
    return normalized


def _validate_findings(findings: Any, exception: dict[str, Any]) -> None:
    expected = {
        "package": exception["package"].casefold(),
        "vulnerability": exception["vulnerability"],
        "version": exception["affected_version"],
    }
    for finding in _normalize_findings(findings):
        print(json.dumps(finding, sort_keys=True))
        actual = {
            "package": str(finding.get("package", "")).casefold(),
            "vulnerability": finding.get("vulnerability"),
            "version": finding.get("version"),
        }
        if actual != expected:
            raise SecurityExceptionError(
                "dependency finding is not covered by the exact approved exception"
            )


def validate_exception_file(
    exception_path: Path,
    *,
    findings_path: Path | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    try:
        document = yaml.safe_load(exception_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise SecurityExceptionError("security exception file is unreadable") from error
    if not isinstance(document, dict) or document.get("version") != 1:
        raise SecurityExceptionError("security exception file version must be 1")
    exceptions = document.get("exceptions")
    if not isinstance(exceptions, list) or len(exceptions) != 1:
        raise SecurityExceptionError("exactly one approved exception is required")
    exception = _validate_record(exceptions[0], today=today or date.today())
    if findings_path is not None:
        try:
            findings = json.loads(findings_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SecurityExceptionError(
                "dependency findings file is unreadable"
            ) from error
        _validate_findings(findings, exception)
    return exception


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "exception_file",
        nargs="?",
        type=Path,
        default=Path(__file__).parents[1] / "security/dependency-exceptions.yaml",
    )
    parser.add_argument("--findings", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    try:
        exception = validate_exception_file(
            args.exception_file,
            findings_path=args.findings,
            today=args.today,
        )
    except SecurityExceptionError as error:
        print(f"Security exception validation failed: {error}", file=sys.stderr)
        return 1
    print(
        "Validated exact exception: "
        f"{exception['package']} {exception['affected_version']} "
        f"{exception['vulnerability']} (review {exception['review_date']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
