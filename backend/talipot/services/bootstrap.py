import argparse
import getpass
import re
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from talipot.core.errors import AppError
from talipot.core.security import hash_password, normalize_email
from talipot.db.session import SessionLocal
from talipot.models.acl_label import AclLabel
from talipot.models.membership import Membership
from talipot.models.tenant import Tenant
from talipot.models.user import User
from talipot.services.audit import record_event


@dataclass(frozen=True)
class BootstrapResult:
    tenant: Tenant
    user: User
    membership: Membership


def bootstrap_workspace(
    db: Session,
    *,
    name: str,
    slug: str,
    email: str,
    display_name: str,
    password: str,
    labels: list[str] | None = None,
) -> BootstrapResult:
    db.execute(text("SELECT pg_advisory_xact_lock(847231)"))
    if db.scalar(select(Tenant.id).limit(1)) is not None:
        raise AppError("conflict", "Workspace bootstrap is already complete.", 409)
    normalized_slug = slug.strip().lower()
    if not re.fullmatch(r"^[a-z0-9][a-z0-9-]{1,119}$", normalized_slug):
        raise AppError("validation_error", "Workspace slug format is invalid.", 422)
    if len(password) < 12:
        raise AppError(
            "validation_error", "Password must be at least 12 characters.", 422
        )

    tenant = Tenant(name=name.strip(), slug=normalized_slug)
    user = User(
        email=normalize_email(email),
        display_name=display_name.strip(),
        password_hash=hash_password(password),
    )
    db.add_all([tenant, user])
    db.flush()

    label_names = sorted({"public", *(label.strip().lower() for label in labels or [])})
    if any(
        not re.fullmatch(r"^[a-z0-9][a-z0-9_-]{0,63}$", label) for label in label_names
    ):
        raise AppError("validation_error", "ACL label format is invalid.", 422)
    db.add_all([AclLabel(tenant_id=tenant.id, name=label) for label in label_names])
    membership = Membership(
        tenant_id=tenant.id,
        user_id=user.id,
        role="owner",
        acl_roles=label_names,
    )
    db.add(membership)
    record_event(
        db,
        tenant_id=tenant.id,
        actor_type="system",
        actor_id="bootstrap",
        action="bootstrap.completed",
        result="ok",
        request_id="bootstrap",
        resource_type="tenant",
        resource_id=str(tenant.id),
        metadata={"owner_email": user.email, "labels": label_names},
    )
    db.flush()
    return BootstrapResult(tenant=tenant, user=user, membership=membership)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bootstrap the first Talipot RAG workspace"
    )
    parser.add_argument("--name", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--label", dest="labels", action="append", default=[])
    args = parser.parse_args(argv)
    args.password = getpass.getpass("Bootstrap password: ")
    return args


def main() -> None:
    args = parse_args()

    db = SessionLocal()
    try:
        result = bootstrap_workspace(db, **vars(args))
        db.commit()
        print(f"Bootstrapped workspace {result.tenant.slug} ({result.tenant.id})")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
