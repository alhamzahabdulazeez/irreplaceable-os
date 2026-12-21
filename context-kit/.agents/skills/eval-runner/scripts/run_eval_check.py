"""Tier-1 deterministic evaluation grader for structured LLM outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def grade_deterministic(
    raw_output: str,
    required_keys: set[str],
    banned_phrases: list[str],
    max_chars: int = 1200,
    expected_values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Tier-1 deterministic code grader for structured JSON responses."""
    failures: list[str] = []
    if len(raw_output) > max_chars:
        failures.append(f"length_exceeded:{len(raw_output)}>{max_chars}")

    try:
        parsed = json.loads(raw_output)
    except json.JSONDecodeError as exc:
        failures.append(f"invalid_json:{exc.msg}")
        lower_raw = raw_output.lower()
        for phrase in banned_phrases:
            if phrase.lower() in lower_raw:
                failures.append(f"banned_phrase:{phrase}")
        return {"passed": False, "failures": failures}

    decoded_text = json.dumps(parsed, ensure_ascii=False).lower()
    searchable = f"{raw_output.lower()}\n{decoded_text}"
    for phrase in banned_phrases:
        if phrase.lower() in searchable:
            failures.append(f"banned_phrase:{phrase}")

    if not isinstance(parsed, dict):
        failures.append("root_not_object")
        return {"passed": False, "failures": failures}

    missing = sorted(required_keys - set(parsed.keys()))
    if missing:
        failures.append(f"missing_keys:{','.join(missing)}")

    if expected_values:
        for key, expected in expected_values.items():
            actual = parsed.get(key)
            if actual != expected:
                failures.append(f"value_mismatch:{key}={actual!r}!={expected!r}")

    return {"passed": len(failures) == 0, "failures": failures}


def evaluate_suite(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate a list of deterministic test cases and compute overall pass rate."""
    results: list[dict[str, Any]] = []
    passed_count = 0

    for idx, case in enumerate(cases, start=1):
        case_id = str(case.get("id", f"case-{idx}"))
        grade = grade_deterministic(
            raw_output=str(case.get("raw_output", "")),
            required_keys=set(case.get("required_keys", [])),
            banned_phrases=list(case.get("banned_phrases", [])),
            max_chars=int(case.get("max_chars", 1200)),
            expected_values=case.get("expected_values"),
        )
        if grade["passed"]:
            passed_count += 1
        results.append({"id": case_id, **grade})

    total = len(cases)
    pass_rate = (passed_count / total) if total > 0 else 0.0
    return {
        "total": total,
        "passed": passed_count,
        "pass_rate": round(pass_rate, 4),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for running Tier-1 deterministic checks on a JSON suite."""
    parser = argparse.ArgumentParser(description="Run Tier-1 deterministic LLM eval checks.")
    parser.add_argument("--input", required=True, help="Path to JSON file containing a list of eval cases.")
    parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=1.0,
        help="Minimum required pass rate between 0.0 and 1.0 (default: 1.0).",
    )
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"ERROR: Eval cases file not found: {input_path}", file=sys.stderr)
        return 2

    cases = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        print("ERROR: Eval cases JSON must be a non-empty list.", file=sys.stderr)
        return 2

    summary = evaluate_suite(cases)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["pass_rate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    raise SystemExit(main())
