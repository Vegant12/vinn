"""engine/tests/test_ca_replay.py -- IND-05. THE PHASE GATE. The corporate-action replay
test.

A missing or wrong rights-issue adjustment does not raise. It computes cleanly and is
silently wrong: PANI's 2022 HMETD leaves a -92% one-day "crash" in the raw series, which
would fire T_STOP and every always-escalating move trigger while blinding the real signal.
ROADMAP.md makes this a gate rather than a checklist item for exactly that reason.

Three assertions per fixture, all against the series engine/compute/adjust.py actually
produces (this test runs write_adj_factors then reads adjusted_bars -- it does not
reimplement the arithmetic, or it would only be testing itself):
  1. adjusted turnover == raw turnover  (`value` is cash-denominated and invariant under a
     share-count adjustment; adjusting it would be a bug, and this catches it)
  2. |adjusted ex-date return| <= EX_DATE_RETURN_TOLERANCE
  3. realized_vol60(event window) <= 2 * realized_vol60(baseline window)

TWO fixtures, not the three ROADMAP.md's criterion 1 asks for. Phase 3 established that
only two real pre-retention rights issues exist across the seven tracked tickers, and the
live backfill's automated post-retention cross-check found no third (03-13-SUMMARY.md,
03-15-SUMMARY.md). Per D-01/D-02 this is accepted as a documented override in
04-VERIFICATION.md following the GOV-04 precedent, NOT by editing ROADMAP.md. A third
rights issue found later drops into RIGHTS_FIXTURES below and needs no redesign.

Discriminating power, stated honestly: BBRI's dilution was mild (factor 0.9756), so its
UNADJUSTED series also passes assertions 2 and 3. PANI is the only fixture that actually
distinguishes a working adjustment from a missing one -- see
test_negative_control_unadjusted_pani_fails_the_gate and
test_bbri_alone_would_not_catch_a_missing_adjustment.
"""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import psycopg
import pytest

from engine.compute import adjust
from engine.compute.indicators import realized_vol60
from engine.etl import db
from engine.schema.corporate_action import CorporateActionAdapter

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "ca_replay"

# Chosen from real computed numbers, not estimated. Largest adjusted ex-date return across
# both real fixtures is PANI's +9.4086%; 15% leaves ~1.6x headroom for genuine same-day
# movement on an illiquid post-rights name, while an omitted adjustment (PANI raw:
# -92.2269%) misses by more than 6x. 04-RESEARCH proposed 10% as an estimate; that would
# pass today with 0.6pp of margin, too brittle for a gate that blocks a phase.
EX_DATE_RETURN_TOLERANCE = Decimal("0.15")

# Verbatim from ROADMAP.md criterion 1 ("realized volatility stays within 2x"). "2x of
# what" is resolved here explicitly: 2x the SAME TICKER's realized vol over an adjacent
# 60-row window that does not contain the event. Not 2x IHSG's vol, not an absolute cap --
# those are the other readings, and neither is computable from stored data alone.
REALIZED_VOL_MULTIPLE = 2

EVENT_WINDOW = 60  # rows, starting AT the cum-date bar so the first return is the ex-date one

RIGHTS_FIXTURES = [
    # (fixture_stem, ticker, ex_date, expected_adj_factor, expected_baseline_direction)
    ("bbri_2021_09_08", "BBRI", dt.date(2021, 9, 8), Decimal("0.97559867"), "forward"),
    ("pani_2022_08_09", "PANI", dt.date(2022, 8, 9), Decimal("0.07104660"), "trailing"),
    # A third real rights issue drops in here. Nothing else changes.
]


# ---------------------------------------------------------------------------
# Helpers -- all module-level, all tested below.
# ---------------------------------------------------------------------------


class BaselineWindowError(LookupError):
    """Neither a trailing nor a forward 60-row baseline window fits the available rows --
    raised rather than silently shrinking the window, mirroring adjust.AdjustmentError's own
    "we cannot compute this" naming rule."""


def _load_fixture(stem: str) -> dict[str, Any]:
    path = FIXTURES_DIR / f"{stem}.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _seed(conn: psycopg.Connection[Any], fixture: dict[str, Any]) -> None:
    """Insert the fixture's ohlcv rows and its corporate action through db.upsert_many
    only -- never a hand-written INSERT/UPDATE -- then run the real pipeline
    (write_adj_factors) so the gate exercises engine/compute/adjust.py end to end rather
    than trusting a stored adj_factor. The fixture deliberately carries no adj_factor
    column (Task 1's own acceptance criteria enforce this), so this is the only way the
    rows in `ohlcv` acquire one."""
    ticker = fixture["ticker"]
    ohlcv_rows = [
        {
            "ticker": ticker,
            "ts": dt.date.fromisoformat(row["ts"]),
            "open": Decimal(row["open"]),
            "high": Decimal(row["high"]),
            "low": Decimal(row["low"]),
            "close": Decimal(row["close"]),
            "volume": row["volume"],
            "value": row["value"],
            "source": row["source"],
            "as_of": dt.date.fromisoformat(row["as_of"]),
        }
        for row in fixture["ohlcv"]
    ]
    db.upsert_many(
        conn,
        table="ohlcv",
        columns=(
            "ticker",
            "ts",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "value",
            "source",
            "as_of",
        ),
        conflict_key=("ticker", "ts"),
        rows=ohlcv_rows,
    )

    ca_raw = dict(fixture["corporate_action"])
    ca_raw["ex_date"] = dt.date.fromisoformat(ca_raw["ex_date"])
    ca_raw["as_of"] = dt.date.fromisoformat(ca_raw["as_of"])
    # Re-validated through CorporateActionAdapter on the way IN, exactly as
    # engine/compute/adjust.py::load_share_actions re-validates on the way OUT -- a fixture
    # that fails the schema's own coherence rule is not something to silently insert.
    action = CorporateActionAdapter.validate_python(ca_raw)

    db.upsert_many(
        conn,
        table="corporate_actions",
        columns=(
            "id",
            "ticker",
            "action_type",
            "ex_date",
            "ratio_old_shares",
            "ratio_new_shares",
            "subscription_price",
            "ratio_confidence",
            "evidence",
            "source",
            "as_of",
        ),
        conflict_key=("id",),
        rows=[
            {
                "id": action.action_id(),
                "ticker": action.ticker,
                "action_type": action.action_type,
                "ex_date": action.ex_date,
                "ratio_old_shares": action.ratio_old_shares,
                "ratio_new_shares": action.ratio_new_shares,
                "subscription_price": action.subscription_price,
                "ratio_confidence": action.ratio_confidence,
                "evidence": action.evidence,
                "source": action.source,
                "as_of": action.as_of,
            }
        ],
    )

    adjust.write_adj_factors(conn, ticker=ticker)


def _event_window(rows: Sequence[dict[str, Any]], ex_date: dt.date) -> tuple[int, int]:
    """(event_lo, event_hi) -- the 60-ROW event window as a Python half-open slice
    `rows[event_lo:event_hi]`, starting AT the cum-date bar (`event_lo`, the row
    immediately before the ex-date) so its first row-to-row transition is the ex-date
    return itself."""
    tss = [dt.date.fromisoformat(row["ts"]) for row in rows]
    i = tss.index(ex_date)
    return i - 1, i - 1 + EVENT_WINDOW


def _baseline_window(
    rows: Sequence[dict[str, Any]], event_lo: int, event_hi: int
) -> tuple[int, int, str]:
    """Trailing `(event_lo-60, event_lo, "trailing")` when 60 rows exist before the event
    window; otherwise forward `(event_hi, event_hi+60, "forward")`. Raises
    BaselineWindowError rather than silently shrinking the window when neither fits --
    both real fixtures were exported with enough margin that this branch is never hit in
    practice (see test_baseline_window_raises_when_neither_direction_fits for the synthetic
    case that does hit it)."""
    if event_lo - 60 >= 0:
        return event_lo - 60, event_lo, "trailing"
    if event_hi + 60 <= len(rows):
        return event_hi, event_hi + 60, "forward"
    raise BaselineWindowError(
        f"neither a trailing nor a forward 60-row baseline window fits: "
        f"event=({event_lo},{event_hi}), {len(rows)} rows available"
    )


def _ex_date_return(closes: Sequence[Decimal], i: int) -> Decimal:
    return closes[i] / closes[i - 1] - 1


def _vol(closes: Sequence[Decimal]) -> float:
    """float(realized_vol60(np.asarray(...))[-1]) -- imports realized_vol60 from
    engine.compute.indicators rather than reimplementing it, so this gate tests the real
    formula, not a copy of it."""
    array = np.asarray([float(c) for c in closes], dtype=np.float64)
    return float(realized_vol60(array)[-1])


def _window_closes_for_vol(
    closes: Sequence[Decimal], lo: int, hi: int, *, extend: str
) -> list[Decimal]:
    """realized_vol60 needs REALIZED_VOL_WINDOW+1 price points to produce a single non-NaN
    reading (60 daily returns need 61 prices), so every window handed to `_vol` needs one
    extra row beyond its own nominal `hi-lo` rows.

    `extend="forward"` appends the row AFTER the nominal window (`closes[lo:hi+1]`) so the
    window's FIRST return is `closes[lo] -> closes[lo+1]`. For the EVENT window this is
    deliberately the ex-date return itself -- the module docstring's "the first daily
    return inside it IS the ex-date return, which is the whole point."

    `extend="backward"` prepends the row BEFORE the nominal window (`closes[lo-1:hi]`)
    instead. The baseline window carries no such requirement, so it uses the standard
    convention: one extra row of context immediately preceding its own start."""
    if extend == "forward":
        return list(closes[lo : hi + 1])
    if extend == "backward":
        return list(closes[lo - 1 : hi])
    raise ValueError(f"extend must be 'forward' or 'backward', got {extend!r}")


# ---------------------------------------------------------------------------
# Helper unit tests -- no database, pure functions over plain data.
# ---------------------------------------------------------------------------


def test_event_window_starts_at_cum_date_bar() -> None:
    rows = [{"ts": (dt.date(2021, 9, 1) + dt.timedelta(days=n)).isoformat()} for n in range(20)]
    lo, hi = _event_window(rows, dt.date(2021, 9, 9))
    assert lo == 7  # 2021-09-08, the day before 2021-09-09
    assert hi == 7 + EVENT_WINDOW


def test_baseline_window_trailing_when_enough_rows_before() -> None:
    lo, hi, direction = _baseline_window([{}] * 200, event_lo=100, event_hi=160)
    assert (lo, hi, direction) == (40, 100, "trailing")


def test_baseline_window_forward_when_not_enough_rows_before() -> None:
    lo, hi, direction = _baseline_window([{}] * 200, event_lo=10, event_hi=70)
    assert (lo, hi, direction) == (70, 130, "forward")


def test_baseline_window_raises_when_neither_direction_fits() -> None:
    with pytest.raises(BaselineWindowError):
        _baseline_window([{}] * 50, event_lo=5, event_hi=65)


def test_ex_date_return_matches_hand_computed() -> None:
    closes = [Decimal("100"), Decimal("110"), Decimal("99")]
    assert _ex_date_return(closes, 1) == Decimal("0.1")
    assert _ex_date_return(closes, 2) == (Decimal("99") / Decimal("110") - 1)


def test_window_closes_for_vol_forward_extends_past_hi() -> None:
    closes = [Decimal(n) for n in range(10)]
    result = _window_closes_for_vol(closes, 2, 5, extend="forward")
    assert result == [Decimal(2), Decimal(3), Decimal(4), Decimal(5)]


def test_window_closes_for_vol_backward_extends_before_lo() -> None:
    closes = [Decimal(n) for n in range(10)]
    result = _window_closes_for_vol(closes, 2, 5, extend="backward")
    assert result == [Decimal(1), Decimal(2), Decimal(3), Decimal(4)]


def test_vol_matches_realized_vol60_directly() -> None:
    closes = [Decimal(1000 + n) for n in range(61)]
    expected = float(realized_vol60(np.asarray([float(c) for c in closes]))[-1])
    assert _vol(closes) == expected


# ---------------------------------------------------------------------------
# The gate.
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    "stem,ticker,ex_date,expected_factor,expected_baseline", RIGHTS_FIXTURES
)
def test_ca_replay_rights_issue(
    pg_conn: psycopg.Connection[Any],
    stem: str,
    ticker: str,
    ex_date: dt.date,
    expected_factor: Decimal,
    expected_baseline: str,
) -> None:
    fixture = _load_fixture(stem)
    _seed(pg_conn, fixture)

    rows = fixture["ohlcv"]
    tss = [dt.date.fromisoformat(row["ts"]) for row in rows]
    i = tss.index(ex_date)

    # Read through the real pipeline -- adjusted_bars, not a reimplementation.
    bars = adjust.adjusted_bars(pg_conn, ticker=ticker, start=tss[0], end=tss[-1])
    assert [bar.ts for bar in bars] == tss, "fixture rows and adjusted_bars must align 1:1"

    event_lo, event_hi = _event_window(rows, ex_date)
    baseline_lo, baseline_hi, direction = _baseline_window(rows, event_lo, event_hi)
    assert direction == expected_baseline, (
        f"{ticker}: baseline direction is {direction!r}, expected {expected_baseline!r} -- "
        "the interfaces table's REAL COMPUTED VALUES assume this direction"
    )

    # 0. The computed adj_factor for pre-ex rows, pinned to 8dp -- a factor regression is
    # reported as a factor problem here, not as a downstream symptom in assertion 2 or 3.
    assert bars[event_lo].adj_factor == expected_factor, (
        f"{ticker}: cum-date ({bars[event_lo].ts}) adj_factor is {bars[event_lo].adj_factor}, "
        f"expected {expected_factor}"
    )
    assert bars[i].adj_factor == Decimal("1.00000000"), (
        f"{ticker}: ex-date ({bars[i].ts}) adj_factor is {bars[i].adj_factor}, expected "
        "exactly 1.0 -- the current regime is 1.0 by construction (adjust.py invariant 1)"
    )

    # 1. Turnover invariance: adjusted `value` must equal raw `value` byte for byte across
    # the event window, and the window sums must agree.
    raw_values = [row["value"] for row in rows]
    for idx in range(event_lo, event_hi):
        assert bars[idx].value == raw_values[idx], (
            f"{ticker} {bars[idx].ts}: adjusted value {bars[idx].value} != raw value "
            f"{raw_values[idx]} -- turnover is cash-denominated and must never be adjusted "
            "(adjust.py invariant 3)"
        )
    adjusted_sum = sum(bars[idx].value for idx in range(event_lo, event_hi))
    raw_sum = sum(raw_values[event_lo:event_hi])
    assert adjusted_sum == raw_sum, (
        f"{ticker}: event-window turnover sums differ (adjusted {adjusted_sum} != "
        f"raw {raw_sum})"
    )

    # 2. |adjusted ex-date return| <= EX_DATE_RETURN_TOLERANCE.
    closes = [bar.close for bar in bars]
    adjusted_return = _ex_date_return(closes, i)
    assert abs(adjusted_return) <= EX_DATE_RETURN_TOLERANCE, (
        f"{ticker}: adjusted ex-date return {adjusted_return * 100:.4f}% exceeds the "
        f"{EX_DATE_RETURN_TOLERANCE * 100:.0f}% tolerance"
    )

    # 3. realized_vol60(event window) <= REALIZED_VOL_MULTIPLE * realized_vol60(baseline).
    event_closes = _window_closes_for_vol(closes, event_lo, event_hi, extend="forward")
    baseline_closes = _window_closes_for_vol(closes, baseline_lo, baseline_hi, extend="backward")
    vol_event = _vol(event_closes)
    vol_baseline = _vol(baseline_closes)
    assert vol_event <= REALIZED_VOL_MULTIPLE * vol_baseline, (
        f"{ticker}: event-window realized vol {vol_event:.6f} exceeds "
        f"{REALIZED_VOL_MULTIPLE}x the {direction} baseline's {vol_baseline:.6f}"
    )


@pytest.mark.integration
def test_negative_control_unadjusted_pani_fails_the_gate(pg_conn: psycopg.Connection[Any]) -> None:
    """The gate must reject a broken adjustment, not merely accept a working one. Run both
    quantitative assertions against PANI's RAW closes and assert they FAIL.

    Real numbers, verified 2026-08-17: raw ex-date return -92.2269% (vs a 15% tolerance),
    raw vol ratio 5.336 (vs a 2x limit). If this test ever goes green, the gate has stopped
    measuring anything and assertion 2/3 passing above means nothing."""
    fixture = _load_fixture("pani_2022_08_09")
    _seed(pg_conn, fixture)

    rows = fixture["ohlcv"]
    tss = [dt.date.fromisoformat(row["ts"]) for row in rows]
    ex_date = dt.date.fromisoformat(fixture["ex_date"])
    i = tss.index(ex_date)

    event_lo, event_hi = _event_window(rows, ex_date)
    baseline_lo, baseline_hi, _direction = _baseline_window(rows, event_lo, event_hi)

    # Read RAW closes back from the real table (byte-identical to the fixture, but this
    # proves the round trip rather than trusting the JSON file a second time).
    raw_rows = pg_conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = 'PANI' ORDER BY ts"
    ).fetchall()
    assert [row[0] for row in raw_rows] == tss
    raw_closes = [Decimal(str(row[1])) for row in raw_rows]

    raw_return = _ex_date_return(raw_closes, i)
    assert abs(raw_return) > EX_DATE_RETURN_TOLERANCE, (
        f"expected the RAW PANI ex-date return {raw_return * 100:.4f}% to exceed the "
        f"{EX_DATE_RETURN_TOLERANCE * 100:.0f}% tolerance -- if this assertion fails, the "
        "negative control itself is broken and proves nothing"
    )

    raw_event_closes = _window_closes_for_vol(raw_closes, event_lo, event_hi, extend="forward")
    raw_baseline_closes = _window_closes_for_vol(
        raw_closes, baseline_lo, baseline_hi, extend="backward"
    )
    vol_event_raw = _vol(raw_event_closes)
    vol_baseline_raw = _vol(raw_baseline_closes)
    assert vol_event_raw > REALIZED_VOL_MULTIPLE * vol_baseline_raw, (
        f"expected the RAW PANI vol ratio {vol_event_raw / vol_baseline_raw:.3f} to exceed "
        f"{REALIZED_VOL_MULTIPLE}x -- if this assertion fails, the negative control itself "
        "is broken and proves nothing"
    )


@pytest.mark.integration
def test_bbri_alone_would_not_catch_a_missing_adjustment(pg_conn: psycopg.Connection[Any]) -> None:
    """Recorded deliberately. BBRI's subscription price (3400) sat close to its market price
    (3910), so the dilution was ~2.4% and its UNADJUSTED series passes both quantitative
    assertions (raw return -4.6036% < 15%, raw vol ratio 1.269 < 2). Asserting that here
    keeps the fact visible instead of buried: with only two fixtures, exactly ONE of them
    carries the gate's discriminating power. This strengthens rather than weakens the case
    for the 2-of-3 override being documented rather than silently accepted -- and it is the
    number to quote in 04-VERIFICATION.md."""
    fixture = _load_fixture("bbri_2021_09_08")
    _seed(pg_conn, fixture)

    rows = fixture["ohlcv"]
    tss = [dt.date.fromisoformat(row["ts"]) for row in rows]
    ex_date = dt.date.fromisoformat(fixture["ex_date"])
    i = tss.index(ex_date)

    event_lo, event_hi = _event_window(rows, ex_date)
    baseline_lo, baseline_hi, _direction = _baseline_window(rows, event_lo, event_hi)

    raw_rows = pg_conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = 'BBRI' ORDER BY ts"
    ).fetchall()
    assert [row[0] for row in raw_rows] == tss
    raw_closes = [Decimal(str(row[1])) for row in raw_rows]

    raw_return = _ex_date_return(raw_closes, i)
    assert abs(raw_return) <= EX_DATE_RETURN_TOLERANCE, (
        f"expected the RAW BBRI ex-date return {raw_return * 100:.4f}% to stay within the "
        f"{EX_DATE_RETURN_TOLERANCE * 100:.0f}% tolerance -- BBRI's mild dilution means its "
        "unadjusted series does not, on its own, prove the gate works"
    )

    raw_event_closes = _window_closes_for_vol(raw_closes, event_lo, event_hi, extend="forward")
    raw_baseline_closes = _window_closes_for_vol(
        raw_closes, baseline_lo, baseline_hi, extend="backward"
    )
    vol_event_raw = _vol(raw_event_closes)
    vol_baseline_raw = _vol(raw_baseline_closes)
    assert vol_event_raw <= REALIZED_VOL_MULTIPLE * vol_baseline_raw, (
        f"expected the RAW BBRI vol ratio {vol_event_raw / vol_baseline_raw:.3f} to stay "
        f"within {REALIZED_VOL_MULTIPLE}x -- same non-discriminating point as the return "
        "assertion above"
    )
