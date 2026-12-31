"""Ten review desks for metadata-only discovery. No external code is executed."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

from .engine import HOSTS, PIN, PROFILES, _link
from .v2 import ALL_SOURCES, CATALOG, search
from .weekly import safe

DESKS = ("discovery", "data", "license", "security", "compatibility",
         "research", "ai", "opposition", "testing", "adoption")
SNAPSHOT = Path(__file__).with_name("master_audit_20261230.json")
MAX_REPORT = 4 * 1024 * 1024


def check(state, reason):
    return {"state": state, "reason": reason}


def assess(row):
    """Untrusted observations are leads, not verified attestations or approvals."""
    if not isinstance(row, dict):
        raise ValueError("candidate must be an object")
    origin = row.get("url")
    source = row.get("source")
    if not isinstance(source, str) or not _link(origin):
        raise ValueError("invalid candidate origin")
    parsed = urlsplit(origin)
    if (parsed.hostname not in HOSTS.get(source, set()) or not parsed.path.strip("/")
            or parsed.query or parsed.fragment):
        raise ValueError("source/origin mismatch")
    kind = row.get("kind")
    if kind not in ("code", "dataset", "dataset_or_research", "model", "research"):
        raise ValueError("invalid candidate kind")
    obs = row.get("audit_observation")
    obs = obs if isinstance(obs, dict) else {}
    revision = obs.get("revision", "")
    pinned = isinstance(revision, str) and bool(PIN.fullmatch(revision))
    license_blob = obs.get("license_blob")
    license_ref = (pinned and isinstance(license_blob, str)
                   and bool(PIN.fullmatch(license_blob)))
    license_state = "observed" if license_ref else "pending"
    checks = {
        "discovery": check("observed", "Source-bound metadata; not a verified asset."),
        "data": check("pending", "Asset rights, timestamps, coverage and source independence not verified."),
        "license": check(license_state, "License file reference supplied; scope and asset rights still unverified."
                         if license_ref else "No pinned license file evidence."),
        "security": check("pending", "No dependency or source security review and no execution."),
        "compatibility": check("pending", "No isolated compatibility test against target project."),
        "research": check("observed" if kind == "research" else "pending",
                          "Bibliographic lead only." if kind == "research" else "Methods and claims need review."),
        "ai": check("pending", "No measured improvement against baseline."),
        "opposition": check("blocked" if row.get("archived") is True else "pending",
                            "Archived candidate." if row.get("archived") is True else
                            "Check duplicated sources, conflicts, limitations and negative results."),
        "testing": check("pending", "No candidate runtime or out-of-sample tests."),
        "adoption": check("blocked", "No automatic integration; independent evidence and manual review required."),
    }
    return {"source": source, "kind": kind, "name": str(row.get("name", ""))[:1000],
            "url": origin, "declared_license": str(row.get("declared_license") or "")[:100],
            "revision": revision if pinned else None,
            "observation": {k: str(obs[k])[:1000] for k in
                            ("category", "finding", "next_step", "readme_blob",
                             "license_blob", "observed_license") if obs.get(k) is not None},
            "desks": checks, "status": "quarantined", "auto_merge": False,
            "execution_grade": False}


def review(report):
    if not isinstance(report, dict) or not isinstance(report.get("candidates"), list):
        raise ValueError("invalid discovery report")
    if len(report["candidates"]) > 500:
        raise ValueError("too many candidates")
    rows, seen, invalid = [], set(), 0
    for row in report["candidates"]:
        try:
            result = assess(row)
        except (ValueError, TypeError):
            invalid += 1
            continue
        parsed = urlsplit(result["url"])
        host = "doi.org" if parsed.hostname == "dx.doi.org" else parsed.hostname
        path = parsed.path.rstrip("/")
        key = (host, path.casefold() if host in ("doi.org", "github.com") else path)
        if key in seen:
            invalid += 1
            continue
        seen.add(key)
        rows.append(result)
    totals = {desk: {state: sum(row["desks"][desk]["state"] == state for row in rows)
                     for state in ("observed", "pending", "blocked")} for desk in DESKS}
    raw_runs = report.get("runs")
    runs = []
    if isinstance(raw_runs, list):
        for run in raw_runs[:len(ALL_SOURCES)]:
            if not isinstance(run, dict) or run.get("source") not in ALL_SOURCES:
                continue
            runs.append({"source": run["source"],
                         "status": run.get("status") if run.get("status") in
                         ("ok", "error", "configuration_required") else "unknown",
                         "http_status": run.get("http_status") if type(run.get("http_status")) is int else None,
                         "returned": run.get("count") if type(run.get("count")) is int else None,
                         "kept": run.get("kept") if type(run.get("kept")) is int else None})
    return {"version": 3, "runs": runs, "profile": str(report.get("profile", "general"))[:40],
            "query": str(report.get("query", ""))[:200], "candidate_count": len(rows),
            "rejected_or_duplicate": invalid, "desks": totals, "candidates": rows,
            "approved": 0, "auto_merge": False, "execution_grade": False}


def read_report(path):
    with Path(path).open("rb") as stream:
        body = stream.read(MAX_REPORT + 1)
    if len(body) > MAX_REPORT:
        raise ValueError("report too large")
    return json.loads(body)


def markdown(report):
    lines = ["# GHAZI GLOBAL DISCOVERY Ω V3", "Evidence triage only | No approval or execution",
             f'Candidates: {report["candidate_count"]} | Approved: 0 | Invalid/duplicate: {report["rejected_or_duplicate"]}',
             "", "| Desk | Observed | Pending | Blocked |", "|---|---|---|---|"]
    for desk, counts in report["desks"].items():
        lines.append(f'| {desk} | {counts["observed"]} | {counts["pending"]} | {counts["blocked"]} |')
    if report["runs"]:
        lines.extend(["", "| Source | Status | HTTP | Returned | Kept |", "|---|---|---|---|---|"])
        for run in report["runs"]:
            lines.append(f'| {run["source"]} | {run["status"]} | {run["http_status"] or "-"} | '
                         f'{run["returned"]} | {run["kept"]} |')
    lines.extend(["", "## Quarantine"])
    for row in report["candidates"]:
        lines.append(f'- {safe(row["source"])} | {safe(row["name"])} | '
                     f'{safe(row["declared_license"]) or "unknown"} | '
                     f'{safe(row["observation"].get("category", "unclassified"))} | '
                     f'{safe(row["observation"].get("next_step", "Independent review required"))}')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", action="store_true", help="Offline historical 17-candidate dossier")
    mode.add_argument("--report", help="Local V2 JSON report (untrusted)")
    parser.add_argument("--query")
    parser.add_argument("--profile", choices=PROFILES, default="master")
    parser.add_argument("--source", choices=ALL_SOURCES, action="append")
    parser.add_argument("--target", action="append", default=[], metavar="SOURCE=NAME")
    parser.add_argument("--limit", type=int, choices=range(1, 21), default=5)
    parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    args = parser.parse_args()
    targets = {}
    for value in args.target:
        source, sep, scope = value.partition("=")
        if not sep or source not in CATALOG or source in targets:
            parser.error("invalid or duplicate target")
        targets[source] = scope
    try:
        if args.snapshot or args.report:
            if args.query or args.source or targets:
                parser.error("offline mode cannot also perform discovery")
            raw = read_report(SNAPSHOT if args.snapshot else args.report)
            exit_code = 0
        else:
            raw = search(args.query or PROFILES[args.profile][0], args.source,
                         args.limit, targets, profile=args.profile)
            exit_code = 0 if any(run["status"] == "ok" for run in raw["runs"]) else 2
        result = review(raw)
    except (OSError, ValueError, RecursionError):
        parser.error("invalid or unreadable discovery report")
    print(markdown(result) if args.format == "markdown" else json.dumps(result, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
