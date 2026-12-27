"""Deterministic verification and security suite for Atlas Commerce Read-Only MCP Server."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

MCP_DIR = Path(__file__).resolve().parent.parent
KIT_ROOT = MCP_DIR.parent
SERVER_SCRIPT = MCP_DIR / "atlas_mcp.py"
AUDIT_SKILL_PATH = KIT_ROOT / "context-kit" / ".agents" / "skills" / "audit" / "SKILL.md"

sys.path.insert(0, str(MCP_DIR))
import atlas_mcp  # noqa: E402


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Path:
    return atlas_mcp.seed_demo_db(tmp_path / "atlas_test.sqlite3")


def test_get_branch_stock_returns_exact_inventory_and_filters_by_branch(seeded_db: Path) -> None:
    """Querying a valid SKU scoped to tenant-atlas must return accurate quantities and minor-unit prices."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        all_branches = atlas_mcp.get_branch_stock(conn, tenant_id="tenant-atlas", sku="ATL-SHIRT-L-NVY")
        assert all_branches["found"] is True
        assert all_branches["total_quantity"] == 21
        assert len(all_branches["branches"]) == 2
        codes = [row["branch_code"] for row in all_branches["branches"]]
        assert codes == ["BGD-01", "BSR-01"]

        basra_only = atlas_mcp.get_branch_stock(
            conn, tenant_id="tenant-atlas", sku="ATL-SHIRT-L-NVY", branch_code="BSR-01"
        )
        assert basra_only["total_quantity"] == 3
        assert basra_only["branches"][0]["low_stock"] is True
        assert basra_only["branches"][0]["unit_price_minor"] == 25_000
        assert basra_only["branches"][0]["currency"] == "IQD"
    finally:
        conn.close()


def test_tenant_isolation_and_soft_delete_exclusion(seeded_db: Path) -> None:
    """Cross-tenant SKUs and soft-deleted variants/branches must never be exposed."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        cross_tenant = atlas_mcp.get_branch_stock(conn, tenant_id="tenant-atlas", sku="RVL-WATCH-01")
        assert cross_tenant["found"] is False
        assert cross_tenant["total_quantity"] == 0
        assert cross_tenant["branches"] == []

        soft_deleted = atlas_mcp.get_branch_stock(conn, tenant_id="tenant-atlas", sku="ATL-SHIRT-OLD")
        assert soft_deleted["found"] is False
        assert soft_deleted["branches"] == []

        closed_branch = atlas_mcp.get_branch_stock(
            conn, tenant_id="tenant-atlas", sku="ATL-SHIRT-L-NVY", branch_code="OLD-99"
        )
        assert closed_branch["found"] is False
    finally:
        conn.close()


def test_low_stock_alerts_and_limit_bounds(seeded_db: Path) -> None:
    """list_low_stock_alerts must return only active items at or below reorder_threshold."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        alerts = atlas_mcp.list_low_stock_alerts(conn, tenant_id="tenant-atlas", limit=10)
        assert alerts["alert_count"] == 2
        skus = [item["sku"] for item in alerts["alerts"]]
        assert skus == ["ATL-SHOE-42-BLK", "ATL-SHIRT-L-NVY"]

        capped = atlas_mcp.list_low_stock_alerts(conn, tenant_id="tenant-atlas", limit=1)
        assert capped["alert_count"] == 1
        assert capped["alerts"][0]["quantity_on_hand"] == 2
    finally:
        conn.close()


def test_sql_injection_payloads_are_neutralized(seeded_db: Path) -> None:
    """Parameterized queries must treat SQL injection attempts as inert string literals."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        for payload in ["' OR '1'='1", "ATL-SHIRT-L-NVY'; DROP TABLE branch_inventory; --"]:
            result = atlas_mcp.get_branch_stock(conn, tenant_id="tenant-atlas", sku=payload)
            assert result["found"] is False
            assert result["branches"] == []

        # Confirm table remains intact after injection attempts
        verify = atlas_mcp.get_branch_stock(conn, tenant_id="tenant-atlas", sku="ATL-SHIRT-L-NVY")
        assert verify["total_quantity"] == 21
    finally:
        conn.close()


def test_connection_enforces_strict_readonly_mode(seeded_db: Path) -> None:
    """Attempting any write statement through the server connection must fail."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("UPDATE branch_inventory SET quantity_on_hand = 0")
    finally:
        conn.close()


def test_jsonrpc_protocol_and_error_handling(seeded_db: Path) -> None:
    """JSON-RPC 2.0 handler must enforce server-bound tenant_id and reject LLM tenant overrides."""
    conn = atlas_mcp.open_readonly_connection(seeded_db)
    try:
        init_res = atlas_mcp.handle_jsonrpc_request(
            conn, {"jsonrpc": "2.0", "id": 1, "method": "initialize"}, bound_tenant_id="tenant-atlas"
        )
        assert init_res is not None
        assert init_res["result"]["serverInfo"]["name"] == "atlas-inventory-ro"
        assert init_res["result"]["protocolVersion"] == "2025-06-18"

        assert atlas_mcp.handle_jsonrpc_request(
            conn, {"jsonrpc": "2.0", "method": "notifications/initialized"}, bound_tenant_id="tenant-atlas"
        ) is None

        list_res = atlas_mcp.handle_jsonrpc_request(
            conn, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, bound_tenant_id="tenant-atlas"
        )
        assert list_res is not None
        tool_names = [tool["name"] for tool in list_res["result"]["tools"]]
        assert tool_names == ["get_branch_stock", "list_low_stock_alerts"]
        for tool in list_res["result"]["tools"]:
            assert "tenant_id" not in tool["inputSchema"]["properties"]

        call_res = atlas_mcp.handle_jsonrpc_request(
            conn,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "get_branch_stock",
                    "arguments": {"sku": "ATL-SHOE-42-BLK"},
                },
            },
            bound_tenant_id="tenant-atlas",
        )
        assert call_res is not None
        payload = json.loads(call_res["result"]["content"][0]["text"])
        assert payload["found"] is True
        assert payload["total_quantity"] == 2

        # Cross-tenant IDOR attempt via LLM-supplied tenant_id MUST be rejected
        injected_tenant = atlas_mcp.handle_jsonrpc_request(
            conn,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "get_branch_stock",
                    "arguments": {"tenant_id": "tenant-rival", "sku": "RVL-WATCH-01"},
                },
            },
            bound_tenant_id="tenant-atlas",
        )
        assert injected_tenant is not None
        assert injected_tenant["error"]["code"] == -32602

        unknown_tool = atlas_mcp.handle_jsonrpc_request(
            conn,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "delete_all_stock", "arguments": {}},
            },
            bound_tenant_id="tenant-atlas",
        )
        assert unknown_tool is not None
        assert unknown_tool["error"]["code"] == -32601
    finally:
        conn.close()


def test_stdio_subprocess_roundtrip(seeded_db: Path) -> None:
    """Running atlas_mcp.py over real stdin/stdout must complete an MCP session bound to --tenant-id."""
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "list_low_stock_alerts",
                "arguments": {"branch_code": "BGD-01"},
            },
        },
    ]
    stdin_payload = "\n".join(json.dumps(m) for m in messages) + "\n"
    proc = subprocess.run(
        [sys.executable, str(SERVER_SCRIPT), "--db", str(seeded_db), "--tenant-id", "tenant-atlas"],
        input=stdin_payload,
        text=True,
        capture_output=True,
        check=True,
    )
    responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert len(responses) == 3
    assert responses[0]["id"] == 1
    assert responses[1]["id"] == 2
    assert responses[2]["id"] == 3
    tool_data = json.loads(responses[2]["result"]["content"][0]["text"])
    assert tool_data["alert_count"] == 1
    assert tool_data["alerts"][0]["sku"] == "ATL-SHOE-42-BLK"


def test_audit_skill_completes_four_file_handoff_package() -> None:
    """irreplaceable-os/context-kit/.agents/skills/audit/SKILL.md must enforce two-stage Red-Team auditing."""
    assert AUDIT_SKILL_PATH.exists(), f"Missing audit skill at {AUDIT_SKILL_PATH}"
    content = AUDIT_SKILL_PATH.read_text(encoding="utf-8")
    match = re.match(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n", content)
    assert match is not None, "Missing YAML frontmatter in audit/SKILL.md"

    metadata = yaml.safe_load(match.group(1))
    assert metadata["name"] == "audit"
    assert "use when" in metadata["description"].lower() or "use before" in metadata["description"].lower()

    for required_token in [
        "Stage A",
        "Read-Only",
        "Stage B",
        "CRITICAL",
        "HIGH",
        "MEDIUM",
        "LOW",
        "docs/atlas_schema.md",
        "OWASP Top 10 (2025)",
        "verify",
    ]:
        assert required_token in content, f"Missing required audit protocol token: {required_token}"
