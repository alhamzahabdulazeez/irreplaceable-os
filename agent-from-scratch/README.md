# الوكيل البرمجي المحصّن والقابل للاستئناف (`agent-from-scratch`)

هذا المجلد هو التطبيق العملي القابل للتشغيل من **الفصل 17** لكتاب **«المهندس الذي لا يُستبدَل» (إصدار 2027)**، مبني حول مشروع **منصة «أطلس» (`Atlas Commerce`)**.

## الضمانات الهندسية والأمنية المطبّقة

1. **إلغاء `shell=True` بالكامل:** تحليل الأوامر عبر `shlex.split`، رفض جميع المحارف الخاصة للطرفية (`;`، `&&`، `||`، `|`، `$(`، `` ` ``، `>`، `<`)، وقائمة مسموحات صريحة للأوامر والوحدات (`pytest`، `git status/diff/log`، `python -m pytest/py_compile`).
2. **سجن صارم لمجلد المشروع (`Workspace Jail`):** التحقق عبر `Path.resolve().is_relative_to(workspace_root)` لصدّ هجمات الخروج من المجلد (`../`) وتصادم البادئات والروابط الرمزية (`Symlinks`).
3. **التنفيذ الدائم ونقاط الحفظ (`Durable Checkpointing`) + موافقة بشرية (`HITL`):** حفظ حالة التشغيل بعد كل خطوة في ملفات `JSON` ذرية، والتوقف تلقائياً بحالة `waiting_approval` قبل أي تعديل (`edit_file`) حتى يوافق المهندس أو يرفض عبر `resume()`.
4. **عزل الحاوية (`Dockerfile`):** تشغيل بمستخدم غير جذري (`agentuser`) مع توصية `--network=none --read-only --cap-drop=ALL`.

## تشغيل الاختبارات الآلية (بدون مفتاح API)

```bash
python -m pytest -v irreplaceable-os/agent-from-scratch
```

## التشغيل المعزول داخل `Docker`

```bash
docker build -t atlas-coding-agent irreplaceable-os/agent-from-scratch
docker run --rm --network=none --read-only --cap-drop=ALL \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m \
  -v "$(pwd)/sandbox_workspace:/workspace:rw" \
  atlas-coding-agent --workspace /workspace --checkpoints /tmp/checkpoints --help
```
