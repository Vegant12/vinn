---
phase: quick-260903-ejy
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - launchd/com.idxresearch.dailyengine.plist
  - RUNBOOK.md
  - launchd/README.md
autonomous: true
requirements: [OPS-01, OPS-02, GOV-02]
must_haves:
  truths:
    - "The versioned plist template declares an EnvironmentVariables dict whose PATH begins with the __UV_BIN_DIR__ token"
    - "The plist template contains NO machine-specific absolute path -- grep for /Users/ returns nothing"
    - "RUNBOOK.md's Phase 7 install sed substitutes all three tokens, deriving the uv dir from a live shell command, not a hand-typed literal"
    - "The installed ~/Library/LaunchAgents copy carries a real PATH, visible in launchctl print's environment block"
    - "Running .git/hooks/pre-commit under the launchd-equivalent PATH passes the GOV-02 repo-hygiene hook instead of failing with 'Executable uv not found'"
    - ".pre-commit-config.yaml is byte-identical to HEAD -- no hook entry line was touched"
    - "scripts/daily_engine.py contains no --no-verify -- gitleaks still scans every automated commit"
  artifacts:
    - path: "launchd/com.idxresearch.dailyengine.plist"
      provides: "launchd job template with a PATH that can resolve uv"
      contains: "__UV_BIN_DIR__"
    - path: "RUNBOOK.md"
      provides: "Phase 7 install command substituting all three tokens"
      contains: "__UV_BIN_DIR__"
    - path: "launchd/README.md"
      provides: "accurate token list for the install-time substitution convention"
      contains: "__UV_BIN_DIR__"
  key_links:
    - from: "launchd/com.idxresearch.dailyengine.plist EnvironmentVariables"
      to: ".git/hooks/pre-commit -> uv run python -m engine.checks.repo_hygiene"
      via: "launchd process env -> /bin/sh run_daily.sh -> caffeinate -> .venv/bin/python daily_engine.py -> subprocess.run(git commit) with no env= kwarg, so os.environ is inherited whole -> pre-commit -> bare uv"
      pattern: "EnvironmentVariables"
    - from: "RUNBOOK.md Phase 7 install block"
      to: "~/Library/LaunchAgents/com.idxresearch.dailyengine.plist"
      via: "sed token substitution at install time"
      pattern: "__UV_BIN_DIR__"
---

<objective>
`scripts/daily_engine.py`'s automated git commit fails on **every** real launchd fire, silently,
and has done so since the job was installed.

launchd hands a spawned agent a minimal default environment. Confirmed live on this machine from
`launchctl print gui/501/com.idxresearch.dailyengine`:

```
default environment = {
    PATH => /usr/bin:/bin:/usr/sbin:/sbin
}
```

Five of the six local hooks in `.pre-commit-config.yaml` shell out to a **bare** `uv`
(`entry: uv run python -m engine.checks.*`). `uv` lives in `~/.local/bin` (and `/opt/homebrew/bin`),
neither of which is on that PATH. So the hook cannot resolve its interpreter, `git commit` exits 1,
and `daily_engine.py` logs (verbatim, from `~/Library/Logs/idxresearch/daily_engine.err.log`):

```
2026-09-02: failed to persist/push run-log row: Command '['git', 'commit', '-m',
'ops(OPS-02): 2026-09-02 run SKIPPED']' returned non-zero exit status 1.
```

**Both halves of this are already reproduced live (2026-09-03), and the exact commands are
reused verbatim as this plan's verification.**

Baseline failure, under the minimal launchd PATH:

```
GOV-02 repo hygiene (extensions + size).......................................Failed
- hook id: repo-hygiene
- exit code: 1

Executable `uv` not found
```

Same hook, PATH prefixed with `dirname "$(which uv)"`:

```
GOV-02 repo hygiene (extensions + size).......................................Passed
```

Why this matters beyond a red log line: the run-log row and `reports/status.md` heartbeat are
written to disk but never committed or pushed. To OPS-04's watchdog
(`.github/workflows/daily-watchdog.yml`), which only ever sees `origin`, a run that completed
perfectly and a Mac that never woke up are **indistinguishable**. The dead-man's switch has been
firing on healthy runs.

Purpose: fix the root cause at the launchd layer, where the machine-specific value belongs, so the
next scheduled fire commits and pushes on its own.

Output: a `__UV_BIN_DIR__` token plus `EnvironmentVariables` dict in the versioned plist template,
a RUNBOOK install command that derives the value from a live shell command, an updated
`launchd/README.md`, and a live re-reproduction of the original failure now passing.
</objective>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@CLAUDE.md

@launchd/com.idxresearch.dailyengine.plist
@launchd/README.md
@.pre-commit-config.yaml
@scripts/run_daily.sh

RUNBOOK.md — read the **"Phase 7 — unattended scheduling (OPS-01)"** section (find the
`## Phase 7 — unattended scheduling (OPS-01)` heading). Step 3 "Install" holds the `sed` one-liner
this plan edits; step 5 "Uninstall / test" holds the `bootout` / `kickstart` commands Task 3 reuses.
Also read the "Known limits (Phase 7)" table further down — Task 2 adds a row to it.
</context>

<facts_established_during_planning>
Do not re-derive these. Each was verified live on 2026-09-03 during planning.

| Fact | Evidence |
|---|---|
| launchd's default env for this job is `PATH => /usr/bin:/bin:/usr/sbin:/sbin` | `launchctl print gui/501/com.idxresearch.dailyengine` |
| The job's `last exit code = 1`, `runs = 9` | same output |
| `which -a uv` gives `/Users/hovegant/.local/bin/uv` and `/opt/homebrew/bin/uv` | shell |
| `dirname "$(which uv)"` gives `/Users/hovegant/.local/bin` | shell |
| Minimal PATH causes GOV-02 to fail with "Executable uv not found" | `env -i PATH=... bash -c '.git/hooks/pre-commit'` with a file staged |
| uv-dir-prefixed PATH causes GOV-02 to **Pass** | same command, corrected PATH |
| `daily_engine.py`'s git `subprocess.run(...)` calls (near lines 419-428 and 872-892) pass `cwd=repo_root` but **no `env=` kwarg** | grep — so `os.environ` is inherited whole and the plist's PATH does reach the hook |
| `scripts/run_daily.sh` does not scrub or rewrite PATH; it execs `caffeinate` then `.venv/bin/python` by absolute path | file read |
| The repro **needs something staged** — with an empty index every hook reports `(no files to check)Skipped` and the script exits 0, which reads as a false pass | observed |
</facts_established_during_planning>

<tasks>

<task type="auto">
  <name>Task 1: Add the __UV_BIN_DIR__ token and EnvironmentVariables dict to the plist template</name>
  <files>launchd/com.idxresearch.dailyengine.plist, launchd/README.md</files>
  <action>
Edit `launchd/com.idxresearch.dailyengine.plist`:

1. Add an `EnvironmentVariables` dict to the top-level dict. Place it immediately after the
   `ProgramArguments` array and before `StartCalendarInterval`, so it sits next to the thing it
   affects. Exact content:

```
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>__UV_BIN_DIR__:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    </dict>
```

   `__UV_BIN_DIR__` is a THIRD template token, substituted at install time exactly like the two
   that already exist. Do NOT write a real path here — see the threat model, T-Q03.

2. Extend the header comment block. It currently explains the `__REPO_ROOT__` / `__LOG_DIR__`
   substitution convention and the external-volume stdout finding. Add a paragraph in the same
   voice — plain, specific, naming the discovery — covering:

   - `__UV_BIN_DIR__` is the third token and is substituted the same way as the other two.
   - WHY it exists: five local hooks in `.pre-commit-config.yaml` shell out to a **bare** `uv`
     (`entry: uv run python -m engine.checks.*`), and launchd's default environment for this job is
     only `PATH=/usr/bin:/bin:/usr/sbin:/sbin` — which contains neither of the two common uv install
     locations (`~/.local/bin`, `/opt/homebrew/bin`).
   - The consequence when it is missing: `git commit` from `daily_engine.py` exits 1 with
     "Executable uv not found", so the run-log row and `reports/status.md` heartbeat are written to
     disk but never committed or pushed — which OPS-04's remote-only watchdog cannot distinguish
     from the Mac never having woken up.
   - How it was found: a real overnight launchd fire on 2026-09-02 (the fire itself was on time,
     17:15:08 against a 17:15:00 target — the scheduler was fine, only its commit failed),
     root-caused 2026-09-03 and reproduced with
     `env -i PATH="/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" bash -c '.git/hooks/pre-commit'`.
   - Restate the constraint the existing comment already implies: a plist performs no shell or
     environment expansion of its own, so `$HOME`, `~` and `$(...)` do NOT expand inside these
     strings. That is exactly why a token plus install-time `sed` is the mechanism, and why the
     value cannot simply be written as `$HOME/.local/bin`.

3. Then update `launchd/README.md`. Its second paragraph currently says installation means
   "substituting the literal `__REPO_ROOT__` token" — already stale, since `__LOG_DIR__` shipped
   later and was never added here. Correct it to name all three tokens (`__REPO_ROOT__`,
   `__LOG_DIR__`, `__UV_BIN_DIR__`) with a one-line gloss each, and keep the existing pointer to
   RUNBOOK.md as the single home for the actual commands — do not duplicate install commands into
   this README.

Do NOT touch `.pre-commit-config.yaml`. Do NOT add `--no-verify` anywhere. See the threat model.
  </action>
  <verify>
    <automated>cd "$(git rev-parse --show-toplevel)" && plutil -lint launchd/com.idxresearch.dailyengine.plist && grep -q '__UV_BIN_DIR__:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin' launchd/com.idxresearch.dailyengine.plist && grep -q 'EnvironmentVariables' launchd/com.idxresearch.dailyengine.plist && grep -q '__UV_BIN_DIR__' launchd/README.md && grep -q '__LOG_DIR__' launchd/README.md && ! grep -rq '/Users/' launchd/ && git diff --quiet HEAD -- .pre-commit-config.yaml && echo "TASK1 OK"</automated>
  </verify>
  <done>
`plutil -lint` reports OK on the template. The template carries an `EnvironmentVariables` dict with
the exact PATH string above. No file under `launchd/` contains a `/Users/` path. `launchd/README.md`
names all three tokens. `.pre-commit-config.yaml` is unchanged versus HEAD.
  </done>
</task>

<task type="auto">
  <name>Task 2: Update the RUNBOOK Phase 7 install command and record the failure mode</name>
  <files>RUNBOOK.md</files>
  <action>
Two edits inside the `## Phase 7 — unattended scheduling (OPS-01)` section.

**a) Step 3 "Install".** The existing block is:

```
mkdir -p "$HOME/Library/Logs/idxresearch"
sed -e "s|__REPO_ROOT__|$(pwd)|g" -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl print gui/$(id -u)/com.idxresearch.dailyengine | head -20
sudo pmset repeat wakeorpoweron MTWRF 17:10:00
pmset -g sched
```

Add a third `-e` substitution for `__UV_BIN_DIR__`, **derived from a live shell command** in the
same spirit as `$(pwd)` — not hand-typed. Use `dirname "$(which uv)"`. The resulting `sed`
invocation should read:

```
sed -e "s|__REPO_ROOT__|$(pwd)|g" \
    -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
    -e "s|__UV_BIN_DIR__|$(dirname "$(which uv)")|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
```

Keep the surrounding `mkdir`, `launchctl bootstrap`, `launchctl print` and `pmset` lines as they are.

Immediately after the code block, add a short prose note (matching the existing external-volume
note's register) stating:

- The `__UV_BIN_DIR__` substitution exists because the local `.pre-commit-config.yaml` hooks invoke
  a bare `uv`, and launchd's default `PATH` for this agent is only
  `/usr/bin:/bin:/usr/sbin:/sbin` — so without it every automated `git commit` from
  `daily_engine.py` exits 1 with "Executable uv not found", writing the run-log row and status
  heartbeat to disk but never committing or pushing them.
- `which -a uv` on this machine returns both `/Users/hovegant/.local/bin/uv` and
  `/opt/homebrew/bin/uv`; `dirname "$(which uv)"` picks whichever the operator's shell actually
  resolves, so the command stays correct on a machine with a different uv install.
- **Run the `sed` from a shell where `uv` is on PATH.** If `which uv` finds nothing the token
  substitutes to an empty string, producing a leading `:` in PATH (which POSIX reads as "current
  directory") — sanity-check the installed file with
  `grep -A2 EnvironmentVariables ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist`
  before bootstrapping.

**b) The "Known limits (Phase 7)" table.** Add one row, matching the existing four-column shape
(limit / why / what it looks like / what fixes it). Content: launchd gives a spawned agent a minimal
`PATH` that excludes both common uv install directories; the local pre-commit hooks shell out to a
bare `uv`; the symptom is `daily_engine.py` logging
`failed to persist/push run-log row: Command '['git', 'commit', ...]' returned non-zero exit status 1`
in `daily_engine.err.log` while `reports/status.md` and `ledger/run_log.jsonl` show uncommitted
working-tree changes and OPS-04 reports a missing run; fixed by the `__UV_BIN_DIR__` PATH
substitution in the plist (this task), first observed on the 2026-09-02 overnight fire.

Also extend the OPS-04 alert-response row in the "Phase 7 — alert response" table if it reads
naturally to do so: the existing row already distinguishes "did not run at all" from "committed
locally but failed to push". This bug is a **third** case — ran fine, but the commit itself was
rejected by a hook, so nothing is even committed locally. Point the operator at
`tail -50 ~/Library/Logs/idxresearch/daily_engine.err.log` plus `git status --porcelain` (dirty
`reports/status.md` / `ledger/run_log.jsonl` with no matching commit is the tell). Keep this edit
brief — a clause or a short added sentence, not a rewrite of the row.
  </action>
  <verify>
    <automated>cd "$(git rev-parse --show-toplevel)" && grep -q '__UV_BIN_DIR__' RUNBOOK.md && grep -q 'dirname "$(which uv)"' RUNBOOK.md && grep -q 'Executable uv not found\|Executable `uv` not found' RUNBOOK.md && test "$(grep -c '__UV_BIN_DIR__' RUNBOOK.md)" -ge 2 && ! grep -q '/Users/hovegant/.local/bin|__UV_BIN_DIR__' RUNBOOK.md && echo "TASK2 OK"</automated>
  </verify>
  <done>
RUNBOOK.md's Phase 7 install block substitutes all three tokens, with the uv directory derived via
`dirname "$(which uv)"` rather than a literal path. The empty-`which` caveat is documented. The
"Known limits (Phase 7)" table has a row naming this failure mode and its symptom.
  </done>
</task>

<task type="auto">
  <name>Task 3: Reinstall the agent and prove the original failure now passes</name>
  <files>~/Library/LaunchAgents/com.idxresearch.dailyengine.plist (installed copy, outside the repo)</files>
  <action>
Do not stop at plist syntax. Reproduce the ORIGINAL failure mode and show it now passes.

**Step 1 — reinstall using the command Task 2 just wrote.** Use the RUNBOOK's own Phase 7 steps, in
this order (bootout first, since the agent is currently loaded — `launchctl print` showed
`runs = 9`, `last exit code = 1`):

```bash
launchctl bootout gui/$(id -u)/com.idxresearch.dailyengine || true
mkdir -p "$HOME/Library/Logs/idxresearch"
sed -e "s|__REPO_ROOT__|$(pwd)|g" \
    -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
    -e "s|__UV_BIN_DIR__|$(dirname "$(which uv)")|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
launchctl print gui/$(id -u)/com.idxresearch.dailyengine | sed -n '1,40p'
```

Do NOT run `sudo pmset repeat ...` — the wake schedule is already installed and untouched by this
change; re-running it needs sudo and would only re-set what is already correct.

Confirm two things in the `launchctl print` output and quote them into the SUMMARY:
  - the agent is loaded again, and
  - the `environment = { ... }` block now shows a real `PATH` containing the uv directory (before
    this change that block held only `XPC_SERVICE_NAME`, and `default environment` held the bare
    `PATH => /usr/bin:/bin:/usr/sbin:/sbin`).

**Step 2 — re-run the original failing test with the corrected PATH.** The repro needs a staged
file, otherwise every hook reports `(no files to check)Skipped` and exits 0 — a false pass. Stage a
file, run, then restore the index exactly as found:

```bash
UV_BIN_DIR="$(dirname "$(which uv)")"
git add launchd/com.idxresearch.dailyengine.plist
env -i PATH="$UV_BIN_DIR:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" \
  bash -c '.git/hooks/pre-commit' 2>&1 | tee /tmp/precommit-fixed.log
git restore --staged launchd/com.idxresearch.dailyengine.plist
```

The pass condition is specifically the GOV-02 line:

```
GOV-02 repo hygiene (extensions + size).......................................Passed
```

and the **absence** of "Executable `uv` not found" anywhere in the output.

Note on reading the result: `fix end of files` / `trim trailing whitespace` may report `Failed` with
"files were modified by this hook" if the staged file needed normalising. That is a normal
auto-fixing pre-commit hook doing its job, is unrelated to this bug, and does NOT invalidate the
result — judge Step 2 solely on the GOV-02 line and the absence of the uv error. If an auto-fixer
did modify a file, keep the fix (it is a legitimate repo-hygiene correction) and mention it in the
SUMMARY.

**Step 3 — record the before/after in the SUMMARY.** Paste the baseline failure block (from this
plan's objective, reproduced 2026-09-03) and the new passing output side by side. This is the
evidence that the fix is real rather than syntactic.

Optional, only if it is cheap and safe: `launchctl kickstart -p gui/$(id -u)/com.idxresearch.dailyengine`
fires the job immediately. Be aware this executes a full real pipeline run for today's date and
will commit and push if it succeeds. Skip it unless you are confident that is wanted; Steps 1-2
already prove the PATH-resolution fix. If you do skip it, say so plainly in the SUMMARY rather than
implying the end-to-end scheduled path was exercised.
  </action>
  <verify>
    <automated>cd "$(git rev-parse --show-toplevel)" && launchctl print gui/$(id -u)/com.idxresearch.dailyengine > /tmp/lc.txt 2>&1 && grep -q "$(dirname "$(which uv)")" /tmp/lc.txt && UV_BIN_DIR="$(dirname "$(which uv)")" && git add launchd/com.idxresearch.dailyengine.plist && env -i PATH="$UV_BIN_DIR:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" bash -c '.git/hooks/pre-commit' > /tmp/pc.txt 2>&1; git restore --staged launchd/com.idxresearch.dailyengine.plist; grep -q 'GOV-02 repo hygiene .*Passed' /tmp/pc.txt && ! grep -q 'Executable .uv. not found' /tmp/pc.txt && ! grep -q -- '--no-verify' scripts/daily_engine.py && echo "TASK3 OK"</automated>
  </verify>
  <done>
`launchctl print` shows the agent loaded with a PATH containing the uv bin directory. The original
`env -i` reproduction now reports `GOV-02 repo hygiene (extensions + size)...Passed`, with no
"Executable `uv` not found" anywhere in the output. `scripts/daily_engine.py` still contains no
`--no-verify`. The git index is left exactly as it was found. The SUMMARY shows the before and
after output.
  </done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| launchd -> spawned agent process | launchd injects `EnvironmentVariables` into a process that then runs repo code, `git`, and every pre-commit hook with full user privileges |
| Automated `git commit` -> remote `origin` | The only gate preventing a secret reaching a remote is the gitleaks pre-commit hook |
| Repo working tree -> GitHub (private) | CLAUDE.md treats repo privacy as a regulatory control (POJK 6/2026); committed content is the exposure surface |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-Q01 | Elevation of Privilege | plist `EnvironmentVariables` PATH ordering | accept | `__UV_BIN_DIR__` resolves to a user-writable dir (`~/.local/bin`) placed FIRST, so a binary dropped there shadows `/usr/bin` for every scheduled run. Accepted: single-user machine; the job already execs repo-resident `run_daily.sh` with full user privileges, so an attacker who can write `~/.local/bin` can already write the script — this grants no new capability. Ordering must stay uv-dir-first because that is the only way the hooks resolve `uv`. |
| T-Q02 | Information disclosure | plist `EnvironmentVariables` dict | mitigate | `~/Library/LaunchAgents/*.plist` is world-readable. Only `PATH` goes in this dict — **never** DB passwords, GitHub tokens or API keys. Task 1's action specifies exactly one key. Any future secret belongs in Keychain or a mode-0600 env file, not here. |
| T-Q03 | Information disclosure | committed `launchd/*.plist` | mitigate | Hardcoding `/Users/hovegant/...` into a versioned file leaks the operator's account name into a repo whose privacy is a regulatory control. The token + install-time `sed` keeps it out of git; Task 1's verify asserts `! grep -rq '/Users/' launchd/`. |
| T-Q04 | Tampering / Repudiation | automated `git commit` path | mitigate | The rejected alternative — `git commit --no-verify` — would silently disable gitleaks secret scanning on every unattended commit, an unacceptable regression for a private-by-regulation repo. Explicitly out of scope; Task 3's verify asserts `--no-verify` is absent from `scripts/daily_engine.py`. |
| T-Q05 | Tampering | `.pre-commit-config.yaml` | mitigate | The other rejected alternative — replacing bare `uv` with an absolute path in `entry:` — would bake a machine-specific path into a file CI and any other clone also reads, breaking them. Out of scope; Task 1's verify asserts the file is byte-identical to HEAD. |
</threat_model>

<verification>
Run from the repo root after all three tasks:

```bash
# 1. Template is valid, tokenised, and machine-agnostic
plutil -lint launchd/com.idxresearch.dailyengine.plist
grep -rq '/Users/' launchd/ && echo "FAIL: machine path leaked into repo" || echo "OK: no /Users/ under launchd/"

# 2. All three tokens present in template and RUNBOOK
for t in __REPO_ROOT__ __LOG_DIR__ __UV_BIN_DIR__; do
  grep -q "$t" launchd/com.idxresearch.dailyengine.plist && grep -q "$t" RUNBOOK.md \
    && echo "OK: $t" || echo "FAIL: $t"
done

# 3. Nothing that was declared off-limits was touched
git diff --quiet HEAD -- .pre-commit-config.yaml && echo "OK: pre-commit config untouched"
git diff --quiet HEAD -- scripts/daily_engine.py && echo "OK: daily_engine.py untouched"
grep -q -- '--no-verify' scripts/daily_engine.py && echo "FAIL: --no-verify introduced" || echo "OK: hooks still enforced"

# 4. Installed agent carries a working PATH
launchctl print gui/$(id -u)/com.idxresearch.dailyengine | grep -A3 '	environment ='

# 5. THE decisive check -- original failure, now passing
UV_BIN_DIR="$(dirname "$(which uv)")"
git add launchd/com.idxresearch.dailyengine.plist
env -i PATH="$UV_BIN_DIR:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" \
  bash -c '.git/hooks/pre-commit' 2>&1 | grep -E 'GOV-02|uv. not found'
git restore --staged launchd/com.idxresearch.dailyengine.plist
# expect: "GOV-02 repo hygiene (extensions + size)...Passed" and NO "Executable `uv` not found"
```
</verification>

<success_criteria>
- [ ] `plutil -lint` passes on `launchd/com.idxresearch.dailyengine.plist`
- [ ] The template declares `EnvironmentVariables` with PATH `__UV_BIN_DIR__:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`
- [ ] No file under `launchd/` contains a `/Users/` path
- [ ] The plist header comment explains `__UV_BIN_DIR__`, WHY it exists (bare `uv` in local hooks + launchd's minimal PATH), and the 2026-09-02 discovery
- [ ] `launchd/README.md` names all three tokens (it previously named only `__REPO_ROOT__`)
- [ ] RUNBOOK Phase 7 install `sed` substitutes `__UV_BIN_DIR__` via `dirname "$(which uv)"`, not a literal path
- [ ] RUNBOOK "Known limits (Phase 7)" has a row for this failure mode
- [ ] The agent is bootstrapped and `launchctl print` shows a PATH containing the uv bin directory
- [ ] `env -i PATH="<uv dir>:..." bash -c '.git/hooks/pre-commit'` with a staged file reports **GOV-02 ... Passed**
- [ ] "Executable `uv` not found" appears nowhere in that output
- [ ] `.pre-commit-config.yaml` and `scripts/daily_engine.py` are unchanged versus HEAD
- [ ] The git index is left exactly as it was found (nothing left staged)
- [ ] SUMMARY shows the baseline failure and the passing result side by side
</success_criteria>

<notes>
**Out of scope, but flag it in the SUMMARY.** `.planning/phases/11-schedule-data-compute-pipeline/11-04-PLAN.md`
(in flight, no SUMMARY yet) has a drift-check in its Task 2 checkpoint:

```
diff <(sed "s|__REPO_ROOT__|$(pwd)|g; s|__LOG_DIR__|$HOME/Library/Logs/idx-research|g" launchd/com.idxresearch.dailyengine.plist) ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
```

It substitutes only two tokens. After this change it will report the unsubstituted `__UV_BIN_DIR__`
line as a mismatch and tell the operator the installed plist has drifted when it has not. The
instruction that follows it ("reinstall with the RUNBOOK commands") is self-healing, so this is a
false alarm rather than a break — but the 11-04 executor should be told to add the third
substitution to that `diff`. Do not edit 11-04-PLAN.md as part of this quick task.

Also note that plan's `__LOG_DIR__` value is `idx-research` while the RUNBOOK and the live install
both use `idxresearch` (no hyphen). Pre-existing inconsistency, not introduced here.
</notes>

<output>
After completion, create
`.planning/quick/260903-ejy-fix-launchd-path-uv-not-resolvable-in-sc/260903-ejy-SUMMARY.md`
</output>
