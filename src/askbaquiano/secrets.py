"""Secret filter: what must never reach the index or Claude.

Two defenses:
1. By path: files that are secrets by their name alone (dropped entirely).
2. By content: patterns of known keys inside any text
   (diffs, code, PR descriptions, issue comments).
"""
import re
from fnmatch import fnmatch
from pathlib import PurePosixPath

SECRET_FILE_PATTERNS = [
    ".env", ".env.*", "*.env",
    "*.jks", "*.keystore", "keystore.properties", "local.properties",
    "*.p8", "*.p12", "*.pem", "*.key", "*.mobileprovision",
    "google-services.json", "GoogleService-Info.plist",
    "*credentials*.json", "*service-account*.json",
]

_SECRET_VALUE_PATTERNS = [
    # Full private keys (PEM)
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    # Known provider formats
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),            # Anthropic
    re.compile(r"\bsk-[A-Za-z0-9_\-]{32,}"),                # OpenAI and similar
    re.compile(r"\bpa-[A-Za-z0-9_\-]{32,}"),                # Voyage
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                    # AWS
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),              # Google / Firebase
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),          # GitHub
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{50,}\b"),        # GitHub fine-grained
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),         # Slack
]

# NAME_WITH_KEY/SECRET/TOKEN/PASSWORD = "value"  or  NAME=value (.env style)
_ASSIGNMENT = re.compile(
    r"(?i)(\b[\w.]*(?:api[_-]?key|secret|token|password|passwd)[\w.]*\s*[:=]\s*)([\"']?)([^\s\"']+)\2"
)
# A value "looks like a key" if it is long, has no dots/spaces and mixes letters and digits.
# That way `contentKey = item.id` or `SECRET_TOOL = "secret-tool"` are left alone.
_KEY_LIKE = re.compile(r"(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9+/=_\-]{16,}")

REDACTED = "[REDACTED]"


def is_secret_path(path: str) -> bool:
    name = PurePosixPath(path).name
    return any(fnmatch(name, pattern) for pattern in SECRET_FILE_PATTERNS)


def redact(text: str | None) -> tuple[str, int]:
    """Returns (clean_text, how_many_secrets_were_redacted)."""
    if not text:
        return text or "", 0
    count = 0
    for pattern in _SECRET_VALUE_PATTERNS:
        text, n = pattern.subn(REDACTED, text)
        count += n

    def _replace(m: re.Match) -> str:
        nonlocal count
        if not _KEY_LIKE.fullmatch(m[3]):
            return m[0]
        count += 1
        return f"{m[1]}{m[2]}{REDACTED}{m[2]}"

    text = _ASSIGNMENT.sub(_replace, text)
    return text, count
