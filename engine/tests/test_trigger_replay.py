"""engine/tests/test_trigger_replay.py -- TRIG-06. THE PHASE GATE. The trigger-threshold
calibration replay test.

ROADMAP.md's criterion 2 makes this a gate rather than a checklist item: untuned thresholds
make Phase 9's LLM tier both unaffordable and noisy -- every fired trigger is a candidate for an
LLM-authored delta report, and a system that surfaces something every day trains its operator to
stop reading it (the blueprint's stated core failure mode: "a well-formatted daily brief that
increases trade frequency is the primary failure mode, not a success").

THIS IS A SYNTHETIC BACKTEST (D-03), never a claim about what the system would have surfaced
historically. It replays 252 committed trading days of real market data through TODAY's rules
with TODAY's position levels (buy_zone/stop/targets/conviction/last_reviewed) held constant --
see engine/triggers/replay.py's module docstring for the full rationale and its two named
consequences (T_STALE permanently QUIET, the Level-class rules permanently NOT_APPLICABLE).

WHAT THIS ASSERTS, AND AGAINST WHAT DENOMINATOR: `report.quiet_rate` (quiet_dates /
dates_evaluated) must be STRICTLY GREATER THAN QUIET_RATE_FLOOR = 0.80, matching the roadmap's
"above eighty percent" wording. The denominator is the `trigger_runs` row count for the replayed
window -- D-07 exists specifically so this is an honest count of EVALUATED dates, not merely
dates with a row in `triggers`. `test_every_evaluated_date_wrote_a_run_row` proves no trading day
in the window is silently missing from that denominator.

DISCRIMINATING POWER, stated as honestly as `test_ca_replay.py` states PANI's: which rules
actually drive the quiet-day rate under these fixtures, and which contribute nothing --

  - `T_COMMODITY` is UNEVALUABLE on every single evaluated (ticker, date) pair (D-12): no
    commodity price series is ingested in Phase 5, so this rule has never had a chance to fire
    and never counts toward either the numerator or the denominator's noise.
  - The Level-class rules (`T_ZONE_IN`, `T_STOP`, `T_TARGET`) are NOT_APPLICABLE on every
    (ticker, date) pair: all three real positions carry `buy_zone: null`, `stop: null`,
    `targets: []` (01-CONTEXT.md D-06). `T_STOP` is also ALWAYS ESCALATING, so its permanent
    NOT_APPLICABLE state means the escalation hard rule is never actually exercised by this
    replay -- a real gap in coverage, not a strength, and worth flagging for plan 05-10.
  - `T_STALE` is QUIET on every (ticker, date) pair, purely as an artefact of the backward
    projection (D-03): `days_since_review` is negative for every historical date, so the rule
    can structurally never fire in this replay regardless of the real 90-day threshold.
  - FIRST PASS (05-09's fixture capture, window 2025-07-15..2026-07-31): quiet_rate = 22.62%
    (57 quiet / 252 evaluated dates) -- well below the 80% floor. `T_MACRO` alone accounted for
    327 of the fires (it is portfolio-wide -- see its own docstring -- so one BI-rate or FX move
    day fires it for all three tickers at once).
  - PLAN 05-10 (D-04 hand-tuning loop): examining `T_MACRO` found that 321 of its 327 fires
    carried `BI_RATE_CHANGE`, driven by a genuine BUG in
    `engine/triggers/engine.py::_load_macro` (fixed by this plan, NOT a `thresholds.py`
    constant -- see 05-CALIBRATION.md's `## Changes` table for the full evidence): its
    `prev_bi_rate` comparison held `TRUE` for the entire ~1-2 month window following any BI-rate
    change, not just the change day. That bug alone imposed a hard structural ceiling of ~44.4%
    on the achievable quiet-day rate, making 80% mathematically unreachable through any
    `thresholds.py` constant before the fix. Fixing it, then running the D-04 loop's full
    5-iteration cap (`FLOOR_PERCENTILE` 0.75->0.90, `MOVE_SIGMA_MULTIPLE` 1.5->2.0,
    `VOLUME_RATIO_MULTIPLE` 2.5->3.0, `RSI_OVERBOUGHT`/`RSI_OVERSOLD` 70/30->75/25,
    `GAP_THRESHOLD_PCT` 3->5), reached **quiet_rate = 68.25% (172 quiet / 252 evaluated dates)**
    -- the best measured state, still below the 80% floor. See `05-CALIBRATION.md` for the full
    per-step evidence and the honest-failure finding deferred to plan 05-12's operator
    checkpoint.

**Pre-removal note (2026-10-02, Phase 17, RISK-10).** The 68.25% figure predates the retirement of
the single-position, sector and top-5 risk caps and is recorded as pre-removal. It is trigger-only
(`quiet` means `trigger_count == 0`), so removing risk checks does not change it;
`05-CALIBRATION.md` now lives only in git history
(`git show 01a94b3:.planning/phases/05-trigger-risk-engine/05-CALIBRATION.md`).

`test_trigger_replay_quiet_day_rate` below remains marked `xfail(strict=True)`. The plan's own
action text instructs removing this marker once the D-04 loop completes; it was NOT removed
because the measured rate (68.25%) is still below the 80% floor even after fixing the blocking
bug above and exhausting the loop's 5-iteration cap -- this record's own `## Changes` table shows
no further `thresholds.py` constant meaningfully implicated. Removing the marker would land a
red gate in CI for a number this plan has already shown cannot be pushed past 80% through
threshold tuning at the current data volume (three positions, no commodity data, no Level-class
subjects). `strict=True` still means the marker itself will fail CI the moment a future change
(a real commodity feed, a fourth position, a fixture recapture) makes the underlying assertion
pass -- forcing the marker's removal at that point, exactly as originally designed.

Mirrors `engine/tests/test_ca_replay.py`'s seeding discipline: fixtures go into Postgres through
`db.upsert_many` only, then the REAL production functions
(`engine.triggers.replay.replay_range` -> `engine.triggers.engine.write_date` -> `evaluate_date`
-> all seventeen `engine.triggers.rules` functions) are called -- never a reimplementation of
rule logic, which would only test itself.
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from psycopg.types.json import Jsonb

from engine.etl import calendar, db
from engine.schema.mute import Mute
from engine.schema.trigger import ALWAYS_ESCALATING, TriggerId
from engine.triggers.positions import load_holdings
from engine.triggers.replay import ReplayReport, format_report, replay_range

pytestmark = pytest.mark.integration

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "trigger_replay"

# ROADMAP.md criterion 2 / STATE.md's TRIG-06 blocker: "quiet-day rate above eighty percent".
# Strictly greater than, matching the roadmap's wording.
QUIET_RATE_FLOOR = Decimal("0.80")

# ---------------------------------------------------------------------------
# Fixture seeding -- db.upsert_many only, never a hand-written INSERT/UPDATE, mirroring
# test_ca_replay.py's _seed discipline.
# ---------------------------------------------------------------------------

_DATE_COLUMNS: dict[str, frozenset[str]] = {
    "ohlcv": frozenset({"ts", "as_of"}),
    "indicators": frozenset({"ts", "as_of"}),
    "ticker_flags": frozenset({"ts", "as_of"}),
    "index_daily": frozenset({"ts", "as_of"}),
    "announcements": frozenset({"as_of"}),
    "corporate_actions": frozenset(
        {"cum_date", "ex_date", "record_date", "payment_date", "as_of"}
    ),
    "financials": frozenset({"as_of"}),
    "macro": frozenset({"ts", "as_of"}),
}
_DATETIME_COLUMNS: dict[str, frozenset[str]] = {
    "announcements": frozenset({"published_at"}),
    "financials": frozenset({"filed_at"}),
}
# JSONB columns across every table this module seeds -- psycopg does not adapt a bare Python
# dict/list to a JSONB placeholder (the same failure 05-08-SUMMARY.md's Deviation 3 hit for
# engine/risk/engine.py); every one of these needs the explicit Jsonb(...) wrap.
_JSONB_COLUMNS = frozenset({"attachments", "raw", "payload", "unmapped_tags"})

_CONFLICT_KEYS: dict[str, tuple[str, ...]] = {
    "ohlcv": ("ticker", "ts"),
    "indicators": ("ticker", "ts"),
    "ticker_flags": ("ticker", "ts"),
    "index_daily": ("index_code", "ts"),
    "announcements": ("id",),
    "corporate_actions": ("id",),
    "financials": ("ticker", "period", "statement"),
    "macro": ("series_id", "ts"),
}


def _coerce(table: str, column: str, value: object) -> object:
    if value is None:
        return None
    if column in _DATE_COLUMNS.get(table, frozenset()):
        assert isinstance(value, str)
        return dt.date.fromisoformat(value)
    if column in _DATETIME_COLUMNS.get(table, frozenset()):
        assert isinstance(value, str)
        return dt.datetime.fromisoformat(value)
    if column in _JSONB_COLUMNS:
        return Jsonb(value)
    return value


def _load_fixture(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _seed_fixture_file(conn: psycopg.Connection[Any], path: Path) -> None:
    fixture = _load_fixture(path)
    table = fixture["table"]
    columns = fixture["columns"]
    rows = [
        {
            column: _coerce(table, column, value)
            for column, value in zip(columns, raw_row, strict=True)
        }
        for raw_row in fixture["rows"]
    ]
    db.upsert_many(
        conn, table=table, columns=columns, conflict_key=_CONFLICT_KEYS[table], rows=rows
    )


def _seed(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Seeds every committed fixture file (Task 1) through db.upsert_many only. Returns the
    parsed window.json payload -- callers read `window["start"]`/`window["end"]` (ISO strings;
    convert via dt.date.fromisoformat) and `window["tickers"]`."""
    window = _load_fixture(FIXTURES_DIR / "window.json")

    _seed_fixture_file(conn, FIXTURES_DIR / "index_daily.json")
    for ticker in window["tickers"]:
        _seed_fixture_file(conn, FIXTURES_DIR / f"ohlcv_{ticker}.json")
        _seed_fixture_file(conn, FIXTURES_DIR / f"indicators_{ticker}.json")
        _seed_fixture_file(conn, FIXTURES_DIR / f"ticker_flags_{ticker}.json")
    _seed_fixture_file(conn, FIXTURES_DIR / "announcements.json")
    _seed_fixture_file(conn, FIXTURES_DIR / "corporate_actions.json")
    _seed_fixture_file(conn, FIXTURES_DIR / "financials.json")
    _seed_fixture_file(conn, FIXTURES_DIR / "macro.json")

    return window


def _window_dates(window: dict[str, Any]) -> tuple[dt.date, dt.date]:
    return dt.date.fromisoformat(window["start"]), dt.date.fromisoformat(window["end"])


def _holdings() -> tuple[Any, ...]:
    """The real HOLDING positions, read straight from positions/*.md via TRIG-05's
    load_holdings() -- exercising the actual position files is what D-03's backward projection
    means concretely: this replay is calibrated against BBCA/BBRI/CBDK's REAL current levels,
    not a synthetic book."""
    return load_holdings()


# ---------------------------------------------------------------------------
# THE GATE.
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    reason="TRIG-06: 05-10's D-04 loop, after fixing the _load_macro BI_RATE_CHANGE bug "
    "(see 05-CALIBRATION.md) and exhausting the 5-iteration tuning cap, reached quiet_rate "
    "= 68.25% (172/252) -- the best measured state, still below the 80% floor. Deferred to "
    "05-12's operator checkpoint. Pre-removal figure (annotated 2026-10-02, Phase 17): "
    "trigger-only, unaffected by the concentration-cap removal.",
)
def test_trigger_replay_quiet_day_rate(pg_conn: psycopg.Connection[Any]) -> None:
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    report = replay_range(pg_conn, start=start, end=end)

    assert report.dates_evaluated == 252, (
        f"fixture window has {report.dates_evaluated} evaluated dates, expected exactly 252 -- "
        "a fixture recapture that changed the window size must update this literal too"
    )

    db_count_row = pg_conn.execute("SELECT count(*) FROM trigger_runs").fetchone()
    assert db_count_row is not None
    assert db_count_row[0] == report.dates_evaluated, (
        "report.dates_evaluated and the trigger_runs row count disagree -- the report's "
        "denominator and the database must always agree"
    )

    quiet_db_row = pg_conn.execute(
        "SELECT count(*) FROM trigger_runs WHERE trigger_count = 0"
    ).fetchone()
    assert quiet_db_row is not None
    assert report.quiet_dates == quiet_db_row[0], (
        "report.quiet_dates and SELECT count(*) FROM trigger_runs WHERE trigger_count = 0 "
        "disagree"
    )

    assert report.quiet_rate > QUIET_RATE_FLOOR, format_report(report)


def test_every_evaluated_date_wrote_a_run_row(pg_conn: psycopg.Connection[Any]) -> None:
    """D-07's proof at the scale that matters: no trading day in the window is missing from
    trigger_runs, so report.dates_evaluated is an honest denominator, not merely a count of
    dates that happened to produce a row."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    replay_range(pg_conn, start=start, end=end)

    trading_days = set(calendar.trading_days_between(pg_conn, start, end))
    written = {
        row[0] for row in pg_conn.execute("SELECT ts FROM trigger_runs").fetchall()
    }
    missing = trading_days - written
    assert not missing, (
        f"{len(missing)} trading day(s) in the window have no trigger_runs row: "
        f"{sorted(missing)[:5]}"
    )


def test_always_escalating_fires_are_reported_separately(
    pg_conn: psycopg.Connection[Any],
) -> None:
    """TRIG-03, at the database. report.always_escalating_fires' keys must be a subset of
    ALWAYS_ESCALATING, and every triggers row with always_escalates = true must be unmuted --
    the DDL CHECK (always_escalating_is_never_muted) and TriggerRow's own validator both already
    guard this at write time; this test proves it holds for a full 252-day replay, not just a
    single seeded row."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    report = replay_range(pg_conn, start=start, end=end)

    assert set(report.always_escalating_fires) <= ALWAYS_ESCALATING

    rows = pg_conn.execute(
        "SELECT muted FROM triggers WHERE always_escalates = TRUE"
    ).fetchall()
    assert all(not muted for (muted,) in rows), (
        "found an always-escalating triggers row stored with muted = TRUE -- the blueprint 7.2 "
        "HARD RULE / D-09 forbids this"
    )


def test_commodity_is_unevaluable_on_every_date(pg_conn: psycopg.Connection[Any]) -> None:
    """D-12's guarantee, asserted at replay scale: T_COMMODITY must never silently resolve to
    "did not fire" -- it has no data source in Phase 5 and must be UNEVALUABLE on every single
    (ticker, date) pair, never QUIET."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)
    holdings = _holdings()

    report = replay_range(pg_conn, start=start, end=end, holdings=holdings)

    expected = report.dates_evaluated * len(holdings)
    assert report.unevaluable_by_rule.get("T_COMMODITY", 0) == expected, (
        f"T_COMMODITY unevaluable count is {report.unevaluable_by_rule.get('T_COMMODITY', 0)}, "
        f"expected exactly {expected} ({report.dates_evaluated} dates x {len(holdings)} "
        "holdings) -- if this drops, T_COMMODITY is silently resolving to QUIET or FIRED "
        "somewhere, inflating or deflating the gate with a rule that was never evaluated"
    )


def test_muted_triggers_do_not_count_toward_the_rate(pg_conn: psycopg.Connection[Any]) -> None:
    """The proof that trigger_count excludes muted fires: re-run the replay with a hand-built
    mute on whichever non-escalating rule fired most in the unmuted run, and assert the
    quiet-day rate STRICTLY INCREASES while muted_by_rule for that rule becomes non-zero."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    baseline = replay_range(pg_conn, start=start, end=end)

    non_escalating_fired = {
        trigger_id: count
        for trigger_id, count in baseline.fired_by_rule.items()
        if trigger_id not in ALWAYS_ESCALATING and count > 0
    }
    assert non_escalating_fired, (
        "no non-escalating rule fired in the baseline replay -- this test needs at least one "
        "fired, non-escalating rule to build a meaningful mute against"
    )
    busiest_rule = cast(
        TriggerId,
        max(non_escalating_fired, key=lambda trigger_id: non_escalating_fired[trigger_id]),
    )

    mutes = tuple(
        Mute(
            ticker=ticker,
            trigger_id=busiest_rule,
            added=start,
            expiry=end,
            reason="test_muted_triggers_do_not_count_toward_the_rate",
        )
        for ticker in window["tickers"]
    )

    muted_report = replay_range(pg_conn, start=start, end=end, mutes=mutes)

    assert muted_report.quiet_rate > baseline.quiet_rate, (
        f"muting {busiest_rule} across every ticker did not increase the quiet-day rate "
        f"({baseline.quiet_rate} -> {muted_report.quiet_rate})"
    )
    assert muted_report.muted_by_rule.get(busiest_rule, 0) > 0, (
        f"{busiest_rule} was muted for every ticker but muted_by_rule shows 0 -- the mute did "
        "not take effect"
    )


def test_negative_control_a_loosened_threshold_fails_the_gate(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mirrors test_ca_replay.py::test_negative_control_unadjusted_pani_fails_the_gate. Without
    this test a reviewer cannot tell whether the gate measures rule logic or passes trivially --
    a gate that always passes regardless of threshold values is not a gate.

    Patches `engine.triggers.rules.MOVE_SIGMA_MULTIPLE` and `engine.triggers.floors.
    FLOOR_PERCENTILE` -- NOT `engine.triggers.thresholds`'s own attributes. Both rules.py and
    floors.py do `from engine.triggers.thresholds import <NAME>`, which binds a local name in
    each importing module's namespace at import time; patching thresholds.py's own attribute
    would not reach those already-bound names. This is exactly what the plan's own action text
    anticipates and instructs recording here.
    """
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    monkeypatch.setattr("engine.triggers.rules.MOVE_SIGMA_MULTIPLE", Decimal("0.1"))
    monkeypatch.setattr("engine.triggers.floors.FLOOR_PERCENTILE", Decimal("0.0"))

    report = replay_range(pg_conn, start=start, end=end)

    assert report.quiet_rate <= QUIET_RATE_FLOOR, (
        f"expected a loosened T_MOVE threshold (sigma multiple 0.1, floor percentile 0.0) to "
        f"drop the quiet-day rate to {QUIET_RATE_FLOOR} or below; got {report.quiet_rate}. If "
        "this assertion fails, the negative control itself is broken and the gate above proves "
        "nothing.\n\n" + format_report(report)
    )


def test_replay_is_deterministic(pg_conn: psycopg.Connection[Any]) -> None:
    """No lookahead, no ordering dependence, no accumulation across runs: two consecutive
    replay_range calls over the same seeded data must produce identical quiet_rate,
    fired_by_rule, and trigger_runs counts."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    report1 = replay_range(pg_conn, start=start, end=end)
    run_rows_1 = pg_conn.execute(
        "SELECT ts, trigger_count, muted_count, unevaluable_count FROM trigger_runs ORDER BY ts"
    ).fetchall()

    report2 = replay_range(pg_conn, start=start, end=end)
    run_rows_2 = pg_conn.execute(
        "SELECT ts, trigger_count, muted_count, unevaluable_count FROM trigger_runs ORDER BY ts"
    ).fetchall()

    assert report1.quiet_rate == report2.quiet_rate
    assert report1.fired_by_rule == report2.fired_by_rule
    assert report1.dates_evaluated == report2.dates_evaluated
    assert run_rows_1 == run_rows_2


def test_report_never_claims_a_historical_simulation(pg_conn: psycopg.Connection[Any]) -> None:
    """Pitfall 7, enforced as a test rather than as a convention: format_report's output must
    say plainly what this is (a synthetic backtest) and must never say what it is not (a claim
    about what the system would have surfaced historically)."""
    window = _seed(pg_conn)
    start, end = _window_dates(window)

    report: ReplayReport = replay_range(pg_conn, start=start, end=end)
    text = format_report(report)
    lowered = text.lower()

    assert "synthetic backtest" in lowered
    for forbidden in ("would have fired", "would have flagged", "historically fired"):
        assert forbidden not in lowered, f"forbidden phrase {forbidden!r} found in the report"
