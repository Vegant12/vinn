"""Tests for engine/analysis/budget.py -- PIPE-15's token-budget gate.

All offline: no network, no database, no subprocess. `test_load_ceilings_against_real_ips`
reads the real committed `policy/IPS.md`; every other test builds a `tmp_path` copy so the
negative cases never touch the real file.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from engine.analysis.budget import (
    DEFAULT_PATH,
    BudgetCeilings,
    BudgetExceeded,
    LlmCeilingError,
    assert_budget_available,
    assert_run_within_ceiling,
    load_ceilings,
    trailing_month_tokens,
)
from engine.schema.run_log import RunLogRow

JAKARTA = ZoneInfo("Asia/Jakarta")

REAL_IPS_PATH = Path(__file__).resolve().parents[2] / "policy" / "IPS.md"


def _dt(day: dt.date, hour: int = 17) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, 0, tzinfo=JAKARTA)


def _run_row(*, date: dt.date, token_usage: int) -> RunLogRow:
    return RunLogRow(
        schema_version=1,
        date=date,
        started_at=_dt(date, 17),
        finished_at=_dt(date, 18),
        duration_s=3600.0,
        status="OK",
        token_usage=token_usage,
    )


MINIMAL_SECTION = """## LLM Run Ceilings

**As of:** 2026-08-25
**Monthly token ceiling:** 6,000,000 tokens
**Per-run token ceiling:** 600,000 tokens
**Per-agent token ceiling:** 100,000 tokens
**Per-agent USD circuit-breaker:** $1.50
"""


def _write_ips(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "IPS.md"
    path.write_text(body, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Test 1
# ---------------------------------------------------------------------------


def test_load_ceilings_against_real_ips() -> None:
    # Revised by plan 09-07 (Spike 3): the a-tier probe measured 174,889 tokens of real
    # MCP-connection overhead on the production host, exceeding the 70,000-token assumption
    # the 09-04 derivation was built on. per_agent = ceil((174889+30000)/10000)*10000 = 210,000;
    # per_run = 6x; monthly = 10x. See policy/IPS.md's "Revised 2026-08-26" paragraph and
    # .planning/phases/09-analysis-pipeline/09-SPIKE3.md for the full derivation.
    ceilings = load_ceilings(REAL_IPS_PATH)

    assert ceilings.monthly_tokens == 12_600_000
    assert ceilings.per_run_tokens == 1_260_000
    assert ceilings.per_agent_tokens == 210_000
    assert ceilings.per_agent_usd == 1.50
    assert ceilings.as_of == dt.date(2026, 8, 26)


def test_default_path_points_at_policy_ips() -> None:
    assert Path("policy/IPS.md") == DEFAULT_PATH


# ---------------------------------------------------------------------------
# Test 2
# ---------------------------------------------------------------------------


def test_missing_heading_raises_llm_ceiling_error(tmp_path: Path) -> None:
    path = _write_ips(tmp_path, "## Some Other Section\n\nnothing relevant here\n")

    with pytest.raises(LlmCeilingError, match="LLM Run Ceilings"):
        load_ceilings(path)


# ---------------------------------------------------------------------------
# Test 3
# ---------------------------------------------------------------------------


def test_missing_monthly_line_raises_llm_ceiling_error(tmp_path: Path) -> None:
    body = """## LLM Run Ceilings

**As of:** 2026-08-25
**Per-run token ceiling:** 600,000 tokens
**Per-agent token ceiling:** 100,000 tokens
**Per-agent USD circuit-breaker:** $1.50
"""
    path = _write_ips(tmp_path, body)

    with pytest.raises(LlmCeilingError, match="Monthly token ceiling"):
        load_ceilings(path)


# ---------------------------------------------------------------------------
# Test 4
# ---------------------------------------------------------------------------


def test_section_slice_ignores_neighbouring_as_of(tmp_path: Path) -> None:
    body = f"""## Neighbour Section

**As of:** 2020-01-01

{MINIMAL_SECTION}
## Next Section

**As of:** 1999-01-01
"""
    path = _write_ips(tmp_path, body)

    ceilings = load_ceilings(path)

    assert ceilings.as_of == dt.date(2026, 8, 25)


# ---------------------------------------------------------------------------
# Test 5 / 6
# ---------------------------------------------------------------------------


def test_trailing_month_tokens_excludes_previous_and_future_month(tmp_path: Path) -> None:
    as_of = dt.date(2026, 8, 25)
    rows = (
        _run_row(date=dt.date(2026, 7, 31), token_usage=999_999),  # previous month: excluded
        _run_row(date=dt.date(2026, 8, 1), token_usage=100_000),
        _run_row(date=dt.date(2026, 8, 25), token_usage=200_000),
        _run_row(date=dt.date(2026, 8, 26), token_usage=999_999),  # after as_of: excluded
    )

    assert trailing_month_tokens(rows, as_of=as_of) == 300_000


def test_trailing_month_tokens_empty_log_returns_zero() -> None:
    assert trailing_month_tokens((), as_of=dt.date(2026, 8, 25)) == 0


# ---------------------------------------------------------------------------
# Test 7 / 8 / 9
# ---------------------------------------------------------------------------


def _ceilings(**overrides: object) -> BudgetCeilings:
    defaults: dict[str, object] = {
        "monthly_tokens": 6_000_000,
        "per_run_tokens": 600_000,
        "per_agent_tokens": 100_000,
        "per_agent_usd": 1.50,
        "as_of": dt.date(2026, 8, 25),
    }
    defaults.update(overrides)
    return BudgetCeilings(**defaults)  # type: ignore[arg-type]


def test_assert_budget_available_raises_when_already_at_ceiling() -> None:
    ceilings = _ceilings(monthly_tokens=1_000_000)
    rows = (_run_row(date=dt.date(2026, 8, 1), token_usage=1_000_000),)

    with pytest.raises(BudgetExceeded, match="aborting before any subprocess is spawned"):
        assert_budget_available(rows, as_of=dt.date(2026, 8, 25), ceilings=ceilings)


def test_assert_budget_available_raises_when_run_could_not_be_afforded_to_completion() -> None:
    ceilings = _ceilings(monthly_tokens=1_000_000, per_run_tokens=600_000)
    rows = (_run_row(date=dt.date(2026, 8, 1), token_usage=500_000),)

    with pytest.raises(BudgetExceeded):
        assert_budget_available(rows, as_of=dt.date(2026, 8, 25), ceilings=ceilings)


def test_assert_budget_available_returns_none_with_headroom() -> None:
    ceilings = _ceilings(monthly_tokens=6_000_000, per_run_tokens=600_000)
    rows = (_run_row(date=dt.date(2026, 8, 1), token_usage=100_000),)

    assert assert_budget_available(rows, as_of=dt.date(2026, 8, 25), ceilings=ceilings) is None


# ---------------------------------------------------------------------------
# Test 10
# ---------------------------------------------------------------------------


def test_assert_run_within_ceiling_raises_over_per_run_ceiling() -> None:
    ceilings = _ceilings(per_run_tokens=600_000)

    with pytest.raises(BudgetExceeded, match="per-run ceiling"):
        assert_run_within_ceiling(650_000, ceilings=ceilings)


def test_assert_run_within_ceiling_returns_none_under_ceiling() -> None:
    ceilings = _ceilings(per_run_tokens=600_000)

    assert assert_run_within_ceiling(1_000, ceilings=ceilings) is None


# ---------------------------------------------------------------------------
# Test 11
# ---------------------------------------------------------------------------


def test_budget_exceeded_and_llm_ceiling_error_are_distinct_types() -> None:
    assert not issubclass(BudgetExceeded, LlmCeilingError)
    assert not issubclass(LlmCeilingError, BudgetExceeded)
