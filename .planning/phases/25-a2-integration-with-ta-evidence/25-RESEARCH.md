# Phase 25: A2 Integration with TA Evidence - Research

**Researched:** 2026-10-12
**Domain:** MCP tool exposure of a deterministic TA engine to an evidence-tier LLM agent, plus schema/CI enforcement of citation fidelity and output discipline (internal codebase; no new external libraries)
**Confidence:** HIGH on codebase facts (all verified by reading/executing repo code this session); MEDIUM on enforcement-design recommendations (judgment, flagged in Assumptions Log)

## User Constraints

No CONTEXT.md exists for this phase (operator chose to continue without discuss-phase). Binding constraints therefore come from CLAUDE.md, ROADMAP Phase 25 success criteria, REQUIREMENTS PIPE-19..22, and the upstream decisions below.

### Locked (from ROADMAP / REQUIREMENTS / prior phases; treat as locked)
- Two bundled tools, `get_technical_setup` and `get_technical_levels` (not four raw per-tier tools). [CITED: .planning/research/ARCHITECTURE.md "A2 Integration"; ROADMAP Phase 25 SC1]
- A2 stays evidence-tier: no ratings, no valuation language, no thesis fields, no citations field (HARD RULE 1, `engine/schema/analysis_artifact.py`).
- LLMs never compute numbers code can compute (CLAUDE.md Architectural constraint); A2 copies values verbatim.
- Phase 24 decisions carried forward: on-demand compute, nothing persisted (D-21-01); `TA_ENGINE_VER` bump enforced by test; no composite score; scenario text only from `SCENARIO_TEMPLATES`.
- Repo stays private; output never distributed (CLAUDE.md).

### Claude's Discretion
Everything not above: payload projection shape, label grammar, where the numeric-equality check runs, hedge/length thresholds, a2.md wording.

### Deferred (OUT OF SCOPE)
Screener consumption (Phase 27), weekly digest, mobile delivery (Phase 26), any A3/flow analyst, new TA calculations, persisting TA to tables.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PIPE-19 | A2 reaches TA evidence via bundled MCP tools, preserving tool order and evidence-only contract | New `mcp_servers/idx_data/tools/technical.py` (2 tools), registered in `server.py::_register_all`; a2.md `tools:` + call-order edit; agent-definition tests that must be updated (see Pitfalls 1, 2) |
| PIPE-20 | Citation-resolution CI check extends to every new evidence type by numeric equality | Atomic-scalar TA finding grammar + pure catalog function + verifier; extends `resolve_citations` usage; one check offline on fixtures, one integration check against a live recompute |
| PIPE-21 | A2 structurally unable to emit BUY/SELL/HOLD/valuation despite richer payload | Already structural in schema; verified 201 TA enum values + 7 scenario templates produce zero `rating_vocabulary_hits`; add a drift test so future TA vocabulary can never collide, and an explicit test that the TA tools surface no rating-shaped field |
| PIPE-22 | A2 output length and hedge language bounded | A2-specific schema validators (narrative cap, finding cap, TA-finding cap, hedge-count cap, certainty-inflator ban) + synthetic-violation tests per new evidence type |
</phase_requirements>

## Summary

The TA engine is finished and A2 has no path to it yet: `grep` finds `get_technical_setup`/`get_technical_levels` only in planning docs and `policy/ta-setups.md`; `mcp_servers/idx_data/tools/` has no `technical.py`. The compute entry point is `engine.ta.evidence.compute_ta_evidence_for(conn, ticker=, as_of=)`, which returns a frozen `TAEvidence` (3 timeframes + alignment + `SynthesisSet`) and raises `StalePivotsError` if stored `ta_pivots` disagree with a recompute. Full JSON of that object is ~39-45 KB per ticker (about 11-15k tokens); the daily timeframe alone is ~13-15 KB and the Tier 4 synthesis ~9-11 KB (measured this session on BBCA/BBRI/CBDK deep fixtures). Passing the whole object would approach the 25k-token MCP ceiling and invite long prose, so the tools must return bounded projections.

Two existing mechanisms matter and one does not do what the phase name suggests. (1) The A2 schema gate (RATING_LITERALS + VALUATION_PHRASES) already scans A2 narrative, `changes_since_last_run`, every finding label/value and every gap detail; I ran it over all 201 closed-vocabulary TA strings plus the 7 scenario templates and got zero hits, so PIPE-21 is largely a "prove it stays true" task. (2) `resolve_citations` / `verify_synthesis` only compare R3 citations to A2 findings; it never compares A2 findings to the tool payload, and A2 findings today are composite strings (`rsi14=58.828, macd=-114.4175, ...`) that `parse_number` cannot parse, so they degrade to exact-string comparison. PIPE-20's "numeric equality, not presence" therefore needs two things: TA findings must be atomic scalars (one number per finding), and a new verifier must compare A2's TA findings to a deterministic recomputation of the engine's catalog.

PIPE-22 has no existing mechanism: `narrative` is capped at 8000 chars, `findings` is unbounded, and there is no hedge or certainty lexicon on A2. These must be added as A2-only schema validators (schema-first, per 09-RESEARCH Pattern 2) and tested with synthetic violations built from the new evidence types.

**Primary recommendation:** Build `technical.py` as a thin read shell over `compute_ta_evidence_for`, returning a bounded, pre-labelled projection whose every numeric is a `{label, value}` catalog row A2 copies verbatim; verify A2's TA findings against a pure `ta_catalog()` recomputation; put length/hedge/certainty limits in `AnalysisArtifact._hard_rules` for `agent_id == "A2"`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| TA calculation (pivots, zones, patterns, setups) | Compute plane (`engine/ta/`) | — | Already built; LLM never computes (CLAUDE.md) |
| Catalog of citeable figures (labels + exact value strings) | Compute plane (new pure module `engine/ta/catalog.py`) | — | One authoritative home for label grammar and number formatting; used by tool AND verifier so they cannot drift |
| Exposure to A2 | MCP data plane (`mcp_servers/idx_data/tools/technical.py`) | — | Matches `get_indicators` bundling precedent; Envelope carries as_of/source |
| Rating/valuation refusal | Schema (`engine/schema/analysis_artifact.py`) | Agent prompt, CI re-validation (`engine/checks/analysis_artifacts.py`) | Existing three-layer design; schema is primary |
| Length/hedge bounds | Schema (A2 validators) | a2.md prompt | Same reasoning: prompt alone is not a guarantee |
| Numeric-equality verification | Judgment-adjacent check module (`engine/analysis/`, pure) | CI integration job (Postgres) | Pure function with fixtures; live recompute only where a DB exists |
| Agent tool allowlist/order | `.claude/agents/a2.md` + `test_agent_definitions.py` | `dispatch.py` derives `--allowedTools` from the file (single home) | Already single-sourced |

## Standard Stack

No new dependencies. Everything needed is in the repo already.

### Core (all existing, versions per CLAUDE.md STACK)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| FastMCP | 3.4.5 | Register two tools via `@mcp.tool` inside `register(mcp)` | Existing `market.py` pattern [VERIFIED: codebase] |
| Pydantic | 2.13.4 | Payload models (`extra="forbid"`), schema validators | Existing house style [VERIFIED: codebase] |
| psycopg + psycopg_pool | 3.3.4 | `pool_from(ctx).connection()` feeds `compute_ta_evidence_for` | Existing `db.py` [VERIFIED: codebase] |
| pytest + syrupy | existing | Unit, snapshot, integration tests | Existing suite [VERIFIED: codebase] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| On-demand compute in tool (D-21-01) | Materialize into typed tables (ARCHITECTURE.md Anti-Pattern 3) | See Open Question 1: planning docs and the shipped engine disagree; the engine shipped on-demand and Phase 25 should follow it. Screener (Phase 27) can revisit. |
| Atomic scalar findings | Keep composite `k=v, k=v` strings | Composite strings cannot be numerically compared; they fall to exact-string match and punish harmless formatting. Atomic scalars give true numeric equality. |

**Installation:** none. **Version verification:** not applicable (no packages added).

## Architecture Patterns

### System Architecture Diagram

```
daily_engine -> dispatch.run_agent  (claude -p --agent a2, a-tier.json MCP config)
                         |
   A2 call order:  get_triggers -> get_quote -> get_ohlcv -> get_indicators
                   -> get_technical_setup(tf=daily [,weekly/monthly if trigger needs it])
                   -> [get_technical_levels only when a finding must cite a specific zone]
                   -> get_flags -> get_index -> write_analysis_artifact
                         |
  get_technical_setup / get_technical_levels   (mcp_servers/idx_data/tools/technical.py)
      pool conn -> compute_ta_evidence_for(ticker, as_of)   [reads ohlcv + ta_pivots, pure compute]
          |-- StalePivotsError / no ohlcv  -> Envelope(as_of=None, data=None)  (explicit gap)
          '-- TAEvidence -> project (bounded) -> catalog rows {label, value}  -> Envelope(as_of, source="computed:ta_engine@<ver>")
                         |
  A2 copies catalog rows verbatim into Findings (+ as_of/source from envelope)
                         |
  write_analysis_artifact -> AnalysisArtifact validators:
        RATING/VALUATION gate (existing) + A2 length/hedge/certainty caps (new) + unique labels (new)
                         |
  git (analysis/<T>/<D>/a2.md) -> CI: check_artifacts re-validates; ta numeric verifier (fixtures offline; live recompute in Postgres job)
                         |
  R3 cites A2 findings -> resolve_citations (label + value, numeric) -> verify_synthesis
```

### Recommended Project Structure
```
engine/ta/catalog.py                         # pure: TAEvidence/projection -> ordered [(label, value_str)]; label grammar constants
engine/analysis/ta_evidence_check.py         # pure: verify_ta_findings(artifact, catalog) -> problems
mcp_servers/idx_data/tools/technical.py      # get_technical_setup, get_technical_levels
mcp_servers/envelope.py                      # + SRC_TA constant
engine/schema/analysis_artifact.py           # + A2-only validators (caps, lexicon, unique labels)
engine/checks/analysis_artifacts.py          # + call TA label-grammar check on committed A2 files (offline part)
.claude/agents/a2.md                         # tools + order + TA discipline paragraph
engine/tests/test_ta_catalog.py, test_technical_tools.py, test_a2_ta_discipline.py, test_ta_evidence_check.py
```

### Pattern 1: Bundled, bounded projection (mirror `get_indicators`)
**What:** One object per (ticker, date, timeframe). `get_technical_setup(ticker, date=None, timeframe="daily")` returns: trend + last structure break; nearest N support/resistance/contested zones (reuse `synth_evidence.nearest_above/below/contested_zones`, bounded constant); active confirmed/developing patterns with confidence band; confirmation/divergence facts; named conflicts; alignment label; and, for daily only, the Tier 4 synthesis (setups with entry/target/invalidation zones, 3 scenarios, 8 components with reasons). `get_technical_levels(ticker, timeframe="daily", date=None)` returns the full zone list, top-N by strength with `truncated: bool` (same contract as `get_ohlcv`, `MAX_SERIES_ROWS`).
**Why:** one weekly/monthly call each keeps responses small; synthesis is daily-only by SYN-01 [VERIFIED: policy/ta-setups.md], so weekly/monthly calls omit it.
**Source:** ARCHITECTURE.md "A2 Integration"; market.py `get_indicators`.

### Pattern 2: Catalog = single source of citeable strings
**What:** `engine/ta/catalog.py` defines the finding-label grammar and renders every numeric/enum A2 may cite as `(label, value)` with Decimal-exact strings (the engine already serialises Decimals as `str` via `_jsonable`). The tool includes these rows in its payload; the verifier regenerates them from a fresh recompute. Labels are stable IDs, e.g. `TA daily zone S1 price_low`, `TA daily setup bullish_breakout invalidation price_high`, `TA daily pattern double_bottom neckline`, `TA daily pivot swing_high 2026-09-02 price`.
**Why:** PIPE-20 requires numeric equality on zone bounds, neckline levels, pivot values, invalidation prices. Equality needs one scalar per Finding, with a label unique within the artifact and reproducible from the engine.
**Example:**
```python
# Source: pattern derived from engine/analysis/citation_resolver.py (parse_number/NumericValue)
def verify_ta_findings(art: AnalysisArtifact, catalog: Mapping[str, str]) -> list[str]:
    problems: list[str] = []
    for f in art.findings:
        if not f.label.startswith("TA "):
            continue
        want = catalog.get(f.label)
        if want is None:
            problems.append(f"PIPE-20 UNRESOLVED: {f.label!r} is not in the engine catalog")
            continue
        a, b = parse_number(f.value), parse_number(want)
        same = (a == b) if a is not None and b is not None else " ".join(f.value.split()) == " ".join(want.split())
        if not same:
            problems.append(f"PIPE-20 MISMATCH: {f.label!r} says {f.value!r}, engine says {want!r}")
    return problems
```
Use exact Decimal equality for TA (do not reuse the 1e-6 relative tolerance, which at price 8,000 would admit a 0.008 difference).

### Pattern 3: A2-only schema validators (schema first, prompt second)
Add to `AnalysisArtifact._hard_rules` under `if self.agent_id == "A2"`: `len(narrative) <= A2_NARRATIVE_MAX`, `len(findings) <= A2_FINDINGS_MAX`, `count(label startswith "TA ") <= A2_TA_FINDINGS_MAX`, unique labels, hedge-count cap, certainty-inflator ban, and (recommended) every number in `narrative`/`changes_since_last_run` must equal some finding's value (reuse `uncited_numbers` with findings standing in for citations). Error messages must carry the PIPE id (the convention `_describe_validation_error` relies on).

### Anti-Patterns to Avoid
- **Passing the full `TAEvidence` JSON through:** 11-15k tokens per ticker; A2 would drown and R3 would cite noise.
- **Composite `k=v` finding values for TA:** defeats numeric equality; use one scalar per Finding.
- **Range strings as one value (`8,050-8,200`):** `parse_number` returns None; emit `price_low` and `price_high` as two findings. Note scenario templates embed `{price_low}-{price_high}`; the catalog should expose the numbers, not the sentence.
- **Raising from the tool on stale pivots:** return `Envelope(as_of=None, data=None)` so A2 records a `data_gaps` entry; a raised error looks like a crash.
- **Adding a hedge/length rule only in a2.md:** the prompt is not a guarantee.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| TA computation | Any value computed in the tool/agent | `compute_ta_evidence_for` + existing `synth_evidence` helpers | Determinism, `TA_ENGINE_VER` stamping, already golden/walk-forward tested |
| Rating vocabulary | A second banned list | `rating_vocabulary_hits` | CLAUDE.md-level rule: one copy of this vocabulary |
| Numeric parsing | New regex | `citation_resolver.parse_number` / `uncited_numbers` | Already handles thousands separators, units, ISO dates |
| Decimal serialisation | New formatter | `evidence._jsonable` convention (Decimal -> `str`) | Keeps tool, catalog and verifier byte-identical |
| Tool allowlist | A hand-written `--allowedTools` | `dispatch.load_agent_specs` derives it from a2.md `tools:` | Single home already |
| Envelope/provenance | Custom response wrapper | `Envelope[T]` | `as_of`/`source` required by type (DSVC-02) |

**Key insight:** this phase adds almost no new logic; its value is closing three loops (A2 sees evidence, A2's copy is provably faithful, A2's prose is bounded). Reuse the existing validators and add only the missing ones.

## Common Pitfalls

### Pitfall 1: Agent-definition tests that break when tools are added
**What goes wrong:** `test_mcp_tool_name_mirror_matches_decorator_count` compares the fallback mirror set to the count of `@mcp.tool` decorators in `mcp_servers/idx_*/tools/*.py`; `test_every_mcp_token_names_a_real_tool` checks a2.md tokens against registered tools.
**How to avoid:** add both tool names to the mirror in `_real_server_tool_names`; register in `server.py::_register_all` (a new tools module is not picked up otherwise). `test_agent_file_under_its_line_budget` caps a2.md below 120 lines (currently 82), so the TA paragraph must stay compact (about 25 lines max).
**Warning signs:** decorator count off by 2.

### Pitfall 2: Forgetting the A-tier MCP config / allowlist surfaces
**What goes wrong:** a2.md `tools:` is the single home for `--allowedTools`; `.claude/mcp-configs/a-tier.json` already loads `idx-data`, so no config change is needed, but `test_a_tier_config_has_both_servers` and `test_tier_configs_match_root_mcp_json_blocks` must stay green. R3 must remain at zero idx-data tools (`test_r3_has_zero_idx_data_tools`), and a new TA tool must not be granted to A4/A5 without a deliberate test (mirror `test_only_a4_may_cite_computed_fundamental_ratios`: add `test_only_a2_holds_technical_tools`).

### Pitfall 3: Label collisions make citations ambiguous
**What goes wrong:** `resolve_citations` takes the first finding whose collapsed label matches. With many TA findings, two with the same label silently resolve to whichever is first.
**How to avoid:** unique-label validator for A2 (and recommended for all A-tier); stable ID-based label grammar.

### Pitfall 4: Composite findings defeat PIPE-20
Existing A2 findings (`analysis/BBCA/2026-06-15/a2.md`) are multi-figure strings; `parse_number` returns None so R3 citations compare as exact strings. For TA findings insist on one scalar per Finding. Existing non-TA finding style may stay, but be explicit that PIPE-20 scope is the new TA types. (Open Question 3.)

### Pitfall 5: Confidence inflation through status words
**What goes wrong:** engine statuses `developing`/`confirmed`/`invalidated` and confidence bands `low|medium|high` are evidence. An A2 that writes "a confirmed double bottom" when status is `developing` has inflated certainty without any banned token.
**How to avoid:** make status and confidence-band first-class catalog rows (`TA daily pattern double_bottom status = developing`), and add a verifier rule that any narrative sentence naming a pattern family must not co-occur with a stronger status than the catalog's (simple per-family check: narrative "confirmed <family>" requires catalog status `confirmed`). Keep this check small and test it with synthetic violations.

### Pitfall 6: Staleness and bar-date mismatch
`compute_ta_evidence_for` raises `StalePivotsError` when `ta_pivots` lag a recompute (needs `python -m engine.ta.store --tickers X`), and Tier 4 can be `status="unavailable"` with reason (`no_daily_evidence`, `bar_dates_mismatch`). Both must reach A2 as explicit data, not exceptions: the unavailable synthesis is already typed (reason codes, 3 scenarios marked unavailable); stale pivots become `data=None` and A2 writes a `DEGRADED` gap. Also confirm the daily pipeline refreshes `ta_pivots` before dispatch (Open Question 2).

### Pitfall 7: Tool latency / Cloud Run
Compute runs per call (3 timeframes, patterns, confirmation). Not measured through the MCP path in this session (no DB available locally; `pg_isready` no response). Plan a measurement task; A2 should call setup once per timeframe it needs.

### Pitfall 8: Scenario text and `{price_low}-{price_high}` ranges
Scenario `text` is rendered from templates with ranges embedded. If A2 copies a scenario text as a finding value, numbers inside it are not independently verifiable. Catalog rows should carry condition/implication enums plus separate bound scalars; A2 may quote enum names, not templated sentences.

## Code Examples

### Tool shell (pattern from market.py)
```python
# Source: mcp_servers/idx_data/tools/market.py (get_indicators), engine/ta/evidence.py
@mcp.tool
def get_technical_setup(
    ticker: Ticker, ctx: Context, date: dt.date | None = None,
    timeframe: Literal["daily", "weekly", "monthly"] = "daily",
) -> Envelope[TechnicalSetup]:
    with pool_from(ctx).connection() as conn:
        as_of = date or latest_ohlcv_date(conn, ticker)
        if as_of is None:
            return Envelope(as_of=None, source=SRC_TA, data=None)
        try:
            ev = compute_ta_evidence_for(conn, ticker=ticker, as_of=as_of)
        except (StalePivotsError, ValueError):
            return Envelope(as_of=None, source=SRC_TA, data=None)
    return Envelope(as_of=ev.as_of, source=f"{SRC_TA}@{ev.ta_engine_ver}",
                    data=project_setup(ev, timeframe))   # bounded + catalog rows
```
(`SRC_TA = "computed:ta_engine"`; existing constants are `postgres:*`/`git:*`, and TA is computed from `postgres:ohlcv` + `ta_pivots`; carrying `ta_engine_ver` in `source` ties each finding to `TA_ENGINE_VER`.) Do not interpolate identifiers into SQL; no new SQL is needed because the engine's own bound-parameter queries are reused.

### Synthetic violation test shape (PIPE-22)
```python
# Source: pattern from engine/tests/test_write_analysis_artifact.py; fixtures from engine/tests/synth_fixtures.py
@pytest.mark.parametrize("kind", ["zone_bound", "neckline", "pivot", "invalidation_price"])
def test_altered_ta_value_is_mismatch(kind): ...      # tamper one digit -> PIPE-20 MISMATCH
def test_narrative_hedge_pileup_rejected(): ...        # N+1 hedges around a zone claim -> ValidationError mentioning PIPE-22
def test_narrative_certainty_inflator_rejected(): ...  # "clearly confirmed breakout" while status=developing
def test_ta_findings_over_cap_rejected(): ...
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| A2 consumes `get_indicators` snapshot only | A2 also consumes bundled TA setup/levels | Phase 25 | Richer payload, same envelope |
| Citation check proves R3 numbers equal A2 findings | Also proves A2 TA findings equal engine catalog | Phase 25 | Closes the A2-to-source gap |
| Planning docs: "materialize TA, MCP = pure Postgres read" | Shipped: on-demand compute (D-21-01), nothing persisted | Phases 21-24 | Phase 25 tool computes on demand; see Open Question 1 |

**Deprecated/outdated:** the ROADMAP/STATE text "A2 integration (Phase 21)" is stale numbering; Phase 25 is the A2 integration phase [VERIFIED: ROADMAP.md].

## Runtime State Inventory

Not a rename/migration phase. Omitted.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Thresholds: A2 narrative cap about 2,500 chars (existing sole A2 sample is 1,221), findings cap about 40, TA findings cap about 24, hedge cap about 3 per artifact | Pattern 3 / PIPE-22 | Too tight rejects legitimate runs (R3 not dispatched for that ticker); too loose fails SC4. Needs operator sign-off; derive from a few real A2 runs first |
| A2b | Hedge lexicon (may, might, could, possibly, perhaps, appears, seems, suggests) and certainty-inflator list (clearly, strongly, definitely, certainly, undoubtedly, will, guaranteed, obviously) are the right sets | PIPE-22 | False positives on ordinary words ("will"); consider a word-boundary list reviewed by operator. Existing Tier-3 `BANNED`/"likely" precedent in `test_ta_confirmation_vocab.py` should be reconciled |
| A3 | Recompute-at-verify (not stored catalog) is acceptable for numeric equality, because `compute_ta_evidence_for` is deterministic as of a date | PIPE-20 | If ohlcv is later adjusted by a corporate action, a historical recompute differs from what A2 saw; verifier would false-fail old artifacts. Mitigate: verify at write/dispatch time and stamp `ta_engine_ver`; do not re-verify old committed artifacts in CI |
| A4 | CI Postgres integration job (`ci.yml` services: postgres:18) can host the live-recompute test with seeded fixtures | Validation | If seeding deep fixtures is heavy, run live check only locally; offline fixture check remains |
| A5 | Tool latency per call is acceptable (not measured through the MCP path) | Pitfall 7 | Dispatch timeout (`DEFAULT_TIMEOUT_S`) or budget issues; measure in a Wave |
| A6 | A2 should call weekly/monthly setup only when the dispatching trigger class needs cross-timeframe alignment (from ARCHITECTURE.md) | Architecture | Minor: more tokens |

## Open Questions

1. **On-demand vs materialized read path.**
   - Known: ARCHITECTURE.md (research, earlier) says never compute at tool-call time; the shipped engine (`evidence.py`: "D-21-01: computed on demand, nothing is persisted") and Phase 24 CONTEXT say on-demand, with `ta_pivots` the only stored table.
   - Unclear: whether the operator wants to reopen this before the screener.
   - Recommendation: follow the shipped decision for Phase 25 (compute in tool through `compute_ta_evidence_for`), measure latency, and record the screener implication for Phase 27.

2. **Who refreshes `ta_pivots` before A2 runs?** `StalePivotsError` is raised if stored pivots are stale. Verify the daily pipeline step order (ETL then `engine.ta.store`) before dispatch; if not guaranteed, the plan needs a pre-dispatch refresh or A2 will hit a DEGRADED gap every day.

3. **Scope of PIPE-20 for existing non-TA findings.** Recommendation: TA types only in this phase (the roadmap says "every new TA evidence type"); note that fixing composite-string findings is a separate improvement.

4. **Where numeric equality is enforced at run time.** Options: (a) engine-side verification after each A2 subprocess in `dispatch.py` (DB available on the Mac), rejecting or gap-flagging a mismatching artifact; (b) CI only. Recommendation: both, with (a) as the real guard because committed artifacts cannot be re-verified without the DB. Needs operator decision on reject-vs-flag.

5. **Should the unique-label and A2 caps apply to A4/A5?** Out of scope; keep A2-only to avoid regressing A4/A5.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| uv / Python 3.13 | all tests | yes | uv present at `/Volumes/Samsung SSD 990 EVO Plus Media 1/.local/bin/uv` | — |
| Local Postgres | integration tests, latency measurement | no (`pg_isready`: no response on :5432) | — | CI postgres:18 service; `IDX_POSTGRES_TEST_DSN`; or Neon DSN for a one-off measurement |
| claude CLI | live A2 dry run | not checked (human UAT) | — | Offline schema/fixture tests cover everything but the live run |

**Missing with no fallback:** none for planning. A live A2 run is a human UAT item (as in Phase 24).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + syrupy (existing); `pytest.mark.integration` for DB tests |
| Config file | `pyproject.toml`, `engine/tests/conftest.py` (`pg_conn` fixture, `--run-integration`) |
| Quick run command | `uv run pytest engine/tests -q -k "technical or ta_catalog or a2 or analysis_artifact or citation or agent_definitions"` |
| Full suite command | `uv run pytest -q` (plus `uv run ruff check engine/ mcp_servers/` and `uv run mypy`) |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PIPE-19 | Both tools registered; a2.md grants them; call order text lists setup after indicators; only A2 holds them; R3 still zero idx-data | unit | `uv run pytest engine/tests/test_agent_definitions.py -q` | existing file, new cases (Wave 0) |
| PIPE-19 | Tool returns bounded projection (size cap on JSON of worst-case fixture), `data=None` on stale/no data, weekly/monthly omit synthesis | integration | `uv run pytest engine/tests/test_technical_tools.py -q --run-integration` | no, Wave 0 |
| PIPE-19 | `ta_engine_ver` in source; `as_of` equals evidence as_of | unit | same file | Wave 0 |
| PIPE-20 | Catalog is complete: every zone bound, neckline/breakout/invalidation level, swing/pivot price, setup zone bound, in the projection has a catalog row and vice versa | unit (deep fixtures) | `uv run pytest engine/tests/test_ta_catalog.py -q` | Wave 0 |
| PIPE-20 | Tampered value for each evidence type (zone bound, neckline, pivot, invalidation) -> MISMATCH; unknown label -> UNRESOLVED; exact copy -> OK; formatting-only difference (`8,050` vs `8050`) -> OK | unit | `uv run pytest engine/tests/test_ta_evidence_check.py -q` | Wave 0 |
| PIPE-20 | R3 citation of an A2 TA finding resolves numerically; off-by-one-digit fails | unit | `uv run pytest engine/tests/test_citation_resolver.py -q` | existing, new cases |
| PIPE-20 | Live recompute equals catalog (deterministic as-of) | integration | `uv run pytest engine/tests/test_ta_evidence_check.py -q --run-integration` | Wave 0 |
| PIPE-21 | Every closed-vocabulary TA string and scenario template yields zero `rating_vocabulary_hits` (drift guard) | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q` | Wave 0 |
| PIPE-21 | Synthetic A2 artifact carrying BUY/`target price`/`attractive entry` in a TA finding, narrative, gap detail -> ValidationError | unit | same | Wave 0 |
| PIPE-21 | TA tool payload contains no field named rating/recommendation/size/order (extend ZON-09 style test through the projection) | unit | `uv run pytest engine/tests/test_technical_tools.py -q` | Wave 0 |
| PIPE-22 | Narrative > cap, findings > cap, TA findings > cap, duplicate labels, hedge pile-up, certainty inflator, status inflation ("confirmed" vs `developing`), un-sourced narrative number: each rejected, constructed from new evidence types | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q` | Wave 0 |
| PIPE-22 | A conforming maximal A2 artifact (all caps at limit) is accepted (no over-tightening) | unit | same | Wave 0 |
| Regression | Existing `analysis/BBCA/2026-06-15/a2.md` still validates under new A2 validators | unit | `uv run python -m engine.checks.analysis_artifacts` | existing |

### Sampling Rate
- **Per task commit:** the quick command above.
- **Per wave merge:** `uv run pytest -q` and `uv run python -m engine.checks.analysis_artifacts`.
- **Phase gate:** full suite, ruff, mypy green; `TA_ENGINE_VER` unchanged unless the catalog changes a calculation (the catalog is presentation only; confirm `test_ta_engine_ver` snapshots stay stable).

### Wave 0 Gaps
- [ ] `engine/tests/test_ta_catalog.py`, `test_ta_evidence_check.py`, `test_technical_tools.py`, `test_a2_ta_discipline.py`
- [ ] Update `_real_server_tool_names` mirror in `test_agent_definitions.py`; add `test_only_a2_holds_technical_tools`
- [ ] Reuse `engine/tests/ta_fixtures.py::deep_fixture_paths` and `synth_fixtures.py` builders (exist); no new framework
- [ ] Decide A2 threshold constants (Assumption A1) before writing the boundary tests

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (stdio local; Cloud Run auth unchanged from Phase 14) | existing `build_auth`/`operator_only` |
| V3 Session Management | no | — |
| V4 Access Control | yes | a2.md `tools:` allowlist; read-only tool on idx-data; R3 zero idx-data; test that only A2 holds TA tools |
| V5 Input Validation | yes | `Ticker` regex `^[A-Z]{4}$`, `dt.date`, `Literal` timeframe; engine `_validate_ticker/_validate_as_of`; no SQL built in the tool |
| V6 Cryptography | no | — |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Prompt injection via text in tool output | Tampering | TA payload is enums and numbers only (no free text; scenario text from fixed templates), so no injection surface; keep it that way with a test that every string in the payload is from a closed vocabulary or a numeric/date |
| LLM fabricates or alters a level | Tampering | PIPE-20 numeric-equality verification |
| LLM emits rating/valuation | Elevation of privilege (role) | Schema gate (primary), prompt, CI re-validation |
| Verbose/overconfident output laundering weak evidence | Repudiation/integrity | PIPE-22 caps and status-inflation check |
| Tool-call compute abuse (heavy compute per call) | DoS | Bounded projection, single-ticker input, no batch endpoint, pool max_size=4 |

## Sources

### Primary (HIGH confidence, verified in this session by reading/executing repo code)
- `.claude/agents/a2.md`; `engine/schema/analysis_artifact.py`; `engine/analysis/citation_resolver.py`; `engine/checks/analysis_artifacts.py`; `engine/analysis/dispatch.py`
- `engine/ta/evidence.py`, `engine/ta/types.py`, `engine/ta/synth_evidence.py`, `engine/ta/scenarios.py`; `policy/ta-setups.md`
- `mcp_servers/idx_data/server.py`, `tools/market.py`, `db.py`; `mcp_servers/envelope.py`
- `engine/tests/test_agent_definitions.py`, `test_mcp_tier_configs.py`, `test_idx_data_tools.py`, `test_ta_synth_vocab.py`
- Measured: full TAEvidence JSON 39-45 KB, synthesis 8.7-11.4 KB, daily timeframe 13-15 KB (BBCA/BBRI/CBDK deep fixtures); 201 TA vocabulary strings and 7 scenario templates: zero `rating_vocabulary_hits`
- `.planning/phases/24-ta-tier-4-setup-synthesis/24-CONTEXT.md`, `24-VERIFICATION.md`; `.planning/research/ARCHITECTURE.md`, `SUMMARY.md`; ROADMAP; REQUIREMENTS

### Secondary / Tertiary
- None. No external web sources were needed; this phase has no new third-party dependencies.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (no new libraries; existing patterns verified)
- Architecture: HIGH for tool/schema placement; MEDIUM for catalog/verifier placement (design judgment, Open Question 4)
- Pitfalls: HIGH for test-suite and composite-finding findings (verified in code); MEDIUM for latency (unmeasured)

**Research date:** 2026-10-12
**Valid until:** 30 days (internal code; invalidated by any change to `engine/ta/types.py` or the A2 schema)
