// Price per kilo / litre / piece (per 100 ml for perfume) from the package size written in the title.
// Rules: only an explicit number + unit counts; multipacks "6 × 500 مل" multiply; Arabic-Indic digits are read;
// if a title carries two different quantities of the same kind (e.g. "500 غ + 1 كغ") nothing is computed:
// an ambiguous unit price is worse than none. Sizes outside sane bounds are ignored.
const AR_DIGITS = { "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9", "٫": ".", "،": "," };
// Arabic-Indic digits -> ASCII; tashkeel/shadda removed ("موزّع" must match "موزع")
const norm = s => String(s || "").replace(/[ً-ْٰ]/g, "").replace(/[٠-٩٫،]/g, c => AR_DIGITS[c]);
const NUM = "(\\d+(?:[.,]\\d+)?)";
const MASS = { kg: 1000, "كغ": 1000, "كجم": 1000, "كيلو": 1000, "كيلوغرام": 1000, "كيلوجرام": 1000, "كيلو غرام": 1000, g: 1, gm: 1, gr: 1, gram: 1, grams: 1, "غ": 1, "غم": 1, "جم": 1, "جرام": 1, "غرام": 1 };
const VOL = { l: 1000, lt: 1000, ltr: 1000, litre: 1000, liter: 1000, "لتر": 1000, ml: 1, "مل": 1, "ملل": 1, "مللي": 1, "ملي لتر": 1, "مل لتر": 1, cl: 10 };
const COUNT = { pcs: 1, pc: 1, pieces: 1, piece: 1, tablets: 1, capsules: 1, "حبة": 1, "حبات": 1, "قطعة": 1, "قطع": 1, "كبسولة": 1, "كبسولات": 1 };
const alt = o => Object.keys(o).sort((a, b) => b.length - a.length).map(k => k.replace(/ /g, "\\s*")).join("|");
const RX_MASS = new RegExp(`(?:(\\d+)\\s*[x×*]\\s*)?${NUM}\\s*(${alt(MASS)})(?![a-z0-9\\u0600-\\u06FF])(?:\\s*[x×*]\\s*(\\d+)(?![\\d.,]))?`, "gi");
const RX_VOL = new RegExp(`(?:(\\d+)\\s*[x×*]\\s*)?${NUM}\\s*(${alt(VOL)})(?![a-z0-9\\u0600-\\u06FF])(?:\\s*[x×*]\\s*(\\d+)(?![\\d.,]))?`, "gi");
const RX_COUNT = new RegExp(`(?:(\\d+)\\s*[x×*]\\s*)?${NUM}\\s*(${alt(COUNT)})(?![a-z0-9\\u0600-\\u06FF])(?:\\s*[x×*]\\s*(\\d+)(?![\\d.,]))?`, "gi");
const toNum = s => Number(String(s).replace(",", "."));
const unitKey = (table, u) => Object.keys(table).find(k => k.replace(/\s/g, "") === u.toLowerCase().replace(/\s/g, ""));

function collect(text, rx, table) {
  const found = [];
  for (const m of text.matchAll(rx)) {
    const pack = (m[1] ? Number(m[1]) : 1) * (m[4] ? Number(m[4]) : 1), n = toNum(m[2]), k = unitKey(table, m[3]); // leading or trailing multiplier
    if (!k || !(n > 0) || !(pack >= 1 && pack <= 200)) continue;
    found.push(pack * n * table[k]); // grams, millilitres or pieces
  }
  return [...new Set(found.map(v => Math.round(v * 1000) / 1000))];
}

export function parseQuantity(title, size) {
  const text = norm(`${title || ""} ${size || ""}`);
  const mass = collect(text, RX_MASS, MASS), vol = collect(text, RX_VOL, VOL), count = collect(text, RX_COUNT, COUNT);
  const kinds = [mass.length && "mass", vol.length && "vol", count.length && "count"].filter(Boolean);
  if (kinds.length !== 1) return null;                     // none, or mixed kinds ("500 مل 3 حبات"): ambiguous
  const vals = mass.length ? mass : vol.length ? vol : count;
  if (vals.length !== 1) return null;                      // two different sizes of the same kind: ambiguous
  const v = vals[0];
  if (mass.length && (v < 1 || v > 100_000)) return null;   // 1 g .. 100 kg
  if (vol.length && (v < 1 || v > 100_000)) return null;    // 1 ml .. 100 l
  if (count.length && (v < 2 || v > 2000)) return null;     // a single piece needs no per-piece price
  return mass.length ? { kind: "mass", grams: v } : vol.length ? { kind: "vol", ml: v } : { kind: "count", pieces: v };
}

// Only consumables: for a "10 kg" washing machine or a "21 L" vacuum the number is a capacity, not a quantity
// (measured on production 2026-12-13), so appliances, electronics, home, sports and fashion get no unit price.
const APPLIANCE_OR_CONTAINER = /(مايكرويف|ميكروويف|\bmicrowave\b|فرن|ثلاجة|غسالة|مكيف|مكنسة|قلاية|\bfryer\b|\boven\b|\bfridge\b|واط|\bwatts?\b|\b\d+\s*w\b|آلة|ماكينة|مكينة|جهاز|مطحنة|خلاط|\bmachine\b|\bmaker\b|\bkettle\b|غلاية|صحن|وعاء|كوب|زجاجة|ترمس|قارورة|علبة تخزين|\bbowls?\b|\bbottles?\b|\bcups?\b|\bjars?\b|\bcontainers?\b|\bdispensers?\b|موزع)/i;
const MULTIPACK_WORD = /(كرتون|كرتونة|\bcartons?\b|\bcase of\b|\bbox of\b|\bpack of\b|علبة من|باكيت من)/i;
export const UNIT_PRICE_CATEGORIES =new Set(["سوبرماركت", "عناية", "مكياج وجمال", "عطور", "حيوانات أليفة", "أطفال"]);

// Price per kg / litre / piece; perfume (category "عطور") per 100 ml. Returns null when no reliable quantity.
export function unitPrice({ title, size, price, category }) {
  if (!(price > 0) || !UNIT_PRICE_CATEGORIES.has(category)) return null;
  const t = norm(`${title || ""} ${size || ""}`);
  // appliances and containers: the size is a capacity (production: "مطحنة 450 واط 400جرام", "صحن 200 مل")
  if (APPLIANCE_OR_CONTAINER.test(t)) return null;
  // a carton / case without an explicit count ("كرتون … 100 غ") would price one pouch as the whole carton
  if (MULTIPACK_WORD.test(t) && !/\d\s*[x×*]\s*\d/.test(t)) return null;
  const q = parseQuantity(title, size);
  if (!q) return null;
  const r = (x) => Math.round(x * 100) / 100;
  if (q.kind === "mass") return { value: r(price / (q.grams / 1000)), per: "كغ", qty: q.grams, qtyUnit: "g" };
  if (q.kind === "vol") {
    if (category === "عطور") return { value: r(price / (q.ml / 100)), per: "100 مل", qty: q.ml, qtyUnit: "ml" };
    return { value: r(price / (q.ml / 1000)), per: "لتر", qty: q.ml, qtyUnit: "ml" };
  }
  return { value: r(price / q.pieces), per: "حبة", qty: q.pieces, qtyUnit: "pcs" };
}
