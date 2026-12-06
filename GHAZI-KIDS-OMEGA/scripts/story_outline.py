"""Print a script's story outline (scene, set/bg, cast, props, lines) in a few lines: python scripts/story_outline.py <script.json>..."""
import json
import sys

for path in sys.argv[1:]:
    s = json.load(open(path, encoding="utf-8"))
    print(f"== {s['id']} | {s.get('age_band')} | {s.get('learning_goal')}")
    for i, sc in enumerate(s["scenes"]):
        vis = sc.get("visual", {})
        props = [p["kind"] for p in vis.get("props", [])] + ([vis["type"]] if vis.get("type") else [])
        print(f" s{i} {sc.get('set') or sc.get('bg')} cast={sc['cast']} props={props}")
        for ln in sc["lines"]:
            print(f"    {ln['who']}: {ln.get('say') or '[' + str(ln.get('caption') or ln.get('dur')) + ']'}")
