# سجل بحث المصادر المفتوحة — الإصدار 6
## محرك خصومات سعودي بلا ميزانية (Node 22 بلا تبعيات، GitHub Actions كل ساعة)

- **تاريخ التحقق لكل الصفوف:** 2026-12-01
- **النطاق:** الزواحف الشاملة للتجارة الإلكترونية، وجدولة إعادة الزيارة، ومطابقة المنتجات، والمستخرجات ذاتية الإصلاح، وتتبّع تاريخ الأسعار، وكشف الخصومات الوهمية، واكتشاف متاجر Shopify وسلة وزد، وتطبيع المنتجات العربية.
- **القاعدة:** كل صف فيه رابط مصدر. أي معلومة لم أقرأها من الصفحة الحية اليوم معلَّمة بـ **غير متحقق**.
- **لم يُعدَّل أي ملف في المستودع.**

---

## 0) منهجية التحقق والقيود (مهم لقراءة الجداول)

| البند | ما حدث فعلًا | الأثر |
|---|---|---|
| GitHub REST API (`gh api` و`curl api.github.com`) | محجوب في هذه الجلسة (403 من الوكيل) | قرأت النجوم والترخيص والقضايا من صفحة المستودع الحية عبر WebFetch. **تاريخ آخر commit لا يظهر في الصفحة المقروءة**، لذلك يُعلَّم «غير متحقق» ما لم يتوفر من مصدر آخر |
| PyPI JSON (`pypi.org/pypi/<pkg>/json`) وnpm Registry | متاحان من الصدفة | **تواريخ الإصدارات والتبعيات الأساسية في الجداول مأخوذة من السجلين مباشرة**، وهي أدق مصدر للنشاط هنا |
| GitLab وCodeberg وcrt.sh وHugging Face API وwebdatacommons من الصدفة | محجوبة (403). وcrt.sh يمنع WebFetch أيضًا (robots) | بحث CT عن نطاقات المتاجر **غير متحقق** |
| `commits.atom` و`releases.atom` على GitHub | ممنوعة بـ robots | — |
| صفحة `/security` على GitHub | مقروءة لـ changedetection.io وcrawl4ai | الثغرات مذكورة بالمعرّف GHSA |
| عدد المساهمين | لا يظهر غالبًا في الصفحة المقروءة | **غير متحقق** ما لم يُذكر |

---

## 1) سجل الاستعلامات (متعدد اللغات)

| # | الاستعلام | اللغة | الحصيلة المفيدة |
|---|---|---|---|
| 1 | `Cho Garcia-Molina "Estimating frequency of change" estimator formula` | EN | ورقة Grimes/Ford/Tassone (Google) التي تنقل المقدّر حرفيًا، وأوراق Avrachenkov على arXiv |
| 2 | `WDC Products benchmark product matching Web Data Commons` | EN | arXiv 2301.09521 وصفحة WDC Products |
| 3 | `价格追踪 爬虫 github 京东 历史价格 开源` | ZH | gitee epsos/pc_price_tracker وStrongc/pc-jd (قيمتهما ضعيفة) |
| 4 | `мониторинг цен парсер github open source` | RU | rustyJ4ck/YMon (قيمته ضعيفة)، ومقالات Habr |
| 5 | `Preisverlauf Crawler github Preisüberwachung open source` | DE | spyfly/preiswecker (يعتمد على API ‏geizhals) |
| 6 | `価格追跡 スクレイピング github オープンソース 価格推移` | JA | مقالات تجارية فقط، **ولا مستودع ياباني مفتوح ذو قيمة** |
| 7 | `تتبع الأسعار متجر github سلة زد مفتوح المصدر` | AR | تطبيقات Shopify مدفوعة فقط، **ولا مشروع عربي مفتوح لتتبع أسعار سلة/زد** |
| 8 | `Salla developer docs merchant API products` / `api.salla.dev/store/v1` | EN | docs.salla.dev (llms.txt وList Products وRate limiting) |
| 9 | `Zid developer API docs products storefront` | EN | docs.zid.sa (llms.txt وList Products) |
| 10 | `discover Shopify stores certificate transparency myshopify.com crt.sh` | EN | خدمات Apify مدفوعة. لا طريقة مفتوحة موثقة. **دليل DNS من Shopify أنفع** |
| 11 | `Omnibus directive prior price ... fake discount study` | EN | بيان المفوضية الأوروبية في 2026-03-26، وLipowska 2025 |
| 12 | `fictitious reference price detection ... arXiv` | EN | ورقة KDD'25 LLM4ECommerce (فيها مكونات إحصائية قابلة للنقل)، وHBS Ngwe |
| 13 | `Scrapling adaptive scraping relocate elements` | EN | مستودع Scrapling ووثائقه، والكود المصدري لدالة التشابه |
| 14 | `open source camelcamelcamel alternative self-hosted` | EN | clucraft/PriceGhost |
| 15 | `Arabic e-commerce product title dataset normalization` | EN | ACL ArabicNLP 2023، وOSACT 2026، وبيانات HF عربية مترجمة آليًا |
| 16 | `Kolobov "Staying up to date with online content changes"` | EN | NeurIPS 2019، **صيغة جدولة مغلقة** |
| 17 | `Shopify Ajax API product .js products.json` | EN | shopify.dev (Ajax Product API) |
| 18 | `Shopify connect third-party domain A record` | EN | help.shopify.com: ‏23.227.38.65 و`shops.myshopify.com` |
| 19 | `Google Search Central sitemaps lastmod ...` | EN | مدونة Google في يونيو 2023 (lastmod وإيقاف ping) |
| 20 | `Mathur "Dark Patterns at Scale"` | EN | arXiv 1907.07032 |

---

## 2) جداول المرشحين (27 مرشحًا متحققًا)

**مفتاح «الملاءمة»:** ✅ = فكرة قابلة للنقل بسهولة إلى JS أصلي، و⚠️ = مرجع فقط أو ترخيصه يمنع نسخ الكود، و❌ = لا يُضاف (ثقيل أو خطير).
> كلمة «تبعيات أساسية» تعني `requires_dist` في PyPI أو `dependencies` في npm بدون الإضافات الاختيارية.

### 2.1 الزواحف الشاملة والاستخراج

| # | المشروع | المصدر | الترخيص | آخر إصدار (من السجل) | النشاط (الصفحة الحية) | أمن | وزن التبعيات | الملاءمة | تاريخ التحقق |
|---|---|---|---|---|---|---|---|---|---|
| 1 | changedetection.io | https://github.com/dgtlmoon/changedetection.io و https://pypi.org/project/changedetection.io/ | Apache-2.0 | v0.71.1، ‏2026-11-30 (PyPI). صفحة Releases على GitHub أظهرت 0.60.5 «14 Sep» (تعارض في العرض، والمرجع هو PyPI) | ‏35.5k نجمة، 2.2k تفرع، 325 قضية مفتوحة، 63 PR، 2,694 commit. المساهمون: غير متحقق | **ثغرات منشورة كثيرة في 2026**، منها GHSA-jmrh-xmgh-x9j4 (تجاوز مصادقة، حرجة، 2026-04-04)، وGHSA-6fmw-82m7-jq6p (قراءة ملفات عبر XPath، حرجة)، وGHSA-gwph-fp79-379w (تجاوز حماية SSRF، عالية، 2026-08-20). المصدر: https://github.com/dgtlmoon/changedetection.io/security | ثقيل: 70 تبعية أساسية (Flask وغيره)، Python ≥3.11 | ✅ للفكرة فقط: استخراج السعر والتوفر من عدة مصادر مع حارس «أكثر من سعر» (الفكرة 2) | 2026-12-01 |
| 2 | extruct | https://github.com/scrapinghub/extruct | BSD-3-Clause | v0.18.0، ‏2024-11-08 (PyPI) | ‏979 نجمة، 127 تفرع، 26 قضية، 29 PR | لا شيء ظاهر: غير متحقق | 8 تبعيات (lxml وrdflib وغيرهما) | ⚠️ مرجع لترتيب المصادر: JSON-LD ثم Microdata ثم OpenGraph | 2026-12-01 |
| 3 | price-parser (Python) | https://github.com/scrapinghub/price-parser | BSD-3-Clause | v0.5.1، ‏2026-03-19 (PyPI) | ‏346 نجمة، 62 تفرع، 14 قضية | غير متحقق | تبعية واحدة (attrs) | ✅ خوارزمية الفاصل العشري قابلة للنقل حرفيًا (الفكرة 2) | 2026-12-01 |
| 4 | Scrapling | https://github.com/D4Vinci/Scrapling و https://scrapling.readthedocs.io/en/latest/parsing/adaptive.html | BSD-3-Clause | v0.5.2، ‏2026-11-29 (PyPI) | الصفحة عرضت **100.8k نجمة** و10.5k تفرعًا و4 قضايا (رقم مرتفع على غير المعتاد، نقلته كما ظهر) | غير متحقق | 6 تبعيات (lxml وcssselect وorjson…) | ✅ **دالة تشابه العنصر للمحددات ذاتية الإصلاح** (الفكرة 3) | 2026-12-01 |
| 5 | AutoScraper | https://github.com/alirezamika/autoscraper | MIT | v1.1.14، ‏2022-07-17 (PyPI): **راكد** | ‏8.0k نجمة، 830 تفرعًا، قضية واحدة، 148 commit | غير متحقق | 3 تبعيات (requests وbs4 وlxml) | ⚠️ استقراء الغلاف (wrapper induction) من أمثلة: «مكدس» من (tag, class/style, index) حتى الجذر | 2026-12-01 |
| 6 | Crawlee (Node) | https://github.com/apify/crawlee و npm `crawlee` | Apache-2.0 | v3.18.2، ‏2026-09-29 (npm) | ‏26.3k نجمة، 1.7k تفرع، 98 قضية، 54 PR | غير متحقق | ثقيل: 15 حزمة فرعية @crawlee/* (Playwright وPuppeteer…) | ❌ إضافته تنقض شرط «بلا تبعيات». يصلح مرجعًا لتصميم طابور الطلبات فقط | 2026-12-01 |
| 7 | crawl4ai | https://github.com/unclecode/crawl4ai و https://github.com/unclecode/crawl4ai/security | Apache-2.0 | v0.9.6، ‏2026-11-20 (PyPI) | غير متحقق (لم تُقرأ الصفحة الرئيسية) | **ثغرة RCE حرجة بلا مصادقة** GHSA-r253-r9jw-qg44 (2026-06-18)، وعدة SSRF وXSS (أغسطس وسبتمبر 2026) | ثقيل: 34 تبعية (playwright وlitellm وnumpy…) | ❌ | 2026-12-01 |
| 8 | ScrapeGraphAI | https://pypi.org/project/scrapegraphai/ | غير متحقق (الحقل فارغ في PyPI) | v2.3.1، ‏2026-10-06 | غير متحقق | غير متحقق | 23 تبعية (langchain…) ويحتاج LLM | ❌ يحتاج نماذج مدفوعة أو ثقيلة | 2026-12-01 |
| 9 | ultimate-sitemap-parser | https://github.com/GateNLP/ultimate-sitemap-parser | **GPL-3.0-or-later** | v1.8.2، ‏2026-11-25 (PyPI) | ‏257 نجمة، 77 تفرعًا، قضيتان | غير متحقق | تبعيتان | ⚠️ الترخيص GPL، **فلا يُنسخ الكود**. تُنقل الفكرة وقائمة المسارات المخفية فقط (الفكرة 5) | 2026-12-01 |
| 10 | robots-parser (Node) | https://github.com/samclarke/robots-parser | MIT | v3.1.2، ‏2026-11-26 (npm) | ‏168 نجمة، 19 تفرعًا، 3 قضايا | غير متحقق | **0 تبعيات** | ✅ يدعم `*` و`$` وCrawl-delay وSitemap. يمكن تضمينه vendored (MIT) أو كتابة مكافئ له | 2026-12-01 |
| 11 | sitemapper (Node) | npm `sitemapper` | MIT | v4.1.6، ‏2026-05-10 | غير متحقق | غير متحقق | 3 تبعيات (got وfast-xml-parser وp-limit) | ❌ تكفي `fetch` المدمجة مع regex للـ `<loc>` | 2026-12-01 |

### 2.2 تتبّع الأسعار وتاريخها

| # | المشروع | المصدر | الترخيص | آخر إصدار | النشاط | أمن | التقنية والوزن | الملاءمة | تاريخ التحقق |
|---|---|---|---|---|---|---|---|---|---|
| 12 | PriceBuddy | https://github.com/jez500/pricebuddy | **GPL-3.0** | غير متحقق | ‏1.4k نجمة، 90 تفرعًا، 73 قضية، 465 commit | غير متحقق | PHP/Laravel/Filament وDocker | ⚠️ فكرة «استراتيجية كشط قابلة للضبط بلا كود» فقط | 2026-12-01 |
| 13 | PriceGhost | https://github.com/clucraft/PriceGhost | MIT | غير متحقق | ~1.1k نجمة، 89 تفرعًا، 26 قضية، 122 commit | غير متحقق | TypeScript وExpress وPostgreSQL وPuppeteer-stealth (ثقيل) | ⚠️ فكرة **التصويت بين 4 مستخرجات** (JSON-LD ومخصص للموقع وCSS وAI) وطلب التأكيد عند الاختلاف | 2026-12-01 |
| 14 | Discount Bandit | https://github.com/Cybrarist/Discount-Bandit | **غير متحقق** (لا ملف LICENSE ظاهر) | غير متحقق | ‏738 نجمة، 42 تفرعًا، 13 قضية | غير متحقق | PHP/Laravel. الوسوم تذكر Noon | ❌ الترخيص غير واضح | 2026-12-01 |
| 15 | pc_price_tracker (صيني) | https://gitee.com/epsos/pc_price_tracker | غير محدد («للتعلم فقط، لا للاستخدام التجاري») | «Last Updated» ‏2026-02-09 (بيانات المستودع) | 0 نجوم | — | Python وSelenium ومخرجات CSV | ❌ قيمة منخفضة | 2026-12-01 |
| 16 | YMon (روسي) | https://github.com/rustyJ4ck/YMon | غير متحقق | غير متحقق | 9 نجوم، 3 تفرعات، 10 commits | — | PHP وملفات Excel | ❌ قيمة منخفضة | 2026-12-01 |
| 17 | preiswecker (ألماني) | https://github.com/spyfly/preiswecker | غير متحقق | غير متحقق | 0 نجوم، 8 قضايا، 115 commit | — | يعتمد على API ‏geizhals.de وMongoDB | ❌ | 2026-12-01 |
| 18 | Strongc/pc-jd (صيني) | https://github.com/Strongc/pc-jd | غير متحقق | غير متحقق | 0 تفرعات | — | غير واضح | ❌ لا README مفيد | 2026-12-01 |

### 2.3 مطابقة المنتجات (Entity Resolution)

| # | المشروع/البيانات | المصدر | الترخيص | التاريخ | النشاط والحجم | الوزن | الملاءمة | تاريخ التحقق |
|---|---|---|---|---|---|---|---|---|
| 19 | WDC Products (معيار) | https://webdatacommons.org/largescaleproductcorpus/wdc-products/ و https://arxiv.org/abs/2301.09521 | **غير متحقق** (لم يُذكر في الصفحة) | الإصدار الأول 2022-12-22 | ‏11,715 عرضًا لـ2,162 منتجًا من 3,259 متجرًا، في 27 نسخة: «حالات زاوية» 80/50/20%، ومنتجات غير مرئية 0/50/100%. أفضل F1 ثنائي: R-SupCon ‏89.04 (20%، مرئية) وRoBERTa ‏69.75 (80%، غير مرئية) | ملفات JSON بحجم 2–26MB | ✅ **منهجية تقييم**: اختبر المطابق على حالات زاوية ومنتجات غير مرئية | 2026-12-01 |
| 20 | WDC products-2017 على HF | https://huggingface.co/datasets/wdc/products-2017 | «unknown» على الصفحة | آخر commit «قبل نحو 4 سنوات» | فئات Computers/Cameras/Watches/Shoes، حتى 54,768 زوجًا للتدريب | — | ⚠️ مرجع | 2026-12-01 |
| 21 | Ditto | https://github.com/megagonlabs/ditto | Apache-2.0 | غير متحقق | ‏318 نجمة، 107 تفرعات، 22 قضية، 29 commit | PyTorch وTransformers وspaCy (ثقيل جدًا) | ✅ **أفكار فقط**: تسلسل `COL/VAL`، وحقن المعرفة (وسم المعرّفات وتطبيع الأرقام)، والتلخيص بأعلى TF-IDF | 2026-12-01 |
| 22 | dedupe | https://github.com/dedupeio/dedupe | MIT | v3.0.3، ‏2024-08-15 (PyPI) | ‏4.5k نجمة، 579 تفرعًا، 78 قضية | 11 تبعية (scikit-learn…) | ⚠️ مرجع لفكرة «الكتل» (blocking) | 2026-12-01 |
| 23 | Entity Matching using LLMs (Peeters, Steiner, Bizer) | https://arxiv.org/abs/2310.11244v4 | arXiv | v1 ‏2023-10-17، v4 ‏2024-10-18 | الخلاصة: نماذج LLM قوية مع منتجات غير مرئية. الأرقام: غير متحقق | يحتاج LLM | ❌ لتشغيل كل ساعة بلا ميزانية | 2026-12-01 |
| — | recordlinkage / py_entitymatching | https://pypi.org/project/recordlinkage/ و https://pypi.org/project/py-entitymatching/ | BSD-3 / BSD | ‏2023-07-20 / ‏2024-02-07 | راكدان | pandas وsklearn | ❌ | 2026-12-01 |

### 2.4 جدولة إعادة الزيارة (أوراق)

| # | المرجع | المصدر | ما تحققت منه حرفيًا | تاريخ التحقق |
|---|---|---|---|---|
| 24 | Grimes, Ford, Tassone (Google): *Keeping a Search Engine Index Fresh* | https://www.niss.org/sites/default/files/Tassone_interface6.pdf | ينقل مقدّر Cho وGarcia-Molina للزحف المنتظم: `r̂ = Δ·C = −log((n − X + 0.5)/(n + 0.5))`، حيث X عدد الفترات التي تغيّر فيها المحتوى من n فترات طول كل منها C | 2026-12-01 |
| 25 | Kolobov, Peres, Lubetzky, Horvitz: *Staying up to Date with Online Content Changes Using RL for Scheduling* (NeurIPS 2019) | https://papers.neurips.cc/paper_files/paper/2019/file/ad13a2a07ca4b7642959dc0c4c740ab6-Paper.pdf | (أ) معدل الزحف الأمثل: `ρ_w = (√(Δ_w² + 4μ_wΔ_w/λ) − Δ_w)/2` مع `Σρ_w = R`، ويُوجد λ بالتنصيف (Algorithm 1). (ب) مقدّر MLE للفترات غير المنتظمة مع التنعيم: `Σ_{z=1} a_j/(e^{a_jΔ}−1) + 0.5/(e^{0.5Δ}−1) − Σ_{z=0} a_j − 0.5 = 0` | 2026-12-01 |
| 26 | Avrachenkov, Patil, Thoppe: *Online Algorithms for Estimating Change Rates of Web Pages* | https://arxiv.org/abs/2009.08142 (v2 ‏2021-11-04) | مقدّر LLN: `x_k = p·Î_k/(k + α_k − Î_k)`. ومقدّر SA: `y_{k+1} = y_k + η_k[I_{k+1}(y_k + p) − y_k]` مع `η_k = 1/(k+1)^η`. وهدف الحداثة: `F(p)=Σ w_i p_i/(p_i+Δ_i)` بشرط `Σp_i ≤ B` | 2026-12-01 |
| — | نفس المؤلفين: *Change Rate Estimation and Optimal Freshness in Web Page Crawling* | https://arxiv.org/abs/2004.02167 | الملخص فقط: مقدّران عبر الإنترنت يعتمدان على إشارة ثنائية «تغيّر أم لا» | 2026-12-01 |
| — | Google Search Central: *Sitemaps ping endpoint is going away* (2023-06-26) | https://developers.google.com/search/blog/2023/06/sitemaps-lastmod-ping | `lastmod` إشارة لجدولة الزحف إذا «طابق الواقع باستمرار»، وإلا تتوقف Google عن تصديقه. و`changefreq` و`priority` لا تستخدمهما Google إطلاقًا. ونقطة ping معطلة وترجع 404 | 2026-12-01 |

### 2.5 الخصومات الوهمية والسعر المرجعي

| # | المرجع | المصدر | ما تحققت منه | تاريخ التحقق |
|---|---|---|---|---|
| 27 | المفوضية الأوروبية: فحص Black Friday (2026-03-26) | https://commission.europa.eu/news-and-media/news/eu-check-reveals-misleading-sales-practices-online-2026-03-26_en | فُحص 314 تاجرًا، و30% عرضوا الخصم بشكل غير صحيح. القاعدة: «الخصم يجب أن يُحسب من أدنى سعر طُبّق خلال آخر 30 يومًا». و34% يعرضون مقارنات أسعار، 60% منهم لا يوضّحون مصدر السعر المرجعي. و18% يستخدمون ضغط الندرة أو العدّاد التنازلي | 2026-12-01 |
| — | Lipowska، ‏e-mentor 2025 (Omnibus) | https://www.e-mentor.edu.pl/eng/article/index/number/108/id/1693 | دراسة نظرية بلا بيانات تجريبية. تصف «رفع السعر قبل التخفيض» وتميّز «السعر المرجعي الثانوي» (السعر المعتاد خارج العروض) | 2026-12-01 |
| — | Ngwe (HBS WP 18-113): *Fake Discounts Drive Real Revenues* | https://www.library.hbs.edu/working-knowledge/bargain-hunters-beware-a-store-s-original-price-might-not-be-after-all | تعريف السعر الوهمي: «سعر أصلي» لم يُعرض للبيع به فعلًا. كل دولار زيادة في السعر الأصلي المعروض = نحو 77 سنتًا زيادة في الدفع | 2026-12-01 |
| — | Li (KDD'25 LLM4ECommerce): *Detecting and Correcting Price Discrepancies…* | https://kdd2025llm4ecommerce.github.io/assets/accepted/1_Detecting_and_Correcting_Pri.pdf | مكونات غير LLM: EWMA ‏`p̂_t = λp_t + (1−λ)p̂_{t−1}` مع λ=0.2، والتنبيه عند `|p_t − p̂_t| > 3·√(λ/(2−λ))·σ̂` حيث `σ̂ = MAD/0.6745`، والبداية = وسيط آخر 180 يومًا. والتصحيح بوسيط أسعار المنافسين | 2026-12-01 |
| — | Mathur وآخرون: *Dark Patterns at Scale* (CSCW 2019) | https://arxiv.org/abs/1907.07032v2 | نحو 53 ألف صفحة منتج من نحو 11 ألف موقع، و1,818 نمطًا مظلمًا. **منهجية الزاحف ورابط الكود: غير متحقق** (صفحة GitHub أعطت خطأ) | 2026-12-01 |

### 2.6 اكتشاف المتاجر وواجهات المنصات

| البند | المصدر | ما تحققت منه | الحكم | تاريخ التحقق |
|---|---|---|---|---|
| Shopify: ربط نطاق خارجي | https://help.shopify.com/en/manual/domains/add-a-domain/connecting-domains/connect-domain-manual | سجل A = **23.227.38.65**، وCNAME لـ `www` = **shops.myshopify.com.** | ✅ بصمة DNS عبر `node:dns` المدمجة (الفكرة 5) | 2026-12-01 |
| Shopify Ajax Product API | https://shopify.dev/docs/api/ajax/reference/product | `GET /{locale}/products/{handle}.js` موثّق، وفيه `price` و`compare_at_price` و`available` لكل variant (بحد أقصى 250). مثال `"price": 12900` يوحي بالوحدة الصغرى، وهذا **استنتاج غير موثّق**. أما `/products.json` فـ**غير موثّق** في هذه الصفحة | ✅ استخدم الـ endpoint الموثّق | 2026-12-01 |
| Shopify ومراقبة CT | https://shopify.dev/changelog/certificate-update-on-myshopify-com-domains | منذ 2023-02-13 تُصدر Let's Encrypt وGoogle Trust Services شهادات `*.myshopify.com`. **ظهور كل متجر منفردًا في سجلات CT: غير متحقق** (crt.sh محجوب) | ⚠️ لا تبنِ عليه | 2026-12-01 |
| سلة: Merchant API | https://docs.salla.dev/project-451700/api-5394168?nav=1 و https://docs.salla.dev/llms.txt | `GET api.salla.dev/admin/v2/products` يرجع `price` و`regular_price` و`sale_price` بالشكل {amount, currency}. صفحة الأمن تذكر OAuth 2.0 | ❌ لطرف ثالث: يحتاج تثبيت تطبيق عند التاجر | 2026-12-01 |
| سلة: حدود المعدل | https://docs.salla.dev/rate-limiting.md | 120 (Plus) و360 (Pro) و720 (Special) طلبًا في الدقيقة، ونقاط العملاء 500 كل 10 دقائق. الترويسات: `X-RateLimit-Remaining` و`Retry-After`. خوارزمية leaky bucket | مرجع لسياسة التهذيب | 2026-12-01 |
| سلة: Twilight SDK | https://docs.salla.dev/twilight-sdk/product-fetch.md | `salla.product.fetch({source, source_value})`. **رابط HTTP والمصادقة: غير متحقق** | ⚠️ غير متحقق | 2026-12-01 |
| سلة: الانتشار | https://www.wappalyzer.com/technologies/ecommerce/salla/ | يرصد Wappalyzer **34,000** موقع على سلة. البصمات غير منشورة | — | 2026-12-01 |
| زد: Storefront List Products | https://docs.zid.sa/list-products-25510175e0.md | `GET https://api.zid.sa/products` مع page وpage_size وon_sale وprice_min/max، والاستجابة 401 «credentials missing», فالمصادقة **مطلوبة ضمنيًا**. وحقول السعر غير موثّقة | ⚠️ لا يصلح بلا اعتماد | 2026-12-01 |
| زد: نطاقات `*.zid.store` في CT | — | **غير متحقق** (crt.sh محجوب) | — | 2026-12-01 |

### 2.7 العربية: التطبيع والبيانات

| # | المشروع | المصدر | الترخيص | آخر إصدار | النشاط | الوزن | الملاءمة | تاريخ التحقق |
|---|---|---|---|---|---|---|---|---|
| — | CAMeL Tools | https://github.com/CAMeL-Lab/camel_tools و https://raw.githubusercontent.com/CAMeL-Lab/camel_tools/master/camel_tools/utils/normalize.py | MIT | v1.6.0، ‏2026-06-08 (PyPI) | ‏590 نجمة، 98 تفرعًا، 29 قضية، 7 مساهمين مذكورين | 20 تبعية (numpy وsklearn وkenlm…) | ✅ **جداول التطبيع منقولة بدقة**: `[إأٱآ]→ا` و`ى→ي` و`ة→ه` (الفكرة 6) | 2026-12-01 |
| — | PyArabic | https://pypi.org/project/PyArabic/ | GPL | v0.6.15، ‏2022-06-18 | راكد | تبعية واحدة | ❌ GPL وراكد | 2026-12-01 |
| — | arabic-services (JS) | npm `arabic-services` | **GPL-3.0** | v1.1.2، ‏2026-11-21 | غير متحقق | 0 تبعيات | ⚠️ GPL، **فلا يُنسخ** | 2026-12-01 |
| — | arabic-utils (JS) | npm `arabic-utils` | MIT | v6.0.1، ‏2024-03-09 | غير متحقق | 0 تبعيات | ⚠️ ممكن، لكن 20 سطرًا تكفي بدلًا منه | 2026-12-01 |
| — | AMAZON-Products-2023-Arabic | https://huggingface.co/datasets/Studeni/AMAZON-Products-2023-Arabic | غير متحقق | غير متحقق | ‏117,243 صفًا مترجمة آليًا بـ NLLB-1.3B، و263 تنزيلًا في الشهر | — | ⚠️ لاختبار التطبيع فقط، فهي ليست عربية أصيلة | 2026-12-01 |
| — | Zhang, Danial, Walter (ArabicNLP 2023): ترجمة آلية لبيانات المنتجات | https://aclanthology.org/2023.arabicnlp-1.13 | CC BY 4.0 | 2023-12 | لا كود منشور | — | ⚠️ سياق فقط | 2026-12-01 |
| — | Al-Khalifa (OSACT 2026): SHEINfer | https://aclanthology.org/2026.osact-1.10/ | ACL | 2026-05 | 801 مراجعة SHEIN بـ 11 فئة. حقق TF-IDF+LR أفضل macro-F1 (0.417) متقدمًا على GPT-4o-mini | — | ✅ دليل على أن TF-IDF الرخيص منافس في العربية | 2026-12-01 |
| — | tinyld (JS) | npm `tinyld` | MIT | v1.3.4، ‏2023-05-17 | غير متحقق | 0 تبعيات | ⚠️ يكفي فحص نطاق Unicode العربي | 2026-12-01 |

---

## 3) الأفكار والخوارزميات المختارة للنقل الأصلي (6 أفكار، كل واحدة أقل من 150 سطر JS)

> كلها تكتفي بـ `fetch` و`node:dns` و`node:crypto` و`node:fs` المدمجة. لا تبعيات خارجية ولا خدمات مدفوعة.

### الفكرة 1: مقدّر معدل التغيير مع جدولة Kolobov المغلقة (تقريبًا 110 سطرًا)
**المصادر:** Kolobov وآخرون (NeurIPS 2019) https://papers.neurips.cc/paper_files/paper/2019/file/ad13a2a07ca4b7642959dc0c4c740ab6-Paper.pdf، ومقدّر Cho وGarcia-Molina كما تنقله ورقة Google: https://www.niss.org/sites/default/files/Tassone_interface6.pdf

1. **السجل لكل منتج/URL:** نافذة منزلقة من آخر 30 ملاحظة `{a: ساعات منذ آخر زيارة, z: 0|1}`. القيمة z=1 إذا تغيّر hash للثلاثي (السعر، السعر المرجعي، التوفر). لا يُحسب hash للـ HTML الكامل لأن الإعلانات والرموز تغيّره بلا معنى.
2. **تقدير Δ (تغيير في الساعة):** حل المعادلة المنعّمة:
   `f(Δ) = Σ_{z=1} a/(e^{aΔ}−1) + 0.5/(e^{0.5Δ}−1) − Σ_{z=0} a − 0.5 = 0`
   الدالة f تتناقص بانتظام من +∞ إلى قيمة سالبة، فيكفي **تنصيف على مقياس لوغاريتمي** بين `1e-5` و`10` في 50 تكرارًا. استخدم `Math.expm1(aΔ)` لثبات الحساب العددي.
   وللحالة المنتظمة (a ثابت = C) يوجد حل مغلق: `Δ = −ln((n − X + 0.5)/(n + 0.5)) / C`.
3. **معدل الزحف الأمثل:** لكل مصدر w بوزن أهمية μ_w (مثلًا شعبية المنتج أو حجم الخصم):
   `ρ_w(λ) = (√(Δ_w² + 4μ_wΔ_w/λ) − Δ_w)/2`. ابحث عن λ بالتنصيف (ρ تتناقص مع λ) حتى `Σρ_w = R`، حيث R ميزانية الجلب في الساعة لمهمة Actions الواحدة.
4. **التحويل إلى قائمة تشغيل كل ساعة (بلا طابور خارجي):** `credit_w += ρ_w` في كل تشغيل. اجلب العناصر ذات `credit ≥ 1` مرتبة تنازليًا حتى تنفد R، ثم `credit_w -= 1`. يُحفظ الرصيد في ملف JSON داخل المستودع أو cache.
5. **بدء التشغيل البارد:** المنتج الجديد يأخذ Δ أوليًا من **وسيط Δ لنفس المتجر** (مقدّر هرمي بسيط) ويُزار بعد ساعة.

> ملاحظة: هدف Avrachenkov ‏`F=Σ w p/(p+Δ)` يعطي باشتقاق Lagrange الحل `p = √(wΔ/λ) − Δ` (مقصوصًا عند 0). هذا **اشتقاق ذاتي غير منقول من الورقة**، والمعتمد هو صيغة Kolobov المتحقق منها.

### الفكرة 2: استخراج سعر متعدد المصادر مع حارس «أكثر من سعر» ومحلل أرقام عربي (تقريبًا 130 سطرًا)
**المصادر:** معالج restock في changedetection.io: https://raw.githubusercontent.com/dgtlmoon/changedetection.io/master/changedetectionio/processors/restock_diff/processor.py، ومحلل price-parser: https://raw.githubusercontent.com/scrapinghub/price-parser/master/price_parser/parser.py

1. **ترتيب المصادر:**
   - كل `<script type="application/ld+json">` مع `JSON.parse` آمن.
   - ثم Microdata (`itemprop="price"` و`priceCurrency` و`availability`).
   - ثم OpenGraph (`product:price:amount` و`price:currency` و`product:availability`).
   - البحث عن المفاتيح يكون **عودي** على `price|Price` و`priceCurrency|currency` و`availability`، بنفس روح `$..price` عند changedetection.
2. **إزالة التكرار:** طبّع كل قيمة إلى رقم. إذا بقي **أكثر من سعر مميز** يرمي الكود `MoreThanOnePriceFound`، ولا يُختار سعر عشوائي، بل تُعلَّم الصفحة «متعددة المنتجات» وتُحال إلى مستخرج القوائم.
3. **تطبيع التوفر:** حوّل إلى أحرف صغيرة، واحذف البادئة `https?://schema.org/`، واحذف كل المسافات. يكون المنتج متوفرًا إذا احتوى النص على أحد: `instock` أو `instoreonly` أو `limitedavailability` أو `onlineonly` أو `presale`.
4. **محلل الأرقام (منقول عن price-parser مع توسيع عربي):**
   - حوّل `[٠-٩]` (U+0660–0669) و`[۰-۹]` (U+06F0–06F9) إلى ASCII.
   - حوّل `٫` (U+066B) إلى `.` و`٬` (U+066C) إلى `,`.
   - احذف «ر.س» و«ريال» و«SAR» و«﷼» قبل التحليل.
   - الفاصل العشري هو **آخر فاصل فقط** بشرط أن يتبعه 1–2 رقم أو 4 أرقام فأكثر. الصيغة: `/\d*([.,])(?:\d{1,2}?|\d{4}\d*?)$/`. ثلاثة أرقام بعد الفاصل تعني آلافًا.
   - إذا كان الفاصل `.` احذف الفواصل `,`. وإذا كان `,` احذف النقاط ثم بدّل `,` إلى `.`. وإذا لم يوجد فاصل عشري احذف الاثنين.
5. **التصويت بين المستخرجات (من PriceGhost):** إذا اختلف JSON-LD عن المحدد المخصص بأكثر من 1%، لا يُنشر العرض ويُعلَّم «بحاجة مراجعة».

### الفكرة 3: محدد CSS ذاتي الإصلاح بدرجة تشابه Scrapling (تقريبًا 120 سطرًا)
**المصادر:** https://raw.githubusercontent.com/D4Vinci/Scrapling/main/scrapling/parser.py (دالة `__calculate_similarity_score` و`relocate`)، وhttps://scrapling.readthedocs.io/en/latest/parsing/adaptive.html

1. **عند نجاح المحدد،** احفظ بصمة العنصر:
   - `tag` و`text` و`attrs`.
   - `path`: أسماء الوسوم من الجذر.
   - `siblings`: أسماء وسوم الإخوة.
   - `parent`: الاسم والنص والسمات.
   تُحفظ في JSON بمفتاح `(النطاق، معرّف الحقل)`.
2. **عند فشل المحدد أو تغيّر الصفحة:** احسب لكل عنصر مرشح درجة تشابه `score/checks`، حيث تزيد `checks` بواحد مع كل مقارنة تُنفَّذ:
   - الوسم: +1 عند التطابق التام.
   - النص: نسبة `ratio` بين النصين.
   - السمات: 0.5×ratio(المفاتيح) + 0.5×ratio(القيم).
   - لكل من `class` و`id` و`href` و`src` الموجودة في الأصل: ratio للقيمة.
   - المسار: ratio(path).
   - الأب: ratio(الاسم) + ratio(النص) + فرق السمات.
   - الإخوة: ratio(siblings).
   - الدرجة = `round(score/checks*100, 2)`. أعد أعلى مجموعة **إذا بلغت 40% فأكثر** (عتبة Scrapling الافتراضية)، وإلا أعد قائمة فارغة.
3. **`ratio` = خوارزمية Ratcliff/Obershelp** (أساس difflib.SequenceMatcher): ‏`2·M/(|a|+|b|)`، حيث M مجموع أطوال أطول السلاسل المشتركة بالتكرار يسارًا ويمينًا. تكفيها نحو 25 سطرًا.
4. **حارس إضافي خاص بنا:** لا يُقبل العنصر المُعاد تحديده إلا إذا **حلّله محلل الفكرة 2 إلى سعر في نطاق ±60% من آخر سعر معروف**، ثم تُحدَّث البصمة. هذا يمنع الإصلاح الذاتي الخاطئ.
> يحتاج محلل DOM. إذا لم يكن في المحرك واحد، فطبّق نسخة مبسطة على شجرة وسوم من tokenizer صغير، أو اقصر الفكرة على صفحات JSON-LD المفقودة.

### الفكرة 4: كاشف الخصم الوهمي على طريقة Omnibus مع مخطط EWMA/MAD (تقريبًا 100 سطر)
**المصادر:** المفوضية الأوروبية 2026-03-26: https://commission.europa.eu/news-and-media/news/eu-check-reveals-misleading-sales-practices-online-2026-03-26_en، وNgwe/HBS: https://www.library.hbs.edu/working-knowledge/bargain-hunters-beware-a-store-s-original-price-might-not-be-after-all، وLi KDD'25: https://kdd2025llm4ecommerce.github.io/assets/accepted/1_Detecting_and_Correcting_Pri.pdf

بالمدخلات: سلسلة أسعار يومية مرصودة (آخر سعر في اليوم)، وسعر حالي `p`، و«سعر قبل الخصم» يعرضه المتجر `was`:
1. **مرجع الثلاثين يومًا:** `ref30 = min(prices[t−30d, t−1d])`. الخصم الحقيقي = `(ref30 − p)/ref30`. يُعرض للمستخدم **الخصم الحقيقي** بدل خصم المتجر.
2. **مرجع مضخّم:** إذا كان `was > ref30 × 1.05` وكان عدد أيام الرصد في النافذة ≥ 20، فالخصم «مرجعه مضخّم».
3. **سعر أصلي لم يُبع به (تعريف Ngwe):** إذا كانت نسبة الأيام المرصودة بسعر ≥ `was×0.98` خلال 90 يومًا أقل من 5%، فالسعر الأصلي «وهمي».
4. **رفع قبل التخفيض (Lipowska):** إذا كان `max(prices[t−14d,t−1d]) > median(prices[t−90d,t−30d]) × 1.10` ثم جاء الخصم، فهذا «رفع ثم خصم».
5. **خطأ تسعير مقابل صفقة حقيقية (Li KDD'25):**
   - `p̂_t = 0.2·p_t + 0.8·p̂_{t−1}`، وقيمته الأولى = وسيط آخر 180 يومًا (أو المتاح منها).
   - `σ̂ = MAD/0.6745`.
   - تنبيه عند `|p_t − p̂_t| > 3·√(0.2/1.8)·σ̂`.
   - الهبوط الحاد جدًا (أقل من 50% من الوسيط ومنفرد ولمرة واحدة) يُعلَّم «احتمال خطأ تسعير» ولا يُنشر إلا بعد إعادة جلب مؤكدة.
6. **حالة البيانات غير الكافية:** إذا كانت الملاحظات أقل من 7، تُعلَّم الحالة «تاريخ غير كافٍ» بدل إصدار حكم. هذا مطابق للصدق وعدم الادعاء.

### الفكرة 5: اكتشاف المتاجر وتغيّر الكتالوج عبر robots وsitemap وlastmod مع بصمة DNS لـ Shopify (تقريبًا 140 سطرًا)
**المصادر:** قائمة المسارات المخفية في ultimate-sitemap-parser: https://raw.githubusercontent.com/GateNLP/ultimate-sitemap-parser/master/usp/tree.py (الكود GPL، **ننقل القائمة والفكرة فقط**)، وGoogle lastmod: https://developers.google.com/search/blog/2023/06/sitemaps-lastmod-ping، وShopify DNS: https://help.shopify.com/en/manual/domains/add-a-domain/connecting-domains/connect-domain-manual، وShopify Ajax: https://shopify.dev/docs/api/ajax/reference/product

1. **الاكتشاف:** اقرأ أسطر `Sitemap:` من `robots.txt`. إذا لم توجد فجرّب بالترتيب:
   - `sitemap.xml` و`sitemap.xml.gz`
   - `sitemap_index.xml` و`sitemap-index.xml` و`sitemap_index.xml.gz` و`sitemap-index.xml.gz`
   - `.sitemap.xml` و`sitemap` و`sitemap/sitemap-index.xml`
   فك ضغط gzip بـ `zlib.gunzipSync` المدمجة.
2. **الجلب الشرطي:** خزّن `ETag` و`Last-Modified` لكل ملف sitemap، وأرسل `If-None-Match`/`If-Modified-Since`. الرد 304 يعني لا عمل.
3. **الفرق (diff):** احفظ الخريطة `loc → lastmod`، ثم صنّف:
   - **جديد:** يُضاف إلى الطابور بأولوية عالية.
   - **lastmod تغيّر:** يُرفع رصيده في الفكرة 1 بمقدار +1 فيُجلب في الساعة نفسها.
   - **اختفى:** احتمال نفاد المنتج، ويُتحقق منه مرة واحدة.
4. **الثقة التكيفية بـ lastmod (من تحذير Google «يجب أن يطابق الواقع باستمرار»):**
   - احسب لكل نطاق `precision = تغيّرات فعلية مؤكدة ÷ تغيّرات lastmod`.
   - إذا كانت أقل من 0.5 بعد 20 عينة فتجاهل lastmod لهذا النطاق وارجع إلى جدولة الفكرة 1.
   - تجاهل `changefreq` و`priority` دائمًا.
5. **تصنيف المنصة بلا تبعيات:**
   - `dns.promises.resolve4(host)` يحتوي `23.227.38.65`، أو CNAME يساوي `shops.myshopify.com`، يعني **Shopify**. اجلب حينها `/products/{handle}.js` الموثّق لقراءة `price` و`compare_at_price` و`available`.
   - تقسيم الوحدة على 100 **استنتاج من مثال الوثائق**، فتحقق منه بمقارنة JSON-LD.
   - بصمات سلة وزد في HTML/DNS: **غير متحقق** في هذه الجلسة. استخرج بصمات من متاجر معروفة لديك قبل الاعتماد عليها.

### الفكرة 6: مطابقة منتجات عربية/إنجليزية رخيصة (تطبيع CAMeL، ومفاتيح معرّفات، وتشابه موزون) (تقريبًا 140 سطرًا)
**المصادر:** CAMeL normalize: https://raw.githubusercontent.com/CAMeL-Lab/camel_tools/master/camel_tools/utils/normalize.py، وDitto (حقن المعرفة والتلخيص): https://github.com/megagonlabs/ditto، وWDC Products (حالات زاوية ومنتجات غير مرئية): https://webdatacommons.org/largescaleproductcorpus/wdc-products/، وSHEINfer (قوة TF-IDF في العربية): https://aclanthology.org/2026.osact-1.10/

1. **التطبيع:**
   - `NFKC`.
   - `[إأٱآ]→ا` و`ى→ي` و`ة→ه` (حرفيًا من CAMeL).
   - حذف التطويل U+0640 والتشكيل U+064B–U+0652.
   - تحويل الأرقام العربية إلى ASCII.
   - إلى أحرف صغيرة، وتحويل علامات الترقيم إلى مسافات.
2. **حقن المعرفة على طريقة Ditto:**
   - وحّد الوحدات إلى رمز قياسي: (جيجا|غيغا|GB→`gb`)، (تيرا→`tb`)، (مل→`ml`)، (لتر→`l`)، (كجم|كغ→`kg`)، (جرام|غرام→`g`)، (انش|بوصة→`in`).
   - ألصق الرقم بالوحدة: `128 gb` تصبح `128gb`.
   - استخرج **رموز الطراز** `/\b(?=[a-z0-9-]*\d)(?=[a-z0-9-]*[a-z])[a-z0-9-]{3,}\b/` والمعرّفات GTIN (8/12/13/14 رقمًا مع **خانة تحقق GS1**؛ معيار GS1 لم يُتحقق منه في هذه الجلسة).
3. **الكتل (blocking):** مفتاح أول = GTIN. مفتاح ثانٍ = `brand + model_token`. مفتاح ثالث = أندر رمزين حسب IDF. تُقارن الأزواج داخل الكتلة فقط.
4. **القرار:**
   - (أ) تطابق GTIN صالح يعني **تطابق**.
   - (ب) تعارض في رقم-وحدة من نفس النوع (128gb مقابل 256gb، أو 500ml مقابل 1l) أو رمز طراز مختلف يعني **عدم تطابق**. هذا هو صنف «حالات الزاوية» في WDC.
   - (ج) غير ذلك: جيب تمام TF-IDF على الرموز، مع تلخيص Ditto (أعلى 32 رمزًا TF-IDF من العنوان والوصف). يكون تطابقًا إذا تجاوز 0.82، ويُرفض تحت 0.6، وبينهما «غير مؤكد» فلا يُدمج.
5. **التقييم:** ابنِ مجموعة ذهبية صغيرة (نحو 300 زوج) من متاجر سعودية، **نصفها حالات زاوية ونصفها منتجات لم تُرَ أثناء الضبط**، على منهجية WDC Products. واضبط العتبات على مجموعة التحقق لا الاختبار.

---

## 4) ما يجب تجنّبه (متحقق)

| البند | السبب | المصدر | تاريخ التحقق |
|---|---|---|---|
| تشغيل changedetection.io كخدمة | 70 تبعية وثغرات حرجة متكررة في 2026 (تجاوز مصادقة، قراءة ملفات، SSRF) | https://github.com/dgtlmoon/changedetection.io/security | 2026-12-01 |
| crawl4ai | RCE حرجة بلا مصادقة، وعدة SSRF، و34 تبعية مع Playwright | https://github.com/unclecode/crawl4ai/security | 2026-12-01 |
| نسخ كود GPL (ultimate-sitemap-parser وPriceBuddy وarabic-services وPyArabic) | يفرض GPL على المحرك. **انقل الأفكار فقط** | روابط الجداول أعلاه | 2026-12-01 |
| Salla Merchant API وZid Storefront API بلا اعتماد | تتطلب OAuth/اعتمادًا (401) | https://docs.salla.dev/llms.txt و https://docs.zid.sa/list-products-25510175e0.md | 2026-12-01 |
| `/products.json` في Shopify | غير موثّق رسميًا (قد يتغير أو يُحجب) | https://shopify.dev/docs/api/ajax/reference/product | 2026-12-01 |
| حلول LLM للمطابقة أو الاستخراج كل ساعة | تكلفة وتبعيات، وتخالف «بلا ميزانية» | https://arxiv.org/abs/2310.11244v4 | 2026-12-01 |

## 5) قائمة «غير متحقق» المجمّعة
- تواريخ آخر commit لكل مستودعات GitHub (الـ API محجوب، وatom ممنوع بـ robots). استُبدلت بتواريخ PyPI/npm حيث توفرت.
- أعداد المساهمين لمعظم المستودعات.
- ترخيص Discount Bandit، وترخيص بيانات WDC Products، وترخيص AMAZON-Products-2023-Arabic.
- ظهور متاجر `*.myshopify.com` أو `*.zid.store` منفردة في سجلات CT.
- رابط HTTP ومتطلبات المصادقة لـ Twilight `salla.product.fetch`.
- بصمات HTML/DNS لمتاجر سلة وزد.
- منهجية زاحف Mathur وآخرين ورابط كوده.
- أرقام F1 في ورقة Peeters وآخرين (2310.11244).
- عدم وجود مستودع ياباني أو عربي مفتوح ذي قيمة لتتبع الأسعار: نتيجة بحث سلبية في محركين لغويين، وليست إثباتًا قاطعًا.
