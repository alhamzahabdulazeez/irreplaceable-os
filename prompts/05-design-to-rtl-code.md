# القالب #05: قالب تحويل تصميم أو صورة إلى كود RTL احترافي

- **الفصل المرتبط:** الفصل 5 (هندسة الأوامر متعددة الوسائط) والفصل 11 (هندسة الواجهات العربية)
- **الاستخدام:** تحويل رسم يدوي (`Wireframe`) أو لقطة تصميم إلى مكوّن واجهة جاهز للإنتاج بدعم عربي كامل.

```text
You are a senior frontend UI/UX engineer. Convert the attached design/wireframe
into a production-ready component using {{STACK: e.g., React + TypeScript + Tailwind CSS}}.

Requirements:
- Full Arabic RTL support using CSS logical properties ONLY (ms-/me-/ps-/pe-, text-start/text-end).
- Isolate numbers, emails, SKUs, and codes inside dir="ltr".
- Implement ALL 5 UI states explicitly:
  1. Ideal (populated data)
  2. Empty (helpful empty state + action)
  3. Loading (skeleton placeholders)
  4. Error (clear Arabic error message + retry button)
  5. Overflow (safe text truncation without breaking layout)
- Mobile-first responsive layout, 8px spacing scale, single clear Primary CTA.
- Do NOT invent features absent from the design. Use clean placeholders for missing images.

Output the complete runnable component code followed by brief Arabic RTL engineering notes.
```
