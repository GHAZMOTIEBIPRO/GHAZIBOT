# GHAZI KIDS Ω — original kids' Shorts studio

Code-drawn original characters → Arabic script → TTS + original music → 1080×1920 MP4 → measured QC,
Child Safety Firewall, licence and duplicate gates → **human approval** → official YouTube API upload
(made-for-kids) → verification → analytics.

Status, what works and what needs your decision: **[reports/STATUS.md](reports/STATUS.md)**.

## Quick start (Linux / WSL / macOS)
```
sudo apt-get install ffmpeg espeak-ng fonts-noto-core libraqm0
pip install -r requirements.txt
python studio.py produce-all                       # renders data/scripts/*.json into outputs/
export GK_ADMIN_TOKEN=$(openssl rand -hex 24)        # enables approve/reject in the dashboard
uvicorn apps.api.main:app --port 8080              # open http://127.0.0.1:8080
python -m pytest -q tests
```

## Layout
```
studio.py                CLI (produce, qc, rank, approve, upload, auth, analytics, report, control, research)
engines/                 character_design, animation, voice, audio, pipeline, safety, copyright,
                         publishing, research, analytics, control
apps/api, apps/dashboard FastAPI + bilingual dashboard (20 sections)
data/scripts             story scripts (JSON) · data/idea_bank.json
assets/characters        model sheets + character bibles · assets/licenses/registry.json
configs/                 safety rules, budget (0), opportunity weights
outputs/<id>/            MP4, thumbnail, SRT, storyboard, gate results
.claude/                 agents, skills, guard hook · CLAUDE.md standing rules
reports/                 STATUS, MARKET_STUDY, TOOLING, COST_REPORT, daily/
```
