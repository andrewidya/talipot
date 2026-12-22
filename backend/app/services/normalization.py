import re
import unicodedata

_SPACE_RE = re.compile(r"[^\S\n]+")


def normalize_text(text: str, *, preserve_newlines: bool = False) -> str:
    """Return the canonical text representation used by parser blocks."""
    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\ufeff", "").replace("\r\n", "\n")
    normalized = normalized.replace("\r", "\n").replace("\u00a0", " ")
    normalized = normalized.replace("\x00", "")
    if preserve_newlines:
        lines = [
            re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")
        ]
        return "\n".join(lines).strip()
    return _SPACE_RE.sub(" ", normalized).strip()


def normalize_heading_path(headings: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(
        heading for heading in (normalize_text(value) for value in headings) if heading
    )
