# AGENTS.md — Atlas Commerce Engineering Constitution (2027)

## 1. Project Identity & Scope
- **System:** Atlas Commerce (multi-branch retail inventory, invoicing, and AI support platform).
- **Stack:** Python 3.12+, PostgreSQL 16 (`pgvector`), FastAPI, and RTL-first Arabic web UI.
- **Rule Budget:** Keep this file under 60 lines. Move deep procedures to `.agents/skills/` and specifications to `docs/`.

## 2. Deterministic Verification Commands
- Run unit & security tests: `python -m pytest -q`
- Lint SQL migrations before commit: `python .agents/skills/db-migration/scripts/check_migration.py <migration.sql>`
- Run deterministic Tier-1 eval checks: `python .agents/skills/eval-runner/scripts/run_eval_check.py --input <cases.json>`
- Never skip, weaken, or delete a failing test to force a green build. Fix the implementation instead.

## 3. Non-Negotiable Engineering Rules
- **Money Representation:** Store all monetary values as integer minor units (`*_minor` columns, e.g., `unit_price_minor`). Never use `float` for currency calculations.
- **Database Safety:** Never edit an already-applied migration. Always use the `db-migration` skill for schema changes.
- **RTL & BiDi Discipline:** Use CSS Logical Properties (`margin-inline-start`, `padding-inline-end`) and isolate LTR tokens in Arabic UI output.
- **Zero Fabrication:** If documentation or data is missing, state explicitly that it is unavailable. Never invent library APIs, policy clauses, or test pass results.
- **Prompt & Eval Discipline:** Change only one variable per prompt version and run the Golden Dataset before shipping.

## 4. External Memory & Progressive Disclosure
- Read `progress.md` at session start and update it before `/compact` or `/clear` (use `context-handoff` skill).
- Read `decisions.md` before changing architecture, schemas, or model routing; record every one-way decision as an `ADR`.
- Log recurring failures in `lessons.md` and promote repeated lessons into concise rules here.
- Load specialized procedures from `.agents/skills/` only when their `description` matches the current task.

## 5. Clarification & Autonomy Protocol
- If requirements are unambiguous and all target files exist, execute directly and verify with tests.
- If a requirement involves an irreversible decision (schema drop, auth change, billing logic) or missing specification, ask up to 3 concise questions with a recommended option before editing code.
