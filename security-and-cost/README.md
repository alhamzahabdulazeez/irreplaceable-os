# `irreplaceable-os/security-and-cost/` — الأمن العميق وهندسة الكلفة (الفصلان 23–24)

تضم هذه الوحدة التطبيقات الإنتاجية القابلة للتشغيل والاختبار للجزء السابع حول **منصة «أطلس» (`Atlas Commerce`)**:

- `dual_llm.py`: تطبيق عملي لنمط النموذج المزدوج (`Dual-LLM`) يفصل استخراج الحقول من `support_tickets.raw_message` داخل نموذج معزول بلا أدوات (`Quarantined`) عن المنسّق المميّز (`Privileged`), إضافة إلى سجل `MCPToolRegistry` لتثبيت بصمة `SHA-256` وكشف تسميم الأدوات (`Tool Poisoning`) والانقلاب الصامت (`Rug Pull`).
- `pii_redactor.py`: جدار الخصوصية (`Privacy Wall`) لحجب أرقام الهواتف (`customers.phone_e164`) والبريد الإلكتروني وبطاقات الدفع (`Luhn`) وأرقام `IBAN` ومفاتيح `API` قبل إرسال أي طلب لنموذج خارجي، مع فرض سياسة عدم الاحتفاظ (`Zero Data Retention` / `store=False`).
- `cascade_router.py`: محرك التوجيه المتدرج (`Cascade Routing`)، وباني البادئة الثابتة للتخزين المؤقت (`Prompt Caching`)، والضوابط المالية الصارمة (`FinancialGuardrails`) مع حساب التكلفة الدقيق و`TTFT`.
- `tests/test_security_cost.py`: حزمة اختبارات `pytest` تثبت صدّ هجمات حقن الأوامر وتسميم `MCP`، وحجب البيانات الشخصية، وتحقيق خفض تكلفة يفوق `5×` عبر التوجيه المتدرج و`Prompt Caching`.

## التشغيل المحلي

```bash
python -m pytest -q irreplaceable-os/security-and-cost/tests
```
