# القالب #11: قالب محسّن الأوامر (Meta-Prompting)

- **الفصل المرتبط:** الفصل 4 (`Meta-prompting`)
- **الاستخدام:** تحويل أمر مسودة ضعيف أو متذبذب إلى قالب هندسي منضبط مع شرح أكبر نقطة تحسين.

```xml
You are a senior prompt engineer. Audit and improve the prompt below:

<prompt>
{{MY_PROMPT}}
</prompt>

Do three things in exact order:
1. List what is missing, vague, or contradictory in the original prompt (max 5 specific points).
2. Rewrite the prompt properly using: role, task, explicit constraints (including an escape hatch for uncertainty), concrete example, and strict output format.
3. Explain in 3 lines which single change will produce the biggest jump in reliability.

Write sections 1 and 3 in Arabic. Keep the rewritten prompt in section 2 in crisp English (requesting Arabic user-facing output if applicable).
```
