"""TA-15..TA-18: the documented Tier 3 rule set is what the code mirrors (verified, not asserted).
Hermetic: reads files only.
"""
from __future__ import annotations

import ast
import inspect
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import confirm_params, confirm_rules, params, pattern_params, pattern_rules, rules
from engine.tests.test_ta_policy_parity import (
    NAME_RE,
    missing_markers,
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
    assert counts == {"MOM": 4, "VOL": 6, "DIV": 8, "FAIL": 5, "CFL": 8}
    assert len(parsed) == 31


def test_policy_rules_equal_registry() -> None:
    assert parse_rules(_text()) == confirm_rules.CONFIRM_RULES


def test_policy_params_equal_code() -> None:
    doc = parse_params(_text())
    assert len(doc) == 46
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
    for n in range(1, 19):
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


# ---------------------------------------------------------------------------------------------
# Plan 23-09: rule -> code marker -> test coverage, and no hidden tunables.
# ---------------------------------------------------------------------------------------------

CONFIRM_MODULES = ("momentum", "volume", "divergence", "failures", "conflicts", "confirmation")
TESTS_DIR = Path(__file__).resolve().parent


def test_every_confirm_rule_marked_in_its_module() -> None:
    by_module: dict[str, list[str]] = {}
    for rule_id in confirm_rules.CONFIRM_RULES:
        by_module.setdefault(
            confirm_rules.CONFIRM_RULE_MODULES[rule_id.split("-")[0]], []
        ).append(rule_id)
    missing: list[str] = []
    for rel, ids in by_module.items():
        text = (REPO_ROOT / rel).read_text("utf-8")
        missing += [f"{rel}: {r}" for r in missing_markers(ids, text)]
    assert missing == []


def test_every_confirm_rule_has_a_test() -> None:
    skip = {
        "test_ta_policy_parity.py",
        "test_ta_pattern_policy_parity.py",
        "test_ta_confirmation_policy_parity.py",
    }
    texts = [
        p.read_text("utf-8") for p in sorted(TESTS_DIR.glob("test_ta_*.py")) if p.name not in skip
    ]
    untested = [
        r for r in confirm_rules.CONFIRM_RULES
        if not any(re.search(rf'"""{re.escape(r)}(?!\d)', t) for t in texts)
    ]
    assert untested == []


def test_no_fractional_literals_in_confirm_modules() -> None:
    offenders: list[str] = []
    for name in CONFIRM_MODULES:
        path = REPO_ROOT / "engine" / "ta" / f"{name}.py"
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "Decimal"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and re.fullmatch(r"\d+\.\d+", node.args[0].value)
            ):
                offenders.append(f"{name}.py:{node.lineno} Decimal({node.args[0].value!r})")
            if (
                isinstance(node, ast.Assign)
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, float)
            ):
                for target in node.targets:
                    if isinstance(target, ast.Name) and NAME_RE.match(target.id):
                        offenders.append(f"{name}.py:{node.lineno} {target.id} = float")
    assert offenders == []


def test_confirm_public_signatures_have_no_tunables() -> None:
    from engine.ta import confirmation, conflicts, divergence, failures, momentum, patterns, volume

    expected: dict[Callable[..., object], list[str]] = {
        momentum.compute_tf_momentum: ["bars"],
        momentum.liquidity_adtv: ["bars"],
        momentum.momentum_state: ["bars", "mom", "ind"],
        volume.volume_quality: ["vol_ratio"],
        volume.breakout_volume: ["tf_bars", "mom", "events"],
        volume.pattern_volume: ["tf_bars", "ind", "analysis"],
        volume.trend_volume: ["tf_bars", "ind", "mom", "structure"],
        volume.volume_climaxes: ["tf_bars", "ind", "structure"],
        volume.volume_contractions: ["tf_bars", "ind", "structure", "analysis"],
        volume.volume_evidence: ["tf_bars", "ind", "mom", "structure", "events", "analysis"],
        divergence.pair_divergence: [
            "first", "second", "values", "atr14", "indicator", "timeframe",
        ],
        divergence.divergence_facts: ["ctx", "mom"],
        divergence.detect_divergences: ["ctx", "mom", "structure", "events"],
        divergence.divergence_set: ["divergences"],
        failures.detect_failures: ["tf_bars", "structure", "events"],
        failures.failure_set: ["failures"],
        conflicts.find_conflicts: [
            "tf_bars", "trend", "momentum", "volume", "divergences", "failures", "timeframe",
        ],
        confirmation.confirmation_evidence: [
            "tf_bars", "ind", "structure", "events", "analysis", "timeframe",
        ],
        patterns.pattern_analysis: ["tf_bars", "pivots", "ind", "trend_by_bar", "timeframe"],
    }
    for fn, names in expected.items():
        assert list(inspect.signature(fn).parameters) == names, fn.__name__
