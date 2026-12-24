import time
from intelligence import analyze,normalize

now=int(time.time()/60)

fields=[
    "id","sourceKey","title","price",
    "currency","category","seenAt",
    "matchKey","brand","low30","high30"
]

items=[
    ["1","a","Samsung S24",1000,"SAR",
     "إلكترونيات",now,"s24","Samsung",900,1500],
    ["2","b","Samsung S24",1200,"SAR",
     "إلكترونيات",now,"s24","Samsung",900,1500],
    ["3","c","Samsung S24",300,"USD",
     "إلكترونيات",now,"s24","Samsung",250,400],
    ["4","d","Samsung S25",1400,"SAR",
     "إلكترونيات",now,"s25","Samsung",1200,1800],
    ["5","e","Invalid",0,"SAR",
     "منوع",now,None,None,None,None]
]

r=analyze({"fields":fields,"items":items})

assert r["catalogRows"]==5
assert r["freshValidRows"]==4
assert r["invalidRows"]==1
assert r["exactComparisonGroups"]==1
assert r["comparisonSample"][0]["lowest"]==1000
assert r["comparisonSample"][0]["highest"]==1200
assert normalize("أطفال ١٢٣")=="اطفال 123"

print("OMEGA400 INTELLIGENCE TESTS PASSED")
