"""Live-database and live-artifact assertions that Phase 6's ROADMAP success criteria hold against
whatever has actually been produced. Every test carries the `integration` marker and SKIPS (never
fails) when its input is absent -- this file is harmless before scripts/daily_engine.py has ever
been run, and load-bearing after it has.

Deliberately NOT conftest.py's pg_conn fixture: that fixture truncates every fact table on
teardown, which would destroy real trigger/risk history. live_conn below is read-mostly, exactly
as in test_phase5_coverage.py and test_phase3_coverage.py.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest
from pydantic import ValidationError

from engine.brief.gaps import STRUCTURAL_FIELD_PREFIXES
from engine.etl.db import SCHEMA_PATH
from engine.ledger import store
from engine.ledger.store import graded_count, load_conviction_scale, read_predictions
from engine.schema.override import OverrideEntryAdapter
from engine.schema.trigger import TRIGGER_IDS

REPO_ROOT = Path(__file__).resolve().parents[2]
DAILY_DIR = REPO_ROOT / "reports" / "daily"
SCORECARD_PATH = REPO_ROOT / "reports" / "scorecard.md"
OVERRIDES_PATH = REPO_ROOT / "ledger" / "overrides.jsonl"

STANDING_SECTIONS: tuple[str, ...] = (
    "## Market",
    "## Decisions needed",
    "## Triggered — no action",
    "## Risk",
    "## Corporate actions",
    "## Predictions matured",
    "## Data gaps",
)


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


def _daily_briefs() -> list[Path]:
    if not DAILY_DIR.is_dir():
        return []
    return sorted(DAILY_DIR.glob("*.md"))


# ---------------------------------------------------------------------------
# Criterion 1 -- a trading-date run writes and commits a complete, self-contained,
# zero-token brief; a rerun overwrites rather than duplicating.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_criterion_1_every_brief_has_the_gov05_header(
    live_conn: psycopg.Connection[Any],
) -> None:
    """ROADMAP Phase 6 criterion 1: every produced brief carries GOV-05's header block."""
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    for path in briefs:
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[0] == "---", f"{path}: first line is not '---'"
        header = "\n".join(lines[:6])
        assert "model_version: deterministic" in header, f"{path}: missing model_version"
        assert "pipeline: daily-brief" in header, f"{path}: missing pipeline"


@pytest.mark.integration
def test_criterion_1_every_brief_filename_is_a_real_trading_day(
    live_conn: psycopg.Connection[Any],
) -> None:
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    for path in briefs:
        day = dt.date.fromisoformat(path.stem)
        row = live_conn.execute(
            "SELECT 1 FROM trading_days WHERE ts = %(day)s", {"day": day}
        ).fetchone()
        assert row is not None, f"{path}: {day.isoformat()} is not in trading_days"


@pytest.mark.integration
def test_criterion_1_at_most_one_brief_per_date() -> None:
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    stems = [path.stem for path in briefs]
    assert len(stems) == len(set(stems)), "reports/daily/ holds more than one file for a date"


# ---------------------------------------------------------------------------
# Criterion 2 -- the quiet-day form is complete and self-contained: every standing
# section renders.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_criterion_2_every_brief_contains_all_seven_standing_sections() -> None:
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    for path in briefs:
        text = path.read_text(encoding="utf-8")
        for heading in STANDING_SECTIONS:
            assert heading in text, f"{path}: missing standing section {heading!r}"


# ---------------------------------------------------------------------------
# Criterion 3 -- structural fields (T_COMMODITY, ownership.*/vendor.*) are never rendered.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_criterion_3_no_brief_renders_a_structural_field_or_t_commodity() -> None:
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    for path in briefs:
        text = path.read_text(encoding="utf-8")
        assert "T_COMMODITY" not in text, f"{path}: T_COMMODITY is structural and inert (D-12)"
        for prefix in STRUCTURAL_FIELD_PREFIXES:
            assert prefix not in text, f"{path}: structural field prefix {prefix!r} rendered"


# ---------------------------------------------------------------------------
# Criterion 4 -- reports/scorecard.md regenerates daily and its graded count matches the
# ledger; the UNCALIBRATED banner is present iff graded < threshold.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_criterion_4_scorecard_exists_and_carries_its_pipeline_header() -> None:
    if not SCORECARD_PATH.exists():
        pytest.skip("reports/scorecard.md does not exist yet")

    text = SCORECARD_PATH.read_text(encoding="utf-8")
    assert "pipeline: scorecard" in text


@pytest.mark.integration
def test_criterion_4_scorecard_graded_count_matches_the_ledger() -> None:
    if not SCORECARD_PATH.exists():
        pytest.skip("reports/scorecard.md does not exist yet")

    rows = read_predictions()
    expected_graded = graded_count(rows)
    text = SCORECARD_PATH.read_text(encoding="utf-8")
    assert f"| Graded (matured) | {expected_graded} |" in text


@pytest.mark.integration
def test_criterion_4_uncalibrated_banner_matches_the_threshold() -> None:
    if not SCORECARD_PATH.exists():
        pytest.skip("reports/scorecard.md does not exist yet")

    rows = read_predictions()
    scale = load_conviction_scale()
    expected_graded = graded_count(rows)
    text = SCORECARD_PATH.read_text(encoding="utf-8")

    if expected_graded < scale.uncalibrated_until_graded:
        assert "**UNCALIBRATED**" in text
    else:
        assert "**UNCALIBRATED**" not in text


# ---------------------------------------------------------------------------
# Criterion 5 -- every override is a real, reasoned decision, never a suppression.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_criterion_5_every_override_validates_with_a_non_blank_reason() -> None:
    if not OVERRIDES_PATH.exists():
        pytest.skip("ledger/overrides.jsonl does not exist yet")

    lines = [
        line for line in OVERRIDES_PATH.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if not lines:
        pytest.skip("ledger/overrides.jsonl is empty")

    for lineno, line in enumerate(lines, start=1):
        obj = json.loads(line)
        try:
            entry = OverrideEntryAdapter.validate_python(obj)
        except ValidationError as exc:
            pytest.fail(f"ledger/overrides.jsonl:{lineno}: schema validation failed: {exc}")
        assert entry.reason.strip(), f"ledger/overrides.jsonl:{lineno}: blank reason"


# ---------------------------------------------------------------------------
# BRIEF-09 -- a RATING CHANGE REFUSED block names a real trigger id.
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_a_rating_change_refused_block_names_a_real_trigger_id() -> None:
    briefs = _daily_briefs()
    if not briefs:
        pytest.skip("reports/daily/ is empty -- scripts/daily_engine.py has not been run yet")

    found_a_block = False
    for path in briefs:
        text = path.read_text(encoding="utf-8")
        if "RATING CHANGE REFUSED" not in text:
            continue
        idx = text.index("RATING CHANGE REFUSED")
        block = text[idx:]
        next_heading = block.find("\n## ", 1)
        if next_heading != -1:
            block = block[:next_heading]
        found_a_block = True
        assert any(trigger_id in block for trigger_id in TRIGGER_IDS), (
            f"{path}: a RATING CHANGE REFUSED block names no id from TRIGGER_IDS"
        )

    if not found_a_block:
        pytest.skip("no brief currently contains a RATING CHANGE REFUSED block")


def test_store_module_is_importable_without_a_running_daemon() -> None:
    """A trivial non-integration smoke test: `engine.ledger.store`'s module-level constants
    used throughout this file import cleanly with no database and no filesystem side effect --
    keeps this coverage file from being 100% skip-only when nothing has been run yet."""
    assert store.LEDGER_PATH.name == "predictions.jsonl"
    assert store.CONVICTION_SCALE_PATH.name == "conviction-scale.yml"
