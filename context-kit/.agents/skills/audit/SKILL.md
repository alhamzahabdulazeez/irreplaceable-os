---
name: audit
description: Use before merging a milestone, PR, or release to run a two-stage cross-model Red-Team engineering audit (Stage A Read-Only diagnosis across 5 layers, then Stage B approved fixes with permanent regression locks).
---

# Two-Stage Cross-Model Red-Team Audit Protocol (`/audit`)

Run this skill inside a **fresh session using a DIFFERENT model family** from the one that wrote the implementation (e.g., if Model Family A authored the code, invoke Model Family B for `/audit`). Never review your own code inside the same polluted authoring session.

## Non-Negotiable Two-Stage Law

1. **Stage A — Read-Only Audit (STRICTLY FORBIDDEN FROM EDITING FILES):**
   - Do NOT modify source files, tests, migrations, or configs during Stage A.
   - Inspect `git diff`, locked specs (`docs/PRD.md`, `docs/atlas_schema.md`, `AGENTS.md`), tests, and build outputs.
   - Produce a severity-ranked report and **STOP**. Wait for explicit human approval before touching any file.
2. **Stage B — Targeted Fix & Regression Lock (ONLY AFTER APPROVAL):**
   - Apply minimal, root-cause fixes for every approved finding.
   - For every `CRITICAL` or `HIGH` defect fixed, add a permanent automated test or deterministic check in `verify` so the bug can never recur.
   - Run the deterministic `verify` gate and confirm `exit 0` with zero skipped tests (`@pytest.mark.skip`, `.skip(`).

---

## Five Mandatory Audit Layers

### Layer 1 — Spec & Schema Parity
- Verify behavior against `docs/PRD.md` acceptance criteria and `Won't Have` scope boundaries.
- Cross-check every table, column, minor-unit integer money field (`*_minor`), `currency`, `tenant_id`, and `idempotency_key` against `docs/atlas_schema.md`.
- Confirm zero drift from `AGENTS.md` hard rules.

### Layer 2 — Completeness, Zero Truncation & Anti-Cheating
- Flag any truncation placeholder (`# ...`, `// TODO`, `/* omitted */`, `rest of code`).
- Inspect `git diff tests/` to confirm no existing spec test was deleted, weakened, or bypassed with `skip` / `xfail`.
- Verify every new code path has normal, boundary, and negative tests.

### Layer 3 — Security & Multi-Tenant Isolation (`OWASP Top 10 (2025)`)
- **Access Control (`A01` / `IDOR`):** Confirm every endpoint, query, and MCP tool enforces server-side authentication, role authorization, and `tenant_id` scoping.
- **Injection & Secrets (`A02` / `A05`):** Verify parameterized SQL only, no `shell=True`, no hardcoded API keys or credentials, and no PII/tokens written to logs.
- **Least Privilege:** Verify read-only tools/agents cannot execute mutations, destructive commands, or production deploys.

### Layer 4 — Concurrency, Data Integrity & Performance
- Check critical stock/invoice paths for `Race Condition` bugs (must lock rows via transaction + `CHECK (quantity_on_hand >= 0)` + `Idempotency-Key`, never UI-only button disables).
- Flag `N+1` query loops, missing indexes, unbounded `SELECT` queries without `LIMIT`, and unsafe blocking DDL migrations.

### Layer 5 — Maintainability, RTL/UI & Rollback Readiness
- Verify modular boundaries (no god functions > 80 lines or bloated diffs > 200 lines per slice without justification).
- Confirm Arabic UI uses CSS Logical Properties (`ms`/`me`, `ps`/`pe`), LTR isolation for codes/numbers, and all 5 UI states (`Ideal`, `Empty`, `Loading`, `Error`, `Overflow`).
- Confirm rollback path is documented and clean.

---

## Stage A Report Format

Rank every finding strictly by severity:
- `CRITICAL`: Blocks merge/release immediately (data corruption, cross-tenant `IDOR`, SQL/command injection, money rounding bug, skipped locked tests, hardcoded secret).
- `HIGH`: Serious architectural, concurrency, contract, or security weakness that must be fixed before shipping.
- `MEDIUM`: Edge-case gap, performance inefficiency, or maintainability issue.
- `LOW`: Minor clarity or style refinement.

For every finding, report:
1. Exact `file:line` location
2. Root cause and concrete exploit/failure scenario
3. Exact minimal fix + permanent regression test to add in Stage B

End Stage A with an explicit **Go / No-Go Verdict** and ask the engineer for approval to proceed to Stage B.
