# القالب #04: قالب تحويل المتطلبات إلى خطة تنفيذ

- **الفصل المرتبط:** الفصل 3 و4 (`Plan Before Execute`)
- **الاستخدام:** تحويل متطلبات واضحة إلى خطة بناء مرتّبة التبعيات قبل كتابة أي كود.

```xml
<requirements>
{{REQUIREMENTS}}
</requirements>

Produce a concrete implementation plan with these five sections in order:
1. Components: what gets built, one line each.
2. Data model: core entities, key fields, and their relationships.
3. Build order: what must exist before what, and why.
4. Risks: what is most likely to go wrong, ranked by severity.
5. Open questions: what must be answered before writing code.

Think through all dependencies inside <thinking> tags first.
Plan only — do NOT write implementation code.
Output in Arabic except entity, table, and field names.
```
