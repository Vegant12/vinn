---
phase: 24
slug: ta-tier-4-setup-synthesis
status: approved
nyquist_compliant: true
wave_0_complete: true
created: 2026-10-11
---

# Phase 24 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest + syrupy snapshots (existing) |
| **Config file** | existing repo pytest config |
| **Quick run command** | `uv run pytest engine/tests/test_ta_setups.py engine/tests/test_ta_scenarios.py engine/tests/test_ta_synth_zones.py engine/tests/test_ta_synth_vocab.py engine/tests/test_ta_synth_policy_parity.py -x` |
| **Full suite command** | `uv run pytest engine/tests -q -k "ta_"` then `uv run pytest` |
| **Estimated runtime** | ~60 seconds |

---

## Sampling Rate

- **After every task commit:** Run the quick run command
- **After every plan wave:** Run `uv run pytest engine/tests -q -k "ta_"`
- **Before `/gsd-verify-work`:** Full suite + `ruff` + `mypy engine/` green
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Requirement | Behavior | Test Type | Automated Command | File Exists | Status |
|-------------|----------|-----------|-------------------|-------------|--------|
| TA-19 | 10 setups fire/reject on synthetic fixtures; EvidenceRefs resolve; policy rules == registry; code markers | unit + parity | `uv run pytest engine/tests/test_ta_setups.py engine/tests/test_ta_synth_policy_parity.py` | ✅ | ✅ green |
| TA-19 | Walk-forward no repainting | golden | `uv run pytest engine/tests/test_ta_synth_walk_forward.py` | ✅ | ✅ green |
| TA-20 | Always 3 scenarios; template-only text; banned vocab scan | unit | `uv run pytest engine/tests/test_ta_scenarios.py engine/tests/test_ta_synth_vocab.py` | ✅ | ✅ green |
| TA-21 | Zones low<high, reuse Tier 1 bounds, no single price, no sizing/order tokens | unit | `uv run pytest engine/tests/test_ta_synth_zones.py` | ✅ | ✅ green |
| TA-22 | No composite field/token; 8 components; policy Decisions records non-shipment | unit | `uv run pytest engine/tests/test_ta_synth_vocab.py -k composite` | ✅ | ✅ green |
| Carry | TA_ENGINE_VER 1.5.0 + snapshots; CFL-01 scanners green | snapshot | `uv run pytest engine/tests/test_ta_engine_ver.py engine/tests/test_ta_confirmation_vocab.py` | ✅ (update) | ✅ green |

*Status: ✅ green · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `engine/tests/test_ta_setups.py`, `test_ta_scenarios.py`, `test_ta_synth_zones.py`, `test_ta_synth_vocab.py`, `test_ta_synth_policy_parity.py`, `test_ta_synth_walk_forward.py`
- [x] Synthetic fixtures per setup (extend `engine/tests/ta_fixtures.py` conventions)
- [x] `policy/ta-setups.md` skeleton (parity tests read it)

---

## Manual-Only Verifications

All phase behaviors have automated verification. Operator sign-off on taxonomy thresholds (research A2, A3, A6) is a decision gate, not a test.

---

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-10-11
