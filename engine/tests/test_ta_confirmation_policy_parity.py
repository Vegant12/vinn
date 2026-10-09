"""TA-15..TA-18: the documented Tier 3 rule set is what the code mirrors (verified, not asserted).
Hermetic: reads files only.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import confirm_params, confirm_rules, params, pattern_params, pattern_rules, rules
from engine.tests.test_ta_policy_parity import (
    NAME_RE,
    param_mismatches,
    parse_params,
    parse_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY = REPO_ROOT / "policy" / "ta-confirmation.md"
CONFIRM_INT_PARAM_RE = re.compile(r"(_BARS(_(DAILY|WEEKLY|MONTHLY))?|_PERIOD)$|^MAX_")


def _text() -> str:
    return POLICY.read_text("utf-8")


def code_params() -> dict[str, Decimal | int]:
    return {
        n: v for n, v in vars(confirm_params).items()
        if NAME_RE.match(n) and isinstance(v, (Decimal, int))
    }


def test_rule_counts_by_prefix() -> None:
    parsed = parse_rules(_text())
    counts: dict[str, int] = {}
    for rule_id in parsed:
        prefix = rule_id.split("-")[0]
        counts[prefix] = counts.get(prefix, 0) + 1
    assert counts == {"MOM": 4, "VOL": 6, "DIV": 7, "FAIL": 5, "CFL": 8}
    assert len(parsed) == 30


def test_policy_rules_equal_registry() -> None:
    assert parse_rules(_text()) == confirm_rules.CONFIRM_RULES


def test_policy_params_equal_code() -> None:
    doc = parse_params(_text())
    assert len(doc) == 43
    assert set(doc) == set(code_params())
    assert param_mismatches(doc, code_params()) == []


def test_params_are_decimal_or_int_by_name() -> None:
    for name, value in code_params().items():
        assert not isinstance(value, (bool, float)), name
        if CONFIRM_INT_PARAM_RE.search(name):
            assert isinstance(value, int), name
        else:
            assert isinstance(value, Decimal), name


def test_param_edit_is_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(confirm_params, "EXHAUST_VOL_RATIO_MIN", Decimal("3.5"))
    assert param_mismatches(parse_params(_text()), code_params())


def test_rule_text_edit_is_detected() -> None:
    old = "**DIV-01**: Divergence anchors are"
    text = _text()
    assert old in text
    edited = text.replace(old, "**DIV-01**: Divergence anchors might be")
    assert parse_rules(edited) != confirm_rules.CONFIRM_RULES


def test_tier_registries_disjoint() -> None:
    regs = (rules.RULES, pattern_rules.PATTERN_RULES, confirm_rules.CONFIRM_RULES)
    ids = [set(r) for r in regs]
    assert not (ids[0] & ids[1]) and not (ids[0] & ids[2]) and not (ids[1] & ids[2])
    prefixes = [{r.split("-")[0] for r in reg} for reg in regs]
    assert not (prefixes[0] & prefixes[1])
    assert not (prefixes[0] & prefixes[2])
    assert not (prefixes[1] & prefixes[2])
    assert set(confirm_rules.CONFIRM_RULE_MODULES) == prefixes[2]


def test_per_timeframe_reads_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    for tf in ("daily", "weekly", "monthly"):
        assert confirm_params.per_timeframe(
            "DIV_MIN_SPAN_BARS", tf
        ) < confirm_params.per_timeframe("DIV_MAX_SPAN_BARS", tf)
    monkeypatch.setattr(confirm_params, "DIV_MAX_SPAN_BARS_DAILY", 60)
    assert confirm_params.per_timeframe("DIV_MAX_SPAN_BARS", "daily") == 60


def test_no_tier1_or_tier2_names_leak_into_confirm_params() -> None:
    earlier = {n for n in vars(params) if NAME_RE.match(n)} | {
        n for n in vars(pattern_params) if NAME_RE.match(n)
    }
    assert not earlier & set(code_params())


def test_policy_structure() -> None:
    text = _text()
    for heading in (
        "## Rules", "## Parameters", "## Decisions", "## Instrumentation",
        "## Known limitations", "## Out of scope",
    ):
        assert f"\n{heading}\n" in text, heading
    assert "never carries BUY, SELL or HOLD, a rating" in text
    assert "Conflicts are listed, never resolved" in text
    for n in range(1, 18):
        assert f"**D-23-{n:02d}**" in text
    for line in (
        "`DIVERGENCE_ACTIVE_SHARE_MAX` = 0.40",
        "`CLIMAX_BAR_SHARE_MAX` = 0.05",
        "`CONFLICT_ACTIVE_SHARE_MAX` = 0.30",
        "`ANY_CONFLICT_ACTIVE_SHARE_MAX` = 0.60",
        "`FAILURE_SHARE_MAX` = 0.80",
    ):
        assert line in text, line


def test_momentum_periods_match_compute_from_bars() -> None:
    src = (REPO_ROOT / "engine" / "compute" / "indicators.py").read_text("utf-8")
    assert "talib.RSI(close, timeperiod=14)" in src
    assert "fastperiod=12, slowperiod=26, signalperiod=9" in src
    assert confirm_params.RSI_PERIOD == 14
    assert (
        confirm_params.MACD_FAST_PERIOD,
        confirm_params.MACD_SLOW_PERIOD,
        confirm_params.MACD_SIGNAL_PERIOD,
    ) == (12, 26, 9)
