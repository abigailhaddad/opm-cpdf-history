"""Compare rows in each parsed 2014-09..2017-03 file with the count OPM stated in its file-count spreadsheets.
usage: python3 -I scripts/verify_late.py [stats_late.jsonl]   (default manifest/stats_late.jsonl)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
exp = {(e["family"], e["snapshot"]): e for e in json.load(open(ROOT / "manifest/late_expected_counts.json"))}
got = {(j["family"], j["snapshot"]): j for j in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else ROOT / "manifest/stats_late.jsonl"))}
bad = 0
for k in sorted(set(exp) | set(got)):
    e, g = exp.get(k), got.get(k)
    if not e or not g:
        print("MISSING", k, "no expected count" if not e else "not parsed"); bad += 1; continue
    d = e["expected"] - g["rows"]
    if d: bad += 1
    print(f"{k[0]:20} {k[1]:22} parsed {g['rows']:>9,}  OPM states {e['expected']:>9,}  gap {d:>7,} ({d / e['expected']:.1%})")
print("snapshots with a gap or missing:", bad, "of", len(set(exp) | set(got)))
