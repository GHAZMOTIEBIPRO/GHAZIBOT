"use strict";
// Public-only diagnostics. Never turns snapshot timestamps into quote timestamps.
(() => {
  const ENDPOINTS = [
    "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/bot-state/runtime/public/data/data-status.json",
    "./data/data-status.json",
    "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/main/public/data/data-status.json",
  ];
  const $ = (id) => document.getElementById(id);
  const show = (id, value) => { const el = $(id); if (el) el.textContent = value; };
  const integer = (value) => Number.isSafeInteger(value) && value >= 0
    ? value.toLocaleString("ar-SA") : "—";
  const timestamp = (value) => {
    if(typeof value!=="string"||!/(Z|[+-]\d{2}:\d{2})$/.test(value))return null;
    const t = Date.parse(value);
    return Number.isFinite(t) ? t : null;
  };
  const timeRiyadh = (value) => {
    const t = timestamp(value);
    if (t === null) return "غير موثق";
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Riyadh", dateStyle: "medium", timeStyle: "short",
    }).format(new Date(t));
  };
  const flag = (value) => value === true ? "متوفر بحسب التقرير" :
    value === false ? "غير متوفر — بحث فقط" : "غير مؤكد";
  let updating = false;
  let lastReport;
  async function loadOne(url) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
    const response = await fetch(url + (url.includes("?") ? "&" : "?") + "check=" + Date.now(),
      { cache: "no-store", signal: controller.signal });
    if (!response.ok) throw new Error("HTTP " + response.status);
    const payload = await response.json();
    if (!payload || typeof payload !== "object" ||
        !payload.coverage_diagnostics ||
        timestamp(payload.generated_at) === null || timestamp(payload.generated_at) > Date.now()) throw new Error("تقرير غير صالح");
    return { payload, url };
    } finally { clearTimeout(timeout); }
  }
  function clearData() {
    ["ghazi-stock-sources","ghazi-option-sources","ghazi-research-chains",
     "ghazi-approved-contracts","ghazi-chain-providers","ghazi-report-time",
     "ghazi-sec-status"].forEach((id) => show(id, "—"));
    show("ghazi-option-readiness","غير مؤكد");
    show("ghazi-flow-readiness","غير مؤكد");
    ["ghazi-stock-price-families", "ghazi-context-families",
     "ghazi-cross-chains", "ghazi-options-blockers", "ghazi-contract-rejections"].forEach((id) => show(id, "—"));
  }
  function render(result) {
    const { payload: data, url } = result;
    const age = (Date.now() - timestamp(data.generated_at)) / 60000;
    const current = age >= 0 && age <= 90;
    const veryOld = age > 360 || age < -5;
    const coverage = data.coverage_diagnostics || {};
    // A missing option-provider readiness payload means NOT verified, not a
    // broken health report. Only an explicitly true runtime gate permits green.
    const readiness = (data.option_provider_readiness &&
      typeof data.option_provider_readiness === "object") ?
      data.option_provider_readiness : {
        production_quote_ready: undefined,
        production_flow_ready: undefined,
        usable_chains: coverage.option_live_primary_chains_reported ?? 0,
        sources: coverage.option_chain_source_families ?? [],
        reasons: coverage.blocking_codes ?? [],
      };
    const sources = data.source_status || {};
    const badge = $("ghazi-quality-badge");
    const shared = data.shared_price_blocker === "SPY_BARS_TERMS_BLOCKED";
    const hasSources = [coverage.stock_primary_non_yahoo_families_reported,
      coverage.option_chain_source_families].every((a) => Array.isArray(a) &&
        a.some((name) => typeof name === "string" && name.trim()));
    const usable = hasSources && readiness.production_quote_ready === true &&
      readiness.production_flow_ready === true && current && !shared && data.status === "healthy" &&
      data.quality_counts?.critical_errors === 0;
    badge.className = "ghazi-quality-badge " + (usable ? "ghazi-current" : "ghazi-degraded");
    const words = veryOld ? "تقرير قديم أو ساعة غير متطابقة" :
      current ? "تقرير حديث — لا يعني تسعيرًا لحظيًا" : "تقرير متأخر";
    badge.textContent = current && !usable ? "تقرير حديث • التغطية غير مكتملة" : words;
    // Source network may count context or old adapter attempts; qualified
    // price families and option chains are the relevant trust denominators.
    const stockFamilies = coverage.stock_primary_non_yahoo_families_reported;
    const optionFamilies = coverage.option_chain_source_families;
    show("ghazi-stock-sources", Array.isArray(stockFamilies) ?
      integer(stockFamilies.length) : "—");
    show("ghazi-option-sources", Array.isArray(optionFamilies) ?
      integer(optionFamilies.length) : "—");
    show("ghazi-research-chains", integer(readiness.usable_chains));
    show("ghazi-approved-contracts", integer((data.row_counts || {}).options));
    show("ghazi-option-readiness", flag(usable ? readiness.production_quote_ready : undefined));
    show("ghazi-flow-readiness", flag(usable ? readiness.production_flow_ready : undefined));
    show("ghazi-chain-providers", Array.isArray(readiness.sources) && readiness.sources.length ?
      readiness.sources.join("، ") : "لا يوجد مصدر مثبت");
    show("ghazi-report-time", timeRiyadh(data.generated_at));
    const named = (items) => Array.isArray(items) ?
      (items.length ? items.join("، ") : "لا يوجد مصدر مؤكد في هذا التقرير") : "لم تُصدر بيانات تفصيلية بعد";
    show("ghazi-stock-price-families", named(coverage.stock_price_source_families_reported));
    show("ghazi-context-families", named(coverage.stock_non_price_context_sources_reported));
    show("ghazi-cross-chains", integer(coverage.option_cross_source_chains_reported));
    const blockersAR = {
      NO_VERIFIED_OPTION_PROVIDER_FAMILY: "لا توجد عائلة بيانات عقود مثبتة",
      YAHOO_RESEARCH_ONLY: "سلاسل Yahoo البحثية غير صالحة للتنفيذ",
      NO_INDEPENDENT_CROSS_SOURCE_CHAIN: "لا يوجد تأكيد مستقل لسلاسل العقود",
      NO_EXECUTION_GRADE_OPTION_QUOTE: "لا يوجد Bid/Ask تنفيذي حديث وموثق",
      NO_VERIFIED_OPTION_TRADE_FLOW: "لا توجد بيانات تدفق عقود تنفيذية مؤكدة",
    };
    show("ghazi-options-blockers", Array.isArray(coverage.blocking_codes) ?
      (coverage.blocking_codes.length ? coverage.blocking_codes.map((x) => blockersAR[x] || x).join("؛ ") : "لا يوجد عائق مسجل")
      : "ستظهر بعد تحديث التقرير التالي");
    const rejectionNames = {
      spread_above_15pct: "سبريد أكبر من 15%",
      delta_outside_030_060: "Delta خارج 0.30–0.60",
      invalid_bid_ask: "Bid/Ask غير صالح",
      option_volume_below_200: "حجم العقد أقل من 200",
      vol_to_oi_below_1_5: "Vol/OI أقل من 1.5",
      bid_side_or_neutral_trade: "الصفقة غير مؤكدة على Ask",
    };
    const rejectionCounts = Object.entries(coverage.top_option_rejection_reasons || {})
      .filter(([, count]) => Number.isSafeInteger(count) && count > 0).slice(0, 6);
    show("ghazi-contract-rejections", rejectionCounts.length ? rejectionCounts.map(([key, count]) =>
      (rejectionNames[key] || key) + ": " + integer(count)).join("؛ ") : "لا توجد إحصاءات رفض موثقة");
    const sec = sources.sec_fulltext;
    show("ghazi-sec-status", current && sec && sec.available === true ? "متاح في آخر فحص" :
      sec && sec.available === false ? "غير متاح؛ تحقق من مسارات الإفصاح البديلة" : "غير مؤكد");
    const reasons = Array.isArray(readiness.reasons) ? readiness.reasons : [];
    const qualityNote = $("ghazi-quality-note");
    const truth = data.trust_verdict || {};
    const sourceGuard = truth.status === "NOT_TRADE_READY" ||
      truth.trade_recommendations_authorized === false;
    if (shared && current) {
      qualityNote.textContent = "تعذّر فحص الأسهم والأوبشن لأن مصدر شموع SPY مقيّد. لا توجد أسعار مؤكدة من هذا الفحص. حسابك الخاص مستقل.";
    } else if (!usable || sourceGuard || readiness.production_quote_ready !== true ||
        readiness.production_flow_ready !== true) {
      qualityNote.textContent = "غير مؤهل لتوصيات تنفيذية: مصدر العقد أو وقت Bid/Ask أو تدفق الصفقات غير موثق. " +
        "نتائج المحاكاة على السهم ليست أرباح أوبشن؛ نجاح التحديث لا يثبت دقة التداول.";
    } else {
      qualityNote.textContent = "بيانات البحث متاحة بحسب التقرير، لكن اعتماد تنفيذ أي عقد يحتاج تحققًا مستقلًا من الترخيص ووقت السعر.";
    }
    qualityNote.title = reasons.slice(0,2).join(" | ");
    qualityNote.dataset.origin = url.includes("bot-state") ? "runtime" : "published";
  }
  async function update() {
    if (updating) return;
    updating = true;
    const btn = $("ghazi-check-quality");
    if (btn) { btn.disabled = true; btn.textContent = "جارٍ التحقق…"; }
    try {
      const results = await Promise.allSettled(ENDPOINTS.map(loadOne));
      const ok = results.filter((r) => r.status === "fulfilled").map((r) => r.value);
      if (!ok.length) throw new Error("لم يصل تقرير صالح");
      // Select newest provider-generated report, not the newest HTTP response.
      ok.sort((a, b) => timestamp(b.payload.generated_at) - timestamp(a.payload.generated_at));
      lastReport = ok[0];
      render(lastReport);
    } catch (_) {
      lastReport = undefined;
      clearData();
      const badge = $("ghazi-quality-badge");
      badge.className = "ghazi-quality-badge ghazi-degraded";
      badge.textContent = "تعذر التحقق من جودة البيانات";
      show("ghazi-quality-note", "فشل الوصول لتقرير الجودة؛ لن نعرض المصادر على أنها حية أو مؤهلة للتنفيذ.");
    } finally {
      updating = false;
      if (btn) { btn.disabled = false; btn.textContent = "تحديث فحص المصادر"; }
    }
  }
  const btn = $("ghazi-check-quality");
  if (btn) btn.addEventListener("click", update);
  update();
  function recheckAge() {
    if (lastReport) render(lastReport);
  }
  document.addEventListener("visibilitychange", recheckAge);
  setInterval(recheckAge, 30000);
  setInterval(update, 5 * 60 * 1000);
})();
