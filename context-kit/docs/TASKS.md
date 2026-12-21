# Atomic Milestone Execution Plan (`docs/TASKS.md`) — Atlas Commerce MVP

> **Execution Law:** Execute strictly ONE milestone per session using vertical slices (<= 200 lines per slice).
> **Close Condition:** No milestone is complete until the deterministic `verify` gate exits `0` with zero skipped spec tests and a clean `git commit`.

---

## Milestone 0: Deterministic `verify` Gate & Foundation Bootstrap
- [ ] Initialize repository, strict `.gitignore`, environment template (`.env.example`), and `AGENTS.md` (<= 60 lines).
- [ ] Provision local PostgreSQL 16 + `pgvector` via Docker Compose and apply locked schema from `docs/atlas_schema.md`.
- [ ] Create root deterministic `verify` script enforcing: syntax/type checks, anti-cheating check (forbidding `@pytest.mark.skip` / `.skip(` in `tests/`), SQL migration linter, and `pytest`.
- **Verification Gate:** `verify` exits `0` on a clean baseline smoke test. Commit: `chore(m0): bootstrap repo, locked schema, and verify gate`.

## Milestone 1: Tenant-Scoped AuthN, AuthZ & RBAC Matrix
- [ ] Implement `Argon2id` password hashing, session/JWT verification, and role permission matrix (`owner`, `branch_manager`, `cashier`, `support_agent`, `auditor`).
- [ ] Enforce server-side `tenant_id` scoping on every repository query (anti-IDOR).
- [ ] Add locked negative security tests verifying `401`, `403`, and cross-tenant `404` isolation.
- **Verification Gate:** All AuthN/AuthZ tests pass; `verify` exits `0`. Commit: `feat(m1): tenant-scoped authentication and rbac guards`.

## Milestone 2: Vertical Slice — Product Catalog & Barcode Lookup
- [ ] Implement `/inventory` vertical slice: create/list products & variants (`unit_price_minor BIGINT`, `currency CHAR(3)`), and barcode lookup endpoint `GET /api/variants/by-barcode/{barcode}`.
- [ ] Build RTL-first Arabic catalog screen implementing `docs/ui-guidelines.md` (`60-30-10`, Logical Properties, BiDi isolation, and all 5 UI states).
- [ ] Write locked unit and API integration tests for duplicate barcode handling (`409`) and soft-delete partial uniqueness.
- **Verification Gate:** All catalog tests pass; `verify` exits `0`. Commit: `feat(m2): product catalog vertical slice and rtl ui`.

## Milestone 3: Vertical Slice — Immutable Stock Ledger & Atomic Invoicing
- [ ] Implement `calculate_invoice_total_minor()` strictly in integer minor units with discount floor (`>= 0`) and locked boundary tests.
- [ ] Implement `POST /api/invoices` enforcing `Idempotency-Key`, atomic `stock_movements` (`sale_out`) append, `branch_inventory` projection guard (`>= 0`), and `409` on out-of-stock.
- [ ] Build RTL cashier checkout screen disabling submit during `Loading` state and isolating invoice numbers/prices in `dir="ltr"`.
- **Verification Gate:** Duplicate `Idempotency-Key` and concurrent out-of-stock tests pass; `verify` exits `0`. Commit: `feat(m3): ledger-backed inventory and idempotent invoicing`.

## Milestone 4: Staging Deployment, Backup Restore Drill & Pre-Launch Audit
- [ ] Configure VPS reverse proxy (`TLS`), `3-2-1` encrypted backups, and 2-minute rollback runbook.
- [ ] Execute live backup restoration test on staging and verify RPO/RTO metrics.
- [ ] Run independent cross-model `/audit` (Stage A read-only -> Stage B fixes + regression checks).
- **Verification Gate:** `verify` exits `0`; 0 CRITICAL and 0 HIGH audit findings. Commit: `release(v1.0): verified atlas commerce mvp`.
