"""scripts/notify_weekly.py -- DELIV-07 weekend phone push (transport only).

One combined push covers the weekly digest and the screener (D-11). No push when the digest is
"nothing changed" AND the screener is `nothing_qualified` (D-12).

Phase 27 contract: Phase 27 populates `reports/weekly/push-input.json` with exactly
    {"week_ending": "YYYY-MM-DD", "digest_changed": bool, "digest_headline": str,
     "screener_status": "candidates" | "nothing_qualified", "candidate_count": int}
`digest_headline` MUST be ticker-free (D-08); this module passes it through verbatim and adds
counts only. An absent file is a silent no-op; delivery never fails the run (always returns 0).

Known gaps:
  1. Quiet weeks send nothing, so quiet == broken until the weekly watchdog ships in Phase 27.
  2. The Saturday launch depends on the Mac being awake (`pmset repeat` has one slot, weekdays
     19:55), so the push fires late, on next wake. Accepted.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from engine.delivery.push import PhonePush

REPO_ROOT = Path(__file__).resolve().parents[1]
INPUT_RELPATH = Path("reports") / "weekly" / "push-input.json"
WEEKLY_URL_TEMPLATE = "https://github.com/Vegant12/vinn/blob/main/reports/weekly/{week}.md"
STALE_AFTER_DAYS = 8


class WeeklyPushInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    week_ending: dt.date
    digest_changed: bool
    digest_headline: str = Field(max_length=120)
    screener_status: Literal["candidates", "nothing_qualified"]
    candidate_count: int = Field(ge=0)

    @field_validator("digest_headline")
    @classmethod
    def _no_newline(cls, v: str) -> str:
        if "\n" in v or "\r" in v:
            raise ValueError("digest_headline must not contain a newline")
        return v


def compose_weekly(inp: WeeklyPushInput) -> PhonePush | None:
    """Pure. None iff nothing changed and nothing qualified (D-12)."""
    if not inp.digest_changed and inp.screener_status == "nothing_qualified":
        return None
    parts: list[str] = []
    if inp.digest_changed:
        parts.append(inp.digest_headline)
    if inp.screener_status == "candidates":
        parts.append(f"{inp.candidate_count} screener candidate(s)")
    week = inp.week_ending.isoformat()
    return PhonePush(
        title=f"VINN weekly {week}",
        body=". ".join(parts),
        click_url=WEEKLY_URL_TEMPLATE.format(week=week),
    )


def _default_phone_send(push: PhonePush) -> bool:
    from engine.config import get_settings
    from engine.delivery.push import send

    return send(push, settings=get_settings())


def main(
    argv: Sequence[str],
    *,
    phone_send: Callable[[PhonePush], bool] | None = None,
    now: dt.datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--input", type=Path, default=None)
    args = parser.parse_args(list(argv))

    path: Path = args.input or (args.repo_root / INPUT_RELPATH)
    if not path.exists():
        print("notify_weekly: no input file, nothing to send")
        return 0

    try:
        inp = WeeklyPushInput.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, OSError, ValueError) as exc:
        print(f"notify_weekly: malformed input ({type(exc).__name__}), nothing sent",
              file=sys.stderr)
        return 0

    today = (now or dt.datetime.now(dt.UTC)).date()
    if (today - inp.week_ending).days > STALE_AFTER_DAYS:
        print(f"notify_weekly: stale input (week_ending {inp.week_ending}), nothing sent")
        return 0

    push = compose_weekly(inp)
    if push is None:
        print("notify_weekly: quiet week, nothing to send")
        return 0

    try:
        (phone_send or _default_phone_send)(push)
    except Exception as exc:  # noqa: BLE001 -- delivery never fails the run
        print(f"notify_weekly: phone push failed ({type(exc).__name__})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
