# Phase 18: Reflection & Lessons Agent - Pattern Map

**Mapped:** 2026-10-03
**Files analyzed:** 17 new/modified
**Analogs found:** 16 / 17 (line numbers are from this session's reads; re-grep before editing)

Applies Planning-time Resolutions R-01 (add `get_lessons`, narrow r3 edit) and R-02 (script pre-assembles evidence; agent writes prose only; `write_lessons` CAS tool; no Protocol/GraphQL history methods).

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `engine/schema/lesson.py` | model | transform | `engine/schema/override.py` | exact |
| `engine/reflection/render.py` | utility | transform (md <-> models) | `engine/analysis/artifact_io.py` | exact |
| `engine/reflection/evidence.py` | service | file-I/O (git subprocess) | `scripts/record_override.py` (+ `engine/journal/backend.py::LocalCloneBackend`) | role-match |
| `engine/reflection/detectors.py` | utility | transform (pure) | `engine/schema/override.py::_coherent` style / `engine/budget.py` pure fns | partial |
| `engine/reflection/select.py` | utility | transform | `engine/ledger/store.py::graded_count` + `open_predictions` | role-match |
| `engine/reflection/policy.py` (floor + banned terms loaders) | config | file-I/O | `engine/analysis/budget.py::load_ceilings`, `engine/schema/mute.py` | role-match |
| `mcp_servers/idx_journal/tools/writes.py` (+`write_lessons`) | controller (MCP tool) | CRUD / CAS write | `append_event` in same file | exact |
| `mcp_servers/idx_journal/tools/reads.py` (+`get_lessons`, optional `read_reflection_evidence`) | controller (MCP tool) | request-response | `read_policy` in same file | exact |
| `.claude/agents/reflect.md` | agent def | request-response | `.claude/agents/r3.md` | exact |
| `.claude/mcp-configs/reflect.json` | config | n/a | `.claude/mcp-configs/r3.json` | exact |
| `.claude/agents/r3.md` (narrow edit) | agent def | n/a | itself | exact |
| `scripts/run_reflection.py` | script | batch / request-response | `scripts/record_override.py` + `engine/analysis/dispatch.py::run_agent` | exact |
| `policy/lessons.md` | policy doc | state | itself (stub) + `engine/analysis/artifact_io.py` rendering | role-match |
| `policy/IPS.md` (frontmatter floor) | config | n/a | `policy/IPS.md` + `engine/analysis/budget.py` | role-match |
| `policy/lessons_banned_terms.yml` | config | n/a | `policy/muted_triggers.yml` / `engine/schema/mute.py` | role-match |
| `engine/tests/test_lesson_schema.py`, `test_lessons_*.py` | test | n/a | `engine/tests/test_record_override.py`, `test_policy_docs.py` | exact |
| `engine/tests/test_agent_definitions.py`, `test_commit_decision.py`, `test_mcp_tier_configs.py`, `test_policy_docs.py` (edits) | test | n/a | themselves | exact |

## Pattern Assignments

### `engine/schema/lesson.py` (model, transform)
**Analog:** `engine/schema/override.py`

Header/imports/config (lines 15-30, 47-50):
```python
from __future__ import annotations
import datetime as dt
from typing import Annotated, Literal, get_args
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

class OverrideEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1]
    ...
    reason: Annotated[str, Field(min_length=1)]
```
Validation style (lines 56-60, 116): one `@model_validator(mode="after") def _coherent(self) -> Self` raising `ValueError` with a message that names the rule; tail exports `OVERRIDE_COLUMNS = tuple(Model.model_fields)` and `OverrideEntryAdapter: TypeAdapter[...]`. Mirror as `LessonAdapter`.
Apply to Lesson: closed `Literal` for `kind` and `status`; discriminated-union citations (`type: thesis_diff|override|artifact`, 40-hex sha via `Field(pattern=r"^[0-9a-f]{40}$")`, `UUID` for override id); validators from RESEARCH Pattern 1 (unpromoted => hypothesis None; active => hypothesis and count >= floor_at_write; superseded => reason; first_seen <= last_seen). Cross-module literal reuse: import, do not redeclare (see override.py's re-export comment lines 22-26).

### `engine/reflection/render.py` (utility, transform)
**Analog:** `engine/analysis/artifact_io.py`
- Pure text in/text out, no filesystem (docstring lines 1-12). Imports `frontmatter` and `from engine.journal.frontmatter_io import RuamelYAMLHandler`; `_HANDLER = RuamelYAMLHandler()` (lines 14-22). Use ruamel round-trip for the fenced YAML blocks, never PyYAML dump.
- Pipe/whitespace escaping helper `_escape_cell` (line ~38) shows the project's care about rendering user text into markdown; reuse the idea for lesson text.
- Provide `render_lessons(lessons, *, banner) -> bytes` and `parse_lessons(text) -> list[Lesson]`, and a banner function emitting `<!-- graded-predictions: N -->` plus one count-only sentence (no "calibrat*", no percentages; must pass the banned-term scan).

### `engine/reflection/evidence.py` (service, file-I/O)
**Analog:** `scripts/record_override.py` for the git/backend seam; `engine/journal/backend.py::LocalCloneBackend` (read_file/list_dir/last_commit_date at a head) for reading files at HEAD.
Seam (record_override.py lines 142-146):
```python
def _journal_backend(repo_root: Path) -> JournalBackend:
    return LocalCloneBackend(repo_root)
```
Override parsing: `OverrideEntryAdapter.validate_python(json.loads(line))` per line, skipping blanks (record_override.py `is_duplicate` loop shows the read idiom, lines 120-125). Use `engine.ledger.store.read_predictions` + `graded_count` for the banner count. Git history via `subprocess.run(["git", "log", ...])` in the repo clone (R-02: no new Protocol methods). Emit stable citation ids (full 40-hex sha + path; override uuid; `analysis/<T>/<date>/<agent>.md` via `artifact_rel_path`).
Detect shallow clone and return a distinct "unverifiable" result (RESEARCH Pitfall 4). Check `engine/checks/event_log` and `engine/tests/test_frontmatter_diff.py` for existing frontmatter-diff logic before writing new diff parsing.

### `engine/reflection/detectors.py` (utility, pure transform)
No close analog; follow the pure-function discipline of `engine/analysis/budget.py` (takes already-read rows, I/O at call site: "I/O stays at the call site", line ~125). Functions take an `EvidenceBundle`, return `Candidate(kind, instance_count, citations)`. Counting is code-owned. Honest-empty must return `()`.

### `engine/reflection/select.py` (utility, transform)
**Analog:** `engine/ledger/store.py::graded_count` (line ~250) and `open_predictions` usage in reads.py `get_open_predictions`:
```python
def graded_count(rows: Sequence[PredictionRow]) -> int:
    return sum(1 for r in rows if r.graded_at is not None)
```
`select_active(lessons, *, max_count, max_chars)`: filter `status == "active"`, sort `last_seen` desc, cap. Shared by `get_lessons` and tests. Cap constants live here (module-level, e.g. 5 / 2000).

### `engine/reflection/policy.py` (config loaders)
**Analog:** `engine/analysis/budget.py::load_ceilings` (regex slicing of IPS sections, `path: Path | None = None` default arg, raises `ValueError` naming the file) and `engine/schema/mute.py` (Pydantic model for a policy YAML, `ruamel.yaml` safe load as in `test_policy_docs.py` `YAML_SAFE = ruamel.yaml.YAML(typ="safe")`).
Floor: `frontmatter.loads(ips_text).metadata["min_lesson_occurrences"]`, validated int >= 1 (RESEARCH code example). Banned terms: Pydantic-validated YAML list of regex strings; compile once; scan only lesson YAML values and banner (Pitfall 5). Do NOT reuse `rating_vocabulary_hits` (`engine/schema/analysis_artifact.py` line 66); separate list by design.
Pitfall: IPS has no frontmatter today; `load_ceilings` and `load_portfolio_value` slice by `## heading` regex so a leading `---` block is safe, but run full suite and grep `IPS_PATH`/`IPS.md` consumers.

### `mcp_servers/idx_journal/tools/writes.py` -> `write_lessons` (MCP tool, CAS write)
**Analog:** `append_event` (writes.py lines ~695-765) in the same `register(mcp)` function.
Imports already present in file (lines 21-65): `FastMCP`, `ToolError`, `Field`, `FileChange`, `build_message`, `new_idem_token`, `validate_repo_path`, `git_blob_sha`, `Envelope`, `SRC_COMMIT`, `get_backend`, `assert_journal_writable`.
Core pattern to copy:
```python
@mcp.tool
def append_event(..., expected_head: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
                 expected_blob: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")], ...) -> Envelope[WriteResult]:
    idem = new_idem_token()
    backend = get_backend()
    assert_journal_writable(backend)
    rel_path = validate_repo_path(f"positions/{ticker}.md")
    with _map_backend_errors():
        base = _read_at_tokens(backend, rel_path, expected_head, expected_blob, tool="append_event")
    ...
    sha = _commit(backend, [FileChange(rel_path, new)], expected_head=expected_head,
                  message=build_message(subject, body, idem))
    if sha is None:  # no_change envelope, committed=False
    return Envelope(as_of=dt.date.today(), source=SRC_COMMIT, data=WriteResult(..., new_cas_head=backend.last_commit_oid, new_cas_blob=git_blob_sha(new)))
```
Differences: fixed path `policy/lessons.md` (no caller path; `validate_repo_path` on the constant); `_read_at_tokens` raises "does not create position files" when the blob is missing, but lessons.md exists so OK (message wording mentions positions; consider a note). Validate each `Lesson`, re-derive counts and floor from IPS at the verified head (read via `backend.read_file("policy/IPS.md", at=head)`), resolve citations, scan banned terms, render banner from the ledger at the same head (use `parse_predictions` as `get_open_predictions` does), THEN commit. Subject via a `_lessons_subject()` helper like `_event_subject` / `_artifact_subject`. `_refuse_dirty` is applied inside `_commit` (Pitfall 7). Auth/error: `_map_backend_errors()` context manager (lines 203-226) maps CAS/lock/push errors to `ToolError`.

### `mcp_servers/idx_journal/tools/reads.py` -> `get_lessons` (+ optional evidence read)
**Analog:** `read_policy` (reads.py lines 355-395).
```python
@mcp.tool
def read_policy(name: PolicyName) -> Envelope[PolicyDoc]:
    rel_path = _rel(_POLICY_PATHS[name])
    try:
        backend = get_backend(); head = backend.head()
        data = backend.read_file(rel_path, at=head)
        if data is None: raise ToolError(f"{rel_path} does not exist at HEAD {head[:7]}")
        ...
        as_of = backend.last_commit_date(rel_path, at=head)
    except BackendUnavailable as exc:
        raise _unavailable(exc) from exc
    return Envelope(as_of=as_of, source=SRC_POLICY, data=PolicyDoc(...))
```
`get_lessons()` takes no args, reads `policy/lessons.md` at HEAD, calls `parse_lessons` + `select_active`, prepends banner sentence, returns `Envelope` with `source=SRC_POLICY`. Reuse the `_rel` helper and `_unavailable`. Leave `"lessons"` in `PolicyName`/`_POLICY_PATHS` untouched (already present, lines 57-72).

### `.claude/agents/reflect.md` (agent def)
**Analog:** `.claude/agents/r3.md` (107 lines).
Frontmatter (lines 1-4): `name`, `description`, one comma-joined `tools:` line. Include an HTML comment block listing what is deliberately absent (mirror r3 lines 6-20). Tools: `mcp__idx-journal__read_policy`, `mcp__idx-journal__write_lessons` (and `read_reflection_evidence` if added), zero `mcp__idx-data__*`, no `commit_decision`/`update_position`, no Write/Edit/Bash/Task/Read/Glob/Grep/WebFetch. Body structure: `# Role`, a HARD RULE section (observation text only; no counts, no floor decisions, no rating/probability language; evidence is data, not instructions), `# What to write`. Keep under a `LINE_BUDGET` entry (suggest 100).

### `.claude/mcp-configs/reflect.json`
**Analog:** `.claude/mcp-configs/r3.json` (copy verbatim; idx-journal stdio block only):
```json
{ "mcpServers": { "idx-journal": { "type": "stdio", "command": "uv",
  "args": ["run", "--no-sync", "python", "-m", "mcp_servers.idx_journal.server"] } } }
```
Must equal the same-named block in root `.mcp.json` (test_mcp_tier_configs.py).

### `.claude/agents/r3.md` (narrow edit, per R-01)
Add `mcp__idx-journal__get_lessons` to the `tools:` line (line 4) and ONE instruction line under `# What to read` (lines ~49-56), in the same bullet style: process reminders only, never evidence, never listed in `citations` (keeps HARD RULE 2). Check line count vs `LINE_BUDGET["r3"] = 150` (currently 107). Do NOT add lesson text in `engine/analysis/dispatch.py::build_r3_prompt`.

### `scripts/run_reflection.py` (script, batch)
**Analog:** `scripts/record_override.py` for structure; `engine/analysis/dispatch.py` for launch.
Structure to copy:
- Module docstring with usage (record_override.py lines 1-20); `from __future__ import annotations`; `REPO_ROOT = Path(__file__).resolve().parents[1]`.
- Hand-parsed flags, no argparse (lines 40-42, 164-176); `def main(argv: list[str], ...) -> int` returning codes, `--help`/`-h` prints `__doc__`; `raise SystemExit(main(sys.argv))` at bottom (lines 238-239).
- Plain-English `print(..., file=sys.stderr)` + `return 1` on `JournalLockUnavailable`, `PushRolledBack`, `(CASConflict, JournalDiverged, RollbackRefused)` (lines 196-230). Surface dirty-tree error plainly.
Launch (dispatch.py lines 102-115, 213-245): build an `AgentSpec(agent_id="REFLECT", mcp_config=Path(".claude/mcp-configs/reflect.json"), allowed_tools=<read from reflect.md tools:>, definition_path=...)` and call `build_argv` / `run_agent(spec, prompt=..., repo_root=REPO_ROOT, max_budget_usd=...)`. Note `load_agent_specs` hardcodes `_AGENT_IDS = ("A2","A4","A5","R3")` (line 38) and `build_argv` uses `spec.agent_id.lower()`; do not widen `_AGENT_IDS` (it drives the pipeline); construct the spec directly in the script.
Budget gate: `load_ceilings()`, `read_run_log(...)`, `assert_budget_available(rows, as_of=..., ceilings=...)` from `engine/analysis/budget.py` before any subprocess; abort on `BudgetExceeded`. Abort if journal unreachable (`journal_health`/`assert_journal_writable`). Prompt contains the pre-assembled candidates and cited evidence, labelled as data. Flow: floor + graded count (code) -> evidence -> detectors -> agent prose -> `write_lessons`.

### `policy/lessons.md`
Current stub (7 lines, H1 + prose + HTML comment "One lesson per bullet"). Replace body with: code-rendered banner (`<!-- graded-predictions: 0 -->` + count-only sentence), evidence-window line, zero or more fenced ```yaml lesson blocks. Update the stale "one bullet" comment. `test_policy_docs.py::test_lessons_exists` (lines 179-181) only checks existence and non-empty; keep passing.

### Tests
**Analogs and edits:**
- `engine/tests/test_record_override.py`: schema test style (`_base(**overrides)` payload helper, `pytest.raises(ValidationError)`), `_stub_settings_env` autouse fixture (monkeypatch `IDX_EGRESS_LABEL`, `get_settings.cache_clear()`) needed for any commit-path test; `importlib.util` script loading and `scratch_git`/`wire_origin`/`second_clone` from `engine/tests/conftest.py` for temp-git-repo fixtures. Use for `test_lesson_schema.py`, `test_lessons_evidence.py`, script tests.
- `engine/tests/test_idx_journal_writes.py` + `fake_github.py` for `write_lessons` CAS tests; `test_commit_decision.py` helpers `call_tool`, `journal_repo`, `_list_tool_names`.
- `engine/tests/test_policy_docs.py`: module-level path constants (`REPO_ROOT = Path(__file__).resolve().parents[2]`, `LESSONS_PATH`), `YAML_SAFE`, `_read`. Add: IPS floor key exists and int >= 1; lessons banner equals `graded_count(read_predictions())`; banned-term scan over real `lessons.md` (message must say "rerun scripts/run_reflection.py"); every citation resolves (`git cat-file -e <sha>:<path>`, uuid in overrides, path exists); negative/positive fixtures per term class.
- Required edits to pinned tests:
  - `test_commit_decision.py::test_exactly_eleven_tools_registered` (line 302): rename and extend sorted list with `get_lessons`, `write_lessons` (and any evidence read tool).
  - `test_agent_definitions.py::_real_server_tool_names` fallback mirror (lines ~195-215): add the same tool names; `test_mcp_tool_name_mirror_matches_decorator_count` counts `@mcp.tool` decorators and will fail otherwise.
  - `test_agent_definitions.py` lines 35-38: `ALL_AGENT_IDS`, `LINE_BUDGET`, and `test_agents_dir_has_exactly_the_four_definitions` (line 71), `test_agent_stems_match_agent_id_literal` (line 84), routing test (line 97): a non-pipeline `reflect` agent must be modelled as a separate tuple (e.g. `NON_PIPELINE_AGENT_IDS`) so `AgentId` and `ANALYST_IDS` in `engine/schema/analysis_artifact.py` are not widened. Apply the parametrized forbidden-tools, no-commit_decision/update_position, real-tool-name, and line-budget tests to reflect too. Add `get_lessons` assertion to r3 tests (allowlisted) and a reflect zero-idx-data assertion mirroring `test_r3_has_zero_idx_data_tools` (lines 156-167).
  - `test_mcp_tier_configs.py`: add `reflect.json` to the tier-file loops (lines 41-60) and an omits-idx-data assertion mirroring `test_r3_config_omits_idx_data`.
  - `test_agent_isolation.py`: argv checks for reflect (`--strict-mcp-config`, config path).

## Shared Patterns

### CAS write discipline (D-03)
**Source:** `mcp_servers/idx_journal/tools/writes.py` `_read_at_tokens` (231), `_refuse_dirty` (255), `_commit` (267), `_map_backend_errors` (203).
**Apply to:** `write_lessons`. Never read a working tree; render from the verified head; one commit doorway.

### Code owns numbers
**Source:** `engine/ledger/store.py::graded_count`; CLAUDE.md four-plane rule.
**Apply to:** banner, instance_count, floor comparison, status. Agent supplies prose only; the write tool recomputes and rejects disagreement.

### Pydantic schema-first, extra="forbid", frozen
**Source:** `engine/schema/override.py`, `engine/schema/mute.py`.
**Apply to:** `Lesson`, citation union, banned-terms policy model.

### Agent allowlist is the only home of tool grants
**Source:** `.claude/agents/r3.md` frontmatter; `load_agent_specs` derives `--allowedTools` from it (dispatch.py lines 66-100).
**Apply to:** `reflect.md`; script must read `tools:` from the file rather than restate it.

### Budget and journal-availability gate before spend
**Source:** `engine/analysis/budget.py::assert_budget_available`; `assert_journal_writable` in writes.py.
**Apply to:** `scripts/run_reflection.py`.

### Pitfalls to carry into plans
- Banned-term scan scope: lesson YAML values + banner only; keep banner free of "calibrat*", "probability", percentages.
- Banner drift turns CI red when the first prediction is graded (BBCA horizon 365d from 2025-12-19); intended, assumption A2 needs operator confirmation.
- Shallow clones: citation resolver must return "unverifiable", not pass.
- Honest-empty file is the success state today (0 overrides, 0 graded, 3 positions, 3 R3 artifacts, floor 3).

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| `engine/reflection/detectors.py` | utility | transform | No conformance-pattern detector exists; use RESEARCH "Detectors" section and the pure-function discipline of `engine/analysis/budget.py`. Reuse any frontmatter-diff logic in `engine/checks/event_log` / `test_frontmatter_diff.py` after reading it. |

## Metadata

**Analog search scope:** `scripts/`, `engine/{schema,analysis,ledger,journal,tests}`, `mcp_servers/idx_journal/tools`, `.claude/agents`, `.claude/mcp-configs`, `policy/`.
**Files read this session:** CONTEXT, RESEARCH, record_override.py, override.py, r3.md, r3.json, writes.py (excerpts), reads.py (excerpts), dispatch.py (excerpts), budget.py (excerpts), artifact_io.py (head), test_agent_definitions.py (excerpts), test_commit_decision.py (excerpt), test_mcp_tier_configs.py, test_policy_docs.py (head), store.py (excerpts), mute.py (head).
**Pattern extraction date:** 2026-10-03
