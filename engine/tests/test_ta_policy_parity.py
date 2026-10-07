"""TA-03 / criterion 2: the documented rule set is what the code implements (verified).

policy/ta-structure.md == engine.ta.rules.RULES (IDs and text) and its parameter table ==
engine.ta.params (numerically). Hermetic: reads files only.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path

import pytest

from engine.ta import params, rules

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY = REPO_ROOT / "policy" / "ta-structure.md"
RULE_RE = re.compile(r"^- \*\*([A-Z]+-\d{2})\*\*: (.+)$", re.MULTILINE)
PARAM_RE = re.compile(r"^\| `([A-Z][A-Z0-9_]*)` \| ([0-9]+(?:\.[0-9]+)?) \|", re.MULTILINE)
NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
INT_PARAM_RE = re.compile(
    r"(_BARS(_.*)?|_PERIOD|_CAP|_DP)$|^STRENGTH_.*_MIN$|^MIN_SWINGS_PER_KIND$|^MAX_"
)


def _text() -> str:
    return POLICY.read_text("utf-8")


def parse_rules(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for rule_id, statement in RULE_RE.findall(text):
        if rule_id in found:
            raise ValueError(f"duplicate rule id {rule_id}")
        found[rule_id] = statement.strip()
    return found


def parse_params(text: str) -> dict[str, Decimal]:
    return {name: Decimal(value) for name, value in PARAM_RE.findall(text)}


def code_params() -> dict[str, Decimal | int]:
    return {
        n: v for n, v in vars(params).items()
        if NAME_RE.match(n) and isinstance(v, (Decimal, int))
    }


def param_mismatches(doc: dict[str, Decimal], code: dict[str, Decimal | int]) -> list[str]:
    out: list[str] = []
    for name in sorted(set(doc) | set(code)):
        if name not in doc:
            out.append(f"{name}: in params.py, missing from policy table")
        elif name not in code:
            out.append(f"{name}: in policy table, missing from params.py")
        elif doc[name] != Decimal(str(code[name])):
            out.append(f"{name}: policy {doc[name]} != code {code[name]}")
    return out


def test_rule_counts_by_prefix() -> None:
    parsed = parse_rules(_text())
    counts: dict[str, int] = {}
    for rule_id in parsed:
        prefix = rule_id.split("-")[0]
        counts[prefix] = counts.get(prefix, 0) + 1
    assert counts == {"STRUCT": 4, "BOS": 4, "CHOCH": 2, "ZONE": 9, "BRK": 10, "MTF": 5}
    assert len(parsed) == 34


def test_policy_rules_equal_registry() -> None:
    assert parse_rules(_text()) == rules.RULES


def test_policy_params_equal_code() -> None:
    doc = parse_params(_text())
    assert len(doc) == 29
    assert set(doc) == set(code_params())
    assert param_mismatches(doc, code_params()) == []


def test_params_are_decimal_or_int() -> None:
    for name, value in code_params().items():
        assert not isinstance(value, bool), name
        assert not isinstance(value, float), name
        if INT_PARAM_RE.search(name):
            assert isinstance(value, int), name
        else:
            assert isinstance(value, Decimal), name


def test_bite_param_drift_is_detected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(params, "CLUSTER_WIDTH_ATR", Decimal("0.80"))
    mismatches = param_mismatches(parse_params(_text()), code_params())
    assert mismatches != []
    assert any("CLUSTER_WIDTH_ATR" in m for m in mismatches)


def test_bite_rule_drift_is_detected() -> None:
    drifted = _text().replace("**BOS-02**: Breaks are", "**BOS-02**: Breaks might be", 1)
    assert parse_rules(drifted) != rules.RULES


def test_rule_modules_cover_prefixes() -> None:
    assert set(rules.RULE_MODULES) == {"STRUCT", "BOS", "CHOCH", "ZONE", "BRK", "MTF"}
    for key in rules.RULES:
        assert re.fullmatch(r"[A-Z]+-\d{2}", key)
        assert key.split("-")[0] in rules.RULE_MODULES


def test_policy_doc_structure_and_evidence_only() -> None:
    text = _text()
    for heading in ("## Rules", "## Parameters", "## Decisions", "## Known limitations"):
        assert heading in text
    assert "never carries BUY, SELL or HOLD, a rating" in text


# ---------------------------------------------------------------------------------------------
# Plan 21-09: rule -> code marker -> test coverage, and no hidden tunables (criterion 2).
# ---------------------------------------------------------------------------------------------

TIER1_MODULES = ("structure", "levels", "breakouts", "alignment", "evidence", "indicators")
TESTS_DIR = Path(__file__).resolve().parent


def missing_markers(rule_ids: Iterable[str], text: str) -> list[str]:
    """Rule IDs with no `# RULE-ID` marker comment in text."""
    return [r for r in rule_ids if not re.search(rf"#\s*{re.escape(r)}\b", text)]


def test_every_rule_marked_in_its_module() -> None:
    by_module: dict[str, list[str]] = {}
    for rule_id in rules.RULES:
        by_module.setdefault(rules.RULE_MODULES[rule_id.split("-")[0]], []).append(rule_id)
    missing: list[str] = []
    for rel, ids in by_module.items():
        text = (REPO_ROOT / rel).read_text("utf-8")
        missing += [f"{rel}: {r}" for r in missing_markers(ids, text)]
    assert missing == []


def _tier1_test_texts() -> list[str]:
    return [
        p.read_text("utf-8")
        for p in sorted(TESTS_DIR.glob("test_ta_*.py"))
        if p.name != "test_ta_policy_parity.py"
    ]


def test_every_rule_has_a_test() -> None:
    texts = _tier1_test_texts()
    untested = [
        r for r in rules.RULES
        if not any(re.search(rf'"""{re.escape(r)}(?!\d)', t) for t in texts)
    ]
    assert untested == []


def test_marker_scan_bites() -> None:
    ids = ["BOS-01", "BOS-02"]
    assert missing_markers(ids, "x = 1  # BOS-01 close above\n") == ["BOS-02"]
    assert missing_markers(ids, "# BOS-011 is not BOS-01\n") == ["BOS-01", "BOS-02"]
    assert missing_markers(ids, "# BOS-01\n# BOS-02\n") == []


def test_indicator_periods_match_params() -> None:
    from engine.ta import indicators

    assert indicators._ATR_PERIOD == params.ATR_PERIOD
    assert indicators._VOLUME_MA_PERIOD == params.VOLUME_MA_PERIOD
    assert indicators._SMA_LONG_PERIOD == params.SMA_LONG_PERIOD


def test_no_fractional_literals_outside_params() -> None:
    import ast

    offenders: list[str] = []
    for name in TIER1_MODULES:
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


def test_public_signatures_have_no_tunables() -> None:
    import inspect

    from engine.ta.alignment import alignment_label
    from engine.ta.breakouts import detect_breakouts
    from engine.ta.evidence import compute_ta_evidence
    from engine.ta.levels import build_zones, zone_bands
    from engine.ta.structure import analyze_structure

    expected: dict[Callable[..., object], list[str]] = {
        analyze_structure: ["tf_bars", "pivots", "atr14"],
        zone_bands: ["ctx", "end_index"],
        build_zones: ["ctx"],
        detect_breakouts: ["ctx", "structure"],
        alignment_label: ["daily", "weekly", "monthly", "near_resistance", "near_support"],
        compute_ta_evidence: ["ticker", "bars", "trading_days", "as_of", "pivots"],
    }
    for fn, names in expected.items():
        assert list(inspect.signature(fn).parameters) == names, fn.__name__
