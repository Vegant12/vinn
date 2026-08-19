"""engine/checks/ruleset_lock.py -- TRIG-04/06. CI-callable append-only verifier for
engine/triggers/ruleset_lock.json.

`IND-03` established that an indicator formula change without an `ENGINE_VER` bump fails CI
(`engine/compute/version.py`, enforced by `engine/tests/test_indicators.py`'s two-snapshot
mechanism). The trigger/risk plane needs the same discipline: without it, a later threshold
change in `engine/triggers/thresholds.py` is indistinguishable in the stored `triggers` rows
from a genuine change in market behavior (05-RESEARCH.md Pitfall 8).

Why the two-snapshot approach used for `ENGINE_VER` is NOT sufficient here, stated honestly: a
syrupy snapshot can be REGENERATED (`--snapshot-update`) without anyone bumping the version --
the snapshot only proves "the current code produces this output", not "this output was produced
under a version someone actually recorded". This module closes that hole with an APPEND-ONLY
lock file (`engine/triggers/ruleset_lock.json`), the same way `engine/checks/event_log.py`
closes the equivalent hole for position event logs (STATE-07): a committed history that a
two-revision `git show` comparison can prove was never edited, only appended to.
"""
from __future__ import annotations

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from typing import Any

from engine.triggers import thresholds as thresholds_module
from engine.triggers.version import TRIGGER_RULESET_VER

LOCK_PATH = Path("engine/triggers/ruleset_lock.json")


def thresholds_digest() -> str:
    """sha256 over a canonical rendering of engine/triggers/thresholds.py's PUBLIC constants.

    Canonical means: every module-level name that is uppercase and does not start with '_',
    rendered as `NAME=repr(value)` lines, sorted by NAME, joined by '\\n', UTF-8 encoded. Built
    by introspecting the imported module, not by hashing the file text -- a comment edit or a
    reformat must NOT invalidate the lock, only an actual value change.

    TRADING_DAYS_PER_YEAR is INCLUDED: it is not a threshold, but a change to it silently
    rescales T_MOVE, which is exactly the class of change this lock exists to catch.
    """
    names = sorted(
        name
        for name in vars(thresholds_module)
        if name.isupper() and not name.startswith("_")
    )
    canonical = "\n".join(f"{name}={vars(thresholds_module)[name]!r}" for name in names)
    return sha256(canonical.encode("utf-8")).hexdigest()


def _load_lock() -> list[dict[str, str]]:
    if not LOCK_PATH.exists():
        return []
    data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    versions = data.get("versions", [])
    return [
        {"ruleset_ver": entry["ruleset_ver"], "thresholds_sha256": entry["thresholds_sha256"]}
        for entry in versions
    ]


def verify_current(lock: list[dict[str, str]] | None = None) -> list[str]:
    """Problems with the lock as it stands, as a list of human-readable strings (empty == OK):
      - TRIGGER_RULESET_VER is absent from the lock
      - TRIGGER_RULESET_VER is present but its recorded thresholds_sha256 does not match
        thresholds_digest() -- a constant changed without a version bump
      - TRIGGER_RULESET_VER is not the LAST entry -- versions are appended, never reordered
      - two entries share a version, or two entries share a digest under different versions
        (a no-op version bump, which pollutes the stored ruleset_ver space for nothing)
    """
    entries = _load_lock() if lock is None else lock
    problems: list[str] = []

    if not entries:
        problems.append(
            f"ruleset lock is empty -- TRIGGER_RULESET_VER={TRIGGER_RULESET_VER!r} has no entry"
        )
        return problems

    by_version: dict[str, list[str]] = {}
    by_digest: dict[str, list[str]] = {}
    for entry in entries:
        by_version.setdefault(entry["ruleset_ver"], []).append(entry["thresholds_sha256"])
        by_digest.setdefault(entry["thresholds_sha256"], []).append(entry["ruleset_ver"])

    current_entries = [e for e in entries if e["ruleset_ver"] == TRIGGER_RULESET_VER]
    if not current_entries:
        problems.append(
            f"TRIGGER_RULESET_VER={TRIGGER_RULESET_VER!r} has no entry in "
            f"{LOCK_PATH} -- append one with the digest from "
            "`python -m engine.checks.ruleset_lock`"
        )
    else:
        live_digest = thresholds_digest()
        recorded_digest = current_entries[-1]["thresholds_sha256"]
        if recorded_digest != live_digest:
            problems.append(
                f"TRIGGER_RULESET_VER={TRIGGER_RULESET_VER!r}'s recorded digest "
                f"{recorded_digest!r} does not match the live thresholds_digest() "
                f"{live_digest!r} -- a threshold constant changed without a version bump, or "
                "the version was bumped without appending a new lock entry"
            )
        if entries[-1]["ruleset_ver"] != TRIGGER_RULESET_VER:
            problems.append(
                f"TRIGGER_RULESET_VER={TRIGGER_RULESET_VER!r} is not the last entry in "
                f"{LOCK_PATH} (last entry is {entries[-1]['ruleset_ver']!r}) -- versions are "
                "appended, never reordered"
            )

    for version, digests in by_version.items():
        if len(set(digests)) > 1:
            problems.append(
                f"ruleset_ver {version!r} appears more than once with different digests "
                f"{sorted(set(digests))} -- an existing entry was edited, not appended to"
            )

    for digest, versions in by_digest.items():
        if len(set(versions)) > 1:
            problems.append(
                f"digest {digest!r} is shared by versions {sorted(set(versions))} -- a "
                "no-op version bump (TRIGGER_RULESET_VER changed but no threshold constant did)"
            )

    return problems


def _show(rev: str, path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{rev}:{path}"], capture_output=True, text=True, check=False
    )
    return result.stdout if result.returncode == 0 else None  # None == file did not exist at rev


def _parse_versions(text: str | None) -> dict[str, str]:
    if text is None:
        return {}
    data: dict[str, Any] = json.loads(text)
    return {
        entry["ruleset_ver"]: entry["thresholds_sha256"] for entry in data.get("versions", [])
    }


def verify_append_only(before_rev: str, after_rev: str) -> list[str]:
    """Problems introduced between two git revisions: any entry present at `before_rev` whose
    version or digest differs at `after_rev`, or that has disappeared. Mirrors
    engine/checks/event_log.py's two-revision comparison, including its use of
    `git show <rev>:<path>` and its tolerance of the file not existing at `before_rev`.
    """
    before = _parse_versions(_show(before_rev, str(LOCK_PATH)))
    after = _parse_versions(_show(after_rev, str(LOCK_PATH)))

    problems: list[str] = []
    for version, digest in before.items():
        if version not in after:
            problems.append(
                f"ruleset_ver {version!r} present at {before_rev} is missing at {after_rev} -- "
                "an existing lock entry was removed"
            )
        elif after[version] != digest:
            problems.append(
                f"ruleset_ver {version!r}'s digest changed from {digest!r} at {before_rev} to "
                f"{after[version]!r} at {after_rev} -- an existing lock entry was edited"
            )
    return problems


def main(argv: list[str]) -> int:
    """`python -m engine.checks.ruleset_lock` runs verify_current.
    `python -m engine.checks.ruleset_lock <before> <after>` additionally runs verify_append_only.
    Prints each problem on its own line and returns 1 when any exist, 0 otherwise."""
    problems = verify_current()
    if len(argv) >= 2:
        problems += verify_append_only(argv[0], argv[1])
    for problem in problems:
        print(f"::error title=ruleset_lock::{problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
