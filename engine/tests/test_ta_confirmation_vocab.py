"""T-23-01: Tier 3 types carry no advice or rating vocabulary and no field that could hold a
resolution. Hermetic.
"""
from __future__ import annotations

import ast
import dataclasses
import re
import typing
from collections.abc import Iterable
from pathlib import Path

from engine.ta import types as T
from engine.tests.test_ta_evidence import BANNED

TIER3_LITERALS = (
    T.VolumeQuality, T.TrendVolumeLabel, T.ContractionBasis, T.DivergenceIndicator,
    T.DivergenceKind, T.DivergenceStatus, T.FailedMove, T.FailureKind, T.ConflictName,
)
TIER3_TYPES = (
    T.MomentumState, T.StructureRef, T.BreakoutVolume, T.PatternVolume, T.TrendVolume,
    T.VolumeClimax, T.VolumeContraction, T.VolumeSet, T.DivergenceFact, T.DivergenceEvent,
    T.FailedBreakout, T.Conflict, T.ConfirmationSet,
)
BANNED_TOKENS = frozenset({
    "buy", "sell", "hold", "accumulate", "overweight", "underweight", "target", "recommend",
    "recommendation", "undervalued", "overvalued", "fair", "outperform", "underperform",
    "signal", "trap", "likely", "verdict", "rating", "score", "bias", "winner", "action",
    "entry", "exit",
})
RESOLUTION_TOKENS = frozenset({
    "bias", "verdict", "net", "score", "resolved", "winner", "direction", "rank", "weight",
    "resolution",
})
# `macd_signal` names the MACD signal LINE (an indicator series, MOM-01), not a trading signal.
# The exemption is a single exact field name, so `buy_signal` and friends still fail.
INDICATOR_NAMES = frozenset({"macd_signal"})


def tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[_\W]+", name.lower()) if t}


def vocab_offenders(values: Iterable[str], banned: frozenset[str]) -> list[str]:
    return [v for v in values if v not in INDICATOR_NAMES and tokens(v) & banned]


def _literal_values() -> list[str]:
    return [str(v) for lit in TIER3_LITERALS for v in typing.get_args(lit)]


def _field_names() -> list[str]:
    return [f.name for cls in TIER3_TYPES for f in dataclasses.fields(cls)]


def test_tier3_literal_values_carry_no_banned_tokens() -> None:
    assert len(TIER3_LITERALS) == 9
    assert vocab_offenders(_literal_values(), BANNED_TOKENS) == []


def test_tier3_field_names_carry_no_banned_tokens() -> None:
    assert len(TIER3_TYPES) == 13
    assert vocab_offenders(_field_names(), BANNED_TOKENS) == []


def test_conflict_and_confirmation_set_have_no_resolution_fields() -> None:
    """CFL-01: a conflict or confirmation set has no field that could hold a resolution."""
    for cls in (T.Conflict, T.ConfirmationSet):
        names = [f.name for f in dataclasses.fields(cls)]
        assert vocab_offenders(names, RESOLUTION_TOKENS) == [], cls.__name__


def test_banned_regex_also_clean() -> None:
    text = " ".join(_literal_values() + _field_names())
    assert BANNED.search(text) is None


def test_vocab_scanner_bites() -> None:
    assert vocab_offenders(["buy_signal"], BANNED_TOKENS) == ["buy_signal"]
    assert vocab_offenders(["net_direction"], RESOLUTION_TOKENS) == ["net_direction"]


# ------------------------------------------------------------------------------------ CFL-01 scans
REPO_ROOT = Path(__file__).resolve().parents[2]
CONFLICT_TOKENS = frozenset({
    "find_conflicts", "Conflict", "ConflictName", "CONFLICT_NAMES", "conflicts",
})
DIRECTIONAL_RETURN_TOKENS = frozenset({
    "Direction", "Trend", "TextbookBias", "BreakoutDirection", "AlignmentLabel",
    "DivergenceKind", "LevelSide",
    # Tier 4 (T-24-03): no conflict-reading function may return a Tier 4 directional type.
    "SetupType", "SynthSide", "ScenarioCondition", "ScenarioImplication", "ComponentReading",
    "Activation", "Setup",
})


def _identifiers(node: ast.AST) -> set[str]:
    """Exact identifiers in a subtree (Name.id, Attribute.attr, arg.arg, quoted annotations)."""
    out: set[str] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.arg):
            out.add(n.arg)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", n.value))
    return out


def verdict_offenders(source: str, path: str) -> list[str]:
    """CFL-01: functions that read conflicts yet return a directional type."""
    offenders: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.returns is None:
            continue
        args = (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
        reads = _identifiers(ast.Module(body=list(node.body), type_ignores=[]))
        reads |= {a.arg for a in args}
        for a in args:
            if a.annotation is not None:
                reads |= _identifiers(a.annotation)
        if reads & CONFLICT_TOKENS and _identifiers(node.returns) & DIRECTIONAL_RETURN_TOKENS:
            offenders.append(f"{path}:{node.lineno} {node.name}")
    return offenders


def _production_files() -> list[Path]:
    files: list[Path] = []
    for top in ("engine", "mcp_servers", "scripts"):
        root = REPO_ROOT / top
        if not root.exists():
            continue
        for p in root.rglob("*.py"):
            rel = p.relative_to(REPO_ROOT).parts
            if ".venv" in rel or (rel[0] == "engine" and len(rel) > 1 and rel[1] == "tests"):
                continue
            files.append(p)
    return sorted(files)


def test_no_function_resolves_conflicts_to_a_direction() -> None:
    """CFL-01: no production function reading conflicts returns a directional type."""
    files = _production_files()
    assert files
    offenders: list[str] = []
    for p in files:
        offenders += verdict_offenders(p.read_text("utf-8"), str(p.relative_to(REPO_ROOT)))
    assert offenders == []


def test_verdict_scanner_bites() -> None:
    """CFL-01: the scanner flags a conflict-to-direction function and ignores near-misses."""
    bad = "def net(conflicts: tuple[Conflict, ...]) -> Direction:\n    return 'bullish'\n"
    assert len(verdict_offenders(bad, "x.py")) == 1
    near = "def f(conflicts: tuple[Conflict, ...]) -> TrendVolume:\n    return None\n"
    assert verdict_offenders(near, "x.py") == []
    tier4 = "def pick(conflicts: tuple[Conflict, ...]) -> SetupType:\n    return 'range_bound'\n"
    assert len(verdict_offenders(tier4, "x.py")) == 1


def _imports_conflicts(tree: ast.AST) -> bool:
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            if n.module == "engine.ta.conflicts":
                return True
            if n.module == "engine.ta" and any(a.name == "conflicts" for a in n.names):
                return True
        if isinstance(n, ast.Import) and any(a.name == "engine.ta.conflicts" for a in n.names):
            return True
    return False


def test_only_confirmation_consumes_conflicts() -> None:
    """CFL-01: outside tests, only engine/ta/confirmation.py imports engine.ta.conflicts."""
    consumers = [
        str(p.relative_to(REPO_ROOT))
        for p in _production_files()
        if _imports_conflicts(ast.parse(p.read_text("utf-8")))
    ]
    assert consumers == ["engine/ta/confirmation.py"]


def test_conflicts_listed_in_vocabulary_order_on_real_fixtures() -> None:
    """CFL-01: conflicts come out in CONFLICT_NAMES order on every deep fixture and timeframe."""
    from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture
    from engine.tests.test_ta_confirmation import _confirm

    for path in deep_fixture_paths():
        _, bars, days = load_deep_fixture(path)
        for tf in T.TIMEFRAMES:
            names = [c.name for c in _confirm(bars, days, tf).conflicts]
            assert names == sorted(names, key=T.CONFLICT_NAMES.index), (path.stem, tf)
            assert len(names) == len(set(names))
