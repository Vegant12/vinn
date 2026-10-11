"""TA-19..TA-22: the documented Tier 4 rule set is what the code mirrors (verified, not asserted).
Hermetic: reads files only.
"""
from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import (
    confirm_params,
    confirm_rules,
    params,
    pattern_params,
    pattern_rules,
    rules,
    synth_params,
    synth_rules,
)
from engine.tests.test_ta_policy_parity import (
    NAME_RE,
    param_mismatches,
    parse_params,
    parse_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY = REPO_ROOT / "policy" / "ta-setups.md"
SYNTH_INT_PARAM_RE = re.compile(r"_BARS$")
TEMPLATE_RE = re.compile(r"^\| `([a-z_]+)` \| `([a-z_]+)` \| (.+) \|$", re.MULTILINE)


def _text() -> str:
    return POLICY.read_text("utf-8")


def code_params() -> dict[str, Decimal | int]:
    return {
        n: v for n, v in vars(synth_params).items()
        if NAME_RE.match(n) and isinstance(v, (Decimal, int))
    }


def parse_templates(text: str) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    for cond, impl, template in TEMPLATE_RE.findall(text):
        if (cond, impl) in out:
            raise ValueError(f"duplicate template key {(cond, impl)}")
        out[(cond, impl)] = template
    return out


def test_rule_counts_by_prefix() -> None:
    parsed = parse_rules(_text())
    counts: dict[str, int] = {}
    for rule_id in parsed:
        prefix = rule_id.split("-")[0]
        counts[prefix] = counts.get(prefix, 0) + 1
    assert counts == {"SYN": 5, "SET": 8, "ZON": 9, "SCN": 4, "CMP": 7}
    assert len(parsed) == 33


def test_policy_rules_equal_registry() -> None:
    assert parse_rules(_text()) == synth_rules.SYNTH_RULES


def test_policy_params_equal_code() -> None:
    doc = parse_params(_text())
    assert len(doc) == 1
    assert set(doc) == set(code_params())
    assert param_mismatches(doc, code_params()) == []


def test_params_are_int_by_name() -> None:
    for name, value in code_params().items():
        assert not isinstance(value, (bool, float)), name
        assert SYNTH_INT_PARAM_RE.search(name), name
        assert isinstance(value, int), name


def test_param_edit_is_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(synth_params, "SETUP_LIVE_BARS", 11)
    assert param_mismatches(parse_params(_text()), code_params())


def test_rule_text_edit_is_detected() -> None:
    old = "**SET-01**: bullish_breakout is active"
    text = _text()
    assert old in text
    edited = text.replace(old, "**SET-01**: bullish_breakout might be active")
    assert parse_rules(edited) != synth_rules.SYNTH_RULES


def test_tier_registries_disjoint() -> None:
    regs = (
        rules.RULES, pattern_rules.PATTERN_RULES, confirm_rules.CONFIRM_RULES,
        synth_rules.SYNTH_RULES,
    )
    ids = [set(r) for r in regs]
    prefixes = [{r.split("-")[0] for r in reg} for reg in regs]
    for i in range(len(regs)):
        for j in range(i + 1, len(regs)):
            assert not (ids[i] & ids[j]), (i, j)
            assert not (prefixes[i] & prefixes[j]), (i, j)
    assert set(synth_rules.SYNTH_RULE_MODULES) == prefixes[3]


def test_no_earlier_names_leak_into_synth_params() -> None:
    earlier = (
        {n for n in vars(params) if NAME_RE.match(n)}
        | {n for n in vars(pattern_params) if NAME_RE.match(n)}
        | {n for n in vars(confirm_params) if NAME_RE.match(n)}
    )
    assert not earlier & set(code_params())


def test_scenario_templates_equal_policy() -> None:
    parsed = parse_templates(_text())
    assert len(parsed) == 7
    assert parsed == synth_rules.SCENARIO_TEMPLATES


def test_template_edit_is_detected() -> None:
    text = _text().replace("the bearish structure weakens.", "the bearish structure fades.")
    assert parse_templates(text) != synth_rules.SCENARIO_TEMPLATES


def test_policy_structure() -> None:
    text = _text()
    for heading in (
        "## Rules", "## Parameters", "## Scenario templates", "## Decisions",
        "## Instrumentation", "## Known limitations", "## Out of scope",
        "## Operator sign-off",
    ):
        assert f"\n{heading}\n" in text, heading
    assert "never carries BUY, SELL or HOLD, a rating" in text
    assert "Conflicts are listed, never resolved" in text
    assert "A composite technical evidence score is deliberately not shipped" in text
    for n in range(1, 18):
        assert f"**D-24-{n:02d}**" in text
    for line in (
        "`SETUP_ACTIVE_SHARE_MAX` = 0.50",
        "`NO_SETUP_SHARE_MAX` = 0.90",
        "`NO_INVALIDATION_SHARE_MAX` = 0.50",
    ):
        assert line in text, line
