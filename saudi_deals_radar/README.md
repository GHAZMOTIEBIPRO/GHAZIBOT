# رادار الخصومات السعودية — محرك V5

منظومة مجانية تكتشف خصومات حقيقية **50% فأكثر** في المتاجر السعودية والواجهات السعودية للمتاجر العالمية، وتتحقق من كل عرض قبل نشره. إعداد: غازي بن متعب.

## كيف يعمل
1. **اختيار المصادر تكيفيًا** (`scripts/v5/registry.mjs`): المنتجة أولًا، والمحجوبة تنتظر تراجعًا أسيًا.
2. **احترام robots.txt** وفحص كل رابط قبل طلبه (`scripts/v5/robots.mjs`، `http.mjs`). لا يُعاد طلب 401/403/429/451 ولا تُتجاوز صفحات التحقق.
3. **كشف المنصة** واختيار الموصل: Shopify JSON، WooCommerce Store API، أو JSON-LD + خرائط الموقع (`scripts/v5/adapters/`).
4. **ذاكرة أسعار** لكل وحدة (متجر + منتج + مقاس + حالة).
5. **محرك حقيقة السعر**: درجة A أو B فقط، والحد 50% بالقيمة الدقيقة — انظر `docs/PRICE_TRUTH_ENGINE.md`.
6. **نشر ذري** لـ `public/data/deals.json` و`ops-status.json` و`source-health.json`.

## الأوامر
```bash
npm test            # وحدات + End-to-End (بدون شبكة)
npm run scan        # محرك V5
npm run scan:v4     # المحرك القديم (للرجوع)
npm run serve
node scripts/build-standalone.mjs dist/saudi-deals-radar-live.html  # صفحة واحدة تقرأ البيانات الحية
```

## التشغيل الآلي (V6)
`.github/workflows/saudi-deals-radar.yml`: نبضة كل ساعة؛ كل متجر يُفحص حسب فاصله الخاص (ساعة لعروض 70%+، حتى 24 ساعة للمتاجر الهادئة، بمقدّر معدل تغير الأسعار). مهمة فحص بصلاحية قراءة فقط، ومهمة نشر منفصلة تكتب إلى:
- `deals-radar-data`: البيانات العامة (تقرؤها واجهة Vercel والصفحة المستقلة عبر raw GitHub).
- `deals-radar-state`: ذاكرة الأسعار وحالة المصادر والاكتشاف (مضغوطة).
لا تُكتب البيانات على `main`. البنية الكاملة: `docs/V6_ARCHITECTURE.md`.

## الوثائق
`docs/PROJECT_AUDIT.md` • `docs/PRICE_TRUTH_ENGINE.md` • `docs/SOURCE_REGISTRY.md` • `docs/OPEN_SOURCE_RESEARCH.md` • `docs/TEST_REPORT.md` • `docs/OMEGA_PROGRESS.md`
