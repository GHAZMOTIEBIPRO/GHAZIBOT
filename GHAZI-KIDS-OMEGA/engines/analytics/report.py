"""Daily report. Every number is labelled ACTUAL (from our DB / YouTube API) or ESTIMATE."""

from __future__ import annotations

import datetime as dt

from engines.common import DATA, ROOT, db, load_json


def write_daily_report() -> str:
    today = dt.date.today().isoformat()
    with db() as con:
        vids = [dict(r) for r in con.execute("SELECT id, title_ar, status, duration FROM videos ORDER BY id")]
        blocked = [dict(r) for r in con.execute("SELECT video_id, stage, error FROM stage_runs WHERE status='blocked'")]
        ups = [dict(r) for r in con.execute("SELECT video_id, youtube_id, url, privacy, published_at, verified FROM uploads")]
        mets = [
            dict(r) for r in con.execute("SELECT youtube_id, MAX(ts) ts, views, likes, avg_view_duration FROM metrics GROUP BY youtube_id")
        ]
        costs = con.execute("SELECT category, COALESCE(SUM(amount_usd),0) s FROM costs GROUP BY category").fetchall()
        errs = [
            dict(r)
            for r in con.execute("SELECT video_id, source, message FROM events WHERE level IN ('ERROR','WARN') ORDER BY ts DESC LIMIT 10")
        ]
    ranking = load_json(DATA / "idea_ranking.json", []) or []
    L = [
        f"# GHAZI KIDS Ω — daily report {today}",
        "",
        "Labels: **ACTUAL** = recorded by this system or returned by the YouTube API; **ESTIMATE** = studio judgement.",
        "",
        "## Top topics (ESTIMATE signals)",
    ]
    L += [f"- {r['score']:>5} — {r['title_ar']} ({r['status']})" for r in ranking[:5]] or ["- run `python studio.py rank`"]
    L += ["", "## Videos (ACTUAL)"] + [f"- `{v['id']}` {v['title_ar']} — {v['status']} — {v['duration']} s" for v in vids]
    L += ["", "## Rejected / blocked (ACTUAL)"] + (
        [f"- `{b['video_id']}` at {b['stage']}: {b['error'][:160]}" for b in blocked] or ["- none"]
    )
    L += ["", "## Published (ACTUAL, verified via videos.list)"] + (
        [f"- `{u['video_id']}` → {u['url']} ({u['privacy']}, verified={bool(u['verified'])}, {u['published_at']})" for u in ups]
        or ["- none yet (channel not authorised)"]
    )
    L += ["", "## Views / retention (ACTUAL)"] + (
        [f"- {m['youtube_id']}: views {m['views']}, likes {m['likes']}, avg view {m['avg_view_duration']} s" for m in mets]
        or ["- no data yet"]
    )
    L += ["", "## Costs (ACTUAL paid services; infrastructure is in reports/COST_REPORT.md as ESTIMATE)"]
    L += [f"- {c['category']}: {c['s']:.2f} USD" for c in costs] or ["- none"]
    L += ["", "## Errors (last 10)"] + ([f"- {e['video_id']} {e['source']}: {e['message'][:160]}" for e in errs] or ["- none"])
    L += ["", "## Revenue", "- ACTUAL: none available (channel not in YPP / not authorised)."]
    out = ROOT / "reports" / "daily" / f"{today}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return str(out)
