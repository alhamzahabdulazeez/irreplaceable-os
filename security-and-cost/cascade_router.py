"""Chapter 24: Cascade Routing, Prompt Caching Prefix Builder & Financial Guardrails.

Demonstrates how Atlas Commerce cuts LLM spend by 5x-10x while maintaining frontier-grade
accuracy, optimizing TTFT, preserving Prompt Caching hits, and enforcing hard spending caps.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Protocol


class BudgetExceededError(Exception):
    """Raised when a user daily token quota, monthly budget cap, or MAX_STEPS limit is exceeded."""


class CachePrefixViolationError(Exception):
    """Raised when volatile values (timestamps, request IDs) pollute the static cached prefix."""


@dataclass(frozen=True)
class ModelPricing:
    """Illustrative per-1M-token reference pricing (always verify official provider pricing)."""

    name: str
    input_per_million_usd: float
    cached_input_per_million_usd: float
    output_per_million_usd: float


# Illustrative 2027 reference tiers matching Chapter 24 worked example
CHEAP_TIER_PRICING = ModelPricing(
    name="atlas-fast-small",
    input_per_million_usd=0.25,
    cached_input_per_million_usd=0.025,
    output_per_million_usd=1.25,
)

STRONG_TIER_PRICING = ModelPricing(
    name="atlas-frontier-large",
    input_per_million_usd=3.00,
    cached_input_per_million_usd=0.30,
    output_per_million_usd=15.00,
)


def calculate_request_cost(
    *,
    pricing: ModelPricing,
    uncached_input_tokens: int,
    cached_input_tokens: int = 0,
    output_tokens: int = 0,
    reasoning_tokens: int = 0,
    batch_discount: float = 0.0,
) -> float:
    """Compute exact USD request cost including reasoning tokens, prompt caching, and batching."""
    if not (0.0 <= batch_discount <= 0.9):
        raise ValueError("batch_discount must be between 0.0 and 0.9")

    input_cost = (uncached_input_tokens / 1_000_000) * pricing.input_per_million_usd
    cached_cost = (cached_input_tokens / 1_000_000) * pricing.cached_input_per_million_usd
    # Reasoning/thinking tokens are billed at the output token rate
    billable_output_tokens = output_tokens + reasoning_tokens
    output_cost = (billable_output_tokens / 1_000_000) * pricing.output_per_million_usd
    gross = input_cost + cached_cost + output_cost
    return round(gross * (1.0 - batch_discount), 8)


VOLATILE_PREFIX_RE = re.compile(
    r"\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}|\brequest_id\s*[:=]\s*[A-Za-z0-9-]{6,}",
    re.IGNORECASE,
)


def build_cache_friendly_messages(
    *,
    system_instructions: str,
    tool_definitions_json: str,
    shared_policy_docs: str,
    history: list[dict[str, str]],
    user_query: str,
    request_timestamp_iso: str,
    request_id: str,
) -> list[dict[str, str]]:
    """Order prompt segments from MOST STATIC (top) to MOST DYNAMIC (bottom) for Prompt Caching."""
    static_prefix = (
        f"{system_instructions.strip()}\n\n"
        f"<tools>\n{tool_definitions_json.strip()}\n</tools>\n\n"
        f"<shared_policies>\n{shared_policy_docs.strip()}\n</shared_policies>"
    )
    if VOLATILE_PREFIX_RE.search(static_prefix):
        raise CachePrefixViolationError(
            "Static prefix contains a volatile timestamp or request_id; move it to the final user turn."
        )

    messages: list[dict[str, str]] = [{"role": "system", "content": static_prefix}]
    messages.extend(history)
    messages.append(
        {
            "role": "user",
            "content": (
                f"{user_query.strip()}\n\n"
                f"<runtime_meta request_id=\"{request_id}\" timestamp=\"{request_timestamp_iso}\" />"
            ),
        }
    )
    return messages


@dataclass
class FinancialGuardrails:
    """Mandatory multi-layer financial caps with automatic UTC daily/monthly quota rollover."""

    monthly_budget_usd: float = 500.0
    daily_user_token_limit: int = 50_000
    max_agent_steps: int = 12
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(timezone.utc), repr=False)
    monthly_spend_by_period: dict[str, float] = field(default_factory=dict)
    user_daily_tokens: dict[tuple[str, str], int] = field(default_factory=dict)

    def _today_key(self) -> str:
        return self.clock().astimezone(timezone.utc).strftime("%Y-%m-%d")

    def _month_key(self) -> str:
        return self.clock().astimezone(timezone.utc).strftime("%Y-%m")

    @property
    def monthly_spend_usd(self) -> float:
        return self.monthly_spend_by_period.get(self._month_key(), 0.0)

    def current_user_daily_tokens(self, user_id: str) -> int:
        return self.user_daily_tokens.get((self._today_key(), user_id), 0)

    def pre_check(self, *, user_id: str, step_number: int = 1) -> None:
        """Enforce step limit, UTC daily quota, and UTC monthly budget BEFORE calling an API."""
        if step_number > self.max_agent_steps:
            raise BudgetExceededError(
                f"Agent step {step_number} exceeds max_agent_steps ({self.max_agent_steps})."
            )
        if self.current_user_daily_tokens(user_id) >= self.daily_user_token_limit:
            raise BudgetExceededError(
                f"User '{user_id}' already reached daily token quota ({self.daily_user_token_limit})."
            )
        if self.monthly_spend_usd >= self.monthly_budget_usd:
            raise BudgetExceededError(
                f"Monthly budget cap (${self.monthly_budget_usd:.2f}) already reached."
            )

    def check_and_record(
        self,
        *,
        user_id: str,
        estimated_tokens: int,
        request_cost_usd: float,
        step_number: int = 1,
    ) -> None:
        if step_number > self.max_agent_steps:
            raise BudgetExceededError(
                f"Agent step {step_number} exceeds max_agent_steps ({self.max_agent_steps})."
            )

        day_key = self._today_key()
        month_key = self._month_key()
        current_user_tokens = self.user_daily_tokens.get((day_key, user_id), 0)
        if current_user_tokens + estimated_tokens > self.daily_user_token_limit:
            raise BudgetExceededError(
                f"User '{user_id}' exceeded daily token quota ({self.daily_user_token_limit})."
            )

        current_month_spend = self.monthly_spend_by_period.get(month_key, 0.0)
        if current_month_spend + request_cost_usd > self.monthly_budget_usd:
            raise BudgetExceededError(
                f"Monthly budget cap (${self.monthly_budget_usd:.2f}) would be exceeded."
            )

        self.user_daily_tokens[(day_key, user_id)] = current_user_tokens + estimated_tokens
        self.monthly_spend_by_period[month_key] = round(current_month_spend + request_cost_usd, 8)


@dataclass(frozen=True)
class ModelResponse:
    """Normalized adapter response emitted by a cheap or strong tier model.

    Note: Commercial LLM APIs do not return a native calibrated `confidence` scalar; production
    adapters derive `confidence` from mean token logprobs, structured schema/citation checks, or a
    lightweight calibrated verifier before handing `ModelResponse` to `CascadeRouter`.
    """

    text: str
    confidence: float
    uncached_input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    ttft_ms: int
    reasoning_tokens: int = 0
    total_latency_ms: int | None = None


class TierModelProtocol(Protocol):
    def generate(self, prompt: str) -> ModelResponse:
        ...


@dataclass(frozen=True)
class CascadeDecision:
    tier_used: str
    response_text: str
    escalated: bool
    escalation_reason: str | None
    total_cost_usd: float
    ttft_ms: int


def is_valid_atlas_json(response_text: str) -> bool:
    """Deterministic schema validator applied before accepting cheap-model output."""
    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError:
        return False
    return (
        isinstance(payload, dict)
        and isinstance(payload.get("reply_ar"), str)
        and bool(payload["reply_ar"].strip())
        and payload.get("ai_confidence") in {"VERIFIED", "UNKNOWN", "ESCALATED"}
    )


class CascadeRouter:
    """Routes requests to a small fast model first and escalates only on low confidence or schema failure."""

    def __init__(
        self,
        *,
        cheap_model: TierModelProtocol,
        strong_model: TierModelProtocol,
        cheap_pricing: ModelPricing = CHEAP_TIER_PRICING,
        strong_pricing: ModelPricing = STRONG_TIER_PRICING,
        confidence_threshold: float = 0.85,
        validator: Callable[[str], bool] = is_valid_atlas_json,
        guardrails: FinancialGuardrails | None = None,
    ) -> None:
        self.cheap_model = cheap_model
        self.strong_model = strong_model
        self.cheap_pricing = cheap_pricing
        self.strong_pricing = strong_pricing
        self.confidence_threshold = confidence_threshold
        self.validator = validator
        self.guardrails = guardrails or FinancialGuardrails()
        self.cheap_resolved_count = 0
        self.escalated_count = 0
        self.total_spend_usd = 0.0

    def route(self, *, user_id: str, prompt: str, step_number: int = 1) -> CascadeDecision:
        self.guardrails.pre_check(user_id=user_id, step_number=step_number)
        cheap_resp = self.cheap_model.generate(prompt)
        cheap_cost = calculate_request_cost(
            pricing=self.cheap_pricing,
            uncached_input_tokens=cheap_resp.uncached_input_tokens,
            cached_input_tokens=cheap_resp.cached_input_tokens,
            output_tokens=cheap_resp.output_tokens,
            reasoning_tokens=cheap_resp.reasoning_tokens,
        )
        cheap_tokens = (
            cheap_resp.uncached_input_tokens
            + cheap_resp.cached_input_tokens
            + cheap_resp.output_tokens
            + cheap_resp.reasoning_tokens
        )
        self.guardrails.check_and_record(
            user_id=user_id,
            estimated_tokens=cheap_tokens,
            request_cost_usd=cheap_cost,
            step_number=step_number,
        )

        valid_schema = self.validator(cheap_resp.text)
        if valid_schema and cheap_resp.confidence >= self.confidence_threshold:
            self.cheap_resolved_count += 1
            self.total_spend_usd = round(self.total_spend_usd + cheap_cost, 8)
            return CascadeDecision(
                tier_used=self.cheap_pricing.name,
                response_text=cheap_resp.text,
                escalated=False,
                escalation_reason=None,
                total_cost_usd=cheap_cost,
                ttft_ms=cheap_resp.ttft_ms,
            )

        reason = "invalid_schema" if not valid_schema else "low_confidence"
        self.guardrails.pre_check(user_id=user_id, step_number=step_number)
        strong_resp = self.strong_model.generate(prompt)
        strong_cost = calculate_request_cost(
            pricing=self.strong_pricing,
            uncached_input_tokens=strong_resp.uncached_input_tokens,
            cached_input_tokens=strong_resp.cached_input_tokens,
            output_tokens=strong_resp.output_tokens,
            reasoning_tokens=strong_resp.reasoning_tokens,
        )
        strong_tokens = (
            strong_resp.uncached_input_tokens
            + strong_resp.cached_input_tokens
            + strong_resp.output_tokens
            + strong_resp.reasoning_tokens
        )
        self.guardrails.check_and_record(
            user_id=user_id,
            estimated_tokens=strong_tokens,
            request_cost_usd=strong_cost,
            step_number=step_number,
        )

        combined_cost = round(cheap_cost + strong_cost, 8)
        cheap_wait_ms = cheap_resp.total_latency_ms if cheap_resp.total_latency_ms is not None else cheap_resp.ttft_ms
        escalated_ttft_ms = cheap_wait_ms + strong_resp.ttft_ms
        self.escalated_count += 1
        self.total_spend_usd = round(self.total_spend_usd + combined_cost, 8)
        return CascadeDecision(
            tier_used=self.strong_pricing.name,
            response_text=strong_resp.text,
            escalated=True,
            escalation_reason=reason,
            total_cost_usd=combined_cost,
            ttft_ms=escalated_ttft_ms,
        )
