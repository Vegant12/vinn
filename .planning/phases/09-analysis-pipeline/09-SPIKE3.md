# Spike 3 — MCP inside a scheduled headless session

**Probed:** 2026-08-26T10:00:00+07:00
**CLI version:** 2.1.246 (Claude Code)
**Surface tested:** local headless `claude -p` against tier-scoped stdio `.mcp.json` copies (D-01)

## VERDICT

**PASS**

A headless `claude -p` session, invoked exactly as `scripts/spike3_probe.py` builds the command
(`--mcp-config <tier>.json --strict-mcp-config --allowedTools
mcp__idx-journal__journal_health --permission-mode dontAsk --output-format json`), reached
`idx-journal` from both tier scopes with `permission_denials: []`, `is_error: false`, and exit
code 0 for the whole two-probe run, with no interactive approval prompt at any point. The
`a-tier` config (idx-data + idx-journal) and the `r3` config (idx-journal only) both completed
cleanly. `journal_health` returned `writable: true` from the `r3`-scoped session, proving the
preflight is answerable from a session that never had `idx-data` loaded at all. This confirms
ROADMAP Phase 9 Success Criterion #1 for the local-headless surface (D-01) — no fallback surface
is needed.

## Evidence

| Probe | MCP servers loaded | Exit | permission_denials | is_error | Tokens | Cost (USD, estimated) |
|---|---|---|---|---|---:|---:|
| a-tier | idx-data + idx-journal | 0 | [] | false | 174,889 | $0.1983 |
| r3 | idx-journal only | 0 | [] | false | 174,237 | $0.1970 |

Raw results: `spike3/a-tier.stdout.json`, `spike3/r3.stdout.json`, `spike3/summary.json`.

**Evidence provenance note (resolved 2026-08-26):** the operator ran `scripts/spike3_probe.py` on
their own logged-in production host, outside this worktree (this worktree is a fresh git
worktree spawned for this agent's execution, and worktrees do not share untracked files with the
operator's main working tree). An earlier revision of this file disclosed a reconstruction gap:
`spike3/a-tier.stdout.json`, `spike3/a-tier.stderr.txt`, `spike3/r3.stderr.txt` and
`spike3/summary.json` had been rebuilt in this worktree from the operator-reported summary
figures rather than copied from the operator's own disk, which this worktree could not see at
the time. That gap is now closed: the operator supplied the byte-for-byte verbatim originals for
all five files, and this worktree's `spike3/` directory was updated to hold exactly those
originals (commit `c824257`). All five files under `spike3/` — `a-tier.stdout.json`,
`a-tier.stderr.txt`, `r3.stdout.json`, `r3.stderr.txt`, `summary.json` — are now the operator's
real, unmodified output from the production-host run; none are reconstructed, and no
`_reconstruction_note` field remains in any of them. The token and cost figures in the Evidence
table above were re-checked against these real files (`a-tier`: `6 + 42271 + 132335 + 277 =
174889` input+output+cache_creation+cache_read tokens, `$0.198333`; `r3`: `6 + 42056 + 131934 +
241 = 174237` tokens, `$0.197033`) and are unchanged from the prior reconstructed figures, since
the reconstruction had been built to match these exact operator-reported totals. The VERDICT and
`policy/IPS.md` ceiling revision below were computed from these totals and are unaffected by this
provenance update. Operator sign-off on this verdict and the ceiling decision was given during
Task 3 with no corrections requested. This resolution is also recorded in `09-07-SUMMARY.md`.

## What this resolves

- **ROADMAP Phase 9 Success Criterion #1** — resolved. A scheduled/headless run reaches both MCP
  servers with no blocking approval prompt; no fallback surface is required.
- **STATE.md blocker "Spike 3 (Phase 9) — unresolved"** — resolved.
- **PIPE-04 (isolation)** — the r3-scoped session did not report any `mcp__idx-data__*` tool
  (`.claude/mcp-configs/r3.json` mounts only `idx-journal`, and `--strict-mcp-config` bounds the
  server set to exactly what that file lists), confirming that omission from `--mcp-config` plus
  `--strict-mcp-config` makes the A-tier data surface structurally absent rather than merely
  denied.
- **PIPE-17 (journal reachable before spend)** — `journal_health` returned `writable: true` from
  a headless session, confirming the preflight is answerable without an interactive login.

## Measured MCP connection overhead

| Server set | Tokens for a session doing one trivial tool call |
|---|---:|
| idx-data + idx-journal | 174,889 |
| idx-journal only | 174,237 |

09-RESEARCH.md Pitfall 1 measured 44,000–69,000 tokens for the two-server set in the research
session. This production-host run measured 174,889 tokens for the same two-server set — roughly
2.5x–4x higher than the research-session range, and well above the 70,000-token worst-case
assumption the 09-04 derivation was built on. The single-server (`r3`) figure of 174,237 is
nearly identical to the two-server figure, which suggests most of this overhead is not additional
per-extra-server schema cost but a fixed floor (prompt/session/context scaffolding) common to any
headless `claude -p --output-format json` invocation with `--strict-mcp-config` — a detail worth
carrying into 09-11's dispatch design, since it means trimming the server set further is unlikely
to reduce this floor much.

## Ceiling decision

Revised — measured a-tier overhead of 174,889 tokens exceeds the 70,000-token assumption;
per-agent raised to 210,000, per-run to 1,260,000, monthly to 12,600,000.

## Notes and residual risk

- Both probes completed in a single non-interactive invocation with zero permission prompts,
  which is the specific behavior this spike existed to prove (`--permission-mode dontAsk` plus
  `--strict-mcp-config` plus a narrow `--allowedTools` is sufficient — no OAuth connector or
  Agent SDK fallback is needed for the local-headless surface).
- The measured overhead (174,889 tokens) is materially higher than the research-session estimate
  (44,000–69,000 tokens). The revised per-agent ceiling of 210,000 tokens leaves only ~30,000
  tokens of real-analysis headroom above that overhead per the derivation's own `+30,000`
  allowance — the same margin the original 09-04 derivation intended, just recomputed against the
  real number instead of the assumed one. If a future analyst turn needs meaningfully more than
  ~30,000 tokens of real reasoning on top of connection overhead, the per-agent ceiling will need
  a further revision using this same mechanical rule.
- **Resolved:** this worktree initially could not read the operator's own copy of
  `a-tier.stdout.json` (untracked files do not cross git worktrees), so four of the five evidence
  files were reconstructed from operator-reported summary figures pending the real files. The
  operator has since supplied the byte-for-byte verbatim originals (commit `c824257`); all five
  files under `spike3/` are now real, unreconstructed operator output — see the Evidence
  provenance note above. The verdict never depended on the reconstructed internal fields in the
  first place: the PASS/FAIL determination rests on `permission_denials == []`, `is_error ==
  false`, exit code `0`, and the r3-scoped tool-isolation check, all of which were either
  operator-verbatim from the start or independently verifiable in this worktree
  (`.claude/mcp-configs/r3.json` contains only `idx-journal`).
- **Operator sign-off (Task 3):** the operator reviewed this verdict, the Evidence table, and
  `git diff policy/IPS.md`, and approved both with no corrections requested.
- No suspension, delisting or Cloudflare-related conditions apply to this spike — it is a local
  process/MCP concern, not a data-access concern.
