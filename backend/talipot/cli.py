import argparse
import os
import sys

from talipot.core.config import get_settings
from talipot.core.errors import AppError
from talipot.db.session import SessionLocal
from talipot.services.password_recovery import issue_cli_reset


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Infrastructure-only Talipot password recovery."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    reset_parser = subparsers.add_parser(
        "password-reset",
        help="Issue one manual password reset link for an existing account.",
    )
    reset_parser.add_argument("--email", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    operator_id = os.environ.get("TALIPOT_RECOVERY_OPERATOR_ID")
    authorized = os.environ.get("TALIPOT_RECOVERY_OPERATOR_AUTHORIZED")
    if not operator_id or authorized != "1":
        print("Infrastructure operator authorization is required.", file=sys.stderr)
        return 2

    settings = None
    db = None
    try:
        settings = get_settings()
        settings.validate_production()
        db = SessionLocal()
        issued = issue_cli_reset(
            db,
            email=args.email,
            settings=settings,
            operator_id=operator_id,
        )
        db.commit()
    except AppError as error:
        if db is not None:
            db.rollback()
        print(error.message, file=sys.stderr)
        return 1
    except Exception:
        if db is not None:
            db.rollback()
        print("Password reset issuance failed.", file=sys.stderr)
        return 1
    finally:
        if db is not None:
            db.close()

    assert settings is not None
    print(f"{settings.app_base_url.rstrip('/')}/reset-password#{issued.token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
