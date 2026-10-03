# Phase 18: Reflection & Lessons Agent - Research

**Researched:** 2026-10-03
**Domain:** Internal. R-tier agent, journal MCP surface, Pydantic-validated markdown artifact, CI guards. No new third-party libraries.
**Confidence:** HIGH on codebase facts (all grep/read verified this session); MEDIUM on the recommended design where CONTEXT leaves gaps (see Open Questions).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** New standalone R-tier agent in `.claude/agents/` with its own tool allowlist: read-only on thesis diffs, overrides and R3 artifacts; write limited to `lessons.md`. `r3` is not modified.
- **D-02:** Runs on demand via an operator-run script (like `scripts/record_override.py`). No scheduler dependency (launchd job is currently unloaded), no unattended token spend.
- **D-03:** `lessons.md` writes go through the idx-journal MCP (CAS/no-dual-write discipline from Phases 15/16), not direct file writes.
- **D-04:** Each lesson is a fenced YAML block (id, observation, hypothesis, citations[], instance_count, first_seen, last_seen, status) validated by a Pydantic model in CI, matching the repo's schema-first pattern.
- **D-05:** Citations are resolvable references: git commit SHA + path for thesis diffs, an `overrides.jsonl` row id/date, or an analysis artifact path. CI verifies each resolves to a real object.
- **D-06:** Scope is conformance patterns only (e.g. thesis edited without falsifier update, override without reason quality, R3 artifact missing citations). Nothing about price outcomes; override-theme clustering is excluded.
- **D-07:** The minimum-occurrence floor is an operator constant in `policy/IPS.md` frontmatter (default 3), read by code.
- **D-08:** Below the floor, patterns are recorded as unpromoted OBSERVATIONs with counts, no HYPOTHESIS, and are not injected.
- **D-09:** Lessons are superseded, never deleted: retired entries stay in the file marked `superseded` with a reason; git history is the audit trail.
- **D-10:** Lessons are injected into `r3` via `read_policy` (the only R-tier agent that exists; D3 does not). The contract is written so a future D3 reuses the same read path.
- **D-11:** Only floor-met, non-superseded lessons are injected, with a cap on count/size so the prompt cannot grow unbounded.
- **D-12:** A pytest check scans `lessons.md` for probability / hit-rate / win-rate / percent-correct style language against a term list held in a policy file (tunable without a code edit). The banner's graded-prediction count must match the live ledger count.

### Claude's Discretion
Exact Pydantic field names, the cap value, banned-term list contents, script name, and agent prompt wording.

### Deferred Ideas (OUT OF SCOPE)
- Override-theme clustering (why D3 rejections were overridden).
- Wiring lessons into a D3 decision agent (contract defined now only).
- Scheduled/event-driven reflection runs.
- REFL-03/REFL-04 calibration, hit rate, alpha, Brier.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| REFL-01 | Reflection agent reads thesis diffs, override log, stored R3 artifacts, writes `policy/lessons.md` | No journal tool exposes git history or `overrides.jsonl` and none writes policy files. New tools needed (Gaps 1-3 below). |
| REFL-02 | Lessons injected into decision prompt | `read_policy("lessons")` already works and `r3` already holds `read_policy`. Missing: `r3.md` instruction and a filtered/capped read (Gap 4). |
| REFL-05 | OBSERVATION/HYPOTHESIS structurally separated | Pydantic model with separate required/forbidden fields (D-04, Pattern 1). |
| REFL-06 | Occurrence floor gates generalisation | IPS frontmatter constant, enforced in CODE at write time and at injection time. |
| REFL-07 | Banner with real graded count; CI bans probability language | `graded_count(read_predictions())` exists; new pytest + policy term list. |
</phase_requirements>

## Project Constraints (from CLAUDE.md)
- Four-plane rule: LLMs never compute numbers code can compute. Occurrence counts, floor comparison, graded count and banner text must be produced by code, not the model.
- R-tier may not introduce facts not cited from an A-tier artifact; here the analogue is: every lesson claim cites a resolvable repo object.
- No dual-write; theses authoritative in git; engine reads through the journal MCP. If the journal MCP is unreachable, LLM pipelines abort.
- Repo stays private; output never distributed. Output must not read as investment advice.
- Python 3.13, FastMCP 3.x, Pydantic v2, `python-frontmatter` + `ruamel.yaml` already in `pyproject.toml` (lines 36-37). Ruff, mypy strict, pytest in CI (`ci.yml` lines 105-110). All CI jobs use `fetch-depth: 0`, so git-history citation checks work in CI.
- GSD workflow: edits only through GSD commands.

## Summary

The agent half of this phase is small; the plumbing is the work. Three findings drive planning. First, the idx-journal server (11 tools, `mcp_servers/idx_journal/tools/{reads,writes}.py`) has **no tool that returns git history/diffs, none that reads `ledger/overrides.jsonl`, none that lists R3 artifacts across dates, and none that writes a policy file**. `JournalBackend` (`engine/journal/backend.py` Protocol) has `head/read_head/read_file/read_files/list_dir/last_commit_date/commit` and no log/diff method, and the GraphQL backend (Cloud Run) would need its own implementation of any history method. Second, `read_policy` already includes `"lessons"` in `PolicyName`/`_POLICY_PATHS`, and `r3` already holds `read_policy`, so REFL-02 needs a prompt change and a deterministic filter, not a new read path. Third, today's data is nearly empty (0 override rows, 3 predictions with 0 graded, 3 positions with 2-6 commits, 3 R3 artifacts), so with a floor of 3 the first honest run will almost certainly promote nothing. The phase must treat "empty/unpromoted" as the success state and must not invent patterns to look useful.

Recommendation: keep the LLM out of everything countable. A deterministic Python module detects conformance candidates and counts instances from the evidence; the agent writes only the prose OBSERVATION text (and the HYPOTHESIS text only for floor-met patterns); a new write tool validates, re-derives counts and the banner, and commits with CAS.

**Primary recommendation:** Add `engine/reflection/` (evidence gathering, conformance detectors, lesson schema, render) plus three journal tools (`read_reflection_evidence` read-only, `write_lessons` CAS write, `get_lessons` filtered read), a `reflect` agent with `reflect.json` MCP config, `scripts/run_reflection.py`, and the CI checks. Do not touch `r3.md` beyond a one-line instruction plus adding `get_lessons` to its allowlist (see Open Question 2: D-01 says r3 not modified, but D-10 requires r3 to consume lessons; reconcile in plan).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Evidence gathering (diffs, overrides, R3 artifacts) | Compute (code, `engine/reflection/`) | Journal MCP (read tools) | Deterministic, citeable, no LLM |
| Conformance detection + instance counting | Compute (code) | none | Numbers must not come from the LLM |
| Floor comparison | Compute (code) | Policy (IPS frontmatter) | Operator constant read by code |
| Observation/hypothesis prose | Judgment (R-tier agent) | none | The only LLM step |
| Persisting lessons.md | State (journal MCP, CAS commit) | none | D-03, no dual-write |
| Injection into R3 | Journal MCP read tool (filter+cap) | r3 prompt | D-11 must be code-enforced, not requested of the model |
| Banner/graded count | Compute (code) | CI | Rendered from ledger, verified by CI |
| Language ban | CI (pytest) | Policy term list | D-12 |

## Standard Stack

No new dependencies. Use what is already pinned.

| Library | Version (pinned in repo) | Purpose |
|---------|--------------------------|---------|
| pydantic | 2.13.x [CITED: CLAUDE.md] | `Lesson` model, `extra="forbid"`, `frozen=True` per `engine/schema/override.py` style |
| python-frontmatter | >=1.3.0,<2 [VERIFIED: pyproject.toml] | Read IPS frontmatter floor |
| ruamel.yaml | >=0.19.1,<0.20 [VERIFIED: pyproject.toml] | Round-trip YAML lesson blocks (stable key order, minimal diffs) |
| FastMCP | 3.x [CITED: CLAUDE.md] | New journal tools via `@mcp.tool` |
| pytest, ruff, mypy | existing | CI |

Do not use PyYAML dump for lessons (reorders keys; CLAUDE.md "What NOT to Use").

## Architecture Patterns

### System Architecture Diagram

```
operator --> scripts/run_reflection.py
               |
               |-- (1) read IPS floor (frontmatter) + banned-terms file + graded_count(ledger)
               |-- (2) engine/reflection/evidence.py  (git log/diff of positions/, overrides.jsonl,
               |       analysis/*/*/r3.md)  -> EvidenceBundle with stable citation ids
               |-- (3) engine/reflection/detectors.py -> Candidate patterns + instance_count (CODE)
               |-- (4) claude -p --agent reflect (config: reflect.json, idx-journal only)
               |         input: candidates + their cited evidence ; output: observation text
               |         (+ hypothesis text only when candidate.count >= floor)
               |-- (5) idx-journal write_lessons (CAS on policy/lessons.md)
               |         validates Lesson models, re-checks floor + citations resolve +
               |         banned terms, renders banner from ledger, commits
               v
        policy/lessons.md (git)  <---- get_lessons (floor-met, non-superseded, capped)
                                                 ^
                                  r3 (existing dispatch, read-only consumption)
CI: pytest (schema, citations resolve, banner==ledger, banned terms), ruff, mypy
```

### Recommended Project Structure
```
engine/reflection/
  __init__.py
  evidence.py     # gather diffs/overrides/R3 artifacts, assign citation ids
  detectors.py    # conformance detectors, pure functions
  lesson.py       # Lesson model (or engine/schema/lesson.py per repo convention)
  render.py       # banner + fenced YAML blocks <-> models
  select.py       # active-lesson filter + cap (shared by get_lessons and tests)
engine/schema/lesson.py          # prefer here: matches engine/schema/* convention
policy/lessons.md                # banner + blocks
policy/lessons_banned_terms.yml  # tunable term list
.claude/agents/reflect.md
.claude/mcp-configs/reflect.json
scripts/run_reflection.py
engine/tests/test_lessons_*.py
```

### Pattern 1: Lesson schema (REFL-05, D-04)
Fields (discretion): `id` (slug or uuid), `kind` (closed Literal of detector names), `observation` (str, required, min length), `hypothesis` (str | None), `citations` (list, min 1), `instance_count` (int >= 1), `first_seen`/`last_seen` (date), `status` Literal `["unpromoted","active","superseded"]`, `superseded_reason` (str | None), `floor_at_write` (int). Validators via `model_validator(mode="after")`:
- `status == "unpromoted"` -> `hypothesis is None` (D-08).
- `status == "active"` -> `hypothesis` non-empty AND `instance_count >= floor_at_write` (REFL-06) AND count equals `len(distinct citations)` of the instance kind.
- `status == "superseded"` -> `superseded_reason` required (D-09).
- `first_seen <= last_seen`.
Structural separation: OBSERVATION and HYPOTHESIS are distinct keys, never one prose field. Citation model is a discriminated union: `{type: thesis_diff, sha: 40-hex, path}`, `{type: override, id: uuid}` (plus date), `{type: artifact, path: analysis/<T>/<date>/<agent>.md}`. Require full 40-hex SHAs.

### Pattern 2: Code owns counts, floor and banner
The write tool recomputes instance counts from citations and re-reads the floor from IPS at HEAD; it rejects a lesson whose agent-supplied count or status disagrees. The banner is rendered by code, not the agent: `<!-- graded-predictions: N -->` (machine line) plus a visible sentence. Banner wording must itself pass the language ban.

### Pattern 3: Injection contract (D-10/D-11)
`get_lessons()` returns only `status == active`, ordered by `last_seen` desc, capped (recommend 5 lessons and ~2,000 characters; discretion), with the banner sentence prepended. Reuse the same function for a future D3. `r3.md` gets a line instructing it to fetch lessons and treat them as process reminders, never evidence: R3 must not cite a lesson as a fact in `citations` (Hard Rule 2 stays intact; lessons are not A-tier artifacts).

### Pattern 4: Operator script
Mirror `scripts/record_override.py`: plain function `main()`, hand-parsed flags, no `sys.exit` inside testable functions, abort when journal unreachable (CLAUDE.md). Launch the agent the way `engine/analysis/dispatch.py::build_argv` does (`claude -p --agent reflect`, `--strict-mcp-config`, `--mcp-config .claude/mcp-configs/reflect.json`, dont-ask permission mode, `--max-budget-usd`); reuse `build_argv` rather than a second launcher. Check the monthly token budget gate used by dispatch (`test_budget_gate.py`) before spending.

### Anti-Patterns
- Letting the LLM count occurrences or decide floor-met.
- Writing `policy/lessons.md` with `Write`/`Edit`/direct file IO (violates D-03 and `.claude/agents` tests forbidding those tools).
- Putting lesson text through `rating_vocabulary_hits` only: it covers BUY/SELL/valuation words, not probability language. The new ban list is separate (do not fork the rating vocabulary).
- Calibration-flavored banner wording ("0 graded, so confidence is low", "not yet statistically significant"). State the count only.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| CAS commit of a policy file | custom git write | `_commit`, `_read_at_tokens`, `_refuse_dirty`, `build_message`/`new_idem_token`, `FileChange` from `mcp_servers/idx_journal/tools/writes.py` / `engine/journal/*` (pattern of `append_event`) |
| Graded count | custom ledger parse | `engine.ledger.store.read_predictions` + `graded_count` (store.py line 250) |
| Override parsing | raw `json.loads` | `OverrideEntryAdapter` (`engine/schema/override.py`) |
| YAML round-trip | PyYAML | `ruamel.yaml` |
| Citation resolution | ad hoc | one `resolve_citation()` used by both the write tool and the CI test |
| Frontmatter parse | regex | `python-frontmatter` (see Pitfall 3 on IPS) |
| Agent launch | new subprocess code | `engine/analysis/dispatch.py::build_argv` |

## Gaps in the Existing MCP Surface (planner must schedule these)

1. **Thesis history.** No tool returns `git log -p -- positions/<T>.md`. Options: (a) add `log_file(path, limit)` to the `JournalBackend` Protocol, implemented in `LocalCloneBackend` (git subprocess) and `GraphQLBackend` (GraphQL `history` connection; non-trivial and needs cross-backend tests, see `test_graphql_backend.py`); or (b) have `scripts/run_reflection.py` gather diffs from the local clone with `git` and pass them in the prompt. (b) is far cheaper and keeps counting in code, but the agent then does not itself "read" diffs through a tool. **Recommend (b) with the bundle assembled at HEAD of the journal clone**; flag to the operator (Open Question 1).
2. **Overrides and R3 artifacts.** `read_analysis_artifacts(ticker, date)` needs a known date; there is no listing. `ledger/overrides.jsonl` has no read tool (it is currently 0 rows). Same (a)/(b) choice; under (b) both are read from the clone by the script.
3. **Writing lessons.** No policy-write tool exists. Add `write_lessons` following `append_event` (expected_head/expected_blob from a read, `_commit`, push-strict). Pin updates required: `engine/tests/test_commit_decision.py::test_exactly_eleven_tools_registered` (exact list) and the fallback mirror in `engine/tests/test_agent_definitions.py::_real_server_tool_names` (guarded by the `@mcp.tool` decorator-count assertion). Every added tool must update both.
4. **Filtered lessons read.** `read_policy("lessons")` returns the whole file, including unpromoted observations and superseded entries, so D-08/D-11 are not enforceable through it. Add `get_lessons` (deterministic filter+cap) and have `r3` use it. Residual risk: `r3` still holds `read_policy` and could read the raw file; unpromoted entries are fact-only counts with no hypothesis, so leakage is low-harm. Document it.

Also needed if a `reflect` agent file is added (all verified in `engine/tests/test_agent_definitions.py`):
- `ALL_AGENT_IDS = ("a2","a4","a5","r3")` and test 1 "exactly four definitions" and `test_agent_stems_match_agent_id_literal` / routing tests will fail; extend the roster deliberately. `LINE_BUDGET` needs an entry. Check `AgentId` literal in `engine/schema/analysis_artifact.py` is NOT widened unnecessarily: the reflect agent writes no analysis artifact, so keep it out of `ANALYST_IDS`/`AgentId` and make the tests treat it as a separate non-pipeline agent.
- `test_no_agent_grants_forbidden_claude_tools` (no Write/Edit/Bash/Task/Read/Glob/Grep/WebFetch), `test_no_agent_grants_commit_decision_or_update_position`, `test_every_mcp_token_names_a_real_tool`, `engine/tests/test_mcp_tier_configs.py` (tier configs must match root `.mcp.json` blocks; reflect.json must list only idx-journal, stdio) and `test_agent_isolation.py` (argv checks) all apply to the new agent or need scoping.
- The reflect agent must have zero `idx-data` tools (R-tier introduces no facts). Add it to the same isolation assertions as r3.

## Detectors (D-06 conformance only)

Candidates, all computable from repo state with no price data:
- Thesis file changed in a commit where `invalidators`/falsifier frontmatter did not change, while another thesis field (e.g. conviction, rating-adjacent fields) did. Evidence: `git log -p` over `positions/<T>.md`; citation `{sha, path}`. Note the Phase 8 `engine/checks/event_log` and `test_frontmatter_diff.py` already encode diff logic; read before writing new diff parsing.
- Override row whose `reason` is short/boilerplate. `OverrideEntry.reason` min length is 1 only (OVR-02 deliberately forbids menus), so a "reason quality" detector must be a conservative length/duplicate heuristic, and the lesson must say "reason shorter than N characters" and nothing about whether the override was right. Zero rows today.
- R3 artifact whose `thesis_status` is WEAKENED/BROKEN but `disconfirming_evidence` is thin, or `citations` empty. Note write_analysis_artifact already refuses uncited numbers (PIPE-08), so this detector will often find nothing; do not invent patterns.
Honest-empty outcome: a run that finds nothing must still write a valid file (banner, zero lessons, a line stating the evidence window).

## Common Pitfalls

### Pitfall 1: Floor bypass via the LLM
Agent promotes a pattern at count 2. Mitigation: `write_lessons` and the Pydantic validator both enforce `instance_count >= floor` for `active`; the CI test re-checks against the IPS value at HEAD.

### Pitfall 2: Banner/ledger drift makes CI red later
The banner is a snapshot; the first graded prediction (BBCA horizon is 365 days from 2025-12-19) will make `banner == live count` fail until reflection reruns. That is intended, but the test message must say "rerun scripts/run_reflection.py". Consider also failing only on count mismatch, not on age. Confirm with the operator (Assumption A2).

### Pitfall 3: Adding frontmatter to IPS.md
`policy/IPS.md` currently begins with `# Investment Policy Statement` and has no frontmatter. `load_portfolio_value` (`engine/risk/portfolio.py`) slices by `## Portfolio Value` heading with regexes, so a leading `---` block should not break it; `engine/tests/test_policy_docs.py` asserts substrings/headings. Add a single reader (`load_lesson_floor()`) using `python-frontmatter`, add a `test_policy_docs` assertion that the key exists and is an int >= 1, and run the full suite. Also check any other IPS consumers (`grep IPS_PATH`) and the budget parser. Whether git blob-hash/frontmatter tools (`engine/journal/frontmatter_io.py`) are position-specific: yes, do not reuse them for IPS.

### Pitfall 4: Citation verification needs history and exact shapes
CI has `fetch-depth: 0` (verified), so `git cat-file -e <sha>:<path>` works; local shallow clones and the Cloud Run image may not. Make the resolver return a distinct "unverifiable (shallow)" error rather than a false pass. Require 40-hex SHAs. Citing a commit that touched a path but not the cited claim cannot be machine-checked; the detectors generate the citations, so correctness comes from code, not the model.

### Pitfall 5: Banned-term false positives
Words like "rate", "likely", "alpha" appear in legitimate conformance prose ("interest rate" in a cited commit title). Scope the scan to the lesson YAML values and banner, not to quoted commit subjects; support regexes in the term file; include a negative test fixture (clean file passes) and a positive one per term class. Suggested classes: hit rate, win rate, success rate, accuracy, percent correct/right, probability, odds, likelihood/likely, confidence interval, Brier, alpha, outperform, edge, calibrat*. Remember `calibrat*` conflicts with banner phrasing "calibration is deferred" so keep the banner free of it. Also ban bare percentages (`\d+\s*%`) in lesson values.

### Pitfall 6: `r3` cannot be both unmodified (D-01) and a consumer (D-10)
Plan the minimal `r3.md` edit explicitly; `LINE_BUDGET["r3"] = 150` and r3 is already long (check current line count). Update `test_r3_has_zero_idx_data_tools`-style tests only if needed. Also `build_r3_prompt` in dispatch.py embeds no findings by design; do NOT inject lesson text into the prompt there, let r3 call `get_lessons`.

### Pitfall 7: Stale uncommitted local edits
`_refuse_dirty` blocks writes if `policy/lessons.md` has uncommitted local changes (D-10 of Phase 16). The operator script should surface that error plainly.

## Code Examples

CAS write skeleton (pattern from `append_event` in `mcp_servers/idx_journal/tools/writes.py`, lines ~695-765):
```python
idem = new_idem_token()
backend = get_backend()
assert_journal_writable(backend)
rel_path = validate_repo_path("policy/lessons.md")
base = _read_at_tokens(backend, rel_path, expected_head, expected_blob, tool="write_lessons")
new_bytes = render_lessons(validated_lessons, banner=banner_from_ledger())  # code-rendered
sha = _commit(backend, [FileChange(rel_path, new_bytes)],
              expected_head=expected_head, message=build_message(subject, body, idem))
```
Floor read (pattern; verify against IPS edit):
```python
post = frontmatter.loads(ips_text)
floor = int(post.metadata["min_lesson_occurrences"])  # default 3
```
Banner contract: `<!-- graded-predictions: 0 -->` parsed by regex in CI and compared to `graded_count(read_predictions())`.

## State of the Art
Not applicable (internal design). The tool/agent patterns follow Phases 9, 15 and 16 in this repo.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Operator accepts the script (not the agent) assembling git-history evidence instead of a history MCP tool | Gaps 1-2 | If the operator wants the agent to call history tools, scope grows by two Protocol methods plus a GraphQL implementation |
| A2 | CI going red when graded count changes (until rerun) is acceptable | Pitfall 2 | Unwanted red CI on the first grading; alternative is a warning-only age check |
| A3 | Cap of 5 lessons / ~2,000 chars | Pattern 3 | Discretion item; low risk |
| A4 | Adding a non-pipeline `reflect` agent file is acceptable to the roster tests after deliberate edits | Gaps | Tests are hard-coded to four agents; they must be updated, not bypassed |
| A5 | Banned-term list contents in Pitfall 5 | Pitfall 5 | Discretion item; tune in the policy file |

## Open Questions (RESOLVED)

1. **RESOLVED (R-02):** **Does the agent literally call history/override tools, or does the script pre-assemble evidence?** CONTEXT D-01 says tool allowlist read-only on diffs; the backend has no history API. Recommend script pre-assembly (A1); confirm before planning the tool work.
2. **RESOLVED (R-01):** **D-01 "r3 not modified" vs D-10 injection.** Injection needs at least a one-line `r3.md` plus allowlist change (`get_lessons`) or, with no edit, relies on r3 voluntarily calling `read_policy("lessons")`, which is not a guarantee. Recommend the minimal edit and noting it.
3. **RESOLVED (D-08: kept in file, status-marked, filtered by get_lessons):** **Should unpromoted observations live in `lessons.md`?** D-08 implies yes. Keep them there, clearly status-marked, and rely on `get_lessons` for filtering.

## Environment Availability
No new external dependencies. Needs `git` on the operator machine (present), `claude` CLI (used by dispatch), and a reachable idx-journal (script aborts otherwise). Live-CLI tests in the repo (`test_agent_isolation.py` live test) are existing precedent; keep any live agent test skipped by default.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (existing), ruff, mypy strict on `engine/` |
| Config file | `pyproject.toml` |
| Quick run | `uv run pytest engine/tests/test_lessons_*.py engine/tests/test_policy_docs.py -q` |
| Full suite | `uv run pytest -q && uv run ruff check engine/ mcp_servers/ && uv run mypy` |

### Phase Requirements -> Test Map
| Req | Behavior | Type | Command | Exists |
|-----|----------|------|---------|--------|
| REFL-01 | Evidence gatherer + detectors on a temp git repo fixture; honest-empty run yields valid file | unit | `pytest engine/tests/test_lessons_evidence.py` | Wave 0 |
| REFL-01 | `write_lessons` CAS commit, refuses stale head/dirty tree | integration (fake backend, see `fake_github.py`, `test_idx_journal_writes.py`) | `pytest engine/tests/test_lessons_write.py` | Wave 0 |
| REFL-02 | `get_lessons` returns only active, capped; r3.md allowlist includes it | unit | `pytest engine/tests/test_lessons_select.py engine/tests/test_agent_definitions.py` | Wave 0 |
| REFL-05 | Model rejects hypothesis on unpromoted, missing citation, missing separation | unit | `pytest engine/tests/test_lesson_schema.py` | Wave 0 |
| REFL-06 | Floor read from IPS; count below floor cannot be `active` | unit | same + `test_policy_docs.py` | Wave 0 |
| REFL-07 | Banner == live graded count; banned terms fail; clean file passes | unit over real `policy/lessons.md` | `pytest engine/tests/test_lessons_policy.py` | Wave 0 |
| D-05 | Every citation in real lessons.md resolves (git cat-file / uuid in overrides / path exists) | unit | `test_lessons_policy.py` | Wave 0 |

### Sampling Rate
Per commit: quick run. Per wave: full suite. Phase gate: full suite green.

### Wave 0 Gaps
- Test files above; temp-git-repo fixture helper; fixture lessons files (valid, floor-violating, banned-term, stale banner).
- Update pinned tool lists and agent roster tests (Gaps 3, 4).

## Security Domain

| ASVS | Applies | Control |
|------|---------|---------|
| V4 Access Control | yes | Tool allowlist: reflect gets idx-journal only, no idx-data, no Write/Edit/Bash; no `commit_decision`/`update_position` |
| V5 Input Validation | yes | Pydantic models; fixed path in `write_lessons` (no caller path, `validate_repo_path`) |
| V2/V3/V6 | no | none |

| Threat | STRIDE | Mitigation |
|--------|--------|-----------|
| Prompt injection via commit messages/override reasons/R3 narratives flowing into the agent | Tampering | Treat evidence as data (same clause as `r3.md`); code owns counts and status; validated schema; banned-term and citation checks on write |
| Lesson text steering R3 toward ratings | Elevation | R3 still barred from rating vocabulary by schema; lessons labeled process reminders, never citable evidence |
| Lessons read as investment advice if shared | Repudiation/legal | Private repo (existing `repo-visibility.yml`); no outcome claims |
| Secret leakage into lessons | Info disclosure | Existing gitleaks/`verify_no_plaintext_secrets` checks cover `policy/` |

## Sources

### Primary (HIGH, read in this session)
- `18-CONTEXT.md`, `.planning/REQUIREMENTS.md` (REFL lines 86-92, 133-136)
- `mcp_servers/idx_journal/tools/reads.py`, `writes.py`; `engine/journal/backend.py`, `paths.py`, `message.py`
- `.claude/agents/r3.md`, `engine/analysis/dispatch.py`, `.claude/mcp-configs/r3.json`
- `engine/schema/override.py`, `engine/schema/analysis_artifact.py` (`rating_vocabulary_hits`), `engine/ledger/store.py` (`graded_count`)
- `engine/tests/test_agent_definitions.py`, `test_commit_decision.py`, `test_policy_docs.py`, `.github/workflows/ci.yml`, `policy/lessons.md`, `policy/IPS.md`, `ledger/*`
- Repo state: `ledger/overrides.jsonl` 0 lines, `predictions.jsonl` 3 rows, `analysis/` three R3 artifacts, `positions/` history 2-6 commits per file.

### Tertiary
- None. No external sources needed; no web lookups performed.

## Metadata
**Confidence:** Stack HIGH (no new libs); Architecture MEDIUM (history-access choice pending operator); Pitfalls HIGH.
**Research date:** 2026-10-03. **Valid until:** until journal tool surface or agent roster changes.
