# decisions.md — Architecture Decision Records (ADRs)

> Record every significant technical or architectural decision here so future sessions and new agents never accidentally undo an intentional trade-off.

---

## ADR-001: Standardize Agent Rules on `AGENTS.md` with Progressive Skill Disclosure (Illustrative — 2027)

- **Date:** `2027-02-28`
- **Status:** `Accepted`
- **Context:** A single monolithic 420-line rules file caused context bloat, ignored minor-unit currency constraints, and conflicting assistant instructions across multi-week Atlas Commerce work.
- **Decision:** Keep every `AGENTS.md` file strictly under 60 lines containing only verified commands, high-signal conventions, and pointers. Move specialized workflows (database migrations, session handoff, eval runs) into `.agents/skills/<name>/SKILL.md` with narrow activation descriptions and executable scripts.
- **Consequences:**
  - **Positive:** Stable attention budget, fewer rule violations, and reusable skills across `Antigravity`, `Codex`, `Claude Code`, and `Gemini CLI`.
  - **Trade-off:** Requires discipline to prune obsolete rules monthly and keep skill `description` fields sharp.

---

## ADR-002: Enforce Tier-1 Deterministic Code Graders Before Cross-Model `LLM-as-Judge` (Illustrative — 2027)

- **Date:** `2027-03-04`
- **Status:** `Accepted`
- **Context:** Shipping prompt edits after testing 2–3 manual examples caused silent accuracy regressions on mixed Arabic support tickets and allowed uncalibrated self-grading (`9/10` on hallucinated outputs).
- **Decision:** Every production prompt change must pass:
  1. Tier-1 deterministic `Python` checks (valid JSON, required keys, banned phrases, length bounds).
  2. A Golden Dataset run (minimum 5 diverse cases for prototypes, 50+ for production) changing strictly one variable per version.
  3. Cross-model `LLM-as-Judge` evaluation (`1-5` or `PASS/FAIL`) calibrated against human labels with `> 85%` agreement.
- **Consequences:**
  - **Positive:** Eliminates guesswork, catches regressions immediately, and lowers evaluation cost by filtering structural failures in Python first.
  - **Trade-off:** Adds 15–30 minutes of upfront dataset preparation for each new AI workflow.

---

## ADR Template (Copy for New Decisions)

### ADR-XXX: Short Imperative Decision Title

- **Date:** `2027-MM-DD`
- **Status:** `Proposed | Accepted | Superseded by ADR-YYY`
- **Context:** What architectural problem, constraint, or failure forced this decision?
- **Decision:** What exact choice are we making?
- **Consequences:**
  - **Positive:** Expected benefits.
  - **Trade-off:** Known costs, limits, or future migration effort.
