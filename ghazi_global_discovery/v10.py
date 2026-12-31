"""Bounded metadata-only discovery. No package installs or trading decisions."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import json
import platform
import sqlite3
import sys
import sysconfig
import time
import urllib.error
import urllib.parse
import urllib.request

from . import v2, v8, v9

PACKAGES = v8.PACKAGES + ("lightgbm","xgboost","catboost","statsmodels","torch",
                          "polars","duckdb","vectorbt","backtrader","pyqlib")
# Metadata probes only. These versions are not an installation manifest.
TARGETS = dict(zip(PACKAGES, ("2.3.5","1.17.0","2.2.3","1.8.0","1.40","0.22.0","5.1.0",
                              "4.7.0","3.5.0","1.2.8","0.14.5","2.9.1","1.35.2","1.4.2",
                              "1.2.3","1.9.78.123","0.9.7")))
TOPICS = ("market microstructure", "order flow", "liquidity imbalance", "volume profile",
          "opening range breakout", "volume weighted average price", "gamma exposure",
          "options pricing", "implied volatility", "volatility surface", "0DTE options",
          "institutional liquidity", "regime detection", "market breadth", "time series forecasting")
ENDPOINTS = {
    "npm": ("https://registry.npmjs.org/-/v1/search?text=options%20pricing&size=3","objects"),
    "openml": ("https://www.openml.org/api/v1/json/data/list/limit/3","data.dataset"),
    "figshare": ("https://api.figshare.com/v2/articles?page_size=3&order=published_date",""),
    "dataverse": ("https://dataverse.harvard.edu/api/search?q=options%20pricing&type=dataset&per_page=3","data.items"),
    "osf": ("https://api.osf.io/v2/registrations/?filter%5Btitle%5D=volatility","data"),
    "openreview": ("https://api2.openreview.net/notes/search?term=volatility&limit=3","notes"),
    "deps.dev": ("https://api.deps.dev/v3/systems/PYPI/packages/numpy","versions"),
    "conda-forge": ("https://api.anaconda.org/package/conda-forge/quantlib","versions"),
    "software-heritage": ("https://archive.softwareheritage.org/api/1/origin/search/QuantLib/?limit=3",""),
}


def device():
    return dict(python=sys.version.split()[0], machine=platform.machine(),
                platform=sysconfig.get_platform(), abi=sysconfig.get_config_var("SOABI"),
                packages={p:v9.wheel_evidence(p) for p in PACKAGES}, fallback="stdlib",
                **v8.GUARD)


def retry_after(value, now):
    try:
        return max(0,int(value))
    except (ValueError,TypeError):
        try:
            return max(0,parsedate_to_datetime(value).timestamp()-now)
        except (TypeError,ValueError,OverflowError):
            return 0


class Gate:
    """Cache normalized results locally. A throttle blocks all queries on that host."""
    def __init__(self, path=":memory:", transport=v8.fetch):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS memo(k TEXT PRIMARY KEY, until REAL, result TEXT)")
        self.transport = transport

    def get(self, req, decode):
        if req.has_header("Authorization"):
            raise ValueError("public metadata only")
        host = urllib.parse.urlsplit(req.full_url).hostname
        key = req.full_url + str(req.data)
        now = time.time()
        with self.db:
            hit = self.db.execute("SELECT result FROM memo WHERE k IN (?,?) AND until>?",
                                  (host,key,now)).fetchone()
            if hit:
                return dict(json.loads(hit[0]),cached=True)
            ttl = 86400
            try:
                rows = decode(self.transport(req))
                result = dict(status="metadata" if rows else "empty", count=len(rows), sample=rows[:5])
            except urllib.error.HTTPError as e:
                result = dict(status="http_error", http=e.code)
                ttl = max(3600,retry_after((e.headers or {}).get("Retry-After"),now))
                if e.code in (401,403,429,503) or ttl > 3600:
                    key = host
                e.close()
            except (OSError,http.client.HTTPException):
                result,ttl,key = dict(status="transport_error"),900,host
            except (ValueError,KeyError,TypeError,IndexError,AttributeError,RecursionError):
                result,ttl = dict(status="schema_or_size"),3600
            result["observed_utc"] = datetime.fromtimestamp(now,timezone.utc).isoformat()
            self.db.execute("REPLACE INTO memo VALUES (?,?,?)",(key,now+ttl,json.dumps(result)))
            return result


def codeberg_transport(gate):
    """Keep weekly Codeberg requests to one per query and respect host cooldown."""
    from .engine import SOURCES, read_json
    def read(url):
        if not url.startswith(SOURCES["codeberg"][0]+"?"):
            return read_json(url)
        req = urllib.request.Request(url,headers={"User-Agent":"GhaziDiscovery/10"})
        def decode(raw):
            rows = json.loads(raw)["data"]
            if not isinstance(rows,list):
                raise ValueError
            return [{k:v for k,v in row.items() if k in (
                "name","full_name","html_url","description","license","updated_at",
                "archived","disabled","stars_count","private")} for row in rows[:5]]
        result = gate.get(req,decode)
        if "http" in result:
            raise urllib.error.HTTPError(url,result["http"],"backoff",{},None)
        if "sample" not in result:
            raise ValueError("Codeberg unavailable")
        return {"data":result["sample"]}
    return read


def sample(raw, path):
    obj = json.loads(raw)
    for part in path.split(".") if path else []:
        obj = obj[part]
    if not isinstance(obj,list):
        raise ValueError
    out = []
    for item in obj[:3]:
        if isinstance(item,dict):
            item = item.get("package",item)
            item = next((item[k] for k in ("title","name","id","url","versionKey") if k in item),None)
        if item is None:
            raise ValueError
        out.append(str(item)[:160])
    return out


def probe(gate, topics=TOPICS, cooldown=False):
    out = {}
    for label,(url,path) in ENDPOINTS.items():
        req = urllib.request.Request(url,headers={"User-Agent":"GhaziDiscovery/10","Accept":"application/json"})
        out[label] = gate.get(req,lambda raw:sample(raw,path))
    for src in ("gitee","gitea","forgejo","radicle","launchpad","gitcode","sourcehut"):
        try:
            req = v2.plan(src,"quantlib",3,env={})
            v2.validate_request(req)
            out[src] = gate.get(req,lambda raw:sample(raw,"data" if src in ("gitea","forgejo")
                                                       else "entries" if src=="launchpad" else ""))
        except v2.ConfigurationRequired:
            out[src] = {"status":"configuration_required"}
    for src,term in (("datacite","options pricing"),("ecosystems","numpy")):
        req = v9.request(src,term)
        if src == "datacite":
            req = urllib.request.Request("https://api.datacite.org/dois?query=options%20pricing&page%5Bsize%5D=1&fields%5Bdois%5D=doi,titles",
                                         headers={"User-Agent":"GhaziDiscovery/10","Accept":"application/json"})
        out[src] = gate.get(req,lambda raw:v9.parse(src,term,raw))
    src = "semantic-scholar"
    out[src] = ({"status":"cooldown"} if cooldown else
                gate.get(v8.request(src,"limit order book imbalance"),lambda raw:v8.parse(src,raw)))
    for term in topics:
        url = "https://api.crossref.org/works?" + urllib.parse.urlencode(
            {"query.title":{"volume profile":"volume profile financial trading stocks",
                            "gamma exposure":"dealer gamma stock options hedging"}.get(term,term),"rows":2,"select":"DOI,title"})
        req = urllib.request.Request(url,headers={"User-Agent":"GhaziDiscovery/10"})
        result = gate.get(req,lambda raw:[{"doi":r["DOI"],"title":r["title"][0][:160]}
                                          for r in json.loads(raw)["message"]["items"]])
        out["research/"+term] = result
        if result["status"] in ("http_error","transport_error"):
            break
        if not result.get("cached"):
            time.sleep(2)
    return out


def inventory(gate):
    results = {}
    for name in PACKAGES:
        version = v9.wheel_evidence(name).get("version")
        target = version or TARGETS[name]
        release = gate.get(v8.request("pypi",name,target),lambda raw:v8.parse("pypi",raw))
        row = dict(release=release,installed=version,target=target,approved=False)
        if release.get("count")==1:
            pkg = release["sample"][0]
            if v9.package_key(pkg["name"]) == v9.package_key(name) and pkg["version"] and (
                    pkg["version"] == target):
                row["advisories"] = gate.get(v8.request("osv",name,pkg["version"]),
                                             lambda raw:v8.parse("osv",raw))
        results[name] = row
        time.sleep(1)
    return results


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--cache",default=":memory:")
    cli.add_argument("--probe",action="store_true")
    cli.add_argument("--inventory",action="store_true")
    cli.add_argument("--cooldown",action="store_true")
    args = cli.parse_args()
    gate = Gate(args.cache)
    report = device()
    if args.probe:
        report["metadata"] = probe(gate,cooldown=args.cooldown)
    if args.inventory:
        report["inventory"] = inventory(gate)
    print(json.dumps(report,ensure_ascii=True))
