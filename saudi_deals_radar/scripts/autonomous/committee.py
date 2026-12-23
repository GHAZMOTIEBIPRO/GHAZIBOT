import json
import os
import re
import subprocess
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

def git(*args):
    return subprocess.check_output(
        ["git", *args], text=True
    )

def number(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return 0

def github_search(query):
    token=os.environ.get("GH_TOKEN")

    if not token:
        return {"status":"token_unavailable"}

    url=(
        "https://api.github.com/search/repositories?"
        +urllib.parse.urlencode({
            "q":query,
            "sort":"stars",
            "order":"desc",
            "per_page":5
        })
    )

    request=urllib.request.Request(
        url,
        headers={
            "Authorization":"Bearer "+token,
            "Accept":"application/vnd.github+json",
            "User-Agent":"GhaziRadarCommittee"
        }
    )

    try:
        with urllib.request.urlopen(
            request,timeout=25
        ) as response:
            result=json.load(response)

        allowed={
            "MIT","Apache-2.0",
            "BSD-2-Clause","BSD-3-Clause",
            "ISC"
        }

        candidates=[]

        for item in result.get("items",[]):
            license_id=(
                item.get("license") or {}
            ).get("spdx_id")

            if license_id not in allowed:
                continue

            if item.get("archived"):
                continue

            candidates.append({
                "name":item["full_name"],
                "url":item["html_url"],
                "stars":item["stargazers_count"],
                "license":license_id,
                "updated":item["pushed_at"],
                "status":"requires_security_review"
            })

        return candidates

    except Exception as e:
        return {"error":str(e)}

ref="origin/deals-radar-data"

paths=git(
    "ls-tree","-r","--name-only",ref
).splitlines()

report={
    "timestamp":datetime.now(
        timezone.utc
    ).isoformat(),
    "data_commit":git(
        "rev-parse",ref
    ).strip(),
    "committees":{},
    "alerts":[],
    "recommendations":[]
}

data={}
sizes=[]

wanted={
    "deals.json",
    "offers.json",
    "coupons.json",
    "ops-status.json",
    "catalog-manifest.json"
}

for path in paths:
    name=path.rsplit("/",1)[-1]

    if name not in wanted:
        continue

    try:
        raw=git("show",f"{ref}:{path}")
        value=json.loads(raw)

        data.setdefault(name,[]).append(value)

        sizes.append({
            "path":path,
            "bytes":len(raw.encode("utf-8"))
        })

    except Exception as e:
        report["alerts"].append({
            "type":"invalid_data",
            "path":path,
            "error":str(e)
        })

def extract(value,keys):
    if isinstance(value,list):
        return [
            x for x in value
            if isinstance(x,dict)
        ]

    if isinstance(value,dict):
        for k in keys:
            if isinstance(value.get(k),list):
                return extract(value[k],[])

    return None

def dataset(name,keys):
    for value in data.get(name,[]):
        rows=extract(value,keys)

        if rows is not None:
            return rows

    return None

deals=dataset(
    "deals.json",
    ["deals","items","rows","products"]
)

coupons=dataset(
    "coupons.json",
    ["coupons","codes","items","rows"]
)

ops=data.get("ops-status.json",[{}])[0]

def find_metrics(value):
    found=[]

    if isinstance(value,dict):
        if "scanned" in value and "working" in value:
            found.append(value)

        for v in value.values():
            found.extend(find_metrics(v))

    elif isinstance(value,list):
        for v in value:
            found.extend(find_metrics(v))

    return found

history=find_metrics(ops)

history.sort(
    key=lambda x:str(x.get("at",""))
)

history=history[-24:]

scanned=sum(
    number(x.get("scanned"))
    for x in history
)

working=sum(
    number(x.get("working"))
    for x in history
)

success=round(
    100*working/scanned,2
) if scanned else None

report["committees"]["network"]={
    "cycles":len(history),
    "scanned":scanned,
    "working":working,
    "success_rate":success,
    "latest":history[-1] if history else None
}

if success is not None and success<95:
    report["alerts"].append(
        "SOURCE_SUCCESS_BELOW_95"
    )

    report["recommendations"].append(
        "Review per-source failures and cooldown policy"
    )

categories=Counter()
stores=Counter()
duplicates=0
seen=set()

for row in deals or []:
    category=str(
        row.get("category") or "unknown"
    )

    categories[category]+=1

    store=str(
        row.get("storeId")
        or row.get("store")
        or "unknown"
    )

    stores[store]+=1

    url=row.get("productUrl") or row.get("url")
    price=row.get("currentPrice",row.get("now"))
    currency=row.get("currency",row.get("cur"))

    if url and price is not None and currency:
        key=(
            store,str(url),str(price),
            str(currency),
            str(row.get("variantId","")),
            str(row.get("sku","")),
            str(row.get("condition","")),
            str(row.get("seller","")),
            str(row.get("size",""))
        )

        if key in seen:
            duplicates+=1

        seen.add(key)

report["committees"]["data_quality"]={
    "deals":len(deals) if deals is not None else None,
    "duplicate_candidates":duplicates,
    "categories":dict(categories),
    "stores":dict(stores)
}

def norm(s):
    s=str(s).lower()
    s=re.sub(r"[\u064b-\u065f\u0640]","",s)
    return (
        s.replace("أ","ا")
         .replace("إ","ا")
         .replace("آ","ا")
         .replace("ة","ه")
         .replace("ى","ي")
    )

groups={
    "children":["اطفال","رضع","مواليد"],
    "beauty":["جمال","مكياج","عنايه"],
    "grocery":["سوبرماركت","اغذيه","بقاله"],
    "tools":["معدات","ادوات"]
}

coverage={}

for group,words in groups.items():
    coverage[group]=sum(
        count
        for category,count in categories.items()
        if any(
            norm(word) in norm(category)
            for word in words
        )
    ) if deals is not None else None

report["committees"]["expansion"]={
    "coverage":coverage,
    "represented_stores":len(stores),
    "priority_groups":[
        k for k,v in coverage.items()
        if v is not None and v<50
    ]
}

coupon_seen=set()
coupon_duplicates=0
expired=0
unknown_expiry=0

now=datetime.now(timezone.utc)

for row in coupons or []:
    code=str(
        row.get("code") or ""
    ).strip().upper()

    store=str(
        row.get("storeId")
        or row.get("store")
        or ""
    )

    if code and store:
        key=(store,code)

        if key in coupon_seen:
            coupon_duplicates+=1

        coupon_seen.add(key)

    expiry=(
        row.get("expiresAt")
        or row.get("expiry")
    )

    try:
        dt=datetime.fromisoformat(
            str(expiry).replace("Z","+00:00")
        )

        if dt.tzinfo is None:
            unknown_expiry+=1
        elif dt<now:
            expired+=1

    except (ValueError,TypeError):
        unknown_expiry+=1

report["committees"]["coupons"]={
    "total":len(coupons)
        if coupons is not None else None,
    "duplicate_candidates":coupon_duplicates,
    "expired":expired,
    "unknown_expiry":unknown_expiry
}

sizes.sort(
    key=lambda x:x["bytes"],
    reverse=True
)

report["committees"]["storage"]={
    "files":sizes,
    "large_files":[
        x for x in sizes
        if x["bytes"]>=7*1024*1024
    ],
    "catalog_shards":sum(
        "catalog-shard-" in p
        for p in paths
    )
}

queries={
    "network":"http retry rate limit language:JavaScript stars:>100",
    "classification":"text classification language:JavaScript stars:>100",
    "products":"ecommerce product schema language:JavaScript stars:>50",
    "storage":"json streaming language:JavaScript stars:>100",
    "coupons":"coupon validation language:JavaScript stars:>20"
}

report["committees"]["open_source"]={
    name:github_search(query)
    for name,query in queries.items()
}

report["committees"]["integration"]={
    "modules":[
        str(p) for p in
        Path("saudi_deals_radar/scripts").rglob(
            "omega-*.mjs"
        )
    ],
    "policy":"No unreviewed external code execution"
}

report["committees"]["security"]={
    "external_installation":False,
    "access_policy_bypass":False,
    "production_mutation":False
}

if deals is None:
    report["alerts"].append(
        "DEALS_SCHEMA_UNRECOGNIZED"
    )

if coupons is None:
    report["alerts"].append(
        "COUPONS_SCHEMA_UNRECOGNIZED"
    )

out=Path("omega-autonomous-report.json")

out.write_text(
    json.dumps(
        report,ensure_ascii=False,indent=2
    ),
    encoding="utf-8"
)

print(json.dumps({
    "network":report["committees"]["network"],
    "coverage":coverage,
    "deals":report["committees"]["data_quality"]["deals"],
    "coupons":report["committees"]["coupons"],
    "alerts":report["alerts"]
},ensure_ascii=False,indent=2))

summary=os.environ.get("GITHUB_STEP_SUMMARY")

if summary:
    with open(summary,"a",encoding="utf-8") as f:
        f.write("# GHAZI RADAR AUTONOMOUS\n\n")
        f.write("```json\n")
        f.write(json.dumps({
            "source_success_rate":success,
            "coverage":coverage,
            "alerts":report["alerts"]
        },ensure_ascii=False,indent=2))
        f.write("\n```\n")

print("AUTONOMOUS REPORT COMPLETE")


# STRONG_LEAP_V40
try:
    import sys
    leap = Path(__file__).with_name("strong_leap.py")
    subprocess.run(
        [sys.executable, str(leap)],
        check=True,
        timeout=1200
    )
    leap_report = json.loads(
        Path("strong-leap-report.json").read_text()
    )
    report["strong_leap"] = leap_report
except Exception as exc:
    report["alerts"].append(
        "STRONG_LEAP_ERROR:" + str(exc)
    )
finally:
    out.write_text(
        json.dumps(report,ensure_ascii=False,indent=2),
        encoding="utf-8"
    )
