---
name: eval-runner
description: Use when modifying any LLM prompt, system instruction, model choice, or structured output schema to run Tier-1 deterministic code checks, track single-variable versions, and prepare cross-model LLM-as-Judge reviews.
---

# Empirical Evaluation & Version Tracking Protocol (Atlas Commerce)

Never judge a prompt or model change by "trying it 3 times and feeling good." Follow this empirical workflow:

1. **Assemble a Balanced Test Suite (Minimum 5 Cases -> 20–50 Golden Cases):**
   - 2 normal cases representing ~80% of daily production traffic.
   - 1 edge case (very long, very short, or multi-intent input).
   - 1 malformed case (broken formatting, typos, or missing fields).
   - 1 deceptive / unanswerable case (must trigger explicit `"I don't know"` / `null` instead of hallucinating).
2. **Run Tier-1 Deterministic Code Checks First:**
   Execute the bundled Python grader before spending tokens on any `LLM-as-Judge`:
   ```bash
   python .agents/skills/eval-runner/scripts/run_eval_check.py --input path/to/cases.json --min-pass-rate 1.0
   ```
3. **Apply Calibrated Cross-Model `LLM-as-Judge` (Tier-2):**
   - Use binary `PASS/FAIL` or `1–5` rubrics (never `1–10`).
   - Require verbatim error quotation inside `<reason>` before `<scores>`.
   - Use a judge model from a different model family than the candidate model.
   - Verify `> 85%` agreement against 50 human-labeled examples before trusting the judge in CI.
4. **Enforce Single-Variable Versioning:**
   Change **exactly one variable** per version (`v1` -> `v2` -> `v3`), log pass/fail per case in your tracking table, and immediately revert any version that introduces a regression on a previously passing case.
5. **Permanent Regression Lock:** Convert every production incident into a permanent case in the Golden Dataset.
