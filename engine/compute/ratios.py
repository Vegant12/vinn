"""engine/compute/ratios.py -- 999.1 / D-01, D-04(b). The fundamental-ratio compute plane.

Reads already-ingested `financials.payload` rows, evaluates every ratio declared in
policy/fundamental-ratios.yml that applies to the ticker's sector, and writes one
`fundamental_ratios` row per (ticker, period, ratio_key).

This module exists because CLAUDE.md forbids the alternative: "LLMs never compute numbers that
code could compute". NIM, CASA, credit cost and net gearing are pure arithmetic over facts
already extracted, so they belong here and nowhere near an analyst prompt.

Deliberate numeric boundary: EVERYTHING is Decimal, end to end. Unlike indicators.py -- which
casts to TA-Lib's native double-precision numeric type because its C core demands it, and casts
back exactly once at the storage boundary (`_dec`) -- nothing here ever leaves Decimal. Ratio
inputs arrive from financials.payload as decimal STRINGS (engine/etl/financials.py writes
str(fact.value)), sums stay exact, and only the final division rounds, once, to RATIO_QUANTUM.
A binary-fractional round-trip here would buy nothing and would make a golden-file snapshot
platform-sensitive.

No formula is written in Python. The arithmetic shape is fixed and generic --
(SUM(numerator) - SUM(numerator_less)) / DENOM -- and which item_keys fill each slot is data
read from the registry (D-02). A per-ratio branch here would be the if/elif ladder D-02 forbids.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any, cast

import psycopg
from psycopg.types.json import Jsonb

from engine.compute.ratio_registry import load_fundamental_ratios, ratios_for_sector, sector_of
from engine.compute.version import RATIO_ENGINE_VER
from engine.etl import db
from engine.etl.financial_items import flow_item_keys
from engine.schema.fundamental_ratios import (
    FUNDAMENTAL_RATIO_COLUMNS,
    AnyOfGroup,
    FormulaSlot,
    FundamentalRatioRow,
    RatioDefinition,
    RatiosFile,
)
from engine.schema.tracked_universe import load_tracked_universe

# Eight decimal places. NIM ~0.0605, credit cost ~0.0051, net gearing ~-0.3283 -- 8dp keeps a
# sub-basis-point distinction on the smallest of these while staying inside the DDL's
# NUMERIC(24,10). ROUND_HALF_EVEN matches Decimal's default and avoids a systematic upward bias
# across many roundings.
RATIO_QUANTUM = Decimal("0.00000001")
ROUNDING = ROUND_HALF_EVEN

# Recorded in missing_inputs when the denominator sums to zero. A division that cannot happen
# is a gap with a reason, never a NULL with no explanation (the DDL's ratio_value_gap_exclusive
# CHECK refuses the latter).
ZERO_DENOMINATOR = "zero_denominator"
# Recorded when denominator_average is true and no prior-period value resolved. Silently
# falling back to a single-period denominator would change what the number MEANS without
# saying so.
NO_PRIOR_PERIOD = "no_prior_period"


# ---------------------------------------------------------------------------
# Pure evaluation layer -- no I/O anywhere below this point
# ---------------------------------------------------------------------------


def _entry_value(entry: Mapping[str, object] | None, *, prior: bool) -> Decimal | None:
    """Parse one payload entry's current or prior figure. Returns None for BOTH 'the key is
    absent' and 'the fact was filed nil' -- callers distinguish those two by whether the key
    was in the payload at all, which is the distinction that decides gap-vs-zero."""
    if entry is None:
        return None
    field = "prior_value" if prior else "value"
    raw = entry.get(field)
    if raw is None:
        return None
    return Decimal(str(raw))


def _resolve_slot(
    slot: FormulaSlot, payload: Mapping[str, Mapping[str, object]], *, prior: bool
) -> tuple[Decimal | None, str | None, bool]:
    """Resolve one formula slot to (contribution, missing_label, is_real).

    A bare item_key:
      - key absent from payload            -> (None, item_key, False)     gap
      - key present, value filed nil       -> (Decimal(0), None, False)   a filed nothing IS zero
      - key present with a value           -> (value, None, True)

    An any_of group: the first alternate that is present AND non-nil wins. The group is a
    gap only when EVERY alternate is absent-or-nil, and is then labelled
    'any_of(a|b)' so missing_inputs names the group rather than an arbitrary member.

    `is_real` is True only for the third case above -- a genuine filed number, as opposed to
    a gap or a nil-defaulted zero. `_sum_slots` uses it so the averaging check in
    `evaluate_ratio` can tell "every prior-period component was genuinely absent" apart from
    "every prior-period component happened to net to zero" -- see NO_PRIOR_PERIOD.

    The asymmetry is deliberate: a bare key that is present-but-nil contributes 0 because the
    filer stated the line is nothing (CBDK files `short_term_bank_loans` nil -- it genuinely
    has none); an absent key means this project never extracted it, which is a gap. An `any_of`
    group treats nil as "not this alternate, try the next", because a nil alternate is how one
    bank declines the tag the other uses.
    """
    if isinstance(slot, AnyOfGroup):
        for alternate in slot.any_of:
            entry = payload.get(alternate)
            if entry is None:
                continue
            value = _entry_value(entry, prior=prior)
            if value is not None:
                return value, None, True
        return None, f"any_of({'|'.join(slot.any_of)})", False

    entry = payload.get(slot)
    if entry is None:
        return None, slot, False
    value = _entry_value(entry, prior=prior)
    if value is None:
        return Decimal(0), None, False
    return value, None, True


def _sum_slots(
    slots: Sequence[FormulaSlot], payload: Mapping[str, Mapping[str, object]], *, prior: bool
) -> tuple[Decimal, tuple[str, ...], int]:
    """Sum every slot; collect the labels of those that were gaps, and count how many slots
    resolved to a GENUINE filed value (as opposed to a gap or a nil-defaulted zero). A
    non-empty label tuple means the caller must null the ratio -- a partial sum is a wrong
    number, not a partial answer. The real-value count is what lets `evaluate_ratio`
    distinguish "no prior period was filed for any component" from "every component's prior
    value happened to sum to zero"."""
    total = Decimal(0)
    missing: list[str] = []
    real_count = 0
    for slot in slots:
        value, label, is_real = _resolve_slot(slot, payload, prior=prior)
        if label is not None:
            missing.append(label)
        else:
            assert value is not None  # noqa: S101 -- resolve's own contract, not a runtime gate
            total += value
            if is_real:
                real_count += 1
    return total, tuple(missing), real_count


def evaluate_ratio(
    definition: RatioDefinition, payload: Mapping[str, Mapping[str, object]]
) -> tuple[Decimal | None, tuple[str, ...]]:
    """PURE -- no I/O, no database. Evaluate one ratio against one period's merged payload.

    (SUM(numerator) - SUM(numerator_less)) / DENOM, where DENOM is the current-period
    denominator sum, or the mean of the current and prior sums when
    definition.denominator_average is true.

    Returns (value, missing_inputs). Exactly one of them is meaningful: a value with an
    empty tuple, or None with a non-empty tuple -- mirroring the DDL's
    ratio_value_gap_exclusive CHECK, so a row this function produces can never be rejected
    by Postgres.
    """
    numerator_sum, numerator_missing, _ = _sum_slots(definition.numerator, payload, prior=False)
    less_sum, less_missing, _ = _sum_slots(definition.numerator_less, payload, prior=False)
    numerator_gaps = (*numerator_missing, *less_missing)
    if numerator_gaps:
        return None, tuple(sorted(set(numerator_gaps)))

    denom_current, denom_current_missing, _ = _sum_slots(
        definition.denominator, payload, prior=False
    )
    if denom_current_missing:
        return None, tuple(sorted(set(denom_current_missing)))

    if definition.denominator_average:
        denom_prior, denom_prior_missing, denom_prior_real_count = _sum_slots(
            definition.denominator, payload, prior=True
        )
        # A gap, OR every component defaulting to a nil-zero with NONE genuinely filed for the
        # prior period, both mean "no prior period was actually filed" -- silently averaging
        # against an all-defaulted zero would change what the ratio MEANS without saying so.
        if denom_prior_missing or denom_prior_real_count == 0:
            return None, (NO_PRIOR_PERIOD,)
        denom = (denom_current + denom_prior) / Decimal(2)
    else:
        denom = denom_current

    if denom == 0:
        return None, (ZERO_DENOMINATOR,)

    value = ((numerator_sum - less_sum) / denom).quantize(RATIO_QUANTUM, rounding=ROUNDING)
    return value, ()


def compute_ratios_from_payloads(
    payloads_by_period: Mapping[str, Mapping[str, Mapping[str, object]]],
    *,
    ticker: str,
    registry: RatiosFile,
    as_of: dt.date,
    include_discrete_quarter: bool = True,
) -> list[dict[str, object]]:
    """PURE -- no I/O, no database access, so engine/tests/test_ratios.py exercises this
    exact arithmetic against fixture-derived payloads with no live Postgres (CI has none,
    matching IND-04's constraint).

    `payloads_by_period` maps a period label ('2025FY') to that period's payload entries
    MERGED across the IS/BS/CF/RATIO statement rows -- item_keys are unique across
    statements, so a flat merge is lossless.

    Also emits the registry's annualized discrete-quarter (`*_q`) rows (IND-08), keyed
    YYYYQ1..Q4, after the per-period rows. Existing keys' YYYYQ1-Q3 rows remain cumulative
    year-to-date by construction. Pass `include_discrete_quarter=False` when the payloads are a
    filtered subset of periods: de-cumulation needs the adjacent periods, and a partial view
    would produce spurious missing_period gap rows.
    """
    sector = sector_of(ticker)
    definitions = ratios_for_sector(registry, sector)

    rows: list[dict[str, object]] = []
    for period in sorted(payloads_by_period):
        payload = payloads_by_period[period]
        for definition in definitions:
            value, missing_inputs = evaluate_ratio(definition, payload)
            row = FundamentalRatioRow(
                ticker=ticker,
                period=period,
                ratio_key=definition.key,
                value=value,
                missing_inputs=missing_inputs,
                engine_ver=RATIO_ENGINE_VER,
                source="COMPUTED",
                as_of=as_of,
            )
            rows.append(row.model_dump())
    if include_discrete_quarter:
        rows.extend(
            compute_discrete_quarter_rows(
                payloads_by_period, ticker=ticker, registry=registry, as_of=as_of
            )
        )
    return rows


MISSING_PERIOD_PREFIX = "missing_period:"
# discrete quarter n -> (stored cumulative suffix for quarter end, suffix to subtract or None)
QUARTER_ADJACENCY: dict[int, tuple[str, str | None]] = {
    1: ("Q1", None),
    2: ("Q2", "Q1"),
    3: ("Q3", "Q2"),
    4: ("FY", "Q3"),
}
_STORED_LABEL = re.compile(r"^(\d{4})(FY|Q[1-3])$")


@dataclass(frozen=True)
class DiscreteQuarter:
    period: str  # 'YYYYQ1'..'YYYYQ4'
    payload: dict[str, dict[str, object]] | None  # None exactly when missing_periods is non-empty
    missing_periods: tuple[str, ...]


def decumulate_payloads(
    payloads_by_period: Mapping[str, Mapping[str, Mapping[str, object]]],
    *,
    flow_keys: frozenset[str] | None = None,
) -> dict[str, DiscreteQuarter]:
    """Turn stored cumulative (YTD) filings into discrete quarters. Pure, Decimal-exact.

    - Flow (IS/CF) keys: Q1=tw1, Q2=tw2-tw1, Q3=tw3-tw2, Q4=FY-tw3. Nil counts as 0 when the
      other side has a value; negatives are never clamped (RESEARCH Pitfall 9). A key absent
      from the previous cumulative payload is omitted so evaluate_ratio names the gap.
    - The input `prior_value` is NEVER read (Pitfall 5): in a cumulative filing it is the
      prior-YEAR YTD figure, not the prior quarter. Flow outputs carry prior_value None.
    - Instant keys: value is the quarter-end balance; prior_value is the opening balance, the
      previous stored period's value (Q1 <- prior year FY), so averaged denominators average
      quarter-open and quarter-close (Pitfall 6). No prior-year FY -> None.
    - A missing adjacent stored period yields payload None and named
      `missing_period:<label>` entries, never a guessed value (Pitfall 8).
    """
    keys_flow = flow_keys if flow_keys is not None else flow_item_keys()
    years = sorted(
        {m.group(1) for label in payloads_by_period if (m := _STORED_LABEL.match(label))}
    )
    out: dict[str, DiscreteQuarter] = {}
    for y in years:
        for n in (1, 2, 3, 4):
            cur_suffix, prev_suffix = QUARTER_ADJACENCY[n]
            required = ([f"{y}{prev_suffix}"] if prev_suffix else []) + [f"{y}{cur_suffix}"]
            period = f"{y}Q{n}"
            missing = tuple(
                f"{MISSING_PERIOD_PREFIX}{p}" for p in required if p not in payloads_by_period
            )
            if missing:
                out[period] = DiscreteQuarter(period, None, missing)
                continue
            cur = payloads_by_period[f"{y}{cur_suffix}"]
            prev = payloads_by_period[f"{y}{prev_suffix}"] if prev_suffix else None
            opening_label = f"{int(y) - 1}FY" if n == 1 else f"{y}{prev_suffix}"
            opening = payloads_by_period.get(opening_label)
            result: dict[str, dict[str, object]] = {}
            for key, entry in cur.items():
                if key in keys_flow:
                    if prev is not None and key not in prev:
                        continue
                    cur_v = _entry_value(entry, prior=False)
                    prev_v = _entry_value(prev[key], prior=False) if prev is not None else None
                    if cur_v is None and prev_v is None:
                        result[key] = {"value": None, "prior_value": None}
                    else:
                        diff = (cur_v or Decimal(0)) - (prev_v or Decimal(0))
                        result[key] = {"value": str(diff), "prior_value": None}
                else:
                    opening_entry = opening.get(key) if opening is not None else None
                    result[key] = {
                        "value": entry.get("value"),
                        "prior_value": opening_entry.get("value")
                        if opening_entry is not None
                        else None,
                    }
            out[period] = DiscreteQuarter(period, result, ())
    return dict(sorted(out.items()))


def compute_discrete_quarter_rows(
    payloads_by_period: Mapping[str, Mapping[str, Mapping[str, object]]],
    *,
    ticker: str,
    registry: RatiosFile,
    as_of: dt.date,
) -> list[dict[str, object]]:
    """PURE. IND-08 / D-02: annualized (x4) discrete-quarter rows for every registry ratio that
    declares `discrete_quarter`, computed from de-cumulated components (never by subtracting
    ratio values). A quarter whose adjacent stored period is missing is a NULL row naming
    `missing_period:YYYYQn`."""
    definitions = [
        d for d in ratios_for_sector(registry, sector_of(ticker)) if d.discrete_quarter is not None
    ]
    if not definitions:
        return []
    quarters = decumulate_payloads(payloads_by_period)
    rows: list[dict[str, object]] = []
    for period in sorted(quarters):
        dq = quarters[period]
        for definition in definitions:
            spec = definition.discrete_quarter
            assert spec is not None
            value: Decimal | None
            if dq.payload is None:
                value, missing = None, dq.missing_periods
            else:
                value, missing = evaluate_ratio(definition, dq.payload)
                if value is not None:
                    value = (value * Decimal(spec.annualize)).quantize(
                        RATIO_QUANTUM, rounding=ROUNDING
                    )
            rows.append(
                FundamentalRatioRow(
                    ticker=ticker,
                    period=dq.period,
                    ratio_key=spec.key,
                    value=value,
                    missing_inputs=missing,
                    engine_ver=RATIO_ENGINE_VER,
                    source="COMPUTED",
                    as_of=as_of,
                ).model_dump()
            )
    return rows


# ---------------------------------------------------------------------------
# DB shell layer
# ---------------------------------------------------------------------------


def load_payloads(
    conn: psycopg.Connection[Any], *, ticker: str, periods: Sequence[str] | None = None
) -> dict[str, dict[str, dict[str, object]]]:
    """Read `financials` and merge each period's statement rows into one payload mapping.
    item_keys are unique across statements (IS/BS/CF/RATIO), so a flat merge across a
    period's rows is lossless."""
    rows = conn.execute(
        "SELECT period, payload FROM financials WHERE ticker = %(ticker)s "
        "AND (%(all)s OR period = ANY(%(periods)s)) ORDER BY period",
        {
            "ticker": ticker,
            "all": periods is None,
            "periods": list(periods) if periods is not None else [],
        },
    ).fetchall()
    merged: dict[str, dict[str, dict[str, object]]] = {}
    for period, payload in rows:
        merged.setdefault(period, {}).update(payload)
    return merged


def compute_ratios(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    periods: Sequence[str] | None = None,
    as_of: dt.date | None = None,
    registry: RatiosFile | None = None,
) -> list[dict[str, object]]:
    """Thin DB shell: loads payloads, loads the registry once if not supplied, delegates to
    compute_ratios_from_payloads. Contains no arithmetic of its own -- see
    test_compute_ratios_matches_compute_ratios_from_payloads.

    `_q` (discrete-quarter) rows need every adjacent period, so they are emitted only when
    `periods` is None. A `--periods`-filtered run skips them rather than upserting spurious
    missing_period gap rows over good ones: run `_q` backfills WITHOUT `--periods`.

    `as_of` defaults to `dt.date.today()` only when the caller passes none."""
    resolved_as_of = as_of if as_of is not None else dt.date.today()
    resolved_registry = registry if registry is not None else load_fundamental_ratios()
    payloads_by_period = load_payloads(conn, ticker=ticker, periods=periods)
    return compute_ratios_from_payloads(
        payloads_by_period,
        ticker=ticker,
        registry=resolved_registry,
        as_of=resolved_as_of,
        include_discrete_quarter=periods is None,
    )


def write_ratios(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    periods: Sequence[str] | None = None,
    as_of: dt.date | None = None,
    registry: RatiosFile | None = None,
) -> int:
    """`ON CONFLICT (ticker, period, ratio_key) DO UPDATE` overwrites every computed column
    including `engine_ver`, so bumping `RATIO_ENGINE_VER` and rerunning updates rows in place
    rather than leaving stale values or inserting duplicates."""
    rows = compute_ratios(conn, ticker=ticker, periods=periods, as_of=as_of, registry=registry)
    prepared_rows: list[dict[str, object]] = []
    for row in rows:
        missing_inputs = cast("Sequence[str]", row["missing_inputs"])
        prepared_rows.append({**row, "missing_inputs": Jsonb(list(missing_inputs))})
    return db.upsert_many(
        conn,
        table="fundamental_ratios",
        columns=list(FUNDAMENTAL_RATIO_COLUMNS),
        conflict_key=("ticker", "period", "ratio_key"),
        rows=prepared_rows,
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m engine.compute.ratios",
        description="999.1: compute and store fundamental ratios from already-ingested "
        "financials payloads, per policy/fundamental-ratios.yml.",
    )
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="comma-separated ticker codes, default: universe/tracked.yml",
    )
    parser.add_argument(
        "--periods",
        type=str,
        default=None,
        help="comma-separated period labels (e.g. 2025FY,2025Q3), default: all periods",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="compute and print row counts only, writing nothing",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """One line per ticker. Returns 1 if any ticker raised, after attempting every other
    ticker -- one bad ticker must not silently abort the rest of the run."""
    args = _parse_args(argv[1:])

    tickers: tuple[str, ...]
    if args.tickers:
        tickers = tuple(t.strip().upper() for t in args.tickers.split(","))
    else:
        tickers = load_tracked_universe().codes()

    periods: tuple[str, ...] | None = None
    if args.periods:
        periods = tuple(p.strip() for p in args.periods.split(","))

    registry = load_fundamental_ratios()

    had_error = False
    with db.connect(args.dsn) as conn:
        for ticker in tickers:
            try:
                if args.dry_run:
                    rows = compute_ratios(conn, ticker=ticker, periods=periods, registry=registry)
                    print(
                        f"{ticker}: {len(rows)} row(s) would be written, "
                        f"engine_ver={RATIO_ENGINE_VER}"
                    )
                    continue

                written = write_ratios(conn, ticker=ticker, periods=periods, registry=registry)
                print(f"{ticker}: {written} row(s) written, engine_ver={RATIO_ENGINE_VER}")
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                print(f"{ticker}: ERROR {exc}")
                had_error = True

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
