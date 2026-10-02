"""Commit-message builder carrying the caller-generated idempotency token (JRNL-11).

One token per LOGICAL tool call: generate it once at tool entry with `new_idem_token()` and
reuse it across every retry of that call. It is never derived from content (Pitfall 4), so two
legitimately identical writes stay distinct. The token lives in the headline, the placement the
Phase 13 spike proved; git trailers stay in the body (JRNL-06).
"""
from __future__ import annotations

import re
import uuid

IDEM_RE: re.Pattern[str] = re.compile(
    r"\[idem:([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})\]"
)


def new_idem_token() -> str:
    """A fresh lowercase uuid4 string."""
    return str(uuid.uuid4())


def build_message(subject: str, body: str | None, idem: str) -> str:
    """Build `<subject> [idem:<uuid4>]` plus an optional body separated by a blank line."""
    if IDEM_RE.fullmatch(f"[idem:{idem}]") is None:
        raise ValueError(f"idem token must be a uuid4, got {idem!r}")
    # Neutralise caller text that mimics the marker so it can never be mistaken for the token.
    headline = " ".join(subject.split()).replace("[idem:", "[idem-")
    if not headline:
        raise ValueError("commit subject must not be empty")
    headline = f"{headline} [idem:{idem}]"
    if not body:
        return headline
    return f"{headline}\n\n{body.rstrip(chr(10))}\n"


def split_message(message: str) -> tuple[str, str | None]:
    """Split into (headline, body); body is None when empty."""
    headline, _, rest = message.partition("\n")
    body = rest.lstrip("\n")
    return headline, (body if body.strip() else None)


def extract_idem_token(message: str) -> str | None:
    """The idem token from the headline only, or None."""
    headline = message.partition("\n")[0]
    matches = IDEM_RE.findall(headline)
    return matches[-1] if matches else None


def require_idem_token(message: str) -> str:
    """Like extract_idem_token but raises ValueError when the headline lacks one."""
    tok = extract_idem_token(message)
    if tok is None:
        raise ValueError("commit message headline carries no [idem:<uuid4>] token (JRNL-11)")
    return tok
