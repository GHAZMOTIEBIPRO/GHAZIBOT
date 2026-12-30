"""Metadata-only cross-platform discovery, using Python's standard library."""
import argparse
import datetime as dt
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

MAX_BYTES = 4 * 1024 * 1024
SOURCES = {
    "github": ("https://api.github.com/search/repositories", "q", "per_page"),
    "gitlab": ("https://gitlab.com/api/v4/projects", "search", "per_page"),
    "codeberg": ("https://codeberg.org/api/v1/repos/search", "q", "limit"),
    "huggingface-models": ("https://huggingface.co/api/models", "search", "limit"),
    "huggingface-datasets": ("https://huggingface.co/api/datasets", "search", "limit"),
    "zenodo": ("https://zenodo.org/api/records", "q", "size"),
    "openalex": ("https://api.openalex.org/works", "search", "per_page"),
    "crossref": ("https://api.crossref.org/works", "query", "rows"),
}
PROFILES = {
    "master": ["stock market data", "options historical", "market microstructure"],
    "assistant": ["local language model", "retrieval augmented generation"],
    "deals": ["price comparison", "product classification"],
    "legal": ["Arabic legal document retrieval", "Arabic OCR"],
}
CHECKS = ("provenance", "license", "security", "compatibility", "utility")
PERMISSIVE = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "CC0-1.0", "CC-BY-4.0"}
PIN = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
MAX_TEXT = 1000
ORIGIN_HOSTS = {"github.com", "gitlab.com", "codeberg.org", "huggingface.co",
                "zenodo.org", "doi.org", "dx.doi.org", "openalex.org"}


HOSTS = {"github": {"github.com"}, "gitlab": {"gitlab.com"}, "codeberg": {"codeberg.org"},
         "huggingface-models": {"huggingface.co"}, "huggingface-datasets": {"huggingface.co"},
         "zenodo": {"zenodo.org", "doi.org", "dx.doi.org"},
         "openalex": {"openalex.org", "doi.org", "dx.doi.org"}, "crossref": {"doi.org", "dx.doi.org"}}


# V2 origins: exact hosts only, never arbitrary private network targets.
HOSTS.update({
    "gitee": {"gitee.com"}, "gitcode": {"gitcode.com", "atomgit.com"},
    "sourceforge": {"sourceforge.net"}, "bitbucket": {"bitbucket.org"},
    "gitea": {"gitea.com"}, "forgejo": {"code.forgejo.org"},
    "sourcehut": {"git.sr.ht"}, "launchpad": {"launchpad.net"},
    "radicle": {"radicle.network"}, "azure-devops": {"dev.azure.com"},
})
ORIGIN_HOSTS.update(host for hosts in HOSTS.values() for host in hosts)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Reject all redirects instead of following unexpected network targets."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect denied", headers, None)


def read_json(url, timeout=10):
    if not any(url.startswith(endpoint + "?") for endpoint, _, _ in SOURCES.values()):
        raise ValueError("unlisted endpoint")
    req = urllib.request.Request(url, headers={
        "User-Agent": "GhaziGlobalDiscovery/1.0 (metadata-only)",
        "Accept": "application/json",
    })
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(req, timeout=timeout) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("response exceeds limit")
        return json.loads(body)


def _clean(value):
    return str(value or "")[:MAX_TEXT]


def _dict(value):
    return value if isinstance(value, dict) else {}


def _link(value):
    if not isinstance(value, str) or len(value) > MAX_TEXT or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        return ""
    try:
        parsed = urllib.parse.urlsplit(value)
        if (parsed.scheme == "https" and parsed.hostname in ORIGIN_HOSTS
                and not parsed.username and not parsed.password and parsed.port in (None, 443)):
            return value
    except ValueError:
        pass
    return ""


def normalize(source, item):
    """Untrusted metadata only; never grants data/code usage rights."""
    if not isinstance(item, dict):
        raise ValueError("invalid result")
    meta = _dict(item.get("metadata"))
    license_value = item.get("license")
    kind = "code"
    if source.startswith("huggingface"):
        kind = "model" if source.endswith("models") else "dataset"
        slug = item.get("id")
        url = "https://huggingface.co/" + ("datasets/" if kind == "dataset" else "") + urllib.parse.quote(_clean(slug), safe="/")
        name = slug
        license_value = next((tag.split(":", 1)[1] for tag in (item.get("tags") or []) if isinstance(tag, str) and tag.startswith("license:")), "")
        description = ""
    elif source == "zenodo":
        kind = "dataset_or_research"
        name, url = meta.get("title"), item.get("doi_url") or item.get("html_url")
        license_value = meta.get("license")
        description = ""
    elif source == "openalex":
        kind = "research"
        name, url = item.get("display_name"), item.get("doi") or item.get("id")
        license_value = _dict(item.get("primary_location")).get("license")
        description = ""
    elif source == "crossref":
        kind = "research"
        titles = item.get("title")
        name = titles[0] if isinstance(titles, list) and titles else ""
        url = item.get("URL")
        license_value = ""
        description = ""
    else:
        name = item.get("full_name") or item.get("path_with_namespace") or item.get("name")
        url = item.get("html_url") or item.get("web_url")
        description = item.get("description")
    if isinstance(license_value, dict):
        license_value = license_value.get("spdx_id") or license_value.get("id") or license_value.get("key")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("missing name")
    return {
        "source": source, "kind": kind, "name": _clean(name), "url": _link(url),
        "description": _clean(description), "declared_license": _clean(license_value),
        "archived": item.get("archived") is True or item.get("disabled") is True,
        "last_activity": _clean(item.get("pushed_at") or item.get("last_activity_at") or item.get("lastModified") or item.get("updated_at") or item.get("updated_on")),
        "asset_scope": "unknown", "status": "quarantined", "execution_grade": False,
    }


def discover(source, query, limit=5, transport=read_json):
    if source not in SOURCES or not isinstance(limit, int) or not 1 <= limit <= 20:
        raise ValueError("unsupported source or limit")
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("query must contain 1–200 characters")
    endpoint, query_key, limit_key = SOURCES[source]
    params = {query_key: query, limit_key: limit}
    if source == "gitlab":
        params.update(visibility="public", simple="true")
    payload = transport(endpoint + "?" + urllib.parse.urlencode(params))
    if source == "github":
        payload = _dict(payload).get("items")
    elif source == "codeberg":
        payload = _dict(payload).get("data")
    elif source == "zenodo":
        payload = _dict(_dict(payload).get("hits")).get("hits")
    elif source == "openalex":
        payload = _dict(payload).get("results")
    elif source == "crossref":
        payload = _dict(_dict(payload).get("message")).get("items")
    if not isinstance(payload, list):
        raise ValueError("unexpected response schema")
    valid = []
    for item in payload[:limit]:
        try:
            valid.append(normalize(source, item))
        except (TypeError, ValueError):
            continue
    if payload and not valid:
        raise ValueError("no valid metadata records")
    return valid


def scan(query, sources, limit=5, transport=read_json):
    records, runs, seen = [], [], set()
    for source in dict.fromkeys(sources):
        try:
            found = discover(source, query, limit, transport)
            for candidate in found:
                key = (candidate["kind"], candidate["url"] or (source, candidate["name"]))
                if key not in seen:
                    seen.add(key)
                    records.append(candidate)
            runs.append({"source": source, "status": "ok", "count": len(found)})
        except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException, RecursionError) as exc:
            runs.append({"source": source, "status": "error", "error_type": type(exc).__name__,
                         "http_status": getattr(exc, "code", None)})
    return {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "query": query, "runs": runs, "candidates": records,
            "approved": 0, "execution_grade": False}


def review_gate(candidate, revision, evidence):
    """Review eligibility only, not a merge authority. Evidence is human-attested."""
    reasons = []
    candidate = _dict(candidate)
    source = candidate.get("source")
    if candidate.get("archived") or not _link(candidate.get("url")):
        reasons.append("archived_or_missing_origin")
    elif not isinstance(source, str) or urllib.parse.urlsplit(candidate["url"]).hostname not in HOSTS.get(source, set()):
        reasons.append("origin_mismatch")
    if not isinstance(candidate.get("kind"), str) or candidate.get("kind") not in {"code", "model", "dataset", "dataset_or_research", "research"}:
        reasons.append("unknown_kind")
    if not isinstance(revision, str) or not PIN.fullmatch(revision):
        reasons.append("missing_immutable_revision")
    for check in CHECKS:
        attestation = _dict(_dict(evidence).get(check))
        if (attestation.get("result") != "pass" or not all(
                isinstance(attestation.get(k), str) and attestation[k].strip() for k in ("reviewer", "evidence"))
                 or attestation.get("revision") != revision
                or attestation.get("origin") != candidate.get("url")):
            reasons.append("missing_or_failed_" + check)
        try:
            date = dt.datetime.fromisoformat(str(attestation.get("reviewed_at")))
            if date.tzinfo is None or date > dt.datetime.now(dt.timezone.utc):
                raise ValueError("timestamp")
        except (ValueError, TypeError):
            reasons.append("invalid_date_" + check)
    license_review = _dict(_dict(evidence).get("license"))
    if str(license_review.get("verified_license")) not in PERMISSIVE:
        reasons.append("license_needs_review")
    if license_review.get("commercial_use") is not True:
        reasons.append("commercial_rights_unverified")
    code_only = (candidate.get("kind") == "code" and candidate.get("asset_scope") == "code_only"
                 and license_review.get("code_only_verified") is True)
    if not code_only and license_review.get("asset_rights_verified") is not True:
        reasons.append("asset_rights_unverified")
    return {"eligible_for_manual_integration_review": not reasons, "reasons": reasons,
            "auto_merge": False, "execution_grade": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query")
    parser.add_argument("--profile", choices=PROFILES, default="master")
    parser.add_argument("--source", choices=SOURCES, action="append")
    parser.add_argument("--limit", type=int, choices=range(1, 21), default=5)
    args = parser.parse_args()
    query = args.query or PROFILES[args.profile][0]
    report = scan(query, args.source or list(SOURCES), args.limit)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if any(run["status"] == "ok" for run in report["runs"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
