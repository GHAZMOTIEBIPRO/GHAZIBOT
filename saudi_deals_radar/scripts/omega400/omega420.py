import re
import unicodedata
from collections import defaultdict

def normalize(s):
    s=unicodedata.normalize("NFKC",str(s or "")).lower()

    s=s.translate(str.maketrans(
        "أإآىة٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
        "ااايه01234567890123456789"
    ))

    s=re.sub(r"[\u064b-\u065f\u0640]","",s)

    return " ".join(re.findall(r"\w+",s))

RULES={
 "أطفال":(
  "حليب اطفال","عربه اطفال","حفاضات",
  "baby stroller","baby diapers","infant car seat"
 ),
 "عطور":(
  "عطر","او دو بارفان","او دو تواليت",
  "perfume","eau de parfum","eau de toilette"
 ),
 "مكياج وجمال":(
  "احمر شفاه","ماسكارا","كريم اساس",
  "lipstick","mascara","foundation makeup"
 ),
 "عناية":(
  "غسول الوجه","شامبو","مرطب البشره",
  "face cleanser","shampoo","sunscreen"
 ),
 "سوبرماركت":(
  "زيت زيتون","ارز بسمتي","حليب كامل الدسم",
  "olive oil","basmati rice","instant coffee"
 ),
 "أدوات ومعدات":(
  "مثقاب كهربائي","مفتاح ربط","جهاز لحام",
  "cordless drill","socket wrench","welding machine"
 ),
 "أجهزة منزلية":(
  "غساله ملابس","ثلاجه","مكنسه كهربائيه",
  "washing machine","refrigerator","vacuum cleaner"
 ),
 "جوالات وإلكترونيات":(
  "هاتف ذكي","جوال","لاب توب",
  "smartphone","laptop","tablet computer"
 ),
 "حيوانات أليفة":(
  "طعام القطط","طعام الكلاب",
  "cat food","dog food","cat litter"
 ),
 "أحذية":(
  "حذاء رياضي","حذاء رجالي","حذاء نسائي",
  "running shoes","sneakers","walking shoes"
 ),
 "ملابس":(
  "قميص رجالي","فستان نسائي","بنطال",
  "mens shirt","women dress","trousers"
 )
}

COMPILED={
 category:[
  re.compile(
      r"(?<!\w)"+
      (r"(?:[وف])?" if re.match(r"[\u0600-\u06ff]",normalize(term)) else "")+
      re.escape(normalize(term))+
      r"(?!\w)"
  )
  for term in terms
 ]
 for category,terms in RULES.items()
}

def infer_category(title,original):
    if original and original!="منوع":
        return original

    text=normalize(title)

    hits=[
        category
        for category,patterns in COMPILED.items()
        if any(p.search(text) for p in patterns)
    ]

    return hits[0] if len(hits)==1 else "منوع"

def diverse_pairs(rows):
    groups=defaultdict(list)

    for row in rows:
        groups[str(row["sourceKey"])].append(row)

    keys=sorted(groups)

    for i,left in enumerate(keys):
        for right in keys[i+1:]:
            for a in groups[left][:12]:
                for b in groups[right][:12]:
                    yield a,b

def saving(row):
    high=float(row["highest"])
    low=float(row["lowest"])

    return (high-low)/high if high>0 else 0
