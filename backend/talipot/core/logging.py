import re

_INVITATION_PATH = re.compile(r"(/v1/invitations/)[^/]+(?P<suffix>/accept)?$")


def redact_path(path: str) -> str:
    return _INVITATION_PATH.sub(
        lambda match: f"{match.group(1)}[REDACTED]" + (match.group("suffix") or ""),
        path,
    )
