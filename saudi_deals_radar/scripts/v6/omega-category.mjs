const normalize=s=>String(s??"")
 .toLowerCase()
 .normalize("NFKC")
 .replace(/[\u064B-\u065F\u0640]/g,"")
 .replace(/[أإآ]/g,"ا")
 .replace(/ة/g,"ه")
 .replace(/ى/g,"ي")
 .trim();

const rules=[
 ["الأطفال",/حفاض|رضاع|عربه اطفال|baby|diaper|stroller/],
 ["الجمال",/سيروم|مرطب|شامبو|مكياج|واقي شمس|serum|skincare|makeup|shampoo/],
 ["السوبرماركت",/ارز|سكر|طحين|حليب|زيت زيتون|معلبات|rice|grocery|milk|flour/],
 ["المعدات والأدوات",/مثقاب|مفك|مطرقه|عدد يدويه|منشار|drill|toolkit|wrench/],
 ["العطور",/عطر|بخور|perfume|parfum|fragrance/],
 ["الإلكترونيات",/جوال|هاتف|لابتوب|سماعه|شاشه|iphone|laptop|headphone/],
 ["الأجهزة المنزلية",/ثلاجه|غساله|مكيف|مكنسه|refrigerator|vacuum|washing machine/],
 ["الأزياء",/فستان|فساتين|عبايه|قميص|بنطال|ملابس|dress|shirt|abaya/],
 ["الأحذية",/حذاء|احذيه|sneaker|shoes|boots/],
 ["الرياضة",/دراجه|دمبل|معدات رياضيه|fitness|dumbbell|bicycle/],
 ["السيارات",/اطارات|كفرات|بطاريه سياره|tire|tyre/],
 ["الأثاث",/كنب|سرير|طاول|كرسي|sofa|furniture/]
];

export function classifyProduct(title,existing="") {
  const old=normalize(existing);
  if(old && !["unknown","other","منوع","غير مصنف"].includes(old))
    return {category:existing,method:"existing"};
  const hits=rules.filter(([,r])=>r.test(normalize(title)));
  if(hits.length===1)
    return {category:hits[0][0],method:"candidate"};
  return {category:"غير مصنف",method:"manual_review"};
}
