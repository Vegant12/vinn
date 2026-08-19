"""engine/tests/test_ruleset_ver.py -- TRIG-04/06. Tests for engine/checks/ruleset_lock.py, the
append-only verifier that makes an unversioned engine/triggers/thresholds.py change impossible
to land silently (05-RESEARCH.md Pitfall 8).

Mirrors engine/tests/test_event_log.py's structure: offline tests against verify_current's pure
function, plus a scratch-repo test exercising verify_append_only's two-git-revision comparison,
using the same `git`/`scratch_repo` fixtures from conftest.py.
"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

import engine.triggers.thresholds as thresholds_module
from engine.checks.ruleset_lock import thresholds_digest, verify_append_only, verify_current
from engine.tests.conftest import git
from engine.triggers.version import TRIGGER_RULESET_VER


def test_lock_matches_the_live_thresholds() -> None:
    """The primary gate: the real, committed engine/triggers/ruleset_lock.json must already
    agree with the real, committed engine/triggers/thresholds.py."""
    assert verify_current() == []


def test_a_threshold_change_without_a_bump_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    """The test that proves the mechanism works, in the register
    test_indicators.py::test_formula_change_without_version_bump_is_caught uses: perturb a
    constant WITHOUT bumping TRIGGER_RULESET_VER or the lock, and confirm verify_current()
    reports a digest mismatch rather than silently passing."""
    perturbed = thresholds_module.MOVE_SIGMA_MULTIPLE + Decimal("1")
    monkeypatch.setattr(thresholds_module, "MOVE_SIGMA_MULTIPLE", perturbed)
    problems = verify_current()
    assert problems
    assert any("digest" in problem for problem in problems)


def test_a_noop_version_bump_is_caught() -> None:
    """Two lock entries sharing a digest under different versions -- TRIGGER_RULESET_VER moved
    but no threshold constant actually changed, which pollutes the stored ruleset_ver space for
    nothing."""
    digest = thresholds_digest()
    lock = [
        {"ruleset_ver": "9.0.0", "thresholds_sha256": digest},
        {"ruleset_ver": TRIGGER_RULESET_VER, "thresholds_sha256": digest},
    ]
    # Force TRIGGER_RULESET_VER's own entry to be present and match so only the no-op-bump
    # problem is under test here (the live TRIGGER_RULESET_VER may not be "9.0.0").
    if lock[-1]["ruleset_ver"] != TRIGGER_RULESET_VER:
        lock[-1] = {"ruleset_ver": TRIGGER_RULESET_VER, "thresholds_sha256": digest}
    problems = verify_current(lock)
    assert any("no-op version bump" in problem for problem in problems)


def test_reordered_or_stale_current_version_is_caught() -> None:
    """A lock whose LAST entry is not the live TRIGGER_RULESET_VER -- versions are appended,
    never reordered, and the live version must always be the newest entry."""
    digest = thresholds_digest()
    lock = [
        {"ruleset_ver": TRIGGER_RULESET_VER, "thresholds_sha256": digest},
        {"ruleset_ver": "9999.0.0", "thresholds_sha256": "0" * 64},
    ]
    problems = verify_current(lock)
    assert any("is not the last entry" in problem for problem in problems)


def test_digest_ignores_comments_and_formatting(monkeypatch: pytest.MonkeyPatch) -> None:
    """thresholds_digest() introspects the imported module's public uppercase names, not the
    file text -- a lowercase helper name or a private (leading-underscore) constant added to the
    module must not move the digest, and the digest must be stable across repeated calls."""
    before = thresholds_digest()
    monkeypatch.setattr(thresholds_module, "_PRIVATE", Decimal("999"), raising=False)
    monkeypatch.setattr(thresholds_module, "lowercase_name", Decimal("999"), raising=False)
    after = thresholds_digest()
    assert before == after
    assert thresholds_digest() == thresholds_digest()  # stable across repeated calls


def test_digest_includes_trading_days_per_year(monkeypatch: pytest.MonkeyPatch) -> None:
    """TRADING_DAYS_PER_YEAR is not a threshold, but it silently rescales T_MOVE -- the digest
    must move if it changes."""
    before = thresholds_digest()
    monkeypatch.setattr(thresholds_module, "TRADING_DAYS_PER_YEAR", 250)
    after = thresholds_digest()
    assert before != after


def _write_lock(repo: Path, versions: list[tuple[str, str]]) -> None:
    payload = {
        "_readme": "APPEND ONLY.",
        "versions": [
            {"ruleset_ver": ver, "thresholds_sha256": digest, "note": "n"}
            for ver, digest in versions
        ],
    }
    lock_path = repo / "engine" / "triggers" / "ruleset_lock.json"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")


def _commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


def test_verify_append_only_catches_an_edited_entry(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_lock(scratch_repo, [("1.0.0", "a" * 64), ("1.1.0", "b" * 64)])
    base = _commit_all(scratch_repo, "base")

    # Edit an EXISTING entry's digest -- must be caught.
    _write_lock(scratch_repo, [("1.0.0", "c" * 64), ("1.1.0", "b" * 64)])
    head = _commit_all(scratch_repo, "edit existing entry")
    problems = verify_append_only(base, head)
    assert problems
    assert any("1.0.0" in problem for problem in problems)

    # Reset and instead APPEND a new entry -- must report nothing.
    git(scratch_repo, "reset", "--hard", base)
    _write_lock(
        scratch_repo, [("1.0.0", "a" * 64), ("1.1.0", "b" * 64), ("1.2.0", "d" * 64)]
    )
    head2 = _commit_all(scratch_repo, "append new entry")
    assert verify_append_only(base, head2) == []


def test_verify_append_only_catches_a_removed_entry(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(scratch_repo)
    _write_lock(scratch_repo, [("1.0.0", "a" * 64), ("1.1.0", "b" * 64)])
    base = _commit_all(scratch_repo, "base")

    _write_lock(scratch_repo, [("1.1.0", "b" * 64)])  # 1.0.0 dropped
    head = _commit_all(scratch_repo, "drop entry")
    problems = verify_append_only(base, head)
    assert problems
    assert any("missing" in problem for problem in problems)


def test_verify_append_only_tolerates_file_not_existing_at_base(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(scratch_repo)
    base = git(scratch_repo, "rev-parse", "HEAD").strip()
    _write_lock(scratch_repo, [("1.0.0", "a" * 64)])
    head = _commit_all(scratch_repo, "add lock file")
    assert verify_append_only(base, head) == []
