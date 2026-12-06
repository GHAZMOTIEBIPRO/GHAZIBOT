"""Operator commands for the autonomous studio (run on the machine that hosts the worker).

python scripts/ops.py health        # one JSON: control, worker heartbeat/lock/cap, models, disk, queue, policy
python scripts/ops.py pause|resume  # pause/resume the worker (same switch as studio.py control)
python scripts/ops.py backup [dir]  # tar.gz of data/, configs/ and outputs/*/*.json (no MP4, no secrets) + sha256
python scripts/ops.py deploy-check  # prerequisites for running the worker here; prints the systemd unit to install
Exit code 0 = healthy / done, 1 = needs attention.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, ROOT, load_json  # noqa: E402

UNIT = """[Unit]
Description=GHAZI KIDS worker (AUTO_PRODUCTION, 1 video/day)
After=network-online.target
[Service]
WorkingDirectory={root}
Environment=GK_TTS_MODELS={models}
Environment=GK_MAX_NEW_PER_DAY=1
ExecStart={py} scripts/scheduler.py
Restart=on-failure
RestartSec=60
[Install]
WantedBy=default.target
"""
SECRET_HINTS = ("token", "secret", "credential", ".env", "client_secret")


def health() -> tuple[dict, bool]:
    from engines.control import get_control
    from engines.publishing.policy import auto_publish_allowed

    hb = load_json(DATA / "worker_heartbeat.json", None)
    st = load_json(DATA / "worker_state.json", {}) or {}
    models = Path(os.environ.get("GK_TTS_MODELS", ""))
    du = shutil.disk_usage(ROOT)
    allowed, why = auto_publish_allowed()
    h = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "control": get_control(),
         "worker": {"heartbeat_age_s": round(time.time() - hb["at"]) if hb else None, "last_status": (hb or {}).get("status"),
                    "state": st, "lock_file": (DATA / "worker.lock").exists()},
         "models_present": (models / "silma" / "model.pt").exists() if str(models) else False,
         "disk_free_gb": round(du.free / 1e9, 1),
         "videos": {"produced": len(list(OUTPUTS.glob("*/*.mp4"))),
                    "waiting_human_decision": [p.parent.name for p in OUTPUTS.glob("*/*.mp4")
                                               if not (p.parent / "approval_binding.json").exists()]},
         "publishing": {"auto_publish_allowed": allowed, "why_not": why}}
    try:
        from engines.publishing.oauth import token_health
        h["oauth"] = token_health(refresh=bool(os.environ.get("GK_OAUTH_REFRESH_CHECK")))
    except Exception as e:  # google libraries missing on this host
        h["oauth"] = {"error": f"{type(e).__name__}: {e}"}
    problems = []
    if hb and time.time() - hb["at"] > 26 * 3600:
        problems.append("worker heartbeat older than 26 h")
    if not h["models_present"]:
        problems.append("SILMA weights not found (GK_TTS_MODELS)")
    if h["disk_free_gb"] < 3:
        problems.append("less than 3 GB free disk")
    h["problems"] = problems
    return h, not problems


def backup(dest: str | None = None) -> dict:
    out = Path(dest or ROOT.parent / "gk-backups")
    out.mkdir(parents=True, exist_ok=True)
    name = out / f"ghazi-kids-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    files = [p for p in list(DATA.rglob("*")) + list((ROOT / "configs").rglob("*")) + list(OUTPUTS.glob("*/*.json"))
             if p.is_file() and not any(s in p.name.lower() for s in SECRET_HINTS) and p.suffix != ".mp4" and "tts" not in p.parts]
    with tarfile.open(name, "w:gz") as tar:
        for p in files:
            tar.add(p, arcname=str(p.relative_to(ROOT)))
    digest = hashlib.sha256(name.read_bytes()).hexdigest()
    (name.parent / (name.name + ".sha256")).write_text(f"{digest}  {name.name}\n")
    return {"backup": str(name), "files": len(files), "sha256": digest, "excluded": "MP4s, TTS cache, anything named like a secret"}


def deploy_check() -> tuple[dict, bool]:
    need = {"node": shutil.which("node"), "npx": shutil.which("npx"), "ffmpeg": shutil.which("ffmpeg"), "python": sys.executable}
    models = os.environ.get("GK_TTS_MODELS", "")
    ok = all(need.values()) and bool(models) and Path(models, "silma", "model.pt").exists()
    return {"prerequisites": need, "GK_TTS_MODELS": models or None, "ready": ok,
            "systemd_user_unit": UNIT.format(root=ROOT, models=models or "<path to models>", py=sys.executable),
            "install": "save as ~/.config/systemd/user/ghazi-kids.service; systemctl --user enable --now ghazi-kids"}, ok


def main(argv):
    cmd = argv[0] if argv else "health"
    if cmd in ("pause", "resume"):
        from engines.control import set_control
        print(json.dumps(set_control("PAUSE" if cmd == "pause" else "RESUME"), indent=1))
        return 0
    if cmd == "backup":
        print(json.dumps(backup(argv[1] if len(argv) > 1 else None), indent=1))
        return 0
    res, ok = deploy_check() if cmd == "deploy-check" else health()
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
