from __future__ import annotations

import sys
from urllib.parse import urlsplit


def require_disposable_database_url(database_url: str) -> str:
    """Reject migration release checks that could target a non-test database."""
    parsed = urlsplit(database_url)
    database_name = parsed.path.removeprefix("/")
    if parsed.scheme not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("release migration checks require a PostgreSQL URL")
    if not database_name.endswith("_test"):
        raise ValueError(
            "release migration checks require a database name ending in '_test'"
        )
    if not parsed.hostname:
        raise ValueError("release migration checks require a database host")
    return database_url


def main() -> int:
    from talipot.core.config import get_settings

    database_url = get_settings().database_url
    try:
        require_disposable_database_url(database_url)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    print(f"Validated disposable migration database: {urlsplit(database_url).path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
