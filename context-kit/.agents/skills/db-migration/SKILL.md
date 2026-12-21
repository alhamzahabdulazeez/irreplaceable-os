---
name: db-migration
description: Use when creating or modifying PostgreSQL tables, columns, constraints, or indexes in Atlas Commerce. Enforces safe zero-downtime DDL migrations and pre-commit SQL linting.
---

# Safe Database Migration Protocol (Atlas Commerce)

Follow this procedure whenever modifying database schemas in PostgreSQL:

1. **Immutable History:** Never edit an already-applied migration file. Always create a new timestamped or sequentially numbered migration file.
2. **Bound Lock Wait Time:** Start every `ALTER TABLE` migration with `SET lock_timeout = '5s';` so a blocked DDL statement fails fast instead of queuing production traffic.
3. **Safe `NOT NULL` Columns (3-Step Expand/Contract):**
   - Step 1: Add the column as nullable (or with a safe constant `DEFAULT`).
   - Step 2: Backfill existing rows in bounded batches (e.g., 5,000 rows per transaction).
   - Step 3: Add `CHECK (col IS NOT NULL) NOT VALID`, run `VALIDATE CONSTRAINT`, then set `NOT NULL`.
4. **Non-Blocking Indexes:** Always use `CREATE INDEX CONCURRENTLY` on existing production tables so writes remain unblocked.
5. **Large Tables (> 1,000,000 rows):** Read `checklist.md` in this skill folder before writing any DDL.
6. **Mandatory Automated Lint:** Run the bundled checker before committing:
   ```bash
   python .agents/skills/db-migration/scripts/check_migration.py path/to/migration.sql
   ```
   Do not merge or apply any migration that exits non-zero.
