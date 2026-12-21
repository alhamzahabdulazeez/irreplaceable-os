# القالب #18: قالب تحليل ما بعد الحادثة بدون لوم (Blameless Postmortem)

- **الفصل المرتبط:** الفصل 21 و22 (ثقافة التعلم الهندسي وتحويل الحوادث لاختبارات دائمة)
- **الاستخدام:** تشريح أي حادثة إنتاجية لتحديد السبب النظامي الجذري وإضافة ضابط آلي يمنع تكرارها دون لوم الأفراد.

```markdown
# Postmortem: [Incident Title — 2027-MM-DD]

- **Severity & Impact:** [Who was affected, exact duration, financial or SLA impact]
- **Timeline (UTC):** [Detection -> Containment -> Mitigation -> Full Recovery]
- **Root Cause:** [The systemic engineering cause, NOT the surface trigger or individual]
- **What Went Well:** [Alerts, backups, rollbacks, or guardrails that worked]
- **What Went Badly:** [Missing tests, blind spots, or delayed detection]
- **Action Items:**
  - [Owner | Due Date | Permanent guardrail, verify check, or new golden eval case]
- **Blameless Rule:** Focus strictly on systems, contracts, and automated gates — never on blaming individuals.
```
