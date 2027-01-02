# مراجعة مشاريع رادار الخصومات في ٢ يناير ٢٠٢٧

فرز أولي بحسب بيانات المستودعات العامة. لم نستورد كودًا من هذه المستودعات ولم نعتمدها كمصادر أسعار.

- [PROGU223/recall-registers](https://gitlab.com/PROGU223/recall-registers) — سجل سحب منتجات، يحتاج مصدرًا سعوديًا معتمدًا قبل الاستفادة منه
- [gu471/YAShelf](https://gitlab.com/gu471/YAShelf) — إدارة مكتبة، خارج نطاق البحث عن الأسعار
- [crossly/crossly-releases](https://gitlab.com/crossly/crossly-releases) — مستودع إصدارات، لا مبرر لتشغيل ملفاته
- [tessera-foss/eselsohr](https://gitlab.com/tessera-foss/eselsohr) — لم تثبت ملاءمته لقراءة منتجات الويب
- [lyhsy/barcodex-deletion_scheduled-90598945](https://gitlab.com/lyhsy/barcodex-deletion_scheduled-90598945) — موسوم للحذف، استبعد لتفادي اعتماد غير مستقر
- [CPF-RN/rntpc_react-native-barcode-builder](https://atomgit.com/CPF-RN/rntpc_react-native-barcode-builder) — توليد الرموز في React Native
- [CPF-Flutter/fluttertpc_flutter_barcode_scanner](https://atomgit.com/CPF-Flutter/fluttertpc_flutter_barcode_scanner) — ماسح Flutter، يؤجل لتطبيق أصلي
- [CPF-Flutter/fluttertpc_barcode_scan2](https://atomgit.com/CPF-Flutter/fluttertpc_barcode_scan2) — إضافة Flutter، لا تستخدمها صفحة الويب
- [gh_mirrors/ba/barcodescanner](https://atomgit.com/gh_mirrors/ba/barcodescanner) — نسخة مرآة، لم تثبت ميزة تستدعي إدخالها
- [gh_mirrors/ph/php-barcode-generator](https://atomgit.com/gh_mirrors/ph/php-barcode-generator) — توليد الرموز في PHP
- [openharmony-tpc/zxing](https://gitee.com/openharmony-tpc/zxing) — نسخة OpenHarmony، استخدمنا منفذ الويب ZXing بدل نقل ملفاتها
- [nanawel/our-shopping-list](https://codeberg.org/nanawel/our-shopping-list) — استلهمنا قائمة التسوق وكتبنا تتبع المشتريات محليًا من الصفر

تستخدم صفحة الويب حزمة @zxing/library 0.21.3 عبر npm. جُمعت الأجزاء اللازمة فقط باستخدام esbuild 0.25.12. تعليمات البناء في scripts/barcode-entry.js. انسخ الناتج إلى المجلدين public/deals/vendor وsaudi_deals_radar/public/vendor. أرفقنا ملف الرخصة الموزع مع الحزمة وإشعارات الحقوق ورخصة ts-custom-error. بيانات npm تسمي MIT بينما تتضمن ملفات المصدر Apache 2.0.

يقتصر البحث بالباركود على سجلات تحمل رقمًا صالحًا وتاريخ رصد خلال ٢٤ ساعة. لا تعني قراءة الرمز وجود سعر للمنتج أو خصم عليه.
