---
name: context-handoff
description: Use before running /compact or /clear, at the end of a milestone or work session, or whenever switching to a fresh agent session to preserve project state without context rot.
---

# Clean Session Handoff & Guided Compaction Protocol

Execute these steps before compressing context (`/compact`) or resetting a session (`/clear`):

1. **Reach a Natural Checkpoint:** Finish the current atomic subtask and run the verification gate (`pytest` or `npm run verify`). Never hand off mid-edit with broken syntax unless explicitly logging a blocker.
2. **Update `progress.md`:** Record all five mandatory fields:
   - Current task and exact completion percentage.
   - Modified files and the specific reason for each edit.
   - Architectural or scope decisions made during the session.
   - Open issues, failing test output, or blockers (verbatim, never summarized away).
   - The exact first command or file edit for the next session.
3. **Update `decisions.md` (`ADR`):** If a one-way architectural choice was made (schema, model routing, security boundary), append a numbered `ADR` entry with Context, Decision, and Consequences.
4. **Update `lessons.md`:** If a model hallucination, tool failure, or recurring mistake occurred, log the root cause and permanent prevention rule.
5. **Run Guided Compaction or Fresh Start:**
   - When using `/compact`, explicitly instruct what to keep: *"Preserve modified file paths, open error traces, active ADR IDs, and the next step from `progress.md`."*
   - Validate the **Cold-Start Test:** a brand-new agent reading only `AGENTS.md`, `progress.md`, and `decisions.md` must be able to resume immediately without extra verbal explanation.
