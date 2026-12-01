# دراسة التقنيات مفتوحة المصدر — قرار V5

**نطاق هذه الجلسة بأمانة:** التقييم أدناه مبني على وثائق المشاريع المعروفة وتراخيصها كما هي معروفة حتى منتصف 2026، **ولم يُعد التحقق من نشاط كل مستودع وترخيصه مباشرة في هذه الجلسة**. لم يُنسخ أي كود خارجي، ولم تُضف أي اعتمادية. قبل دمج أي مشروع يلزم التحقق الحي وفق سياسة `AGENTS.md`.

## القرار
المحرك بقي **بلا اعتماديات** (Node 22 فقط) لأن:
1. أكبر مكسب جاء من واجهات المنصات العامة نفسها: Shopify (`/products.json`) وWooCommerce Store API وschema.org — بيانات منظمة لا تحتاج إطار زحف.
2. مشغل GitHub المجاني ووقت 45 دقيقة؛ تشغيل متصفح لكل متجر مكلف ولا يحل الحجب الحقيقي (ولا يجوز تجاوزه).
3. المطابقة تتم بمعرفات قوية فقط (GTIN/MPN)، فلا حاجة لمطابقة نصية تقريبية الآن.

## السجل
| المشروع | الترخيص (المعروف) | الاستخدام المحتمل | القرار |
|---|---|---|---|
| Crawlee (JS/Python) | Apache-2.0 | طوابير زحف، تدوير، Playwright | مؤجل — المحرك الحالي يغطي الحاجة |
| Scrapy / scrapy-playwright | BSD-3 / BSD-3 | زحف واسع بلغة Python | غير مطلوب |
| Playwright | Apache-2.0 | صفحات SPA (نمشي، نون) | موجود في المستودع؛ مرشح P3 بشرط robots والشروط |
| Puppeteer | Apache-2.0 | مثل Playwright | مكرر |
| Cheerio / Beautiful Soup / Selectolax | MIT | تحليل HTML | غير مطلوب (JSON-LD + JSON APIs) |
| extruct | BSD-3 | استخراج JSON-LD/Microdata/RDFa | المفهوم مطبق أصليًا في `adapters/jsonld.mjs` |
| Crawl4AI | Apache-2.0 مع شرط إسناد (يحتاج مراجعة) | استخراج بالذكاء الاصطناعي | لا — كلفة وعدم حتمية |
| ChangeDetection.io | Apache-2.0 | مراقبة تغير الصفحات | المفهوم مطبق عبر ذاكرة الأسعار |
| Meilisearch | MIT | بحث فوري | لاحقًا عند تجاوز آلاف العروض |
| Typesense | GPL-3.0 | بحث | لا — ترخيص |
| DuckDB / SQLite | MIT / ملكية عامة | تحليل التاريخ السعري | مرشح عند تجاوز ذاكرة JSON حجم 20MB |
| PostgreSQL / Valkey / BullMQ / Temporal | PostgreSQL / BSD-3 / MIT / MIT | قواعد وطوابير | لا — تحتاج خادمًا دائمًا (تكلفة) |
| Airflow / Dagster / Prefect | Apache-2.0 | تنسيق مهام | لا — GitHub Actions يكفي |
| n8n | Sustainable Use (ليس OSI) | أتمتة | لا |
| Uptime Kuma / Prometheus / OpenTelemetry | MIT / Apache-2.0 / Apache-2.0 | مراقبة | لا — `ops-status.json` يغطي الحاجة مجانًا |
| Grafana / SearXNG | AGPL-3.0 | لوحات / بحث وصفي | لا — ترخيص AGPL |
| RapidFuzz / Splink | MIT | مطابقة تقريبية | لاحقًا للمطابقة بين المتاجر، لا للدمج التلقائي |
| Hypothesis / Zod / Pydantic | MPL-2.0 / MIT / MIT | اختبارات/تحقق مخطط | التحقق مطبق في خطوة «Validate outputs» |
| Weblate | GPL-3.0 | تعريب | غير مطلوب (الواجهة عربية أصلًا) |

## ما يُبحث لاحقًا (P3)
- خلاصات المنتجات المصرح بها (Google Merchant feeds العامة، برامج الشركاء الرسمية) — تتطلب موافقة على أي روابط عمولة، وهي ممنوعة حاليًا.
- واجهات Salla وZid العامة للمتاجر (إن وُجدت ووثّقت شروطها).
