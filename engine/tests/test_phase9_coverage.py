"""engine/tests/test_phase9_coverage.py -- PIPE-01..18 requirement-to-artifact coverage, and the
THIRD enforcement layer (`engine/checks/analysis_artifacts.py`) that re-validates every
COMMITTED analysis artifact.

Mirrors test_phase6_coverage.py's/test_phase8_coverage.py's role: a single file asserting the
phase's own durable guarantees hold against what was actually shipped. Behaviors 1-8 (this
task) cover the CI check itself; behaviors 9-14 (plan 09-13 Task 3) bind each of the eighteen
PIPE ids to a test file, a plan, a CI step name and 09-VALIDATION.md's test map.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import frontmatter
import pytest

# The rest of this codebase reads YAML through ruamel.yaml (round-trip, diff-hygiene) or
# python-frontmatter's own handler -- never plain PyYAML -- so no `types-PyYAML` stub package is
# a project dependency. This is the one file that parses .github/workflows/ci.yml, a plain YAML
# document with no round-trip requirement, so `yaml.safe_load` (already this codebase's own
# convention for reading ci.yml in shell verify commands, e.g. plan 09-13 Task 2's <verify>) is
# the right tool; the import is just untyped.
import yaml  # type: ignore[import-untyped]

import engine.checks.analysis_artifacts as analysis_artifacts_module
from engine.analysis.artifact_io import artifact_rel_path, render_artifact
from engine.checks.analysis_artifacts import ANALYSIS_GLOB, check_artifacts, main
from engine.journal.frontmatter_io import RuamelYAMLHandler
from engine.schema.analysis_artifact import AnalysisArtifact

_DATE = dt.date(2026, 8, 25)
_HANDLER = RuamelYAMLHandler()

REPO_ROOT = Path(__file__).resolve().parents[2]
PLAN_DIR = REPO_ROOT / ".planning" / "phases" / "09-analysis-pipeline"

# Every id this phase owns. Declared once here so Tests 9-12 all check against the same list --
# a requirement missing from any one of {a test file, a plan, 09-VALIDATION.md, a CI step name}
# fails, so the four surfaces cannot silently drift apart.
PIPE_REQUIREMENTS: tuple[str, ...] = tuple(f"PIPE-{n:02d}" for n in range(1, 19))

# This codebase's own shorthand -- every Phase 9 test-file docstring and this plan's own CI step
# names write "PIPE-05/06/07/10/11" rather than repeating "PIPE-" per id. A literal substring
# search for "PIPE-06" would never match that convention, so Tests 9/12 expand it instead.
_PIPE_RUN_RE = re.compile(r"PIPE-\d{2}(?:/\d{2})*")


def _pipe_ids_in_text(text: str) -> set[str]:
    ids: set[str] = set()
    for run in _PIPE_RUN_RE.findall(text):
        parts = run.split("/")
        ids.add(parts[0])
        for p in parts[1:]:
            ids.add(f"PIPE-{p}")
    return ids


def _finding(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "label": "rsi14",
        "value": "62.3",
        "as_of": _DATE,
        "source": "postgres:indicators",
    }
    base.update(overrides)
    return base


def _gap(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {"tier": "DEGRADED", "detail": "ownership feed stale"}
    base.update(overrides)
    return base


def _valid_a2(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "date": _DATE,
        "agent_id": "A2",
        "data_confidence": 4,
        "data_asof": _DATE,
        "sources": ["postgres:indicators"],
        "findings": [_finding()],
        "narrative": "RSI14 sits at 62.3, up from 58 last week.",
        "changes_since_last_run": "RSI crossed above 60.",
        "data_gaps": [_gap()],
    }
    base.update(overrides)
    return base


def _write(tmp_path: Path, *, ticker: str, date: dt.date, agent_id: str, text: str) -> Path:
    rel = artifact_rel_path(ticker=ticker, date=date, agent_id=agent_id)
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _mutate_metadata(rendered: str, **changes: object) -> str:
    """Simulate a hand edit: parse frontmatter, mutate the metadata dict, re-dump."""
    post = frontmatter.loads(rendered, handler=_HANDLER)
    for key, value in changes.items():
        post.metadata[key] = value
    return frontmatter.dumps(post, handler=_HANDLER)


# ---------------------------------------------------------------------------
# Test 1 -- one valid artifact, no problems
# ---------------------------------------------------------------------------


def test_one_valid_artifact_no_problems(tmp_path: Path) -> None:
    artifact = AnalysisArtifact(**_valid_a2())
    rendered = render_artifact(artifact)
    _write(tmp_path, ticker="BBCA", date=_DATE, agent_id="A2", text=rendered)

    assert check_artifacts(tmp_path) == []


# ---------------------------------------------------------------------------
# Test 2 -- hand-edited rating vocabulary in narrative -> PIPE-05
# ---------------------------------------------------------------------------


def test_hand_edited_rating_vocabulary_produces_pipe05_problem(tmp_path: Path) -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_a2()))
    corrupted = _mutate_metadata(rendered, narrative="the stock looks undervalued")
    path = _write(tmp_path, ticker="BBCA", date=_DATE, agent_id="A2", text=corrupted)

    problems = check_artifacts(tmp_path)
    assert len(problems) == 1
    assert str(path.relative_to(tmp_path)) in problems[0]
    assert "PIPE-05" in problems[0]
    assert "undervalued" in problems[0]


# ---------------------------------------------------------------------------
# Test 3 -- hand-edited data_gaps: [] -> PIPE-07
# ---------------------------------------------------------------------------


def test_hand_edited_empty_data_gaps_produces_pipe07_problem(tmp_path: Path) -> None:
    rendered = render_artifact(AnalysisArtifact(**_valid_a2()))
    corrupted = _mutate_metadata(rendered, data_gaps=[])
    _write(tmp_path, ticker="BBCA", date=_DATE, agent_id="A2", text=corrupted)

    problems = check_artifacts(tmp_path)
    assert len(problems) == 1
    assert "PIPE-07" in problems[0]


# ---------------------------------------------------------------------------
# Test 4 -- filename stem disagrees with frontmatter agent_id
# ---------------------------------------------------------------------------


def test_filename_stem_disagrees_with_agent_id(tmp_path: Path) -> None:
    # Content says A4; the file is committed as a2.md -- read_analysis_artifacts would report
    # the stem "a2" as the agent id, resolving a citation against the wrong analyst.
    artifact = AnalysisArtifact(**_valid_a2(agent_id="A4"))
    rendered = render_artifact(artifact)
    path = _write(tmp_path, ticker="BBCA", date=_DATE, agent_id="A2", text=rendered)

    problems = check_artifacts(tmp_path)
    assert len(problems) == 1
    assert str(path.relative_to(tmp_path)) in problems[0]
    assert "a2" in problems[0]
    assert "A4" in problems[0]


# ---------------------------------------------------------------------------
# Test 5 -- directory path disagrees with frontmatter ticker/date
# ---------------------------------------------------------------------------


def test_directory_disagrees_with_ticker_and_date(tmp_path: Path) -> None:
    artifact = AnalysisArtifact(**_valid_a2(ticker="BBCA", date=_DATE))
    rendered = render_artifact(artifact)
    # Committed under BBRI/2026-08-26 while the frontmatter says BBCA/2026-08-25.
    path = _write(
        tmp_path, ticker="BBRI", date=dt.date(2026, 8, 26), agent_id="A2", text=rendered
    )

    problems = check_artifacts(tmp_path)
    # Both the directory's ticker AND date disagree with the frontmatter, so two distinct
    # problems are reported -- one per mismatch, each naming the file.
    assert len(problems) == 2
    joined = "\n".join(problems)
    assert str(path.relative_to(tmp_path)) in joined
    assert "BBRI" in joined and "BBCA" in joined
    assert "2026-08-26" in joined and "2026-08-25" in joined


# ---------------------------------------------------------------------------
# Test 6 -- no frontmatter at all -> a problem, never a traceback
# ---------------------------------------------------------------------------


def test_no_frontmatter_produces_a_problem_not_a_traceback(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        ticker="BBCA",
        date=_DATE,
        agent_id="A2",
        text="# Just a markdown file\n\nNo frontmatter here.\n",
    )

    problems = check_artifacts(tmp_path)
    assert len(problems) == 1
    assert str(path.relative_to(tmp_path)) in problems[0]


# ---------------------------------------------------------------------------
# Test 7 -- empty or absent analysis/ directory -> no problems, no raise
# ---------------------------------------------------------------------------


def test_absent_analysis_directory_is_clean(tmp_path: Path) -> None:
    assert not (tmp_path / "analysis").exists()
    assert check_artifacts(tmp_path) == []


def test_empty_analysis_directory_is_clean(tmp_path: Path) -> None:
    (tmp_path / "analysis").mkdir()
    assert check_artifacts(tmp_path) == []


def test_analysis_glob_is_the_documented_shape() -> None:
    assert ANALYSIS_GLOB == "analysis/*/*/*.md"


# ---------------------------------------------------------------------------
# Test 8 -- main() returns 0/1 and prints each problem on its own line
# ---------------------------------------------------------------------------


def test_main_returns_0_and_prints_ok_when_clean(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(analysis_artifacts_module, "check_artifacts", lambda repo_root: [])
    rc = main()
    out = capsys.readouterr().out
    assert rc == 0
    assert "OK" in out


def test_main_returns_1_and_prints_each_problem_on_its_own_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        analysis_artifacts_module,
        "check_artifacts",
        lambda repo_root: ["problem one", "problem two"],
    )
    rc = main()
    lines = capsys.readouterr().out.splitlines()
    assert rc == 1
    assert "problem one" in lines
    assert "problem two" in lines


# ---------------------------------------------------------------------------
# Test 9 -- every PIPE id is named in at least one engine/tests/*.py file
# ---------------------------------------------------------------------------


def test_every_pipe_requirement_has_a_named_test() -> None:
    found: set[str] = set()
    for path in sorted((REPO_ROOT / "engine" / "tests").glob("*.py")):
        found |= _pipe_ids_in_text(path.read_text(encoding="utf-8"))
    missing = sorted(set(PIPE_REQUIREMENTS) - found)
    assert not missing, missing


# ---------------------------------------------------------------------------
# Test 10 -- every PIPE id is claimed by at least one plan's requirements: frontmatter --
# the plan set and the requirement list cannot drift apart.
# ---------------------------------------------------------------------------


def test_every_pipe_requirement_is_claimed_by_a_plan() -> None:
    claimed: set[str] = set()
    for path in sorted(PLAN_DIR.glob("*-PLAN.md")):
        post = frontmatter.loads(path.read_text(encoding="utf-8"))
        reqs = post.metadata.get("requirements")
        if isinstance(reqs, list):
            claimed.update(str(r) for r in reqs)
    missing = sorted(set(PIPE_REQUIREMENTS) - claimed)
    assert not missing, missing


# ---------------------------------------------------------------------------
# Test 11 -- every test file 09-VALIDATION.md's test map names actually exists on disk
# ---------------------------------------------------------------------------


def test_every_validation_md_test_file_exists() -> None:
    text = (PLAN_DIR / "09-VALIDATION.md").read_text(encoding="utf-8")
    names = sorted(set(re.findall(r"pytest\s+engine/tests/(\S+?\.py)", text)))
    assert names, "no test files parsed out of 09-VALIDATION.md -- regex or file moved"
    missing = [n for n in names if not (REPO_ROOT / "engine" / "tests" / n).exists()]
    assert not missing, missing


# ---------------------------------------------------------------------------
# Test 12 -- the analysis-pipeline CI job names every PIPE id across its step names
# ---------------------------------------------------------------------------


def test_ci_analysis_pipeline_job_names_every_pipe_requirement() -> None:
    doc = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    ))
    job = doc["jobs"]["analysis-pipeline"]
    names_text = "\n".join(step.get("name", "") for step in job["steps"])
    found = _pipe_ids_in_text(names_text)
    missing = sorted(set(PIPE_REQUIREMENTS) - found)
    assert not missing, missing


# ---------------------------------------------------------------------------
# Test 13 -- the phase's non-code deliverables exist -- asserted, not assumed
# ---------------------------------------------------------------------------


def test_non_code_deliverables_exist() -> None:
    missing: list[str] = []

    for agent in ("a2", "a4", "a5", "r3"):
        path = REPO_ROOT / ".claude" / "agents" / f"{agent}.md"
        if not path.exists():
            missing.append(str(path))

    for name in ("a-tier.json", "r3.json"):
        path = REPO_ROOT / ".claude" / "mcp-configs" / name
        if not path.exists():
            missing.append(str(path))

    routing_path = REPO_ROOT / "policy" / "routing.yml"
    if not routing_path.exists():
        missing.append(str(routing_path))

    ips_path = REPO_ROOT / "policy" / "IPS.md"
    if not ips_path.exists() or "## LLM Run Ceilings" not in ips_path.read_text(
        encoding="utf-8"
    ):
        missing.append(f"{ips_path} missing '## LLM Run Ceilings'")

    assert not missing, missing


# ---------------------------------------------------------------------------
# Test 14 -- RUNBOOK.md documents Phase 9's operational surface and known limits
# ---------------------------------------------------------------------------


def test_runbook_has_phase9_known_limits() -> None:
    text = (REPO_ROOT / "RUNBOOK.md").read_text(encoding="utf-8")
    assert "Known limits (Phase 9)" in text
    for needle in ("PENDING_DECISION", "policy/routing.yml", "reports/miscalibration/"):
        assert needle in text, f"RUNBOOK.md missing {needle!r}"
