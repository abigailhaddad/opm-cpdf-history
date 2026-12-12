"""Second check on the 2014-09..2017-03 parquet: compare what is on the Hub with the raw archive bytes, field by field.
Dynamics files (small): every row. Status files (large): first and last N lines, fetched by byte range.
Writes proof/late_spotcheck.json (names blanked) and prints mismatches."""
import json, subprocess, sys, random
from urllib.parse import quote
from pathlib import Path
import duckdb
from huggingface_hub import get_token
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cpdf.late import STATUS_COLS, DYNAMIC_COLS
ROOT = Path(__file__).resolve().parent.parent; N = 2000
H = "hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data"; BASE = "https://archive.org/download/opm-federal-employment-data/"
c = duckdb.connect(); c.execute("install httpfs; load httpfs"); c.execute("set http_retries=8")
c.execute(f"create secret (type huggingface, token '{get_token()}')")
sys.path.insert(0, str(ROOT / "scripts"))
src = open(ROOT / "scripts/run_late.py").read(); ns = {"re": __import__("re")}
exec(src[src.index("def classify"):src.index("man = [")], ns); classify = ns["classify"]
stats = {(j["family"], j["snapshot"]): j for j in map(json.loads, open(ROOT / "manifest/stats_late.jsonl"))}
man = [x for x in json.load(open(ROOT / "archive_manifest_late.json")) if x["name"].endswith(".txt") and any(k in x["name"] for k in ("/status/", "/accessions/", "/separations/"))]
def get(url, rng=None):
    for a in range(5):
        cmd = ["curl", "-sfL", "--retry", "3"] + (["-r", rng] if rng else []) + [url]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode == 0: return r.stdout
    raise SystemExit("fetch failed " + url)
proof, bad, checked = [], 0, 0
for x in man:
    fam, kind, delim, hdr, snap, action = classify(x["name"])
    base = x["name"].rsplit("/", 1)[-1]
    if snap is None:      # Doc1/Doc2: month from stats by source file name
        snap = [k[1] for k, v in stats.items() if v["source_file"] == base][0]
    st = stats[(fam, snap)]; cols = STATUS_COLS if kind == "status" else DYNAMIC_COLS
    url = BASE + quote(x["name"]); p = f"{H}/{fam}/{snap}.parquet"
    nrows = c.execute(f"select count(*) from read_parquet('{p}')").fetchone()[0]
    assert nrows == st["rows"], (fam, snap, nrows, st["rows"])         # Hub row count == parse stats
    if kind == "dynamic":
        lines = get(url).decode("utf-8").split("\r\n")[:-1]; want = list(range(1, len(lines) + 1)); pairs = dict(zip(want, lines))
    else:
        head = get(url, f"0-{N * 700}").decode("utf-8", "ignore").split("\r\n")
        first = 2 if hdr else 1                      # row 1 is line 2 when there is a header
        head = head[1:] if hdr else head
        pairs = {i + 1: l for i, l in enumerate(head[:N])}
        size = x["size"]; tail = get(url, f"{size - N * 700}-{size - 1}").decode("utf-8", "ignore").split("\r\n")
        tail = [l for l in tail[1:] if l != ""]      # first piece may be partial
        pairs.update({nrows - len(tail) + 1 + i: l for i, l in enumerate(tail)})
    rn = sorted(pairs)
    df = c.execute(f"select * from read_parquet('{p}') where row_num in ({','.join(map(str, rn))})").df().set_index("row_num")
    sample = []
    for r in rn:
        parts = pairs[r].split(delim, len(cols) - 1)
        got = [None if v is None or str(v) == "<NA>" else v for v in (df.loc[r, c_] for c_ in cols)]
        parts += [None] * (len(cols) - len(parts))
        checked += 1
        if got != parts: bad += 1; print("MISMATCH", fam, snap, r, parts[:4], got[:4])
    for r in random.Random(1).sample(rn, min(3, len(rn))):    # three rows per file in the proof file, names blanked
        fields = pairs[r].split(delim, len(cols) - 1)
        sample.append({"row_num": r, "source_line": delim.join(["" , ""] + fields[2:]), "parquet": {k: df.loc[r, k] for k in cols[2:]}})
    proof.append({"family": fam, "snapshot": snap, "source": x["name"], "url": url, "rows_on_hub": int(nrows), "rows_compared": len(rn), "samples": sample})
    print(fam, snap, "rows", nrows, "compared", len(rn), flush=True)
json.dump(proof, open(ROOT / "proof/late_spotcheck.json", "w"), indent=1, default=str)
print("compared rows:", checked, "mismatches:", bad)
