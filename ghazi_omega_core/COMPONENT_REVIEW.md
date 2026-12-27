# فرز مكونات التداول • 27 ديسمبر 2026

المرجع `96e6bc1d59459ae3bf935dc32a14a849b7ac7c82` في طلب الدمج 583. قورنت ملفات `requirements.txt` و`requirements-omega-research.txt` و`ghazi_omega_core/radar_v8/sec_context.py` بنصوص التراخيص في المستودعات الأصلية ووثائق OpenBB. الروابط تشير إلى فروع متغيرة. وجود التبعية لا يثبت تشغيلها في الإنتاج.

| المكوّن ومرجع الترخيص | ترخيص الشفرة | القرار أو شرط القبول |
|---|---|---|
| [PrefectHQ/prefect](https://github.com/PrefectHQ/prefect/blob/HEAD/LICENSE) | Apache-2.0 | تأجيل خادم جدولة آخر لتجنب تضارب المهام |
| [prometheus/prometheus](https://github.com/prometheus/prometheus/blob/HEAD/LICENSE) | Apache-2.0 | تأجيل جامع المقاييس حتى توفر مضيف مجاني دائم |
| [grafana/grafana](https://github.com/grafana/grafana/blob/HEAD/LICENSE) | AGPL-3.0 | تأجيل خادم العرض ومراجعة التزامات التعديلات الشبكية |
| [jd/tenacity](https://github.com/jd/tenacity/blob/HEAD/LICENSE) | Apache-2.0 | مرشح لإعادة GET المؤقتة فقط مع سقف زمني واحترام Retry-After دون إعادة الحظر التعاقدي |
| [valkey-io/valkey](https://github.com/valkey-io/valkey/blob/HEAD/COPYING) | BSD-3-Clause | تأجيل الطوابير الدائمة حتى إثبات الحاجة لعدة عمال |
| [louislam/uptime-kuma](https://github.com/louislam/uptime-kuma/blob/HEAD/LICENSE) | MIT | مراقب مستقل يحتاج مضيفًا، استجابة 200 لا تثبت حداثة الأسعار |
| [open-telemetry/opentelemetry-python](https://github.com/open-telemetry/opentelemetry-python/blob/HEAD/LICENSE) | Apache-2.0 | تأجيل التتبع الموزع حتى حجب الأسرار قبل التصدير |
| [docker/compose](https://github.com/docker/compose/blob/HEAD/LICENSE) | Apache-2.0 | اختبار محلي مع محرك مجاني دون افتراض مجانية Desktop |
| [microsoft/qlib](https://github.com/microsoft/qlib/blob/HEAD/LICENSE) | MIT | تأجيل بيئة تدريب ثانية حتى تثبيت الاختبار الزمني |
| [AI4Finance-Foundation/FinRL](https://github.com/AI4Finance-Foundation/FinRL/blob/HEAD/LICENSE) | MIT | محاكاة فقط، استبعاد موصلات التداول |
| [unit8co/darts](https://github.com/unit8co/darts/blob/HEAD/LICENSE) | Apache-2.0 | تأجيل نماذج السلاسل الثقيلة حتى تفوق خط الأساس |
| [Nixtla/neuralforecast](https://github.com/Nixtla/neuralforecast/blob/HEAD/LICENSE) | Apache-2.0 | تأجيل PyTorch وكلفة التدريب |
| [mlflow/mlflow](https://github.com/mlflow/mlflow/blob/HEAD/LICENSE.txt) | Apache-2.0 | تأجيل خادم التجارب ومنع تصدير الآثار الخاصة |
| [evidentlyai/evidently](https://github.com/evidentlyai/evidently/blob/HEAD/LICENSE) | Apache-2.0 | مرشح لتدقيق الانحراف بعد توفر عينات معنونة |
| [SeldonIO/alibi-detect](https://github.com/SeldonIO/alibi-detect/blob/HEAD/LICENSE) | BUSL-1.1 | استبعاد من الإنتاج، التحول إلى Apache مرتبط بتاريخ كل إصدار |
| [dcajasn/Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib/blob/HEAD/LICENSE.txt) | BSD-3-Clause | تحسين المحافظ خارج النطاق ويتطلب محركات حل |
| [pola-rs/polars](https://github.com/pola-rs/polars/blob/HEAD/LICENSE) | MIT | تأجيل استبدال pandas حتى قياس الأداء |
| [duckdb/duckdb](https://github.com/duckdb/duckdb/blob/HEAD/LICENSE) | MIT | بحث خاص 1.5.6، يلزم فحص عجلات أندرويد |
| [questdb/questdb](https://github.com/questdb/questdb/blob/HEAD/LICENSE.txt) | Apache-2.0 | تأجيل خادم بيانات إضافي |
| [apache/arrow](https://github.com/apache/arrow/blob/HEAD/LICENSE.txt) | Apache-2.0 | تأجيل التبعية الثنائية حتى قياس جدوى النقل العمودي |
| [encode/httpx](https://github.com/encode/httpx/blob/HEAD/LICENSE.md) | BSD-3-Clause | تأجيل مع وجود requests وتجنب مضاعفة التوازي |
| [gerrymanoim/exchange_calendars](https://github.com/gerrymanoim/exchange_calendars/blob/HEAD/LICENSE) | Apache-2.0 | ضمن متطلبات التشغيل من 4.5 إلى ما دون 5، اختبار الإغلاق المبكر |
| [pydantic/pydantic](https://github.com/pydantic/pydantic/blob/HEAD/LICENSE) | MIT | مرشح للتحقق من بنية رسائل الواجهة |
| [OpenBB-finance/OpenBB](https://github.com/OpenBB-finance/openbb-docs/blob/main/content-odp/python/faqs/license.mdx) | V5 Apache-2.0 / V4 AGPL | تأجيل، صلاحيات كل مزود مستقلة |
| [lballabio/QuantLib](https://github.com/lballabio/QuantLib/blob/HEAD/LICENSE.TXT) | BSD-style | بحث خاص 1.38، لا يثبت تدفق العقود الفعلي |
| [JerBouma/FinanceToolkit](https://github.com/JerBouma/FinanceToolkit/blob/HEAD/LICENSE.txt) | MIT | تأجيل حتى إثبات صلاحية المصدر والحصة |
| [dgunning/edgartools](https://github.com/dgunning/edgartools/blob/HEAD/LICENSE.txt) | MIT | تأجيل الغلاف، مسار SEC المباشر موجود ويلزم تعريف العميل واحترام الحدود |
| [ProsusAI/finBERT](https://github.com/ProsusAI/finBERT/blob/HEAD/LICENSE) | Apache-2.0 | للشفرة فقط، تعليق الأوزان والبيانات حتى التحقق من حقوقها ولغة الأخبار |
| [stumpy-dev/stumpy](https://github.com/stumpy-dev/stumpy/blob/HEAD/LICENSE.txt) | BSD-3-Clause | تأجيل حتى قياس استهلاك الذاكرة وتوافق Numba |
| [TA-Lib/ta-lib](https://github.com/TA-Lib/ta-lib/blob/HEAD/LICENSE) | BSD-3-Clause | تأجيل، النواة الأصلية تتطلب فحص غلاف Python منفصلًا |
| [HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis/blob/HEAD/LICENSE.txt) | MPL-2.0 | مرشح لاختبار حدود الزمن والقيم المفقودة |
| [locustio/locust](https://github.com/locustio/locust/blob/HEAD/LICENSE) | MIT | حمل محلي اصطناعي فقط دون استهداف المورد |
| [microsoft/playwright](https://github.com/microsoft/playwright/blob/HEAD/LICENSE) | Apache-2.0 | أولوية لاختبار الجوال محليًا مع عزل الشبكة وفحص المتصفح |
| [Shopify/toxiproxy](https://github.com/Shopify/toxiproxy/blob/HEAD/LICENSE) | MIT | محاكاة الأعطال محليًا دون تمرير أسرار |
| [gitleaks/gitleaks](https://github.com/gitleaks/gitleaks/blob/HEAD/LICENSE) | MIT | مرشح لفحص الأسرار محليًا مع حجب القيم، CLI فقط |
| [aquasecurity/trivy](https://github.com/aquasecurity/trivy/blob/HEAD/LICENSE) | Apache-2.0 | مرشح لفحص الحزم بعد التحقق من مصدر قاعدة الثغرات |

[واجهات SEC الرسمية](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) للإفصاحات. لا تمنح هذه الواجهات إذنًا بتوزيع أسعار السوق.

فرز أولي دون إضافة تبعيات. لم يُفحص كامل شجر التبعيات أو الثغرات أو توافق كل إصدار مع Python 3.12 وTermux. قبل أي تثبيت جديد يجب تثبيت الإصدار والتحقق من مصدر الحزمة وبصمتها وتراخيص التبعيات وسجل الثغرات وعزل الاختبار وقياس الذاكرة وزمن المعالجة واجتياز التكامل. تظل الخدمات المستضافة وخطط تجاوز الحصص مستبعدة ما لم يثبت منع الرسوم. لا تشمل تراخيص الشفرة حقوق بيانات السوق أو الأوزان أو الاستضافة.

