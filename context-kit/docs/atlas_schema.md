# Atlas Commerce — Locked Production Database Schema (`docs/atlas_schema.md`)

> **Status:** LOCKED in Chapter 12 (2027 Commercial Edition — Single Source of Truth)
> **Engine:** PostgreSQL 16+ (with `pgcrypto` and `pgvector` extensions for Chapter 19 hybrid RAG)
> **Reused Verbatim In:** Chapters 12, 14, 15, 17, 18, 19, 22, 23, and 24; Companion Repo (`irreplaceable-os/` & `beyond-vibe-kit/`)

---

## 1. Non-Negotiable Schema Laws (Zero-Drift Contract)

1. **Minor-Unit Integer Money:** Every monetary column uses `BIGINT` suffixed with `_minor` (`unit_price_minor`, `subtotal_minor`, `tax_minor`, `discount_minor`, `total_minor`) paired with an explicit `ISO 4217` `currency CHAR(3)` column (e.g., `'IQD'`, `'USD'`, `'SAR'`). `FLOAT`, `REAL`, and `DOUBLE PRECISION` are strictly forbidden for financial fields.
2. **UTC-Only Timestamps:** Every timestamp column uses `TIMESTAMPTZ` stored in `UTC` (`DEFAULT NOW()`). Timezone conversion happens strictly in the presentation layer.
3. **Immutable Inventory Ledger:** Stock balances are never blindly overwritten without an audit trail. Every stock change appends an immutable row to `stock_movements`; `branch_inventory.quantity_on_hand` acts as a transactionally synchronized materialized projection guarded by `CHECK (quantity_on_hand >= 0)`.
4. **Soft Delete with Partial Unique Indexes:** Business entities use `deleted_at TIMESTAMPTZ` (never `DELETE FROM` for operational records). Unique constraints apply only to active rows (`WHERE deleted_at IS NULL`).
5. **Strict Multi-Tenancy (`tenant_id`):** Every tenant-owned table carries `tenant_id UUID NOT NULL REFERENCES tenants(id)`, enforces composite `(tenant_id, id)` foreign keys across child tables (preventing cross-tenant joins at the DB engine layer), and enables PostgreSQL Row-Level Security (`RLS`).
6. **Mandatory Audit Columns:** Every mutable business table includes `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`, and `created_by UUID` (except root `tenants` and the materialized `branch_inventory` projection, whose full actor history lives in `stock_movements`).
7. **Financial Idempotency:** Invoice creation enforces `UNIQUE (tenant_id, idempotency_key)` so network retries never double-bill a customer or double-deduct stock.

---

## 2. Locked PostgreSQL 16 DDL (`atlas_schema.sql`)

```sql
-- Atlas Commerce Production Schema v1.0 (Locked — 2027 Edition)
-- PostgreSQL 16+

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Tenants (Multi-Branch Retail Organizations)
CREATE TABLE tenants (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug            VARCHAR(64) NOT NULL,
    legal_name      VARCHAR(160) NOT NULL,
    default_currency CHAR(3) NOT NULL DEFAULT 'IQD',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    CONSTRAINT chk_tenants_currency CHECK (default_currency ~ '^[A-Z]{3}$')
);

CREATE UNIQUE INDEX uq_tenants_slug_active
    ON tenants (slug) WHERE deleted_at IS NULL;

-- 2. Branches (Physical Stores / Warehouses)
CREATE TABLE branches (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id),
    code            VARCHAR(32) NOT NULL,
    name            VARCHAR(120) NOT NULL,
    city            VARCHAR(80) NOT NULL,
    timezone        VARCHAR(64) NOT NULL DEFAULT 'Asia/Baghdad',
    created_by      UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    UNIQUE (tenant_id, id)
);

CREATE UNIQUE INDEX uq_branches_tenant_code_active
    ON branches (tenant_id, code) WHERE deleted_at IS NULL;
CREATE INDEX idx_branches_tenant_id ON branches (tenant_id);

-- 3. Users (Staff & Branch Operators)
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id),
    branch_id       UUID,
    email           VARCHAR(255) NOT NULL,
    full_name       VARCHAR(140) NOT NULL,
    password_hash   TEXT NOT NULL,
    role            VARCHAR(32) NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, branch_id) REFERENCES branches (tenant_id, id),
    CONSTRAINT chk_users_role CHECK (role IN ('owner', 'branch_manager', 'cashier', 'support_agent', 'auditor'))
);

CREATE UNIQUE INDEX uq_users_tenant_email_active
    ON users (tenant_id, LOWER(email)) WHERE deleted_at IS NULL;
CREATE INDEX idx_users_tenant_branch ON users (tenant_id, branch_id);

-- 4. Categories
CREATE TABLE categories (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id),
    name            VARCHAR(120) NOT NULL,
    parent_id       UUID,
    created_by      UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, parent_id) REFERENCES categories (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id)
);

CREATE UNIQUE INDEX uq_categories_tenant_name_active
    ON categories (tenant_id, LOWER(name)) WHERE deleted_at IS NULL;
CREATE INDEX idx_categories_tenant_parent ON categories (tenant_id, parent_id);

-- 5. Products (Catalog Master)
CREATE TABLE products (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id),
    category_id     UUID NOT NULL,
    sku_prefix      VARCHAR(40) NOT NULL,
    name            VARCHAR(180) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    created_by      UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, category_id) REFERENCES categories (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id)
);

CREATE UNIQUE INDEX uq_products_tenant_sku_prefix_active
    ON products (tenant_id, sku_prefix) WHERE deleted_at IS NULL;
CREATE INDEX idx_products_tenant_category ON products (tenant_id, category_id);

-- 6. Product Variants (Sellable SKU + Barcode + Minor-Unit Price)
CREATE TABLE product_variants (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    product_id        UUID NOT NULL,
    sku               VARCHAR(64) NOT NULL,
    barcode           VARCHAR(64) NOT NULL,
    size              VARCHAR(32),
    color             VARCHAR(48),
    unit_price_minor  BIGINT NOT NULL,
    currency          CHAR(3) NOT NULL DEFAULT 'IQD',
    created_by        UUID,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at        TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, product_id) REFERENCES products (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id),
    CONSTRAINT chk_variants_price_non_negative CHECK (unit_price_minor >= 0),
    CONSTRAINT chk_variants_currency CHECK (currency ~ '^[A-Z]{3}$')
);

CREATE UNIQUE INDEX uq_variants_tenant_sku_active
    ON product_variants (tenant_id, sku) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX uq_variants_tenant_barcode_active
    ON product_variants (tenant_id, barcode) WHERE deleted_at IS NULL;
CREATE INDEX idx_variants_tenant_product ON product_variants (tenant_id, product_id);

-- 7. Branch Inventory (Current Stock Projection per Branch & Variant)
CREATE TABLE branch_inventory (
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    branch_id         UUID NOT NULL,
    variant_id        UUID NOT NULL,
    quantity_on_hand  INTEGER NOT NULL DEFAULT 0,
    reorder_threshold INTEGER NOT NULL DEFAULT 5,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, branch_id, variant_id),
    FOREIGN KEY (tenant_id, branch_id) REFERENCES branches (tenant_id, id),
    FOREIGN KEY (tenant_id, variant_id) REFERENCES product_variants (tenant_id, id),
    CONSTRAINT chk_branch_inventory_qty CHECK (quantity_on_hand >= 0),
    CONSTRAINT chk_branch_inventory_reorder CHECK (reorder_threshold >= 0)
);

CREATE INDEX idx_branch_inventory_low_stock
    ON branch_inventory (tenant_id, branch_id)
    WHERE quantity_on_hand <= reorder_threshold;

-- 8. Stock Movements (Append-Only Inventory Ledger — Never Updated or Deleted)
CREATE TABLE stock_movements (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    branch_id         UUID NOT NULL,
    variant_id        UUID NOT NULL,
    movement_type     VARCHAR(24) NOT NULL,
    quantity_delta    INTEGER NOT NULL,
    reference_type    VARCHAR(32) NOT NULL,
    reference_id      UUID,
    note              VARCHAR(280) NOT NULL DEFAULT '',
    created_by        UUID NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (tenant_id, branch_id) REFERENCES branches (tenant_id, id),
    FOREIGN KEY (tenant_id, variant_id) REFERENCES product_variants (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id),
    CONSTRAINT chk_movement_type CHECK (
        movement_type IN ('purchase_in', 'sale_out', 'transfer_in', 'transfer_out', 'return_in', 'adjustment')
    ),
    CONSTRAINT chk_movement_delta_sign CHECK (
        (movement_type IN ('purchase_in', 'transfer_in', 'return_in') AND quantity_delta > 0)
        OR (movement_type IN ('sale_out', 'transfer_out') AND quantity_delta < 0)
        OR (movement_type = 'adjustment' AND quantity_delta <> 0)
    )
);

CREATE INDEX idx_stock_movements_branch_variant_time
    ON stock_movements (tenant_id, branch_id, variant_id, created_at DESC);

-- 9. Customers
CREATE TABLE customers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       UUID NOT NULL REFERENCES tenants(id),
    full_name       VARCHAR(140) NOT NULL,
    phone_e164      VARCHAR(24) NOT NULL,
    email           VARCHAR(255),
    created_by      UUID,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id)
);

CREATE UNIQUE INDEX uq_customers_tenant_phone_active
    ON customers (tenant_id, phone_e164) WHERE deleted_at IS NULL;
CREATE INDEX idx_customers_tenant_id ON customers (tenant_id);

-- 10. Invoices (Idempotent Financial Header)
CREATE TABLE invoices (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    branch_id         UUID NOT NULL,
    customer_id       UUID,
    invoice_number    VARCHAR(48) NOT NULL,
    idempotency_key   VARCHAR(128) NOT NULL,
    status            VARCHAR(24) NOT NULL DEFAULT 'issued',
    currency          CHAR(3) NOT NULL DEFAULT 'IQD',
    subtotal_minor    BIGINT NOT NULL,
    discount_minor    BIGINT NOT NULL DEFAULT 0,
    tax_minor         BIGINT NOT NULL DEFAULT 0,
    total_minor       BIGINT NOT NULL,
    issued_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by        UUID NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at        TIMESTAMPTZ,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, branch_id) REFERENCES branches (tenant_id, id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id),
    CONSTRAINT chk_invoices_status CHECK (status IN ('draft', 'issued', 'paid', 'voided', 'refunded')),
    CONSTRAINT chk_invoices_currency CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT chk_invoices_amounts CHECK (
        subtotal_minor >= 0
        AND discount_minor >= 0
        AND discount_minor <= subtotal_minor
        AND tax_minor >= 0
        AND total_minor >= 0
        AND total_minor = subtotal_minor - discount_minor + tax_minor
    )
);

CREATE UNIQUE INDEX uq_invoices_tenant_number_active
    ON invoices (tenant_id, invoice_number) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX uq_invoices_tenant_idempotency
    ON invoices (tenant_id, idempotency_key);
CREATE INDEX idx_invoices_tenant_branch_issued
    ON invoices (tenant_id, branch_id, issued_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_invoices_tenant_customer
    ON invoices (tenant_id, customer_id)
    WHERE deleted_at IS NULL;

-- 11. Invoice Items (Snapshots Price at Sale Time; domain layer verifies variant currency == invoice currency)
CREATE TABLE invoice_items (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    invoice_id        UUID NOT NULL,
    variant_id        UUID NOT NULL,
    quantity          INTEGER NOT NULL,
    unit_price_minor  BIGINT NOT NULL,
    line_total_minor  BIGINT NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (tenant_id, invoice_id) REFERENCES invoices (tenant_id, id),
    FOREIGN KEY (tenant_id, variant_id) REFERENCES product_variants (tenant_id, id),
    CONSTRAINT chk_invoice_items_qty CHECK (quantity > 0),
    CONSTRAINT chk_invoice_items_prices CHECK (
        unit_price_minor >= 0
        AND line_total_minor = quantity * unit_price_minor
    )
);

CREATE INDEX idx_invoice_items_tenant_invoice
    ON invoice_items (tenant_id, invoice_id);
CREATE INDEX idx_invoice_items_variant
    ON invoice_items (tenant_id, variant_id);

-- 12. Support Tickets (AI Triage & Human Escalation — Ch. 8, 15, 22, 23)
CREATE TABLE support_tickets (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    branch_id         UUID,
    customer_id       UUID,
    invoice_id        UUID,
    channel           VARCHAR(24) NOT NULL,
    category          VARCHAR(48) NOT NULL DEFAULT 'unclassified',
    priority          VARCHAR(16) NOT NULL DEFAULT 'normal',
    status            VARCHAR(24) NOT NULL DEFAULT 'open',
    raw_message       TEXT NOT NULL,
    ai_summary        TEXT,
    ai_confidence     VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    assigned_to       UUID,
    created_by        UUID,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at        TIMESTAMPTZ,
    FOREIGN KEY (tenant_id, branch_id) REFERENCES branches (tenant_id, id),
    FOREIGN KEY (tenant_id, customer_id) REFERENCES customers (tenant_id, id),
    FOREIGN KEY (tenant_id, invoice_id) REFERENCES invoices (tenant_id, id),
    FOREIGN KEY (tenant_id, assigned_to) REFERENCES users (tenant_id, id),
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id),
    CONSTRAINT chk_tickets_channel CHECK (channel IN ('whatsapp', 'web', 'phone', 'in_store')),
    CONSTRAINT chk_tickets_priority CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    CONSTRAINT chk_tickets_status CHECK (status IN ('open', 'triage', 'awaiting_customer', 'resolved', 'escalated')),
    CONSTRAINT chk_tickets_confidence CHECK (ai_confidence IN ('PENDING', 'VERIFIED', 'UNKNOWN', 'ESCALATED'))
);

CREATE INDEX idx_support_tickets_tenant_status
    ON support_tickets (tenant_id, status, created_at DESC)
    WHERE deleted_at IS NULL;
CREATE INDEX idx_support_tickets_tenant_invoice
    ON support_tickets (tenant_id, invoice_id)
    WHERE deleted_at IS NULL;

-- 13. Knowledge Chunks (Hybrid Arabic RAG: pgvector + PostgreSQL FTS tsvector, or pg_search for true BM25 — Ch. 19)
CREATE TABLE knowledge_chunks (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id         UUID NOT NULL REFERENCES tenants(id),
    doc_slug          VARCHAR(128) NOT NULL,
    section_title     VARCHAR(200) NOT NULL,
    content_raw       TEXT NOT NULL,
    content_norm      TEXT NOT NULL,
    embedding         VECTOR(1536),
    tsv_arabic        TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content_norm)) STORED,
    metadata          JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by        UUID,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at        TIMESTAMPTZ,
    FOREIGN KEY (tenant_id, created_by) REFERENCES users (tenant_id, id)
);

CREATE INDEX idx_knowledge_chunks_tenant_doc
    ON knowledge_chunks (tenant_id, doc_slug) WHERE deleted_at IS NULL;
CREATE INDEX idx_knowledge_chunks_tsv
    ON knowledge_chunks USING GIN (tsv_arabic);
CREATE INDEX idx_knowledge_chunks_embedding_hnsw
    ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    WHERE deleted_at IS NULL AND embedding IS NOT NULL;

-- Reference Row-Level Security (RLS) policy pattern applied per tenant-owned table:
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices FORCE ROW LEVEL SECURITY;
CREATE POLICY p_invoices_tenant_isolation ON invoices
    USING (tenant_id = current_setting('app.current_tenant_id', true)::uuid);
```

---

## 3. Cross-Chapter Usage Map

| Chapter | Exact Atlas Tables & Columns Consumed |
| :--- | :--- |
| **Ch. 12** | Locks all 13 tables, constraints, minor-unit money (`*_minor`), `stock_movements` ledger, `idempotency_key`, and `tenant_id` isolation. |
| **Ch. 14** | Used in `docs/PRD.md`, `docs/TASKS.md`, vertical slices, and the Brownfield Rescue checklist. |
| **Ch. 15** | Read-only MCP server (`atlas_mcp.py`) queries `branches`, `products`, `product_variants`, and `branch_inventory` with `tenant_id` scoping. |
| **Ch. 17** | Hardened Python coding agent inspects schema migrations and runs tests against Atlas fixtures. |
| **Ch. 18** | Scale estimation, `N+1` query elimination on `invoices` + `invoice_items`, and `EXPLAIN ANALYZE` on `idx_invoices_tenant_branch_issued`. |
| **Ch. 19** | Hybrid Arabic RAG (`normalize_arabic()` + `pgvector` + `tsv_arabic` + `RRF`) on `knowledge_chunks`. |
| **Ch. 22–24** | Evals CI gate on `support_tickets`, Dual-LLM / PII redaction on `customers.phone_e164` and `support_tickets.raw_message`, and Cascade Routing cost controls. |
