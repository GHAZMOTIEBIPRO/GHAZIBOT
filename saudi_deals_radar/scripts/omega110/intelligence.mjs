export function normalizeArabic(value) {
  return String(value??"")
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[\u064b-\u065f\u0670\u0640]/g,"")
    .replace(/[أإآ]/g,"ا")
    .replace(/ى/g,"ي")
    .replace(/[٠-٩]/g,c=>"٠١٢٣٤٥٦٧٨٩".indexOf(c))
    .replace(/[۰-۹]/g,c=>"۰۱۲۳۴۵۶۷۸۹".indexOf(c))
    .trim();
}

// Only high-confidence category signals.
// Ambiguous products remain unclassified.
const RULES=[
  ["أطفال",[
    /حفاضات|رضاعه|رضاعة|عربة اطفال|سرير اطفال/,
    /\b(?:diapers|stroller|baby bottle|baby crib)\b/i
  ]],
  ["عطور",[
    /عطر|بخور|دهن عود/,
    /\b(?:perfume|eau de parfum|eau de toilette)\b/i
  ]],
  ["مكياج وجمال",[
    /احمر شفاه|ماسكارا|كريم اساس|ظلال عيون/,
    /\b(?:lipstick|mascara|eyeshadow|concealer)\b/i
  ]],
  ["عناية",[
    /واقي شمس|غسول الوجه|مرطب الوجه|سيروم الوجه/,
    /\b(?:sunscreen|face serum|face cleanser)\b/i
  ]],
  ["سوبرماركت",[
    /زيت زيتون|حليب مجفف|ارز بسمتي|دقيق القمح/,
    /\b(?:olive oil|basmati rice|milk powder)\b/i
  ]],
  ["أدوات ومعدات",[
    /مثقاب كهربائي|مفك براغي|ماكينة لحام|صاروخ جلخ/,
    /\b(?:power drill|angle grinder|welding machine)\b/i
  ]],
  ["السيارات",[
    /فلتر زيت|فحمات فرامل|بطارية سيارة|شمعات احتراق/,
    /\b(?:brake pads|oil filter|spark plugs)\b/i
  ]],
  ["أجهزة منزلية",[
    /غسالة ملابس|غسالة صحون|مكنسة كهربائية|ثلاجة/,
    /\b(?:washing machine|dishwasher|refrigerator)\b/i
  ]],
  ["جوالات وإلكترونيات",[
    /هاتف ذكي|حاسب محمول|شاحن جوال|سماعات بلوتوث/,
    /\b(?:smartphone|laptop|power bank)\b/i
  ]],
  ["حيوانات أليفة",[
    /طعام القطط|رمل القطط|طعام الكلاب/,
    /\b(?:cat food|dog food|cat litter)\b/i
  ]]
];

export function inferCategory(title) {
  const text=normalizeArabic(title);

  if(!text) return null;

  const matches=RULES.filter(
    ([category,patterns])=>
      patterns.some(rx=>rx.test(text))
  );

  return matches.length===1
    ?matches[0][0]
    :null;
}

// Accept only complete, unambiguous Gregorian dates.
// Dates without a year are not guessed.
export function couponExpiry(value) {
  const text=normalizeArabic(value);

  let year,month,day;

  let match=text.match(
    /^(\d{4})-(\d{2})-(\d{2})$/
  );

  if(match) {
    [,year,month,day]=match.map(Number);
  } else {
    match=text.match(
      /^(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})$/
    );

    if(!match) return null;

    [,day,month,year]=match.map(Number);

    // Avoid ambiguous day/month interpretation.
    if(day<=12) return null;
  }

  if(year<2020 || year>2100 ||
     month<1 || month>12 ||
     day<1 || day>31) return null;

  const date=new Date(
    Date.UTC(year,month-1,day)
  );

  if(date.getUTCFullYear()!==year ||
     date.getUTCMonth()!==month-1 ||
     date.getUTCDate()!==day) return null;

  // End of the specified day in Saudi Arabia.
  return Date.UTC(
    year,month-1,day+1
  )-3*3600000-1;
}

export function isExpiredCoupon(
  coupon,now=Date.now()
) {
  const expiry=couponExpiry(coupon.expiryText);

  return expiry!==null && expiry<now;
}

export function uniqueCoupons(coupons) {
  const result=new Map();

  for(const c of coupons||[]) {
    if(!c.sourceKey || !c.code) continue;

    const code=String(c.code)
      .trim().toUpperCase();

    if(!/^[A-Z0-9][A-Z0-9_-]{2,19}$/.test(code))
      continue;

    const key=JSON.stringify([
      c.sourceKey,code
    ]);

    const previous=result.get(key);

    const official=
      c.status==="official_announcement";

    const oldOfficial=
      previous?.status==="official_announcement";

    const newer=
      Date.parse(c.lastVerified||"")>
      Date.parse(previous?.lastVerified||"");

    if(!previous ||
       (official&&!oldOfficial) ||
       (official===oldOfficial&&newer)) {
      result.set(key,{...c,code});
    }
  }

  return [...result.values()];
}
