#!/usr/bin/env python3
"""Atlas Commerce Read-Only MCP Server (JSON-RPC 2.0 over stdio — 2027 Edition).

Implements a zero-dependency Model Context Protocol (MCP) server querying the
locked Atlas Commerce inventory tables (`branches`, `products`,
`product_variants`, `branch_inventory`) defined in `docs/atlas_schema.md`.

Security guarantees:
- Strict read-only SQLite connection (`mode=ro` + `PRAGMA query_only = ON`)
- Server-bound `tenant_id` (CLI `--tenant-id` or `ATLAS_TENANT_ID` env var) — NEVER accepted from untrusted LLM tool arguments (blocks cross-tenant IDOR under indirect prompt injection)
- Parameterized SQL statements only (blocks SQL injection)
- Soft-deleted rows (`deleted_at IS NOT NULL`) excluded from all responses
- Bounded result limits (1..100) to protect context budgets
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "atlas-inventory-ro", "version": "1.1.0"}

TOOLS_CATALOG: list[dict[str, Any]] = [
    {
        "name": "get_branch_stock",
        "description": (
            "Read-only lookup of current Atlas Commerce inventory for a product SKU "
            "scoped strictly to the server-authenticated tenant (and optional branch_code)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "sku": {"type": "string", "description": "Exact sellable variant SKU."},
                "branch_code": {
                    "type": "string",
                    "description": "Optional branch code filter (e.g., BGD-01).",
                },
            },
            "required": ["sku"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_low_stock_alerts",
        "description": (
            "Read-only list of active Atlas Commerce variants where quantity_on_hand "
            "is at or below reorder_threshold for the server-authenticated tenant."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "branch_code": {
                    "type": "string",
                    "description": "Optional branch code filter.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 20,
                    "description": "Maximum alert rows to return (1..100).",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
    },
]

DEMO_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS branches (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL,
    code        TEXT NOT NULL,
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    deleted_at  TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id          TEXT PRIMARY KEY,
    tenant_id   TEXT NOT NULL,
    sku_prefix  TEXT NOT NULL,
    name        TEXT NOT NULL,
    deleted_at  TEXT
);

CREATE TABLE IF NOT EXISTS product_variants (
    id               TEXT PRIMARY KEY,
    tenant_id        TEXT NOT NULL,
    product_id       TEXT NOT NULL REFERENCES products(id),
    sku              TEXT NOT NULL,
    barcode          TEXT NOT NULL,
    size             TEXT,
    color            TEXT,
    unit_price_minor INTEGER NOT NULL CHECK (unit_price_minor >= 0),
    currency         TEXT NOT NULL DEFAULT 'IQD',
    deleted_at       TEXT
);

CREATE TABLE IF NOT EXISTS branch_inventory (
    tenant_id         TEXT NOT NULL,
    branch_id         TEXT NOT NULL REFERENCES branches(id),
    variant_id        TEXT NOT NULL REFERENCES product_variants(id),
    quantity_on_hand  INTEGER NOT NULL CHECK (quantity_on_hand >= 0),
    reorder_threshold INTEGER NOT NULL DEFAULT 5 CHECK (reorder_threshold >= 0),
    updated_at        TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (tenant_id, branch_id, variant_id)
);
"""


def seed_demo_db(db_path: Path) -> Path:
    """Create and populate a local SQLite demo database matching docs/atlas_schema.md."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(DEMO_SCHEMA_SQL)
        conn.executemany(
            "INSERT OR REPLACE INTO branches (id, tenant_id, code, name, city, deleted_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("br-bgd-01", "tenant-atlas", "BGD-01", "فرع الكرادة الرئيسي", "Baghdad", None),
                ("br-bsr-01", "tenant-atlas", "BSR-01", "فرع العشار", "Basra", None),
                ("br-closed", "tenant-atlas", "OLD-99", "فرع مغلق", "Baghdad", "2027-01-10T00:00:00Z"),
                ("br-other-01", "tenant-rival", "RVL-01", "Rival Flagship", "Erbil", None),
            ],
        )
        conn.executemany(
            "INSERT OR REPLACE INTO products (id, tenant_id, sku_prefix, name, deleted_at) VALUES (?, ?, ?, ?, ?)",
            [
                ("prod-01", "tenant-atlas", "ATL-SHIRT", "قميص قطني كلاسيكي", None),
                ("prod-02", "tenant-atlas", "ATL-SHOE", "حذاء رياضي عملي", None),
                ("prod-other", "tenant-rival", "RVL-WATCH", "Rival Smart Watch", None),
            ],
        )
        conn.executemany(
            """INSERT OR REPLACE INTO product_variants
               (id, tenant_id, product_id, sku, barcode, size, color, unit_price_minor, currency, deleted_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("var-01", "tenant-atlas", "prod-01", "ATL-SHIRT-L-NVY", "628100000101", "L", "Navy", 25_000, "IQD", None),
                ("var-02", "tenant-atlas", "prod-02", "ATL-SHOE-42-BLK", "628100000202", "42", "Black", 65_000, "IQD", None),
                ("var-del", "tenant-atlas", "prod-01", "ATL-SHIRT-OLD", "628100000999", "M", "Gray", 20_000, "IQD", "2027-02-01T00:00:00Z"),
                ("var-other", "tenant-rival", "prod-other", "RVL-WATCH-01", "628999999001", "44mm", "Black", 190_000, "IQD", None),
            ],
        )
        conn.executemany(
            """INSERT OR REPLACE INTO branch_inventory
               (tenant_id, branch_id, variant_id, quantity_on_hand, reorder_threshold)
               VALUES (?, ?, ?, ?, ?)""",
            [
                ("tenant-atlas", "br-bgd-01", "var-01", 18, 5),
                ("tenant-atlas", "br-bsr-01", "var-01", 3, 5),
                ("tenant-atlas", "br-bgd-01", "var-02", 2, 4),
                ("tenant-atlas", "br-bgd-01", "var-del", 50, 5),
                ("tenant-atlas", "br-closed", "var-01", 99, 5),
                ("tenant-rival", "br-other-01", "var-other", 12, 3),
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


def open_readonly_connection(db_path: Path) -> sqlite3.Connection:
    """Open SQLite strictly in read-only URI mode with query_only pragma enforced."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Database file not found: {resolved}")
    uri = f"{resolved.as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    return conn


def _require_non_empty_str(arguments: dict[str, Any], key: str) -> str:
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Parameter '{key}' must be a non-empty string.")
    return value.strip()


def get_branch_stock(
    conn: sqlite3.Connection,
    tenant_id: str,
    sku: str,
    branch_code: str | None = None,
) -> dict[str, Any]:
    """Return active stock rows for a SKU strictly scoped to tenant_id."""
    sql = """
        SELECT
            b.code AS branch_code,
            b.name AS branch_name,
            b.city AS city,
            p.name AS product_name,
            pv.sku AS sku,
            pv.barcode AS barcode,
            pv.unit_price_minor AS unit_price_minor,
            pv.currency AS currency,
            bi.quantity_on_hand AS quantity_on_hand,
            bi.reorder_threshold AS reorder_threshold
        FROM branch_inventory AS bi
        INNER JOIN branches AS b
            ON b.id = bi.branch_id AND b.tenant_id = bi.tenant_id
        INNER JOIN product_variants AS pv
            ON pv.id = bi.variant_id AND pv.tenant_id = bi.tenant_id
        INNER JOIN products AS p
            ON p.id = pv.product_id AND p.tenant_id = pv.tenant_id
        WHERE bi.tenant_id = ?
          AND pv.sku = ?
          AND b.deleted_at IS NULL
          AND pv.deleted_at IS NULL
          AND p.deleted_at IS NULL
    """
    params: list[Any] = [tenant_id, sku]
    if branch_code is not None:
        sql += " AND b.code = ?"
        params.append(branch_code)
    sql += " ORDER BY b.code ASC"

    rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    for row in rows:
        row["low_stock"] = row["quantity_on_hand"] <= row["reorder_threshold"]

    return {
        "tenant_id": tenant_id,
        "sku": sku,
        "branch_code": branch_code,
        "found": len(rows) > 0,
        "total_quantity": sum(row["quantity_on_hand"] for row in rows),
        "branches": rows,
    }


def list_low_stock_alerts(
    conn: sqlite3.Connection,
    tenant_id: str,
    branch_code: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """List active inventory items at or below reorder_threshold for tenant_id."""
    bounded_limit = max(1, min(int(limit), 100))
    sql = """
        SELECT
            b.code AS branch_code,
            b.name AS branch_name,
            p.name AS product_name,
            pv.sku AS sku,
            bi.quantity_on_hand AS quantity_on_hand,
            bi.reorder_threshold AS reorder_threshold
        FROM branch_inventory AS bi
        INNER JOIN branches AS b
            ON b.id = bi.branch_id AND b.tenant_id = bi.tenant_id
        INNER JOIN product_variants AS pv
            ON pv.id = bi.variant_id AND pv.tenant_id = bi.tenant_id
        INNER JOIN products AS p
            ON p.id = pv.product_id AND p.tenant_id = pv.tenant_id
        WHERE bi.tenant_id = ?
          AND bi.quantity_on_hand <= bi.reorder_threshold
          AND b.deleted_at IS NULL
          AND pv.deleted_at IS NULL
          AND p.deleted_at IS NULL
    """
    params: list[Any] = [tenant_id]
    if branch_code is not None:
        sql += " AND b.code = ?"
        params.append(branch_code)
    sql += " ORDER BY bi.quantity_on_hand ASC, b.code ASC LIMIT ?"
    params.append(bounded_limit)

    alerts = [dict(row) for row in conn.execute(sql, params).fetchall()]
    return {
        "tenant_id": tenant_id,
        "branch_code": branch_code,
        "alert_count": len(alerts),
        "alerts": alerts,
    }


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_jsonrpc_request(
    conn: sqlite3.Connection,
    message: dict[str, Any],
    *,
    bound_tenant_id: str,
) -> dict[str, Any] | None:
    """Process a single MCP JSON-RPC 2.0 request bound strictly to server-side `bound_tenant_id`."""
    if not isinstance(bound_tenant_id, str) or not bound_tenant_id.strip():
        raise ValueError("Server must be configured with a non-empty bound_tenant_id.")
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _jsonrpc_error(None, -32600, "Invalid Request: expected JSON-RPC 2.0 object.")

    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_CATALOG}}

    if method == "tools/call":
        if not isinstance(params, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params: expected object.")
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params: arguments must be an object.")
        if "tenant_id" in arguments:
            return _jsonrpc_error(
                req_id,
                -32602,
                "Forbidden parameter 'tenant_id': tenant scope is enforced strictly server-side.",
            )

        try:
            if tool_name == "get_branch_stock":
                sku = _require_non_empty_str(arguments, "sku")
                raw_branch = arguments.get("branch_code")
                branch_code = _require_non_empty_str(arguments, "branch_code") if raw_branch is not None else None
                payload = get_branch_stock(conn, tenant_id=bound_tenant_id, sku=sku, branch_code=branch_code)
            elif tool_name == "list_low_stock_alerts":
                raw_branch = arguments.get("branch_code")
                branch_code = _require_non_empty_str(arguments, "branch_code") if raw_branch is not None else None
                raw_limit = arguments.get("limit", 20)
                if isinstance(raw_limit, bool) or not isinstance(raw_limit, int):
                    raise ValueError("Parameter 'limit' must be an integer.")
                payload = list_low_stock_alerts(conn, tenant_id=bound_tenant_id, branch_code=branch_code, limit=raw_limit)
            else:
                return _jsonrpc_error(req_id, -32601, f"Unknown tool: {tool_name}")
        except ValueError as exc:
            return _jsonrpc_error(req_id, -32602, str(exc))

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                "isError": False,
            },
        }

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


def serve_stdio(db_path: Path, *, bound_tenant_id: str) -> int:
    """Run line-delimited JSON-RPC 2.0 MCP loop on stdin/stdout bound to a single tenant."""
    conn = open_readonly_connection(db_path)
    try:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                response = _jsonrpc_error(None, -32700, f"Parse error: {exc.msg}")
            else:
                response = handle_jsonrpc_request(conn, request, bound_tenant_id=bound_tenant_id)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    finally:
        conn.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Atlas Commerce Read-Only MCP Server (stdio)")
    parser.add_argument(
        "--db",
        type=Path,
        default=Path(__file__).resolve().parent / "atlas_demo.sqlite3",
        help="Path to SQLite database file.",
    )
    parser.add_argument(
        "--tenant-id",
        type=str,
        default=os.environ.get("ATLAS_TENANT_ID", "tenant-atlas"),
        help="Server-bound tenant ID (never overrideable by LLM tool arguments).",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Create and populate the demo database before exiting.",
    )
    args = parser.parse_args(argv)
    if args.seed:
        seed_demo_db(args.db)
        return 0
    return serve_stdio(args.db, bound_tenant_id=args.tenant_id)


if __name__ == "__main__":
    raise SystemExit(main())
