# progress.md — Session Continuity & Handoff State (2027)

> **Handoff Criterion:** A brand-new coding agent in a clean session must be able to read this file and resume the exact next step without any verbal explanation from the operator.

---

## Active Task Snapshot (Illustrative Example — Atlas Commerce)

- **Last Updated:** `2027-03-04`
- **Current Feature / Milestone:** Branch Support Ticket Classifier (`v3` Eval Upgrade)
- **Completion Status:** `65%` (Tier-1 deterministic checks passing; awaiting cross-model judge calibration)
- **Branch / Checkpoint:** `feat/ticket-classifier-evals` (last clean commit: `a1b2c3d`)

### 1. Files Modified & Why
- `prompts/ticket_classifier.md` — Added explicit `"MISSING_POLICY"` escape hatch (`v3`, single-variable edit).
- `.agents/skills/eval-runner/scripts/run_eval_check.py` — Implemented JSON schema, required keys, banned phrase, and length assertions.
- `decisions.md` — Recorded `ADR-002` locking cross-model evaluation policy.

### 2. Decisions Locked in This Session
- Selected `PASS/FAIL` + `1-5` rubric scale instead of `1-10` to eliminate score drift (see `ADR-002`).
- Preserved minor-unit integer pricing format (`*_minor`) across all invoice extraction fixtures.

### 3. Open Issues & Known Risks
- **Issue #1:** Mixed Arabic tickets combining a damaged-shipment complaint and an invoice copy request still show 1 edge-case formatting failure when input exceeds 1,000 characters.
- **Blocked On:** Need 50 human-labeled branch tickets signed off by Operations to verify `> 85%` agreement with the cross-model judge.

### 4. Exact Next Step (Resume Here)
1. Run `python -m pytest irreplaceable-os/context-kit/tests -q` to confirm clean baseline.
2. Add the long mixed-intent ticket case to the Golden Dataset and run `v4` with one isolated change.
3. Log results in the eval tracking table and update `lessons.md` if any regression occurs.

---

## Clean Session Handoff Template (Copy Before `/compact` or `/clear`)

- **Last Updated:** `2027-MM-DD`
- **Current Feature / Milestone:** `Name of active task`
- **Completion Status:** `XX%`
- **Files Modified & Why:**
  - `path/to/file` — `reason`
- **Decisions Locked:**
  - `ADR-XXX` — `summary`
- **Open Issues:**
  - `Exact error message or blocker`
- **Exact Next Step:**
  1. `First concrete command or file edit`
  2. `Verification command to confirm completion`
