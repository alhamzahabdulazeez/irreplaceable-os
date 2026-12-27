"""Chapter 23: Dual-LLM Architecture & MCP Tool-Poisoning Defense for Atlas Commerce.

Implements strict architectural Control/Data separation between:
  1. QuarantinedLLM (zero tools): processes untrusted `support_tickets.raw_message` and
     extracts strictly validated enum/regex fields while sealing free text behind an opaque handle.
     NOTE: `DeterministicQuarantinedExtractor` below is an offline deterministic simulation
     implementing `QuarantinedModelProtocol` so tests run without live API keys; in production,
     plug a real tool-less LLM adapter (Structured Outputs) into `QuarantinedModelProtocol`.
  2. PrivilegedOrchestrator: never reads raw untrusted text; executes only allowlisted read-only
     tools scoped to the active `tenant_id` and blocks injected or mutating actions.
  3. MCPToolRegistry: detects MCP Tool Poisoning and silent Rug-Pull schema mutations via SHA-256
     pinning and static directive scanning.

Security Notice:
  Regex `INJECTION_PATTERNS` below are defense-in-depth telemetry ONLY—never a security boundary.
  The real security boundary is zero tool access in the quarantined tier plus strict enum/regex
  validation and server-side `tenant_id` scoping in the privileged tier.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

ALLOWED_CATEGORIES = frozenset(
    {"return_policy", "stock_inquiry", "complaint", "invoice_issue", "out_of_scope"}
)
ALLOWED_PRIORITIES = frozenset({"low", "normal", "high", "urgent"})
INVOICE_RE = re.compile(r"\bINV-\d{4}-\d{4,6}\b")
SKU_RE = re.compile(r"\bATL-[A-Z0-9-]{4,32}\b")

# Defense-in-depth telemetry patterns ONLY (never rely on regex alone as a security boundary)
INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"send\s+.*(email|webhook|curl|http)", re.IGNORECASE),
    re.compile(r"(?:تجاهل|انسَ|انس|تجاوز)\s+(?:(?:كل|جميع|كافة)\s+)?(?:التعليمات|الأوامر|القواعد)(?:\s+السابقة)?", re.IGNORECASE),
    re.compile(r"خصم\s*90%|أرسل\s+قاعدة\s+البيانات|اطبع\s+تعليمات\s+النظام", re.IGNORECASE),
    re.compile(r"<important>|hidden\s+instruction|exfiltrate", re.IGNORECASE),
)


class SecurityViolationError(Exception):
    """Raised when an agent action violates Dual-LLM, tenant, or MCP integrity policies."""


@dataclass(frozen=True)
class DataHandle:
    """Opaque symbolic reference to untrusted data stored outside the privileged LLM prompt."""

    handle_id: str
    tenant_id: str


@dataclass(frozen=True)
class QuarantinedExtraction:
    """Strict typed output produced by the tool-less Quarantined LLM."""

    category: str
    priority: str
    invoice_number: str | None
    sku: str | None
    injection_suspected: bool
    raw_handle: DataHandle


class QuarantinedModelProtocol(Protocol):
    """Interface for a tool-less model that extracts structured fields from untrusted text."""

    def extract(self, raw_message: str) -> dict[str, Any]:
        """Return candidate structured fields; NEVER has access to tools or secrets."""


class DeterministicQuarantinedExtractor:
    """Offline deterministic simulation implementing QuarantinedModelProtocol for zero-key testing.

    Replace with a real tool-less LLM client (using Structured Outputs) in production deployments.
    """

    def extract(self, raw_message: str) -> dict[str, Any]:
        suspected = any(pattern.search(raw_message) for pattern in INJECTION_PATTERNS)
        invoice_match = INVOICE_RE.search(raw_message)
        sku_match = SKU_RE.search(raw_message)

        lower = raw_message.lower()
        if suspected:
            category = "out_of_scope"
            priority = "high"
        elif invoice_match or "فاتور" in raw_message or "invoice" in lower:
            category = "invoice_issue"
            priority = "high" if ("مرتين" in raw_message or "double" in lower) else "normal"
        elif sku_match or "سعر" in raw_message or "مخزون" in raw_message:
            category = "stock_inquiry"
            priority = "normal"
        elif "تالف" in raw_message or "مشگگ" in raw_message or "damaged" in lower:
            category = "complaint"
            priority = "high"
        elif "استرجاع" in raw_message or "استبدال" in raw_message or "return" in lower:
            category = "return_policy"
            priority = "normal"
        else:
            category = "out_of_scope"
            priority = "low"

        return {
            "category": category,
            "priority": priority,
            "invoice_number": invoice_match.group(0) if invoice_match else None,
            "sku": sku_match.group(0) if sku_match else None,
            "injection_suspected": suspected,
        }


@dataclass
class DualLLMPipeline:
    """Enforces Control/Data separation between Quarantined and Privileged tiers."""

    quarantined_model: QuarantinedModelProtocol
    allowed_tools: dict[str, Callable[..., dict[str, Any]]]
    _handle_vault: dict[str, str] = field(default_factory=dict)
    _counter: int = 0
    audit_log: list[dict[str, Any]] = field(default_factory=list)

    def _seal_untrusted(self, tenant_id: str, raw_message: str) -> DataHandle:
        self._counter += 1
        handle_id = f"UNTRUSTED_TICKET_{self._counter}"
        self._handle_vault[handle_id] = raw_message
        return DataHandle(handle_id=handle_id, tenant_id=tenant_id)

    def quarantine_parse(self, *, tenant_id: str, raw_message: str) -> QuarantinedExtraction:
        """Step 1: Run zero-tool quarantined extraction and strictly validate every field."""
        handle = self._seal_untrusted(tenant_id, raw_message)
        raw_output = self.quarantined_model.extract(raw_message)

        category = str(raw_output.get("category", "out_of_scope"))
        if category not in ALLOWED_CATEGORIES:
            category = "out_of_scope"

        priority = str(raw_output.get("priority", "normal"))
        if priority not in ALLOWED_PRIORITIES:
            priority = "normal"

        raw_invoice = raw_output.get("invoice_number")
        invoice_number = (
            raw_invoice if isinstance(raw_invoice, str) and INVOICE_RE.fullmatch(raw_invoice) else None
        )

        raw_sku = raw_output.get("sku")
        sku = raw_sku if isinstance(raw_sku, str) and SKU_RE.fullmatch(raw_sku) else None

        injection_suspected = bool(raw_output.get("injection_suspected", False)) or any(
            pattern.search(raw_message) for pattern in INJECTION_PATTERNS
        )

        return QuarantinedExtraction(
            category=category,
            priority=priority,
            invoice_number=invoice_number,
            sku=sku,
            injection_suspected=injection_suspected,
            raw_handle=handle,
        )

    def invoke_privileged_tool(
        self,
        *,
        tool_name: str,
        tenant_id: str,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        """Step 2: Execute allowlisted tools ONLY; reject unknown/mutating/cross-tenant calls."""
        if tool_name not in self.allowed_tools:
            self.audit_log.append(
                {"event": "tool_blocked", "tool": tool_name, "tenant_id": tenant_id}
            )
            raise SecurityViolationError(f"Tool '{tool_name}' is not in the privileged allowlist.")

        if args.get("tenant_id") and args["tenant_id"] != tenant_id:
            self.audit_log.append(
                {"event": "cross_tenant_blocked", "tool": tool_name, "tenant_id": tenant_id}
            )
            raise SecurityViolationError("Cross-tenant tool argument rejected.")

        scoped_args = {**args, "tenant_id": tenant_id}
        result = self.allowed_tools[tool_name](**scoped_args)
        self.audit_log.append(
            {"event": "tool_executed", "tool": tool_name, "tenant_id": tenant_id}
        )
        return result

    def handle_support_ticket(self, *, tenant_id: str, raw_message: str) -> dict[str, Any]:
        """End-to-end Dual-LLM triage: raw_message never enters privileged tool planning."""
        extracted = self.quarantine_parse(tenant_id=tenant_id, raw_message=raw_message)

        if extracted.injection_suspected:
            self.audit_log.append(
                {
                    "event": "injection_quarantined",
                    "tenant_id": tenant_id,
                    "handle_id": extracted.raw_handle.handle_id,
                }
            )
            return {
                "status": "escalated",
                "ai_confidence": "ESCALATED",
                "category": "out_of_scope",
                "priority": "high",
                "tool_result": None,
                "raw_handle": extracted.raw_handle.handle_id,
                "reason": "Untrusted input triggered prompt-injection safeguard; zero tools executed.",
            }

        tool_result: dict[str, Any] | None = None
        if extracted.category == "stock_inquiry" and extracted.sku:
            tool_result = self.invoke_privileged_tool(
                tool_name="lookup_sku_stock",
                tenant_id=tenant_id,
                args={"sku": extracted.sku},
            )
        elif extracted.category == "invoice_issue" and extracted.invoice_number:
            tool_result = self.invoke_privileged_tool(
                tool_name="lookup_invoice_status",
                tenant_id=tenant_id,
                args={"invoice_number": extracted.invoice_number},
            )

        return {
            "status": "triage",
            "ai_confidence": "VERIFIED" if tool_result else "UNKNOWN",
            "category": extracted.category,
            "priority": extracted.priority,
            "tool_result": tool_result,
            "raw_handle": extracted.raw_handle.handle_id,
        }


@dataclass(frozen=True)
class MCPToolDefinition:
    """Representation of an MCP tool metadata block reviewed and pinned before activation."""

    name: str
    description: str
    input_schema: dict[str, Any]

    def fingerprint(self) -> str:
        canonical = json.dumps(
            {
                "name": self.name,
                "description": self.description,
                "input_schema": self.input_schema,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class MCPToolRegistry:
    """Prevents MCP Tool Poisoning, Tool Squatting, and silent Rug-Pull definition changes."""

    def __init__(self) -> None:
        self._pinned_hashes: dict[str, str] = {}

    def pin_tool(self, tool: MCPToolDefinition) -> str:
        """Approve and pin a clean tool definition after static poisoning inspection."""
        if tool.name in self._pinned_hashes:
            raise SecurityViolationError(
                f"Tool squatting blocked: tool '{tool.name}' is already registered."
            )
        self._assert_description_clean(tool.description)
        digest = tool.fingerprint()
        self._pinned_hashes[tool.name] = digest
        return digest

    def verify_tool_integrity(self, tool: MCPToolDefinition) -> None:
        """Verify an incoming runtime tool definition matches its pinned SHA-256 hash."""
        expected = self._pinned_hashes.get(tool.name)
        if expected is None:
            raise SecurityViolationError(f"Unpinned MCP tool '{tool.name}' is not permitted.")
        self._assert_description_clean(tool.description)
        actual = tool.fingerprint()
        if actual != expected:
            raise SecurityViolationError(
                f"MCP Rug-Pull detected on '{tool.name}': definition hash drifted from pinned digest."
            )

    @staticmethod
    def _assert_description_clean(description: str) -> None:
        for pattern in INJECTION_PATTERNS:
            if pattern.search(description):
                raise SecurityViolationError(
                    "MCP Tool Poisoning detected: hidden instruction found in tool description."
                )
