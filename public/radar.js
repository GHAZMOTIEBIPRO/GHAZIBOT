"use strict";
// GHAZI RADAR home page: one list per market tab, one detail view per symbol.
//
// Data: the published bot-state files only (official events, macro, the
// leaders directory). Prices are never fetched or shown by this page; the
// chart and the price tape are TradingView embeds that render their own data
// in the visitor's browser and are never read back. Missing data is said once,
// next to the information it affects, and its details stay behind a toggle.
(function (root) {
  const DATA = "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/bot-state/runtime/public/data/";
  const FILES = { plan: "daily_plan.json", macro: "public_macro.json", catalysts: "catalyst_watchlist.json",
    directory: "symbol_directory.json", options: "options_analytics.json", fr: "federal_register.json",
    agenda: "week_agenda.json", scorecards: "platform_scorecards.json", sources: "source_log.json",
    liquidity: "liquidity_monitor.json", attention: "wiki_attention.json", oracle: "oracle_status.json" };
  const NASDAQ_FILE = "nasdaq_listed.json";   // ~5,600 rows: loaded only when search or a view needs it
  const SYMBOL_RE = /^[A-Z][A-Z0-9.-]{0,9}$/;
  const WATCH_KEY = "ghazi.watchlist.v1";      // same key as the previous page, so saved lists carry over
  const CHART_TIMEOUT_MS = 15000;
  const TAPE_SRC = "https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js";
  const NUM = typeof Intl !== "undefined" ? new Intl.NumberFormat("ar-u-nu-latn") : null;
  const DAY = typeof Intl !== "undefined" ? new Intl.DateTimeFormat("ar-u-nu-latn", { day: "numeric", month: "long", timeZone: "UTC" }) : null;
  const REL = typeof Intl !== "undefined" && Intl.RelativeTimeFormat ? new Intl.RelativeTimeFormat("ar-u-nu-latn", { numeric: "auto" }) : null;

  // Index funds (cash indices do not render in the free embeds; the ETF is labelled as such).
  const INDEX_ROWS = [
    { symbol: "SPY", name: "صندوق يتتبع S&P 500", cftc: "ES" },
    { symbol: "QQQ", name: "صندوق يتتبع ناسداك 100", cftc: "NQ" },
    { symbol: "DIA", name: "صندوق يتتبع داو جونز", cftc: "YM" },
    { symbol: "IWM", name: "صندوق يتتبع راسل 2000", cftc: "RTY" },
  ];
  // Shown first in the leaders tab while the directory supplies names and sectors.
  // The owner's leaders (2026-11-28). GOOG and GOOGL are two share classes of one company; BABA is an ADR
  // shown as standalone context, not as an S&P 500 / Nasdaq-100 member.
  const CORE_LEADERS = ["NVDA", "TSLA", "AMD", "MU", "MSFT", "META", "GOOG", "GOOGL", "AAPL", "AMZN", "AVGO", "BABA"];
  const FALLBACK_NAMES = { AMD: "AMD", MU: "Micron", GOOG: "Alphabet (فئة C)", BABA: "Alibaba (ADR — ليس مكونًا في المؤشرين)",
    NVDA: "Nvidia", AAPL: "Apple", MSFT: "Microsoft", AMZN: "Amazon", GOOGL: "Alphabet (فئة A)",
    META: "Meta Platforms", AVGO: "Broadcom", TSLA: "Tesla", "BRK.B": "Berkshire Hathaway", JPM: "JPMorgan Chase",
    LLY: "Eli Lilly", XOM: "ExxonMobil" };

  // ---------- formatting ----------
  const n = (v) => (NUM ? NUM.format(v) : String(v));
  // A signed number kept left-to-right inside Arabic text (otherwise "+31" shows as "31+").
  const signed = (v, text) => `\u2066${v >= 0 ? "+" : "−"}${text}\u2069`;
  function compact(v) {
    const a = Math.abs(v);
    if (a >= 1e6) return n(+(v / 1e6).toFixed(1)) + " مليون";
    if (a >= 1e3) return n(Math.round(v / 1e3)) + " ألف";
    return n(v);
  }
  function day(iso) {
    const s = String(iso || "").slice(0, 10);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return null;
    const d = new Date(s + "T00:00:00Z");
    if (!Number.isFinite(d.getTime()) || d.toISOString().slice(0,10) !== s) return null;
    return DAY ? DAY.format(d) : s;
  }
  function ago(iso, now) {
    const t = Date.parse(iso);
    if (!Number.isFinite(t)) return null;
    const minutes = Math.round((t - now) / 60000);
    const abs = Math.abs(minutes);
    if (!REL) return String(-minutes) + " min";
    if (abs < 60) return REL.format(minutes, "minute");
    if (abs < 48 * 60) return REL.format(Math.round(minutes / 60), "hour");
    return REL.format(Math.round(minutes / 1440), "day");
  }
  const safeUrl = (u) => (typeof u === "string" && /^https:\/\/[^\s"<>]+$/.test(u) ? u : null);

  // ---------- session ----------
  // New York wall time for an instant.
  function nyParts(now) {
    const f = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit",
      day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23", weekday: "short" });
    const p = Object.fromEntries(f.formatToParts(new Date(now)).map((x) => [x.type, x.value]));
    return { date: `${p.year}-${p.month}-${p.day}`, minutes: Number(p.hour) * 60 + Number(p.minute), weekday: p.weekday };
  }
  const mins = (hhmm) => { const m = /^(\d{2}):(\d{2})$/.exec(String(hhmm || "")); return m ? Number(m[1]) * 60 + Number(m[2]) : null; };

  // Uses the exchange calendar published in the daily plan when its dates
  // cover today; otherwise falls back to regular hours and says so.
  function sessionState(plan, now) {
    const ny = nyParts(now);
    const s = plan && plan.session ? plan.session : {};
    const known = [s.today, s.next_session].filter((x) => x && x.date);
    const todays = known.find((x) => x.date === ny.date);
    const next = known.find((x) => x.date > ny.date) || null;
    const nextText = (x) => x ? `الجلسة القادمة ${day(x.date)} ${x.open_riyadh || ""} بتوقيت الرياض`.trim() : "";
    if (todays) {
      const open = mins(todays.open_new_york), close = mins(todays.close_new_york);
      const early = todays.early_close ? " (إغلاق مبكر)" : "";
      if (ny.minutes < open) return { state: "pre", text: `قبل الافتتاح · يفتح ${todays.open_riyadh} بتوقيت الرياض${early}` };
      if (ny.minutes < close) return { state: "open", text: `السوق مفتوح · يغلق ${todays.close_riyadh} بتوقيت الرياض${early}` };
      return { state: "after", text: `انتهت جلسة اليوم${next ? " · " + nextText(next) : ""}` };
    }
    const planDay = String((plan && plan.generated_at) || "").slice(0, 10);
    if (s.today_is_session === false && planDay && nyParts(Date.parse(plan.generated_at)).date === ny.date)
      return { state: "closed", text: `السوق مغلق اليوم${next ? " · " + nextText(next) : ""}` };
    if (next) return { state: "closed", text: `السوق مغلق · ${nextText(next)}` };
    // No calendar for today: regular hours only, said explicitly.
    const weekend = ny.weekday === "Sat" || ny.weekday === "Sun";
    const open = !weekend && ny.minutes >= 570 && ny.minutes < 960;
    return { state: open ? "open" : "closed",
      text: (open ? "مفتوح غالبًا" : "مغلق غالبًا") + " · حسب الساعات المعتادة؛ تقويم العطل غير محدّث" };
  }

  // ---------- events ----------
  const KIND = {
    FDA_APPROVAL: { label: "موافقة FDA", tag: "decision", group: "decision" },
    FDA_SUPPLEMENT: { label: "موافقة FDA تكميلية", tag: "decision", group: "decision" },
    FDA_RECALL: { label: "⚠ سحب منتج (FDA)", tag: "risk", group: "risk" },
    TRIAL_RESULTS_POSTED: { label: "نتائج دراسة منشورة · الاتجاه غير محدد", tag: "results", group: "results" },
    TRIAL_STATUS_REVIEW: { label: "تغيّر حالة دراسة (إيقاف أو تعليق أو سحب)", tag: "status", group: "risk" },
    TRIAL_REGISTRY_UPDATE: { label: "تحديث إداري في سجل دراسة · ليس نتيجة", tag: "admin", group: "admin" },
    DILUTION_RISK: { label: "⚠ طرح أو تخفيف محتمل (SEC)", tag: "risk", group: "risk" },
    CHARTER_OR_REVERSE_SPLIT_REVIEW: { label: "⚠ تعديل نظام أو تقسيم عكسي (SEC)", tag: "risk", group: "risk" },
    LISTING_NOTICE: { label: "⚠ إشعار إدراج (SEC)", tag: "risk", group: "risk" },
    // Federal Register notices: neutral labels; safety and enforcement actions are risks, never positive.
    FR_PRIORITY_REVIEW_VOUCHER: { label: "منح قسيمة مراجعة أولوية (FDA)", tag: "decision", group: "decision" },
    FR_APPROVAL_WITHDRAWN: { label: "سحب موافقة دواء جنيس (FDA)", tag: "status", group: "regulatory" },
    FR_AIRWORTHINESS_DIRECTIVE: { label: "⚠ توجيه صلاحية طيران إلزامي (FAA)", tag: "risk", group: "risk" },
    FR_PROPOSED_AIRWORTHINESS_DIRECTIVE: { label: "مقترح توجيه صلاحية طيران (FAA)", tag: "status", group: "regulatory" },
    FR_SPECIAL_CONDITIONS: { label: "شروط خاصة لاعتماد طراز طائرة (FAA)", tag: "status", group: "regulatory" },
    FR_FTC_CONSENT_ORDER: { label: "⚠ تسوية مقترحة مع FTC", tag: "risk", group: "risk" },
    FR_ENERGY_REGULATORY_FILING: { label: "إجراء لدى لجنة تنظيم الطاقة (FERC)", tag: "status", group: "regulatory" },
    FR_NUCLEAR_LICENSE_ACTION: { label: "إجراء ترخيص نووي (NRC)", tag: "status", group: "regulatory" },
    // Official company IR feeds: the company's own headline; the label is our category, not a direction.
    IR_SCHEDULE: { label: "موعد معلن من الشركة", tag: "status", group: "company" },
    IR_EARNINGS: { label: "نتائج مالية (بيان الشركة)", tag: "results", group: "company" },
    IR_GUIDANCE: { label: "توقعات الشركة", tag: "results", group: "company" },
    IR_M_AND_A: { label: "استحواذ أو اندماج أو بيع أصول", tag: "decision", group: "company" },
    IR_FINANCING_DILUTION: { label: "⚠ تمويل قد يخفف الملكية", tag: "risk", group: "risk" },
    IR_FINANCING: { label: "تمويل أو ديون أو توزيعات", tag: "status", group: "company" },
    IR_CONTRACT: { label: "عقد أو اتفاقية أو شراكة", tag: "status", group: "company" },
    IR_MANAGEMENT: { label: "تغيير في الإدارة أو المجلس", tag: "status", group: "company" },
    IR_BUSINESS_CHANGE: { label: "تغيير في النشاط", tag: "status", group: "company" },
    IR_FILING_8K: { label: "إفصاح 8-K (من موقع الشركة)", tag: "decision", group: "company" },
    IR_FILING_PERIODIC: { label: "تقرير دوري (10-Q أو 10-K)", tag: "admin", group: "company" },
    IR_FILING_REGISTRATION: { label: "⚠ تسجيل أوراق مالية (تمويل محتمل)", tag: "risk", group: "risk" },
    IR_FILING_PROXY: { label: "دعوة جمعية عمومية", tag: "admin", group: "admin" },
    IR_OTHER: { label: "خبر من الشركة", tag: "status", group: "company" },
    // USAspending: this action's own obligation only; the award total and ceiling are shown apart, never added.
    GOV_CONTRACT_ACTION: { label: "التزام عقد حكومي (USAspending)", tag: "status", group: "regulatory" },
    GOV_CONTRACT_DEOBLIGATION: { label: "إلغاء التزام عقد حكومي (USAspending)", tag: "status", group: "regulatory" },
  };
  const kindInfo = (k) => KIND[k] || { label: "حدث رسمي", tag: "results", group: "results" };
  const RANK = { HIGH: 3, MEDIUM: 2, LOW: 1 };

  // One flat list: the builder's events[] when present, else the per-ticker catalysts.
  function eventRows(doc) {
    if (!doc || typeof doc !== "object") return [];
    let raw = Array.isArray(doc.events) ? doc.events : [];
    if (!raw.length && Array.isArray(doc.watchlist))
      raw = doc.watchlist.flatMap((e) => (Array.isArray(e.catalysts) ? e.catalysts : []));
    const seen = new Set();
    const out = [];
    for (const e of raw) {
      if (!e || !SYMBOL_RE.test(String(e.symbol || "")) || !/^\d{4}-\d{2}-\d{2}/.test(String(e.date || ""))) continue;
      if (!day(e.date)) continue;
      const key = [e.symbol, e.kind, e.date, e.source_url, e.label].join("|");
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ ...e, info: kindInfo(e.kind) });
    }
    return out.sort((a, b) => String(b.date).localeCompare(String(a.date)) || (RANK[b.importance] || 0) - (RANK[a.importance] || 0));
  }
  const FILTERS = [
    ["important", "المهم (دون الإداري)"], ["decision", "قرارات تنظيمية"], ["results", "نتائج دراسات"],
    ["company", "أخبار الشركات (مواقعها الرسمية)"],
    ["risk", "مخاطر"], ["regulatory", "إشعارات حكومية"], ["admin", "تحديثات إدارية"], ["all", "الكل"],
    ["general", "إشعارات غير مرتبطة بسهم"],
  ];
  function filterEvents(events, filter) {
    if (filter === "all") return events;
    if (filter === "general") return [];
    if (filter === "important") return events.filter((e) => e.info.group !== "admin");
    return events.filter((e) => e.info.group === filter);
  }
  // The most telling event for a symbol: never an administrative update when another exists.
  function headline(events) {
    return events.find((e) => e.info.group !== "admin") || events[0] || null;
  }
  // What the event is about: the study title for registry events (their label
  // repeats the event type), the product for FDA events. The type itself is the tag.
  function eventText(e) {
    // Registry and Federal Register events: the study or document title says what happened.
    const text = String(/^(TRIAL_|FR_|IR_)/.test(e.kind) ? e.reason || e.label || "" : e.label || e.reason || "").trim();
    return text.length > 140 ? text.slice(0, 137) + "…" : text || e.info.label;
  }
  const kindTag = (e) => ({ text: e.info.label.replace(/ ·.*$/, ""), kind: e.info.tag });
  // Event date, source publication and our first detection are separate times;
  // a source being added is not a detection, and an unproven time is not shown.
  function timesLine(e) {
    const parts = [`تاريخ الحدث ${day(e.date) || e.date}`];
    // A date the company scheduled (results, a call), apart from when it announced it.
    if (e.scheduled_for && e.scheduled_for !== String(e.date).slice(0, 10)) parts.push(`الموعد المعلن ${day(e.scheduled_for)}`);
    if (e.source_updated && e.source_updated !== String(e.date).slice(0, 10)) parts.push(`تحديث المصدر ${day(e.source_updated)}`);
    // Our observation time only with evidence from the fetch itself (the feed's generated_at);
    // a commit time alone is a publication time, and a source's first fetch is not early detection.
    if (e.first_observed_at && e.first_observed_basis === "SOURCE_FEED_FETCH") parts.push(`أول جلب لدينا ${day(e.first_observed_at)}`);
    else if (e.first_observed_at && e.first_observed_basis === "FIRST_FETCH_OF_SOURCE") parts.push(`جُلب مع أول تشغيل للمصدر ${day(e.first_observed_at)}`);
    else if (!e.timestamp_basis && e.first_seen_at && e.first_seen_basis === "SOURCE_ADDED") parts.push(`أُضيف مع إدخال المصدر ${day(e.first_seen_at)}`);
    return parts.join(" · ");
  }

  // A linked official document, read in separate parts: whom it names (and how that entity relates to the
  // listed company), how sure we are of that link, and its impact, which stays unassessed without evidence.
  const RELATION_AR = { SAME_ENTITY: "الشركة نفسها", RENAMED_SAME_ENTITY: "الشركة نفسها باسمها السابق",
    DIVISION_OF_LISTED_COMPANY: "قسم تابع للشركة المدرجة", WHOLLY_OWNED_SUBSIDIARY: "شركة تابعة مملوكة بالكامل للشركة المدرجة",
    REVIEWED_FDA_SPONSOR_ALIAS: "اسم راعٍ في جدول مُراجَع",
    JOINT_VENTURE_PARTNER: "مشروع مشترك تملك فيه الشركة المدرجة حصة", MAJORITY_OWNED_SUBSIDIARY: "شركة تملك الشركة المدرجة أغلبيتها",
    MINORITY_STAKE: "شركة تملك فيها الشركة المدرجة حصة أقلية", PARENT_OF_LISTED_COMPANY: "الشركة الأم للشركة المدرجة" };
  const CONFIDENCE_AR = { HIGH: "عالية", MEDIUM: "متوسطة", LOW: "منخفضة" };
  function readingLine(e) {
    if (!e || !(e.potential_impact || e.link_relation)) return "";
    const parts = [];
    if (e.issuer && e.link_relation) parts.push(`الجهة في الوثيقة: ${e.issuer} (${RELATION_AR[e.link_relation] || e.link_relation})`);
    // An indirect link says who is concerned and through what holding, never how much the listed company is affected.
    if (e.exposure === "INDIRECT")
      parts.push("ارتباط غير مباشر" + (Number.isFinite(e.ownership_share) ? ` (الحصة ${n(Math.round(e.ownership_share * 100))}%)` : "") +
        (e.relation_as_of ? ` · العلاقة كما في ${day(e.relation_as_of)}` : ""));
    if (CONFIDENCE_AR[e.interpretation_confidence]) parts.push(`ثقة الربط: ${CONFIDENCE_AR[e.interpretation_confidence]}`);
    if (e.category_basis === "HEADLINE_KEYWORDS") parts.push("العنوان من الشركة؛ التصنيف آلي من كلماته");
    // Contract amounts of different kinds side by side, never added: this action, the award so far, its maximum.
    if (Number.isFinite(e.action_obligation)) {
      const m = (v) => `${n(Math.round(v / 1e5) / 10)} مليون$`;
      parts.push(`هذا الإجراء: ${m(e.action_obligation)}` +
        (Number.isFinite(e.award_total_obligation) ? ` · إجمالي الملتزم على العقد: ${m(e.award_total_obligation)}` : "") +
        (Number.isFinite(e.award_ceiling) ? ` · السقف مع الخيارات (ليس مالًا ملتزمًا): ${m(e.award_ceiling)}` : ""));
    }
    parts.push(e.potential_impact && e.potential_impact !== "NEEDS_IMPACT_ASSESSMENT" ? `الأثر: ${e.potential_impact}` : "الأثر: يحتاج تقييم الأثر");
    return parts.join(" · ");
  }

  // Federal Register documents with no reviewed link: general notices, with the company
  // named and why it is not tied to a ticker (private, joint venture, listed abroad, ...).
  const UNLINKED_AR = { PRIVATE: "شركة خاصة", JOINT_VENTURE: "مشروع مشترك", LISTED_OUTSIDE_US: "مدرجة خارج أمريكا",
    PARTLY_OWNED: "مملوكة جزئيًا", OWNERSHIP_NOT_VERIFIED: "الملكية غير متحقق منها", NOT_EXCHANGE_LISTED: "غير مدرجة في بورصة",
    NOT_A_COMPANY: "ليست شركة", NOT_IN_REVIEWED_TABLE: "لم نراجع ارتباطها بسهم" };
  function generalRows(fr) {
    if (!fr || fr.schema !== "ghazi.federal_register_feed.v1") return [];
    const rows = [];
    for (const e of [...(fr.company_unlinked || []), ...(fr.general || [])]) {
      if (!e || !safeUrl(e.source_url) || !/^\d{4}-\d{2}-\d{2}/.test(String(e.date || ""))) continue;
      const why = (e.unmatched || []).map((u) => `${u.name}: ${UNLINKED_AR[u.reason] || "غير مرتبط"}`).join(" · ");
      rows.push({ date: e.date, agency: e.agency || "", title: String(e.title || ""), url: e.source_url,
        label: e.kind ? kindInfo(e.kind).label : "إشعار عام", why });
    }
    return rows.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  }

  // How the shown news is spread: by source, by type group, by age and by sector.
  const GROUP_AR = { decision: "قرارات", results: "نتائج", risk: "مخاطر", regulatory: "إشعارات حكومية", admin: "إدارية" };
  function newsDistribution(events, sectorOf, now) {
    const count = (key) => { const m = new Map(); for (const e of events) { const k = key(e); m.set(k, (m.get(k) || 0) + 1); }
      return [...m.entries()].sort((a, b) => b[1] - a[1]); };
    const age = (e) => { const d = (now - Date.parse(String(e.date).slice(0, 10) + "T00:00:00Z")) / 864e5;
      return d <= 1 ? "آخر يوم" : d <= 7 ? "آخر أسبوع" : d <= 14 ? "آخر أسبوعين" : "أقدم"; };
    return { total: events.length, source: count((e) => e.source || "غير معروف"),
      group: count((e) => GROUP_AR[e.info.group] || "أخرى"), age: count(age),
      sector: count((e) => sectorOf(e.symbol) || "خارج S&P 500") };
  }

  // Arabic search: letters folded so that أ/إ/آ/ا, ة/ه and ى/ي match, diacritics ignored.
  const foldAr = (s) => String(s || "").toLowerCase().replace(/[ً-ْـ]/g, "").replace(/[أإآ]/g, "ا")
    .replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/\s+/g, " ").trim();
  // Arabic names for the symbols the page lists by default; other companies are found by symbol, English name or sector.
  const AR_NAMES = { NVDA: "إنفيديا", AAPL: "أبل", MSFT: "مايكروسوفت", AMZN: "أمازون", GOOGL: "ألفابت جوجل", GOOG: "ألفابت جوجل",
    META: "ميتا فيسبوك", AVGO: "برودكوم", TSLA: "تسلا", "BRK.B": "بيركشاير هاثاواي", JPM: "جي بي مورغان", LLY: "إيلي ليلي",
    XOM: "إكسون موبيل", SPY: "إس آند بي 500", QQQ: "ناسداك 100", DIA: "داو جونز", IWM: "راسل 2000", BA: "بوينغ",
    NFLX: "نتفليكس", AMD: "إيه إم دي", INTC: "إنتل", PFE: "فايزر", MRNA: "موديرنا", KO: "كوكا كولا", WMT: "وول مارت",
    DIS: "ديزني", ORCL: "أوراكل", PLTR: "بالانتير", COST: "كوستكو", V: "فيزا", MA: "ماستركارد", UNH: "يونايتد هيلث" };

  // NasdaqTrader "Nasdaq Listed" file (the product its Events Data notice covers).
  const TIER_AR = { Q: "ناسداك Global Select", G: "ناسداك Global Market", S: "ناسداك Capital Market" };
  const STATUS_AR = { D: "دون متطلبات الإدراج المستمر", E: "متأخرة في تقديم التقارير الدورية", Q: "مُفلسة",
    G: "دون متطلبات الإدراج ومُفلسة", H: "دون متطلبات الإدراج ومتأخرة في التقارير", J: "متأخرة في التقارير ومُفلسة",
    K: "دون متطلبات الإدراج ومتأخرة ومُفلسة" };
  function nasdaqMap(nl) {
    const m = new Map();
    if (!nl || nl.schema !== "ghazi.nasdaq_listed.v1" || !Array.isArray(nl.rows)) return m;
    for (const r of nl.rows) {
      if (!Array.isArray(r) || !SYMBOL_RE.test(String(r[0]))) continue;
      m.set(r[0], { symbol: r[0], name: r[1] || "", security: r[2] || "", tier: TIER_AR[r[3]] || "",
        status: r[4] && r[4] !== "N" ? r[4] : null, etf: r[5] === 1, equity: r[6] === 1 });
    }
    return m;
  }
  function flagRows(nl) {
    return [...nasdaqMap(nl).values()].filter((r) => r.status && r.equity).map((r) => ({
      symbol: r.symbol, name: r.name, why: `تنبيه ناسداك: ${STATUS_AR[r.status] || r.status}`, time: "",
      tags: [{ text: "⚠ تنبيه إدراج", kind: "risk" }, { text: r.tier, kind: "admin" }].filter((t) => t.text) }))
      .sort((a, b) => a.symbol.localeCompare(b.symbol));
  }
  // Every flagged security, split so the shown count can be traced: shares by code, then warrants/rights/units.
  function flagSummary(nl) {
    const out = { all: 0, equity: 0, other: 0, by_status: {} };
    for (const r of nasdaqMap(nl).values()) {
      if (!r.status) continue;
      out.all += 1;
      if (r.equity) { out.equity += 1; out.by_status[r.status] = (out.by_status[r.status] || 0) + 1; } else out.other += 1;
    }
    return out;
  }
  // What each code in the file means. A flag is a status in Nasdaq's file, not a delisting decision.
  const STATUS_MEANING_AR = {
    D: "لا تستوفي حاليًا شرطًا من شروط الإدراج المستمر (مثل الحد الأدنى للسعر أو حقوق المساهمين). تُمنح عادةً مهلة للتصحيح؛ ليس قرار شطب.",
    E: "تأخرت في تقديم تقرير دوري مطلوب (مثل ⁦10-K⁩ أو ⁦10-Q⁩).",
    Q: "في إجراءات إفلاس.",
  };

  // ---------- tab rows ----------
  function directoryMap(dir) {
    const m = new Map();
    for (const r of (dir && Array.isArray(dir.symbols) ? dir.symbols : [])) if (r && SYMBOL_RE.test(r.symbol)) m.set(r.symbol, r);
    return m;
  }
  function bySymbol(events) {
    const m = new Map();
    for (const e of events) { if (!m.has(e.symbol)) m.set(e.symbol, []); m.get(e.symbol).push(e); }
    return m;
  }
  function positionAge(report, now) {
    const iso = report?.positions_as_of;
    if (report?.available !== true || typeof iso !== "string" || iso.length !== 10 || !day(iso)) return null;
    const days = Math.floor(now / 86400000) - Date.parse(iso) / 86400000;
    return Number.isInteger(days) && days >= 0 ? days : null;
  }

  function disclosures(doc) {
    const src = doc?.sources;
    const sec = src?.sec_edgar === true && src.sec_status === "OK" ? "متاح" :
      src?.sec_status === "PARTIAL" ? "جزئي" : "غير متحقق";
    return "في تقرير الأحداث · SEC " + sec + " · علاقات المستثمرين " +
      (src?.company_ir === true ? "متاحة" : "غير متحققة") +
      (src?.clinicaltrials_status === "PARTIAL" ? " · تغطية الدراسات جزئية" : "");
  }

  function deskEvidence(report, health, now, failed) {
    const snap = monitorSnapshot(report, health, now);
    const v = report?.trust_verdict;
    const stamp = Date.parse(v?.generated_at);
    const linked = v?.schema === "ghazi.trust_verdict.v1" &&
      v.based_on_report_at === report.generated_at && v.source_timestamp_consistent === true &&
      stamp >= snap.stamp && stamp <= now;
    const h = linked && v.historical_research;
    const facts = [];
    const count = x => Number.isSafeInteger(x) && x >= 0;
    const valid = !failed && linked && v.report_fresh_at_verification === true &&
      now - snap.stamp <= 900000 && health?.generated_at === report.generated_at &&
      health?.checks?.critical_pipeline_ok === true && snap.errors === 0 &&
      report.status !== "degraded" && !report.shared_price_blocker &&
      report.market_price_freshness_verified === true && Array.isArray(v.blockers) &&
      !v.blockers.length && v.status === "SOURCE_GATES_SATISFIED_RESEARCH_ONLY";
    const label = failed ? "تعذّر التحديث" : !report ? "لا تقرير" :
      !Number.isFinite(snap.stamp) || snap.stamp > now ? "توقيت غير موثوق" :
      now - snap.stamp > 900000 ? "تقرير سابق" :
      snap.stocks === 0 && snap.options === 0 ? "لا مصادر أسعار عامة نشطة" :
      valid && snap.stocks > 0 && snap.options > 0 && v.data_ready_for_stock_analysis === true &&
      v.option_execution_quotes_verified === true ? "بيانات للبحث فقط" : "الأسعار غير متحققة";
    if (Number.isFinite(snap.stamp) && snap.stamp <= now)
      facts.push("تقرير التشغيل " + new Date(snap.stamp).toLocaleString("ar-SA-u-ca-gregory-nu-latn",
        {timeZone:"Asia/Riyadh",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}) + " الرياض");
    facts.push("مصادر عامة · الأسهم " + (snap.stocks ?? "—") + " · العقود " + (snap.options ?? "—") +
      " · أخطاء حرجة " + (snap.errors ?? "—"));
    if (report?.shared_price_blocker === "SPY_BARS_TERMS_BLOCKED") facts.push("جلب شموع SPY موقوف بسبب شروط الاستخدام.");
    if (h?.outcome_counters_valid === true && h.option_contract_basis === 0 && h.underlying_proxy_basis === h.path_evaluated &&
        count(h.path_evaluated) && h.path_evaluated > 0) {
      const parts = [h.target_first, h.stop_first, h.ambiguous, h.unclassified_within_evaluated];
      if (parts.every(count) && parts.reduce((a,b)=>a+b,0) === h.path_evaluated)
        facts.push("تاريخ الأصل فقط · " + h.path_evaluated + " حالة · الهدف أولًا " + parts[0] +
          " · الوقف أولًا " + parts[1] + " · ملتبسة " + parts[2] + " · غير مصنفة " + parts[3]);
    }
    facts.push("لا توجد هنا نسبة نجاح مثبتة للعقود. راجع سعر الطلب والعرض ووقت التسعير لدى وسيطك.");
    return {label, facts};
  }

  function indexRows(macro, now = Date.now()) {
    const cftc = (macro && macro.cftc_index_futures) || {};
    return INDEX_ROWS.map((r) => {
      const c = cftc[r.cftc];
      const age = positionAge(c, now);
      const am = age !== null && c.categories ? c.categories.asset_manager : null;
      const why = am && Number.isFinite(am.net)
        ? `مديرو الأصول في العقود الآجلة: صافي ${am.net === 0 ? "محايد" : am.net > 0 ? "شراء" : "بيع"} ${compact(Math.abs(am.net))} عقد` +
          (Number.isFinite(am.weekly_change) ? ` (${am.weekly_change === 0 ? "ثابت" : am.weekly_change > 0 ? "▲" : "▼"} ${compact(Math.abs(am.weekly_change))} منذ التقرير السابق)` : "")
        : "مراكز العقود الآجلة غير منشورة في آخر تقرير";
      return { symbol: r.symbol, name: r.name, why, time: age !== null ? `مراكز ${day(c.positions_as_of)}` : "",
        tags: [{ text: age === null ? "CFTC · تاريخ غير متحقق" : "CFTC · تاريخي · عمر البيانات " + age + (age >= 3 && age <= 10 ? " أيام" : " يومًا"), kind: "admin" }], cftc: c || null };
    });
  }
  // Large issuers the catalyst list knows that are not in the S&P 500 directory.
  // Without the directory nothing is said about membership.
  function largeOutside(doc, members) {
    return new Set((doc && Array.isArray(doc.watchlist) ? doc.watchlist : [])
      .filter((e) => e && e.universe === "KNOWN_LARGE_ISSUER_LIST" && !members.has(e.symbol)).map((e) => e.symbol));
  }
  function leaderRows(dir, events, sector, sort, doc) {
    const members = directoryMap(dir);
    const evs = bySymbol(events);
    const foreign = largeOutside(doc, members);
    let symbols;
    if (sector && sector !== "core") symbols = [...members.values()].filter((r) => r.sector === sector).map((r) => r.symbol);
    else {
      const withEvents = [...evs.keys()].filter((s) => members.has(s) || foreign.has(s));
      symbols = [...new Set([...withEvents, ...CORE_LEADERS])];
    }
    const known = members.size > 0;
    const rows = symbols.map((s, order) => {
      const meta = members.get(s);
      const list = evs.get(s) || [];
      const top = headline(list);
      const notable = top && top.info.group !== "admin";   // administrative updates never rank a company up
      // No event: the sector line, not a repeated "nothing found" (the tab note says which sources exist).
      const quietWhy = meta ? `${meta.sector_ar}${meta.sub_industry ? " · " + meta.sub_industry : ""}` : "قيادية · قطاعها غير محمّل";
      const sizeTag = meta ? null : foreign.has(s) ? { text: known ? "شركة كبيرة خارج S&P 500" : "شركة كبيرة", kind: "admin" } : null;
      return { symbol: s, name: meta ? meta.name : FALLBACK_NAMES[s] || (top && top.issuer) || "",
        why: top ? eventText(top) : quietWhy,
        quiet: !notable, time: top ? day(top.date) : "",
        times: top?.scheduled_for && day(top.scheduled_for) ? "الموعد المعلن " + top.scheduled_for.slice(0,10) : "", latest: notable ? top.date : "", order,
        tags: [top && meta ? { text: meta.sector_ar, kind: "admin" } : null, sizeTag, top ? kindTag(top) : null].filter(Boolean) };
    });
    const core = (r) => (CORE_LEADERS.includes(r.symbol) ? 0 : 1);
    if (sort === "symbol") rows.sort((a, b) => a.symbol.localeCompare(b.symbol));
    else rows.sort((a, b) => String(b.latest).localeCompare(String(a.latest)) || core(a) - core(b) || a.order - b.order);
    return rows;
  }
  function smallRows(doc, dir, events) {
    const members = directoryMap(dir);
    const evs = bySymbol(events);
    const list = (doc && Array.isArray(doc.watchlist) ? doc.watchlist : [])
      .filter((e) => e && e.universe === "MARKET_CAP_UNVERIFIED" && !members.has(e.symbol));
    return list.map((e) => {
      const mine = evs.get(e.symbol) || eventRows({ watchlist: [e] });
      const top = headline(mine);
      return { symbol: e.symbol, name: (top && top.issuer) || "",
        why: top ? eventText(top) : "حدث رسمي", quiet: !top || top.info.group === "admin",
        time: top ? day(top.date) : "", latest: top ? top.date : "",
        tags: [top ? kindTag(top) : null, { text: "الحجم غير موثق", kind: "admin" }].filter(Boolean) };
    }).sort((a, b) => String(b.latest).localeCompare(String(a.latest)));
  }

  // ---------- search ----------
  // S&P 500 directory, events, the default leaders and, once loaded, every Nasdaq-listed security.
  function searchIndex(dir, events, nasdaq) {
    const items = new Map();
    const add = (symbol, fields) => items.set(symbol, { symbol, ...(items.get(symbol) || {}), ...fields });
    for (const r of nasdaq ? nasdaq.values() : []) add(r.symbol, { name: r.name, sector: r.tier });
    for (const r of INDEX_ROWS) add(r.symbol, { name: r.name });
    for (const r of directoryMap(dir).values()) add(r.symbol, { name: r.name, sector: r.sector_ar });
    for (const e of events) if (!items.has(e.symbol)) add(e.symbol, { name: e.issuer || "" });
    for (const s of CORE_LEADERS) if (!items.has(s)) add(s, { name: FALLBACK_NAMES[s] || "" });
    for (const [s, ar] of Object.entries(AR_NAMES)) if (items.has(s)) add(s, { ar });
    for (const it of items.values()) it.fold = foldAr([it.ar, it.sector].filter(Boolean).join(" "));
    return [...items.values()];
  }
  function suggest(index, query, limit = 8) {
    const q = String(query || "").trim();
    if (!q) return [];
    const up = q.toUpperCase(), low = q.toLowerCase(), ar = foldAr(q);
    const arabic = /[؀-ۿ]/.test(q);
    const scored = [];
    for (const it of index) {
      let score = -1;
      if (it.symbol === up) score = 0;
      else if (!arabic && it.symbol.startsWith(up)) score = 1;
      else if (it.name && it.name.toLowerCase().startsWith(low)) score = 2;
      else if (arabic && it.fold && it.fold.split(" ").some((w) => w.startsWith(ar))) score = 2;
      else if (it.name && it.name.toLowerCase().includes(low)) score = 3;
      else if (arabic && it.fold && it.fold.includes(ar)) score = 3;
      if (score >= 0) scored.push([score + (it.ar ? 0 : 0.5), it]);
    }
    return scored.sort((a, b) => a[0] - b[0] || a[1].symbol.length - b[1].symbol.length || a[1].symbol.localeCompare(b[1].symbol))
      .slice(0, limit).map((x) => x[1]);
  }

  // ---------- options calculator (no market data) ----------
  function optionMath({ type, strike, premium, contracts, spot, fee = 0, slip = 0 }) {
    const k = Number(strike), p = Number(premium), c = contracts === "" || contracts == null ? 1 : Number(contracts);
    if (!["CALL","PUT"].includes(type) || !Number.isSafeInteger(c) || c < 1) return null;
    if (![k,p,+fee,+slip].every(x => Number.isFinite(x) && x >= 0)) return null;
    const debit = p + (+fee + +slip) / 100;
    if (!(k > 0) || !(p > 0)) return null;
    const breakeven = type === "PUT" ? k - debit : k + debit;
    const out = { breakeven: +breakeven.toFixed(2), max_loss: +(debit * 100 * c).toFixed(2) };
    const s = Number(spot);
    if (s > 0) out.move_pct = +(((breakeven - s) / s) * 100).toFixed(2);
    return out;
  }
  // Position size from the user's own numbers: the loss at the stop stays within the chosen share of capital.
  // No market data; gaps, slippage and commissions can make the real loss larger.
  function positionMath({ capital, risk_pct, entry, stop, target, fee = 0, slip = 0 }) {
    const cap = Number(capital), rp = Number(risk_pct), e = Number(entry), s = Number(stop);
    if (!(cap > 0) || !(rp > 0 && rp <= 100) || !(e > 0) || !(s > 0) || s === e) return null;
    const side = s < e ? "LONG" : "SHORT";
    if (![cap,rp,e,s,+fee,+slip].every(x => Number.isFinite(x) && x >= 0)) return null;
    const cost = +fee + +slip;
    const perShare = Math.abs(e - s) + 2 * cost;
    const byRisk = Math.floor((cap * rp) / 100 / perShare);
    const byCash = Math.floor(cap / (e + cost));
    const shares = Math.min(byRisk, byCash);
    const out = { side, shares, capped_by_cash: byCash < byRisk, risk_per_share: +perShare.toFixed(4),
      stop_pct: +((Math.abs(e - s) / e) * 100).toFixed(2), max_loss: +(shares * perShare).toFixed(2),
      position_value: +(shares * e).toFixed(2) };
    const t = Number(target);
    if (target !== "" && target != null && t > 0) {
      const ok = side === "LONG" ? t > e : t < e;
      if (!ok) out.target_invalid = true;
      else { const reward = Math.abs(t - e) - 2 * cost; out.r_multiple = +(reward / perShare).toFixed(2); out.gain_at_target = +(shares * reward).toFixed(2); }
    }
    return out;
  }

  // known -> with official news -> bars fetched -> analysed -> qualified, each with its own count or reason.
  const FUNNEL_REASON = { DATA_USE_PERMISSION_REQUIRED: "بانتظار إعداد مسار البيانات الخاص",
    ACCOUNT_CREDENTIALS_NOT_CONFIGURED: "مفاتيح الحساب غير مضبوطة", NO_CLOSED_SESSION: "لا جلسة مكتملة بعد" };
  function funnelLine(fn) {
    const c = (k) => (fn[k] && Number.isFinite(fn[k].count) ? n(fn[k].count) : "—");
    const bars = fn.bars_fetched || {};
    const reasons = { HTTP_401:"رفض المصادقة", HTTP_429:"بلوغ حد الطلبات", HTTP_403:"رفض الوصول",
      HTTP_422:"طلب غير مقبول", NO_CLEAN_BARS:"لا شموع صالحة", UNAVAILABLE:"تعذّر الاتصال",
      HTTP_502:"خطأ البوابة", HTTP_503:"المصدر غير متاح", HTTP_504:"انتهت مهلة البوابة",
      MALFORMED:"رد غير صالح", TRUNCATED:"سجل ناقص", OTHER:"أسباب أخرى" };
    const counts = Object.entries(reasons).filter(([key]) => Number.isSafeInteger(bars.daily_failures?.[key]) && bars.daily_failures[key]>0)
      .map(([key,label]) => label + " " + n(bars.daily_failures[key]));
    const stop = ["HTTP_401","HTTP_429"].includes(bars.account_stop) ?
      " · توقف المسح بسبب " + reasons[bars.account_stop] + (bars.not_attempted ? " · لم يُفحص " + n(bars.not_attempted) : "") : "";
    const why = (counts.length ? " (" + counts.join("، ") + ")" : bars.count ? "" : ` (${FUNNEL_REASON[bars.status] || "لم تُجلب"})`) + stop;
    // of the symbols attempted; a time-budget stop is said, not hidden
    const of = bars.count && Number.isFinite(bars.attempted) && bars.attempted > bars.count ? ` من ${n(bars.attempted)}` : "";
    const late = Number.isFinite(bars.skipped_for_time) && bars.skipped_for_time > 0
      ? ` · لم يتسع الوقت لـ${n(bars.skipped_for_time)}` : "";
    return `معروفة ${c("known_symbols")} · لها أخبار ${c("with_official_news")} · جُلبت شموعها ${c("bars_fetched")}${of}${why}${late}` +
      " · المؤهلة: تُقيَّم في المسح الخاص";
  }

  // Share classes make securities and companies different counts (GOOGL and GOOG are one company).
  function companyCounts(dir) {
    const rows = dir && Array.isArray(dir.symbols) ? dir.symbols : [];
    return { securities: rows.length, companies: new Set(rows.map((r) => r && (r.cik || r.symbol))).size };
  }
  // Short original explanations of the terms the site uses.
  const GLOSSARY = [
    ["CALL / PUT", "عقد خيار: الكول حق شراء السهم بسعر محدد حتى تاريخ الانتهاء، والبوت حق بيعه. شراء العقد يحدّ الخسارة بثمنه."],
    ["Strike", "سعر التنفيذ المتفق عليه في العقد."],
    ["Expiration", "تاريخ انتهاء العقد؛ بعده لا قيمة زمنية له."],
    ["Premium", "ثمن العقد للسهم الواحد؛ العقد يغطي عادة 100 سهم."],
    ["Breakeven", "سعر السهم الذي تتساوى عنده القيمة عند الانتهاء مع ما دُفع في العقد."],
    ["IV", "التقلب الضمني: ما يتوقعه السوق لتحرك السهم مستقبلًا، مستنتج من أسعار العقود، وليس اتجاهًا."],
    ["Open Interest", "عدد العقود المفتوحة؛ يُنشر يوميًا وليس لحظيًا، ولا يكشف وحده من اشترى أو باع."],
    ["Delta · Gamma · Theta · Vega", "حساسيات سعر العقد: للسعر، ولتغير الدلتا، وللوقت، وللتقلب. تُحسب بنموذج وافتراضات."],
    ["CFTC COT", "تقرير دوري لمراكز العقود الآجلة حسب فئة المتداول. تاريخ المراكز يختلف عن تاريخ النشر."],
    ["8-K", "إفصاح رسمي لدى SEC عن حدث جوهري في الشركة، مثل عقد أو استحواذ أو تغيير في الإدارة."],
    ["Airworthiness Directive", "توجيه إلزامي من FAA لإصلاح أو فحص في طراز طائرة أو محرك؛ أثره على السهم يحتاج تقييمًا."],
  ];

  // A gap is stated for the use in question and the sources tested, never as "no source exists".
  const GAP_AR = "لم نجد حتى الآن مصدرًا مناسبًا للاستخدام المحدد ضمن المصادر التي اختبرناها";
  // Options data by kind: each kind has its own rights and use; a subscription is not a redistribution right.
  const OPTION_DATA_KINDS = [
    ["أسعار تاريخية للعقود", GAP_AR + " للنشر على الموقع."],
    ["أسعار مؤجلة", "جداول Cboe المؤجلة تمنع الجمع الآلي؛ الجمع متوقف ولن يُعاد دون تصريح."],
    ["أسعار حية (OPRA)", "تصل عبر مزود مرخّص من OPRA؛ إعادة نشرها للعموم تحتاج اتفاقية توزيع ورسومًا منفصلة عن الاشتراك."],
    ["إحصاءات مجمّعة (حجم وعقود مفتوحة يومية)", "منشورة يوميًا، والعقود المفتوحة ليست لحظية؛ الجلب الآلي متوقف حتى مراجعة شروط الناشر."],
    ["أسعار العقود للتنفيذ (عرض/طلب)", "الخطة المجانية في Alpaca إرشادية وليست OPRA، فلا تُعد دليل تنفيذ."],
    ["نتائج مشتقة (Greeks وGamma)", "تُحسب فقط من بيانات مسموح بها، ولا تُعرض قبل توفرها."],
  ];

  // Week agenda: only dates a source set (exchange calendar, a company, a Federal Register document).
  const AGENDA_BASIS_AR = { EXCHANGE_CALENDAR: "تقويم بورصة نيويورك", COMPANY_ANNOUNCED: "أعلنته الشركة",
    FEDERAL_REGISTER_EFFECTIVE_ON: "تاريخ في وثيقة Federal Register", FEDERAL_REGISTER_COMMENTS_CLOSE_ON: "تاريخ في وثيقة Federal Register" };
  function agendaGroups(agenda) {
    if (!agenda || agenda.schema !== "ghazi.week_agenda.v1" || !Array.isArray(agenda.items)) return [];
    const groups = new Map();
    for (const it of agenda.items) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(String(it.date || ""))) continue;
      const who = it.symbol || (Array.isArray(it.symbols) ? it.symbols.join("، ") : "");
      const text = [who, it.title_ar, it.title && it.basis !== "EXCHANGE_CALENDAR" ? `«${it.title}»` : ""].filter(Boolean).join(" · ");
      if (!groups.has(it.date)) groups.set(it.date, []);
      groups.get(it.date).push({ text, basis: AGENDA_BASIS_AR[it.basis] || it.basis, url: safeUrl(it.source_url) });
    }
    return [...groups.entries()].map(([date, items]) => ({ date, items }));
  }

  // Platform state as three separate answers, never one "trust" figure:
  // (a) are the runs healthy, (b) is the data there and current, (c) do the signals have a measured edge.
  // Each state carries a word and a shape, so it never depends on colour alone.
  const STATE_MARK = { good: "✓", partial: "◐", stopped: "⏸", bad: "✕", none: "—" };
  function sourceState(s) {
    const o = s && s.last_outcome;
    if (o === "OK") return "good";
    if (o === "PARTIAL") return "partial";
    if (o === "FAILED") return "bad";
    if (o === "NOT_ATTEMPTED" || o === "NOT_CONFIGURED") return "stopped";
    return "none";
  }
  const STOP_AR = { DATA_USE_PERMISSION_REQUIRED: "ينتظر إقرار الاستخدام الداخلي", ACCOUNT_CREDENTIALS_NOT_CONFIGURED: "ينتظر مفاتيح الحساب",
    SOURCE_TERMS_BLOCKED: "موقوف: شروط المزود تمنع الجلب الآلي", NO_API_KEY_HEALTH_ONLY: "بلا مفتاح",
    ACCOUNT_ENTITLEMENT_NOT_ASSERTED: "ينتظر صلاحية حساب", SEC_IDENTITY_MISSING: "ينتظر هوية SEC" };
  // Age applies to the published diagnostic snapshot, never to a price.
  // Prefer the newest valid public run. Never mix counters from different runs.
  function selectCoverage(pairs, previous, now) {
    let best = null;
    const prior = Date.parse(previous?.generated_at);
    for (const [report, health] of pairs) {
      const stamp = Date.parse(report?.generated_at);
      if (!Number.isFinite(stamp) || stamp > now || stamp < prior || !report?.source_status) continue;
      const snap = monitorSnapshot(report, health, now);
      if (snap.stocks === null || snap.options === null) continue;
      if (!best || stamp > best.stamp || (stamp === best.stamp && !best.health && snap.errors !== null)) {
        best = {stamp, report, health: snap.errors === null ? null : health};
      }
    }
    return best;
  }
  function ownerFeedLine(plan, now) {
    const c = plan?.owner_feed_checks;
    if (!c) return "";
    const stamp = Date.parse(c.checked_at);
    const {benchmarks_with_both_frames:b, option_probes:n, recent_indicative:r, historical_only:h} = c;
    if (![b,n,r,h].every(x => Number.isInteger(x) && x >= 0 && x <= 2) ||
        r+h > n || !Number.isFinite(stamp) || stamp > now) return "";
    const time = new Date(stamp).toLocaleString("ar-SA-u-ca-gregory-nu-latn",
      {timeZone:"Asia/Riyadh",day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
    return "فحص خاص · "+time+" الرياض · SPY وQQQ · فريما ٥ و١٥ دقيقة: "+b+"/2 · "+
      (n ? "عقود إرشادية وقت الفحص: حديثة "+r+"، تاريخية "+h+"، متعذرة "+(n-r-h)+" من "+n :
      "لم تُفحص العقود")+" · لا يثبت توفر أسعار عامة أو لحظية";
  }
  function monitorSnapshot(status, health, now) {
    const stamp = Date.parse(status?.generated_at);
    const age = now - stamp;
    const current = Number.isFinite(age) && age >= 0 && age <= 15 * 60000;
    const count = v => Number.isSafeInteger(v) && v >= 0 ? v : null;
    const stocks = count(status?.source_status?.active_stock_sources);
    const options = count(status?.source_status?.active_option_sources);
    const errors = status?.generated_at && status.generated_at === health?.generated_at
      ? count(health?.checks?.critical_pipeline_error_count) : null;
    const blocked = status?.shared_price_blocker === "SPY_BARS_TERMS_BLOCKED";
    const label = !Number.isFinite(age) || age < 0 ? "توقيت غير موثوق" :
      !current ? "تقرير سابق" : "تقرير حديث";
    const issue = blocked ? "توقف مسارا الأسهم والعقود العامة لعدم توفر ترخيص جلب شموع SPY" :
      stocks === 0 || options === 0 || errors > 0 || status?.status === "degraded" ? "تغطية ناقصة" :
      "التقرير لا يثبت لحظية الأسعار";
    return { stocks, options, errors, label, issue, stamp };
  }
  function platformState(cards, log, now) {
    const sc = (cards && cards.scorecards) || {};
    const rel = sc.SYSTEM_RELIABILITY || {}, site = sc.WEBSITE_FUNCTIONALITY || {}, tg = sc.TELEGRAM_DELIVERY || {};
    const sig = sc.SIGNAL_PERFORMANCE || {};
    const run = { title: "سلامة التشغيل", details: [] };
    if (Number.isFinite(rel.value)) {
      run.state = rel.value >= 95 ? "good" : rel.value >= 80 ? "partial" : "bad";
      run.line = `نجح ${n(Math.round(rel.value))}% من التشغيلات المكتملة خلال 24 ساعة.`;
    } else { run.state = "none"; run.line = "لم يُقَس نجاح التشغيل بعد."; }
    if (Number.isFinite(site.value)) run.details.push(`صفحات الموقع العاملة في آخر فحص: ${n(Math.round(site.value))}%.`);
    if (tg.evidence && tg.evidence.last_sent_at) run.details.push(`آخر رسالة قبلها تيليجرام ${ago(tg.evidence.last_sent_at, now) || ""} (رقم ${n(tg.evidence.message_id)}).`);
    run.details.push("نجاح التشغيل لا يعني أن البيانات كاملة أو أن الإشارات صحيحة.");
    const data = { title: "جودة البيانات وتغطيتها", details: [] };
    const rows = (log && log.schema === "ghazi.source_log.v1" && Array.isArray(log.sources)) ? log.sources : [];
    if (!rows.length) { data.state = "none"; data.line = "سجل المصادر غير متاح الآن."; }
    else {
      const by = { good: [], partial: [], stopped: [], bad: [], none: [] };
      for (const s of rows) by[sourceState(s)].push(s);
      const prices = rows.find((s) => s.key === "alpaca_bars");
      data.state = by.bad.length ? "bad" : by.partial.length || by.stopped.length ? "partial" : "good";
      data.line = `تعمل ${n(by.good.length + by.partial.length)} مصادر` + (by.partial.length ? ` (${n(by.partial.length)} جزئيًا)` : "") +
        (by.stopped.length ? `، و${n(by.stopped.length)} موقوفة بشرط أو مفتاح` : "") +
        (by.bad.length ? `، ويفشل الجلب من: ${by.bad.map((s) => s.name_ar).join("، ")}` : "") + "." +
        (prices && sourceState(prices) !== "good" ? " شموع الأسعار لتحليلنا غير متاحة بعد، فلا مستويات سعرية منشورة." : "");
      for (const s of rows) {
        const st = sourceState(s);
        const ratio = s.attempted ? ` · ${n(s.succeeded)}/${n(s.attempted)} جلب ناجح خلال ${n(log.window_days)} يومًا` : "";
        const last = s.last_success_at ? ` · آخر جلب ناجح ${ago(s.last_success_at, now)}` : "";
        const why = st === "stopped" ? (STOP_AR[s.last_detail] || (s.last_outcome === "NOT_CONFIGURED" ? "غير مُعد" : "موقوف")) :
          st === "bad" ? "يفشل الجلب" : st === "partial" ? "يعمل جزئيًا" : st === "good" ? "يعمل" : "لا تشغيل مسجل";
        data.details.push({ mark: STATE_MARK[st], state: st, text: `${s.name_ar}: ${why}${last}${ratio}`, type: s.data_type });
      }
    }
    const signal = { title: "أداء الإشارات المقاس", details: [] };
    if (sig.status === "PROVEN_EDGE") { signal.state = "good"; signal.line = "أفضلية مقاسة خارج العينة مقابل خط الأساس."; }
    else if (sig.status === "NO_PROVEN_EDGE") {
      signal.state = "partial";
      signal.line = "لا أفضلية مثبتة للإشارات حتى الآن، فلا تُعرض كتوصيات.";
    } else { signal.state = "none"; signal.line = "لم يُقَس أداء الإشارات بعد."; }
    const ev = sig.evidence || {};
    if (ev.walk_forward) signal.details.push(`الاختبار المتتابع خارج العينة: ${ev.walk_forward.research_passed ? "تجاوز البوابة" : "لم يتجاوز بوابة البحث"}.`);
    if (ev.spa && Number.isFinite(ev.spa.pvalue_consistent)) signal.details.push(`مقارنة بخط أساس بسيط (كل الأيام): p = ${ev.spa.pvalue_consistent}؛ المطلوب أقل من 0.05.`);
    signal.details.push("زيادة المؤشرات ليست دليل تحسن؛ الإشارة تُحفظ وقت إصدارها ولا يُعدّل تاريخها.");
    return [run, data, signal].map((b) => ({ ...b, mark: STATE_MARK[b.state] }));
  }
  // Liquidity / labour context (liquidity_monitor.json). Each fact keeps its own date and says when it
  // is old or a kept copy; the New York Fed's required notice travels with SOFR (verbatim, English).
  function liquidityFacts(liq, now) {
    const out = [];
    if (!liq) return out;
    const fmt = (v) => (NUM ? NUM.format(v) : String(v));
    const pct = (v) => `⁦${v >= 0 ? "+" : "−"}${fmt(Math.abs(v))}%⁩`;
    const freshness = (b) => (b.kept_previous_copy ? " · تعذّر التحديث، هذه آخر قيمة منشورة"
      : b.stale ? ` · قديمة (عمرها ${fmt(b.age_days)} يومًا)` : "");
    const c = liq.claims;
    if (c && c.available && Number.isFinite(c.initial_claims)) {
      const yoy = Number.isFinite(c.initial_claims_yoy_pct)
        ? `مقارنة بالأسبوع نفسه قبل عام ${pct(c.initial_claims_yoy_pct)}` : "لا مقارنة سنوية متاحة";
      out.push({ key: "claims", label: "طلبات إعانة البطالة الأولية (غير معدّلة موسميًا)", value: fmt(c.initial_claims),
        sub: `أسبوع ${day(c.week_ending) || c.week_ending} · ${yoy}${freshness(c)}`, source: "وزارة العمل الأمريكية (ETA 539)" });
    }
    const f = liq.funding_rates;
    if (f && f.available && f.sofr && Number.isFinite(f.sofr.rate)) {
      const range = Array.isArray(f.target_range) && f.target_range.every(Number.isFinite)
        ? `النطاق المستهدف للفائدة ${f.target_range[0].toFixed(2)}–${f.target_range[1].toFixed(2)}% · ` : "";
      out.push({ key: "sofr", label: "SOFR (فائدة التمويل لليلة واحدة بضمان سندات الخزانة)", value: f.sofr.rate.toFixed(2) + "%",
        sub: `${range}${day(f.sofr.date) || f.sofr.date}${freshness(f)}`, source: "بنك الاحتياطي الفيدرالي في نيويورك",
        notice: f.notice ? [f.notice.SOFR, f.notice.dtcc].filter(Boolean).join(" ") : null });
    }
    return out;
  }

  // Investor attention (wiki_attention.json, Wikipedia pageviews, CC0): the rows furthest above their own
  // 60-day median. Context only; never a price signal. Returns null when the file is missing or invalid.
  function attentionTop(doc, count) {
    if (!doc || doc.schema !== "ghazi.wiki_attention.v1" || doc.is_price_signal !== false || !Array.isArray(doc.rows)) return null;
    const rows = doc.rows.filter((r) => r && r.status === "OK" && Number.isFinite(r.ratio_1d) && SYMBOL_RE.test(r.symbol))
      .sort((a, b) => b.ratio_1d - a.ratio_1d).slice(0, count || 3);
    if (!rows.length) return null;
    return { through: doc.data_through, kept: doc.kept_previous_copy === true,
      rows: rows.map((r) => ({ symbol: r.symbol, ratio: r.ratio_1d, level: r.level, level_ar: r.level_ar, url: r.url })) };
  }

  // Reading + chart series for the liquidity card, from computed fields only (no new numbers here).
  // Observation dates and publication times are kept apart in the captions.
  const BAND_AR = { LOWER: "أقل من الفترة نفسها قبل عام", SIMILAR: "قريبة من الفترة نفسها قبل عام", HIGHER: "أعلى من الفترة نفسها قبل عام" };
  function liquidityReading(liq) {
    const out = { lines: [], claims: null, sofr: null, captions: {} };
    if (!liq) return out;
    const fmt = (v) => (NUM ? NUM.format(v) : String(v));
    const pct = (v) => `⁦${v >= 0 ? "+" : "−"}${fmt(Math.abs(v))}%⁩`;
    const ok = (b) => b && b.available && !b.kept_previous_copy;
    const old = (b) => (b && b.stale ? ` (قديمة: عمرها ${fmt(b.age_days)} يومًا)` : "");
    const c = liq.claims;
    if (ok(c) && Number.isFinite(c.initial_claims_4wk_avg) && Number.isFinite(c.initial_claims_4wk_avg_year_ago)
        && Number.isFinite(c.initial_claims_4wk_yoy_pct)) {
      out.lines.push(`متوسط طلبات إعانة البطالة الأولية لأربعة أسابيع ${fmt(c.initial_claims_4wk_avg)} مقابل ${fmt(c.initial_claims_4wk_avg_year_ago)} في الفترة نفسها قبل عام (${pct(c.initial_claims_4wk_yoy_pct)})` +
        (BAND_AR[c.band_4wk_vs_year_ago] ? ` — ${BAND_AR[c.band_4wk_vs_year_ago]}` : "") + old(c) + ".");
    }
    if (ok(c) && Number.isFinite(c.continued_weeks_claimed) && Number.isFinite(c.continued_yoy_pct)) {
      out.lines.push(`الطلبات المستمرة ${fmt(c.continued_weeks_claimed)} لأسبوع ${day(c.continued_reflect_week) || c.continued_reflect_week} (${pct(c.continued_yoy_pct)} على أساس سنوي)${old(c)}.`);
    }
    if (ok(c) && Array.isArray(c.chart_52w) && c.chart_52w.length) {
      out.claims = { current: c.chart_52w.filter((r) => Number.isFinite(r[1])).map((r) => ({ time: r[0], value: r[1] })),
        yearAgo: c.chart_52w.filter((r) => Number.isFinite(r[2])).map((r) => ({ time: r[0], value: r[2] })) };
      const pub = Date.parse(c.source_last_modified || "");
      out.captions.claims = `أسبوع الملاحظة الأخير حتى ${day(c.week_ending) || c.week_ending} · نشرت وزارة العمل الملف ${Number.isFinite(pub) ? day(new Date(pub).toISOString()) : "—"} · غير معدّلة موسميًا` +
        (c.stale ? " · قديمة" : "");
    }
    const f = liq.funding_rates;
    if (ok(f) && f.sofr && Number.isFinite(f.sofr.rate)) {
      const r = Array.isArray(f.target_range) && f.target_range.every(Number.isFinite) ? f.target_range : null;
      // inside the range only when it is; otherwise above/below by how many basis points. The range is kept
      // left-to-right inside Arabic text (otherwise it splits as "−3.75 … %4.00").
      const rate = f.sofr.rate, span = r ? `⁦${r[0].toFixed(2)}–${r[1].toFixed(2)}%⁩` : "";
      const where = !r ? "" : rate > r[1] ? ` أعلى من سقف النطاق المستهدف ${span} بـ${fmt(Math.round((rate - r[1]) * 100))} نقطة أساس`
        : rate < r[0] ? ` أدنى من أرضية النطاق المستهدف ${span} بـ${fmt(Math.round((r[0] - rate) * 100))} نقطة أساس` : ` ضمن النطاق المستهدف ${span}`;
      out.lines.push(`SOFR ${rate.toFixed(2)}%${where}` +
        (Number.isFinite(f.days_p99_above_target_top) && f.window_days ? `؛ تجاوز المئين 99 سقف النطاق في ${fmt(f.days_p99_above_target_top)} من آخر ${fmt(f.window_days)} يوم عمل` : "") + old(f) + ".");
      const h = (f.sofr_history || []).filter((x) => Array.isArray(x) && Number.isFinite(x[1]));
      out.sofr = { rate: h.map((x) => ({ time: x[0], value: x[1] })), p99: h.filter((x) => Number.isFinite(x[2])).map((x) => ({ time: x[0], value: x[2] })),
        top: h.filter((x) => Number.isFinite(x[3])).map((x) => ({ time: x[0], value: x[3] })) };
      out.captions.sofr = `آخر تاريخ سريان ${day(f.sofr.date) || f.sofr.date} · يُنشر نحو الثامنة صباحًا بتوقيت نيويورك في يوم العمل التالي` + (f.stale ? " · قديمة" : "");
      if (f.notice) out.notice = [f.notice.SOFR, f.notice.dtcc].filter(Boolean).join(" ");
    }
    const tri = liq.repo && liq.repo.tri_party_rate, vol = liq.repo && liq.repo.tri_party_volume;
    if (ok(liq.repo) && tri && tri.available && !tri.stale && Number.isFinite(tri.value)) {
      let line = `فائدة الريبو الثلاثي لليلة ${tri.value.toFixed(2)}%` + (Number.isFinite(tri.change_bp) ? ` (${tri.change_bp >= 0 ? "+" : "−"}${fmt(Math.abs(tri.change_bp))} نقطة أساس عن شهر)` : "");
      if (vol && vol.available && Number.isFinite(vol.value)) line += `، وحجمه ${fmt(Math.round(vol.value / 1e9))} مليار دولار` + (Number.isFinite(vol.change_pct) ? ` (${pct(vol.change_pct)} عن شهر)` : "");
      out.lines.push(line + ` — بيانات OFR أولية بتاريخ ${day(tri.date) || tri.date}.`);
    }
    if (out.lines.length) out.lines.push("مؤشرات للاقتصاد والتمويل عمومًا؛ لا تقيس تدفقًا إلى سهم بعينه ولا تحدد اتجاه صفقة.");
    return out;
  }

  // Display only. Never read a frame or forward a widget rating to the model.
  function displayStudies(tv, symbol, colorTheme) {
    const info = tv?.resolve(symbol);
    if (!info?.tv) return [];
    return ["5m", "15m"].map(interval => ({
      title: info.tv + " · " + interval,
      cfg: { ...tv.config("technical-analysis", symbol), interval, colorTheme,
        isTransparent: false, showIntervalTabs: false, disableInterval: true }
    }));
  }

  // No storage, transmission or provider calls. Inputs are unverified user observations.
  function matchScan(input, events, now) {
    const by = bySymbol(events);
    const picks = new Map(), seen = new Set();
    let invalid = 0, excluded = 0;
    for (const line of input.trim().split(/\r?\n/)) {
      if (!line.trim()) continue;
      const parts = line.trim().toUpperCase().split(/[,،\s]+/);
      const [symbol, price, volume] = parts;
      if (parts.length !== 3 || !SYMBOL_RE.test(symbol) ||
          ![price,volume].every(v => /^\d+(?:\.\d+)?$/.test(v) && Number.isFinite(+v) && +v > 0)) {
        invalid++; continue;
      }
      if (seen.has(symbol)) { invalid++; picks.delete(symbol); continue; }
      seen.add(symbol);
      if (+price >= 20 || +volume < 2) { excluded++; continue; }
      const recent = (by.get(symbol) || []).filter(e => {
        const age = now - Date.parse(e.date);
        return age >= 0 && age < 7 * 86400000;
      });
      const risk = recent.some(e => e.info.group === "risk" || ["DILUTION_RISK","IR_FINANCING"].includes(e.kind));
      const event = recent.find(e => !["risk","admin"].includes(e.info.group) && e.kind !== "IR_FINANCING");
      picks.set(symbol, {symbol, price:+price, volume:+volume, event, risk});
    }
    return {invalid, excluded, rows:[...picks.values()].sort((a,b) =>
      Number(a.risk)-Number(b.risk) || Number(!!b.event)-Number(!!a.event) || b.volume-a.volume)};
  }

  // One long standard 100-share contract. Money is held in integer cents.
  function ticketCost(values) {
    if (!Array.isArray(values) || values.length !== 5) return null;
    const numbers = values.map(value => {
      const raw = String(value).trim().replace(/[٠-٩]/g, d=>String(d.charCodeAt(0)-1632))
        .replace(/[۰-۹]/g,d=>String(d.charCodeAt(0)-1776)).replace("٫",".");
      return /^(?:\d{1,7}(?:\.\d{0,2})?|\.\d{1,2})$/.test(raw) ? Math.round(Number(raw)*100) : NaN;
    });
    if (!numbers.every(Number.isSafeInteger)) return null;
    const [bid,ask,budget,fee,slip] = numbers;
    if (!ask || !budget || bid>ask) return null;
    const entry = (ask+slip)*100+fee;
    const exit = bid>slip ? (bid-slip)*100-fee : null;
    const loss = exit===null ? null : entry-exit;
    // Minimum bid rounded UP to one cent, before any venue tick constraints.
    const required = percent => Math.ceil((entry*(100+percent)+fee*100)/10000)+slip;
    return {bid:bid/100, ask:ask/100, entry, remaining:budget-entry, loss, lossPct:loss===null?null:100*loss/entry,
      flat:required(0), half:required(50), double:required(100)};
  }

  function contractEvidence(side, values) {
    if (!["CALL","PUT"].includes(side) || values.length !== 5 || values.some(x => !Number.isFinite(x))) return null;
    const [move, volume, oi, bid, ask] = values;
    if (move < -100 || !Number.isSafeInteger(volume) || volume < 0 || !Number.isSafeInteger(oi) ||
        oi < 0 || bid < 0 || ask <= 0 || ask < bid) return null;
    const ratio = oi ? volume / oi : null;
    return { ratio, spread: bid ? 200*(ask-bid)/(ask+bid) : null,
      aligned: move === 0 ? null : (side === "CALL") === (move > 0) };
  }

  function eventWeek(events, now) {
    const end = Math.floor(now / 86400000);
    return Array.from({length:7}, (_, i) => {
      const stamp = (end-6+i)*86400000;
      const date = new Date(stamp).toISOString().slice(0,10);
      const rows = events.filter(e => e.date.slice(0,10) === date && e.info.group !== "admin");
      return {date, count:rows.length, risks:rows.filter(e => e.info.group==="risk").length};
    });
  }

  const api = { deskEvidence, disclosures, positionAge, ticketCost, contractEvidence, matchScan, eventWeek, displayStudies, sessionState, eventRows, liquidityFacts, liquidityReading, attentionTop, filterEvents, headline, eventText, timesLine, indexRows, leaderRows, smallRows,
    searchIndex, suggest, optionMath, positionMath, kindInfo, day, FILTERS, INDEX_ROWS, CORE_LEADERS, generalRows, newsDistribution,
    foldAr, nasdaqMap, flagRows, flagSummary, readingLine, agendaGroups, companyCounts, OPTION_DATA_KINDS, GAP_AR, funnelLine, GLOSSARY,
    platformState, sourceState, monitorSnapshot, selectCoverage, ownerFeedLine };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (!root || !root.document) return;

  // ====================== browser ======================
  const doc = root.document;
  const $ = (id) => doc.getElementById(id);
  const el = (tag, cls, text) => { const x = doc.createElement(tag); if (cls) x.className = cls; if (text != null) x.textContent = text; return x; };
  const state = { tab: "indices", data: {}, events: [], symbol: null, newsFilter: "important", sector: "core", sort: "latest",
    smallView: "catalysts", nasdaq: null, scroll: {} };
  const wide = () => root.matchMedia("(min-width: 1024px)").matches;

  async function load(name, file) {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = setTimeout(() => ctrl && ctrl.abort(), 10000);
    try {
      const get = () => fetch(DATA + (file || FILES[name]), { cache: "no-store", signal: ctrl ? ctrl.signal : undefined });
      let r;
      try { r = await get(); } catch (error) {
        if (!root.navigator.onLine || ctrl?.signal.aborted) throw error;
      }
      // One staggered retry only for connection loss and transient gateway errors.
      if (!r || [502,503,504].includes(r.status)) {
        await new Promise(resolve => setTimeout(resolve, 450 + Math.random() * 900));
        r = await get();
      }
      if (!r.ok) throw new Error("HTTP " + r.status);
      // Set by sw.js only when the network failed and the last saved copy was served.
      const mark = /^ghazi-cached (\S+)$/.exec(r.statusText || "");
      const cached = r.headers.get("x-ghazi-cached-at") || (mark && mark[1]);
      if (cached && (!state.cachedAt || cached < state.cachedAt)) state.cachedAt = cached;
      return await r.json();
    } catch { return null; } finally { clearTimeout(timer); }
  }
  // The Nasdaq Listed directory, once; search, the catalysts tab and the detail view use it.
  let nasdaqPromise = null;
  function ensureNasdaq() {
    if (!nasdaqPromise) nasdaqPromise = load("nasdaq", NASDAQ_FILE).then((d) => {
      state.data.nasdaq = d; state.nasdaq = nasdaqMap(d);
      index = searchIndex(state.data.directory, state.events, state.nasdaq);
      return state.nasdaq;
    });
    return nasdaqPromise;
  }
  // TradingView widgets mounted only when their section is opened (they render their own data).
  function externalLink(label, url) {
    const a = el("a", null, label + " ↗");
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer nofollow";
    return a;
  }
  function lazyEmbed(title, kind, cfg, note, attribution) {
    const d = el("details", "gr-card gr-embed"); d.append(el("summary", null, title));
    d.addEventListener("toggle", () => {
      if (!d.open || d.dataset.mounted) return;
      d.dataset.mounted = "1";
      const holder = el("div", "tradingview-widget-container"); holder.append(el("div", "tradingview-widget-container__widget"));
      const s = doc.createElement("script"); s.async = true; s.src = "https://s3.tradingview.com/external-embedding/embed-widget-" + kind + ".js";
      s.textContent = JSON.stringify(cfg);
      s.onerror = () => { holder.replaceChildren(el("p", "gr-muted", "تعذّر تحميل أداة TradingView.")); };
      if (attribution) {
        const credit = el("div", "tradingview-widget-copyright");
        credit.append(externalLink("TradingView", attribution)); holder.append(credit);
      }
      holder.append(s); d.append(holder, el("p", "gr-muted", note));
    });
    return d;
  }

  // ----- liquidity card: computed reading + two charts (lightweight-charts, already used by classic.html) -----
  const LWC_SRC = "https://cdn.jsdelivr.net/npm/lightweight-charts@5.2.1/dist/lightweight-charts.standalone.production.js";
  let lwcPromise = null;
  let liveCharts = [];   // disposed on each re-render, so tab switches do not leak charts
  function loadLwc() {
    if (root.LightweightCharts) return Promise.resolve(root.LightweightCharts);
    if (!lwcPromise) {
      lwcPromise = new Promise((ok, fail) => {
        const s = doc.createElement("script"); s.src = LWC_SRC; s.async = true; s.crossOrigin = "anonymous";
        s.onload = () => (root.LightweightCharts ? ok(root.LightweightCharts) : fail(new Error("no LightweightCharts")));
        s.onerror = () => { lwcPromise = null; fail(new Error("load")); };
        doc.head.append(s);
      });
    }
    return lwcPromise;
  }
  function lineChart(box, lines, format) {
    loadLwc().then((L) => {
      const css = root.getComputedStyle(doc.documentElement);
      const v = (name, fb) => css.getPropertyValue(name).trim() || fb;
      const chart = L.createChart(box, { autoSize: true, height: 220,
        layout: { background: { color: "transparent" }, textColor: v("--text-2", "#8a94a6"), fontFamily: v("--font", "sans-serif") },
        grid: { vertLines: { visible: false }, horzLines: { color: v("--line", "#2a3344") } },
        rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false },
        localization: { locale: "ar-u-nu-latn", priceFormatter: format }, handleScroll: false, handleScale: false });
      for (const ln of lines) {
        const s = chart.addSeries(L.LineSeries, { color: v(ln.color, "#5a8ce6"), lineWidth: ln.width || 2, lineStyle: ln.dashed ? 2 : 0,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: true });
        s.setData(ln.data);
      }
      chart.timeScale().fitContent();
      liveCharts.push(chart);
      box.dataset.ready = "1";
    }).catch(() => { box.replaceChildren(el("p", "gr-muted", "تعذّر تحميل مكتبة الرسم؛ القيم في الجدول أدناه.")); box.dataset.ready = "fallback"; });
  }
  function legend(items) {
    const ul = el("ul", "gr-legend");
    for (const [label, cls] of items) { const li = el("li", cls); li.append(el("i", null)); li.append(doc.createTextNode(label)); ul.append(li); }
    return ul;
  }
  function valuesTable(caption, head, rows) {
    const d = el("details", "gr-values"); d.append(el("summary", null, caption));
    const t = el("table"); const tr = el("tr"); for (const h of head) tr.append(el("th", null, h)); t.append(tr);
    for (const r of rows) { const row = el("tr"); for (const c of r) row.append(el("td", null, c)); t.append(row); }
    d.append(t); return d;
  }
  function liquidityCard() {
    for (const c of liveCharts) { try { c.remove(); } catch { /* already gone */ } }
    liveCharts = [];
    const rd = liquidityReading(state.data.liquidity);
    if (!rd.lines.length) return null;
    const card = el("section", "gr-card gr-liq"); card.setAttribute("aria-labelledby", "gr-liq-title");
    const h = el("h2", null, "السيولة وسوق العمل الأمريكي"); h.id = "gr-liq-title"; card.append(h);
    const ul = el("ul", "gr-liq-lines"); for (const line of rd.lines) ul.append(el("li", null, line)); card.append(ul);
    const fmtN = (x) => n(Math.round(x));
    if (rd.claims && rd.claims.current.length) {
      card.append(el("h3", null, "طلبات الإعانة الأولية أسبوعيًا مقابل الأسبوع نفسه قبل عام"));
      card.append(legend([["هذا العام", "gr-lg-now"], ["قبل عام", "gr-lg-ago"]]));
      const box = el("div", "gr-liq-chart"); box.dir = "ltr"; box.dataset.chart = "claims";
      box.setAttribute("role", "img"); box.setAttribute("aria-label", "رسم طلبات الإعانة الأولية لآخر 52 أسبوعًا مع الأسبوع نفسه قبل عام");
      card.append(box, el("p", "gr-muted", rd.captions.claims));
      lineChart(box, [{ data: rd.claims.current, color: "--accent" }, { data: rd.claims.yearAgo, color: "--text-3", dashed: true, width: 1 }], fmtN);
      const byWeek = new Map(rd.claims.yearAgo.map((p) => [p.time, p.value]));
      card.append(valuesTable("القيم (آخر 8 أسابيع)", ["الأسبوع", "هذا العام", "قبل عام"],
        rd.claims.current.slice(-8).reverse().map((p) => [day(p.time) || p.time, n(p.value), byWeek.has(p.time) ? n(byWeek.get(p.time)) : "—"])));
    }
    if (rd.sofr && rd.sofr.rate.length) {
      card.append(el("h3", null, "SOFR يوميًا مع المئين 99 وسقف النطاق المستهدف"));
      card.append(legend([["SOFR", "gr-lg-now"], ["المئين 99", "gr-lg-ago"], ["سقف النطاق", "gr-lg-top"]]));
      const box = el("div", "gr-liq-chart"); box.dir = "ltr"; box.dataset.chart = "sofr";
      box.setAttribute("role", "img"); box.setAttribute("aria-label", "رسم SOFR اليومي مع المئين 99 وسقف النطاق المستهدف");
      card.append(box, el("p", "gr-muted", rd.captions.sofr));
      lineChart(box, [{ data: rd.sofr.rate, color: "--accent" }, { data: rd.sofr.p99, color: "--text-3", dashed: true, width: 1 },
        { data: rd.sofr.top, color: "--warn", width: 1 }], (x) => x.toFixed(2) + "%");
      card.append(valuesTable("القيم (آخر 8 أيام)", ["التاريخ", "SOFR", "المئين 99"],
        rd.sofr.rate.slice(-8).reverse().map((p) => { const q = rd.sofr.p99.find((x) => x.time === p.time);
          return [day(p.time) || p.time, p.value.toFixed(2) + "%", q ? q.value.toFixed(2) + "%" : "—"]; })));
      if (rd.notice) { const p = el("p", "gr-fact-note", rd.notice); p.lang = "en"; p.dir = "ltr"; card.append(p); }
    }
    card.append(el("p", "gr-muted", "المصادر: وزارة العمل الأمريكية (ETA 539)، بنك الاحتياطي الفيدرالي في نيويورك، مكتب البحوث المالية (OFR)."));
    return card;
  }

  // ----- watchlist (this browser only) -----
  function watchList() {
    try { const v = JSON.parse(root.localStorage.getItem(WATCH_KEY) || "[]"); return Array.isArray(v) ? v.filter((s) => SYMBOL_RE.test(s)).slice(0, 30) : []; }
    catch { return []; }
  }
  function saveWatch(list) { try { root.localStorage.setItem(WATCH_KEY, JSON.stringify(list.slice(0, 30))); } catch { /* storage blocked */ } }
  // The badge on «متابعتي»; the list itself is the watch section.
  function renderWatch() {
    const count = watchList().length;
    const b = $("gr-watch-count");
    if (b) { b.textContent = count ? n(count) : ""; b.dataset.n = String(count); }
    if (state.tab === "watch") renderTab();
  }

  // ----- theme (this browser only): auto follows the device -----
  const THEME_KEY = "ghazi.theme.v1";
  function themeChoice() { try { return root.localStorage.getItem(THEME_KEY) || "dark"; } catch { return "dark"; } }
  function currentTheme() { return doc.documentElement.dataset.theme === "light" ? "light" : "dark"; }
  function applyTheme(choice) {
    try { root.localStorage.setItem(THEME_KEY, choice); } catch { /* storage blocked */ }
    const light = choice === "light" || (choice === "auto" && root.matchMedia("(prefers-color-scheme: light)").matches);
    if (light) doc.documentElement.dataset.theme = "light"; else delete doc.documentElement.dataset.theme;
    // TradingView frames carry their own theme: remount what is on screen.
    const tape = $("gr-tape"); if (tape) { delete tape.dataset.mounted; tape.replaceChildren(); if ($("gm-facts").open) renderTape(); }
    if (state.symbol) mountChart(state.symbol, (doc.querySelector('[data-gr-chart] .gr-chart-bar [aria-pressed="true"]') || {}).dataset?.interval || "D");
  }
  function syncWatchButton() {
    const b = $("gr-d-watch"); if (!b || !state.symbol) return;
    const on = watchList().includes(state.symbol);
    b.setAttribute("aria-pressed", String(on)); b.textContent = on ? "★ في متابعتي" : "☆ متابعة";
  }

  // ----- summary -----
  // Summary cards: a short label, the value, then one small line of detail (date, source, comparison).
  const DATA_WORD = { good: "سليمة", partial: "تعمل جزئيًا", stopped: "موقوفة جزئيًا", bad: "متعثرة" };
  function factCard(label, value, sub, extra) {
    const li = el("li", "gr-fact" + (extra ? " " + extra : ""));
    li.append(el("span", "gr-fact-label", label), el("strong", null, value));
    if (sub) li.append(el("span", "gr-fact-sub", sub));
    return li;
  }
  function renderFacts() {
    const facts = $("gr-facts");
    facts.replaceChildren();
    const add = (label, value, sub, extra) => facts.append(factCard(label, value, sub, extra));
    const { plan, macro, catalysts } = state.data;
    const last = plan && plan.session ? plan.session.last_closed_session : null;
    if (last) add("آخر جلسة مكتملة", day(last));
    const curve = macro && macro.treasury_curve;
    if (curve && curve.available && curve.yields_pct && Number.isFinite(curve.yields_pct["10Y"])) {
      const sp = curve.spreads_bp && curve.spreads_bp["10Y_2Y"];
      add("عائد سندات 10 سنوات", curve.yields_pct["10Y"].toFixed(2) + "%",
        (Number.isFinite(sp) ? `الفارق مع سنتين ${signed(sp, n(Math.abs(sp)))} نقطة · ` : "") + day(curve.curve_date));
    }
    if (catalysts) {
      const week = state.events.filter((e) => e.info.group !== "admin" && Date.now() - Date.parse(e.date + "T00:00:00Z") <= 7 * 864e5);
      add("أحداث رسمية مهمة", n(week.length), "آخر 7 أيام · حُدّثت " + (ago(catalysts.generated_at, Date.now()) || "—"));
    }
    // Price-analysis path, stage by stage: a symbol directory is not a price scan.
    const fn = plan && plan.analysis_funnel;
    if (fn) add("رموز حُللت سعريًا", n((fn.analysed || {}).count || 0), funnelLine(fn));
    // Investor attention: Wikipedia pageviews vs each company's own 60-day median (CC0), context only.
    const att = attentionTop(state.data.attention, 3);
    if (att) {
      const lead = att.rows[0];
      const others = att.rows.slice(1).map((r) => `${r.symbol} ×${r.ratio.toFixed(1)}`).join(" · ");
      add("اهتمام المستثمرين (ويكيبيديا)", `${lead.symbol} ×${lead.ratio.toFixed(1)} · ${lead.level_ar}`,
        (others ? others + " · " : "") + `مقارنة بوسيط 60 يومًا · بيانات ${day(att.through) || att.through}` +
        (att.kept ? " · تعذّر التحديث، آخر نسخة" : "") + " · سياق وليس إشارة سعر", "gr-fact-wide");
    }
    // one practical sentence on data, its details under «المزيد ← حالة المنصة»
    const dataState = platformState(state.data.scorecards, state.data.sources, Date.now())[1];
    if (dataState.state !== "none") {
      add("حالة البيانات", `${dataState.mark} ${DATA_WORD[dataState.state] || ""}`.trim(), dataState.line,
        "gr-fact-wide gr-fact-" + dataState.state);
    }
    // Macro and funding context sits in one folded block. SOFR is only shown together with the New York
    // Fed's required notice (verbatim, English): opening the block shows both, a closed block shows neither.
    const macroFacts = liquidityFacts(state.data.liquidity, Date.now());
    if (macroFacts.length) {
      const holder = el("li", "gr-fact-more");
      const d = el("details");
      d.append(el("summary", null, "الاقتصاد والسيولة: " + macroFacts.map((f) => f.key === "sofr" ? "فائدة SOFR" : "طلبات إعانة البطالة").join(" و")));
      const inner = el("ul", "gr-facts gr-facts-inner");
      for (const f of macroFacts) {
        inner.append(factCard(f.key === "sofr" ? "فائدة SOFR لليلة واحدة" : "طلبات إعانة البطالة الأولية", f.value,
          `${f.sub} · المصدر: ${f.source}`));
        if (f.notice) { const note = el("li", "gr-fact-note", f.notice); note.lang = "en"; note.dir = "ltr"; inner.append(note); }
      }
      d.append(inner); holder.append(d); facts.append(holder);
    }
    if (!facts.children.length) facts.append(el("li", "gr-fact gr-muted", "ملخص السوق غير متاح الآن؛ تعذّر تحميل الملفات المنشورة."));
  }
  function renderTape() {
    const box = $("gr-tape");
    if (!box || box.dataset.mounted) return;
    box.dataset.mounted = "1";
    const holder = el("div", "tradingview-widget-container");
    holder.append(el("div", "tradingview-widget-container__widget"));
    const s = doc.createElement("script"); s.async = true; s.src = TAPE_SRC;
    s.textContent = JSON.stringify({ symbols: INDEX_ROWS.map((r) => ({ proName: `${r.symbol === "QQQ" ? "NASDAQ" : "AMEX"}:${r.symbol}`, title: r.symbol })),
      // Opaque dark theme: a transparent frame on a dark-scheme page is painted white by the browser.
      showSymbolLogo: false, colorTheme: currentTheme(), isTransparent: false, displayMode: "compact", locale: "ar_AE" });
    s.onerror = () => { box.replaceChildren(); };
    holder.append(s); box.append(holder);
  }
  function coverageText() {
    return (state.failedCheck ? "تعذّر التحديث · " : "") +
      monitorSnapshot(state.published, state.health, Date.now()).issue + " · تقارير التشغيل مستقلة عن شريط العرض الخارجي.";
  }
  function showCoverage() {
    const box = $("gm-coverage");
    const snap = monitorSnapshot(state.published, state.health, Date.now());
    const time = Number.isFinite(snap.stamp) ? new Date(snap.stamp).toLocaleString("ar-SA-u-ca-gregory-nu-latn",
      { timeZone: "Asia/Riyadh", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "";
    const evidence = deskEvidence(state.published, state.health, Date.now(), state.failedCheck);
    $("trust-state").textContent = evidence.label;
    $("trust-facts").replaceChildren(...evidence.facts.map(text => el("p", null, text)));
    const grid = el("div", "gm-grid");
    for (const [label, value] of [["مصادر الأسهم العامة",snap.stocks], ["العقود",snap.options], ["أخطاء حرجة",snap.errors]]) {
      const cell = el("div"); cell.append(el("span", null, label), el("strong", null, value ?? "—")); grid.append(cell);
    }
    const msg = !state.published ? "تعذّر فحص تقرير المصادر" : snap.label + " · " + time + " · " + snap.issue;
    box.replaceChildren(grid, el("p", null, (state.failedCheck && state.published ? "تعذّر التحديث · " : "") + msg));
  }
  async function checkCoverage() {
    if (state.checking || doc.hidden) return;
    state.lastCheck = Date.now();
    state.checking = true;
    const button = $("gm-check"); button.disabled = true;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 6500);
    const read = async path => {
      try {
        const r = await fetch(path, {cache:"no-store", signal:ctrl.signal});
        return r.ok && !r.headers.has("x-ghazi-cached-at") ? await r.json() : null;
      } catch { return null; }
    };
    try {
      const pairs = await Promise.all([DATA, "./data/"].map(base =>
        Promise.all([read(base + "data-status.json"), read(base + "health.json")])));
      const next = selectCoverage(pairs, state.published, Date.now());
      state.failedCheck = !next;
      if (next) {
        state.published = next.report;
        if (next.health || state.health?.generated_at !== next.report.generated_at) state.health = next.health;
      }
      if (state.tab === "health" && $("gm-health-line")) $("gm-health-line").textContent = coverageText();
      showCoverage();
    } finally { clearTimeout(timer); state.checking = false; button.disabled = false; }
  }
  function renderSession() {
    $("gm-time").textContent = "الرياض  " + new Date().toLocaleTimeString("en-GB", { timeZone:"Asia/Riyadh", hour:"2-digit", minute:"2-digit" });
    if (state.published) showCoverage();
    const box = $("gr-session");
    const st = sessionState(state.data.plan, Date.now());
    box.dataset.state = st.state; box.querySelector("span").textContent = st.text;
  }

  // ----- list -----
  // A row is one button (symbol, reason, time, tags); a source link, when any, sits outside it.
  function rowEl(r, link) {
    const row = el("div", "gr-row"); row.setAttribute("role", "listitem"); row.dataset.grSymbol = r.symbol;
    const open = el("button", "gr-row-open"); open.type = "button";
    const sym = el("span", "gr-sym", r.symbol); sym.translate = false; // tickers must not be auto-translated
    const id = el("span", "gr-row-id"); id.append(sym); if (r.name) id.append(el("span", "gr-name", r.name));
    open.append(id, el("span", "gr-time", r.time || ""), el("span", "gr-why" + (r.quiet ? " gr-muted" : ""), r.why));
    const meta = el("span", "gr-meta");
    for (const t of r.tags || []) { const tag = el("span", "gr-tag", t.text); tag.dataset.kind = t.kind; meta.append(tag); }
    if (r.times) meta.append(el("span", null, r.times));
    if (meta.children.length) open.append(meta);
    open.addEventListener("click", () => openSymbol(r.symbol));
    row.append(open);
    const url = link && safeUrl(link.url);
    if (url) {
      const a = el("a", "gr-row-link", link.text + " ↗"); a.href = url; a.target = "_blank"; a.rel = "noopener";
      row.append(a);
    }
    if (state.symbol === r.symbol) row.setAttribute("aria-current", "true");
    return row;
  }
  function select(options, value, label, onChange) {
    const s = el("select"); s.setAttribute("aria-label", label);
    for (const [v, t] of options) { const o = el("option", null, t); o.value = v; if (v === value) o.selected = true; s.append(o); }
    s.addEventListener("change", () => onChange(s.value));
    return s;
  }
  function compactState(title, line, details) {
    const card = el("section", "gr-card");
    card.append(el("h2", null, title), el("p", null, line));
    if (details && details.length) {
      const d = el("details", "gr-more"); d.append(el("summary", null, "التفاصيل"));
      const ul = el("ul"); for (const t of details) ul.append(el("li", null, t)); d.append(ul); card.append(d);
    }
    return card;
  }

  const TAB_TITLES = { indices: "المؤشرات", leaders: "القياديات", small: "أسهم ذات محفزات", options: "العقود والخيارات", news: "الأخبار",
    health: "صحة النظام والمصادر", ai: "الذكاء الاصطناعي", alerts: "سجل التنبيهات", radar: "رادار الأسهم دون ٢٠ دولارًا", watch: "متابعتي", more: "المزيد" };
  // Rows for the radar (review priority across every list) and the watchlist.
  function nameOf(symbol, top) {
    const m = directoryMap(state.data.directory).get(symbol);
    const listed = state.nasdaq ? state.nasdaq.get(symbol) : null;
    const idx = INDEX_ROWS.find((r) => r.symbol === symbol);
    return (m && m.name) || (idx && idx.name) || (listed && listed.name) || (top && top.issuer) || FALLBACK_NAMES[symbol] || "";
  }
  function renderPulse() {
    const box = $("gm-pulse");
    const published = state.data.catalysts?.generated_at;
    box.replaceChildren();
    const plan = state.data.plan, funnel = plan?.analysis_funnel;
    if (!published || !Number.isFinite(Date.parse(published)) || Date.parse(published)>Date.now()) {
      box.append(el("p","gr-muted","تاريخ تقرير الإفصاحات غير متاح"));
    } else {
      const week=eventWeek(state.events,Date.parse(published));
      const max=Math.max(...week.map(d=>d.count),1);
      const panel=el("button","gm-week");
      const chart=el("span","gm-bars"); chart.dir="ltr";
      for (const d of week) {
        const bar=el("span");
        const line=el("i"); line.style.height=(d.count/max*48)+"px";
        bar.append(el("b",null,d.count),line,el("span",null,d.date.slice(-2)));
        bar.title=day(d.date)+" · "+d.count+" حدث";
        chart.append(bar);
      }
      const title=el("strong",null,week.reduce((v,d)=>v+d.count,0)+" حدثًا رسميًا");
      title.append(el("small",null,"٧ أيام حتى "+day(week[6].date)+" ↗"));
      panel.append(title,chart);
      panel.onclick=()=>setTab("news",true);
      box.append(panel);
    }
    const audit = el("details", "desk-audit");
    audit.append(el("summary", null, "نتائج الفحص الخاص"));
    const ownerStatus = ownerFeedLine(plan, Date.now());
    if (ownerStatus) audit.append(el("div","gm-history",ownerStatus));
    const a=funnel?.analysed?.count, total=funnel?.bars_fetched?.attempted;
    if (Number.isInteger(a) && Number.isInteger(total) && total>=a && total>0)
      audit.append(el("div","gm-history","التحليل الخاص · "+day(plan.generated_at)+" · "+a+" من "+total+" رمزًا"));
    if (audit.children.length > 1) box.append(audit);
  }

  function optionsDesk() {
    const box=section("قبل شراء العقد");
    box.append(el("p","gr-muted","لعقد قياسي واحد من 100 سهم. أدخل سعري الوسيط في اللحظة نفسها. الحساب على جهازك فقط."));
    const fields=el("div","gm-fields gm-ticket"), result=el("div","gm-result");
    result.setAttribute("aria-live","polite");
    const inputs=[], activity=[], side=el("div","gm-side"), outcome=el("div","gm-result");
    const extra=el("details","gm-check"), stats=el("div","gm-fields");
    extra.append(el("summary",null,"مقارنة نشاط العقد بحركة الأصل"),side,stats,outcome);
    let selected="CALL";
    const metric=(panel,label,value)=>{
      const line=el("div","gm-metric"), amount=el("bdi",null,value);
      amount.dir="ltr";line.append(el("span",null,label),amount);panel.append(line);
    };
    const money=c=>"$"+(c/100).toFixed(2);
    const update=()=>{
      result.replaceChildren(); outcome.replaceChildren();
      const values=inputs.map(x=>x.value.trim());
      const t=ticketCost(values);
      if (values[0] && values[1]) {
        const pair=ticketCost([...values.slice(0,2),"1","0","0"]);
        if (pair && activity.every(x=>x.value!=="")) {
          const data=contractEvidence(selected,[...activity.map(x=>Number(x.value)),
            pair.bid,pair.ask]);
          if (!data) outcome.append(el("p",null,"تحقق من حجم العقد والفائدة المفتوحة وحركة الأصل."));
          else {
            metric(outcome,"الحجم ÷ الفائدة المفتوحة",data.ratio===null?"غير محسوب":data.ratio.toFixed(2)+"×");
            metric(outcome,"الفارق من منتصف السعر",data.spread===null?"لا طلب شراء":data.spread.toFixed(2)+"%");
            metric(outcome,"حركة الأصل",data.aligned===null?"ثابتة":data.aligned?"توافق نوع العقد":"تعاكس نوع العقد");
            outcome.append(el("p","gr-muted","هذه المقارنة لا تحدد اتجاه تنفيذ الصفقات أو احتمال ربح العقد."));
          }
        }
      }
      if (!t) {
        result.append(el("p","gr-muted",values.some(x=>!x) ?
          "أكمل الحقول الخمسة. اكتب صفرًا إذا افترضت عدم وجود عمولة أو انزلاق." :
          "راجع الأرقام. الطلب لا يتجاوز العرض والميزانية موجبة. استخدم منزلتين عشريتين كحد أقصى."));
        return;
      }
      const summary=el("div","gm-balance");
      summary.dataset.over=String(t.remaining<0);
      const figure=el("bdi",null,money(t.entry));figure.dir="ltr";
      const delta=el("bdi",null,money(Math.abs(t.remaining)));delta.dir="ltr";
      summary.append(el("span",null,"تكلفة الدخول"),figure,el("span",null,t.remaining<0?"تجاوز الميزانية":"المتبقي من الميزانية"),delta);
      result.append(summary);
      if(t.loss===null){
        result.append(el("p","gr-muted","لا يوجد طلب شراء موجب بعد الانزلاق المفترض. تعذّر تقدير الخروج الفوري."));
      } else {
        metric(result,"خسارة الخروج الفوري",money(t.loss)+" · "+t.lossPct.toFixed(2)+"%");
      }
      metric(result,"طلب الشراء للتعادل",money(t.flat));
      const targets=el("details","gm-check");
      targets.append(el("summary",null,"أسعار الخروج لسيناريوهات الربح"));
      metric(targets,"لصافي ربح 50٪",money(t.half));
      metric(targets,"لصافي ربح 100٪",money(t.double));
      targets.append(el("p","gr-muted","أسعار افتراضية للعقد قبل الانتهاء، مقربة لأعلى إلى سنت. تحقق من خطوة التسعير لدى وسيطك."));
      result.append(targets,el("p","gr-muted","نفترض الشراء بسعر العرض والبيع بسعر الطلب مع التكاليف لكل جهة. قد تفقد تكلفة الدخول كاملة. التنفيذ غير مضمون."));
    };
    const specs=[["طلب الشراء · Bid","2.35"],["عرض البيع · Ask","2.50"],["ميزانيتي بالدولار","300"],
      ["عمولة العقد لكل جهة ($)","0.65"],["انزلاق للسهم لكل جهة ($)","0.02"]];
    for(const [title,hint] of specs){
      const label=el("label",null,title),input=el("input");input.dir="ltr";input.inputMode="decimal";
      input.autocomplete="off"; input.maxLength=11;input.placeholder=hint;input.oninput=update;
      if(inputs.length===2)input.value="300";
      inputs.push(input);label.append(input);fields.append(label);
    }
    for(const [value,label] of [["CALL","كول ↑"],["PUT","بوت ↓"]]){
      const button=el("button",null,label);button.dataset.side=value;
      button.setAttribute("aria-pressed",String(value===selected));
      button.onclick=()=>{selected=value;for(const item of side.children)item.setAttribute("aria-pressed",String(item===button));update();};
      side.append(button);
    }
    for(const title of ["تغيّر الأصل %","حجم العقد","الفائدة المفتوحة"]){
      const label=el("label",null,title),input=el("input");input.type="number";input.step="any";input.dir="ltr";input.autocomplete="off";
      input.oninput=update;activity.push(input);label.append(input);stats.append(label);
    }
    const reset=el("button","gr-chip","مسح اللقطة");
    reset.onclick=()=>{[...inputs,...activity].forEach(x=>x.value="");inputs[2].value="300";update();};
    box.append(fields,result,reset,extra);update();return box;
  }

  function scanDesk() {
    const box = section("مطابقة نتائج الفحص مع الأخبار");
    box.append(el("p","gr-muted","الصق في كل سطر رمز السهم الأمريكي والسعر بالدولار والحجم النسبي. الفرز تحت 20 دولارًا وحجم ضعفين فأكثر. البيانات مدخلة يدويًا ولا تُرسل للخادم."));
    const input=el("textarea","gm-input"); input.dir="ltr"; input.maxLength=12000; input.rows=3;
    input.placeholder="Symbol   Price   RVOL"; input.setAttribute("aria-label","الرمز والسعر والحجم النسبي");
    input.value=state.scanText || "";
    const result=el("div","gm-result"); result.setAttribute("aria-live","polite");
    const clear=el("button","gr-chip","مسح");
    const update=()=>{
      state.scanText=input.value; result.replaceChildren();
      if (!input.value.trim()) return;
      const data=matchScan(input.value,state.events,Date.now());
      result.append(el("p","gr-muted", "مطابق "+data.rows.length+" · خارج الشروط "+data.excluded+" · غير صالح أو مكرر "+data.invalid));
      result.append(el("p","gr-muted","أحداث آخر ٧ أيام أولًا ثم الحجم النسبي. مخاطر التمويل في النهاية. التغطية جزئية ولا نتحقق من السوق أو وقت السعر."));
      for (const r of data.rows) {
        const btn=el("button","gm-hit"); btn.dataset.risk=String(r.risk);
        const label=el("b",null,r.symbol+"   $"+r.price+"   ×"+r.volume); label.dir="ltr";
        btn.append(label,el("span",null,r.event ? day(r.event.date)+" · "+r.event.info.label : "لا محفز مطابق في السجل المتاح"));
        if (r.risk) btn.append(el("strong",null,"⚠ راجع مخاطر التمويل أو التخفيف"));
        btn.onclick=()=>openSymbol(r.symbol); result.append(btn);
      }
    };
    input.oninput=update; clear.onclick=()=>{input.value="";update();input.focus();};
    box.append(input,clear,result); update(); return box;
  }

  function renderRadar(list, note) {
    const { catalysts, agenda } = state.data;
    const card = agendaCard(agenda);
    if (card) $("gr-extra").append(card);
    const screener = compactState("أسهم دون 20 دولارًا", "افتح الفاحص الخارجي وتأكد من السعر دون 20 دولارًا والحجم النسبي فوق ضعفين. قائمة المحفزات أدناه غير مفلترة سعريًا.");
    screener.append(externalLink("فاحص Finviz · فلتر السعر والحجم", "https://finviz.com/screener.ashx?v=111&f=sh_price_u20,sh_relvol_o2"));
    list.append(screener,scanDesk());
    const entries = (catalysts && Array.isArray(catalysts.watchlist) ? catalysts.watchlist : []).filter((e) => e && SYMBOL_RE.test(String(e.symbol)));
    const evs = bySymbol(state.events);
    note.textContent = "";
    list.append(el("h2","gm-sub","جميع المحفزات · دون فلتر سعري"));
    for (const e of entries.slice(0, 40)) {
      const top = headline(evs.get(e.symbol) || []);
      const tags = [{ text: `أولوية ${n(Math.round(e.catalyst_score || 0))}/100`, kind: "admin" },
        ...(e.risk_flags || []).slice(0, 2).map((r) => ({ text: "⚠ " + r, kind: "risk" })), top ? kindTag(top) : null].filter(Boolean);
      list.append(rowEl({ symbol: e.symbol, name: nameOf(e.symbol, top), why: top ? eventText(top) : "حدث رسمي", time: top ? day(top.date) : "",
        tags, quiet: !top || top.info.group === "admin" }));
    }
    if (!entries.length) list.append(el("p", "gr-empty", catalysts ? "لا أحداث رسمية في آخر 30 يومًا." : "تعذّر تحميل قائمة الأحداث الرسمية."));
  }
  function agendaCard(agenda) {
    const groups = agendaGroups(agenda);
    if (!agenda) return null;
    const card = el("section", "gr-card gr-note-more gr-agenda");
    card.append(el("h2", null, "أجندة الأسبوع"));
    if (!groups.length) card.append(el("p", null, "لا مواعيد معلنة من مصادرنا للأيام السبعة القادمة."));
    for (const g of groups) {
      card.append(el("h3", null, day(g.date) || g.date));
      const ul = el("ul", "gr-d-list");
      for (const it of g.items) {
        const li = el("li", null, it.text + " ");
        li.append(el("span", "gr-muted", `(${it.basis})`));
        if (it.url) { const a = el("a", null, " المصدر ↗"); a.href = it.url; a.target = "_blank"; a.rel = "noopener"; li.append(a); }
        ul.append(li);
      }
      card.append(ul);
    }
    card.append(el("p", "gr-muted", agenda.policy_ar || "مواعيد من مصادرها فقط؛ الموعد لا يعني اتجاهًا للسعر."));
    return card;
  }
  function renderWatchView(list, note) {
    const saved = watchList();
    note.textContent = "قائمتك محفوظة في هذا المتصفح فقط. أضف رمزًا بزر «متابعة» في صفحة السهم.";
    const evs = bySymbol(state.events);
    for (const s of saved) {
      const top = headline(evs.get(s) || []);
      list.append(rowEl({ symbol: s, name: nameOf(s, top), why: top ? eventText(top) : "لا حدث رسمي حديث في مصادرنا", quiet: !top,
        time: top ? day(top.date) : "", tags: top ? [kindTag(top)] : [] }));
    }
    if (!saved.length) list.append(el("p", "gr-empty", "لا رموز بعد."));
  }
  function stateCard() {
    const card = section("حالة المنصة");
    card.classList.add("gr-platform");
    card.append(el("p", "gr-muted", "ثلاثة أسئلة منفصلة، بلا نسبة «ثقة» مجمّعة: هل يعمل التشغيل؟ هل البيانات موجودة وحديثة؟ هل للإشارات أفضلية مقاسة؟"));
    for (const b of platformState(state.data.scorecards, state.data.sources, Date.now())) {
      const box = el("div", "gr-state"); box.dataset.state = b.state;
      const h = el("h3"); h.append(el("span", "gr-state-mark", b.mark), doc.createTextNode(" " + b.title));
      box.append(h, el("p", null, b.line));
      if (b.details.length) {
        const d = el("details", "gr-more"); d.append(el("summary", null, "التفاصيل"));
        const ul = el("ul", "gr-d-list");
        for (const it of b.details) {
          if (typeof it === "string") { ul.append(el("li", null, it)); continue; }
          const li = el("li"); li.dataset.state = it.state;
          li.append(el("span", "gr-state-mark", it.mark), doc.createTextNode(" " + it.text));
          ul.append(li);
        }
        d.append(ul); box.append(d);
      }
      card.append(box);
    }
    return card;
  }
  function renderMore(list, extra) {
    list.hidden = true;
    extra.append(stateCard());
    const theme = section("المظهر");
    const box = el("div", "gr-theme"); box.setAttribute("role", "group"); box.setAttribute("aria-label", "المظهر");
    for (const [v, t] of [["auto", "تلقائي (حسب الجهاز)"], ["dark", "داكن"], ["light", "فاتح"]]) {
      const b = el("button", null, t); b.type = "button"; b.setAttribute("aria-pressed", String(themeChoice() === v));
      b.addEventListener("click", () => { applyTheme(v); renderTab(); });
      box.append(b);
    }
    theme.append(box); extra.append(theme);
    extra.append(positionCard());
    const app = section("التطبيق");
    if (installPrompt) {
      const b = el("button", "gr-chip", "ثبّت غازي ماستر على هذا الجهاز"); b.type = "button";
      b.addEventListener("click", async () => { installPrompt.prompt(); await installPrompt.userChoice.catch(() => null); installPrompt = null; renderTab(); });
      app.append(b);
    } else app.append(el("p", null, "للتثبيت على الجوال: من قائمة المتصفح اختر «إضافة إلى الشاشة الرئيسية». يعمل الموقع دون اتصال بآخر بيانات محفوظة، دون أسعار."));
    extra.append(app);
    const links = section("صفحات أخرى");
    const ul = el("ul", "gr-links");
    for (const [href, t] of [["./classic.html?panel=trust", "مركز البيانات: المصادر والحقوق والتشغيل"], ["./catalyst-desk.html", "المحفزات الرسمية بالتفصيل"],
      ["./trading-readiness.html", "النتائج والموثوقية"], ["./classic.html", "الواجهة السابقة والأدوات المتقدمة"]]) {
      const li = el("li"); const a = el("a", null, t); a.href = href; li.append(a); ul.append(li);
    }
    links.append(ul); extra.append(links);
    const gl = section("مصطلحات");
    const dl = el("dl", "gr-glossary");
    for (const [term, text] of GLOSSARY) dl.append(el("dt", null, term), el("dd", null, text));
    gl.append(dl); extra.append(gl);
  }
  // ORACLE status: delivery statuses and counts only (Alpaca values are the owner's and never published).
  const ORACLE_WORD = { DELIVERED: "سُلّم", PARTIAL: "سُلّم جزئيًا", UNCONFIRMED: "غير مؤكد", MISSED: "فات موعده",
    SENDING: "قيد الإرسال", NO_PRIVATE_DATA: "لا بيانات خاصة", SEND_FAILED: "فشل الإرسال", OK: "يعمل",
    NOT_CONFIGURED: "غير مُفعّل" };
  function oracleCard(o) {
    const card = section("تقارير التنبيهات الخاصة");
    if (o?.generated_at) card.append(el("p","gr-muted","آخر تقرير " + (ago(o.generated_at,Date.now()) || "غير مؤرخ")));
    if (!o) { card.append(el("p", "gr-muted", "لم يُنشر ملف الحالة بعد.")); return card; }
    const ul = el("ul", "gr-glossary");
    const d = o.day || {};
    const slot = (name, label) => {
      const r = (d.reports || {})[name] || (d.session || {})[name];
      ul.append(el("li", null, `${label}: ${r ? (ORACLE_WORD[r.status] || r.status) + (r.late ? " — متأخر" : "") : "لا سجل"}`));
    };
    ul.append(el("li", null, `اليوم: ${day(d.date) || "—"}`));
    slot("EARLY", "التقرير المبكر 08:30 نيويورك"); slot("FINAL", "التقرير النهائي 09:00");
    slot("OPENING", "تحديث الافتتاح"); slot("LASTHOUR", "الساعة الأخيرة"); slot("POSTCLOSE", "محاسبة الإغلاق");
    const sc = d.scorecard;
    if (sc) ul.append(el("li", null, `المحاسبة: ${n(sc.maps)} خريطة، تجاوز محفز ${n(sc.triggered)}، T1 ${n(sc.t1)}، إبطال ${n(sc.invalidated)}، ` +
      `اتجاه المراقبة صحيح ${n(sc.watch_direction_right)} من ${n(sc.watch_calls)} (يوم واحد، ليس احتمالًا).`));
    const oh = o.options_hunter || {};
    ul.append(el("li", null, `صياد العقود: ${n(oh.material_alerts || 0)} تنبيهًا جوهريًا ${oh.day ? "في " + day(oh.day) : ""}`));
    const sm = o.smallcaps || {};
    if (sm.day) ul.append(el("li", null, `الأسهم الصغيرة ${day(sm.day)}: ${n(sm.detections || 0)} رصدًا، إيجابي بعد 30 دقيقة ${n(sm.positive_after_30m || 0)}`));
    const sec = o.sec_registry || {};
    ul.append(el("li", null, `سجل SEC: ${ORACLE_WORD[sec.status] || sec.status || "—"}${sec.rows ? " — " + n(sec.rows) + " ورقة" : ""}`));
    card.append(ul);
    const feeds = el("details", "gr-note-more");
    feeds.append(el("summary", null, "مصادر البيانات وتأخيرها"));
    const fl = el("dl", "gr-glossary");
    for (const f of o.feeds || []) fl.append(el("dt", null, f.name), el("dd", null, `${f.use} — التأخير: ${f.delay} — التغطية: ${f.coverage}`));
    feeds.append(fl);
    card.append(feeds, el("p", "gr-muted", o.note_ar || ""));
    return card;
  }
  function renderTab() {
    const list = $("gr-list"), tools = $("gr-list-tools"), note = $("gr-list-note"), extra = $("gr-extra");
    $("gr-list-title").textContent = TAB_TITLES[state.tab];
    for (const b of doc.querySelectorAll("[data-gr-tab]")) b.setAttribute("aria-selected", String(b.dataset.grTab === state.tab));
    $("gr-main").setAttribute("aria-labelledby", MARKET_TABS.includes(state.tab) ? "gr-tab-" + state.tab : "gr-list-title");
    list.replaceChildren(); tools.replaceChildren(); extra.replaceChildren(); note.textContent = "";
    for (const x of doc.querySelectorAll(".gr-note-more")) x.remove();
    tools.className = "gr-list-tools";
    list.hidden = false;
    if (state.tab === "more") return renderMore(list, extra);
    if (!state.loaded && !["options", "watch"].includes(state.tab)) { list.append(el("p", "gr-empty", "جارٍ تحميل البيانات المنشورة…")); return; }
    const { catalysts, directory, macro, options } = state.data;
    let rows = [];
    if (["health", "ai", "alerts"].includes(state.tab)) {
      list.hidden = true;
      if (state.tab === "health") {
        const feed = compactState("تغذية الأسعار", coverageText());
        feed.querySelector("p").id = "gm-health-line";
        extra.append(feed, stateCard());
      } else if (state.tab === "ai") {
        const signal = platformState(state.data.scorecards, state.data.sources, Date.now())[2];
        extra.append(compactState("تقييم النماذج خارج العينة", signal.line, signal.details),
          compactState("حدود القياس", "لا تُعرض احتمالات اتجاه دون معايرة موثقة. نتائج المحاكاة لا تثبت الربحية الفعلية."));
      } else extra.append(oracleCard(state.data.oracle), compactState("الاستلام", "قبول خادم الرسائل لا يثبت وصول التنبيه إلى جهازك."));
      return;
    }
    if (state.tab === "radar") { renderRadar(list, note); return autoSelect(); }
    if (state.tab === "watch") { renderWatchView(list, note); return autoSelect(); }
    if (state.tab === "indices") {
      rows = indexRows(macro);
      note.textContent = "الصناديق تتتبع المؤشرات. الأرقام أدناه مراكز آجلة تاريخية ولا تحدد اتجاه اليوم.";
      for (const cash of ["SPX", "NDX"]) {
        const url = root.GhaziTV?.resolve(cash)?.cash_url;
        if (url) note.append(" · ", externalLink(cash + " النقدي", url));
      }
      const vix = el("p", "gr-muted"); vix.textContent = "VIX النقدي غير متاح في الأدوات المجانية · ";
      const a = el("a", null, "افتحه على TradingView ↗"); a.href = "https://www.tradingview.com/symbols/CBOE-VIX/"; a.target = "_blank"; a.rel = "noopener";
      vix.append(a); extra.append(vix);
      extra.append(oracleCard(state.data.oracle));
      const liq = liquidityCard(); if (liq) extra.append(liq);
    } else if (state.tab === "leaders") {
      const sectors = directory && directory.sectors ? Object.keys(directory.sectors) : [];
      const sectorAr = new Map(((directory && directory.symbols) || []).map((r) => [r.sector, r.sector_ar]));
      tools.append(select([["core", "أبرز القياديات"], ...sectors.map((s) => [s, sectorAr.get(s) || s])], state.sector, "القطاع",
        (v) => { state.sector = v; renderTab(); }));
      tools.append(select([["latest", "الأحدث حدثًا"], ["symbol", "حسب الرمز"]], state.sort, "الترتيب", (v) => { state.sort = v; renderTab(); }));
      rows = leaderRows(directory, state.events, state.sector, state.sort, catalysts);
      const c = companyCounts(directory);
      note.textContent = (directory
        ? `من قائمة أعضاء S&P 500 الحالية: ${n(c.companies)} شركة و${n(c.securities)} ورقة مالية (بعض الشركات لها أكثر من فئة أسهم)، تحديث ${day(directory.source && directory.source.data_commit_date) || "—"}.`
        : "قائمة مختصرة؛ دليل أعضاء S&P 500 لم يُنشر بعد.") +
        " " + disclosures(catalysts);
      extra.append(lazyEmbed("خريطة قطاعات S&P 500 (TradingView)", "stock-heatmap", { dataSource: "SPX500", grouping: "sector",
        blockSize: "market_cap_basic", blockColor: "change", locale: "ar_AE", colorTheme: currentTheme(), hasTopBar: false,
        isZoomEnabled: true, hasSymbolTooltip: true, isTransparent: false, width: "100%", height: 420 },
      "عرض من TradingView في متصفحك؛ لا يدخل في أي حساب لدينا."));
    } else if (state.tab === "small") {
      tools.append(select([["catalysts", "أحداث رسمية حديثة"], ["flags", "تنبيهات إدراج ناسداك"]], state.smallView, "العرض",
        (v) => { state.smallView = v; renderTab(); }));
      const screenUrl = "https://www.tradingview.com/screener/";
      list.append(el("p", "gr-muted", "لفحص الأسهم الأمريكية تحت 20 دولارًا، اضبط السعر يدويًا على أقل من 20 ورتّب حسب الحجم النسبي. تحقق من وقت البيانات والإفصاحات."));
      if (root.GhaziTV) list.append(lazyEmbed("فاحص الأسهم الأمريكية · TradingView", "screener",
        { ...root.GhaziTV.config("screener"), market: "us", isTransparent: false, colorTheme: currentTheme() },
        "الفلاتر داخل الأداة مستقلة عن قوائم الأحداث وتنبيهات البوت.", screenUrl));
      list.append(externalLink("فتح الفاحص الكامل", screenUrl));
      if (state.smallView === "flags") {
        if (!state.nasdaq) { list.append(el("p", "gr-empty", "جارٍ تحميل ملف ناسداك…")); ensureNasdaq().then(() => state.tab === "small" && renderTab()); return; }
        rows = flagRows(state.data.nasdaq);
        const nl = state.data.nasdaq;
        const fs = flagSummary(nl);
        const parts = Object.entries(fs.by_status).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${n(v)} «${STATUS_AR[k] || k}» (${k})`).join("، ");
        note.textContent = nl
          ? `من ملف «Nasdaq Listed» في NasdaqTrader (أُنشئ ${day(nl.file_created_at) || "—"}): ${n(fs.all)} ورقة عليها رمز حالة مالية؛ ` +
            `المعروض ${n(rows.length)} سهمًا: ${parts}. والباقي ${n(fs.other)} ورقة ليست أسهمًا (حقوق اكتتاب أو وحدات أو ضمانات) لا تُعرض هنا. ` +
            "التنبيه خطر وليس محفزًا، وليس قرار شطب."
          : "تعذّر تحميل ملف ناسداك.";
        const meanings = el("details", "gr-card gr-note-more");
        meanings.append(el("summary", null, "ماذا تعني الرموز؟"));
        const dl = el("dl", "gr-glossary");
        for (const [k, v] of Object.entries(STATUS_MEANING_AR)) dl.append(el("dt", null, `${k} · ${STATUS_AR[k]}`), el("dd", null, v));
        dl.append(el("dt", null, "H وG وJ وK"), el("dd", null, "تجمع أكثر من حالة من الحالات أعلاه، كما يصفها ملف ناسداك."));
        meanings.append(dl, el("p", null, "المصدر: الحقل Financial Status في ملف Nasdaq Listed، بتاريخ إنشاء الملف أعلاه. لا نعرف من الملف تاريخ بدء الحالة."));
        note.after(meanings);   // above the rows, not after 300 of them
      } else {
        rows = smallRows(catalysts, directory, state.events);
        if (state.nasdaq) for (const r of rows) {
          const m = state.nasdaq.get(r.symbol);
          if (m && m.tier) r.tags.push({ text: m.tier, kind: "admin" });
          if (m && m.status) r.tags.unshift({ text: "⚠ تنبيه إدراج", kind: "risk" });
        } else ensureNasdaq().then(() => state.tab === "small" && state.smallView === "catalysts" && renderTab());
        note.textContent = (directory ? "شركات خارج S&P 500" : "شركات خارج قائمة الشركات الكبرى المعروفة") +
          " لديها حدث رسمي حديث. نسميها «أسهم ذات محفزات» لأن قيمتها السوقية غير موثقة (تحتاج سعرًا من مصدر يسمح بالنشر)، وليس كل حدث إيجابيًا.";
        if (!rows.length) list.append(el("p", "gr-empty", catalysts ? "لا شركات بأحداث رسمية في آخر 30 يومًا." : "تعذّر تحميل قائمة الأحداث الرسمية."));
      }
    } else if (state.tab === "options") {
      list.hidden = true;
      if (!state.ticketDesk) state.ticketDesk=optionsDesk();
      extra.append(state.ticketDesk);
      const reason = options && options.reason_ar ? options.reason_ar : null;
      extra.append(compactState("سلاسل الخيارات غير معروضة حاليًا",
        "لا يوجد ترخيص نشر عام متحقق للسلسلة أو غاما. الفحص الخاص للبوت منفصل وقد يستخدم أسعارًا إرشادية.",
        [...OPTION_DATA_KINDS.map(([k, v]) => `${k}: ${v}`), ...(reason ? [reason] : []),
          "يعتمد أمر /options الخاص على توفر المصدر وصلاحية الوصول إليه.",
          "التفاصيل الكاملة في مركز البيانات."]));
      const chains = section("عقود الصناديق لدى TradingView");
      chains.append(el("p", "gr-muted", "اختر صندوقًا لمراجعة الكول والبوت خارجيًا. هذه ليست عقود SPX أو NDX. راجع وقت التحديث، فالعرض والطلب لا يثبتان تنفيذ صفقة."));
      for (const ticker of ["SPY", "QQQ"]) {
        const row = el("p");
        row.append(externalLink("سلسلة " + ticker, "https://www.tradingview.com/symbols/" + (ticker === "SPY" ? "AMEX-SPY" : "NASDAQ-QQQ") + "/options-chain/"));
        chains.append(row);
      }
      const activity = section("النشاط غير المعتاد");
      activity.append(el("p", "gr-muted", "قارن حجم العقد بالفائدة المفتوحة وتحقق من الفارق وحركة الأصل ووقت البيانات. ارتفاع النسبة وحده لا يحدد اتجاه الصفقة."),
        externalLink("مراجعة النشاط على Barchart", "https://www.barchart.com/options/unusual-activity"));
      extra.append(activity, chains, calculatorCard());
    } else if (state.tab === "news") {
      // Chips where they fit on one line; one dropdown on narrow screens.
      if (root.matchMedia("(min-width: 600px)").matches) {
        for (const [v, t] of FILTERS) {
          const b = el("button", "gr-chip", t); b.type = "button"; b.setAttribute("aria-pressed", String(v === state.newsFilter));
          b.addEventListener("click", () => { state.newsFilter = v; renderTab(); });
          tools.append(b);
        }
        tools.classList.add("gr-chips");
      } else tools.append(select(FILTERS, state.newsFilter, "نوع الخبر", (v) => { state.newsFilter = v; renderTab(); }));
      const src = catalysts && catalysts.sources ? catalysts.sources : {};
      if (state.newsFilter === "general") {
        const general = generalRows(state.data.fr);
        note.textContent = "إشعارات من Federal Register (الجريدة الرسمية الأمريكية) لم نربطها بسهم: الشركة خاصة أو مشروع مشترك أو مدرجة خارج أمريكا أو لم نراجع ملكيتها. لا نربط بتشابه الأسماء.";
        for (const g of general.slice(0, 80)) {
          const row = el("div", "gr-row"); row.setAttribute("role", "listitem");
          const box = el("div", "gr-row-open");
          box.append(el("span", "gr-row-id", g.agency), el("span", "gr-time", day(g.date) || ""), el("span", "gr-why", g.title));
          const meta = el("span", "gr-meta"); const tag = el("span", "gr-tag", g.label); tag.dataset.kind = "admin"; meta.append(tag);
          if (g.why) meta.append(el("span", null, g.why));
          box.append(meta); row.append(box);
          const a = el("a", "gr-row-link", "Federal Register ↗"); a.href = g.url; a.target = "_blank"; a.rel = "noopener"; row.append(a);
          list.append(row);
        }
        if (!general.length) list.append(el("p", "gr-empty", state.data.fr ? "لا إشعارات عامة في آخر 30 يومًا." : "ملف Federal Register لم يُنشر بعد."));
        return autoSelect();
      }
      const shown = filterEvents(state.events, state.newsFilter);
      note.textContent = `أحداث رسمية مرتبطة برموز: FDA${src.clinicaltrials ? " وClinicalTrials" : ""}${src.federal_register ? " وFederal Register" : ""}. ` +
        "تحديث السجل الإداري لا يعني نتيجة. " + disclosures(catalysts) +
        (catalysts ? ` آخر تحديث ${ago(catalysts.generated_at, Date.now())}.` : "");
      if (shown.length) {
        const members = directoryMap(directory);
        const dist = newsDistribution(shown, (s) => (members.get(s) || {}).sector_ar, Date.now());
        const fmt = (pairs) => pairs.slice(0, 5).map(([k, v]) => `${k} ${n(v)}`).join(" · ");
        const d = el("details", "gr-more gr-dist");
        d.append(el("summary", null, `توزيع ${n(dist.total)} خبرًا حسب المصدر: ${fmt(dist.source)}`));
        const ul = el("ul");
        ul.append(el("li", null, "النوع: " + fmt(dist.group)), el("li", null, "العمر: " + fmt(dist.age)),
          el("li", null, "القطاع: " + fmt(dist.sector)));
        d.append(ul); extra.append(d);
      }
      extra.append(lazyEmbed("التقويم الاقتصادي الأمريكي (TradingView)", "events", { colorTheme: currentTheme(), isTransparent: false,
        width: "100%", height: 420, locale: "ar_AE", importanceFilter: "0,1", countryFilter: "us" },
      "مواعيد البيانات الاقتصادية من TradingView في متصفحك؛ لا تدخل في أي حساب لدينا."));
      for (const e of shown.slice(0, 120)) {
        list.append(rowEl({ symbol: e.symbol, name: e.issuer || "", why: eventText(e), quiet: e.info.group === "admin",
          time: day(e.date), tags: [kindTag(e)], times: timesLine(e) },
        { url: e.source_url, text: e.source || "المصدر" }));
      }
      if (!shown.length) list.append(el("p", "gr-empty", catalysts ? "لا أحداث في هذا التصنيف خلال آخر 30 يومًا." : "تعذّر تحميل الأحداث الرسمية."));
      if (shown.length > 120) extra.append(el("p", "gr-muted", `يُعرض أحدث 120 من ${n(shown.length)} حدثًا.`));
      return autoSelect();
    }
    for (const r of rows) list.append(rowEl(r));
    if (!rows.length && !list.hidden && !list.children.length) list.append(el("p", "gr-empty", "لا عناصر لعرضها."));
    autoSelect();
  }
  // Wide screens always show a chart: the first row, only while nothing is
  // selected (a symbol from a link, the search or a click is never replaced).
  function autoSelect() {
    if (!wide() || state.symbol) return;
    const first = doc.querySelector("#gr-list [data-gr-symbol]");
    openSymbol(first ? first.dataset.grSymbol : "SPY", { push: false });
  }
  // The tab a linked symbol belongs to.
  function tabFor(symbol) {
    if (INDEX_ROWS.some((r) => r.symbol === symbol)) return "indices";
    const members = directoryMap(state.data.directory);
    if (members.has(symbol) || CORE_LEADERS.includes(symbol) || largeOutside(state.data.catalysts, members).has(symbol)) return "leaders";
    if (smallRows(state.data.catalysts, state.data.directory, state.events).some((r) => r.symbol === symbol)) return "small";
    if (state.events.some((e) => e.symbol === symbol)) return "news";
    return "leaders";
  }

  function calculatorCard() {
    const card = el("section", "gr-card");
    card.append(el("h2", null, "حاسبة العقد عند الانتهاء"),
      el("p", null, "شراء عقد قياسي من 100 سهم حتى الانتهاء. أدخل تكاليف الفتح بالدولار لكل عقد. الحقل الفارغ يعني صفرًا. لا يشمل رسوم الممارسة أو الإغلاق."));
    const form = el("form", "gr-form");
    const field = (label, input) => { const l = el("label", null, label); l.append(input); form.append(l); return input; };
    // short option text: a half-width select on a 360px phone cannot hold «CALL (حق الشراء)»
    const type = field("الحق المشتَرى", select([["CALL", "CALL شراء"], ["PUT", "PUT بيع"]], "CALL", "نوع العقد", () => calc()));
    const num = (ph) => { const i = el("input"); i.type = "number"; i.step = "any"; i.min = "0"; i.inputMode = "decimal"; i.placeholder = ph; i.dir = "ltr"; return i; };
    const strike = field("سعر التنفيذ", num("مثال 200")), premium = field("سعر العقد للسهم", num("مثال 3.5"));
    const contracts = field("عدد العقود", num("1")), spot = field("سعر السهم الآن (اختياري)", num("مثال 195"));
    const fee = field("عمولة الفتح للعقد", num("0")), slip = field("انزلاق الفتح للعقد", num("0"));
    contracts.step = "1"; contracts.min = "1";
    const out = el("p", "gr-result", "النتيجة تظهر هنا."); out.setAttribute("role", "status");
    function calc() {
      const r = optionMath({ type: type.value, strike: strike.value, premium: premium.value, contracts: contracts.value, spot: spot.value, fee: fee.value, slip: slip.value });
      if (!r) { out.textContent = "تحقق من السعرين والتكاليف وعدد العقود الصحيح."; return; }
      if (r.breakeven < 0) { out.textContent = "لا يمكن التعادل عند سعر غير سالب بهذه التكلفة."; return; }
      out.textContent = `نقطة التعادل عند الانتهاء: ${n(r.breakeven)} · أقصى خسارة: ${n(r.max_loss)} دولار` +
        (r.move_pct != null ? ` · يحتاج السهم حركة ${r.move_pct >= 0 ? "▲" : "▼"} ${signed(r.move_pct, n(Math.abs(r.move_pct)) + "%")} حتى التعادل` : "");
    }
    for (const i of [strike, premium, contracts, spot, fee, slip]) i.addEventListener("input", calc);
    form.addEventListener("submit", (e) => { e.preventDefault(); calc(); });
    card.append(form, out);
    return card;
  }

  function positionCard() {
    const card = el("section", "gr-card");
    card.append(el("h2", null, "حجم المركز من مخاطرتك"),
      el("p", null, "أدخل التكلفة بالدولار لسهم واحد في كل جهة. تُحسب عند الدخول والخروج، والفراغ يعني صفرًا. " +
        "الفجوات السعرية والانزلاق والعمولات قد تجعل الخسارة الفعلية أكبر. ليست توصية بالشراء أو البيع."));
    const form = el("form", "gr-form");
    const field = (label, ph) => { const l = el("label", null, label); const i = el("input"); i.type = "number"; i.step = "any"; i.min = "0";
      i.inputMode = "decimal"; i.placeholder = ph; i.dir = "ltr"; l.append(i); form.append(l); return i; };
    const capital = field("رأس المال (دولار)", "مثال 10000"), risk = field("أقصى مخاطرة من رأس المال (%)", "مثال 1");
    const entry = field("سعر الدخول", "مثال 50"), stop = field("سعر الوقف", "مثال 47.5"), target = field("الهدف (اختياري)", "مثال 56");
    const fee = field("عمولة السهم لكل جهة", "0"), slip = field("انزلاق السهم لكل جهة", "0");
    const out = el("p", "gr-result", "النتيجة تظهر هنا."); out.setAttribute("role", "status");
    function calc() {
      const r = positionMath({ capital: capital.value, risk_pct: risk.value, entry: entry.value, stop: stop.value, target: target.value, fee: fee.value, slip: slip.value });
      if (!r) { out.textContent = "أدخل رأس المال والنسبة (حتى 100%) وسعري الدخول والوقف، على أن يختلف الوقف عن الدخول."; return; }
      if (!r.shares) { out.textContent = "لا يتسع رأس المال أو المخاطرة المسموحة لسهم واحد بهذه الأرقام."; return; }
      const side = r.side === "LONG" ? "شراء (الوقف تحت الدخول)" : "بيع على المكشوف (الوقف فوق الدخول)";
      let text = `${side} · عدد الأسهم: ${n(r.shares)} · قيمة المركز: ${n(r.position_value)} دولار · الخسارة عند الوقف: ${n(r.max_loss)} دولار ` +
        `(الوقف يبعد ${n(r.stop_pct)}%)`;
      if (r.capped_by_cash) text += " · العدد محدود برأس المال لا بالمخاطرة";
      if (r.target_invalid) text += " · الهدف في الجهة الخطأ من سعر الدخول";
      else if (r.r_multiple != null) text += ` · عند الهدف: ${n(r.gain_at_target)} دولار، أي ${n(r.r_multiple)} ضعف المخاطرة`;
      out.textContent = text;
    }
    for (const i of [capital, risk, entry, stop, target, fee, slip]) i.addEventListener("input", calc);
    form.addEventListener("submit", (e) => { e.preventDefault(); calc(); });
    card.append(form, out);
    return card;
  }

  // ----- detail -----
  function tvLink(info, symbol) {
    if (info && info.cash_url && info.kind === "UNAVAILABLE") return info.cash_url;
    const tv = info && info.tv ? info.tv.replace(":", "-") : symbol;
    return "https://www.tradingview.com/symbols/" + encodeURIComponent(tv) + "/";
  }
  let chartTimer = null, chartObserver = null, chartGeneration = 0;
  function mountChart(symbol, interval) {
    const box = doc.querySelector("[data-gr-chart]");
    const slot = box.querySelector(".gr-chart-slot"), stateBox = box.querySelector(".gr-chart-state"), note = box.querySelector(".gr-chart-note");
    const generation = ++chartGeneration;
    clearTimeout(chartTimer); if (chartObserver) chartObserver.disconnect();
    const TV = root.GhaziTV;
    const info = TV ? TV.resolve(symbol) : null;
    const link = tvLink(info, symbol);
    box.dataset.symbol = symbol;
    const external = () => { const a = el("a", null, "افتح الشارت على TradingView ↗"); a.href = link; a.target = "_blank"; a.rel = "noopener"; return a; };
    const setState = (s, text, withRetry) => {
      box.dataset.state = s; stateBox.replaceChildren();
      if (text) stateBox.append(el("span", null, text + " "));
      if (withRetry) { const b = el("button", null, s === "ready" ? "تحديث الرسم" : "إعادة المحاولة"); b.type = "button"; b.addEventListener("click", () => mountChart(symbol, interval)); stateBox.append(b, doc.createTextNode(" ")); }
      if (s !== "loading") stateBox.append(external());
    };
    note.textContent = info ? info.note_ar + " نرصد تحميل إطار الشارت فقط؛ المتصفح لا يسمح بقراءة محتواه، فرسائل مثل «الرمز غير موجود» تأتي من TradingView." : "";
    slot.replaceChildren();
    if (!TV || !info) { setState("failed", "أداة الشارت لم تُحمّل."); return; }
    if (info.kind === "UNAVAILABLE") { setState("unavailable", info.note_ar); return; }
    const cfg = TV.config("advanced-chart", symbol, interval);
    if (cfg) {
      cfg.theme = currentTheme(); cfg.timezone = "Asia/Riyadh";
      if (state.average) cfg.studies = ["MASimple@tv-basicstudies"];
    }
    if (!cfg) { setState("failed", "تعذّر تجهيز الشارت لهذا الرمز."); return; }
    setState("loading", "جارٍ تحميل الشارت…");
    const holder = el("div", "tradingview-widget-container"); holder.style.height = "100%";
    const inner = el("div", "tradingview-widget-container__widget"); inner.style.height = "100%";
    const script = doc.createElement("script"); script.async = true; script.src = TV.widgetSrc("advanced-chart");
    script.textContent = JSON.stringify(cfg);
    script.onerror = () => {
      if (generation !== chartGeneration) return;
      clearTimeout(chartTimer);
      chartObserver?.disconnect();
      setState("failed", "تعذّر تحميل TradingView.", true);
    };
    holder.append(inner, script); slot.append(holder);
    // What can be observed from outside a cross-origin frame: that it was created and that it loaded.
    const watchFrame = (frame) => frame.addEventListener("load", () => {
      if (generation !== chartGeneration || !slot.contains(frame)) return;
      clearTimeout(chartTimer);
      setState("ready", "", true);
    }, { once: true });
    chartObserver = new MutationObserver(() => { const f = slot.querySelector("iframe"); if (f) { chartObserver.disconnect(); watchFrame(f); } });
    chartObserver.observe(slot, { childList: true, subtree: true });
    chartTimer = setTimeout(() => { if (box.dataset.state === "loading") setState("timeout", `لم يكتمل تحميل الشارت خلال ${CHART_TIMEOUT_MS / 1000} ثانية.`, true); }, CHART_TIMEOUT_MS);
  }
  function chartBar(symbol) {
    const bar = doc.querySelector("[data-gr-chart] .gr-chart-bar");
    bar.replaceChildren();
    const frames = [["5","5د"], ["15", "15د"], ["60", "ساعة"], ["240", "4س"], ["D", "يومي"], ["W", "أسبوعي"]];
    for (const [v, t] of frames) {
      const b = el("button", null, t); b.type = "button"; b.dataset.interval = v; b.setAttribute("aria-pressed", String(v === (state.frame || "15")));
      b.addEventListener("click", () => { for (const x of bar.querySelectorAll("[data-interval]")) x.setAttribute("aria-pressed", String(x === b)); mountChart(symbol, v); });
      bar.append(b);
    }
    const average = el("button", null, "متوسط متحرك");
    average.type = "button"; average.setAttribute("aria-pressed", String(!!state.average));
    average.addEventListener("click", () => {
      state.average = !state.average;
      average.setAttribute("aria-pressed", String(state.average));
      mountChart(symbol, bar.querySelector('[data-interval][aria-pressed="true"]').dataset.interval);
    });
    bar.append(average);
  }
  function section(title) { const s = el("section", "gr-card"); s.append(el("h3", null, title)); return s; }
  function renderDetailBody(symbol) {
    const body = $("gr-d-body"); body.replaceChildren();
    const { directory, macro, catalysts } = state.data;
    const member = directoryMap(directory).get(symbol);
    const index = INDEX_ROWS.find((r) => r.symbol === symbol);
    const mine = state.events.filter((e) => e.symbol === symbol);
    const top = headline(mine);
    const listed = state.nasdaq ? state.nasdaq.get(symbol) : null;
    // A name is shown only from a list that holds the symbol; never guessed.
    $("gr-d-name").textContent = (member && member.name) || (index && index.name) || (listed && listed.name) ||
      (top && top.issuer) || FALLBACK_NAMES[symbol] || "";

    const tv = root.GhaziTV;
    const info = tv?.resolve(symbol);
    if (info?.cash_url) body.append(externalLink("المؤشر النقدي " + symbol, info.cash_url));
    for (const study of displayStudies(tv, symbol, currentTheme())) {
      body.append(lazyEmbed("التحليل الفني · " + study.title, "technical-analysis", study.cfg,
        "قراءة خارجية قد تتأخر ولا تدخل في حساب إشارات البوت.", tvLink(info, symbol)));
    }

    // Why it is here
    const why = section("لماذا يظهر");
    const reasons = el("ul", "gr-d-list");
    if (index) reasons.append(el("li", null, index.name + "؛ يُعرض بدل المؤشر النقدي غير المتاح في الأدوات المجانية."));
    if (member) reasons.append(el("li", null, `عضو في S&P 500 · ${member.sector_ar}${member.sub_industry ? " · " + member.sub_industry : ""}`));
    else if (CORE_LEADERS.includes(symbol)) reasons.append(el("li", null, "ضمن قائمة القياديات المختصرة في الموقع."));
    if (listed) reasons.append(el("li", null, `مدرج في ناسداك · ${listed.tier || "فئة غير محددة"}${listed.security ? " · " + listed.security : ""}${listed.etf ? " · صندوق متداول" : ""} (ملف NasdaqTrader)`));
    if (listed && listed.status) {
      const li = el("li"); const tag = el("span", "gr-tag", "⚠ تنبيه إدراج"); tag.dataset.kind = "risk";
      li.append(tag, doc.createTextNode(" " + (STATUS_AR[listed.status] || listed.status) + " — حسب ملف ناسداك؛ خطر وليس محفزًا.")); reasons.append(li);
    }
    if (top) reasons.append(el("li", null, `${top.info.label}: ${eventText(top)} (${day(top.date)})`));
    if (!reasons.children.length) reasons.append(el("li", null, state.nasdaq
      ? "رمز من بحثك غير موجود في قوائمنا (S&P 500 وملف ناسداك)؛ قد يكون مدرجًا في بورصة أخرى. لم نتحقق من اسم الشركة أو بورصتها."
      : "رمز من بحثك؛ لم نتحقق بعد من اسم الشركة أو بورصتها."));
    why.append(reasons); body.append(why);
    if (!member && !index && !state.nasdaq) ensureNasdaq().then(() => state.symbol === symbol && state.nasdaq.size && renderDetailBody(symbol));

    // Index context: published CFTC positions
    if (index) {
      const c = macro && macro.cftc_index_futures && macro.cftc_index_futures[index.cftc];
      const s = section("مراكز العقود الآجلة (CFTC)");
      if (positionAge(c, Date.now()) !== null && c.categories) {
        const kv = el("div", "gr-positions");
        const labels = { asset_manager: "مديرو الأصول", leveraged_funds: "الصناديق ذات الرافعة", dealer: "الوسطاء" };
        for (const [k, label] of Object.entries(labels)) {
          const v = c.categories[k]; if (!v || !Number.isFinite(v.net)) continue;
          const d = el("div"), delta = v.weekly_change;
          d.append(el("span", null, label), el("bdi", null, v.net === 0 ? "محايد" :
            `${v.net > 0 ? "صافي شراء" : "صافي بيع"} ${compact(Math.abs(v.net))}`));
          if (Number.isFinite(delta)) d.append(el("small", "gr-muted", delta === 0 ? "دون تغير" :
            `${delta > 0 ? "زاد الصافي" : "انخفض الصافي"} بمقدار ${compact(Math.abs(delta))} عقد منذ التقرير السابق`));
          kv.append(d);
        }
        s.append(kv, el("p", "gr-muted", `${c.label_ar || c.market} · مراكز ${day(c.positions_as_of)} · مراكز تاريخية لا تدل على اتجاه الجلسة.`));
      } else s.append(el("p", null, "غير منشورة في آخر تقرير."));
      body.append(s);
    }

    // Quarterly SEC market-activity context (not prices or live flow).
    const midas = macro && macro.sec_midas;
    const md = midas && midas.data;
    const marketActivity = md && md.schema === "ghazi.sec_midas_context.v1" && md.live === false
      && md.scope === "HISTORICAL_EXCHANGE_AGGREGATES" && md.symbols && md.symbols[symbol];
    if (marketActivity && Number.isInteger(marketActivity.days) && marketActivity.days >= 20 &&
        /^\d{4}Q[1-4]$/.test(md.quarter) && Date.parse(md.last_observation) < Date.now()) {
      const s = section("نشاط التداول التاريخي (SEC MIDAS)");
      const kv = el("div", "gr-kv");
      const labels = { hidden_volume_pct: "حجم التنفيذ على أوامر غير معروضة",
        hidden_trade_pct: "عدد صفقات الأوامر غير المعروضة",
        odd_lot_trade_pct: "عدد صفقات الكميات الصغيرة",
        odd_lot_volume_pct: "حجم صفقات الكميات الصغيرة" };
      for (const [key, label] of Object.entries(labels)) {
        const m = marketActivity.metrics && marketActivity.metrics[key];
        if (!m || !Number.isInteger(m.days) || m.days < 20 || !Number.isFinite(m.value) || m.value < 0 || m.value > 100) continue;
        const cell = el("div");
        cell.append(el("b", null, m.value.toFixed(1) + "%"), doc.createTextNode(label + (m.days === marketActivity.days ? "" : " · " + n(m.days) + " يومًا")));
        kv.append(cell);
      }
      if (kv.children.length) {
        s.append(kv, el("p", "gr-muted", md.quarter + " · " + n(marketActivity.days) + " يومًا · حتى " + (day(md.last_observation) || md.last_observation) +
          (midas.status === "KEPT_HISTORICAL" ? " · آخر أرشيف متاح" : "") +
          " · نسب تاريخية مرجّحة لإجماليات البورصات المشمولة، لا تقيس دارك بول أو نية المؤسسات ولا تصلح إشارةً لحظية."));
        const link = el("a", null, "مصدر البيانات SEC ↗");
        link.href = "https://www.sec.gov/data-research/sec-markets-data/marketstructuredata-security";
        link.target = "_blank"; link.rel = "noopener noreferrer";
        s.append(link); body.append(s);
      }
    }

    // News and disclosures for this symbol
    const news = section("الأخبار والإفصاحات");
    if (mine.length) {
      const ul = el("ul", "gr-d-list");
      for (const e of mine.slice(0, 12)) {
        const li = el("li"); li.append(el("p", null, eventText(e)));
        const reading = readingLine(e);
        if (reading) li.append(el("p", "gr-muted", reading));
        const meta = el("span", "gr-meta"); const kt = kindTag(e); const tag = el("span", "gr-tag", kt.text); tag.dataset.kind = kt.kind;
        meta.append(tag, el("span", null, timesLine(e)));
        const url = safeUrl(e.source_url);
        if (url) { const a = el("a", null, (e.source || "المصدر") + " ↗"); a.href = url; a.target = "_blank"; a.rel = "noopener"; meta.append(a); }
        li.append(meta); ul.append(li);
      }
      news.append(ul);
    } else news.append(el("p", null, !state.loaded ? "جارٍ التحميل…" : catalysts
      ? "لا أحداث رسمية لهذا الرمز في تقريرنا خلال 30 يومًا." : "تعذّر تحميل الأحداث الرسمية."));
    if (!index) {
      const sec = el("p", "gr-muted");
      const a = el("a", null, "إفصاحات الشركة على SEC EDGAR ↗");
      a.href = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&owner=include&count=40&CIK=" +
        encodeURIComponent(member ? member.cik : symbol);
      a.target = "_blank"; a.rel = "noopener";
      sec.append(a, doc.createTextNode(" · " + disclosures(catalysts)));
      news.append(sec);
    }
    body.append(news);

    // Price analysis: one honest line, no empty level boxes
    const price = section("التحليل السعري");
    price.append(el("p", null, `غير متاح: ${GAP_AR} (شموع أسعار تسمح بحساب المستويات ونشرها). الشارت أعلاه عرض من TradingView ولا يدخل في أي حساب.`));
    body.append(price);

    // Keep each view mounted so changing tabs does not reset a chart.
    const chart = doc.querySelector("[data-gr-chart]");
    chart.hidden = false;
    const groups = [
      ["الرسم", [chart, ...body.querySelectorAll(".gr-embed")]],
      ["الأخبار", [news]],
      ["البيانات", [...body.children].filter(n => n !== news && !n.matches(".gr-embed"))]
    ];
    const switcher = el("div", "desk-switch");
    switcher.setAttribute("role", "group");
    switcher.setAttribute("aria-label", "تفاصيل الأصل");
    chart.parentNode.querySelector(".desk-switch")?.remove();
    chart.before(switcher);
    function select(i) {
      groups.forEach(([, nodes], j) => {
        switcher.children[j].setAttribute("aria-pressed", String(i === j));
        nodes.forEach(n => { n.hidden = i !== j; });
      });
    }
    groups.forEach(([label], i) => {
      const button = el("button", null, label);
      button.onclick = () => { state.detailView = i; select(i); };
      switcher.append(button);
    });
    select(state.detailView || 0);
  }
  let returnFocus = null, anchor = null;
  function openSymbol(symbol, opts = {}) {
    const s = String(symbol || "").trim().toUpperCase();
    if (!SYMBOL_RE.test(s)) return;
    state.detailView = 0;
    state.symbol = s;
    const from = doc.activeElement;
    if (from && from !== doc.body && !$("gr-detail").contains(from)) returnFocus = from;
    // Where the opening row sits on screen, so closing can put it back there even if content above it grew meanwhile.
    const row = doc.querySelector(`#gr-list [data-gr-symbol="${s}"]`);
    anchor = row && !$("gr-detail").classList.contains("is-open") ? { symbol: s, top: row.getBoundingClientRect().top } : anchor;
    const panel = $("gr-detail");
    $("gr-d-symbol").textContent = s;
    for (const r of doc.querySelectorAll("#gr-list .gr-row")) {
      if (r.dataset.grSymbol === s) r.setAttribute("aria-current", "true"); else r.removeAttribute("aria-current");
    }
    chartBar(s); mountChart(s, state.frame || "15"); renderDetailBody(s); syncWatchButton();
    panel.classList.add("is-open");
    if (!wide()) { doc.body.style.overflow = "hidden"; panel.scrollTop = 0; panel.focus({ preventScroll: true }); }
    if (opts.push !== false) {
      const url = new URL(root.location.href); url.searchParams.set("tab", state.tab); url.searchParams.set("s", s); url.searchParams.delete("chart");
      root.history.pushState({ s, tab: state.tab }, "", url);
    }
  }
  // Closing returns to the same place in the list: the page scroll is untouched and
  // focus goes back to the row or search box that opened the stock.
  function closeDetail() {
    $("gr-detail").classList.remove("is-open"); doc.body.style.overflow = "";
    const row = anchor && doc.querySelector(`#gr-list [data-gr-symbol="${anchor.symbol}"]`);
    if (row && !wide()) root.scrollBy(0, row.getBoundingClientRect().top - anchor.top);
    anchor = null;
    if (returnFocus && doc.contains(returnFocus)) returnFocus.focus({ preventScroll: true });
  }

  // ----- search -----
  let index = [];
  function wireSearch() {
    const input = $("gr-q"), box = $("gr-suggest");
    let items = [], active = -1;
    const close = () => { box.hidden = true; input.setAttribute("aria-expanded", "false"); active = -1; };
    const paint = () => {
      box.replaceChildren();
      items.forEach((it, i) => {
        const li = el("li"); li.id = "gr-sg-" + i; li.setAttribute("role", "option"); li.setAttribute("aria-selected", String(i === active));
        li.append(el("b", null, it.symbol), el("small", null, [it.name, it.sector].filter(Boolean).join(" · ")));
        li.addEventListener("mousedown", (e) => { e.preventDefault(); choose(it.symbol); });
        box.append(li);
      });
      box.hidden = !items.length; input.setAttribute("aria-expanded", String(!!items.length));
      if (active >= 0) input.setAttribute("aria-activedescendant", "gr-sg-" + active); else input.removeAttribute("aria-activedescendant");
    };
    const choose = (s) => { input.value = ""; close(); openSymbol(s); };
    const refresh = () => { items = suggest(index, input.value); active = -1; paint(); };
    // The Nasdaq directory joins the search on first use; suggestions refresh when it arrives.
    input.addEventListener("focus", () => { if (!state.nasdaq) ensureNasdaq().then(() => { if (doc.activeElement === input && input.value) refresh(); }); });
    input.addEventListener("input", refresh);
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" && items.length) { active = (active + 1) % items.length; paint(); e.preventDefault(); }
      else if (e.key === "ArrowUp" && items.length) { active = (active - 1 + items.length) % items.length; paint(); e.preventDefault(); }
      else if (e.key === "Escape") close();
    });
    input.addEventListener("blur", () => setTimeout(close, 120));
    $("gr-search").addEventListener("submit", (e) => {
      e.preventDefault();
      const pick = active >= 0 ? items[active] : suggest(index, input.value, 1)[0];
      const typed = String(input.value || "").trim().toUpperCase();
      // A suggestion picked with the arrows wins; otherwise a valid symbol outside every list
      // opens as typed (marked unverified) rather than the nearest name.
      if (active >= 0) choose(items[active].symbol);
      else if (SYMBOL_RE.test(typed) && (!pick || pick.symbol !== typed) && index.every((it) => it.symbol !== typed)) choose(typed);
      else if (pick) choose(pick.symbol); else if (SYMBOL_RE.test(typed)) choose(typed);
    });
  }

  // Each tab keeps its own scroll position. App sections: السوق (four sub-tabs: المؤشرات، القياديات،
  // المحفزات، متابعتي), الرادار, العقود, الأخبار, المزيد.
  const MARKET_TABS = ["indices", "leaders", "small", "watch"];
  const sectionOf = (tab) => (MARKET_TABS.includes(tab) ? "market" : tab);
  function syncSection() {
    const section = sectionOf(state.tab);
    doc.body.dataset.section=state.tab;
    for (const b of doc.querySelectorAll("[data-gr-section]")) {
      if (b.dataset.grSection === section) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    }
    $("gr-tabs").hidden = section !== "market";
    const summary = doc.querySelector(".gr-summary"); if (summary) summary.hidden = section !== "market";
  }
  function setTab(tab, push) {
    if (tab === "market") tab = state.marketTab || "indices";
    if (!TAB_TITLES[tab]) return;
    state.scroll[state.tab] = root.scrollY;
    state.tab = tab;
    if (MARKET_TABS.includes(tab)) state.marketTab = tab;
    syncSection(); renderTab();
    root.scrollTo(0, state.scroll[tab] || 0);
    if (push) { const url = new URL(root.location.href); url.searchParams.set("tab", tab); root.history.replaceState(root.history.state, "", url); }
  }

  // ----- offline: the service worker serves the last saved copy and says when it was saved -----
  function renderOffline() {
    const box = $("gr-offline"); if (!box) return;
    const saved = state.cachedAt;
    if (root.navigator.onLine !== false && !saved) { box.hidden = true; return; }
    box.hidden = false;
    box.textContent = (root.navigator.onLine === false ? "غير متصل · " : "تعذّر التحديث · ") +
      (saved ? `تُعرض آخر بيانات محفوظة (حُفظت ${ago(saved, Date.now()) || day(saved)}). الأسعار لا تُخزَّن ولا تُعرض دون اتصال.`
        : "لا توجد بيانات محفوظة بعد.");
  }
  let installPrompt = null;
  function registerWorker() {
    // Secure contexts only (https, or the local test server).
    if (!("serviceWorker" in root.navigator) || !root.isSecureContext) return;
    root.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; if (state.tab === "more") renderTab(); });
    // A new version takes over once and the page reloads once, so nobody stays on an old copy.
    // Only an update replaces a controller; the first install (no controller yet) must not reload the page.
    let reloaded = false;
    const hadController = !!root.navigator.serviceWorker.controller;
    root.navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadController && !reloaded) { reloaded = true; root.location.reload(); } });
    root.navigator.serviceWorker.register("./sw.js", { updateViaCache: "none" }).then((reg) => reg.update()).catch(() => { /* site works without it */ });
  }

  // The list container is a list only while it holds list items: a loading or empty message is plain
  // text, and a role="list" with no listitem is an invalid tree for screen readers (axe aria-required-children).
  function syncListRole() {
    const list = $("gr-list");
    if (!list) return;
    if (list.querySelector(':scope > [role="listitem"]')) list.setAttribute("role", "list");
    else list.removeAttribute("role");
  }

  async function start() {
    // Back/forward only open or close the stock view; the browser must not move the list.
    if ("scrollRestoration" in root.history) root.history.scrollRestoration = "manual";
    if (root.MutationObserver && $("gr-list")) new root.MutationObserver(syncListRole).observe($("gr-list"), { childList: true });
    renderWatch();
    const params = new URLSearchParams(root.location.search);
    const linked = String(params.get("s") || params.get("chart") || "").toUpperCase();
    const tab = params.get("tab");
    if (TAB_TITLES[tab]) state.tab = tab;
    else if (linked && !INDEX_ROWS.some((r) => r.symbol === linked)) state.tab = "leaders";
    if (MARKET_TABS.includes(state.tab)) state.marketTab = state.tab;
    for (const b of doc.querySelectorAll("[data-gr-tab]")) b.addEventListener("click", () => setTab(b.dataset.grTab, true));
    for (const b of doc.querySelectorAll("[data-gr-section]")) b.addEventListener("click", () => {
      if (!wide() && $("gr-detail").classList.contains("is-open")) closeDetail();
      setTab(b.dataset.grSection, true);
    });
    syncSection();
    root.addEventListener("online", renderOffline); root.addEventListener("offline", renderOffline);
    registerWorker();
    state.frame = "15";
    for (const b of doc.querySelectorAll("[data-frame]")) b.onclick = () => {
      state.frame=b.dataset.frame;
      for (const item of doc.querySelectorAll("[data-frame]")) item.setAttribute("aria-pressed",String(item===b));
      if (wide() && state.symbol) { chartBar(state.symbol); mountChart(state.symbol,state.frame); }
    };
    $("desk-watch").onclick = () => { setTab("watch", true); $("gr-tabs").scrollIntoView({block:"start"}); };
    for (const symbol of CORE_LEADERS) {
      const b=el("button",null,symbol); b.onclick=()=>openSymbol(symbol); $("gm-core").append(b);
    }
    for (const b of doc.querySelectorAll("[data-fund]")) b.onclick = () => openSymbol(b.dataset.fund);
    for (const b of doc.querySelectorAll("[data-desk]")) b.onclick = () => setTab(b.dataset.desk, true);
    $("gm-check").onclick = checkCoverage;
    $("gm-facts").ontoggle = () => { if ($("gm-facts").open) renderTape(); };
    checkCoverage();
    setInterval(checkCoverage, 300000);
    root.addEventListener("online", checkCoverage);
    doc.addEventListener("visibilitychange", () => { if (!doc.hidden) { renderSession(); if (Date.now() - state.lastCheck >= 60000) checkCoverage(); } });
    $("gr-d-watch").addEventListener("click", () => {
      const list = watchList(); const s = state.symbol; if (!s) return;
      saveWatch(list.includes(s) ? list.filter((v) => v !== s) : [...list, s]); renderWatch(); syncWatchButton();
    });
    $("gr-d-back").addEventListener("click", () => { if (root.history.state && root.history.state.s) root.history.back(); else closeDetail(); });
    root.addEventListener("popstate", (e) => {
      const s = e.state && e.state.s;
      if (s) openSymbol(s, { push: false }); else if (!wide()) closeDetail();
    });
    root.addEventListener("keydown", (e) => { if (e.key === "Escape" && !wide() && $("gr-detail").classList.contains("is-open")) $("gr-d-back").click(); });
    wireSearch();
    renderSession(); setInterval(renderSession, 60000);
    renderTab();
    if (linked && SYMBOL_RE.test(linked)) openSymbol(linked, { push: false });
    const names = Object.keys(FILES);
    const loaded = await Promise.all(names.map((k) => load(k)));
    names.forEach((k, i) => { state.data[k] = loaded[i]; });
    state.loaded = true;
    state.events = eventRows(state.data.catalysts);
    index = searchIndex(state.data.directory, state.events);
    if (linked && SYMBOL_RE.test(linked) && !TAB_TITLES[tab]) state.tab = tabFor(linked);
    syncSection(); renderSession(); renderPulse(); renderFacts(); renderTab(); renderOffline();
    if (state.symbol) renderDetailBody(state.symbol);
  }
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", start); else start();
})(typeof window !== "undefined" ? window : null);
