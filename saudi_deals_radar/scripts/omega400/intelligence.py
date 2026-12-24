import json
from datetime import datetime,timezone
import math
import re
import sys
import time
import statistics
import unicodedata

from collections import Counter,defaultdict
from omega420 import infer_category,diverse_pairs,saving

try:
    from rapidfuzz.fuzz import token_sort_ratio
    MATCH_ENGINE="RapidFuzz"
except ImportError:
    from difflib import SequenceMatcher

    def token_sort_ratio(a,b):
        a=" ".join(sorted(a.split()))
        b=" ".join(sorted(b.split()))
        return SequenceMatcher(None,a,b).ratio()*100

    MATCH_ENGINE="Python fallback"

try:
    import duckdb
except ImportError:
    duckdb=None

def normalize(value):
    s=unicodedata.normalize(
        "NFKC",str(value or "")
    ).lower()

    s=s.translate(str.maketrans(
        "أإآىة٠١٢٣٤٥٦٧٨٩",
        "ااايه0123456789"
    ))

    s=re.sub(r"[\u064b-\u065f\u0640]","",s)
    return " ".join(re.findall(r"\w+",s))

def number(value):
    try:
        if isinstance(value,bool):
            return None
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):
        return None

def valid_price(value):
    n=number(value)
    return n is not None and n>0

def model_tokens(title):
    return set(re.findall(
        r"\b[a-z]*\d+[a-z0-9-]*\b",
        normalize(title)
    ))

def analyze(data):
    fields=data.get("fields",[])
    items=data.get("items",[])

    if len(fields)!=len(set(fields)):
        raise ValueError("duplicate fields")

    required={
        "id","sourceKey","title","price",
        "currency","category","seenAt"
    }

    if not required.issubset(fields):
        raise ValueError("missing catalog fields")

    categories=Counter()
    stores=Counter()
    exact=defaultdict(list)
    candidates=defaultdict(list)
    prices=[]
    anomalies=[]
    reclassified=0
    invalid=0
    stale=0
    now=time.time()/60

    for row in items:
        if not isinstance(row,list) or len(row)!=len(fields):
            invalid+=1
            continue

        x=dict(zip(fields,row))

        if not valid_price(x.get("price")):
            invalid+=1
            continue

        currency=str(x.get("currency") or "")

        if not re.fullmatch("[A-Z]{3}",currency):
            invalid+=1
            continue

        seen=number(x.get("seenAt"))

        if seen is None or seen>now+5:
            invalid+=1
            continue

        if now-seen>1440:
            stale+=1
            continue

        store=str(x.get("sourceKey") or "")
        title=str(x.get("title") or "")
        original=x.get("category") or "منوع"
        category=infer_category(title,original)

        if category!=original:
            reclassified+=1

        x["category"]=category

        if not store or not title:
            invalid+=1
            continue

        price=float(x["price"])

        categories[category]+=1
        stores[store]+=1

        prices.append((
            store,category,currency,price
        ))

        key=x.get("matchKey")

        if key:
            exact[(currency,str(key))].append(x)

        brand=normalize(x.get("brand"))
        tokens=model_tokens(title)

        if brand and tokens:
            for token in sorted(tokens)[:3]:
                group=(
                    currency,brand,category,token
                )

                bucket=candidates[group]

                if len(bucket)<80:
                    same_store=sum(
                        r["sourceKey"]==store for r in bucket
                    )

                    if same_store<12:
                        bucket.append(x)

        low=number(x.get("low30"))
        high=number(x.get("high30"))

        if low and high and 0<low<=high:
            if price<low*0.5 or price>high*2:
                anomalies.append({
                    "id":x["id"],
                    "store":store,
                    "price":price,
                    "low30":low,
                    "high30":high,
                    "status":"review_required"
                })

    comparisons=[]

    for key,rows in exact.items():
        unique={}

        for x in rows:
            store=x["sourceKey"]
            old=unique.get(store)

            if old is None or (
                x["seenAt"]>old["seenAt"]
            ):
                unique[store]=x

        if len(unique)<2:
            continue

        ordered=sorted(
            unique.values(),
            key=lambda x:float(x["price"])
        )

        comparisons.append({
            "currency":key[0],
            "matchKey":key[1],
            "stores":len(ordered),
            "lowest":float(ordered[0]["price"]),
            "highest":float(ordered[-1]["price"])
        })

    reviews=[]
    reviewed=set()
    attempts=0
    limit=100000

    ordered_groups=sorted(
        candidates.items(),
        key=lambda item:(
            -len({r["sourceKey"] for r in item[1]}),
            len(item[1])
        )
    )

    for group,rows in ordered_groups:
        if attempts>=limit:
            break

        for a,b in diverse_pairs(rows):
            if attempts>=limit:
                break

            pair=tuple(sorted([
                str(a["sourceKey"])+":"+str(a["id"]),
                str(b["sourceKey"])+":"+str(b["id"])
            ]))

            if pair in reviewed:
                continue

            reviewed.add(pair)

            if model_tokens(a["title"])!=model_tokens(b["title"]):
                continue

            attempts+=1

            score=token_sort_ratio(
                normalize(a["title"]),
                normalize(b["title"])
            )

            if score>=92:
                reviews.append({
                    "a":pair[0],
                    "b":pair[1],
                    "score":round(score,2),
                    "status":"candidate_only"
                })

    comparisons.sort(key=saving,reverse=True)

    analytics=[]

    if duckdb is not None:
        con=duckdb.connect(":memory:")

        con.execute("""
            CREATE TABLE prices(
              store VARCHAR,
              category VARCHAR,
              currency VARCHAR,
              price DOUBLE
            )
        """)

        if prices:
            con.executemany(
                "INSERT INTO prices VALUES (?,?,?,?)",
                prices
            )

        analytics=con.execute("""
            SELECT category,currency,
                   count(*) AS products,
                   median(price) AS median_price
            FROM prices
            GROUP BY category,currency
            ORDER BY products DESC
            LIMIT 100
        """).fetchall()

        con.close()

    else:
        grouped=defaultdict(list)

        for store,category,currency,price in prices:
            grouped[(category,currency)].append(price)

        analytics=[
            [category,currency,len(values),
             statistics.median(values)]
            for (category,currency),values
            in grouped.items()
        ]

        analytics.sort(
            key=lambda x:x[2],reverse=True
        )

    return {
        "engine":"OMEGA400",
        "generatedAt":datetime.now(timezone.utc).isoformat(),
        "matchingEngine":MATCH_ENGINE,
        "analyticsEngine":"DuckDB" if duckdb else "Python",
        "catalogRows":len(items),
        "intelligenceVersion":"OMEGA420",
        "reclassifiedRows":reclassified,
        "savingGroups":sum(
            saving(x)>0 for x in comparisons
        ),
        "freshValidRows":len(prices),
        "invalidRows":invalid,
        "staleRows":stale,
        "stores":len(stores),
        "unknownCategory":categories.get("منوع",0),
        "categories":dict(categories),
        "exactComparisonGroups":len(comparisons),
        "candidateMatches":len(reviews),
        "matchingAttempts":attempts,
        "priceAnomalies":len(anomalies),
        "comparisonSample":comparisons[:500],
        "matchReview":reviews[:500],
        "anomalyReview":anomalies[:500],
        "categoryAnalytics":analytics[:100],
        "forecastStatus":"not_trained",
        "publicationPolicy":"review_only"
    }

if __name__=="__main__":
    with open(sys.argv[1]) as f:
        data=json.load(f)

    result=analyze(data)

    with open(sys.argv[2],"w") as f:
        json.dump(
            result,f,indent=2,
            ensure_ascii=False,
            allow_nan=False
        )

    print(json.dumps({
        k:v for k,v in result.items()
        if not isinstance(v,(list,dict))
    },indent=2))
