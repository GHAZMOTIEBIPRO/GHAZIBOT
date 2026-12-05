"""GHAZI KIDS STUDIO Ω — API + dashboard host.  uvicorn apps.api.main:app --port 8080

Read endpoints are open on the local network. Write endpoints (approvals, controls) need the
X-Admin-Token header to equal GK_ADMIN_TOKEN, and are rate limited.
"""

from __future__ import annotations

import hmac
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from engines.common import ASSETS, DATA, OUTPUTS, ROOT, db, load_json
from engines.control import budget, get_control, set_control

app = FastAPI(title="GHAZI KIDS STUDIO Ω", docs_url="/api/docs")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{2,80}$")
_hits: dict[str, deque] = defaultdict(deque)


def _rate_limit(ip: str, limit: int = 20, window: float = 60.0):
    q, now = _hits[ip], time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "too many requests")
    q.append(now)


def _admin(token: str | None):
    expected = os.environ.get("GK_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(403, "write actions disabled: set GK_ADMIN_TOKEN on the server")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(401, "bad admin token")


def _vid(video_id: str) -> str:
    if not ID_RE.match(video_id):
        raise HTTPException(400, "bad id")
    return video_id


def _rows(sql, *args):
    with db() as con:
        return [dict(r) for r in con.execute(sql, args)]


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "apps" / "dashboard" / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    """API liveness + worker heartbeat age + engines actually available on this machine."""
    from engines.common import DATA, load_json
    from engines.pipeline import _engine_choice
    from engines.voice.engine import choose_engine
    hb = load_json(DATA / "worker_heartbeat.json", {}) or {}
    age = time.time() - hb["at"] if hb.get("at") else None
    return {"ok": True, "time": time.time(), "worker": {"last_seen_s": round(age) if age is not None else None,
            "status": hb.get("status", "never_ran"), "dead_letter": hb.get("dead_letter", [])},
            "render_engine": _engine_choice()[0], "voice_engine": choose_engine(), "control": get_control()}


@app.get("/api/overview")
def overview():
    by_status = _rows("SELECT status, COUNT(*) n FROM videos GROUP BY status")
    costs = _rows("SELECT category, COALESCE(SUM(amount_usd),0) usd FROM costs GROUP BY category")
    return {
        "control": get_control(),
        "budget_usd": budget()["paid_services_budget_usd"],
        "by_status": by_status,
        "costs": costs,
        "uploads": _rows("SELECT COUNT(*) n FROM uploads WHERE verified=1")[0]["n"],
        "errors_24h": _rows("SELECT COUNT(*) n FROM events WHERE level='ERROR' AND ts > ?", time.time() - 86400)[0]["n"],
    }


@app.get("/api/videos")
def videos():
    out = []
    for v in _rows("SELECT * FROM videos ORDER BY created_at DESC"):
        d = OUTPUTS / v["id"]
        v["gates"] = {g: load_json(d / f"{g}.json") for g in ("qc", "safety", "manifest", "duplicates", "voice_qa")}
        v["decision"] = (
            _rows("SELECT decision, approver, ts FROM approvals WHERE video_id=? ORDER BY ts DESC LIMIT 1", v["id"]) or [None]
        )[0]
        v["upload"] = (_rows("SELECT youtube_id, url, privacy, verified, published_at FROM uploads WHERE video_id=?", v["id"]) or [None])[0]
        out.append(v)
    return out


@app.get("/api/videos/{video_id}/storyboard")
def storyboard(video_id: str):
    tl = load_json(OUTPUTS / _vid(video_id) / "storyboard.json")
    if not tl:
        raise HTTPException(404)
    for s in tl["scenes"]:
        for ln in s["lines"]:
            ln.pop("mouths", None)
            ln.pop("wav", None)
    return tl


@app.get("/media/{video_id}/{name}")
def media(video_id: str, name: str):
    allowed = {"video.mp4": f"{_vid(video_id)}.mp4", "thumbnail.jpg": "thumbnail.jpg"}
    if name == "captions.srt":
        found = sorted((OUTPUTS / video_id).glob("captions.*.srt"))
        if not found:
            raise HTTPException(404)
        return FileResponse(found[0])
    if name not in allowed:
        raise HTTPException(404)
    p = OUTPUTS / video_id / allowed[name]
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/assets/characters/{name}")
def char_asset(name: str):
    if not re.match(r"^[a-z]+_model_sheet\.png$", name):
        raise HTTPException(404)
    p = ASSETS / "characters" / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


class Decision(BaseModel):
    decision: str
    approver: str
    note: str = ""


@app.post("/api/videos/{video_id}/decision")
def decide(video_id: str, body: Decision, request: Request, x_admin_token: str | None = Header(None)):
    _rate_limit(request.client.host if request.client else "?")
    _admin(x_admin_token)
    from engines.publishing.approvals import record_decision

    try:
        return record_decision(_vid(video_id), body.decision, body.approver, body.note)
    except (ValueError, PermissionError, KeyError) as e:
        raise HTTPException(400, str(e))


@app.get("/api/videos/{video_id}/voice")
def voice(video_id: str):
    """Per line: the three texts, engine, ASR evidence and the human listening record. No audio paths leak."""
    d = OUTPUTS / _vid(video_id)
    lines = load_json(d / "voice_lines.json", []) or []
    qa = load_json(d / "voice_qa.json", {}) or {}
    asr = {r["id"]: r for r in qa.get("lines", [])}
    out = [{k: ln.get(k) for k in ("who", "engine", "original_script", "display_text", "tts_text")}
           | {"n": i, "asr": asr.get(f"l{i + 1:02d}")} for i, ln in enumerate(lines)]
    return {"lines": out, "verdict": qa.get("verdict"), "findings": qa.get("findings", []), "asr": qa.get("asr"),
            "listening": load_json(d / "voice_listening.json", {"status": "pending"})}


@app.get("/media/{video_id}/voice/{n}.wav")
def voice_line(video_id: str, n: int):
    lines = load_json(OUTPUTS / _vid(video_id) / "voice_lines.json", []) or []
    if not 0 <= n < len(lines) or not lines[n].get("wav"):
        raise HTTPException(404)
    p = Path(lines[n]["wav"]).resolve()
    if not p.is_relative_to(OUTPUTS.resolve()) or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/wav")


@app.get("/api/voice/benchmark")
def voice_benchmark():
    """Benchmark numbers + blind samples (labels only; the key stays on disk for after the listening test)."""
    b = ROOT / "reports" / "voice" / "benchmark"
    res = load_json(b / "results.json", {}) or {}
    samples = {lab.name: sorted(f.name for f in lab.glob("*.ogg")) for lab in sorted((b / "samples").glob("*")) if lab.is_dir()}
    return {"results": res.get("summary", res), "samples": samples}


@app.get("/media/bench/{label}/{name}")
def bench_sample(label: str, name: str):
    if not re.match(r"^[A-E]$", label) or not re.match(r"^[a-z0-9]{2,4}\.ogg$", name):
        raise HTTPException(404)
    p = ROOT / "reports" / "voice" / "benchmark" / "samples" / label / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/ogg")


class Listening(BaseModel):
    verdict: str
    reviewer: str
    note: str = ""


@app.post("/api/videos/{video_id}/listen")
def listen(video_id: str, body: Listening, request: Request, x_admin_token: str | None = Header(None)):
    _rate_limit(request.client.host if request.client else "?")
    _admin(x_admin_token)
    from engines.voice.qa import record_listening
    try:
        return record_listening(OUTPUTS / _vid(video_id), body.reviewer, body.verdict, body.note)
    except (ValueError, PermissionError) as e:
        raise HTTPException(400, str(e))


class LineAccept(BaseModel):
    line: int
    reviewer: str
    note: str = ""


@app.post("/api/videos/{video_id}/voice-accept")
def voice_accept(video_id: str, body: LineAccept, request: Request, x_admin_token: str | None = Header(None)):
    """A human listener confirms one ASR-flagged line; bound to that exact audio (re-run produce to re-gate)."""
    _rate_limit(request.client.host if request.client else "?")
    _admin(x_admin_token)
    from engines.voice.qa import accept_line
    try:
        return accept_line(OUTPUTS / _vid(video_id), body.line, body.reviewer, body.note)
    except (ValueError, PermissionError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))


class WordFix(BaseModel):
    word: str
    tts: str
    by: str


@app.post("/api/videos/{video_id}/voice-fix")
def voice_fix(video_id: str, body: WordFix, request: Request, x_admin_token: str | None = Header(None)):
    """Fix one word in the lexicon; only the affected lines are re-synthesised on the next produce."""
    _rate_limit(request.client.host if request.client else "?")
    _admin(x_admin_token)
    from engines.voice.fix import fix_word
    try:
        return fix_word(_vid(video_id), body.word.strip(), body.tts.strip(), body.by)
    except (ValueError, PermissionError, KeyError) as e:
        raise HTTPException(400, str(e))


class Control(BaseModel):
    action: str


@app.get("/api/control")
def control_get():
    return get_control()


@app.post("/api/control")
def control_set(body: Control, request: Request, x_admin_token: str | None = Header(None)):
    _rate_limit(request.client.host if request.client else "?")
    _admin(x_admin_token)
    try:
        return set_control(body.action)
    except Exception as e:
        raise HTTPException(400, str(e))


@app.get("/api/ideas")
def ideas():
    from engines.research.opportunity import rank_idea_bank, weights

    return {"weights": weights(), "ranking": rank_idea_bank()}


@app.get("/api/research")
def research():
    files = sorted((DATA / "research").glob("scan_*.json"))
    if not files:
        return {"available": False, "reason": "no scan yet: set YOUTUBE_API_KEY and run `python studio.py research`"}
    return {"available": True, "file": files[-1].name, "summary": load_json(files[-1])["summary"]}


@app.get("/api/characters")
def characters():
    out = []
    for p in sorted((ASSETS / "characters").glob("*_bible.json")):
        b = load_json(p)
        b["id"] = p.name.replace("_bible.json", "")
        b["sheet"] = f"/assets/characters/{b['id']}_model_sheet.png"
        out.append(b)
    return out


@app.get("/api/scripts")
def scripts():
    return [load_json(p) for p in sorted((DATA / "scripts").glob("*.json"))]


@app.get("/api/stages")
def stages():
    return _rows("SELECT * FROM stage_runs ORDER BY video_id, started_at")


@app.get("/api/uploads")
def uploads():
    return _rows("SELECT video_id, youtube_id, url, privacy, status, published_at, verified FROM uploads")


@app.get("/api/metrics")
def metrics():
    return _rows("SELECT * FROM metrics ORDER BY ts DESC LIMIT 500")


@app.get("/api/costs")
def costs():
    return {"budget": budget(), "ledger": _rows("SELECT * FROM costs ORDER BY ts DESC LIMIT 500")}


@app.get("/api/licenses")
def licenses():
    return load_json(ASSETS / "licenses" / "registry.json")


@app.get("/api/safety-rules")
def safety_rules():
    return load_json(ROOT / "configs" / "safety_rules.json")


@app.get("/api/errors")
def errors():
    return _rows("SELECT * FROM events WHERE level IN ('ERROR','WARN') ORDER BY ts DESC LIMIT 200")


@app.get("/api/agents")
def agents():
    out = []
    for p in sorted(x for x in (ROOT / ".claude" / "agents").glob("*.md") if x.stem != "README"):
        txt = p.read_text(encoding="utf-8")
        m = re.search(r"^description:\s*(.+)$", txt, re.M)
        out.append({"name": p.stem, "description": m.group(1).strip() if m else "", "runs_in": "Claude Code session (on demand)"})
    return out
