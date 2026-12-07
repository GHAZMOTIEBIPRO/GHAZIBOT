"""GHAZI KIDS Ω command line.  python studio.py <command> [...]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="studio")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sheets", help="export character model sheets + bibles")
    p = sub.add_parser("produce", help="run the production pipeline for one script")
    p.add_argument("script", help="path to a script JSON in data/scripts/")
    p.add_argument("--force", action="store_true", help="re-run every stage")
    sub.add_parser("produce-all", help="produce every approved script in data/scripts/")
    q = sub.add_parser("qc", help="run QC + safety firewall on an mp4")
    q.add_argument("video")
    sub.add_parser("rank", help="score the idea bank")
    c = sub.add_parser("control", help="START|PAUSE|RESUME|EMERGENCY_STOP or mode")
    c.add_argument("action")
    a = sub.add_parser("approve", help="record a human decision")
    a.add_argument("video_id")
    a.add_argument("decision", choices=["approve_private", "approve_public", "reject"])
    a.add_argument("--by", required=True)
    a.add_argument("--note", default="")
    u = sub.add_parser("upload", help="upload an approved video (private unless approved_public)")
    u.add_argument("video_id")
    u.add_argument("--dry-run", action="store_true")
    sub.add_parser("auth", help="run the official Google OAuth flow (opens a browser on your machine)")
    sub.add_parser("analytics", help="pull stats for uploaded videos")
    sub.add_parser("report", help="write the daily report")
    lst = sub.add_parser("listen", help="record a human Arabic listening review for a video")
    lst.add_argument("video_id")
    lst.add_argument("verdict", choices=["pass", "fail"])
    lst.add_argument("--by", required=True)
    lst.add_argument("--note", default="")
    vf = sub.add_parser("voice-fix", help="correct one word's pronunciation; only affected lines are regenerated")
    vf.add_argument("video_id")
    vf.add_argument("word")
    vf.add_argument("tts", help="vocalised spelling the engine should read")
    vf.add_argument("--by", required=True)
    va = sub.add_parser("voice-accept", help="a human heard an ASR-flagged line and confirms it is correct")
    va.add_argument("video_id")
    va.add_argument("line", type=int, help="line number as in voice_qa.json (l04 -> 4)")
    va.add_argument("--by", required=True)
    va.add_argument("--note", default="")
    r = sub.add_parser("research", help="YouTube market scan (needs YOUTUBE_API_KEY)")
    r.add_argument("--max-channels", type=int, default=200)
    sub.add_parser("market-sample", help="Phase III sample: 3 segments, Arabic+global Shorts -> data/research/*.csv/json")
    sub.add_parser("trends", help="Phase VII: study story shapes + most-popular charts (public data) -> direction prior")
    sub.add_parser("trends-snapshot", help="re-read view counts of the last study: measured views/hour since the previous snapshot")
    b = sub.add_parser("batch", help="Phase V: make a day's batch of silent blocky Shorts -> exports/<day>/ (never uploads)")
    b.add_argument("--n", type=int, default=None, help="videos to make (default daily_target, capped at daily_max)")
    b.add_argument("--day", default=None, help="YYYY-MM-DD (default: today, UTC)")
    b.add_argument("--workers", type=int, default=None)
    b.add_argument("--only", default=None, help="comma-separated template names, e.g. bridge,train,gift")
    sub.add_parser("schedule", help="print the crontab line for a machine that stays on (installs nothing)")
    vw = sub.add_parser("views", help="Phase VI: import the owner's real view data, or show what it teaches")
    vw.add_argument("action", choices=["import", "report"])
    vw.add_argument("file", nargs="?", help="views_template.csv (filled in) or a YouTube Studio content export (CSV)")
    args = ap.parse_args(argv)

    if args.cmd == "sheets":
        from engines.character_design import export_reference_sheets
        print(json.dumps([str(p) for p in export_reference_sheets()], indent=1))
    elif args.cmd == "produce":
        from engines.pipeline import produce
        print(json.dumps(produce(args.script, force=args.force), ensure_ascii=False, indent=1))
    elif args.cmd == "produce-all":
        from engines.pipeline import produce_all
        print(json.dumps(produce_all(), ensure_ascii=False, indent=1))
    elif args.cmd == "qc":
        from engines.safety.video_qc import check_video
        print(json.dumps(check_video(args.video), ensure_ascii=False, indent=1))
    elif args.cmd == "rank":
        from engines.research.opportunity import rank_idea_bank
        print(json.dumps(rank_idea_bank(), ensure_ascii=False, indent=1))
    elif args.cmd == "control":
        from engines.control import set_control
        print(json.dumps(set_control(args.action), indent=1))
    elif args.cmd == "approve":
        from engines.publishing.approvals import record_decision
        print(json.dumps(record_decision(args.video_id, args.decision, args.by, args.note), indent=1))
    elif args.cmd == "batch":
        import time

        from engines.blocky.factory import run_batch
        day = args.day or time.strftime("%Y-%m-%d", time.gmtime())
        only = args.only.split(",") if args.only else None
        print(json.dumps(run_batch(day, args.n, args.workers, only), ensure_ascii=False, indent=1))
    elif args.cmd == "views":
        from engines.blocky import learn
        if args.action == "import":
            if not args.file:
                print("usage: studio.py views import <file.csv>")
                return 2
            print(json.dumps(learn.import_csv(Path(args.file)), ensure_ascii=False, indent=1))
        print(learn.report())
    elif args.cmd == "schedule":
        from engines.blocky.factory import schedule_line
        print("# Add to the crontab of a machine that stays switched on (this cloud session is not one):")
        print(schedule_line())
        print("# Stop at any time: python studio.py control EMERGENCY_STOP   (resume: python studio.py control START)")
    elif args.cmd == "upload":
        import os

        from engines.publishing.youtube import manual_only
        if manual_only():
            print("PUBLISH_MODE=manual_only: this project never uploads; the owner publishes by hand.")
            return 2
        if os.environ.get("GK_ENABLE_UPLOAD") != "1":
            print("upload is disabled (Phase V: the owner uploads by hand). Set GK_ENABLE_UPLOAD=1 only on the owner's instruction.")
            return 2
        from engines.publishing.youtube import upload_video
        print(json.dumps(upload_video(args.video_id, dry_run=args.dry_run), ensure_ascii=False, indent=1))
    elif args.cmd == "auth":
        from engines.publishing.oauth import run_local_flow
        print(json.dumps(run_local_flow(), indent=1))
    elif args.cmd == "analytics":
        from engines.analytics import refresh_all
        print(json.dumps(refresh_all(), indent=1))
    elif args.cmd == "report":
        from engines.analytics.report import write_daily_report
        print(write_daily_report())
    elif args.cmd == "research":
        from engines.research.youtube_scan import run_scan
        print(json.dumps(run_scan(max_channels=args.max_channels), ensure_ascii=False, indent=1))
    elif args.cmd == "market-sample":
        from engines.research.youtube_scan import segment_scan
        print(json.dumps(segment_scan(), ensure_ascii=False, indent=1))
    elif args.cmd == "trends-snapshot":
        from engines.research.trends import snapshot
        print(json.dumps(snapshot(), ensure_ascii=False, indent=1))
    elif args.cmd == "trends":
        from engines.research.trends import run as run_trends
        from engines.research.youtube_scan import purge_expired
        purge_expired()
        print(json.dumps(run_trends(), ensure_ascii=False, indent=1))
    elif args.cmd == "listen":
        from engines.common import OUTPUTS
        from engines.voice.qa import record_listening
        print(json.dumps(record_listening(OUTPUTS / args.video_id, args.by, args.verdict, args.note), ensure_ascii=False))
    elif args.cmd == "voice-fix":
        from engines.voice.fix import fix_word
        print(json.dumps(fix_word(args.video_id, args.word, args.tts, args.by), ensure_ascii=False, indent=1))
    elif args.cmd == "voice-accept":
        from engines.common import OUTPUTS
        from engines.voice.qa import accept_line
        print(json.dumps(accept_line(OUTPUTS / args.video_id, args.line, args.by, args.note), ensure_ascii=False))
        print(f"now re-run the gate: python studio.py produce data/scripts/{args.video_id}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
