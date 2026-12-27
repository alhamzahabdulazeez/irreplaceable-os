"""Deterministic verification suite for Milestone 4 (Atlas Schema, Handoff Docs & Locked TDD)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest

KIT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = KIT_DIR / "docs"
ATLAS_SCHEMA_PATH = DOCS_DIR / "atlas_schema.md"

BANNED_PATTERNS = [
    r"\[إضافة جديدة\]",
    r"أعد خصيصاً لـ",
    r"الحمزة عبد العزيز",
    r"\b03-30-10\b",
    r"#\s*\.\.\.",
    r"//\s*TODO\b",
    r"/\*\s*omitted\s*\*/",
    r"rest of code",
]

REQUIRED_ATLAS_TABLES = [
    "tenants",
    "branches",
    "users",
    "categories",
    "products",
    "product_variants",
    "branch_inventory",
    "stock_movements",
    "customers",
    "invoices",
    "invoice_items",
    "support_tickets",
    "knowledge_chunks",
]


@dataclass(frozen=True)
class InvoiceLine:
    quantity: int
    unit_price_minor: int


def calculate_invoice_total_minor(
    lines: list[InvoiceLine],
    discount_minor: int = 0,
    discount_bps: int = 0,
    tax_bps: int = 0,
) -> dict[str, int]:
    """Reference implementation from Chapter 13: strict integer minor-unit invoice totals.

    Uses explicit half-up integer rounding `(x + 5_000) // 10_000` for basis-point rates
    (both percentage discount and tax) to avoid systematic floor-truncation under-collection.
    """
    if not lines:
        raise ValueError("Invoice must contain at least one line item.")
    for name, val in (("discount_minor", discount_minor), ("discount_bps", discount_bps), ("tax_bps", tax_bps)):
        if isinstance(val, bool) or not isinstance(val, int):
            raise TypeError(f"{name} must be an integer, got {type(val).__name__}")
    if discount_minor < 0 or not (0 <= discount_bps <= 10_000) or not (0 <= tax_bps <= 10_000):
        raise ValueError("Discount must be non-negative and basis points must be in 0..10_000.")

    subtotal = 0
    for line in lines:
        if line is None:
            raise TypeError("InvoiceLine entry must not be None.")
        if (
            isinstance(line.quantity, bool)
            or not isinstance(line.quantity, int)
            or isinstance(line.unit_price_minor, bool)
            or not isinstance(line.unit_price_minor, int)
        ):
            raise TypeError("Quantity and unit_price_minor must be strict integers (no floats, None, or bool).")
        if line.quantity <= 0 or line.unit_price_minor < 0:
            raise ValueError("Quantity must be positive and price non-negative.")
        subtotal += line.quantity * line.unit_price_minor

    pct_discount = (subtotal * discount_bps + 5_000) // 10_000
    applied_discount = min(discount_minor + pct_discount, subtotal)
    taxable = subtotal - applied_discount
    tax = (taxable * tax_bps + 5_000) // 10_000
    total = taxable + tax
    return {
        "subtotal_minor": subtotal,
        "discount_minor": applied_discount,
        "tax_minor": tax,
        "total_minor": total,
    }


def _extract_sql_blocks(markdown_text: str) -> str:
    blocks = re.findall(r"```sql\s*\r?\n([\s\S]*?)```", markdown_text)
    return "\n\n".join(blocks)


def test_locked_atlas_schema_enforces_all_production_invariants() -> None:
    """docs/atlas_schema.md must lock all 13 tables with minor-unit money, UTC, soft delete, and idempotency."""
    assert ATLAS_SCHEMA_PATH.exists(), "Missing locked docs/atlas_schema.md"
    content = ATLAS_SCHEMA_PATH.read_text(encoding="utf-8")
    sql = _extract_sql_blocks(content)
    assert len(sql.strip()) > 1000, "SQL DDL block in docs/atlas_schema.md is unexpectedly short"

    for table in REQUIRED_ATLAS_TABLES:
        assert re.search(rf"CREATE TABLE\s+{re.escape(table)}\s*\(", sql), (
            f"Missing CREATE TABLE {table} in docs/atlas_schema.md"
        )

    # Minor-unit integer money columns — never FLOAT/DOUBLE
    assert re.search(r"unit_price_minor\s+BIGINT\s+NOT NULL", sql)
    assert re.search(r"total_minor\s+BIGINT\s+NOT NULL", sql)
    assert not re.search(r"_minor\s+(FLOAT|REAL|DOUBLE)", sql, flags=re.IGNORECASE)

    # UTC timestamps, soft-delete partial indexes, multi-tenancy, and idempotency
    assert "TIMESTAMPTZ" in sql
    assert "deleted_at" in sql
    assert "WHERE deleted_at IS NULL" in sql
    assert "tenant_id" in sql
    assert "idempotency_key" in sql
    assert "uq_invoices_tenant_idempotency" in sql
    assert "VECTOR(1536)" in sql
    assert "tsv_arabic" in sql


def test_context_kit_docs_templates_exist_and_meet_part4_standards() -> None:
    """PRD.md, TASKS.md, and ui-guidelines.md must exist, be clean, and cover required Part 4 controls."""
    expected = ["PRD.md", "TASKS.md", "ui-guidelines.md"]
    for name in expected:
        doc_path = DOCS_DIR / name
        assert doc_path.exists(), f"Missing context-kit doc template: {name}"
        text = doc_path.read_text(encoding="utf-8")
        assert len(text.strip()) >= 800, f"Template unexpectedly short: {name}"
        for pattern in BANNED_PATTERNS:
            assert not re.search(pattern, text, flags=re.IGNORECASE), (
                f"Banned pattern '{pattern}' found in {name}"
            )

    prd_text = (DOCS_DIR / "PRD.md").read_text(encoding="utf-8")
    for token in ["Must Have", "Should Have", "Could Have", "Won't Have", "Idempotency-Key"]:
        assert token in prd_text, f"Missing '{token}' in PRD.md"

    tasks_text = (DOCS_DIR / "TASKS.md").read_text(encoding="utf-8")
    assert "Milestone 0" in tasks_text and "verify" in tasks_text
    assert "docs/atlas_schema.md" in tasks_text

    ui_text = (DOCS_DIR / "ui-guidelines.md").read_text(encoding="utf-8")
    for token in ["60-30-10", 'dir="rtl"', "unicode-bidi: isolate", "Ideal", "Empty", "Loading", "Error", "Overflow"]:
        assert token in ui_text, f"Missing '{token}' in ui-guidelines.md"


def test_locked_tdd_invoice_pricing_normal_and_boundary_cases() -> None:
    """Chapter 13 locked TDD cases: normal invoice, excess discount floor (>= 0), and invalid inputs."""
    normal = calculate_invoice_total_minor(
        lines=[InvoiceLine(quantity=2, unit_price_minor=15_000), InvoiceLine(quantity=1, unit_price_minor=10_000)],
        discount_minor=5_000,
        tax_bps=500,  # 5%
    )
    assert normal == {
        "subtotal_minor": 40_000,
        "discount_minor": 5_000,
        "tax_minor": 1_750,
        "total_minor": 36_750,
    }

    # Discount larger than subtotal must clamp to subtotal so total never drops below 0
    clamped = calculate_invoice_total_minor(
        lines=[InvoiceLine(quantity=1, unit_price_minor=12_000)],
        discount_minor=50_000,
        tax_bps=1_000,
    )
    assert clamped["discount_minor"] == 12_000
    assert clamped["total_minor"] == 0

    # Half-up tax rounding and percentage discount (`discount_bps`)
    pct = calculate_invoice_total_minor(
        lines=[InvoiceLine(quantity=1, unit_price_minor=1_001)],
        discount_bps=0,
        tax_bps=875,  # 8.75% of 1001 = 87.5875 -> rounds half-up to 88
    )
    assert pct["tax_minor"] == 88
    assert pct["total_minor"] == 1_089

    with_pct_discount = calculate_invoice_total_minor(
        lines=[InvoiceLine(quantity=1, unit_price_minor=10_000)],
        discount_bps=1_500,  # 15%
        tax_bps=500,         # 5% on 8,500 = 425
    )
    assert with_pct_discount["discount_minor"] == 1_500
    assert with_pct_discount["tax_minor"] == 425
    assert with_pct_discount["total_minor"] == 8_925

    with pytest.raises(ValueError):
        calculate_invoice_total_minor(lines=[])

    with pytest.raises(ValueError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=-1, unit_price_minor=1_000)])

    with pytest.raises(ValueError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=1, unit_price_minor=1_000)], discount_minor=-50)

    with pytest.raises(ValueError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=1, unit_price_minor=1_000)], tax_bps=15_000)

    with pytest.raises(TypeError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=1, unit_price_minor=1_000)], tax_bps=True)  # type: ignore[arg-type]

    # Reject fractional quantities and None line values cleanly (no crash or float drift)
    with pytest.raises(TypeError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=1.5, unit_price_minor=1_000)])  # type: ignore[arg-type]

    with pytest.raises(TypeError):
        calculate_invoice_total_minor(lines=[InvoiceLine(quantity=None, unit_price_minor=1_000)])  # type: ignore[arg-type]


def test_anti_cheating_guard_forbids_skipped_tests_in_context_kit() -> None:
    """Chapter 13 Anti-Cheating Rule: no test file in context-kit may disable tests with skip/xfail decorators."""
    skip_decorator_re = re.compile(r"^\s*@pytest\.mark\.(skip|skipif|xfail)\b", re.MULTILINE)
    for test_file in (KIT_DIR / "tests").glob("test_*.py"):
        source = test_file.read_text(encoding="utf-8")
        assert not skip_decorator_re.search(source), (
            f"Anti-cheating violation: skipped/xfail test decorator found in {test_file.name}"
        )
