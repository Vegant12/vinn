"""engine/triggers/evidence.py -- TRIG-01. The declared evidence-key contract per trigger, and
the one function every rule uses to build a JSON-safe evidence payload.

`EVIDENCE_KEYS` is the single source of truth for what a FIRED result of each trigger ID must
carry -- Phase 6's brief renderer reads this contract instead of re-inspecting rule code.
`evidence_payload` enforces it at construction time and coerces every value to a JSON-safe type,
because the payload is written straight into a JSONB column and psycopg's default `json.dumps`
adapter raises on `Decimal` and `datetime.date`. `evidence` is a display-and-audit payload, not a
recomputation source -- the authoritative values remain in `ohlcv`/`indicators` -- so the
`Decimal -> float` narrowing here is deliberate and safe.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from decimal import Decimal

from engine.schema.trigger import TriggerId

EVIDENCE_KEYS: Mapping[TriggerId, tuple[str, ...]] = {
    "T_MOVE": (
        "ret_1d", "daily_stdev_60d", "sigma_multiple", "move_idr", "move_floor_idr",
        "close", "prev_close",
    ),
    "T_GAP": ("gap_pct", "threshold_pct", "open", "prev_close"),
    "T_VOLUME": ("volume", "vol_ma20", "vol_ratio", "ratio_threshold", "volume_floor_shares"),
    "T_VALUE_DRY": (
        "adtv20_idr", "adtv20_source", "position_value_idr", "current_weight_pct",
        "total_equity_idr", "multiple",
    ),
    "T_ZONE_IN": ("close", "prev_close", "buy_zone_low", "buy_zone_high"),
    "T_STOP": ("close", "stop"),
    "T_TARGET": ("close", "target_hit", "target_index", "targets"),
    "T_MA_CROSS": ("sma50", "sma200", "prev_sma50", "prev_sma200", "direction"),
    "T_RSI": ("rsi14", "overbought", "oversold", "side"),
    "T_ANNOUNCE": ("count", "titles", "categories", "first_published_at"),
    "T_FILING": ("count", "periods", "statements"),
    "T_CA": ("action_ids", "action_types", "ex_dates", "reason", "lookahead_trading_days"),
    "T_FLAG": ("changed_fields", "before", "after"),
    "T_MACRO": (
        "trigger", "bi_rate", "prev_bi_rate", "usdidr", "usdidr_5d_ago", "fx_move_pct",
        "fx_threshold_pct",
    ),
    "T_COMMODITY": (),  # never fires in v1 -- see D-12 and engine.triggers.rules.t_commodity
    "T_STALE": ("last_reviewed", "days_since_review", "threshold_days"),
    "T_AUTO_REJECT": ("limit_hit", "close", "prev_close", "auto_rejection_regime"),
}


def _coerce(value: object) -> object:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (tuple, list)):
        return [_coerce(item) for item in value]
    # T_FLAG's `before`/`after` evidence keys are dicts restricted to the changed fields
    # (plan 05-05) -- recurse over values so a Decimal/date/tuple nested one level deep still
    # gets the same JSON-safe treatment as a top-level field.
    if isinstance(value, Mapping):
        return {key: _coerce(item) for key, item in value.items()}
    if value is None or isinstance(value, (int, float, str, bool)):
        return value
    raise TypeError(f"evidence_payload: cannot coerce value of type {type(value)!r} to JSON-safe")


def evidence_payload(trigger_id: TriggerId, **fields: object) -> dict[str, object]:
    """Assert `set(fields) == set(EVIDENCE_KEYS[trigger_id])`, then coerce every value to a
    JSON-safe type (see module docstring). Raises `ValueError` naming the missing/extra keys,
    or `TypeError` naming the offending value's type."""
    expected = set(EVIDENCE_KEYS[trigger_id])
    got = set(fields)
    if got != expected:
        missing = expected - got
        extra = got - expected
        raise ValueError(
            f"evidence_payload({trigger_id!r}): key mismatch -- missing={sorted(missing)}, "
            f"extra={sorted(extra)}"
        )
    return {key: _coerce(value) for key, value in fields.items()}
