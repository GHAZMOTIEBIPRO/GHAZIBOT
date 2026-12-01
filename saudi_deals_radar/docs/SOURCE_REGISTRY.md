# سجل المصادر

## الحالة عند التدقيق
- 167 مصدرًا مسجلًا في `data/sources/part1..4.json`: 152 متجرًا مباشرًا + 15 مصدر اكتشاف (منتديات/أدلة).
- V4 كان يفحص 47 فقط؛ 105 بـ `publishAllowed:false` لم تُفحص أبدًا.
- في 319 دورة: مصدر واحد أنتج عروضًا (THE OUTNET)، و21 مصدرًا صُنّف «محظورًا» في كل دورة (التصنيف نفسه كان معيبًا — انظر `PROJECT_AUDIT.md`).

## المراتب في V5 (تُحسب من التشغيل الفعلي فقط)
| المرتبة | الشرط |
|---|---|
| discovered | مسجل ولم يُفحص بعد |
| connected | الصفحة الرئيسية أعادت 200 وليست صفحة تحدٍّ، وrobots.txt يسمح |
| working | استُخرج منه ≥1 منتج خلال 7 أيام |
| producing | أنتج ≥1 عرض مؤهل خلال 7 أيام |
| blocked | 401/403/451/429 أو صفحة تحدٍّ أو robots يمنع — تراجع أسي 12 ساعة → 14 يومًا |
| failed | مهلة/شبكة/5xx — تراجع 3 ساعات → يومين |

تُحفظ في `data/v5/source-state.json` (فرع `deals-radar-state`) مع: المنصة، الموصل، الأصل، آخر نجاح/فشل، نوع آخر استجابة، المنتجات المكتشفة/المتحققة، العروض، مؤشر خريطة الموقع.

## إضافة مصادر جديدة
ملف اختياري `data/sources/registry-v5.json` بالصيغة:
```json
{"sources":[{"source_id":"x_sa","merchant_name":"اسم المتجر","domain":"x.sa","country":"SA","platform":"auto","category":"عطور",
 "source_type":"merchant","sale_urls":["https://x.sa/collections/sale"],"outlet_urls":[],"sitemap_urls":[],"feed_urls":[],
 "shipping_to_saudi":"local","storefront_sa":false,"access_policy":"public","verified":false,"priority":70}]}
```
- `verified:false` (وكذلك الـ105 المسجلة بـ `publishAllowed:false`) = مصدر تحت الاختبار: يُفحص بأولوية أقل ويبني ذاكرة أسعار ويظهر في لوحة الحالة، **لكن لا تُنشر عروضه** حتى يتحقق المالك من توفره في السعودية ويغيّر العلامة.
- `access_policy`: `terms_forbid` أو `blocked` يمنع الفحص كليًا.
- لا يُضاف متجر بنطاق غير مؤكد. لم تُضف مصادر جديدة في هذه الجلسة لأن بيئة التطوير لا تصل إلى مواقع المتاجر للتحقق من النطاقات؛ المحرك سيختبر الـ105 المسجلة مسبقًا.

## الموصلات
| المنصة (كشف تلقائي) | الموصل |
|---|---|
| Shopify | `shopify_json` — مجموعات التخفيض من الصفحة الرئيسية ثم `sale/outlet/clearance` ثم الكتالوج |
| WooCommerce | `woo_store_api` — `on_sale=true` |
| سلة، زد، Magento، SFCC، BigCommerce، PrestaShop، OpenCart، غير معروف | `jsonld_sitemap` — صفحات التخفيض + خرائط الموقع (مؤشر تزايدي) + JSON-LD لكل منتج |
