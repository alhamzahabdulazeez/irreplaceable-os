"""Deterministic zero-downtime SQL migration linter for Atlas Commerce."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ADD_NOT_NULL_RE = re.compile(
    r"ADD\s+COLUMN\b[^;]*\bNOT\s+NULL\b",
    re.IGNORECASE | re.DOTALL,
)
HAS_DEFAULT_RE = re.compile(r"\bDEFAULT\b", re.IGNORECASE)
CREATE_INDEX_RE = re.compile(
    r"CREATE\s+(?:UNIQUE\s+)?INDEX\b(?![\s\n]+CONCURRENTLY\b)",
    re.IGNORECASE,
)
DESTRUCTIVE_RE = re.compile(r"\b(DROP\s+TABLE|TRUNCATE)\b", re.IGNORECASE)
ALTER_TABLE_RE = re.compile(r"\bALTER\s+TABLE\b", re.IGNORECASE)
LOCK_TIMEOUT_RE = re.compile(r"\bSET\s+(?:LOCAL\s+)?lock_timeout\s*=", re.IGNORECASE)


def _strip_sql_comments(sql_text: str) -> str:
    """Remove standard SQL line and block comments for structural checks."""
    without_block = re.sub(r"/\*[\s\S]*?\*/", " ", sql_text)
    return re.sub(r"--[^\n]*", " ", without_block)


def inspect_migration_sql(sql_text: str) -> list[str]:
    """Return a list of zero-downtime safety violations found in a SQL migration."""
    violations: list[str] = []
    cleaned = _strip_sql_comments(sql_text)

    if ALTER_TABLE_RE.search(cleaned) and not LOCK_TIMEOUT_RE.search(cleaned):
        violations.append(
            "MISSING_LOCK_TIMEOUT: ALTER TABLE requires `SET lock_timeout = '5s';` to prevent traffic pile-ups."
        )

    for match in ADD_NOT_NULL_RE.finditer(cleaned):
        clause = match.group(0)
        if not HAS_DEFAULT_RE.search(clause):
            violations.append(
                "UNSAFE_NOT_NULL: ADD COLUMN ... NOT NULL without DEFAULT breaks zero-downtime rollout. "
                "Use nullable -> backfill -> NOT VALID constraint."
            )

    if CREATE_INDEX_RE.search(cleaned):
        violations.append(
            "BLOCKING_INDEX: Use `CREATE INDEX CONCURRENTLY` to avoid locking production writes."
        )

    if DESTRUCTIVE_RE.search(cleaned) and "SAFE_DESTRUCTIVE_APPROVED" not in sql_text:
        violations.append(
            "UNAPPROVED_DESTRUCTIVE_DDL: DROP TABLE / TRUNCATE requires explicit `-- SAFE_DESTRUCTIVE_APPROVED` marker."
        )

    return violations


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for linting a SQL migration file."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage: python check_migration.py <path/to/migration.sql>", file=sys.stderr)
        return 2

    sql_path = Path(args[0])
    if not sql_path.is_file():
        print(f"ERROR: Migration file not found: {sql_path}", file=sys.stderr)
        return 2

    sql_text = sql_path.read_text(encoding="utf-8")
    violations = inspect_migration_sql(sql_text)
    if violations:
        print(f"FAILED: {len(violations)} migration safety violation(s) in {sql_path.name}:")
        for item in violations:
            print(f"  - {item}")
        return 1

    print(f"OK: Migration safety checks passed ({sql_path.name}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
