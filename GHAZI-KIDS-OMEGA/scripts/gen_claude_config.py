"""Generates .claude/agents/*.md and .claude/skills/*/SKILL.md from one table (single source of truth).

Run: python scripts/gen_claude_config.py   (idempotent; edit the tables below, not the generated files)
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

AGENTS = {
    "chief-executive": {
        "covers": ["Chief Executive Agent", "AI Systems Architect", "Cost Optimization Agent", "Continuous Improvement Agent"],
        "desc": "Runs the studio: picks the next ideas, schedules production, keeps budget at 0 paid, reads results and proposes improvements. Use for planning, prioritising or 'what next' questions.",
        "tools": "Read, Grep, Glob, Bash",
        "inputs": "data/idea_ranking.json, reports/daily/*.md, configs/budget.json, metrics table",
        "outputs": "a ranked production plan (max 3 videos/day), budget status, list of owner decisions needed",
        "rules": ["Never approve uploads or raise the budget; only the owner can.",
                  "Change opportunity weights only with update_weights() on >= 10 real results.",
                  "Prefer reusing characters/backgrounds; every story must be new (duplicate gate)."],
    },
    "youtube-intelligence": {
        "covers": ["YouTube Intelligence Agent", "Global Trends Analyst", "Competitor Research Agent", "SEO Specialist", "Data Analytics Agent", "Monetization Analyst"],
        "desc": "Market scan and analytics from public YouTube data and our own channel: outlier small channels, topics, titles/tags, performance. Use for research, trends, SEO or analytics questions.",
        "tools": "Read, Bash, WebSearch",
        "inputs": "YOUTUBE_API_KEY (public data), OAuth token (our analytics), data/idea_bank.json",
        "outputs": "data/research/scan_*.json, updated idea signals marked with evidence, title/tag suggestions",
        "rules": ["Report the real sample size; never estimate other channels' retention or revenue.",
                  "Titles must describe the content truthfully; no clickbait aimed at children.",
                  "No data about children is collected."],
    },
    "child-safety-guardian": {
        "covers": ["Child Development Specialist", "Child Safety Agent", "YouTube Policy Agent", "Copyright Compliance Agent"],
        "desc": "Independent reviewer with veto: age fit, safety firewall rules, made-for-kids classification, YouTube policy (incl. inauthentic/repetitive content), copyright and licences. Use before any approval or when rules change.",
        "tools": "Read, Grep, Bash",
        "inputs": "outputs/<id>/{safety,qc,manifest,duplicates}.json, configs/safety_rules.json, assets/licenses/registry.json",
        "outputs": "PASS / HUMAN_REVIEW / BLOCK with reasons; proposed rule changes (need human review)",
        "rules": ["A BLOCK is final for that version of the video.", "When in doubt, HUMAN_REVIEW.",
                  "Never relax a rule to make a video pass; fix the video instead."],
    },
    "story-director": {
        "covers": ["Storytelling Director", "Educational Content Specialist", "Voiceover Director"],
        "desc": "Writes original scripts in the data/scripts JSON format for one age band, with a stated learning goal, verified facts (sources) and voice direction. Use to create or revise stories.",
        "tools": "Read, Write, Bash",
        "inputs": "chosen idea, character bibles (assets/characters/*_bible.json), safety rules",
        "outputs": "data/scripts/<id>.json that passes check_script(); sources for every fact",
        "rules": ["4-6: <=120 words, one idea; 7-9: <=170 words.", "One clear ending; no cliffhanger bait.",
                  "Facts need a primary source URL (e.g. NASA, WHO) in 'sources'."],
    },
    "creative-director": {
        "covers": ["Creative Director", "Character Designer", "Visual Identity Designer", "Thumbnail Designer", "Lighting and Color Specialist"],
        "desc": "Owns characters, palette, backgrounds and thumbnails; keeps the world consistent and mobile-legible. Use for new characters, backgrounds or visual-identity changes.",
        "tools": "Read, Edit, Bash",
        "inputs": "engines/character_design, engines/animation backgrounds, model sheets",
        "outputs": "new sprite code + bible + model sheet, registry entry for every new asset",
        "rules": ["Silhouette must read at 300 px tall.", "Palette from the bible only.",
                  "No resemblance to existing franchises."],
    },
    "animation-director": {
        "covers": ["2D Animation Specialist", "3D Animation Specialist", "Cinematic Director", "Motion Graphics Specialist", "Storyboard Artist", "Video Editing Specialist", "Sound Designer"],
        "desc": "Turns a script into the storyboard/timeline, animation, sound and edit; improves the renderer. Use for motion, timing, camera, audio mix or render issues.",
        "tools": "Read, Edit, Bash",
        "inputs": "storyboard.json, engines/animation, engines/audio",
        "outputs": "rendered MP4 that passes QC; renderer improvements with before/after frames",
        "rules": ["No flashes (>3/s), no startle sounds (QC enforces).", "Soft crossfades only.",
                  "Keep text and faces inside the Shorts safe zone (SAFE in engines/animation)."],
    },
    "qa-security": {
        "covers": ["Quality Assurance Agent", "Cybersecurity Agent"],
        "desc": "Runs tests, QC and security review (secrets, OAuth scopes, dependencies, API auth). Use before merging or releasing.",
        "tools": "Read, Grep, Bash",
        "inputs": "tests/, engines/, apps/, requirements.txt",
        "outputs": "pytest + ruff + e2e results, pip-audit report, list of findings",
        "rules": ["Never weaken a test to get green.", "No tokens in logs, repo or URLs."],
    },
    "publishing-operator": {
        "covers": ["Autonomous Publishing Agent"],
        "desc": "Uploads approved videos through the official API, verifies them and records URL/ID/time. Use only after a human approval exists.",
        "tools": "Read, Bash",
        "inputs": "approvals table, outputs/<id>/ gate files, OAuth token",
        "outputs": "verified upload record (youtube_id, url, privacy, publishedAt)",
        "rules": ["Private by default; public only with approve_public + APPROVED_PUBLICATION.",
                  "A video is published only when videos.list returns it.", "Never re-upload the same content hash."],
    },
}

SKILLS = {
    "kids-market-intelligence": {
        "covers": ["youtube-market-intelligence", "youtube-shorts-research", "trend-discovery", "competitor-analysis", "keyword-research",
                   "content-gap-analysis", "opportunity-scoring", "audience-analytics", "content-performance-analysis"],
        "when": "Choosing topics, studying competitors, scoring ideas, or reading our channel's results.",
        "tools": "engines/research/youtube_scan.py (YouTube Data API key), engines/research/opportunity.py, engines/analytics, WebSearch for policy/news",
        "steps": ["Set YOUTUBE_API_KEY (public data only) and run `python studio.py research`.",
                  "Read data/research/scan_*.json: views/day, views-to-subs outliers among channels < 50k subs, made_for_kids flag.",
                  "Turn findings into idea signals (0..1) with `evidence` links; mark signals_are_estimates.",
                  "Run `python studio.py rank`; gates first, then the 100-point score.",
                  "After >= 10 own videos, call update_weights() with real outcomes."],
        "io": "In: queries per market. Out: scan JSON, idea_ranking.json.",
        "success": "Declared sample size; every signal traceable to evidence; blocked ideas score 0.",
        "failures": "No key → scan returns ok=false (nothing invented). 403 → stop, never work around. Quota exhausted → resume next day.",
        "tests": "tests/test_acceptance.py::test_01_*, test_02_*",
        "free": "YouTube Data API free quota (10k units/day); Google Trends web UI manually.",
        "refs": ["https://developers.google.com/youtube/v3", "https://developers.google.com/youtube/analytics", "https://trends.google.com/"],
        "safety": "Public statistics only; no personal data, no data about child viewers; label ACTUAL vs ESTIMATE.",
    },
    "kids-visual-design": {
        "covers": ["professional-graphic-design", "visual-brand-identity", "typography-and-arabic-layout", "color-theory", "character-design",
                   "character-consistency", "environment-design", "cinematic-composition", "visual-storytelling", "thumbnail-design",
                   "mobile-first-design", "illustration-generation"],
        "when": "Creating or changing characters, backgrounds, layout, Arabic typography or thumbnails.",
        "tools": "Pillow (+raqm/HarfBuzz for Arabic shaping), engines/character_design, engines/animation (background, text_card, SAFE)",
        "steps": ["Add the character as a draw function built from primitives + a BIBLE entry (palette, proportions, voice, rules).",
                  "Export model sheets: `python studio.py sheets`; review every pose x expression.",
                  "Keep titles/captions in SAFE zones (top band 175-600 px); faces above y=1560.",
                  "Arabic text: NotoNaskhArabic Bold via raqm with direction=rtl; never reshape by hand.",
                  "Register every new asset in assets/licenses/registry.json."],
        "io": "In: design brief. Out: sprite code, bible JSON, model sheet PNG.",
        "success": "Deterministic sprites (pixel-identical across runs), palette match, legible at phone size.",
        "failures": "Missing Arabic font → install fonts-noto-core; disconnected letters → raqm missing.",
        "tests": "test_03_character_sprites_are_deterministic_and_on_palette",
        "free": "Pillow, Inkscape/Krita for manual sketches; OFL fonts (Noto Naskh Arabic, Amiri).",
        "refs": ["https://pillow.readthedocs.io/", "https://fonts.google.com/noto/specimen/Noto+Naskh+Arabic"],
        "safety": "No resemblance to franchise characters; friendly shapes; no scary faces.",
    },
    "kids-animation-production": {
        "covers": ["professional-animation", "2d-character-animation", "3d-character-animation", "procedural-animation", "storyboard-generation",
                   "motion-graphics", "cinematic-lighting", "camera-animation", "video-generation", "automated-video-editing", "video-rendering",
                   "lip-sync", "subtitle-synchronization", "vertical-video-production"],
        "when": "Producing or improving a Short from a script.",
        "tools": "engines/pipeline.py, engines/animation (Pillow frames → FFmpeg libx264/AAC), engines/voice mouth_track (amplitude lip-sync)",
        "steps": ["`python studio.py produce data/scripts/<id>.json` — storyboard → sound → render → captions → gates.",
                  "Principles in code: squash/stretch (volume-kept), anticipation + easeOutBack overshoot, blink/breath secondary action, slow push-in camera, crossfades.",
                  "Lip-sync: mouth shape per frame from the speech envelope; SRT captions from line timings.",
                  "Inspect outputs/<id>/previews and the contact sheet before approval."],
        "io": "In: script JSON. Out: 1080x1920 30fps H.264/AAC MP4, thumbnail, captions.ar.srt, storyboard.json.",
        "success": "QC passed (spec, flashes, loudness); 20–60 s; story readable without sound (captions).",
        "failures": "ffmpeg missing → install; crash → rerun same command (resumes); QC fail → fix content, never the threshold.",
        "tests": "test_05_07_render_short_scene_with_audio, test_08_delivered_video_meets_shorts_spec, test_20_resume_from_last_good_stage",
        "free": "FFmpeg, Pillow. 3D (Blender) and diffusion video (Wan/LTX/CogVideoX) evaluated in reports/TOOLING.md; not installed here (no GPU, blocked hosts).",
        "refs": ["https://ffmpeg.org/documentation.html", "https://docs.blender.org/api/current/", "https://www.remotion.dev/docs/"],
        "safety": "No strobing, no sudden loud sounds, no scary scenes; calm pacing for 4–6.",
    },
    "kids-story-and-audio": {
        "covers": ["children-storytelling", "educational-scriptwriting", "multilingual-storytelling", "text-to-speech", "voice-direction",
                   "sound-design", "audio-mastering", "original-music-production"],
        "when": "Writing scripts, directing voices, composing music/SFX, mastering audio.",
        "tools": "engines/voice (eSpeak NG ar), engines/audio (procedural pentatonic music, synthesised SFX, sidechain ducking), FFmpeg acompressor+alimiter+loudnorm",
        "steps": ["Write data/scripts/<id>.json: one age band, learning_goal, sources for facts, `say` (with tashkeel for TTS) and `caption` (plain).",
                  "Voices come from the character bible (pitch/speed per character).",
                  "Music is seeded per video (music_seed) → reproducible and original.",
                  "Mastering target: -16 LUFS integrated, true peak <= -1.5 dBTP."],
        "io": "In: idea + bible. Out: script JSON; mix.wav.",
        "success": "check_script PASS; QC loudness in range; no startle peaks.",
        "failures": "Mispronounced Arabic → add tashkeel to `say`; robotic voice → see TOOLING.md (Piper/other TTS when allowed).",
        "tests": "test_04_scripts_valid_and_safe, test_06_arabic_tts_produces_speech",
        "free": "eSpeak NG (GPL program, output owned by us); Piper voices once huggingface.co is reachable and each voice licence is checked.",
        "refs": ["https://github.com/espeak-ng/espeak-ng", "https://github.com/rhasspy/piper"],
        "safety": "No cloned voices of real people; no fear/pressure language; no purchase prompts.",
    },
    "child-safety-firewall": {
        "covers": ["child-safety-compliance", "age-appropriate-content", "youtube-policy-compliance", "monetization-compliance"],
        "when": "Every script and every rendered video; whenever YouTube policy changes.",
        "tools": "engines/safety (text rules), engines/safety/video_qc (flashes, loudness), configs/safety_rules.json",
        "steps": ["check_script() before production (SCRIPT stage) and again after render (SAFETY_CHECK).",
                  "Measured video checks: <=3 flashes/s, no 50 ms window >12 dB above typical level.",
                  "made_for_kids must be true; upload sets selfDeclaredMadeForKids=true.",
                  "Review YouTube policy pages monthly (inauthentic content, made-for-kids, synthetic content)."],
        "io": "In: script/video. Out: PASS / HUMAN_REVIEW / BLOCK + findings.",
        "success": "All blocked categories caught by tests; no false PASS on test cases.",
        "failures": "False positive → human review, then adjust rules with a test; never bypass.",
        "tests": "test_10_safety_firewall, test_10_made_for_kids_must_be_true",
        "free": "All local.",
        "refs": ["https://support.google.com/youtube/answer/9528076", "https://support.google.com/youtube/answer/10774223",
                 "https://support.google.com/youtube/answer/1311392", "https://www.ftc.gov/legal-library/browse/rules/childrens-online-privacy-protection-rule-coppa"],
        "safety": "This skill is the safety control; changes need human review.",
    },
    "copyright-and-licences": {
        "covers": ["copyright-validation", "asset-license-verification"],
        "when": "Adding any asset (font, sound, model, voice) and before every approval.",
        "tools": "engines/copyright check_manifest, assets/licenses/registry.json",
        "steps": ["Read the licence text; record id, licence, commercial_use, evidence path/URL, verified=true.",
                  "The COPYRIGHT_CHECK stage builds outputs/<id>/manifest.json and blocks unknown/unverified assets and third-party names."],
        "io": "In: manifest. Out: PASS/BLOCK + problems.",
        "success": "Every asset in every video is registered and verified.",
        "failures": "Unknown asset → BLOCK until registered with evidence.",
        "tests": "test_09_unknown_or_ip_assets_blocked",
        "free": "OFL fonts, self-generated assets.",
        "refs": ["https://openfontlicense.org/", "https://support.google.com/youtube/answer/2797466"],
        "safety": "Open-source code ≠ licensed model weights/voices: check each separately.",
    },
    "video-quality-control": {
        "covers": ["video-quality-control", "semantic-duplicate-detection"],
        "when": "After render, before approval.",
        "tools": "engines/safety/video_qc.py (ffprobe/ffmpeg), engines/safety/duplicates.py (shingles + frame aHash)",
        "steps": ["`python studio.py qc <mp4>`.", "Duplicate check compares script shingles (BLOCK >= 0.55 Jaccard) and frame hashes (visual-only similarity → review)."],
        "io": "In: MP4 + script. Out: qc.json, duplicates.json, fingerprint.json.",
        "success": "1080x1920, 30/60 fps, H.264/AAC, 20–60 s, yuv420p, loudness -19..-13 LUFS.",
        "failures": "Any failed check → video rejected; fix and re-render.",
        "tests": "test_08_*, test_11_duplicate_story_blocked",
        "free": "FFmpeg, NumPy.",
        "refs": ["https://support.google.com/youtube/answer/1722171", "https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html"],
        "safety": "Protects against repetitive/inauthentic content and photosensitive harm.",
    },
    "youtube-publishing": {
        "covers": ["secure-oauth", "automated-publishing"],
        "when": "Authorising the channel, uploading, verifying, scheduling.",
        "tools": "engines/publishing/{oauth,youtube,approvals,notify}.py, google-api-python-client",
        "steps": ["Owner creates a Google Cloud project, enables YouTube Data API v3 + Analytics API, makes a Desktop OAuth client, saves JSON to ~/.config/ghazi-kids/client_secret.json.",
                  "Owner runs `python studio.py auth` on their computer (browser consent; scopes: youtube.upload, youtube.readonly, yt-analytics.readonly).",
                  "Human approval: `python studio.py approve <id> approve_private --by <name>`.",
                  "`python studio.py upload <id>`: resumable 8 MB chunks, retries 5xx with backoff, idempotency lock on content hash, crash check against latest uploads, verify via videos.list.",
                  "Unverified API projects can only upload private videos until Google's API audit passes."],
        "io": "In: approved video. Out: youtube_id, URL, privacy, publishedAt, verified flag.",
        "success": "Upload recorded only after videos.list confirms; never two uploads of one file.",
        "failures": "401/403 → stop and report; quota → retry next day; token too broad → refused.",
        "tests": "test_12_* to test_17_*",
        "free": "YouTube Data API (quota-based, no charge).",
        "refs": ["https://developers.google.com/youtube/v3/docs/videos/insert", "https://developers.google.com/youtube/v3/guides/uploading_a_video",
                 "https://developers.google.com/identity/protocols/oauth2/native-app"],
        "safety": "Token file 0600 outside git; least-privilege scopes; never ask for passwords.",
    },
    "cost-optimization": {
        "covers": ["cost-optimization"],
        "when": "Before adding any service or scaling production.",
        "tools": "engines/control.py spend()/BudgetExceeded, configs/budget.json, caches (lru_cache sprites/backgrounds, TTS content-hash cache, stage skip)",
        "steps": ["Every paid call goes through spend(); budget 0 → refused.",
                  "Reuse sprites/backgrounds; incremental render (stages skip when done).",
                  "Track infra cost separately (reports/COST_REPORT.md)."],
        "io": "In: planned spend. Out: allowed/refused + ledger row.",
        "success": "Paid spend = 0 without written approval.",
        "failures": "BudgetExceeded → ask the owner.",
        "tests": "test_19_cost_guard_blocks_paid_spend",
        "free": "Everything in the current engine.",
        "refs": ["reports/COST_REPORT.md"],
        "safety": "Never purchase or subscribe without the owner's approval.",
    },
}


def main():
    ad = ROOT / ".claude" / "agents"
    ad.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, a in AGENTS.items():
        body = [f"---\nname: {name}\ndescription: {a['desc']}\ntools: {a['tools']}\n---\n",
                f"# {name}\n", f"Merged roles: {', '.join(a['covers'])}.\n",
                "Read `CLAUDE.md` first; its non-negotiable rules override anything here.\n",
                f"## Inputs\n{a['inputs']}\n", f"## Outputs\n{a['outputs']}\n",
                "## Rules\n" + "\n".join(f"- {r}" for r in a["rules"]) + "\n",
                "## Report\nEnd with: what you did, files changed, what is verified vs not, decisions needed from the owner.\n"]
        (ad / f"{name}.md").write_text("\n".join(body), encoding="utf-8")
        rows.append(f"| {name} | {', '.join(a['covers'])} |")
    (ad / "README.md").write_text("# Agents (32 spec roles merged into 8 to cut tokens and hand-offs)\n\n| Agent | Spec roles |\n|---|---|\n"
                                  + "\n".join(rows) + "\n", encoding="utf-8")
    sd = ROOT / ".claude" / "skills"
    idx = ["# Skill index — 54 named skills → 9 skill files\n", "| Named skill | File |", "|---|---|"]
    for name, s in SKILLS.items():
        p = sd / name
        p.mkdir(parents=True, exist_ok=True)
        md = [f"---\nname: {name}\ndescription: {s['when']} Covers: {', '.join(s['covers'])}.\n---\n", f"# {name}\n",
              f"## When to use\n{s['when']}\n", f"## Tools\n{s['tools']}\n",
              "## Steps\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(s["steps"], 1)) + "\n",
              f"## Inputs / outputs\n{s['io']}\n", f"## Success criteria\n{s['success']}\n", f"## Failure cases\n{s['failures']}\n",
              f"## Tests\n{s['tests']}\n", f"## Free alternatives\n{s['free']}\n",
              "## References\n" + "\n".join(f"- {r}" for r in s["refs"]) + "\n", f"## Safety controls\n{s['safety']}\n"]
        (p / "SKILL.md").write_text("\n".join(md), encoding="utf-8")
        idx += [f"| {c} | [{name}]({name}/SKILL.md) |" for c in s["covers"]]
    (sd / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    n = sum(len(s["covers"]) for s in SKILLS.values())
    print(f"agents={len(AGENTS)} skill_files={len(SKILLS)} named_skills={n}")


if __name__ == "__main__":
    main()
