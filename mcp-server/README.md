# Atlas Commerce Read-Only MCP Server (`irreplaceable-os/mcp-server/`)

خادم `MCP` (`Model Context Protocol`) عملي ومحصّن بلغة `Python` (بصفر اعتماديات خارجية، عبر `JSON-RPC 2.0` على `stdio`) للاستعلام **للقراءة فقط** عن مخزون منصة «أطلس» (`Atlas Commerce`) وفق الجداول المقفلة في `docs/atlas_schema.md`:
`branches`، `products`، `product_variants`، و`branch_inventory`.

## الضمانات الأمنية المدمجة

- **قراءة فقط صارمة (`Read-Only`):** يفتح الاتصال بوضع `mode=ro` مع تفعيل `PRAGMA query_only = ON`، بحيث يرفض المحرك أي محاولة تعديل أو حذف (`INSERT`/`UPDATE`/`DELETE`).
- **عزل المستأجرين (`tenant_id`):** كل أداة تفرض تمرير `tenant_id` غير فارغ لمنع تسرب بيانات مستأجر آخر (`IDOR`).
- **حماية ضد حقن `SQL`:** جميع الاستعلامات مهيأة (`Parameterized`) دون أي دمج نصي.
- **احترام الحذف الناعم (`Soft Delete`):** استبعاد أي فرع أو منتج أو نسخة تحمل `deleted_at IS NOT NULL`.

## التشغيل السريع والاختبار

```bash
# 1. إنشاء قاعدة بيانات تجريبية محلية مطابقة لمخطط أطلس
python irreplaceable-os/mcp-server/atlas_mcp.py --seed --db irreplaceable-os/mcp-server/atlas_demo.sqlite3

# 2. تشغيل اختبارات الوحدة والأمان والبروتوكول
python -m pytest -q irreplaceable-os/mcp-server
```

## ربط الخادم بوكيل البرمجة (`mcp.json`)

```json
{
  "mcpServers": {
    "atlas-inventory-ro": {
      "command": "python",
      "args": [
        "irreplaceable-os/mcp-server/atlas_mcp.py",
        "--db",
        "irreplaceable-os/mcp-server/atlas_demo.sqlite3"
      ]
    }
  }
}
```
