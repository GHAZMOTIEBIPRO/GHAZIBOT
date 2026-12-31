"""Unified, bounded metadata discovery. No downloads, writes, or automatic approvals."""
import argparse
import datetime as dt
import http.client
import json
import os
import re
import urllib.error
import urllib.parse as urlparse
import urllib.request

from .engine import MAX_BYTES, PROFILES, SOURCES, HOSTS, NoRedirect, scan, normalize, _dict
from .weekly import KNOWN_ARCHIVES, relevant, safe, stale

# Fixed endpoints only; scoped providers require explicit names (not arbitrary URLs).
CATALOG = {
    "gitee": ("search", "https://gitee.com/api/v5/swagger"),
    "gitcode": ("token_search", "https://docs.gitcode.com/en/docs/apis/get-api-v-5-search-repositories/"),
    "sourceforge": ("project", "https://sourceforge.net/api-docs/"),
    "codeberg": ("search", "https://codeberg.org/api/swagger"),
    "bitbucket": ("workspace", "https://developer.atlassian.com/cloud/bitbucket/rest/api-group-repositories/"),
    "gitea": ("search", "https://docs.gitea.com/api/"),
    "forgejo": ("search", "https://forgejo.org/docs/latest/user/api/usage/"),
    "sourcehut": ("token_owner", "https://docs.sourcehut.org/git.sr.ht/"),
    "launchpad": ("search", "https://api.launchpad.net/1.0/"),
    "radicle": ("seed_sample", "https://radicle.dev/guides/seeder"),
    "azure-devops": ("organization/project", "https://learn.microsoft.com/en-us/rest/api/azure/devops/git/repositories/list?view=azure-devops-rest-7.1"),
}
EXTRA = tuple(x for x in CATALOG if x != "codeberg")
ALL_SOURCES = tuple(SOURCES) + EXTRA
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
SH_QUERY = """query PublicRepos($username: String!) {
 user(username: $username) { canonicalName repositories {
 results { name description visibility updated }
 } }
}"""


class ConfigurationRequired(ValueError):
    """Missing explicit scope or read-only access token."""


def part(value):
    if not isinstance(value, str) or not PART.fullmatch(value):
        raise ConfigurationRequired("valid scope name required")
    return value


def read_token(name, env):
    token = env.get(name, "")
    if not token:
        raise ConfigurationRequired("read-only access token required")
    if len(token) > 2048 or not re.fullmatch(r"[!-~]+", token):
        raise ConfigurationRequired("invalid token")
    return token


def plan(source, query, limit, target=None, env=None):
    """Build a fixed read-only HTTP request; credentials stay in headers."""
    env = os.environ if env is None else env
    headers = {"User-Agent": "GhaziGlobalDiscovery/2.0 (metadata-only)", "Accept": "application/json"}
    data = None
    params = {}
    if source == "gitee":
        endpoint = "https://gitee.com/api/v5/search/repositories"
        params = {"q": query, "per_page": limit}
    elif source == "gitcode":
        endpoint = "https://api.gitcode.com/api/v5/search/repositories"
        params = {"q": query, "per_page": limit}
        headers["Authorization"] = "Bearer " + read_token("GHAZI_GITCODE_TOKEN", env)
    elif source in ("gitea", "forgejo"):
        host = "gitea.com" if source == "gitea" else "code.forgejo.org"
        endpoint = f"https://{host}/api/v1/repos/search"
        params = {"q": query, "limit": limit, "private": "false"}
    elif source == "launchpad":
        endpoint = "https://api.launchpad.net/1.0/projects"
        params = {"ws.op": "search", "text": query, "ws.size": limit}
    elif source == "sourceforge":
        endpoint = "https://sourceforge.net/rest/p/" + part(target) + "/"
    elif source == "bitbucket":
        endpoint = "https://api.bitbucket.org/2.0/repositories/" + part(target)
        params = {"pagelen": limit}
    elif source == "azure-devops":
        if not isinstance(target, str) or target.count("/") != 1:
            raise ConfigurationRequired("organization/project required")
        org, project = map(part, target.split("/"))
        endpoint = f"https://dev.azure.com/{org}/{project}/_apis/git/repositories"
        params = {"api-version": "7.1"}
    elif source == "sourcehut":
        username = part(target)
        endpoint = "https://git.sr.ht/query"
        headers["Authorization"] = "Bearer " + read_token("GHAZI_SOURCEHUT_TOKEN", env)
        headers["Content-Type"] = "application/json"
        data = json.dumps({"query": SH_QUERY, "variables": {"username": username}}).encode()
    elif source == "radicle":
        endpoint = "https://iris.radicle.network/api/v1/repos"
        params = {"page": 0, "perPage": limit}
    else:
        raise ValueError("unknown provider")
    url = endpoint + ("?" + urlparse.urlencode(params) if params else "")
    return urllib.request.Request(url, headers=headers, data=data)


READ_PATHS = {
    "gitee.com": r"/api/v5/search/repositories",
    "api.gitcode.com": r"/api/v5/search/repositories",
    "sourceforge.net": r"/rest/p/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}/",
    "api.bitbucket.org": r"/2.0/repositories/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}",
    "gitea.com": r"/api/v1/repos/search",
    "code.forgejo.org": r"/api/v1/repos/search",
    "git.sr.ht": r"/query",
    "api.launchpad.net": r"/1\.0/projects",
    "iris.radicle.network": r"/api/v1/repos",
    "dev.azure.com": r"/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}/_apis/git/repositories",
}


def validate_request(request):
    parsed = urlparse.urlsplit(request.full_url)
    pattern = READ_PATHS.get(parsed.hostname or "")
    if (parsed.scheme != "https" or not pattern or not re.fullmatch(pattern, parsed.path)
            or parsed.username or parsed.password or parsed.port not in (None, 443) or parsed.fragment):
        raise ValueError("unlisted endpoint")
    if parsed.hostname == "git.sr.ht":
        body = json.loads(request.data or b"{}")
        if request.get_method() != "POST" or body.get("query") != SH_QUERY:
            raise ValueError("only fixed GraphQL read query allowed")
        part(_dict(body.get("variables")).get("username"))
    elif request.get_method() != "GET" or request.data is not None:
        raise ValueError("only GET allowed")


def bounded_fetch(request):
    """Internal request only; reject redirects and overlarge/non-JSON responses."""
    validate_request(request)
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=8) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("response too large")
        return json.loads(body)


def records(source, payload, target):
    """Return provider records in an engine-compatible shape, excluding private assets."""
    if source == "sourceforge":
        row = _dict(payload)
        if row.get("shortname") != target or row.get("private") is not False:
            raise ValueError("project metadata missing or not public")
        return [{"name": row.get("name"), "html_url": "https://sourceforge.net/projects/" + part(row["shortname"]) + "/",
                 "description": row.get("short_description")}]
    if source == "sourcehut":
        if _dict(payload).get("errors"):
            raise ValueError("GraphQL errors")
        user = _dict(_dict(payload).get("data")).get("user")
        user = _dict(user)
        rows = _dict(user.get("repositories")).get("results")
        if not isinstance(rows, list):
            raise ValueError("unexpected schema")
        if user.get("canonicalName") != "~" + target:
            raise ValueError("owner mismatch")
        return [{"name": "~" + target + "/" + part(r["name"]),
                 "html_url": "https://git.sr.ht/~" + target + "/" + part(r["name"]),
                 "description": r.get("description"), "pushed_at": r.get("updated")}
                for r in rows if isinstance(r, dict) and r.get("visibility") == "PUBLIC"
                and isinstance(r.get("name"), str) and PART.fullmatch(r["name"])]
    if source in ("gitea", "forgejo"):
        payload = _dict(payload).get("data")
    elif source == "launchpad":
        payload = _dict(payload).get("entries")
    elif source == "bitbucket":
        payload = _dict(payload).get("values")
    elif source == "azure-devops":
        payload = _dict(payload).get("value")
    if not isinstance(payload, list):
        raise ValueError("unexpected schema")
    out = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        if row.get("private") in (True, 1) or row.get("is_private") is True:
            continue
        if source == "gitcode" and not (row.get("public") in (True, 1) or row.get("private") in (False, 0)):
            continue
        if source == "bitbucket":
            if row.get("is_private") is not False:
                continue
            row = dict(row, html_url=_dict(_dict(row.get("links")).get("html")).get("href"))
        elif source == "azure-devops":
            project = _dict(row.get("project"))
            if project.get("visibility") != "public":
                continue
            row = dict(row, html_url=row.get("webUrl"), archived=row.get("isDisabled") is True)
        elif source == "launchpad":
            if row.get("private") is not False:
                continue
            row = dict(row, name=row.get("display_name") or row.get("name"),
                       html_url=row.get("web_link"), archived=row.get("active") is False)
        elif source == "radicle":
            rid = row.get("rid") or row.get("id")
            if not isinstance(rid, str) or not re.fullmatch(r"rad:z[A-Za-z0-9]{10,100}", rid):
                continue
            doc = _dict(row.get("payload"))
            row = {"name": doc.get("name") or row.get("name"),
                   "description": doc.get("description") or row.get("description"),
                   "html_url": "https://radicle.network/nodes/iris.radicle.network/" + rid}
        out.append(row)
    return out


def search(query, sources=None, limit=5, targets=None, env=None, fetch=bounded_fetch, legacy_scan=scan, profile=None):
    if not isinstance(query, str) or not query.strip() or len(query) > 200:
        raise ValueError("query must contain 1–200 characters")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("limit must be 1–20")
    sources = ALL_SOURCES if sources is None else sources
    targets = targets or {}
    runs, candidates, seen = [], [], set()
    for source in dict.fromkeys(sources):
        if source not in ALL_SOURCES:
            raise ValueError("unknown provider")
        if source in SOURCES:
            sub = legacy_scan(query, [source], limit)
            runs.extend(sub["runs"])
            rows = sub["candidates"]
        else:
            try:
                req = plan(source, query, limit, targets.get(source), env)
                raw = records(source, fetch(req), targets.get(source))
                rows = []
                for row in raw[:limit]:
                    try:
                        item = normalize(source, row)
                        if item["url"] and urlparse.urlsplit(item["url"]).hostname in HOSTS[source]:
                            rows.append(item)
                    except (TypeError, ValueError):
                        continue
                runs.append({"source": source, "status": "ok", "count": len(rows),
                             "mode": CATALOG[source][0]})
            except ConfigurationRequired:
                runs.append({"source": source, "status": "configuration_required", "count": 0,
                             "mode": CATALOG[source][0]})
                rows = []
            except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException, RecursionError) as exc:
                runs.append({"source": source, "status": "error", "count": 0,
                             "error_type": type(exc).__name__, "http_status": getattr(exc, "code", None)})
                rows = []
        kept = 0
        for row in rows:
            parsed = urlparse.urlsplit(row["url"])
            if (row.get("archived") or not row["url"] or not parsed.path.strip("/")
                    or parsed.hostname not in HOSTS[source]):
                continue
            host = "doi.org" if parsed.hostname == "dx.doi.org" else parsed.hostname
            key = (host, parsed.path.rstrip("/").casefold() if host in {"doi.org", "github.com"} else parsed.path.rstrip("/"))
            body = (row["name"] + " " + row["description"]).casefold()
            if profile == "master" and (key in KNOWN_ARCHIVES or not relevant(body) or stale(row, dt.datetime.now(dt.timezone.utc))):
                continue
            if key not in seen:
                seen.add(key)
                kept += 1
                words = set(re.findall(r"\w+", query.casefold()))
                candidates.append(dict(row, discovery_mode=CATALOG.get(source, ("search", ""))[0],
                                       matched_terms=sorted(w for w in words if w in body)))
        runs[-1]["kept"] = kept
        runs[-1]["excluded"] = max(0, runs[-1].get("count", 0) - kept)
    candidates.sort(key=lambda item: -len(item["matched_terms"]))
    return {"query": query, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "runs": runs, "candidates": candidates, "profile": profile or "general",
            "excluded": sum(run["excluded"] for run in runs), "approved": 0, "execution_grade": False}



def markdown(report):
    lines = ["# GHAZI GLOBAL DISCOVERY Ω V2", "Metadata only | No approval or execution", "",
             "| Source | Mode | Status | Returned | Kept |", "|---|---|---|---|---|"]
    for run in report["runs"]:
        lines.append(f'| {safe(run["source"])} | {safe(run.get("mode", "search"))} | '
                     f'{safe(run["status"])} {safe(run.get("http_status") or run.get("error_type") or "")} | '
                     f'{run.get("count", 0)} | {run.get("kept", 0)} |')
    lines += ["", f'Excluded: {report.get("excluded", 0)} | profile: {safe(report.get("profile", "general"))}',
              "## Quarantined candidates"]
    for row in report["candidates"]:
        url = urlparse.urlsplit(row["url"])
        lines.append(f'- {safe(row["source"])} | {safe(row["name"])} | '
                     f'{safe(row["declared_license"]) or "unknown"} | '
                     f'{safe(url.hostname + url.path)}')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query")
    parser.add_argument("--profile", default="master", choices=PROFILES)
    parser.add_argument("--source", choices=ALL_SOURCES, action="append")
    parser.add_argument("--target", action="append", default=[], metavar="SOURCE=NAME")
    parser.add_argument("--limit", type=int, choices=range(1, 21), default=5)
    parser.add_argument("--format", choices=["json", "markdown"], default="json")
    parser.add_argument("--list-sources", action="store_true")
    parser.add_argument("--unfiltered", action="store_true",
                        help="General discovery without the master topic filter")
    args = parser.parse_args()
    if args.list_sources:
        print(json.dumps({s: CATALOG.get(s, ("search", "")) for s in ALL_SOURCES}, indent=2))
        return 0
    targets = {}
    for value in args.target:
        source, sep, scope = value.partition("=")
        if not sep or source not in CATALOG or source in targets:
            parser.error("invalid or duplicate target")
        targets[source] = scope
    report = search(args.query or PROFILES[args.profile][0], args.source, args.limit, targets,
                    profile=None if args.unfiltered else args.profile)
    print(markdown(report) if args.format == "markdown" else json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if any(run["status"] == "ok" for run in report["runs"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
