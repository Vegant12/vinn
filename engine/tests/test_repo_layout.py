"""STATE-01 / STATE-09: assert the blueprint §4 repository layout exists on disk.

Resolves the repo root relative to this file so the test works from any cwd.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Blueprint §4 directories, updated 2026-08-07 (RESEARCH §L.7): includes
# `watchlist/`; does NOT include a `universe/watchlist.yml` file (superseded).
EXPECTED_DIRECTORIES = [
    "policy",
    "policy/rubrics",
    "universe",
    "positions",
    "watchlist",
    "analysis",
    "reports/daily",
    "reports/weekly",
    "reports/earnings",
    "reports/calibration",
    "engine",
    "engine/ingest",
    "engine/indicators",
    "engine/triggers",
    "engine/risk",
    "engine/tests",
    "engine/tests/fixtures",
    # Phase 8 deviation from blueprint §4's `mcp/`: a top-level package named `mcp` shadows
    # the installed MCP SDK (site-packages/mcp/, a fastmcp dependency) whenever the repo root
    # is on sys.path[0] -- which is exactly what `python -m mcp.idx_data.server` does. The
    # symptom is a misleading ImportError("FastMCP server support is not installed").
    # Verified during 08 planning; the rename is required for the servers to run at all.
    "mcp_servers/idx_data",
    "mcp_servers/idx_journal",
    "infra",
    "ledger",
    "scripts/hooks",
    ".claude/agents",
    ".github/workflows",
]


@pytest.mark.parametrize("relative_dir", EXPECTED_DIRECTORIES)
def test_blueprint_directories_exist(relative_dir: str) -> None:
    path = REPO_ROOT / relative_dir
    assert path.is_dir(), f"missing blueprint §4 directory: {relative_dir}"


def test_watchlist_dir_is_tracked() -> None:
    """STATE-09: watchlist/ must exist AND be tracked in git (not just present
    in an untracked local working copy), so a fresh clone still has it and
    plan 01-07's validator does not hard-fail on a missing directory."""
    watchlist_dir = REPO_ROOT / "watchlist"
    assert watchlist_dir.is_dir(), "watchlist/ directory does not exist"

    result = subprocess.run(
        ["git", "ls-files", "watchlist/"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    tracked_files = [line for line in result.stdout.splitlines() if line.strip()]
    assert tracked_files, "watchlist/ exists locally but has no tracked files (git ls-files empty)"


def test_superseded_universe_watchlist_absent() -> None:
    """Negative guard (RESEARCH §L.7 / T-01-57): universe/watchlist.yml is
    superseded by watchlist/*.md (D-24). A second holdings list would be a
    dual-write, which CLAUDE.md forbids outright."""
    stale_path = REPO_ROOT / "universe" / "watchlist.yml"
    assert not stale_path.exists(), (
        "universe/watchlist.yml is superseded by watchlist/*.md (D-24, RESEARCH L.7); "
        "a second holdings list is a dual-write"
    )
