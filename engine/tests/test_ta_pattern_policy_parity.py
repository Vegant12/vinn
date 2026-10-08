"""TA-12 / TA-13 / TA-14 / criterion 3: the documented Tier 2 rule set is what the code implements
(verified, not asserted). Hermetic: reads files only.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import params, pattern_params, pattern_rules, rules
from engine.tests.test_ta_policy_parity import (
    NAME_RE,
    param_mismatches,
    parse_params,
    parse_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY = REPO_ROOT / "policy" / "ta-patterns.md"
PATTERN_INT_PARAM_RE = re.compile(
    r"(_BARS(_(DAILY|WEEKLY|MONTHLY))?|_POINTS|_COUNT)$|^MAX_"
)


def _text() -> str:
    return POLICY.read_text("utf-8")


def code_params() -> dict[str, Decimal | int]:
    return {
        n: v for n, v in vars(pattern_params).items()
        if NAME_RE.match(n) and isinstance(v, (Decimal, int))
    }


def test_rule_counts_by_prefix() -> None:
    parsed = parse_rules(_text())
    counts: dict[str, int] = {}
    for rule_id in parsed:
        prefix = rule_id.split("-")[0]
        counts[prefix] = counts.get(prefix, 0) + 1
    assert counts == {
        "SWING": 5, "TL": 7, "DBL": 5, "HS": 5, "TRI": 5, "WEDGE": 2, "FLAG": 7, "CUP": 6,
        "CONF": 10, "PSTAT": 7, "PAT": 9,
    }
    assert len(parsed) == 68


def test_policy_rules_equal_registry() -> None:
    assert parse_rules(_text()) == pattern_rules.PATTERN_RULES


def test_policy_params_equal_code() -> None:
    doc = parse_params(_text())
    assert len(doc) == 68
    assert set(doc) == set(code_params())
    assert param_mismatches(doc, code_params()) == []


def test_params_are_decimal_or_int_by_name() -> None:
    for name, value in code_params().items():
        assert not isinstance(value, (bool, float)), name
        if PATTERN_INT_PARAM_RE.search(name):
            assert isinstance(value, int), name
        else:
            assert isinstance(value, Decimal), name


def test_param_edit_is_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pattern_params, "TRENDLINE_TOL_ATR", Decimal("0.6"))
    assert param_mismatches(parse_params(_text()), code_params())


def test_rule_text_edit_is_detected() -> None:
    old = "**TL-01**: A boundary line passes"
    text = _text()
    assert old in text
    edited = text.replace(old, "**TL-01**: A boundary line might pass")
    assert parse_rules(edited) != pattern_rules.PATTERN_RULES


def test_tier1_and_tier2_registries_disjoint() -> None:
    assert not set(rules.RULES) & set(pattern_rules.PATTERN_RULES)
    prefixes1 = {r.split("-")[0] for r in rules.RULES}
    prefixes2 = {r.split("-")[0] for r in pattern_rules.PATTERN_RULES}
    assert not prefixes1 & prefixes2
    assert set(pattern_rules.PATTERN_RULE_MODULES) == prefixes2


def test_per_timeframe_reads_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    for tf in ("daily", "weekly", "monthly"):
        assert pattern_params.per_timeframe("FLAG_MAX_BARS", tf) < pattern_params.per_timeframe(
            "TRIANGLE_MIN_BARS", tf
        )
    monkeypatch.setattr(pattern_params, "FLAG_MAX_BARS_DAILY", 7)
    assert pattern_params.per_timeframe("FLAG_MAX_BARS", "daily") == 7


def test_no_tier1_names_leak_into_pattern_params() -> None:
    tier1 = {n for n in vars(params) if NAME_RE.match(n)}
    assert not tier1 & set(vars(pattern_params))


def test_policy_structure() -> None:
    text = _text()
    for heading in (
        "## Rules", "## Parameters", "## Decisions", "## Instrumentation",
        "## Known limitations", "## Out of scope",
    ):
        assert f"\n{heading}\n" in text, heading
    assert "never carries BUY, SELL or HOLD, a rating" in text
    trend = text.index("### Trendline convention (TA-14, D-22-01)")
    assert trend < text.index("### Double top and double bottom (TA-08)")
    assert trend < text.index("### Triangles and wedges (TA-09, TA-10)")
    for n in range(1, 17):
        assert f"**D-22-{n:02d}**" in text
    assert "`PATTERN_ACTIVE_SHARE_MAX` = 0.12" in text
    assert "`ANY_PATTERN_ACTIVE_SHARE_MAX` = 0.50" in text
