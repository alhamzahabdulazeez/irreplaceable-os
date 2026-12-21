# القالب #13: قالب التلخيص والإجابة من مستند بلا هلوسة

- **الفصل المرتبط:** الفصل 6 (`Grounding` واقتباس الدليل قبل الجواب)
- **الاستخدام:** استخلاص إجابة أو ملخص من سياسة أو عقد أو توثيق طويل مع صفر تخمين خارج النص.

```xml
<document>
{{DOCUMENT}}
</document>

<question>
{{QUESTION_OR_SUMMARY_GOAL}}
</question>

Using ONLY the text inside <document> above:
Step 1: Inside <evidence> tags, quote verbatim up to 5 sentences from <document>
that directly support the answer. If the document does not contain the answer,
reply with exactly: "المعلومة غير موجودة في المستند" and stop immediately.
Step 2: Inside <answer> tags, write a concise Arabic answer (max 150 words)
built STRICTLY from the quotes inside <evidence>.

Rules:
- Do NOT use any outside knowledge or assumptions.
- Never invent numbers, dates, or policy clauses not present in <evidence>.
```
