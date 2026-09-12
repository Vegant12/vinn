---
quick_id: 260912-eoi
status: planned
---

# Quick Task 260912-eoi: Rename project to VINN

**Description:** Rename the project's brand/display name and GitHub repo from "IDX Research System" / `idx-research` to "VINN". Full rename of repo + package name + docs, per operator decisions below. Internal domain-naming (mcp_servers.idx_data/idx_journal, `.mcp.json` server names) and the live launchd label stay unchanged — they name the IDX domain, not the project.

## Locked decisions (from AskUserQuestion this session)

1. **Keep** `mcp_servers.idx_data` / `mcp_servers.idx_journal` module names and `.mcp.json` server keys (`idx-data`, `idx-journal`) unchanged — "idx" describes the exchange domain, not the project brand.
2. **Rename** the GitHub repo `Vegant12/idx-research` → `Vegant12/vinn`. Update the local git remote URL to match. Operator will rename the local folder themselves afterward (do not touch the working-directory path this session).
3. **Keep** the live launchd label `com.idxresearch.dailyengine` unchanged — renaming it means uninstalling/reinstalling a live scheduled job for zero visible benefit (internal reverse-DNS identifier, not branding).
4. **Keep** `IDX_RESEARCH_BLUEPRINT.md`'s filename and title unchanged — historical foundational spec, referenced by exact filename from many current and archived docs; renaming risks broken cross-references for a cosmetic gain.

## Scope (grep-verified footprint, 2026-09-12)

**Rename `idx-research` → `vinn` in:**
- `pyproject.toml` line 2: `name = "idx-research"` → `name = "vinn"`
- `uv.lock` line 536: `name = "idx-research"` (regenerate via `uv lock`, don't hand-edit)
- `RUNBOOK.md` lines 9, 14, 33, 161: repo name + `gh api`/`gh repo edit` commands referencing `Vegant12/idx-research`
- GitHub repo itself via `gh repo rename`

**Rename display prose "IDX Research System" → "VINN" in:**
- `CLAUDE.md` line 4 (project title)
- `.planning/PROJECT.md` line 1 (H1 title)
- `.planning/ROADMAP.md` line 1 (H1 title)
- `.planning/research/SUMMARY.md` line 3 (project line)

**Explicitly out of scope (leave untouched):**
- `mcp_servers/idx_data/`, `mcp_servers/idx_journal/`, `.mcp.json` (decision 1)
- `launchd/com.idxresearch.dailyengine.plist`, `launchd/README.md` (decision 3 — these reference the plist filename/Label, not the project brand)
- `IDX_RESEARCH_BLUEPRINT.md` (decision 4)
- Anything under `.planning/milestones/`, `.planning/phases/`, `.planning/quick/` (historical record — never rewritten)
- `.planning/config.json`, `.planning/phases/05-trigger-risk-engine/05-10-restore-backfill-log.jsonl`, `.planning/phases/09-analysis-pipeline/spike3/summary.json` — pre-existing unrelated dirty files at session start, not touched by this task

## Tasks

### Task 1: Update pyproject.toml, regenerate uv.lock, update RUNBOOK.md
**Files:** `pyproject.toml`, `uv.lock`, `RUNBOOK.md`
**Action:**
1. Edit `pyproject.toml` line 2: `name = "idx-research"` → `name = "vinn"`
2. Run `uv lock` to regenerate `uv.lock` with the new project name (do not hand-edit the lockfile)
3. Edit `RUNBOOK.md`: update the repo name reference (line 9) and all three `gh api`/`gh repo edit` command lines (14, 33, 161) from `Vegant12/idx-research` to `Vegant12/vinn`
**Verify:** `grep -c 'idx-research' pyproject.toml` returns 0; `uv lock --check` (or a successful `uv sync --dry-run`) confirms the lockfile is consistent; `grep -n 'Vegant12/idx-research' RUNBOOK.md` returns nothing
**Done:** pyproject.toml, uv.lock, and RUNBOOK.md all reference `vinn`, no functional dependency changed

### Task 2: Update display-name prose across CLAUDE.md, PROJECT.md, ROADMAP.md, research/SUMMARY.md
**Files:** `CLAUDE.md`, `.planning/PROJECT.md`, `.planning/ROADMAP.md`, `.planning/research/SUMMARY.md`
**Action:** Replace the literal phrase "IDX Research System" with "VINN" at each of the four cited locations. Keep everything else on those lines unchanged (e.g. PROJECT.md's H1 becomes `# VINN`; CLAUDE.md's project name line becomes `**VINN**`).
**Verify:** `git grep -c "IDX Research System" -- . ':!.planning/phases' ':!.planning/milestones' ':!.planning/quick' ':!IDX_RESEARCH_BLUEPRINT.md'` returns no output (0 matches)
**Done:** the four current/forward-looking docs display "VINN" as the project name; historical/archived docs and the blueprint are untouched

### Task 3: Rename the GitHub repo and update the local remote
**Files:** none (external operation + git config)
**Action:**
1. `gh repo rename vinn --repo Vegant12/idx-research --yes` (renames on GitHub; `--yes` skips the interactive confirmation prompt, required for non-interactive execution; GitHub auto-redirects the old URL)
2. `git remote set-url origin https://github.com/Vegant12/vinn.git`
3. Confirm: `gh repo view Vegant12/vinn` succeeds and `git remote -v` shows the new URL
**Verify:** `git ls-remote origin` succeeds against the new URL (proves the remote is reachable, not just that the URL string changed)
**Done:** GitHub repo is `Vegant12/vinn`, local `origin` points at it, remote reachable

## Must-haves (for verification)

- **Truths:**
  1. `pyproject.toml`'s `[project].name` is `"vinn"` and `uv.lock` is consistent with it
  2. No current/forward-looking doc (CLAUDE.md, PROJECT.md, ROADMAP.md, research/SUMMARY.md, RUNBOOK.md) contains the string "idx-research" or "IDX Research System"
  3. The GitHub repo is reachable at `Vegant12/vinn` and the local `origin` remote points there
  4. `mcp_servers.idx_data`, `mcp_servers.idx_journal`, `.mcp.json`, `launchd/com.idxresearch.dailyengine.plist`, and `IDX_RESEARCH_BLUEPRINT.md` are byte-for-byte unchanged (decisions 1/3/4)
  5. Historical/archived docs under `.planning/milestones/`, `.planning/phases/`, `.planning/quick/` are unchanged
- **Artifacts:** `pyproject.toml`, `uv.lock`, `RUNBOOK.md`, `CLAUDE.md`, `.planning/PROJECT.md`, `.planning/ROADMAP.md`, `.planning/research/SUMMARY.md`
- **Key links:** `uv sync --dry-run` (or `uv lock --check`) succeeds; `git ls-remote origin` succeeds; `git status --short` shows no unexpected files touched beyond the listed ones plus this task's own artifacts
