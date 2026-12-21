# Product Requirements Document (`docs/PRD.md`) — Atlas Commerce MVP (2027)

> **Status:** Approved Baseline (`v1.0`)
> **Architecture Reference:** `docs/atlas_schema.md` (Locked Schema) | `docs/ui-guidelines.md` (RTL Design System)
> **Rule:** Any request outside `Must Have` requires a written `Change Request` with updated timeline and budget.

---

## 1. Problem Statement (First Principles)

Multi-branch retail operators currently track stock across spreadsheets and chat messages, causing overselling, manual invoice errors, and 3–5 hours/day of repetitive WhatsApp stock-availability inquiries.

- **Target Primary Users:** Branch Cashiers, Branch Managers, Store Owners, and Support Agents.
- **Core Goal:** Enable atomic barcode stock-out and idempotent minor-unit invoicing in under 3 seconds per item, with live branch inventory visibility and auditable stock movements.

---

## 2. MoSCoW Scope Matrix (Strict MVP Lock)

| Priority | Feature | MVP Decision |
| :--- | :--- | :--- |
| **Must Have** | 1. Product & Variant Catalog with unique per-tenant SKU/barcode and `*_minor` integer pricing | Build in MVP |
| **Must Have** | 2. Branch Inventory & immutable `stock_movements` ledger (purchase in, sale out, adjustments) | Build in MVP |
| **Must Have** | 3. Idempotent Invoice Issuance (`Idempotency-Key`, atomic stock deduction, discount floor >= 0) | Build in MVP |
| **Must Have** | 4. Tenant-scoped AuthN/AuthZ (`owner`, `branch_manager`, `cashier`, `support_agent`, `auditor`) | Build in MVP |
| **Should Have** | Inter-branch stock transfers with two-step confirmation; AI ticket triage (`support_tickets`) | Defer to `v1.1` |
| **Could Have** | Dark mode theme, custom Excel export templates, advanced multi-chart executive dashboards | Defer to `v1.2+` |
| **Won't Have** | Native iOS/Android customer app, employee payroll/HR accounting, public e-commerce storefront | **Explicitly Out of Scope** |

---

## 3. Golden User Flow (`Happy Path`) & Riskiest Assumption

- **Happy Path (Barcode Sale):** Cashier logs in -> scans variant barcode -> system displays Arabic name, size, color, unit price (`*_minor` formatted), and live branch stock -> cashier confirms sale -> system deducts stock via `stock_movements` and issues an idempotent invoice.
- **Riskiest Assumption:** Cashiers will consistently scan barcodes during peak store hours only if scan-to-invoice latency stays under 3 seconds on mobile/tablet browsers.
- **48-Hour Validation Test:** Deploy a single-branch barcode scan + stock lookup prototype for 2 business days and measure median checkout time and staff adoption before building reporting modules.

---

## 4. Acceptance Criteria (Testable Specification)

### Story US-01: Barcode Stock-Out & Invoice Issuance
- **As a** branch cashier, **I want to** scan an item barcode and issue an invoice **so that** inventory updates atomically without manual spreadsheets.
- **Acceptance Criteria:**
  1. Scanning a valid barcode returns product name, size, color, `unit_price_minor`, `currency`, and branch `quantity_on_hand`.
  2. Confirming sale creates an `invoices` row + `invoice_items` snapshot + `stock_movements` (`sale_out`, negative delta) inside one database transaction.
  3. Re-submitting the same `Idempotency-Key` returns the original invoice with HTTP `200` and never deducts stock twice.
  4. Attempting to sell when `quantity_on_hand == 0` returns HTTP `409 Conflict` with a clear Arabic error message.
  5. Scanning an unknown barcode returns HTTP `404 Not Found` with a clear Arabic error message.
  6. Accessing an invoice belonging to another `tenant_id` returns HTTP `404` (anti-IDOR protection).

---

## 5. Non-Functional & Security Requirements

- **Security:** Conform to `OWASP Top 10 (2025)` (`A01`–`A10`), parameterized SQL only, `Argon2id` password hashing, `TLS` enforced, zero secrets in Git.
- **RTL & UI States:** Every screen conforms to `docs/ui-guidelines.md` (`60-30-10`, CSS Logical Properties, BiDi isolation, and all 5 UI states: `Ideal`, `Empty`, `Loading`, `Error`, `Overflow`).
- **Verification Gate:** Zero skipped tests; Milestone 0 `verify` script must exit `0` before any milestone closes.
