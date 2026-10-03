"""scripts/run_reflection.py -- REFL-01 (Phase 18). On-demand reflection run (D-02).

Reads thesis diffs (git history of positions/), ledger/overrides.jsonl and stored R3 artifacts at
the journal head, detects process-conformance patterns (D-06) and counts them in code, applies the
occurrence floor from policy/IPS.md (REFL-06), and writes policy/lessons.md ONLY through the
idx-journal write_lessons tool (D-03). The reflect agent is launched only when new prose is
needed; otherwise nothing is spent. Never scheduled; run it yourself.

Rerun this after a prediction is graded: CI fails until the lessons.md banner matches the ledger.

Usage:
    uv run python scripts/run_reflection.py            # gather, detect, write
    uv run python scripts/run_reflection.py --dry-run  # print drafts/prompt; no spend
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from fastmcp.exceptions import ToolError

from engine.analysis.budget import BudgetExceeded, assert_budget_available, load_ceilings
from engine.analysis.cli_result import AgentDispatchError, AgentResult
from engine.analysis.dispatch import run_agent
from engine.etl.announcements import JAKARTA_TZ
from engine.journal.backend import BackendUnavailable, JournalDiverged, LocalCloneBackend
from engine.journal.cas import JournalLockUnavailable
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log
from engine.reflection.agent import (
    build_reflect_prompt,
    load_reflect_spec,
    verify_against_drafts,
    write_lessons_in_process,
)
from engine.reflection.detectors import detect_all
from engine.reflection.drafts import build_drafts
from engine.reflection.evidence import EvidenceUnverifiable, gather_evidence
from engine.reflection.loaders import IPS_PATH, LessonPolicyError, parse_lesson_floor
from engine.reflection.render import LESSONS_REL_PATH, LessonsFormatError, parse_lessons

REPO_ROOT = Path(__file__).resolve().parents[1]

Launcher = Callable[..., AgentResult]


def _budget_gate(repo_root: Path, today: dt.date) -> float:
    ceilings = load_ceilings(repo_root / "policy/IPS.md")
    assert_budget_available(
        read_run_log(repo_root / RUN_LOG_PATH), as_of=today, ceilings=ceilings
    )
    return ceilings.per_agent_usd


def _err(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 1


def main(
    argv: list[str],
    *,
    repo_root: Path = REPO_ROOT,
    launch: Launcher = run_agent,
    budget_gate: Callable[[Path, dt.date], float] = _budget_gate,
    today: dt.date | None = None,
) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0
    dry_run = "--dry-run" in argv[1:]
    today = today or dt.datetime.now(JAKARTA_TZ).date()

    backend = LocalCloneBackend(repo_root)
    try:
        if backend.dirty_paths([LESSONS_REL_PATH]):
            return _err(
                f"{LESSONS_REL_PATH} has uncommitted local edits; commit or stash them first"
            )
        head, blob = backend.read_head(LESSONS_REL_PATH)
    except (
        BackendUnavailable, subprocess.CalledProcessError, JournalLockUnavailable, JournalDiverged,
    ) as exc:
        return _err(
            f"journal unreachable or misaligned ({exc}); aborting -- no analysis is produced "
            "that cannot be persisted"
        )
    if blob is None:
        return _err(f"{LESSONS_REL_PATH} missing at HEAD ({head[:7]})")

    try:
        ips = backend.read_file(IPS_PATH.as_posix(), at=head)
        if ips is None:
            return _err("policy/IPS.md missing at HEAD")
        floor = parse_lesson_floor(ips.decode("utf-8"), source="policy/IPS.md")
        existing = parse_lessons(
            (backend.read_file(LESSONS_REL_PATH, at=head) or b"").decode("utf-8")
        )
    except (LessonPolicyError, LessonsFormatError) as exc:
        return _err(str(exc))

    try:
        bundle = gather_evidence(repo_root, at=head)
    except EvidenceUnverifiable as exc:
        return _err(str(exc))
    plan = build_drafts(
        detect_all(bundle), existing.lessons, floor=floor, evidence_through=bundle.evidence_through
    )

    counts = {s: sum(1 for d in plan.drafts if d.status == s) for s in ("active", "unpromoted")}
    print(
        f"floor={floor} drafts: active={counts['active']} unpromoted={counts['unpromoted']} "
        f"retained={len(plan.retained)} prose_needed={plan.needs_prose()}"
    )

    if dry_run:
        if plan.needs_prose():
            print(build_reflect_prompt(plan, expected_head=head, expected_blob=blob))
        else:
            print(
                json.dumps(
                    [x.model_dump(mode="json") for x in plan.complete_lessons()], indent=2
                )
            )
        return 0

    if not plan.needs_prose():
        try:
            out = write_lessons_in_process(
                plan.complete_lessons(),
                evidence_through=plan.evidence_through,
                expected_head=head,
                expected_blob=blob,
            )
        except ToolError as exc:
            return _err(f"write_lessons refused: {exc}")
        data = out.get("data")
        committed = isinstance(data, dict) and data.get("committed")
        print("committed lessons.md" if committed else "no_change: lessons.md already matches")
        return 0

    try:
        max_usd = budget_gate(repo_root, today)
    except BudgetExceeded as exc:
        return _err(f"token budget gate refused the run: {exc}")
    try:
        spec = load_reflect_spec(repo_root)
        result = launch(
            spec,
            prompt=build_reflect_prompt(plan, expected_head=head, expected_blob=blob),
            repo_root=repo_root,
            max_budget_usd=max_usd,
        )
    except AgentDispatchError as exc:
        return _err(f"reflect agent failed: {exc}")

    try:
        new_head, _ = backend.read_head(LESSONS_REL_PATH)
        written = parse_lessons(
            (backend.read_file(LESSONS_REL_PATH, at=new_head) or b"").decode("utf-8")
        ).lessons
    except (
        BackendUnavailable, subprocess.CalledProcessError, JournalLockUnavailable, JournalDiverged,
        LessonsFormatError,
    ) as exc:
        return _err(f"could not re-read {LESSONS_REL_PATH} after the run ({exc}); aborting")
    problems = verify_against_drafts(written, plan)
    if problems:
        return _err(
            f"{LESSONS_REL_PATH} at {new_head[:7]} does not match the drafts: "
            + "; ".join(problems)
            + f". The commit {new_head} ALREADY LANDED and was pushed; get_lessons will serve it "
            f"to R3. Recover with `git revert {new_head}` (push the revert) and rerun."
        )
    print(f"reflect run ok: tokens={result.tokens} cost_usd={result.cost_usd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
