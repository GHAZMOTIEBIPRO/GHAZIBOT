# GHAZI GLOBAL DISCOVERY Ω — v1

محرك بحث متعدد المنصات للبيانات الوصفية فقط، وليس مزود أسعار أو نظام تنفيذ.
يكمل `scripts/oss_review.py` الموجود ولا يستبدله أو يعيد تقييم قائمة المستودعات السابقة.
لا يعتمد أي مرشح على رخصته المعلنة أو شعبيته وحدهما؛ ولا يقوم بتنزيل أو تشغيل أو دمج أي كود خارجي.

## تشغيل

Python 3.10+; لا توجد مكتبات خارجية أو مفاتيح مطلوبة في الإصدار الأول.

```bash
python -m ghazi_global_discovery.engine --profile master --limit 5
python -m ghazi_global_discovery.engine --query "options historical data SPY" --source github --source zenodo --limit 10
python -m ghazi_global_discovery.engine --profile assistant --source huggingface-models
python -m unittest discover -s tests -p test_global_discovery.py -v
```

اختر ملف master أو assistant أو deals أو legal؛ يستخدم CLI أول عبارة افتراضية في الملف
ما لم يُعطَ استعلام صريح. يطبع التقرير JSON فقط؛ لا يكتب حالة تشغيل أو يرسل تنبيهات.
سجل الأخطاء مستقل لكل مصدر، والعودة 2 عند إخفاق جميع المصادر. النجاح يعني استجابة
metadata صحيحة وليس صلاحية الأصل. المصادر الأخرى دليل توسعة لا ربط فعلي.

## سجل المنصات (42 خدمة؛ منها 7 منصات مبرمجة، 8 وصلات)

| المنصة | المجال | حالة v1 / الوصول |
|---|---|---|
| GitHub | كود | REST search؛ عام محدود |
| GitLab | كود | REST projects؛ عام محدود |
| Codeberg | كود | Forgejo API؛ تجريبي، اتصال غير مؤكد |
| Hugging Face | نماذج وبيانات | وصلتا REST؛ عام، الخاص/المقيد ليس متاحا تلقائيا |
| Zenodo | بيانات وأبحاث | REST records؛ عام محدود |
| OpenAlex | أبحاث | REST works؛ ميزانية/مفتاح بحسب السياسة |
| Crossref | أبحاث | REST works؛ بيانات وصفية عامة |
| Gitee | كود | [Swagger](https://gitee.com/api/v5/swagger)، مؤجل |
| GitCode | كود | مؤجل؛ تحقق من شروط الوصول |
| SourceForge | كود | مؤجل |
| Bitbucket | كود | مؤجل |
| Gitea | استضافة ذاتية | يحتاج عنوان مثيل مصرح |
| Forgejo | استضافة ذاتية | [API](https://forgejo.org/docs/latest/user/api/usage/)، يحتاج مثيل |
| SourceHut | كود | مؤجل |
| Launchpad | كود | مؤجل |
| Radicle | كود | مؤجل |
| Azure DevOps | كود | مؤجل، صلاحيات المشروع |
| Kaggle | نماذج وبيانات | [CLI الرسمي](https://github.com/Kaggle/kaggle-cli)، مؤجل، شروط الحساب/الأصل |
| Kaggle Datasets | بيانات | نفس عائلة Kaggle؛ مؤجل |
| ModelScope | نماذج | مؤجل |
| Ollama | نماذج | مؤجل؛ ليس محرك بحث عام بالضرورة |
| OpenRouter | نماذج | مؤجل؛ شروط المزود |
| Replicate | نماذج | مؤجل؛ تكلفة بحسب الاستعمال |
| Google Dataset Search | بيانات | مؤجل؛ فهرس لا حقوق تنزيل |
| Figshare | بيانات | مؤجل |
| Data World | بيانات | مؤجل |
| Nasdaq Data Link | بيانات مالية | مؤجل، تراخيص وخطط مستقلة |
| FRED | اقتصاد | مؤجل، شروط السلاسل |
| SEC EDGAR | إفصاحات | [API](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)، لا أسعار لحظية |
| PyPI | حزم | [JSON API](https://docs.pypi.org/api/json/)، مؤجل؛ تحقق باسم حزمة محدد |
| NPM | حزم | مؤجل |
| Docker Hub | حاويات | مؤجل؛ صورة غير موثوقة لا تُشغّل |
| Conda Forge | حزم | مؤجل |
| Crates.io | حزم | مؤجل |
| arXiv | أبحاث | مؤجل |
| Semantic Scholar | أبحاث | مؤجل |
| SSRN | أبحاث | مؤجل |
| ResearchGate | أبحاث | مؤجل |
| Libraries.io | فهرسة | مؤجل |
| Ecosyste.ms | فهرسة | مؤجل |
| AlternativeTo | بدائل | مؤجل |
| Product Hunt | اكتشاف | مؤجل |

لا تُعتبر أي منصة مجانية بالكامل، ولا توثق هذه القائمة حقوق الاستخدام التجاري لكل مورد.
المراجع للوصلات: [GitHub](https://docs.github.com/en/rest/search/search)،
[GitLab](https://docs.gitlab.com/api/projects/)،
[HF](https://huggingface.co/docs/hub/api)،
[Zenodo](https://developers.zenodo.org/)،
[OpenAlex](https://help.openalex.org/api/authentication/)،
[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/).
انظر كذلك سجلات المشروع `docs/data-source-registry.md` و
`docs/provider-license-matrix.md` و`docs/FREE_DATA_SOURCE_POLICY.md`.

## القوة العاشرة: مراحل قرار المراجعة

1. البحث: صياغة فجوة تقنية واستعلامات قابلة للتكرار.
2. الجلب: metadata عامة فقط عبر نقطة اتصال HTTPS ثابتة، طلب واحد لكل مصدر في الدورة.
3. المصدر: إثبات المالك والإصدار الثابت وحق الوصول.
4. الترخيص: رخصة الكود والتبعيات والأصول والأوزان والبيانات وحقوق إعادة التوزيع منفصلة.
5. الأمن: مراجعة الكود والاعتمادات وSBOM وOSV وإشارات OpenSSF؛ لا يكفي scanner.
6. المعارضة: تحقق نقدي من البدائل والتكرار ومخاطر التشغيل.
7. التوافق: إثبات بيئة التشغيل والإصدارات وعدم كسر العقود الحالية.
8. الاختبار: بيئة معزولة بلا أسرار أو اتصال غير مصرح؛ لا تثبيت تلقائي.
9. التقييم: مقارنة مع خط أساس فعلي قبل الادعاء بالفائدة.
10. الاعتماد: أهلية للمراجعة اليدوية فقط ثم PR واختبارات CI؛ لا merge أو تنفيذ تلقائي.

`review_gate(candidate, revision, evidence)` يطلب أدلة المراحل الجوهرية الخمس
(provenance/license/security/compatibility/utility) بمرجع ثابت (SHA-1/SHA-256)،
ومصدر مطابق وتاريخ وهوية المراجع. يحتاج license إلى verified_license وcommercial_use،
ولأي أصل غير الكود إلى asset_rights_verified. هذه حقول إقرار يدوي غير موقعة لا تحقق
هوية المراجع أو مضمون الدليل؛ لا تستخدم كسلطة آلية. GPL/AGPL ومجهول الرخصة خارج المسار
المسموح افتراضيا. دليل حقوق البيانات المالية مستقل.
كل مرشح quarantined وexecution_grade=false حتى بعد قرار أهلية مراجعة التكامل.

## ملف MASTER

ابدأ بفجوات البيانات الأمريكية: بيانات minute OHLCV لرموز SPY وQQQ وSPX وNDX،
الأوبشن التاريخي intraday و0DTE وbid/ask وGreeks، ثم التعلم والتقييم خارج العينة.
فائدة أصل البيانات تُختبر على زمن المزود، المنطقة الزمنية، التغطية، الفجوات والتكرار،
التعديلات وهوية العقد OCC والفواصل 1/5/15 دقيقة. بيانات الإغلاق لا تحل محل intraday.
لا تكرار لعمل oss_review السابق ولا مساس ببوابة v11 أو جدول السوق أو حالة التداول.

## حدود الإصدار

لا يوجد تنزيل أو scan أمني فعلي للمرشحين، ولا ربط مصرح بالأصول، ولا اختبار ربحية.
متانة HTTP: حجم 4 MiB/timeout 10s لكل طلب، منع جميع redirects، نقطة اتصال معروفة،
لا إرسال مفاتيح، لا إعادة محاولة تلقائية. لا يُستخدم محرك سوق البيانات المشترك لأنه
ليس مصمما لحد هذه الاستجابة ورفض redirects. تقارير الأخطاء لا تخزن نص استجابة أو أسرار.
لا جدولة آلية أو اكتشاف دوري بعد؛ تشغيل يدوي من بيئة اتصال مصرح بها.

## سجل تحقق أولي — 2026-12-30

- 18 اختبار وحدة محلي ناجح، منها ثمانية أشكال استجابات، رفض الترخيص غير المؤكد،
  فشل الأمن والمراجعة الناقصة، اختلاف SHA، رفض المصدر الخاص، تكرار المرشح و429.
- compileall نجح. pytest وRuff غير مثبتين في بيئة الاختبار المحلية؛ CI الكلي مطلوب.
- تجربة اتصال مباشرة قبل تعديل تحقق روابط المرشحين: الاستعلام
  `US stock market OHLCV` بحد نتيجتين لكل وصلة. GitHub: 2، GitLab: 0،
  HF models: 0، HF datasets: 0، OpenAlex: 2، Crossref: 2.
  Codeberg: HTTP 429؛ Zenodo: timeout. 6 وصلات استجابت، و6 مرشحين إجمالا،
  صفر اعتماد. لم يتم تجاوز القيود أو تنزيل الأصول.
- مثال مرشح: https://github.com/irachex/open-stock-data؛ الترخيص لم يظهر في استجابة
  البحث، ولذلك لا يعتمد. الأمثلة نتائج بحث وليست توصية أو دليل جودة.

- بعد تشديد تحقق الروابط، نجحت تجربة `options historical data SPY` عبر GitHub وOpenAlex وCrossref (2 نتيجة لكل منها؛ صفر اعتماد). من المرشحين `waterscep/sks-options-dataset-hist` (MIT معلنة للكود فقط؛ حقوق البيانات غير مثبتة) و`erikmattheis/equity-minute-data` (لم تظهر الرخصة). لا تحميل أو اعتماد.

## تشغيل الاكتشاف الأسبوعي

تعمل مهمة GHAZI Global Discovery يوم السبت الساعة 06:21 بتوقيت الرياض وتعرض تقريرًا في ملخص GitHub Actions.
تستخدم مهمة التداول استعلامات متناوبة أسبوعيًا حول بيانات الدقيقة والعقود وتكاليف الاختبار. يمكن تشغيل الملفات الأخرى يدويًا.
تشغل محليًا بالأمر `python -m ghazi_global_discovery.weekly --profile master`.
تُستبعد المستودعات المؤرشفة أو التي ثبت غياب نشاطها لسنتين، والروابط المفقودة أو غير المطابقة للمصدر،
وتُوحّد روابط DOI. النشاط المجهول يبقى قيد العزل. الترتيب بعدد المطابقات النصية فقط.
عند مراجعة الكود وحده يلزم تحديد asset_scope بقيمة code_only والتحقق من code_only_verified
وإلا تلزم مراجعة حقوق الأصول منفصلة. لا تُثبت هذه الإقرارات اليدوية سلامة أي مورد تلقائيًا.

يستخدم ملف التداول مرشحًا نصيًا إضافيًا ويستبعد رابطَي أرشيف Dubach المعروفين من قائمة الاكتشاف الجديد.
تطابق ملف التعريف الأصلي في نسخة SKS مع نسخة الأرشيف المثبتة لدينا، ولم يُثبت اختلاف مصدر البيانات.
نتائج البحث قد تفوت بعض الأدوات العامة. لا تعني قلة النتائج غياب أدوات أخرى.

## الإصدار الثاني V2 — 2026-12-30

يغطي CLI جديد 18 وصلة (الثماني السابقة وعشر إضافية؛ Codeberg موجود سابقًا).
جميع المنصات الإحدى عشرة المطلوبة مدرجة في الوصلات، لكن الاتصال الفعلي ليس
ناجحًا لكل منصة. يظل المسار الأسبوعي السابق دون تغيير، وتوجد خطوة V2 عامة
في التشغيل اليدوي لـ GitHub Actions بعد اعتماد workflow على الفرع الرئيسي.

```bash
python -m ghazi_global_discovery.v2 --list-sources
python -m ghazi_global_discovery.v2 --query "stock market data" --limit 5 --format markdown
python -m ghazi_global_discovery.v2 --query "options data SPY" --source github --source gitea --source forgejo --format markdown
python -m ghazi_global_discovery.v2 --query "python" --source sourceforge --target sourceforge=forge --source bitbucket --target bitbucket=atlassian --source azure-devops --target azure-devops=dnceng/public
```

في Termux: Python 3.10+ وGit، ثم من مستودعك شغّل CLI. يمكن حفظ JSON محليًا
وإرفاقه في ChatGPT، أو قراءة ملخص GitHub Actions من خلال اتصال GitHub.
لا يوجد MCP مستضاف أو ربط تلقائي جديد بحساب ChatGPT؛ هذا واجهة CLI/JSON
قابلة لإعادة الاستخدام. لا ترسل مفاتيح إلى المحادثة أو المستودع؛ استخدم متغيرات
بيئة محلية لمفاتيح محددة للقراءة فقط.

| المنصة | نوع الربط | التحقق الفعلي |
|---|---|---|
| Gitee | بحث REST | محاولة: timeout؛ لا تجاوز |
| GitCode | REST search | token مطلوب بحسب وثائق API؛ لم يتوفر |
| SourceForge | REST مشروع معروف | 200؛ مرشح واحد من مشروع forge |
| Codeberg | REST search الموجود | 429؛ لا إعادة محاولة |
| Bitbucket | REST workspace | 200؛ نتيجتان من atlassian |
| Gitea | REST public instance gitea.com | 200؛ نتيجتان |
| Forgejo | REST public instance code.forgejo.org | 200؛ نتيجتان |
| SourceHut | GraphQL قراءة owner | token واسم مستخدم مطلوبان؛ لم يتوفر |
| Launchpad | REST project search | 200؛ نتيجتان في اختبار Python |
| Radicle | public seed listing | iris.radicle.network: 302؛ رفض التحويل، schema غير مؤكدة حيًا |
| Azure DevOps | REST organization/project | 200؛ نتيجة وصفية واحدة؛ لا مرشح نهائي بعد التصفية |

اختبار V2 عبر المصادر الستة المستجيبة: 9 مرشحين بعد التصفية، 0 اعتماد.
استعلام إضافي stock market عبر Gitea/Forgejo/Launchpad أعاد 0/0/3؛
ليس إثباتًا لفائدة بيانات السوق. النتائج في الاختبارات الوصفية المذكورة ليست
توصيات. جميع التراخيص لم تظهر في عينة المرشحين الأولى. لا تنزيل ولا تشغيل.
GitCode وSourceHut لم تُجرب وصلاتهما الموثقة بمفاتيح حقيقية؛ مخططات الاختبار محاكاة.
Radicle نقطة اتصال تجريبية لم تستجب؛ لا تدّعي توافق مخططها مع البيانات الحية.
Gitea وForgejo مثيلان عامان محددان وليسا بحثًا في كل الخوادم، ولا يدعمان عناوين
مخصصة غير مدرجة؛ يسمح بذلك فقط بتغيير مدروس لقائمة المضيفين.
Bitbucket وAzure وSourceForge وSourceHut وRadicle عينات ذات نطاق محدد، ليست بحثًا عالميًا.
matched_terms ترتيب نصي محض؛ ترخيص معلن من API لا يثبت حقوق البيانات.

```bash
# إدخال محلي مخفي، لا تحفظ المفتاح في Git.
read -rs GHAZI_GITCODE_TOKEN; export GHAZI_GITCODE_TOKEN
python -m ghazi_global_discovery.v2 --source gitcode --query "stock market" --limit 3
unset GHAZI_GITCODE_TOKEN
read -rs GHAZI_SOURCEHUT_TOKEN; export GHAZI_SOURCEHUT_TOKEN
python -m ghazi_global_discovery.v2 --source sourcehut --target sourcehut=USERNAME --query "market"
unset GHAZI_SOURCEHUT_TOKEN
```

Token GitCode: تصريح قراءة فقط، في Authorization header طبقًا لدليل REST العام؛
تأكيد هل يسمح endpoint الخاص بالبحث بهذه الطريقة ينتظر الاختبار المصرح.
SourceHut: صلاحيات READ PROFILE وREPOSITORIES؛ GraphQL query ثابت، لا mutations،
تصفية PUBLIC فقط. لا إرسال مفاتيح لأي مصدر آخر. لا طلبات مصادق عليها ضمن CI.
لا إعادة محاولة تلقائية أو متابعة redirects، والتحقق من المضيف والمسار وGET
(باستثناء استعلام GraphQL الثابت). حجم الاستجابة 4 MiB ومهلة 8 ثوان للوصلة الجديدة.
النتائج المعادة سجلات وصفية غير موثوقة؛ لا تنفيذ أي محتوى فيها.
37 اختبار unittest محلي ناجح (26 سابقًا +11 إضافي) وcompileall ناجح.
المراجعة اليدوية لحقوق الأصل وإصداره وفحص التبعيات والأمن والفائدة لازمة قبل الدمج الخارجي.
الروابط المرجعية للمزودين تعرض عبر --list-sources. لا تضف أسرار تداول أو تغير حالة السوق.

### تصحيح الدقة V2.1

ملف master هو الافتراضي ويطبّق مرشح الصلة والنشاط والمرايا حتى مع --query.
للبحث العام صراحة استخدم --unfiltered أو ملفًا آخر مثل --profile assistant.
كلمة SPY تحتاج سياقًا ماليًا مستقلًا؛ تستبعد دلائل التجسس والأقمار الصناعية والخيال
والأسواق الأجنبية المعروفة. المرشح النصي متحفظ وقد يستبعد نتائج مفيدة غامضة أو يفوّت
أسواقًا غير معروفة؛ لا يثبت التغطية الأمريكية أو صلاحية البيانات.
يعرض Markdown العدد المسترجع (Returned) والمتبقي (Kept) وأسباب خطأ النقل.
اختبار اتصال فعلي بتاريخ 2026-12-30 باستخدام "SPY options historical data" و10 نتائج
لكل من GitHub وOpenAlex وCrossref وZenodo: 40 نتيجة، 17 مرشحًا بعد التصفية، 23 استبعادًا.
لم يعتمد أي مرشح ولم ينفذ أي كود خارجي. 40 اختبار وحدة ناجح محليًا، بما فيه اختبارات
عناوين غير ملائمة من مخرجات Termux وتحقق من استمرار مرشح master مع الاستعلام الصريح.

```bash
python -m ghazi_global_discovery.v2 --profile master --query "SPY options historical data" --source github --source openalex --source crossref --source zenodo --limit 10 --format markdown
```

### V3 — القوة العاشرة: سجل أدلة وعزل المرشحين

عشر نقاط مراجعة برمجية (ليست عشرة وكلاء مستقلين): الاكتشاف، البيانات، الترخيص،
الأمن، التوافق، البحث، الذكاء، المعارضة، الاختبار والاعتماد. تظهر الحالة observed
عند وجود ملاحظة أو مرجع فقط، وpending عند عدم التحقق، وblocked عند منع الاعتماد.
لا تتحول نتيجة أو ملف JSON أو ترخيص MIT أو بصمة إصدار إلى موافقة.
يبقى review_gate السابق للمراجعة البشرية المستقلة، ولا يمنح سلطة دمج تلقائي.

سجل master_audit_20261230.json يحفظ 17 مرشحًا من تقرير Termux السابق. فُحصت
مستودعات GitHub السبعة مجددًا عبر GitHub، وثبتت بصمات الإصدارات وREADME، وملفات
MIT الخمسة. ملف LICENSE لم يُسترجع في اثنين؛ لا يعني ذلك إثبات عدم وجود رخصة.
الملاحظات من README وليست نتائج اختبار المرشحين. السجلات البحثية العشرة
من التقرير السابق، لم تُراجع النصوص أو حقوقها مستقلاً. لا بيانات سوق منزلّة،
لا اختبارات خارج العينة، لا حسابات وساطة، لا أكواد خارجية ولا صلاحية تنفيذ.
لا تُعامل العينة المعلنة كبيانات مستقلة أو مرخصة حتى يتم التحقق.

```bash
# يعيد عرض سجل الأدلة التاريخي دون شبكة
python -m ghazi_global_discovery.v3 --snapshot
# بحث حي بمصادر V2 ثم فرز الأدلة (قد تظهر مصادر غير متاحة)
python -m ghazi_global_discovery.v3 --profile master --query "SPY options historical data" --source github --source openalex --limit 10
# JSON للقراءة في ChatGPT أو الأدوات المحلية
python -m ghazi_global_discovery.v3 --snapshot --format json
# إعادة تقييم تقرير V2 محلي محفوظ (غير موثوق، لا يمنح اعتمادًا)
python -m ghazi_global_discovery.v3 --report discovery.json
```

لا تغيير لجداول التشغيل أو منطق إشارات السوق؛ خطوة CI جديدة محلية بلا شبكة.

### V4 — تدقيق بيانات السوق التاريخية (بحث فقط)

مصادر الأولوية: Alpaca وMassive وHistoricalData.net وCboe DataShop وDatabento.
السجل market_sources_20261230.json يتضمن روابط الشروط والخطط، ويميز بين
REST المجاني المعلن والاشتراك والرصيد الترويجي والعينة. لا يفترض حق الاستخدام
التجاري أو إعادة التوزيع أو أن اشتراك MCP هو الخطة المجانية.

اختبار اتصال فعلي عبر وصلات ChatGPT: SPY (IEX)، وعقد SPY250616C00600000
من Alpaca وMassive، بتاريخ 2025-06-16 من 13:30 إلى 13:44 UTC. 15 صفًا
لكل سلسلة، 45 صفًا إجمالًا؛ جميعها اجتازت قواعد التوقيت وOHLCV، و15/15
من دقائق العقد تطابقت في OHLCV. التحقق محدود بعقد وربع ساعة؛ الموردان
قد يشتركان في أصل OPRA. لم نتحقق من NBBO أو الصفقات الفعلية أو OI أو Gamma،
ولم تُخزن الأسعار الخام أو مفاتيح API أو تضاف صلاحيات تداول آلي.
توقيت الشمعة ليس توقيت عرض/طلب. لا نستنتج تنفيذًا أو ربحية من الشموع.

```bash
# عرض سجل المصادر ونتيجة الاختبار التاريخي المحفوظة (لا اتصال جديد)
python -m ghazi_global_discovery.v4
# اختبار ملف محلي مصرح به؛ النتائج مجاميع فنية فقط
python -m ghazi_global_discovery.v4 --audit authorized_local_bars.json
```

مدخل التدقيق: كائن JSON بمفاتيح symbol وstart وend (UTC شاملان لدقائق كاملة)
وseries (مصدر واحد أو اثنان باسم ثابت وقائمة شموع t/o/h/l/c/v).
يدعم t بصيغة ISO مع منطقة زمنية أو ملي ثانية Unix. يرفض الشموع المكررة
وغير المرتبة والقيم غير المحدودة والشاذة؛ لا يملأ الدقائق الناقصة أو يستنتج
أن غياب تداول عقد يعني عطلًا في المصدر. يعد نوافذ 5 و15 دقيقة الكاملة
فقط؛ لا يختبر استراتيجية ولا يستنتج توقيت quote. المقارنة العددية ليست
تأكيدًا لاستقلال المصدر. لا تخزن ملفات السوق في Git ولا تنقلها لطرف غير مرخص.
خطوة CI بلا شبكة؛ لا تعديل بمحركات السوق أو جدولة الإنتاج.

### V5 — اكتشاف السيولة والتدفقات خارج GitHub

سجل liquidity_sources_20261230.json: 21 مرشحًا/مرجعًا من 13 منصة ومزودًا،
عبر البحث في المصادر العامة المفهرسة لا عبر توصيل جميع واجهاتها من جديد.
يحتوي على حالة كل مصدر وحقوقه المعلقة. لا يُنزّل أي ملف gated أو مدفوع،
ولا يُشغّل كودًا خارجيًا. OCC يوثق تنزيل OI وتقارير الحجم، لكن شروط الموقع
تقيد الوصول الآلي والاستخدام التجاري؛ لا إضافة موصل تلقائي بلا إذن.
Syncster على Hugging Face يعلن بيانات دقيقة كثيرة لكنه gated وlicense other،
وشموع فقط؛ لا إرسال معلومات شخصية أو طلب وصول أو تجاوز شروط.
SourceForge/Gitee/GitLab/GitCode أدوات منهجية أو أمثلة وليست مصدر أسعار أمريكية.
Codeberg وSourceHut وGitea وLaunchpad حالت دونها robots في البحث المفهرس؛
لا تجاوز. تبقى موصلات V2 السابقة كما هي.

اختبار قراءة حقيقي: Alpaca أعاد 48 صفقة مفردة لعقد SPY250616C00600000 خلال
2025-06-16 13:30:00 إلى 13:30:10 UTC. جميعها صالحة بنيويًا؛ سجل متطابق
إضافي غير محسوم بدون معرّف صفقة، لم نحذفه أو نستنتج حجمًا نهائيًا.
لم يُرجع موصل Massive الصفقات أو NBBO بسبب غياب صلاحية الخطة.
لم تُسترجع عروض تاريخية متزامنة، وبالتالي لجميع الصفقات موقع سعري غير معلوم.
لا تعني الصفقة عند العرض أو الطلب معرفة الجهة المبادرة أو هوية المستثمر.
لا OI محققًا ولا Gamma Flip ولا وضع صانع سوق مستنتجًا. لا أسعار خام في Git.

```bash
# سجل مصادر واختبار محفوظ، بلا شبكة
python -m ghazi_global_discovery.v5
# فحص ملف محلي مصرح به، دون عرض أسعار أو إرسال البيانات
python -m ghazi_global_discovery.v5 --audit authorized_prints.json
# بحث محلي عبر منصات V2 لأدوات الحوسبة الصينية (بدون فرض مطابقة إنجليزية)
python -m ghazi_global_discovery.v2 --query "期权 定价" --source gitee --unfiltered --limit 5 --format markdown
```

مدخل V5: symbol وstart وend (نافذة نصف مفتوحة، يوم واحد بحد أقصى)، trades
(t,p,s وx,c اختياريان)، quotes (t,bid,ask,bid_size,ask_size)، وmax_quote_age_ms
اختياري 1000 افتراضيًا. الطابع ns الصحيح أو RFC3339 مع منطقة، بحد 9 أرقام كسرية.
يقارن السعر بعرض سابق زمنيًا فقط، ويرفض التزامن أو العروض القديمة أو الملتبسة.
تصنيف موقع السعر تشخيص وصفي وليس إشارة شراء/بيع؛ لا يصادق على NBBO أو
تغطية الشريط أو صفقة منفذة أو أهلية سوقية أو ترخيص. لا وظائف تداول أو نشر آلي.

### V6 — أرشيف بحث محلي واختبار زمني أولي

SQLite محلي خارج المستودع في دليل خاص 0700 وملف 0600. الإضافة تتطلب
تصريح المستخدم الصريح بحق التخزين ومرجع الترخيص؛ لا يعني ذلك تحقق المحرك من
الحقوق قانونيًا. تحفظ الجلسة مفاتيح المصدر/التغذية/الرمز/اليوم والبصمة
SHA-256 ومرجع الحقوق والدقائق الناقصة. إعادة الاستيراد المطابق لا تكرر
السجلات، والنسخة المتعارضة ترفض دون الكتابة فوق الأصل. يرفض المدخلات
المعيبة والمكررة؛ نقص الدقائق موثق ولا يملأ. الحد 366 جلسة لكل ملف أرشيف
بحثي؛ لا نشر أو مزامنة تلقائية أو تغيير لمخازن السوق الحالية.

اختبار فعلي مؤقت في الذاكرة عبر Alpaca IEX، SPY، جلسات 16 و17 و18 يونيو
2025 من 13:30 إلى 19:59 UTC. 1163 دقيقة سليمة من 1170 متوقعة، 7 غائبة،
227 نافذة 5 دقائق و71 نافذة 15 دقيقة مكتملة. لا أسعار خام بقيت في مساحة
العمل؛ سجل archive_pilot_20261230.json يحفظ مجاميع QC فقط. لا تضمن IEX
تغطية السوق الكامل؛ قد يغيب تداول دقيقة من تغذية محدودة، لا تستنتج عطلًا.

اختبار أولي للسهم فقط: يختار بين زخم/ارتداد من أول يومين، ثم يقيس اليوم
الأخير دون إعادة اختيار. الإشارة من شمعتين مكتملتين ثم قياس بديل من افتتاح
الشمعة التالية إلى إغلاقها؛ لا يفترض عرضًا/طلبًا أو تعبئة أو عائدًا محققًا.
افتراض تكلفة 10 نقاط أساس لكل محاولة، لا تكلفة مقاسة. كلا الفريمين
لهما متوسط بديل صافي سلبي في اليوم المحجوز؛ لا اعتماد أو ادعاء ربحية.
لا اختبار عقود أو نموذج AI أو تعميم من ثلاث جلسات ولا ربط بمحرك الإنتاج.

```bash
# تقرير الاختبار المحفوظ بلا شبكة ولا بيانات خام
python -m ghazi_global_discovery.v6 --pilot
# إذا كنت مخولًا بتخزين ملف جلسة، أنشئ مخزنًا خاصًا خارج Git
mkdir -p -m 700 "$HOME/.ghazi-discovery"
python -m ghazi_global_discovery.v6 --db "$HOME/.ghazi-discovery/research.sqlite" \
  --import-session authorized_session.json --rights-ref "مرجع الترخيص المصرح" --confirm-storage-rights
# إحصاء الأرشيف ثم القياس الزمني التجريبي بعد استيراد ثلاث جلسات على الأقل
python -m ghazi_global_discovery.v6 --db "$HOME/.ghazi-discovery/research.sqlite"
python -m ghazi_global_discovery.v6 --db "$HOME/.ghazi-discovery/research.sqlite" \
  --benchmark alpaca iex SPY --width 5 --cost-bps 10
```

مدخل JSON لكل جلسة: source وfeed وsymbol وkind (stock أو option) وstart وend
UTC في يوم واحد (حدود شاملة) وbars قائمة حقول t/o/h/l/c/v. نوع option
يحتاج رمز OCC مضغوط ولا يثبت معيارية العقد؛ اختبار baseline يرفض الخيارات.
النوافذ 5/15 دقيقة محاذاة الساعة وكاملة فقط ولا تعبر فجوات/جلسات مختلفة.
لا مفاتيح API جديدة، لا شبكة في CLI، ولا إذن شراء أو توزيع بيانات.

### V7 — مقارنة متعددة الأصول بالاختبار الزمني المتحرك

اختبار فعلي جديد عبر Alpaca IEX (تغذية محدودة وليست SIP كاملة) لـ SPY وQQQ
وNVDA وTSLA وAMD في 15 يوم تداول بين 7 و25 يوليو 2025. 75 جلسة-أصل، وليست
75 يومًا مختلفًا. 28,651 دقيقة سليمة من 29,250 متوقعة، 599 غائبة، 5,362
نافذة 5 دقائق و1,583 نافذة 15 دقيقة مكتملة؛ لا تعبئة للفجوات. لا بيانات
عقود، لا NBBO، لا بيانات خام أو مفاتيح منشورة؛ المعالجة مؤقتة في الذاكرة
وتم حذف ملفات الإدخال المؤقتة. ملف walk_forward_pilot_20261230.json
يحفظ مجاميع التحقق والنتائج التشخيصية فقط، لا أسعار أو عوائد مفصلة.

أربع قواعد ثابتة: الزخم، الارتداد، اختراق نطاق ثلاث شموع سابقة، وزخم
مشروط بالحجم. مرجعان: عدم المحاولة والاتجاه الطويل الثابت. الحجم ليس
سيولة دفتر أو دليل مؤسسات. الإشارة بعد أربع شموع مكتملة، وقياس بديل من
افتتاح الشمعة التالية لإغلاقها؛ كل الشموع الخمس متتابعة بلا فجوات. لا
استخدام للشمعة المستقبلية في الإشارة. لكل أصل وفريم: خمس جلسات تدريب
متحركة ثم جلستان خارج العينة، دون تكرار يوم اختبار. يختار التدريب
فقط قاعدة ذات متوسط صافي بديل موجب وبحد أدنى 20 محاولة، وإلا flat.
التكلفة 10 نقاط أساس افتراضية لكل محاولة لا قياس تنفيذ؛ فحص حساسية
0/5/10/20 دون تغيير القرارات. مقارنات القواعد الثابتة تشخيصية فقط.

47 تقسيمًا اختباريًا صالحًا عبر 10 توليفات أصل/فريم، 3,168 فرصة خارج
العينة (ليست صفقات منفذة). كل اختيار تدريب كان flat؛ لا قاعدة ثابتة
موجبة بعد التكلفة المفترضة، وبعضها موجب دون تكلفة. QQQ في 15 دقيقة
لديه 6 فرص في يومي اختبار فقط، وTSLA 15 دقيقة لديه تسعة أيام بفرص
مقابل هدف 10 أيام. ليست عينة كافية لتأكيد ربحية أو دقة النموذج، ولا يجوز
إعادة تحسين القواعد ثم الادعاء أنها نتائج مستقلة في نفس الفترة.
لا إشارات تداول أو أوامر أو ترقية تلقائية؛ بيانات الأسهم فقط.

```bash
# تقرير تاريخي محفوظ دون اتصال
python -m ghazi_global_discovery.v7 --pilot
# على أرشيف V6 المحلي المصرح، وليس على بيانات الإنتاج
python -m ghazi_global_discovery.v7 --db "$HOME/.ghazi-discovery/research.sqlite" \
 --source alpaca --feed iex --symbol SPY --symbol QQQ --symbol NVDA --symbol TSLA --symbol AMD --cost-bps 10
```

### V8 — global technology lab (optional, research only)

V8 retains all 18 V2 discovery adapters, and adds four explicit bounded public
metadata endpoints: arXiv, Semantic Scholar, PyPI exact package lookup, and OSV
exact package/version advisory lookup. Six further services are catalogued as
references, scoped/authorization-review or metadata via V2; not live connectors.
No auto-install, no external code copying, no automatic approval, no provider
credentials used, no automatic external queries by CI. Metadata/license claims
are not license or security clearance. Live endpoint calls from this execution
environment returned unavailable; retry only from an authorized network, obey
each provider's rate limits and terms, and never loop on HTTP 429.

```sh
python -m ghazi_global_discovery.v8 --snapshot
python -m ghazi_global_discovery.v8 --catalog
python -m ghazi_global_discovery.v8 --lab
python -m ghazi_global_discovery.v8 --source arxiv --query "option pricing"
python -m ghazi_global_discovery.v8 --source semantic-scholar --query "option pricing"
python -m ghazi_global_discovery.v8 --source pypi --query numpy
python -m ghazi_global_discovery.v8 --source osv --query numpy --version 2.3.5
python -m ghazi_global_discovery.v8 --db /private/archive.sqlite --source alpaca --feed iex --symbol SPY
```

The lab runs only explicitly invoked, already installed NumPy, SciPy, pandas
and scikit-learn; unavailable packages are recorded, not installed. Native
Termux package compatibility is not established. Installed metadata is not an
audit of upstream release provenance. Local synthetic numerical checks passed
for all four libraries; `pip check` found no broken requirements, not a
vulnerability scan. QuantLib, River, Optuna were unavailable. No foreign project
or code added to production. Optional archive benchmark predicts next completed
bar's positive open-to-close label, using only previous contiguous bars, with
five sessions of training and two held-out sessions per fold. Preprocessing is
fitted only on training. A training-label prior is the comparison baseline.
Brier score is a research diagnostic, not an externally calibrated probability
or trading returns.

Snapshot: fresh Alpaca IEX SPY 5-minute bars, 2025-08-04 through 2025-08-22,
15 sessions, 1,170 structurally valid bars, zero missing at provider 5m resolution,
5 chronological folds / 750 holdout rows. Logistic regression Brier 0.255397
versus prior 0.250108 (lower better); **failed to outperform**. No trade, quote,
options or profitability claims. Raw data not committed or persisted.
Data redistribution and production use rights remain unverified. No adoption
until the existing V3 review desks have substantive evidence, independent
security/license/compatibility checks and out-of-sample utility.

#### V8.1 — Termux live evidence and bounded error diagnosis

User-supplied Termux screenshot (2026-12-30): arXiv returned five research
metadata records, OSV returned zero reported findings for NumPy 2.4.4,
Semantic Scholar returned HTTP 429, and PyPI returned unavailable_or_invalid.
NumPy synthetic smoke passed, but `pip check` reported unsupported platform;
the native wheel compatibility/provenance is unresolved, and no package
installation or platform-tag override is authorized by this evidence.

PyPI supports release-scoped metadata (omitting the complete release history),
so query the actual installed version rather than the large project response:

```sh
python -m ghazi_global_discovery.v8 --source pypi --query numpy --version 2.4.4
```

The 512 KiB cap remains unchanged; transport errors, invalid payloads, oversized
responses and HTTP 429 are distinguished without exposing raw exception bodies.
A numeric Retry-After is surfaced when present; no automatic retry or bypass.
PyPI failure cause remains unconfirmed until an actual device re-test.

### V9 — portable adoption lab

Two additional opt-in official metadata endpoints: DataCite DOI search and
Ecosyste.ms exact PyPI ecosystem package lookup. No returned links are followed.
Both local transport probes were unavailable; no live success claimed. The
Termux screenshot for V8.1 separately reports successful arXiv, PyPI exact
NumPy 2.4.4 release and OSV lookup; Semantic Scholar 429, no retry/bypass.
The displayed NumPy compatibility warning remains unresolved.

```sh
python -m ghazi_global_discovery.v9 --snapshot
python -m ghazi_global_discovery.v9 --report
python -m ghazi_global_discovery.v9 --source datacite --query "option pricing"
python -m ghazi_global_discovery.v9 --source ecosystems --query numpy
python -m ghazi_global_discovery.v9 --package numpy --version 2.4.4
python -m ghazi_global_discovery.v9 --db /private/archive.sqlite --source alpaca --feed iex --symbol SPY
```

The package dossier joins release-scoped PyPI metadata, exact OSV advisory lookup
and ecosystem metadata. It never clears security, license, compatibility or
adoption gates. An optional installed packaging library compares advertised
wheel tags to interpreter tags; matching tags do not establish native ABI
compatibility. There is no installation, download, signature verification,
or platform tag override. Optional lab tests only preinstalled libraries;
QuantLib, River and Optuna have bounded synthetic probes but were not installed
in this execution environment. The dependency-free numerical lab uses standard
Python for Black–Scholes European synthetic pricing, implied-volatility
bisection and a chronological L2 logistic model.

New actual historical test: Alpaca IEX SPY, September 2–22 2025, 15 trading
sessions, 1,170 structurally valid provider 5m bars and zero missing 5m
intervals. Both models evaluated the same 750 held-out rows: stdlib Brier
0.258678, scikit-learn 0.258969, prior 0.251092 (lower better). Neither
beat the prior; no promotion. European synthetic IV roundtrip passed;
no options fills, economic returns, quote or rights validation. Raw
prices not stored in the repository. CI runs offline snapshot/tests only.
