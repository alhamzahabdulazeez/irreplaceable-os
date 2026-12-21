# Large-Table Migration Checklist (> 1,000,000 Rows)

Load this reference file only when altering high-volume Atlas Commerce tables (such as `invoices`, `invoice_items`, `stock_movements`, or `support_tickets`).

## Pre-Flight Checks
- [ ] Confirmed current table row count and size via `pg_total_relation_size`.
- [ ] Verified no long-running reporting queries or idle-in-transaction sessions hold locks on the target table.
- [ ] Set `SET lock_timeout = '5s';` and `SET statement_timeout = '30s';` at the top of the migration.

## Safe Execution Rules
- [ ] **No `ADD COLUMN ... NOT NULL` without a constant `DEFAULT`** — use nullable expand -> batched backfill -> `NOT VALID` constraint -> `VALIDATE CONSTRAINT`.
- [ ] **No blocking `CREATE INDEX`** — use `CREATE INDEX CONCURRENTLY` outside an explicit `BEGIN ... COMMIT` block.
- [ ] **No `ALTER COLUMN TYPE`** that forces a full table rewrite (`varchar(50)` -> `varchar(255)` is safe; `int` -> `bigint` requires dual-column expand/contract).
- [ ] **Backfill Throttling:** Process at most 5,000 rows per batch with a short pause between batches to avoid replication lag and autovacuum starvation.
- [ ] **Rollback Plan Tested:** Verified down-migration or dual-read compatibility on a staging snapshot before production rollout.
