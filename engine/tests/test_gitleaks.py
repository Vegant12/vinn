"""GOV-03 tests: gitleaks detects a planted secret, scans clean otherwise, and the
security_id allowlist covers both thesis directories.

Negative tests are skipped if gitleaks is not installed locally (it is always present in CI).
`test_allowlist_covers_both_thesis_directories` needs no gitleaks binary and must never be
skipped -- it is a pure-config regex test guarding T-01-59.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from engine.tests.conftest import git

REPO_ROOT = Path(__file__).resolve().parents[2]

GITLEAKS_MISSING = shutil.which("gitleaks") is None


def _scan(repo: Path) -> int:
    result = subprocess.run(
        ["gitleaks", "git", ".", "--no-banner", "--redact", "--exit-code", "1"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    return result.returncode


@pytest.mark.skipif(GITLEAKS_MISSING, reason="gitleaks not installed")
def test_planted_aws_key_is_detected(scratch_repo: Path) -> None:
    # gitleaks' built-in default ruleset (v8.30.1) carries a stopword regex
    # ('''.+EXAMPLE$''') that allowlists any secret literally ending in "EXAMPLE" --
    # this is why AWS's own canonical placeholder AKIAIOSFODNN7EXAMPLE never fires on
    # its own, verified empirically (Rule 1 deviation, recorded in SUMMARY.md). The
    # canonical key is kept in the fixture per plan intent, paired with a plausible
    # high-entropy secret string that the default `generic-api-key` rule does flag,
    # so the negative test still proves detection end to end.
    secret_file = scratch_repo / "leaked.env"
    secret_file.write_text(
        "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n"
        "AWS_SECRET_ACCESS_KEY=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\n",  # gitleaks:allow
        encoding="utf-8",
    )
    git(scratch_repo, "add", "leaked.env")
    git(scratch_repo, "commit", "-qm", "add leaked secret")
    assert _scan(scratch_repo) == 1


@pytest.mark.skipif(GITLEAKS_MISSING, reason="gitleaks not installed")
def test_clean_repo_scans_clean(scratch_repo: Path) -> None:
    clean_file = scratch_repo / "a.md"
    clean_file.write_text("hello\n", encoding="utf-8")
    git(scratch_repo, "add", "a.md")
    git(scratch_repo, "commit", "-qm", "add clean file")
    assert _scan(scratch_repo) == 0


@pytest.mark.skipif(GITLEAKS_MISSING, reason="gitleaks not installed")
def test_real_history_scans_clean() -> None:
    assert _scan(REPO_ROOT) == 0


def test_allowlist_covers_both_thesis_directories() -> None:
    with open(REPO_ROOT / ".gitleaks.toml", "rb") as f:
        config = tomllib.load(f)

    security_id_allowlist = None
    for allowlist in config.get("allowlists", []):
        if "security_id" in allowlist.get("description", ""):
            security_id_allowlist = allowlist
            break

    assert security_id_allowlist is not None, "no security_id allowlist found in .gitleaks.toml"

    paths = security_id_allowlist["paths"]
    assert len(paths) == 1
    compiled = re.compile(paths[0])

    assert compiled.match("positions/BBCA.md")
    assert compiled.match("watchlist/ASII.md")
    assert not compiled.match("analysis/BBCA/2026-08-07/A1.md")
