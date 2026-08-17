"""Static assertions over the Phase 1 policy layer (POL-01..05, GOV-05).

Resolves the repo root relative to this file so the test works from any cwd,
matching the pattern established in conftest.py / test_repo_layout.py.
"""
from __future__ import annotations

import itertools
import re
from pathlib import Path

import pytest
import ruamel.yaml

from engine.risk.grandfather import load_grandfathered
from engine.risk.portfolio import load_portfolio_value

REPO_ROOT = Path(__file__).resolve().parents[2]

IPS_PATH = REPO_ROOT / "policy" / "IPS.md"
CONVICTION_MD_PATH = REPO_ROOT / "policy" / "conviction-scale.md"
CONVICTION_YML_PATH = REPO_ROOT / "policy" / "conviction-scale.yml"
LESSONS_PATH = REPO_ROOT / "policy" / "lessons.md"
REPORT_CONVENTIONS_PATH = REPO_ROOT / "policy" / "report-conventions.md"
RUBRICS_DIR = REPO_ROOT / "policy" / "rubrics"
UNIVERSE_DIR = REPO_ROOT / "universe"
GRANDFATHERED_YML_PATH = REPO_ROOT / "policy" / "grandfathered_breaches.yml"

YAML_SAFE = ruamel.yaml.YAML(typ="safe")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# POL-01
# ---------------------------------------------------------------------------

IPS_REQUIRED_HEADINGS = [
    "## Portfolio Value",
    "## Position Sizing",
    "## Liquidity",
    "## Exclusions",
    "## Turnover Ceiling",
    "## Minimum Holding Period",
    "## Monthly Token Budget",
    "## Grandfathered Breaches",
]

IPS_REQUIRED_VALUES = ["30%", "15%", "50%", "90%", "$20/month", "Rp 523,049,803"]

IPS_REQUIRED_ITEMS = IPS_REQUIRED_HEADINGS + IPS_REQUIRED_VALUES


@pytest.mark.parametrize("item", IPS_REQUIRED_ITEMS)
def test_ips_sections(item: str) -> None:
    """POL-01: parametrised so a missing heading or value names itself in the failure."""
    text = _read(IPS_PATH)
    assert item in text, f"policy/IPS.md is missing required item: {item}"


# ---------------------------------------------------------------------------
# POL-02
# ---------------------------------------------------------------------------

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _breach_table_rows(text: str) -> list[str]:
    m = re.search(r"^## Grandfathered Breaches\s*$", text, re.MULTILINE)
    assert m, "policy/IPS.md has no '## Grandfathered Breaches' section"
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    section = rest[: nxt.start()] if nxt else rest
    rows = []
    for line in section.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s|:-]+\|", s):  # separator row
            continue
        if s.lower().startswith("| subject "):  # header row
            continue
        rows.append(s)
    return rows


def test_ips_breach_table() -> None:
    text = _read(IPS_PATH)
    rows = _breach_table_rows(text)
    assert len(rows) == 5, f"expected exactly 5 data rows in the breach table, got {len(rows)}"

    m = re.search(r"^## Grandfathered Breaches\s*$", text, re.MULTILINE)
    assert m is not None, "policy/IPS.md missing '## Grandfathered Breaches' heading"
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    section_text = rest[: nxt.start()] if nxt else rest

    for subject in ("BBCA", "BBRI", "Financials"):
        matching = [r for r in rows if subject in r]
        assert matching, f"no breach row found for {subject}"
        row = matching[0]
        assert "BREACHED" in row, f"{subject} row does not contain BREACHED: {row}"
        assert DATE_RE.search(row), f"{subject} row does not carry a YYYY-MM-DD date: {row}"

    assert "freeze only" in section_text.lower(), "resolution clause 'freeze only' not found"
    assert "no new purchases" in section_text.lower(), "'no new purchases' phrase not found"


def test_ips_scopes_limits_to_holding() -> None:
    text = _read(IPS_PATH)
    assert "status: HOLDING" in text, "policy/IPS.md does not mention 'status: HOLDING' (D-26)"

    m = re.search(r"^## Scope\s*$", text, re.MULTILINE)
    assert m, "policy/IPS.md has no '## Scope' section"
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    scope_text = rest[: nxt.start()] if nxt else rest

    assert "SOLD" in scope_text, "## Scope does not mention SOLD positions"
    assert "contributes nothing" in scope_text.lower() or "nothing to any" in scope_text.lower(), (
        "## Scope does not state that a SOLD position contributes nothing to concentration"
    )


# ---------------------------------------------------------------------------
# D-10/D-11/D-13 -- Portfolio Value and grandfathered-breaches YAML/prose sync
# ---------------------------------------------------------------------------


def _cells(row: str) -> list[str]:
    """Split a Markdown table row like '| a | b | c |' into ['a', 'b', 'c']."""
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _pct_to_float(cell: str) -> float:
    return float(cell.strip().rstrip("%"))


def test_grandfathered_yaml_matches_the_ips_prose_table() -> None:
    text = _read(IPS_PATH)
    rows = _breach_table_rows(text)
    breached_rows = [row for row in rows if "BREACHED" in row]
    assert len(breached_rows) == 3, (
        f"expected exactly 3 BREACHED rows in the IPS.md grandfather table, got "
        f"{len(breached_rows)}"
    )

    parsed_rows = [_cells(row) for row in breached_rows]

    grandfathered = load_grandfathered(GRANDFATHERED_YML_PATH)
    for entry in grandfathered.breaches:
        if entry.subject_type == "sector":
            matches = [
                cells for cells in parsed_rows
                if cells[0].startswith(entry.subject)
            ]
        else:
            matches = [cells for cells in parsed_rows if cells[0] == entry.subject]
        assert matches, (
            f"policy/IPS.md's Grandfathered Breaches table has no BREACHED row matching "
            f"grandfathered_breaches.yml subject {entry.subject!r}"
        )
        cells = matches[0]
        prose_weight = _pct_to_float(cells[1])
        prose_cap = _pct_to_float(cells[2])
        assert prose_weight == entry.weight_pct, (
            f"policy/IPS.md's weight for {entry.subject!r} ({prose_weight}) does not match "
            f"grandfathered_breaches.yml's weight_pct ({entry.weight_pct})"
        )
        assert prose_cap == entry.applicable_cap_pct, (
            f"policy/IPS.md's applicable cap for {entry.subject!r} ({prose_cap}) does not match "
            f"grandfathered_breaches.yml's applicable_cap_pct ({entry.applicable_cap_pct})"
        )

    yaml_subjects = {(e.subject_type, e.subject) for e in grandfathered.breaches}
    for cells in parsed_rows:
        subject_cell = cells[0]
        matched = any(
            subject_cell == subject
            or (subject_type == "sector" and subject_cell.startswith(subject))
            for subject_type, subject in yaml_subjects
        )
        assert matched, (
            f"policy/IPS.md has a BREACHED row for {subject_cell!r} with no matching entry in "
            "grandfathered_breaches.yml"
        )


def test_grandfathered_yaml_dated_matches_ips_dated() -> None:
    text = _read(IPS_PATH)
    m = re.search(r"^## Grandfathered Breaches\s*$", text, re.MULTILINE)
    assert m, "policy/IPS.md has no '## Grandfathered Breaches' section"
    rest = text[m.end():]
    nxt = re.search(r"^## ", rest, re.MULTILINE)
    section_text = rest[: nxt.start()] if nxt else rest

    dated_match = re.search(r"Dated \*\*(\d{4}-\d{2}-\d{2})\*\*", section_text)
    assert dated_match, (
        "policy/IPS.md's '## Grandfathered Breaches' section has no 'Dated **YYYY-MM-DD**' line"
    )
    ips_dated = dated_match.group(1)

    grandfathered = load_grandfathered(GRANDFATHERED_YML_PATH)
    assert grandfathered.dated.isoformat() == ips_dated, (
        f"grandfathered_breaches.yml's dated ({grandfathered.dated.isoformat()}) does not match "
        f"policy/IPS.md's Grandfathered Breaches 'Dated' line ({ips_dated})"
    )


def test_ips_portfolio_value_parses() -> None:
    portfolio = load_portfolio_value(IPS_PATH)
    assert f"{portfolio.total_equity_idr:,}" == "523,049,803", (
        f"policy/IPS.md's parsed total_equity_idr ({portfolio.total_equity_idr}) does not "
        "round-trip to the comma-grouped string present in the document"
    )


# ---------------------------------------------------------------------------
# POL-03
# ---------------------------------------------------------------------------

EXPECTED_PROBABILITIES = [0.55, 0.62, 0.70, 0.78, 0.87]


def test_conviction_scale_complete() -> None:
    data = YAML_SAFE.load(CONVICTION_YML_PATH)
    mapping = data["conviction_probability"]
    assert sorted(mapping) == [1, 2, 3, 4, 5]

    values = [mapping[k] for k in sorted(mapping)]
    for v in values:
        assert isinstance(v, float), f"probability {v!r} is not a float"
        assert 0 < v < 1, f"probability {v} is not strictly between 0 and 1"

    for prev, nxt in itertools.pairwise(values):
        assert prev < nxt, f"conviction_probability is not strictly monotone increasing: {values}"

    assert values == EXPECTED_PROBABILITIES

    assert data["uncalibrated_until_graded"] == 20
    assert data["first_calibration_review_at"] == 50


def test_conviction_prose_matches_yaml() -> None:
    data = YAML_SAFE.load(CONVICTION_YML_PATH)
    mapping = data["conviction_probability"]
    prose = _read(CONVICTION_MD_PATH)

    for level, prob in mapping.items():
        pct = f"{round(prob * 100)}%"
        assert pct in prose, (
            f"conviction {level} -> {prob} ({pct}) not found in policy/conviction-scale.md; "
            "prose and YAML have drifted"
        )


# ---------------------------------------------------------------------------
# POL-04
# ---------------------------------------------------------------------------


def test_lessons_exists() -> None:
    assert LESSONS_PATH.exists(), "policy/lessons.md does not exist"
    assert LESSONS_PATH.stat().st_size > 0, "policy/lessons.md exists but is empty"


# ---------------------------------------------------------------------------
# POL-05
# ---------------------------------------------------------------------------

RUBRIC_FILES = ["initial.md", "delta.md", "earnings.md", "screener.md", "risk-sweep.md"]
SUBSTANTIVE_RUBRICS = ["delta.md", "earnings.md"]


@pytest.mark.parametrize("filename", RUBRIC_FILES)
def test_rubrics_present(filename: str) -> None:
    path = RUBRICS_DIR / filename
    assert path.exists(), f"policy/rubrics/{filename} does not exist"
    if filename in SUBSTANTIVE_RUBRICS:
        text = _read(path)
        line_count = len(text.splitlines())
        assert line_count > 15, f"{filename} has only {line_count} lines, expected > 15"
        assert "## Hard rules" in text, f"{filename} is missing '## Hard rules'"
        assert "as-of date" in text, f"{filename} is missing the phrase 'as-of date'"


# ---------------------------------------------------------------------------
# GOV-05
# ---------------------------------------------------------------------------

EVENT_LOG_TYPES = [
    "COVERAGE",
    "DELTA",
    "EARNINGS",
    "RATING",
    "RISK",
    "OVERRIDE",
    "NOTE",
    "CORRECTION",
]


def test_report_conventions_present() -> None:
    assert REPORT_CONVENTIONS_PATH.exists(), "policy/report-conventions.md does not exist"
    text = _read(REPORT_CONVENTIONS_PATH)
    for token in ["model_version", "engine_ver", "horizon_days", "newest-first"]:
        assert token in text, f"policy/report-conventions.md missing token: {token}"
    for event_type in EVENT_LOG_TYPES:
        assert event_type in text, f"policy/report-conventions.md missing event Type: {event_type}"


LIFECYCLE_RULES = [
    "status == HOLDING",
    "git mv watchlist/",
    "security_identity.py",
    "exit_reason",
    "rejection_reason",
]


@pytest.mark.parametrize("token", LIFECYCLE_RULES)
def test_lifecycle_conventions_present(token: str) -> None:
    text = _read(REPORT_CONVENTIONS_PATH)
    assert "## Security lifecycle" in text, (
        "policy/report-conventions.md missing '## Security lifecycle'"
    )
    assert token in text, f"policy/report-conventions.md missing lifecycle token: {token}"


# ---------------------------------------------------------------------------
# universe/ scaffolds
# ---------------------------------------------------------------------------


def test_universe_files_parse() -> None:
    for filename in ("candidates.yml", "excluded.yml", "tracked.yml"):
        path = UNIVERSE_DIR / filename
        assert path.exists(), f"universe/{filename} does not exist"
        data = YAML_SAFE.load(path)
        assert data is not None, f"universe/{filename} parsed to None"

    # tracked.yml added in Phase 3 (D-01/D-02, plan 03-02): the operator-authored ETL
    # ticker set, deliberately decoupled from watchlist/*.md. Kept as an explicit
    # allow-list (not a bare count) so a re-added watchlist.yml still fails this check.
    actual = sorted(p.name for p in UNIVERSE_DIR.glob("*.yml"))
    expected = ["candidates.yml", "excluded.yml", "tracked.yml"]
    assert actual == expected, (
        f"universe/*.yml set is {actual}, expected exactly {expected} "
        "(a re-added watchlist.yml would fail this equality check)"
    )


def test_superseded_universe_watchlist_absent() -> None:
    """Negative guard, duplicated deliberately from test_repo_layout.py (D-24, no dual-write).

    universe/watchlist.yml is superseded by watchlist/*.md. This guard is duplicated here
    because someone editing universe/ for policy reasons is the most likely path to
    re-introduce it, and the policy-layer test suite should catch it too.
    """
    stale_path = UNIVERSE_DIR / "watchlist.yml"
    assert not stale_path.exists(), (
        "universe/watchlist.yml is superseded by watchlist/*.md (D-24); "
        "a second holdings list is a dual-write, forbidden by CLAUDE.md"
    )
