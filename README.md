# irreplaceable-os — المستودع المرافق لكتاب «المهندس الذي لا يُستبدَل» (إصدار 2027)

[![Verification CI](https://github.com/alhamzahabdulazeez/irreplaceable-os/actions/workflows/ci.yml/badge.svg)](https://github.com/alhamzahabdulazeez/irreplaceable-os/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/pytest-56%2F56%20passing-brightgreen)](#البدء-السريع-بعد-استنساخ-المستودع)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](#البدء-السريع-بعد-استنساخ-المستودع)
[![MCP](https://img.shields.io/badge/MCP-2025--06--18-gold)](mcp-server/atlas_mcp.py)
[![OWASP Agentic](https://img.shields.io/badge/OWASP%20Agentic-2026-crimson)](security-and-cost/dual_llm.py)

مرحباً بك في المستودع الهندسي المرافق لكتاب **المهندس الذي لا يُستبدَل: دستور بناء الأنظمة وقيادة وكلاء الذكاء الاصطناعي** للمؤلف **الحمزه فارس عبدالعزيز** (`Alhamzah Faris Abdulazeez`).

> **احصل على الإصدار التجاري الكامل (209 صفحات • 27 فصلاً • 8 مناورات إنتاجية • 22 قالباً):** [شراء النسخة الكاملة من المتجر الرسمي ($15 عرض الإطلاق)](https://payhip.com/b/OcWhw) • [صفحة المتجر الكاملة](https://payhip.com/AlhamzahFarisAbdulazeez)

**المحاور الهندسية:** `هندسة السياق (AGENTS.md / SKILL.md)` • `وكلاء البرمجة المحصّنون (HITL / Docker)` • `خوادم MCP` • `البحث العربي الهجين (RAG + pgvector + RRF)` • `بوابات التقييم (promptfoo CI)` • `أمن الوكلاء (OWASP Agentic 2026 / Dual-LLM / PII)` • `هندسة الكلفة (Cascade Routing)`

هذا المستودع هو الجزء التطبيقي القابل للتشغيل من الكتاب، ومبني حول المشروع الموحّد **منصة «أطلس» (`Atlas Commerce`)** لإدارة المخزون والفوترة متعددة الفروع ودعم العملاء بالذكاء الاصطناعي.

---

## البدء السريع (بعد استنساخ المستودع)

1. **المتطلبات:** `Python 3.11+`، `pytest`، `PyYAML`، و`Git`.
2. **تحقّق من عمل جميع وحدات المستودع محلياً في ثوانٍ (دون مفاتيح API خارجية):**
   ```bash
   python -m pytest -q
   ```
3. **انسخ قالب سجل الدروس إلى جذر مشروعك وابدأ التوثيق من اليوم الأول:**
   ```bash
   cp lessons-template.md /path/to/your-project/lessons.md
   ```
4. **مخطط بيانات منصة «أطلس» المقفل (`13` جدولاً):** متاح مباشرةً داخل [`context-kit/docs/atlas_schema.md`](context-kit/docs/atlas_schema.md).

---

## خريطة وحدات المستودع (الأجزاء 1–8)

يُبنى هذا المستودع تدريجياً عبر أجزاء الكتاب الثمانية وفق المعمارية التالية:

| المجلد / الملف | الوصف الهندسي | الجزء المرتبط | الحالة |
| :--- | :--- | :--- | :--- |
| `lessons-template.md` | قالب `lessons.md` الجاهز لتوثيق أخطاء النماذج، ومصفوفة التوجيه، وقرارات `ADR`. | الجزء الأول (الفصل 1–2) | متاح الآن |
| `prompts/` | **22 قالباً هندسياً جاهزاً** للنسخ والتطبيق المباشر (بما فيها القالب `#22`: مجلس المعمارية). | الجزء الثاني والثامن | متاح الآن ومكتمل (`#01`–`#22`) |
| `context-kit/` | حزمة السياق والتسليم الذاتية (`AGENTS.md`، `progress.md`، `decisions.md`، `docs/PRD.md`، `docs/TASKS.md`، `docs/ui-guidelines.md`، و4 مهارات بما فيها `/audit`). | الجزء الثالث والرابع والخامس | متاح الآن ومكتمل |
| `mcp-server/` | خادم `MCP` عملي للقراءة فقط يستعلم عن مخزون منصة «أطلس» مع اختبارات `pytest`. | الجزء الخامس (الفصل 15) | متاح الآن |
| `agent-from-scratch/` | وكيل برمجة محصّن بلغة `Python` (`shlex.split`، عزل المسارات، `Checkpointing/HITL`، `Dockerfile`، واختبارات أمان). | الجزء السادس (الفصل 17) | متاح الآن ومختبر |
| `rag-hybrid/` | وحدة تطبيع اللغة العربية (`normalize_arabic.py`) والبحث الهجين (`pgvector` + `BM25` + `RRF`) ومقاييس الدقة. | الجزء السادس (الفصل 19) | متاح الآن ومختبر |
| `evals/` | إعدادات `promptfooconfig.yaml` ومجموعة الاختبار الذهبية وبوابة `GitHub Actions`. | الجزء السابع (الفصل 22) | متاح الآن ومختبر |
| `security-and-cost/` | أنماط الدفاع المزدوج (`dual_llm.py`) وحجب البيانات الحساسة (`pii_redactor.py`) والتوجيه المتدرج (`cascade_router.py`). | الجزء السابع (الفصل 23–24) | متاح الآن ومختبر |

---

## قاعدة التشغيل والانضباط الهندسي

- لا تنسخ أي قالب أو كود إلى بيئة الإنتاج دون تشغيل اختباراته وتكييفه مع قيود مشروعك.
- حافظ على تحديث `lessons.md` باستمرار؛ فكل خطأ تكتشفه اليوم يتحول غداً إلى قاعدة في `AGENTS.md` وحالة اختبار دائمة في `evals/`.
