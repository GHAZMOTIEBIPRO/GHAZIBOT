// PROJECT 08 — SEASONAL INTELLIGENCE
// Known Saudi / global sale seasons, computed from the calendar (Hijri dates via Umm al-Qura).
// Used ONLY to raise scan frequency. A season is never shown as a deal: deals still need the store's own price evidence.
const DAY = 86_400_000;

function hijri(date) {
  const parts = new Intl.DateTimeFormat("en-u-ca-islamic-umalqura-nu-latn", { day: "numeric", month: "numeric", year: "numeric", timeZone: "Asia/Riyadh" }).formatToParts(date);
  const get = t => Number(parts.find(p => p.type === t)?.value);
  return { day: get("day"), month: get("month"), year: get("year") };
}

function riyadh(date) {
  const parts = new Intl.DateTimeFormat("en-CA", { day: "numeric", month: "numeric", year: "numeric", weekday: "short", timeZone: "Asia/Riyadh" }).formatToParts(date);
  const get = t => parts.find(p => p.type === t)?.value;
  return { day: Number(get("day")), month: Number(get("month")), year: Number(get("year")), weekday: get("weekday") };
}

/** Last Friday of November (Black / White Friday) in Riyadh time, as {month, day}. */
function whiteFriday(year) {
  for (let d = 30; d >= 24; d--) if (new Date(Date.UTC(year, 10, d, 9)).getUTCDay() === 5) return d;
  return 28;
}

export function activeSeasons(date = new Date()) {
  const g = riyadh(date), h = hijri(date), out = [];
  const add = (key, labelAr, boost) => out.push({ key, labelAr, boost });
  if (h.month === 9) add("ramadan", "رمضان", 1.5);
  if ((h.month === 9 && h.day >= 20) || (h.month === 10 && h.day <= 5)) add("eid_alfitr", "عيد الفطر", 2);
  if (h.month === 12 && h.day >= 1 && h.day <= 15) add("eid_aladha", "عيد الأضحى", 1.5);
  if (g.month === 2 && g.day >= 18 && g.day <= 24) add("founding_day", "يوم التأسيس", 2);
  if (g.month === 9 && g.day >= 15 && g.day <= 26) add("national_day", "اليوم الوطني", 2);
  if (g.month === 11 && g.day >= 9 && g.day <= 12) add("singles_day", "11.11", 1.5);
  const wf = whiteFriday(g.year);
  if ((g.month === 11 && g.day >= wf - 8) || (g.month === 12 && g.day <= 2)) add("white_friday", "الجمعة البيضاء / Cyber Monday", 2.5);
  if (g.month === 12 && g.day >= 20) add("year_end", "تخفيضات نهاية السنة", 1.5);
  if (g.month === 1 && g.day <= 31) add("winter_sale", "تصفيات الشتاء", 1.3);
  if ((g.month === 6 && g.day >= 15) || g.month === 7) add("summer_sale", "تصفيات الصيف", 1.3);
  if ((g.month === 8 && g.day >= 10) || (g.month === 9 && g.day <= 5)) add("back_to_school", "العودة للمدارس", 1.2);
  if (g.day >= 25 && g.day <= 29) add("payday", "عروض الرواتب", 1.1);
  return out;
}

export function seasonBoost(date = new Date()) {
  return activeSeasons(date).reduce((m, s) => Math.max(m, s.boost), 1);
}
