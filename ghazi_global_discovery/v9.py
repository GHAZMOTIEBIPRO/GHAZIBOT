"""Reusable research evidence lab with dependency-free baseline; no execution."""
import argparse
import importlib.metadata as md
import json
import math
import platform
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .v8 import GUARD, PACKAGES, ResponseTooLarge, black_scholes, discover, fetch, feature_rows, lab, short
from .v6 import connect, sessions

SNAPSHOT = Path(__file__).with_name("adoption_lab_20261230.json")
NEW = {"datacite": "https://support.datacite.org/docs/rest-api",
       "ecosystems": "https://docs.ecosyste.ms/docs/guides/first-api-call/"}


def package_key(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name):
        raise ValueError("exact package name required")
    return re.sub(r"[-_.]+", "-", name).lower()


def request(source, query):
    if source == "datacite":
        if not isinstance(query, str) or not re.fullmatch(r"[\w .+-]{1,120}", query) or not query.strip():
            raise ValueError("plain research phrase required")
        url = "https://api.datacite.org/dois?" + urllib.parse.urlencode(
            {"query": '"' + query + '"', "page[size]": 5})
    elif source == "ecosystems":
        url = "https://packages.ecosyste.ms/api/v1/packages/lookup?" + urllib.parse.urlencode(
            {"ecosystem": "pypi", "name": package_key(query)})
    else:
        raise ValueError("unknown source")
    return urllib.request.Request(url, headers={"User-Agent": "GhaziGlobalDiscovery/9.0",
                                                "Accept": "application/json"})


def parse(source, query, raw):
    if not isinstance(raw, bytes) or len(raw) > 512 * 1024:
        raise ValueError("bounded response")
    obj = json.loads(raw)
    rows = []
    if source == "datacite":
        data = obj["data"]
        if not isinstance(data, list):
            raise ValueError("invalid DataCite response")
        for item in data[:5]:
            a = item["attributes"]
            doi = a.get("doi")
            titles = a.get("titles") or []
            if not isinstance(doi, str) or not doi.startswith("10.") or not titles:
                continue
            rows.append({"id": short(doi), "title": short(titles[0].get("title")),
                         "license": "unknown", "rights_metadata_only": True})
    elif source == "ecosystems":
        if not isinstance(obj, list):
            raise ValueError("invalid ecosystem response")
        for item in obj[:5]:
            if item.get("ecosystem") != "pypi" or package_key(item.get("name")) != package_key(query):
                continue
            rows.append({"name": short(item["name"]), "ecosystem": "pypi",
                         "latest_release_claim": short(item.get("latest_release_number")),
                         "license_claim": short(item.get("licenses")),
                         "independent_security_clearance": False})
    else:
        raise ValueError("unknown source")
    return rows


def lookup(source, query, transport=fetch):
    req = request(source, query)
    try:
        return {**GUARD, "source": source, "status": "ok_metadata", "records": parse(source, query, transport(req))}
    except urllib.error.HTTPError as exc:
        return {**GUARD, "source": source, "status": "http_error", "http": exc.code,
                "automatic_retry": False, "records": []}
    except ResponseTooLarge:
        reason = "response_too_large"
    except OSError:
        reason = "transport_error"
    except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
        reason = "invalid_payload"
    return {**GUARD, "source": source, "status": "unavailable_or_invalid", "reason": reason, "records": []}


def wheel_evidence(name):
    """Compare installed metadata to packaging's tag set, not native ABI clearance."""
    package_key(name)
    try:
        d = md.distribution(name)
    except md.PackageNotFoundError:
        return {"status": "not_installed"}
    result = {"version": d.version, "status": "installed_metadata_only", "native_abi_verified": False}
    wheel = d.read_text("WHEEL")
    if not wheel:
        result["tag_status"] = "wheel_metadata_missing"
        return result
    tags = [line[5:].strip() for line in wheel.splitlines() if line.startswith("Tag: ")]
    if not tags or len(tags) > 128 or any(len(t) > 160 for t in tags):
        result["tag_status"] = "wheel_tags_unavailable"
        return result
    result["wheel_tags"] = tags
    try:
        from packaging.tags import parse_tag, sys_tags
        supported = set(sys_tags())
        declared = set()
        for tag in tags:
            declared.update(parse_tag(tag))
        result["tag_status"] = "tag_match_only" if declared & supported else "tag_mismatch"
    except (ImportError, ValueError, TypeError):
        result["tag_status"] = "tag_comparison_unavailable"
    return result


def audit_package(name, version, transport=fetch):
    """One bounded request per service; metadata agreement is not adoption."""
    package_key(name)
    pypi = discover("pypi", name, version, transport=transport)
    osv = discover("osv", name, version, transport=transport)
    ecosystem = lookup("ecosystems", name, transport=transport)
    identity = False
    if pypi["status"] == "ok_metadata" and len(pypi["records"]) == 1:
        r = pypi["records"][0]
        try:
            identity = package_key(r.get("name")) == package_key(name) and r.get("version") == version
        except ValueError:
            pass
    if not identity:
        disposition = "identity_unverified"
    elif osv["status"] != "ok_metadata":
        disposition = "advisory_lookup_unverified"
    elif osv["records"]:
        disposition = "reported_advisories_require_review"
    else:
        disposition = "manual_review_required"
    return {**GUARD, "name": name, "version": version, "identity_metadata_match": identity,
            "disposition": disposition, "sources": [pypi, osv, ecosystem],
            "no_auto_install": True, "no_findings_is_not_security_clearance": True}


def sigmoid(x):
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    y = math.exp(x)
    return y / (1 + y)


def fit(train):
    """Deterministic L2 logistic baseline using training-only scaling."""
    cols = list(zip(*(x for x, _ in train)))
    means = [sum(c)/len(c) for c in cols]
    scales = [math.sqrt(sum((v-m)**2 for v in c)/len(c)) or 1.0 for c, m in zip(cols, means)]
    def transform(x):
        return [1.0] + [(v-m)/s for v,m,s in zip(x,means,scales)]
    rows = [(transform(x),y) for x,y in train]
    w = [0.0]*(len(cols)+1)
    for _ in range(200):
        gradient = [0.0]*len(w)
        for x,y in rows:
            err = sigmoid(sum(a*b for a,b in zip(w,x)))-y
            for j,z in enumerate(x):
                gradient[j] += err*z
        for j in range(len(w)):
            w[j] -= 0.15*(gradient[j]/len(rows)+(0.01*w[j] if j else 0))
    def predict(x):
        return sigmoid(sum(a*b for a,b in zip(w,transform(x))))
    return predict


def baseline(groups, width):
    days = feature_rows(groups, width)
    keys = sorted(days)
    folds, n, model, prior = [], 0, 0.0, 0.0
    for i in range(5,len(keys)-1,2):
        training, testing = keys[i-5:i], keys[i:i+2]
        train = [r for d in training for r in days[d]]
        test = [r for d in testing for r in days[d]]
        if len(train)<30 or len({y for _,y in train})<2 or not test:
            continue
        predict = fit(train)
        p = sum(y for _,y in train)/len(train)
        model += sum((predict(x)-y)**2 for x,y in test)
        prior += sum((p-y)**2 for _,y in test)
        n += len(test)
        folds.append({"train_days":training,"test_days":testing,"observations":len(test)})
    return {**GUARD, "method":"stdlib_logistic_l2", "folds":folds,"holdout_observations":n,
            "brier_model":model/n if n else None,"brier_train_prior":prior/n if n else None,
            "empirically_validated":False,"profitability_validated":False}


def price(s,k,t,r,sigma):
    if not all(math.isfinite(v) for v in (s,k,t,r,sigma)) or min(s,k,t,sigma)<=0:
        raise ValueError("positive finite pricing inputs required")
    return black_scholes(lambda x: 0.5*math.erfc(-x/math.sqrt(2)),s,k,t,r,sigma)


def implied_vol(s,k,t,r,target):
    if not math.isfinite(target):
        raise ValueError("finite target required")
    lo,hi = 1e-5,5.0
    if not price(s,k,t,r,lo)<target<price(s,k,t,r,hi):
        raise ValueError("target outside solver range")
    for _ in range(80):
        mid=(lo+hi)/2
        if price(s,k,t,r,mid)<target:
            lo=mid
        else:
            hi=mid
    return (lo+hi)/2


def numerical_smoke():
    from .v8 import synthetic_groups
    b=baseline(synthetic_groups(),5)
    vol=implied_vol(100,105,0.25,0.04,price(100,105,0.25,0.04,0.3))
    return {**GUARD, "volatility_roundtrip_error":abs(vol-0.3),
            "stdlib_synthetic_holdout":b["holdout_observations"],
            "synthetic_model_brier":b["brier_model"],
            "pricing_scope":"European model synthetic only; no option quote or fill validation"}


def extension_checks():
    """Opt-in bounded smoke tests for already installed optional libraries."""
    results = {}
    for name in ("QuantLib","river","optuna"):
        try:
            md.distribution(name)
        except md.PackageNotFoundError:
            results[name] = "not_installed"
            continue
        try:
            if name == "QuantLib":
                import QuantLib as ql
                value = ql.BlackCalculator(ql.PlainVanillaPayoff(ql.Option.Call,100),
                                           100,0.2,1.0).value()
                ok = math.isclose(value,price(100,100,1,0,0.2),abs_tol=1e-8)
            elif name == "river":
                from river import linear_model
                model = linear_model.LogisticRegression()
                model.learn_one({"x":1.0},True)
                prediction = model.predict_proba_one({"x":1.0})
                ok = bool(prediction) and all(math.isfinite(v) and 0<=v<=1 for v in prediction.values())
            else:
                import optuna
                study = optuna.create_study(sampler=optuna.samplers.RandomSampler(seed=7))
                study.optimize(lambda trial:(trial.suggest_float("x",-1.0,1.0)-0.25)**2,
                               n_trials=3, show_progress_bar=False)
                ok = len(study.trials)==3 and math.isfinite(study.best_value)
            results[name] = "synthetic_pass" if ok else "failed"
        except Exception:
            results[name] = "failed_or_incompatible"
    return results


def report():
    return {**GUARD, "platform":platform.system(), "machine":platform.machine(),
            "python":platform.python_version(), "packages":{n:wheel_evidence(n) for n in PACKAGES},
            "numerical":numerical_smoke(), "optional_lab":lab(), "extension_checks":extension_checks()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument("--snapshot",action="store_true")
    m.add_argument("--report",action="store_true")
    m.add_argument("--query")
    m.add_argument("--package")
    m.add_argument("--db")
    p.add_argument("--source")
    p.add_argument("--version")
    p.add_argument("--feed")
    p.add_argument("--symbol")
    a=p.parse_args()
    try:
        if a.snapshot:
            r=json.loads(SNAPSHOT.read_text())
        elif a.report:
            r=report()
        elif a.query:
            r=lookup(a.source,a.query)
        elif a.package:
            if not a.version:
                raise ValueError("version required")
            r=audit_package(a.package,a.version)
        else:
            if not all((a.source,a.feed,a.symbol)):
                raise ValueError("archive scope required")
            with connect(a.db) as conn:
                r={str(w):baseline(sessions(conn,a.source,a.feed,a.symbol,w),w) for w in (5,15)}
    except (ValueError,OSError):
        p.error("invalid input or unavailable archive")
    print(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
