import os
import json
import time
import subprocess
import urllib.request
import urllib.parse
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

TOKEN=os.environ.get("GH_TOKEN","")
REF="origin/deals-radar-data"

def git(*args):
    return subprocess.check_output(
        ["git",*args],text=True
    )

def request(url,api=False):
    headers={
        "User-Agent":"GhaziRadar-StrongLeap/40",
        "Accept":"application/json" if api else "*/*"
    }

    if api and TOKEN:
        headers["Authorization"]="Bearer "+TOKEN

    started=time.monotonic()

    try:
        req=urllib.request.Request(
            url,headers=headers
        )

        with urllib.request.urlopen(
            req,timeout=25
        ) as r:
            raw=r.read(2000000)

            return {
                "status":r.status,
                "url":r.url,
                "ms":round(
                    (time.monotonic()-started)*1000
                ),
                "bytes":len(raw),
                "body":raw.decode(
                    "utf-8",errors="replace"
                )
            }

    except Exception as e:
        return {"error":str(e)}

PROJECTS={
 "collection":[
    "apify/crawlee",
    "scrapy/scrapy",
    "scrapinghub/extruct",
    "microsoft/playwright",
    "unclecode/crawl4ai"
 ],
 "price_monitoring":[
    "dgtlmoon/changedetection.io",
    "jez500/pricebuddy",
    "Cybrarist/Discount-Bandit"
 ],
 "search":[
    "meilisearch/meilisearch",
    "typesense/typesense",
    "nextapps-de/flexsearch"
 ],
 "quality":[
    "rapidfuzz/RapidFuzz",
    "great-expectations/great_expectations",
    "moj-analytical-services/splink"
 ],
 "storage":[
    "duckdb/duckdb",
    "uhop/stream-json"
 ],
 "interface":[
    "shadcn-ui/ui",
    "tabler/tabler",
    "apache/echarts"
 ],
 "mobile":[
    "ionic-team/capacitor",
    "expo/expo",
    "vite-pwa/vite-plugin-pwa"
 ],
 "automation":[
    "renovatebot/renovate",
    "activepieces/activepieces",
    "PrefectHQ/prefect",
    "louislam/uptime-kuma"
 ],
 "feeds":[
    "DIYgod/RSSHub",
    "FreshRSS/FreshRSS"
 ]
}

ALLOWED={
 "MIT","Apache-2.0","BSD-2-Clause",
 "BSD-3-Clause","ISC"
}

report={
 "version":"STRONG LEAP V40",
 "name_ar":"القفزة القوية",
 "timestamp":datetime.now(
    timezone.utc
 ).isoformat(),
 "website":{},
 "projects":{},
 "production":{},
 "recommendations":[],
 "alerts":[]
}

# Committee 1: Live website inspection

for base in [
 "https://ghazir.vercel.app/deals/",
 "https://ghazibot.vercel.app/deals/"
]:
    r=request(base)
    body=r.pop("body","")

    r["has_radar_brand"]="GHAZI" in body
    r["has_viewport"]="viewport" in body
    r["has_rtl"]='dir="rtl"' in body
    r["has_manifest"]="manifest" in body
    r["has_search"]="search" in body.lower()

    report["website"][base]=r

# Committee 2: Production data

paths=git(
 "ls-tree","-r","--name-only",REF
).splitlines()

wanted={
 "deals.json",
 "offers.json",
 "coupons.json",
 "ops-status.json",
 "catalog-manifest.json"
}

def rows(value):
    if isinstance(value,list):
        return [
            x for x in value
            if isinstance(x,dict)
        ]

    if isinstance(value,dict):
        for key in [
            "deals","offers","items",
            "rows","products","coupons","codes"
        ]:
            if isinstance(value.get(key),list):
                return rows(value[key])

    return None

for name in sorted(wanted):
    matches=[
        p for p in paths
        if p.rsplit("/",1)[-1]==name
    ]

    if not matches:
        report["alerts"].append(
            "MISSING:"+name
        )
        continue

    path=min(matches,key=len)

    try:
        raw=git("show",f"{REF}:{path}")
        data=json.loads(raw)
        items=rows(data)

        result={
            "path":path,
            "bytes":len(raw.encode("utf-8")),
            "count":len(items)
                if items is not None else None
        }

        if items is not None:
            result["categories"]=dict(
                Counter(
                    str(x.get("category") or "unknown")
                    for x in items
                )
            )

            result["stores"]=dict(
                Counter(
                    str(x.get("storeId")
                        or x.get("store")
                        or "unknown")
                    for x in items
                )
            )

        report["production"][name]=result

        if result["bytes"]>=7*1024*1024:
            report["alerts"].append(
                "LARGE_FILE:"+name
            )

    except Exception as e:
        report["alerts"].append(
            name+":"+str(e)
        )

# Committee 3: GitHub project evaluation

for group,repos in PROJECTS.items():
    results=[]

    for repo in repos:
        r=request(
            "https://api.github.com/repos/"+repo,
            api=True
        )

        if r.get("status")!=200:
            results.append({
                "repo":repo,
                "status":"unverified",
                "error":r.get("error")
            })
            continue

        try:
            d=json.loads(r["body"])
            license_id=(
                d.get("license") or {}
            ).get("spdx_id")

            results.append({
                "repo":repo,
                "url":d.get("html_url"),
                "stars":d.get("stargazers_count"),
                "license":license_id,
                "updated":d.get("pushed_at"),
                "language":d.get("language"),
                "archived":d.get("archived"),
                "candidate":(
                    license_id in ALLOWED
                    and not d.get("archived")
                ),
                "integration":"requires_review"
            })

        except Exception as e:
            results.append({
                "repo":repo,
                "error":str(e)
            })

    report["projects"][group]=results

# Committee 4: Architecture recommendations

report["recommendations"]=[
 "Preserve existing robots and SSRF protection",
 "Prefer authorized merchant APIs and feeds",
 "Use Arabic search normalization and matching",
 "Preserve currency and variant identity",
 "Separate verified and unverified coupons",
 "Use bounded storage and catalog shards",
 "Evaluate PWA without caching stale prices",
 "Test mobile and desktop before deployment",
 "Never execute unreviewed external repositories"
]

report["policy"]={
 "external_code_execution":False,
 "production_mutation":False,
 "automatic_discovery":True,
 "license_review":True
}

out=Path("strong-leap-report.json")

out.write_text(
 json.dumps(
    report,
    ensure_ascii=False,
    indent=2
 ),
 encoding="utf-8"
)

print(json.dumps({
 "version":report["version"],
 "website":report["website"],
 "production":report["production"],
 "alerts":report["alerts"],
 "projects_checked":sum(
    len(x) for x in report["projects"].values()
 ),
 "candidates":sum(
    bool(p.get("candidate"))
    for group in report["projects"].values()
    for p in group
 )
},ensure_ascii=False,indent=2))

print("STRONG LEAP REPORT COMPLETE")
