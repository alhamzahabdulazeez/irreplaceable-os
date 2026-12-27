# context-kit — حزمة هندسة السياق والتقييم القياسية (إصدار 2027)

تطبّق هذه الحزمة جميع مبادئ **الجزء الثالث (الفصلان 7 و8)** من كتاب **المهندس الذي لا يُستبدَل** للمؤلف **الحمزه فارس عبدالعزيز** (`Alhamzah Faris Abdulazeez`) على المشروع الموحّد **منصة «أطلس» (`Atlas Commerce`)**.

## مكونات الحزمة (المرحلة الأولى — الجزء 3)

| الملف / المجلد | الدور الهندسي |
| :--- | :--- |
| `AGENTS.md` | دستور المشروع المختصر (< 60 سطراً): أوامر التحقق، القيود الحرجة، والإحالات للوثائق والمهارات. |
| `progress.md` | ملف استمرارية الجلسات الذي يُحدَّث قبل كل `/compact` أو `/clear` لضمان تسليم سلس لأي وكيل جديد. |
| `decisions.md` | سجل القرارات المعمارية (`Architecture Decision Records — ADRs`) لمنع تراجع الوكلاء عن قرارات معتمدة. |
| `.agents/skills/db-migration/` | مهارة الترحيل الآمن لقاعدة البيانات (`SKILL.md` + `checklist.md` + `scripts/check_migration.py`). |
| `.agents/skills/context-handoff/` | مهارة إغلاق الجلسة وضغط السياق المنضبط (`SKILL.md`). |
| `.agents/skills/eval-runner/` | مهارة تنفيذ التقييمات الحتمية وجدول التتبع (`SKILL.md` + `scripts/run_eval_check.py`). |
| `docs/PRD.md` | وثيقة المتطلبات القياسية لمنصة «أطلس» (`MoSCoW`، شروط القبول، وقسم «خارج النطاق»). |
| `docs/TASKS.md` | خطة المعالم الرأسية الذرية بدءاً من المعلم صفر (`Milestone 0 verify`). |
| `docs/ui-guidelines.md` | دليل الواجهات العربية `RTL`، وقاعدة الألوان `60-30-10`، والحالات الخمس الإلزامية. |
| `tests/test_context_kit.py` | اختبارات `pytest` تتحقق من سلامة الميزانية، وترويسات `YAML`، وسكربتات الفحص. |
| `tests/test_part4_assets.py` | اختبارات المخطط المقفل (`docs/atlas_schema.md`)، ووثائق الحزمة، وحساب الفاتورة المقفلة ومكافحة `.skip`. |

> **ملاحظة التوسع التدريجي:** ستُضاف مهارة التدقيق المتقاطع `.agents/skills/audit/SKILL.md` وخادم `MCP` في الجزء الخامس.

## خريطة التوافق مع أدوات 2027

| الأداة / البيئة | ملف القواعد الدائم | مجلد المهارات |
| :--- | :--- | :--- |
| `Antigravity` / `Codex` | `AGENTS.md` | `.agents/skills/` |
| `Claude Code` | `CLAUDE.md` | `.claude/skills/` |
| `Gemini CLI` | `GEMINI.md` أو `AGENTS.md` | `.agents/skills/` |
| `Cursor` | `.cursor/rules/` (و`AGENTS.md`) | `.cursor/rules/` |

## تشغيل الاختبارات والسكربتات محلياً

```bash
python -m pytest irreplaceable-os/context-kit/tests -q
```
