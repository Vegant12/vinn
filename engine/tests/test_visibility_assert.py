"""GOV-01: static structural test for .github/workflows/repo-visibility.yml.

The workflow's actual logic is bash executed by GitHub Actions, so this test
parses the YAML and asserts its structure rather than executing it.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "repo-visibility.yml"


def _load_workflow() -> dict[Any, Any]:
    yaml = YAML(typ="safe")
    with WORKFLOW_PATH.open(encoding="utf-8") as fh:
        result: dict[Any, Any] = yaml.load(fh)
        return result


def test_triggers_present() -> None:
    doc = _load_workflow()
    # YAML 1.1 parses the bare key `on` as the boolean True.
    triggers = doc.get("on")
    if triggers is None:
        triggers = doc.get(True)
    assert triggers is not None, "workflow has no top-level trigger mapping"
    for key in ("public", "push", "workflow_dispatch", "schedule"):
        assert key in triggers, f"trigger '{key}' missing from workflow"


def test_permissions_are_read_only() -> None:
    doc = _load_workflow()
    assert doc["permissions"] == {"contents": "read"}


def test_first_step_asserts_private() -> None:
    doc = _load_workflow()
    steps = doc["jobs"]["assert-private"]["steps"]
    first_run = steps[0]["run"]
    assert '!= "true"' in first_run
    assert "exit 1" in first_run


def test_second_step_guards_public_event() -> None:
    doc = _load_workflow()
    steps = doc["jobs"]["assert-private"]["steps"]
    assert steps[1]["if"] == "github.event_name == 'public'"


def test_no_admin_pat_or_extra_secrets() -> None:
    text = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "REPO_ADMIN_PAT" not in text
    secret_refs = set(re.findall(r"secrets\.(\w+)", text))
    assert secret_refs <= {"GITHUB_TOKEN"}, f"unexpected secret references: {secret_refs}"
