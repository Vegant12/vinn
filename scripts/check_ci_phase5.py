"""scripts/check_ci_phase5.py -- plan 05-11 Task 1's verify command. Loads
.github/workflows/ci.yml with ruamel.yaml's safe loader and asserts the CI-shape properties this
plan's acceptance criteria and threat register (T-05-56..T-05-61) require, rather than trusting
that a hand-edited YAML file still parses the way its authoring comment claims it does.

Exits 0 on success, prints a message and exits 1 on the first violation found.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ruamel.yaml import YAML

CI_PATH = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"


def _fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def main() -> int:
    yaml = YAML(typ="safe")
    with CI_PATH.open("r", encoding="utf-8") as fh:
        doc = yaml.load(fh)

    jobs = doc.get("jobs", {})

    if "trigger-replay" not in jobs:
        return _fail("'trigger-replay' job is missing from jobs")
    if "trig05-no-journal" not in jobs:
        return _fail("'trig05-no-journal' job is missing from jobs")

    trigger_replay = jobs["trigger-replay"]
    steps = trigger_replay.get("steps", [])
    if not any("must not silently skip" in (step.get("name") or "") for step in steps):
        return _fail(
            "'trigger-replay' job has no step whose name contains 'must not silently skip'"
        )

    def _job_run_text(job: dict[str, object]) -> str:
        parts: list[str] = []
        for step in job.get("steps", []):  # type: ignore[union-attr]
            run = step.get("run")
            if isinstance(run, str):
                parts.append(run)
        return "\n".join(parts)

    tests_job = jobs.get("tests", {})
    event_log_job = jobs.get("event-log", {})
    if "ruleset_lock" not in _job_run_text(tests_job):
        return _fail("'ruleset_lock' does not appear in the 'tests' job's run steps")
    if "ruleset_lock" not in _job_run_text(event_log_job):
        return _fail("'ruleset_lock' does not appear in the 'event-log' job's run steps")

    trig05_text = str(jobs["trig05-no-journal"])
    if "postgres" in trig05_text.lower():
        return _fail("'postgres' appears inside the 'trig05-no-journal' job definition")

    print("OK: trigger-replay, trig05-no-journal, and ruleset-lock CI shape all verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
