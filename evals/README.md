# `irreplaceable-os/evals/` — بوابة التقييمات الإنتاجية (`Evals & LLMOps` — الفصل 22)

تحتوي هذه الوحدة على البنية الإنتاجية الكاملة لتقييم مساعد دعم عملاء **منصة «أطلس» (`Atlas Commerce`)** ومنع التراجع الصامت عند تعديل الأوامر أو تبديل النماذج:

- `prompts/atlas_support_v1.txt`: الأمر المُدار ككود (`Prompt-as-Code`) بإصدار صريح ومخطط `JSON` مطابق لأعمدة `support_tickets`.
- `golden_dataset.json`: **10 حالات اختبار ذهبية** تغطي الاستفسارات الطبيعية، واللهجتين العراقية والخليجية، وأكواد `SKU` الدقيقة، والأسئلة خارج النطاق (`UNKNOWN`)، وهجمات حقن الأوامر المباشرة وسرقة `System Prompt`.
- `promptfooconfig.yaml`: إعداد `promptfoo` فعلي بنسخ نماذج مثبّتة (`Pinned Snapshots`)، ودعم بوابة النماذج (`MODEL_GATEWAY_URL`) لمقاومة احتكار المزوّدين، ومُقيّم `LLM-as-Judge` من مزوّد مختلف بعتبة `0.95`.
- `eval-gate.yml` و`.github/workflows/eval-gate.yml`: مسار `GitHub Actions` يمنع دمج أي `Pull Request` إذا هبط معدل النجاح عن `95%` أو تراجع أكثر من `2%` عن خط الأساس.
- `tests/test_evals.py`: اختبارات `pytest` حتمية تتحقق من سلامة المجموعة الذهبية وتثبيت إصدارات النماذج ومنطق بوابة التراجع محلياً دون الحاجة لمفاتيح `API`.

## التشغيل المحلي

```bash
# 1. التحقق الحتمي من الملفات وبوابة التراجع (بدون مفاتيح API)
python -m pytest -q irreplaceable-os/evals/tests

# 2. تشغيل التقييم الحي عبر promptfoo عند توفر المفاتيح
cd irreplaceable-os/evals
npx promptfoo@0.114.0 eval -c promptfooconfig.yaml
```
