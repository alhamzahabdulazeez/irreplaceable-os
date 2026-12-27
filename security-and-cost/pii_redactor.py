"""Chapter 23: Privacy Wall — PII Redaction & Zero Data Retention (ZDR) Policy Guard.

Masks sensitive customer data from Atlas Commerce (`customers.phone_e164`, emails, payment
cards, IBANs, and API credentials) into deterministic session-scoped placeholders BEFORE any
outbound external LLM call, and verifies Zero Data Retention (`store=False`) request policies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# 1-to-1 digit translation preserves exact string offsets so Arabic-Indic/Persian digits mask cleanly
ARABIC_DIGITS_TO_ASCII = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

SECRET_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b|Bearer\s+[A-Za-z0-9._-]{16,}"
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IBAN_RE = re.compile(r"\b(?:IQ|SA|AE|JO|KW|QA|BH|OM|EG|GB|DE)[0-9]{2}[A-Z0-9]{11,26}\b")
PHONE_E164_RE = re.compile(
    r"(?<!\w)(?:"
    r"(?:\+|00)(?:964|966|971|965|974|962|20|1|44)[-\s]?\d(?:[-\s]?\d){7,12}"
    r"|07[3-9]\d(?:[-\s]?\d){7}"
    r"|05\d(?:[-\s]?\d){7}"
    r")(?!\d)"
)
CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


class PrivacyPolicyViolationError(Exception):
    """Raised when an outbound LLM payload violates PII redaction or ZDR requirements."""


def _passes_luhn(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


@dataclass(frozen=True)
class RedactionResult:
    """Output of PII masking with a session-scoped restoration map."""

    redacted_text: str
    token_map: dict[str, str]
    redaction_counts: dict[str, int]


class PIIRedactor:
    """Deterministic, reversible PII redactor for Arabic/English retail support messages."""

    def redact(self, text: str) -> RedactionResult:
        token_map: dict[str, str] = {}
        value_to_token: dict[str, str] = {}
        counts: dict[str, int] = {
            "SECRET": 0,
            "EMAIL": 0,
            "IBAN": 0,
            "CARD": 0,
            "PHONE": 0,
        }

        def replace_with_token(kind: str, raw_value: str) -> str:
            if raw_value in value_to_token:
                return value_to_token[raw_value]
            counts[kind] += 1
            placeholder = f"[{kind}_{counts[kind]}]"
            token_map[placeholder] = raw_value
            value_to_token[raw_value] = placeholder
            return placeholder

        def _sub_normalized(
            current: str,
            pattern: re.Pattern[str],
            kind: str,
            predicate: Any = None,
        ) -> str:
            """Match against 1-to-1 ASCII-digit shadow text while preserving exact original values."""
            shadow = current.translate(ARABIC_DIGITS_TO_ASCII)
            parts: list[str] = []
            last_end = 0
            for match in pattern.finditer(shadow):
                raw_slice = current[match.start() : match.end()]
                norm_slice = match.group(0)
                if predicate is not None and not predicate(norm_slice):
                    continue
                parts.append(current[last_end : match.start()])
                parts.append(replace_with_token(kind, raw_slice.strip()))
                last_end = match.end()
            parts.append(current[last_end:])
            return "".join(parts)

        masked = SECRET_RE.sub(lambda m: replace_with_token("SECRET", m.group(0)), text)
        masked = EMAIL_RE.sub(lambda m: replace_with_token("EMAIL", m.group(0)), masked)
        masked = _sub_normalized(masked, IBAN_RE, "IBAN")
        masked = _sub_normalized(
            masked,
            CARD_CANDIDATE_RE,
            "CARD",
            predicate=lambda s: _passes_luhn(re.sub(r"[^0-9]", "", s)),
        )
        masked = _sub_normalized(masked, PHONE_E164_RE, "PHONE")

        return RedactionResult(
            redacted_text=masked,
            token_map=token_map,
            redaction_counts=counts,
        )

    @staticmethod
    def restore(text: str, token_map: dict[str, str], *, restore_secrets: bool = False) -> str:
        """Restore masked tokens for internal display; secrets stay redacted by default."""
        restored = text
        for placeholder, original in token_map.items():
            if not restore_secrets and placeholder.startswith("[SECRET_"):
                continue
            restored = restored.replace(placeholder, original)
        return restored

    def contains_unredacted_pii(self, text: str) -> bool:
        """Fast check verifying zero raw PII remains before an outbound LLM call."""
        shadow = text.translate(ARABIC_DIGITS_TO_ASCII)
        if (
            SECRET_RE.search(text)
            or EMAIL_RE.search(text)
            or IBAN_RE.search(shadow)
            or PHONE_E164_RE.search(shadow)
        ):
            return True
        for m in CARD_CANDIDATE_RE.finditer(shadow):
            digits = re.sub(r"[^0-9]", "", m.group(0))
            if _passes_luhn(digits):
                return True
        return False


class ZDRPolicyEnforcer:
    """Enforces Zero Data Retention (`store=False`) and clean-PII outbound payload checks."""

    def __init__(self, redactor: PIIRedactor | None = None) -> None:
        self.redactor = redactor or PIIRedactor()

    def build_zdr_payload(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        tenant_id: str,
    ) -> dict[str, object]:
        """Validate outbound messages contain zero raw PII and disable provider retention."""
        for msg in messages:
            content = msg.get("content", "")
            if self.redactor.contains_unredacted_pii(content):
                raise PrivacyPolicyViolationError(
                    "Outbound LLM request blocked: unredacted PII or secret detected."
                )

        return {
            "model": model,
            "messages": messages,
            "store": False,
            "metadata": {
                "tenant_id": tenant_id,
                "zdr_enforced": "true",
                "training_opt_out": "true",
            },
        }
