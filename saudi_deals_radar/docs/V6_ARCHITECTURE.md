# بنية V6 — المشاريع الستة عشر كوحدات داخل مشروع واحد

لا مستودعات جديدة ولا اعتماديات خارجية: كل مشروع وحدة داخل `saudi_deals_radar/scripts`.

| # | المشروع | الوحدة | الحالة |
|---|---|---|---|
| 01 | Global Source Radar | `v6/discovery.mjs` — فهرس Common Crawl (zid.store، salla.sa، ‎.com.sa، ‎.sa) بحد استعلامين لكل دورة، وروابط مجتمعات العروض، وطابور فحص | CODED + TESTED |
| 02 | Saudi Commerce Map | `commerceMap()` → `public/data/commerce-map.json` (المتحقق منها بالاسم، والباقي بالعدّ) | CODED + TESTED |
| 03 | Universal Extractor | `v5/platform.mjs` + `v5/adapters/{shopify,woocommerce,jsonld}.mjs` | CODED + TESTED |
| 04 | Price Truth V2 | `v5/price-truth.mjs` — نافذة مراقبة صادقة، تغطية واكتمال، عزل 90%+ لأول رصد | CODED + TESTED + عدائي |
| 05 | Price Memory | `v5/price-memory.mjs` — هوية لكل متجر/منتج/متغير/حالة/بائع، أسعار المخزون المتوفر فقط | CODED + TESTED |
| 06 | Outlet Hunter | صفحات التخفيض أولًا في كل الموصلات، وعروض 70%+ تُعاد كل ساعة | CODED |
| 07 | Community Radar | روابط المتاجر من صفحات مصادر الاكتشاف → مرشحون → تحقق من المتجر نفسه | CODED + TESTED (محاكاة) |
| 08 | Seasonal Intelligence | `v6/seasons.mjs` — هجري (أم القرى) وميلادي؛ يرفع وتيرة الفحص فقط | CODED + TESTED |
| 09 | Shipping Intelligence | حالة المتجر + واجهة سعودية + صفحة سياسة الشحن؛ العالمي بلا واجهة سعودية لا يُنشر | CODED (جزئي) |
| 10 | Product Knowledge Graph | `matchKey` بـ GTIN أو علامة+MPN+حجم فقط، وأرخص متجر متحقق مع البدائل | CODED |
| 11 | Autonomous Store Verification | `v6/verify-store.mjs` — 8 حالات، قائمة مراجعة منفصلة | CODED + TESTED |
| 12 | Self-Healing | سلسلة موصلات بديلة (Shopify→JSON-LD، Woo→JSON-LD)، تصنيف دقيق للأعطال، تراجع أسي، إيقاف بعد 8 إخفاقات | CODED (بدون توليد إصلاحات آلي) |
| 13 | Deal Quality Auditor | `v6/auditor.mjs` — عينة كل دورة من المتجر نفسه؛ التغير يُزال ويُعزل | CODED + TESTED |
| 14 | Real-Time Deal Radar | `nextIntervalMs`: ساعة لعروض 70%+، ساعتان للمنتجة | CODED + TESTED |
| 15 | Resource Optimizer | فواصل تكيفية لكل مصدر، 25% من الخانات للاستكشاف، ميزانية زمنية، طوابير لكل مضيف | CODED + TESTED |
| 16 | Data Forensics | `forensics` في `ops-status.json`: مخرجات المصادر، المتصل بلا منتجات حسب المنصة، قمع المنتجات، الأبطأ | CODED |

## تدفق الدورة (كل ساعة)
1. استعادة الحالة (`deals-radar-state`) وآخر بيانات منشورة (`deals-radar-data`).
2. اختيار المصادر المستحقة فقط + حصة استكشاف.
3. لكل متجر: robots → الصفحة الرئيسية → تحقق المتجر → كشف المنصة → الموصل → ذاكرة السعر → Price Truth.
4. اكتشاف مصادر جديدة بما تبقى من الوقت.
5. المدقق يعيد فحص عينة من العروض المحتفظ بها.
6. دمج، إزالة التكرار، بوابة نشر (`validate-output.mjs`)، نشر إلى `deals-radar-data`، حفظ الحالة.

## قنوات البيانات
- `https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/deals-radar-data/deals.json` (CORS مفتوح، تخزين مؤقت قرابة 5 دقائق).
- الواجهتان (Vercel وchatgpt.site) تقرآن منها، ثم من النسخة المحلية، ثم من آخر نسخة محفوظة في المتصفح مع تنبيه صريح.
- لم تعد البيانات تُكتب على `main`، فلا نشر Vercel كل ساعة، ولا تضخم في سجل `main`.

## ما لم يُبنَ (بأمانة)
- Conditional requests (ETag/Last-Modified) وSitemap diffing: غير مطبقة بعد.
- خلاصات المنتجات وشبكات العمولة: لم تُضف لعدم وجود موافقة على شروطها، ولأن الروابط التابعة ممنوعة.
- توليد إصلاحات الموصلات بالذكاء الاصطناعي: غير مطبق.
