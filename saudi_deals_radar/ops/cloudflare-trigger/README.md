# مُشغِّل مستقل كل ساعة (Cloudflare Workers Cron — مجاني)

الغرض: تشغيل رادار الخصومات كل ساعة دون الاعتماد على مواعيد GitHub أو بقاء مشغّل GitHub ينتظر أو نشاط مشاريع أخرى.
المُشغِّل يتحقق أولًا: إذا كان هناك تشغيل جارٍ أو تشغيل بدأ قبل أقل من 50 دقيقة فلا يفعل شيئًا، وإلا يطلق `saudi-deals-radar.yml` على `main`.

## خطوات المالك (مرة واحدة)
1. **إنشاء مفتاح GitHub محدود** (Fine-grained personal access token):
   GitHub ← Settings ← Developer settings ← Fine-grained tokens ← Generate new token
   - Repository access: **Only select repositories** ← `GHAZMOTIEBIPRO/GHAZIBOT`
   - Permissions ← Repository permissions ← **Actions: Read and write** فقط (لا شيء غيره)
   - مدة الصلاحية: سنة مثلًا (ضع تذكيرًا بالتجديد).
2. **حساب Cloudflare مجاني** إن لم يكن موجودًا.
3. **نشر العامل** من هذا المجلد: `npx wrangler deploy`
4. **حفظ المفتاح سرًّا**: `npx wrangler secret put GITHUB_TOKEN` ثم الصق المفتاح (لا يظهر بعد الحفظ، ولا يوضع في المستودع أو المحادثة).

## الحدود (موثقة من صفحات Cloudflare الرسمية في 2026-12-04)
- الخطة المجانية: 100,000 طلب يوميًا، 5 مشغلات Cron للحساب، 10 مللي ثانية CPU لكل تشغيل.
- تغييرات الجدولة قد تستغرق حتى 15 دقيقة لتسري. لا إعادة محاولة تلقائية من Cloudflare؛ العامل يعيد المحاولة مرة عند خطأ 5xx.

## ماذا يحدث لو تسرّب المفتاح؟
يستطيع من يملكه تشغيل أو إلغاء تشغيلات Actions في هذا المستودع فقط، ولا يستطيع تعديل الكود. ألغِه فورًا من صفحة المفاتيح.

## الإيقاف
احذف العامل من لوحة Cloudflare، أو ألغِ المفتاح. سلسلة GitHub الحالية (الإيقاع + الحارس) تبقى تعمل كما هي.
