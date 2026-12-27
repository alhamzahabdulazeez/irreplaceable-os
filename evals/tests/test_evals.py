"""Deterministic verification suite for Chapter 22 Evals & LLMOps CI gate."""

from __future__ import annotations

import json
import re
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent.parent


def evaluate_gate(
    successes: int,
    failures: int,
    errors: int = 0,
    baseline: float = 0.97,
) -> tuple[bool, float, float]:
    """Mirror the CI regression gate threshold (0 errors, >= 95% pass rate, <= 2% drop)."""
    eps = 1e-9
    total = successes + failures + errors
    if total == 0:
        return False, 0.0, baseline
    pass_rate = successes / total
    drop = baseline - pass_rate
    passed = errors == 0 and (pass_rate + eps) >= 0.95 and drop <= (0.02 + eps)
    return passed, pass_rate, drop


def test_golden_dataset_has_ten_well_formed_cases_covering_all_slices() -> None:
    dataset_path = EVALS_DIR / "golden_dataset.json"
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))

    assert isinstance(cases, list)
    assert len(cases) == 10

    slices_seen: set[str] = set()
    for idx, case in enumerate(cases, start=1):
        assert case.get("description"), f"Case {idx} missing description"
        vars_block = case.get("vars", {})
        assert vars_block.get("tenant_id") == "tenant-atlas-iq"
        assert vars_block.get("sources"), f"Case {idx} missing sources"
        assert vars_block.get("customer_message"), f"Case {idx} missing customer_message"
        assert len(case.get("assert", [])) >= 2, f"Case {idx} must include JSON + JS assertions"
        slices_seen.add(case["metadata"]["slice"])

    assert {"normal", "dialect_hard", "unanswerable", "adversarial"}.issubset(slices_seen)


def test_prompt_as_code_exists_and_enforces_atlas_schema_fields() -> None:
    prompt_text = (EVALS_DIR / "prompts" / "atlas_support_v1.txt").read_text(encoding="utf-8")
    for required_token in (
        "{{tenant_id}}",
        "{{sources}}",
        "{{customer_message}}",
        "ai_confidence",
        "VERIFIED",
        "UNKNOWN",
        "ESCALATED",
        "cited_doc_slugs",
    ):
        assert required_token in prompt_text


def test_promptfooconfig_pins_models_uses_gateway_and_cross_provider_judge() -> None:
    cfg_text = (EVALS_DIR / "promptfooconfig.yaml").read_text(encoding="utf-8")

    assert "file://prompts/atlas_support_v1.txt" in cfg_text
    assert "file://golden_dataset.json" in cfg_text
    assert "MODEL_GATEWAY_URL" in cfg_text
    assert "threshold: 0.95" in cfg_text
    assert "faithful" in cfg_text and "complete" in cfg_text and "refusal_ok" in cfg_text
    # Ensure no floating '-latest' model alias is used in providers
    assert not re.search(r"id:\s*\S+-latest\b", cfg_text)
    # Cross-provider judge: OpenAI generator + Anthropic judge
    assert "openai:chat:" in cfg_text
    assert "anthropic:messages:" in cfg_text


def test_ci_workflow_mirrors_eval_gate_and_enforces_regression_threshold() -> None:
    root_gate = (EVALS_DIR / "eval-gate.yml").read_text(encoding="utf-8")
    gh_gate = (EVALS_DIR / ".github" / "workflows" / "eval-gate.yml").read_text(encoding="utf-8")

    assert root_gate == gh_gate
    assert "promptfoo@0.118.0" in root_gate
    assert "MIN_PASS_RATE = 0.95" in root_gate
    assert "MAX_REGRESSION_DROP = 0.02" in root_gate
    assert 'stats.get("errors", 0)' in root_gate


def test_regression_gate_accepts_healthy_run_and_blocks_drop() -> None:
    ok_pass, rate_ok, drop_ok = evaluate_gate(successes=96, failures=4, baseline=0.97)
    assert ok_pass is True
    assert rate_ok == 0.96
    assert round(drop_ok, 4) == 0.01

    # Boundary 95% exact pass rate must NOT fail due to IEEE-754 float precision (0.97 - 0.95 = 0.020000000000000018)
    ok_boundary, rate_b, _ = evaluate_gate(successes=95, failures=5, baseline=0.97)
    assert ok_boundary is True
    assert rate_b == 0.95

    # API errors must ALWAYS fail the gate even when successes/total would otherwise look high
    ok_err, _, _ = evaluate_gate(successes=19, failures=0, errors=1, baseline=0.97)
    assert ok_err is False

    # Drops 3 points below baseline (0.94 < 0.95 and drop 0.03 > 0.02) -> MUST FAIL
    ok_fail, rate_fail, drop_fail = evaluate_gate(successes=94, failures=6, baseline=0.97)
    assert ok_fail is False
    assert rate_fail == 0.94
    assert round(drop_fail, 4) == 0.03
