"""TA-12 / TA-13 / TA-14 / criterion 3: the documented Tier 2 rule set is what the code implements
(verified, not asserted). Hermetic: reads files only.
"""
from __future__ import annotations

import ast
import inspect
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import params, pattern_params, pattern_rules, rules
from engine.tests.test_ta_policy_parity import (
    NAME_RE,
    missing_markers,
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


# ---------------------------------------------------------------------------------------------
# Plan 22-14: rule -> code marker -> test coverage, and no hidden tunables.
# ---------------------------------------------------------------------------------------------

PATTERN_MODULES = (
    "swings", "trendlines", "patterns_reversal", "patterns_converging", "patterns_flags",
    "patterns_cup", "pattern_confidence", "patterns",
)
TESTS_DIR = Path(__file__).resolve().parent


def test_every_pattern_rule_marked_in_its_module() -> None:
    by_module: dict[str, list[str]] = {}
    for rule_id in pattern_rules.PATTERN_RULES:
        by_module.setdefault(
            pattern_rules.PATTERN_RULE_MODULES[rule_id.split("-")[0]], []
        ).append(rule_id)
    missing: list[str] = []
    for rel, ids in by_module.items():
        text = (REPO_ROOT / rel).read_text("utf-8")
        missing += [f"{rel}: {r}" for r in missing_markers(ids, text)]
    assert missing == []


def test_every_pattern_rule_has_a_test() -> None:
    skip = {"test_ta_policy_parity.py", "test_ta_pattern_policy_parity.py"}
    texts = [
        p.read_text("utf-8") for p in sorted(TESTS_DIR.glob("test_ta_*.py")) if p.name not in skip
    ]
    untested = [
        r for r in pattern_rules.PATTERN_RULES
        if not any(re.search(rf'"""{re.escape(r)}(?!\d)', t) for t in texts)
    ]
    assert untested == []


def test_no_fractional_literals_in_pattern_modules() -> None:
    offenders: list[str] = []
    for name in PATTERN_MODULES:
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


def test_pattern_public_signatures_have_no_tunables() -> None:
    from engine.ta import (
        pattern_confidence,
        patterns,
        patterns_converging,
        patterns_cup,
        patterns_flags,
        patterns_reversal,
        swings,
        trendlines,
    )

    expected: dict[Callable[..., object], list[str]] = {
        swings.raw_swings: ["tf_bars", "pivots"],
        swings.significant_swings: ["raw", "atr14", "scale"],
        swings.pattern_context: ["tf_bars", "pivots", "ind", "trend_by_bar", "timeframe"],
        trendlines.line_through: ["first", "last"],
        trendlines.contained: ["line", "swings", "side", "atr_ref"],
        trendlines.converges: ["upper", "lower", "start_index", "end_index"],
        trendlines.slope_class: ["slope"],
        patterns_reversal.detect_reversal: ["ctx", "c"],
        patterns_converging.detect_converging: ["ctx", "c"],
        patterns_flags.detect_flags: ["ctx", "c"],
        patterns_cup.detect_cup: ["ctx", "c"],
        patterns_converging.classify_geometry: ["upper_slope", "lower_slope"],
        pattern_confidence.compose: ["family", "points"],
        pattern_confidence.build_event: [
            "candidate", "status", "confirmed_on", "confirmed_side", "invalidated_on",
            "levels", "breakout_points",
        ],
        patterns.detect_patterns: ["ctx"],
        patterns.pattern_set: ["records", "ctx"],
        patterns.pattern_evidence: ["tf_bars", "pivots", "ind", "trend_by_bar", "timeframe"],
    }
    for fn, names in expected.items():
        assert list(inspect.signature(fn).parameters) == names, fn.__name__
