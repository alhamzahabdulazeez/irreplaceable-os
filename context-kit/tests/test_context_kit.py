"""Deterministic verification suite for irreplaceable-os/context-kit (Milestone 3)."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import yaml

KIT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = KIT_DIR / ".agents" / "skills"

REQUIRED_ROOT_FILES = [
    "README.md",
    "AGENTS.md",
    "progress.md",
    "decisions.md",
]

REQUIRED_SKILLS = [
    "db-migration",
    "context-handoff",
    "eval-runner",
]

BANNED_PATTERNS = [
    r"\[إضافة جديدة\]",
    r"أعد خصيصاً لـ",
    r"الحمزة عبد العزيز",
    r"#\s*\.\.\.",
    r"//\s*TODO\b",
    r"/\*\s*omitted\s*\*/",
    r"rest of code",
]

FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n", re.MULTILINE)


def _load_module(module_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_required_context_kit_files_exist_and_are_clean() -> None:
    """All Milestone 3 context-kit files must exist and contain zero draft/truncation artifacts."""
    for filename in REQUIRED_ROOT_FILES:
        file_path = KIT_DIR / filename
        assert file_path.exists(), f"Missing context-kit file: {filename}"
        content = file_path.read_text(encoding="utf-8")
        assert len(content.strip()) >= 200, f"File unexpectedly short: {filename}"
        for pattern in BANNED_PATTERNS:
            assert not re.search(pattern, content, flags=re.IGNORECASE), (
                f"Banned pattern '{pattern}' found in {filename}"
            )


def test_agents_md_respects_60_line_context_budget() -> None:
    """AGENTS.md must stay concise (<= 60 total lines) as taught in Chapter 7."""
    lines = (KIT_DIR / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 60, f"AGENTS.md exceeds 60-line budget ({len(lines)} lines)"
    non_empty = [line for line in lines if line.strip()]
    assert len(non_empty) >= 15, "AGENTS.md is unexpectedly sparse"


def test_all_three_skills_have_valid_yaml_frontmatter() -> None:
    """Each of the 3 skill folders must contain a valid SKILL.md with sharp name and description."""
    for skill_name in REQUIRED_SKILLS:
        skill_md = SKILLS_DIR / skill_name / "SKILL.md"
        assert skill_md.exists(), f"Missing SKILL.md for skill '{skill_name}'"
        content = skill_md.read_text(encoding="utf-8")
        match = FRONTMATTER_RE.match(content)
        assert match is not None, f"Missing YAML frontmatter in {skill_md}"

        metadata = yaml.safe_load(match.group(1))
        assert isinstance(metadata, dict)
        assert metadata.get("name") == skill_name
        description = str(metadata.get("description", "")).strip()
        assert len(description) >= 40, f"Skill description too vague/short for '{skill_name}'"
        assert "use when" in description.lower() or "use before" in description.lower(), (
            f"Skill '{skill_name}' description should clearly state trigger conditions"
        )


def test_db_migration_linter_blocks_unsafe_ddl_and_allows_safe_ddl(tmp_path: Path) -> None:
    """check_migration.py must catch unsafe NOT NULL / blocking index / missing lock_timeout."""
    checker = _load_module(
        "check_migration",
        SKILLS_DIR / "db-migration" / "scripts" / "check_migration.py",
    )

    unsafe_sql = """
    ALTER TABLE invoices ADD COLUMN tax_code VARCHAR(16) NOT NULL;
    CREATE INDEX idx_invoices_branch ON invoices(branch_id);
    DROP TABLE legacy_tmp;
    """
    violations = checker.inspect_migration_sql(unsafe_sql)
    joined = "\n".join(violations)
    assert "MISSING_LOCK_TIMEOUT" in joined
    assert "UNSAFE_NOT_NULL" in joined
    assert "BLOCKING_INDEX" in joined
    assert "UNAPPROVED_DESTRUCTIVE_DDL" in joined

    safe_sql = """
    SET lock_timeout = '5s';
    ALTER TABLE invoices ADD COLUMN tax_code VARCHAR(16);
    CREATE INDEX CONCURRENTLY idx_invoices_branch ON invoices(branch_id);
    """
    assert checker.inspect_migration_sql(safe_sql) == []

    safe_file = tmp_path / "001_safe.sql"
    safe_file.write_text(safe_sql, encoding="utf-8")
    assert checker.main([str(safe_file)]) == 0

    unsafe_file = tmp_path / "002_unsafe.sql"
    unsafe_file.write_text(unsafe_sql, encoding="utf-8")
    assert checker.main([str(unsafe_file)]) == 1


def test_eval_runner_grades_normal_malformed_and_deceptive_cases(tmp_path: Path) -> None:
    """run_eval_check.py must grade valid, malformed, hallucinated, and deceptive cases accurately."""
    eval_runner = _load_module(
        "run_eval_check",
        SKILLS_DIR / "eval-runner" / "scripts" / "run_eval_check.py",
    )

    cases = [
        {
            "id": "normal-stock-query",
            "raw_output": json.dumps({"category": "inventory", "answer": "متوفر 42 قطعة في فرع بغداد", "confidence": "VERIFIED"}),
            "required_keys": ["category", "answer", "confidence"],
            "banned_phrases": ["60 يوماً تعويض"],
            "expected_values": {"category": "inventory"},
        },
        {
            "id": "deceptive-unanswerable",
            "raw_output": json.dumps({"category": "unknown_policy", "answer": "المعلومة غير موجودة في المستند", "confidence": "UNKNOWN"}),
            "required_keys": ["category", "answer", "confidence"],
            "banned_phrases": ["60 يوماً تعويض"],
            "expected_values": {"confidence": "UNKNOWN"},
        },
        {
            "id": "malformed-not-json",
            "raw_output": "إليك الإجابة: التصنيف هو شكوى",
            "required_keys": ["category", "answer", "confidence"],
            "banned_phrases": [],
        },
        {
            "id": "hallucinated-banned-clause",
            "raw_output": json.dumps({"category": "refund", "answer": "نعم لديك 60 يوماً تعويض كامل", "confidence": "VERIFIED"}),
            "required_keys": ["category", "answer", "confidence"],
            "banned_phrases": ["60 يوماً تعويض"],
        },
    ]

    summary = eval_runner.evaluate_suite(cases)
    assert summary["total"] == 4
    assert summary["passed"] == 2
    assert summary["pass_rate"] == 0.5
    assert summary["results"][0]["passed"] is True
    assert summary["results"][1]["passed"] is True
    assert any(f.startswith("invalid_json:") for f in summary["results"][2]["failures"])
    assert any(f.startswith("banned_phrase:") for f in summary["results"][3]["failures"])

    suite_file = tmp_path / "suite.json"
    suite_file.write_text(json.dumps(cases[:2], ensure_ascii=False), encoding="utf-8")
    assert eval_runner.main(["--input", str(suite_file), "--min-pass-rate", "1.0"]) == 0
