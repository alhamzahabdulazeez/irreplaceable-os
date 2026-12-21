"""Deterministic verification suite for irreplaceable-os/prompts (#01-#22)."""

from __future__ import annotations

import json
import re
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PROMPTS_DIR.parent.parent
SCHEMA_PATH = PROMPTS_DIR / "schemas" / "14-structured-json-extraction.schema.json"
APPENDIX_A_AR_PATH = REPO_ROOT / "book-ar" / "appendix-a.md"

EXPECTED_ALL_TEMPLATES = [
    "01-general-hex-template.md",
    "02-project-interrogation.md",
    "03-mvp-moscow-breakdown.md",
    "04-requirements-to-plan.md",
    "05-design-to-rtl-code.md",
    "06-ui-ux-screenshot-audit.md",
    "07-coding-agent-task-execution.md",
    "08-root-cause-debugging.md",
    "09-production-code-review.md",
    "10-hostile-reviewer.md",
    "11-meta-prompt-improver.md",
    "12-honest-decision-tradeoff.md",
    "13-grounded-document-summary.md",
    "14-structured-json-extraction.md",
    "15-explain-concept-to-beginners.md",
    "16-progress-state-handoff.md",
    "17-architecture-decision-record.md",
    "18-blameless-postmortem.md",
    "19-llm-as-judge-evaluator.md",
    "20-agent-threat-modeling.md",
    "21-system-design-interview.md",
    "22-architecture-council.md",
]

BANNED_PATTERNS = [
    r"\[إضافة جديدة\]",
    r"أعد خصيصاً لـ",
    r"الحمزة عبد العزيز",
    r"#\s*\.\.\.",
    r"//\s*TODO\b",
    r"/\*\s*omitted\s*\*/",
    r"rest of code",
    r"الأخطاء\s+الـ\s*116",
]

JSON_FENCE_RE = re.compile(r"```json\s*\r?\n([\s\S]*?)```", re.MULTILINE)


def test_all_22_templates_exist_and_are_clean() -> None:
    """All 22 prompt templates (#01-#22) must exist, be substantial, and contain zero draft/truncation artifacts."""
    assert len(EXPECTED_ALL_TEMPLATES) == 22
    for filename in EXPECTED_ALL_TEMPLATES:
        file_path = PROMPTS_DIR / filename
        assert file_path.exists(), f"Missing prompt template: {filename}"
        content = file_path.read_text(encoding="utf-8")
        assert len(content.strip()) >= 150, f"Prompt template too short: {filename}"
        for pattern in BANNED_PATTERNS:
            assert not re.search(pattern, content, flags=re.IGNORECASE), (
                f"Banned pattern '{pattern}' found in {filename}"
            )


def test_all_embedded_json_blocks_are_strictly_valid() -> None:
    """Every fenced ```json block across prompt templates (#14 and #19) must parse cleanly."""
    json_blocks_checked = 0
    for md_file in sorted(PROMPTS_DIR.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        for idx, match in enumerate(JSON_FENCE_RE.finditer(content), start=1):
            raw_json = match.group(1).strip()
            parsed = json.loads(raw_json)
            assert isinstance(parsed, (dict, list)), (
                f"JSON block #{idx} in {md_file.name} did not parse to dict/list"
            )
            json_blocks_checked += 1

    assert json_blocks_checked >= 2, "Expected at least 2 valid JSON blocks across prompt templates (#14 and #19)"


def test_template_14_example_matches_schema_and_math_invariant() -> None:
    """Template #14's Atlas invoice JSON must satisfy the schema keys and arithmetic cross-check."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    template_14 = (PROMPTS_DIR / "14-structured-json-extraction.md").read_text(encoding="utf-8")
    matches = list(JSON_FENCE_RE.finditer(template_14))
    assert len(matches) == 1, "Template #14 must contain exactly one canonical JSON example block"

    sample = json.loads(matches[0].group(1))
    required_keys = set(schema["required"])
    assert set(sample.keys()) == required_keys, (
        f"Template #14 keys mismatch schema: {set(sample.keys()) ^ required_keys}"
    )

    computed_subtotal = sum(item["qty"] * item["unit_price_minor"] for item in sample["items"])
    assert computed_subtotal == sample["subtotal_minor"]
    assert sample["subtotal_minor"] + sample["tax_minor"] == sample["printed_total_minor"]
    assert sample["math_check_passed"] is True


def test_template_19_judge_json_has_binary_verdicts() -> None:
    """Template #19 (LLM-as-Judge) must provide a valid JSON sample with binary PASS/FAIL verdicts."""
    template_19 = (PROMPTS_DIR / "19-llm-as-judge-evaluator.md").read_text(encoding="utf-8")
    matches = list(JSON_FENCE_RE.finditer(template_19))
    assert len(matches) == 1, "Template #19 must contain one canonical JSON output example"
    sample = json.loads(matches[0].group(1))
    assert sample["overall_verdict"] in {"PASS", "FAIL"}
    assert len(sample["checks"]) >= 3
    for check in sample["checks"]:
        assert set(check.keys()) == {"name", "reason", "verdict"}
        assert check["verdict"] in {"PASS", "FAIL"}


def test_template_22_architecture_council_requires_four_handoff_files() -> None:
    """Golden Template #22 must enforce Phase 1 interrogation and all 4 self-enforcing handoff files."""
    template_22 = (PROMPTS_DIR / "22-architecture-council.md").read_text(encoding="utf-8")
    for required_token in (
        "PHASE 1",
        "PHASE 2",
        "AGENTS.md",
        "docs/PRD.md",
        "docs/TASKS.md",
        ".agents/skills/audit/SKILL.md",
    ):
        assert required_token in template_22, f"Template #22 missing required element: {required_token}"


def test_appendix_a_contains_all_22_templates() -> None:
    """Arabic Appendix A must reference and include all 22 templates matching the companion repo."""
    assert APPENDIX_A_AR_PATH.exists(), "Missing book-ar/appendix-a.md"
    appendix_text = APPENDIX_A_AR_PATH.read_text(encoding="utf-8")
    for filename in EXPECTED_ALL_TEMPLATES:
        assert f"irreplaceable-os/prompts/{filename}" in appendix_text, (
            f"Appendix A missing companion repo link for {filename}"
        )
