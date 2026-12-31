"""Opt-in research lab and bounded external metadata discovery; never promotes."""
import argparse
import datetime as dt
import importlib.metadata as md
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .engine import NoRedirect
from .v6 import connect, sessions

LIMIT = 512 * 1024
SNAPSHOT = Path(__file__).with_name("technology_lab_20261230.json")
PACKAGES = ("numpy", "scipy", "pandas", "scikit-learn", "QuantLib", "river", "optuna")
CATALOG = {
    "arxiv": ("public_query", "https://info.arxiv.org/help/api/user-manual.html"),
    "semantic-scholar": ("public_query", "https://www.semanticscholar.org/product/api"),
    "pypi": ("exact_package", "https://docs.pypi.org/api/json/"),
    "osv": ("exact_package_version", "https://google.github.io/osv.dev/post-v1-query/"),
    "ecosystems": ("documented_reference", "https://docs.ecosyste.ms/docs/services/data-services/packages/"),
    "libraries.io": ("authorization_review", "https://libraries.io/api"),
    "product-hunt": ("authorization_review", "https://api.producthunt.com/v2/docs"),
    "alternativeto": ("manual_reference", "https://alternativeto.net/"),
    "researchgate": ("manual_reference", "https://www.researchgate.net/"),
    "ssrn": ("metadata_via_v2", "https://www.ssrn.com/"),
}
GUARD = {"research_only": True, "promotion_allowed": False, "execution_grade": False,
         "security_verified": False, "rights_verified": False}


class ResponseTooLarge(ValueError):
    """Bounded metadata response exceeded the configured cap."""


def request(source, query, version=None):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 160 or not query.isprintable():
        raise ValueError("invalid query")
    headers = {"User-Agent": "GhaziGlobalDiscovery/8.0 (metadata research)", "Accept": "application/json"}
    data = None
    if source == "arxiv":
        # Explicit plain text phrase, not caller-defined API syntax.
        if not re.fullmatch(r"[\w .+-]+", query):
            raise ValueError("plain arXiv query required")
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
            {"search_query": 'all:"' + query + '"', "start": 0, "max_results": 5})
        headers["Accept"] = "application/atom+xml"
    elif source == "semantic-scholar":
        url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(
            {"query": query, "limit": 5, "fields": "title,year,paperId,externalIds"})
    elif source in ("pypi", "osv"):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", query):
            raise ValueError("exact package required")
        if source == "osv" or version is not None:
            if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+!_-]{0,79}", version):
                raise ValueError("exact version required")
        if source == "pypi":
            release = "/" + urllib.parse.quote(version, safe="") if version is not None else ""
            url = "https://pypi.org/pypi/" + query + release + "/json"
        else:
            url = "https://api.osv.dev/v1/query"
            data = json.dumps({"package": {"name": query, "ecosystem": "PyPI"}, "version": version}).encode()
            headers["Content-Type"] = "application/json"
    else:
        raise ValueError("unsupported automated source")
    return urllib.request.Request(url, data=data, headers=headers)


def fetch(req):
    # No cross-origin redirects, no installed provider credentials, no pagination.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=12) as response:
        raw = response.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ResponseTooLarge("response too large")
    return raw


def short(value):
    return " ".join(value.split())[:240] if isinstance(value, str) else None


def parse(source, raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError("invalid response")
    if source == "arxiv":
        # UTF-8 only to ensure the declaration checks cannot be bypassed.
        xml = raw.decode("utf-8")
        if "\x00" in xml or re.search(r"<!\s*(DOCTYPE|ENTITY)", xml, re.I):
            raise ValueError("unsafe XML")
        root = ET.fromstring(xml)
        atom = "{http://www.w3.org/2005/Atom}"
        if root.tag != atom + "feed":
            raise ValueError("invalid feed")
        return [{"title": short(e.findtext(atom + "title")),
                 "id": short(e.findtext(atom + "id")), "license": "unknown"}
                for e in root.findall(atom + "entry")[:5]]
    obj = json.loads(raw)
    if source == "semantic-scholar":
        return [{"title": short(r.get("title")), "id": short(r.get("paperId")), "license": "unknown"}
                for r in obj["data"][:5] if isinstance(r, dict)]
    if source == "pypi":
        i = obj["info"]
        return [{"name": short(i.get("name")), "version": short(i.get("version")),
                 "license_claim": short(i.get("license_expression") or i.get("license")),
                 "declared_requirements": len(i.get("requires_dist") or [])}]
    if source == "osv":
        if not isinstance(obj, dict) or set(obj) - {"vulns", "next_page_token"}:
            raise ValueError("unexpected OSV schema")
        records = obj.get("vulns", [])
        if not isinstance(records, list) or obj.get("next_page_token") or len(records) > 100:
            raise ValueError("incomplete OSV response")
        if any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in records):
            raise ValueError("invalid OSV record")
        return [{"id": short(r.get("id")), "summary": short(r.get("summary"))} for r in records]
    raise ValueError("unsupported response")


def discover(source, query, version=None, transport=fetch):
    req = request(source, query, version)
    try:
        records = parse(source, transport(req))
        return {**GUARD, "source": source, "status": "ok_metadata", "records": records,
                "no_findings_is_not_security_clearance": True}
    except urllib.error.HTTPError as exc:
        result = {**GUARD, "source": source, "status": "http_error", "http": exc.code, "records": []}
        if exc.code == 429:
            result["reason"] = "rate_limited"
            result["automatic_retry"] = False
            retry = exc.headers.get("Retry-After", "") if exc.headers else ""
            if isinstance(retry, str) and re.fullmatch(r"[0-9]{1,9}", retry):
                result["retry_after_seconds"] = int(retry)
        return result
    except ResponseTooLarge:
        return {**GUARD, "source": source, "status": "unavailable_or_invalid",
                "reason": "response_too_large", "records": []}
    except OSError:
        return {**GUARD, "source": source, "status": "unavailable_or_invalid",
                "reason": "transport_error", "records": []}
    except (ValueError, TypeError, AttributeError, KeyError, ET.ParseError, RecursionError):
        return {**GUARD, "source": source, "status": "unavailable_or_invalid",
                "reason": "invalid_payload", "records": []}


def inventory():
    result = {}
    for name in PACKAGES:
        try:
            d = md.distribution(name)
            result[name] = {"version": d.version,
                            "license_expression": d.metadata.get("License-Expression"),
                            "license_classifiers": [s for s in d.metadata.get_all("Classifier", []) if "License" in s],
                            "declared_requirements": len(d.requires or []),
                            "status": "installed_metadata_only"}
        except md.PackageNotFoundError:
            result[name] = {"status": "not_installed"}
    return result


def black_scholes(cdf, s, k, t, rate, sigma):
    d1 = (math.log(s/k) + (rate + sigma*sigma/2)*t)/(sigma*math.sqrt(t))
    d2 = d1 - sigma*math.sqrt(t)
    return s*cdf(d1) - k*math.exp(-rate*t)*cdf(d2)


def feature_rows(groups, width):
    if width not in (5, 15):
        raise ValueError("width")
    out = {}
    step = dt.timedelta(minutes=width)
    for day, kind, bars in groups:
        if kind != "stock" or day in out:
            raise ValueError("unique stock sessions only")
        rows = []
        for a, b, c, future in zip(bars, bars[1:], bars[2:], bars[3:]):
            if any(y[0]-x[0] != step for x, y in zip((a,b,c),(b,c,future))):
                continue
            if not all(math.isfinite(z) for row in (a,b,c,future) for z in row[1:]):
                continue
            if min(a[4], b[4], c[1], future[1]) <= 0 or min(a[5], b[5], c[5]) < 0:
                continue
            x = [b[4]/a[4]-1, c[4]/b[4]-1, (c[2]-c[3])/c[1],
                 math.log1p(c[5])-math.log1p((a[5]+b[5])/2)]
            rows.append((x, int(future[4] > future[1])))
        out[day] = rows
    return out


def model_benchmark(groups, width):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    days = feature_rows(groups, width)
    keys = sorted(days)
    folds = []
    squared, baseline, count = 0.0, 0.0, 0
    for i in range(5, len(keys)-1, 2):
        train_keys, test_keys = keys[i-5:i], keys[i:i+2]
        train = [r for day in train_keys for r in days[day]]
        test = [r for day in test_keys for r in days[day]]
        if len(train) < 30 or len({y for _, y in train}) < 2 or not test:
            continue
        x, y = zip(*train)
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        model.fit(x, y)
        tx, ty = zip(*test)
        pred = model.predict_proba(tx)[:, 1]
        prior = sum(y)/len(y)
        squared += sum((float(p)-v)**2 for p,v in zip(pred,ty))
        baseline += sum((prior-v)**2 for v in ty)
        count += len(test)
        folds.append({"train_days": train_keys, "test_days": test_keys, "observations": len(test)})
    return {**GUARD, "folds": folds, "holdout_observations": count,
            "brier_model": squared/count if count else None,
            "brier_train_prior": baseline/count if count else None,
            "empirically_validated": False, "profitability_validated": False}


def synthetic_groups():
    result = []
    for j in range(9):
        day = dt.date(2025, 1, 1) + dt.timedelta(days=j)
        start = dt.datetime.combine(day, dt.time(14, 30), dt.timezone.utc)
        bars = []
        for i in range(30):
            o = 100 + math.sin(i+j)
            c = o + 0.2*math.sin(i*2+j)
            bars.append((start+dt.timedelta(minutes=5*i), o, max(o,c)+0.1, min(o,c)-0.1, c, 100+i))
        result.append((day.isoformat(), "stock", bars))
    return result


def lab():
    result = {"inventory": inventory(), "checks": {}, **GUARD}
    for name in ("numpy", "scipy", "pandas", "scikit-learn"):
        try:
            if name == "numpy":
                import numpy as np
                ok = math.isclose(float(np.mean([1,2,3,4])), 2.5)
            elif name == "scipy":
                from scipy.stats import norm
                a = black_scholes(norm.cdf,100,100,0.25,0.04,0.2)
                b = black_scholes(lambda x: 0.5*math.erfc(-x/math.sqrt(2)),100,100,0.25,0.04,0.2)
                ok = math.isclose(a,b,abs_tol=1e-10)
            elif name == "pandas":
                import pandas as pd
                a = pd.Series([1,2,3,4]).groupby([0,0,1,1]).sum().tolist()
                ok = a == [3,7]
            else:
                benchmark = model_benchmark(synthetic_groups(), 5)
                ok = benchmark["holdout_observations"] > 0 and 0 <= benchmark["brier_model"] <= 1
            result["checks"][name] = "synthetic_pass" if ok else "failed"
        except ImportError:
            result["checks"][name] = "unavailable"
        except Exception:
            result["checks"][name] = "failed"
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--snapshot", action="store_true")
    m.add_argument("--lab", action="store_true")
    m.add_argument("--catalog", action="store_true")
    m.add_argument("--query")
    m.add_argument("--db")
    p.add_argument("--source")
    p.add_argument("--feed")
    p.add_argument("--symbol")
    p.add_argument("--version")
    a = p.parse_args()
    if a.snapshot:
        result = json.loads(SNAPSHOT.read_text())
    elif a.catalog:
        result = {**GUARD, "catalog": CATALOG}
    elif a.lab:
        result = lab()
    elif a.query:
        try:
            result = discover(a.source, a.query, a.version)
        except ValueError:
            p.error("invalid source/query/version")
    else:
        if not all((a.source,a.feed,a.symbol)):
            p.error("archive source/feed/symbol needed")
        try:
            with connect(a.db) as conn:
                result = {str(w): model_benchmark(sessions(conn,a.source,a.feed,a.symbol,w),w) for w in (5,15)}
        except (ImportError, ValueError, OSError):
            p.error("invalid archive or optional dependencies unavailable")
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
