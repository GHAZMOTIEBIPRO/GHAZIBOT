// Two small production rules, kept in one testable place.
//
// 1) Test / placeholder products never reach the site.
//    Production 2026-12-13: a store imported via the licensed Tawfeer feed published "int test 2" and
//    "int gift 1" as live deals. Patterns are anchored to whole words so real products ("Test Kit for
//    pools", "Testosterone booster" are not matched as titles that ARE tests) are not dropped by accident.
const TEST_TITLE = [
  /^\s*(?:int(?:ernal)?\s+)?(?:test|testing)(?:\s+(?:product|item|gift|order|\d+))*\s*(?:[-—–:#]|\d|$)/i,
  /^\s*(?:dummy|sample|placeholder|do\s+not\s+(?:buy|order|use))\b/i,
  /\b(?:test|dummy|sample)\s+product\b/i,
  /^\s*int\s+(?:test|gift)\s*\d*\s*(?:[-—–]|$)/i,
  /^\s*(?:منتج\s+(?:تجريبي|تجربة|اختبار)|تجربة|اختبار|تجريبي)(?:\s+\d+)?\s*(?:[-—–]|$)/,
  /(?:منتج\s+تجريبي|لا\s+تشتر[يه]?)/,
];
export function isTestProduct(title) {
  const t = String(title || "").trim();
  if (!t) return false;
  return TEST_TITLE.some(rx => rx.test(t));
}

// 2) Last-resort category from the store's registered specialisation.
//    Used ONLY when the product title/type gave no category: a brake-pad listing at an auto-parts store is
//    a car product even if its title says only "LS430 1-6". General or ambiguous specialisations (coffee
//    shops selling cups, gift shops, cross-border general stores) give nothing: an unknown product stays
//    "منوع" instead of being forced into a wrong category.
const PRIOR = {
  auto_parts: "السيارات", tyres: "السيارات", car_care: "السيارات", oils_filters: "السيارات",
  batteries: "السيارات", car_accessories: "السيارات",
  pets: "حيوانات أليفة",
  perfume: "عطور", oud: "عطور",
  beauty: "مكياج وجمال", skincare: "عناية", pharmacy: "عناية",
  furniture: "منزل وأثاث", home: "منزل وأثاث", mattresses: "منزل وأثاث",
  appliances: "أجهزة منزلية",
  electronics: "جوالات وإلكترونيات", computers: "جوالات وإلكترونيات", mobiles: "جوالات وإلكترونيات",
  gaming: "جوالات وإلكترونيات", refurbished: "جوالات وإلكترونيات",
  tools: "أدوات ومعدات", building: "أدوات ومعدات", industrial: "أدوات ومعدات",
  plumbing_electrical: "أدوات ومعدات", safety: "أدوات ومعدات", paints: "أدوات ومعدات",
  sports: "رياضة", outdoor: "رياضة",
  abaya: "ملابس", fashion_men: "ملابس", fashion_women: "ملابس", underwear: "ملابس",
  shoes: "أحذية", bags: "شنط وإكسسوارات", eyewear: "شنط وإكسسوارات",
  jewellery: "ساعات ومجوهرات", watches: "ساعات ومجوهرات",
  toys: "أطفال", baby: "أطفال", kids: "أطفال",
  grocery: "سوبرماركت", dates: "سوبرماركت",
};
export function categoryFromSourcePrior(sourceCategory) {
  return PRIOR[String(sourceCategory || "").toLowerCase()] || null;
}
export function withSourcePrior(category, sourceCategory) {
  if (category && category !== "منوع") return category;
  return categoryFromSourcePrior(sourceCategory) || category || "منوع";
}
