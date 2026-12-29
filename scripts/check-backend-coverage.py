from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCOPES: dict[str, tuple[str, ...]] = {
    "auth-authorization": (
        "talipot/core/security.py",
        "talipot/core/rbac.py",
        "talipot/services/auth.py",
        "talipot/services/api_keys.py",
    ),
    "ingestion": (
        "talipot/services/ingestion.py",
        "talipot/services/embeddings.py",
        "talipot/services/parsers.py",
    ),
    "retrieval": ("talipot/services/retrieval.py",),
}


def _scope_percentage(files: dict, paths: tuple[str, ...]) -> float:
    summaries = [files[path]["summary"] for path in paths if path in files]
    if len(summaries) != len(paths):
        missing = sorted(set(paths) - files.keys())
        raise ValueError(f"Coverage report is missing files: {', '.join(missing)}")
    statements = sum(summary["num_statements"] for summary in summaries)
    covered = sum(summary["covered_lines"] for summary in summaries)
    return 100 * covered / statements if statements else 100.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("coverage_json", type=Path)
    args = parser.parse_args()
    report = json.loads(args.coverage_json.read_text(encoding="utf-8"))
    overall = report["totals"]["percent_covered"]
    failures = []
    if overall < 85:
        failures.append(f"overall={overall:.2f}% (required 85.00%)")
    for scope, paths in SCOPES.items():
        percentage = _scope_percentage(report["files"], paths)
        if percentage < 90:
            failures.append(f"{scope}={percentage:.2f}% (required 90.00%)")
        print(f"{scope}: {percentage:.2f}%")
    print(f"overall: {overall:.2f}%")
    if failures:
        print("Coverage thresholds failed: " + "; ".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
