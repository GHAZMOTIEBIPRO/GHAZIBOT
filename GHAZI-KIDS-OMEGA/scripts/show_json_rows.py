"""Print selected fields of a JSON list, one row per line: python scripts/show_json_rows.py file.json key1 key2 ..."""
import json
import sys

for r in json.load(open(sys.argv[1], encoding="utf-8")):
    print(" | ".join(str(r.get(k, "")) for k in sys.argv[2:]))
