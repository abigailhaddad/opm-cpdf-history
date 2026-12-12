"""2014-09..2017-03 files: download -> verify md5 -> parse -> parquet -> upload to HF -> delete local.
usage: python3 -I scripts/run_late.py [--only SUBSTRING ...]   (one file at a time; resumable)
Dynamics = accession and separation files (FY2014Q4..FY2016Q4); status = quarterly 2014-09..2017-03."""
import sys, json, os, re, subprocess, argparse
from urllib.parse import quote
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cpdf.parse import md5, ROOT
from cpdf.late import parse_delimited
from huggingface_hub import HfApi

REPO = "abigailhaddad/opm-cpdf-1973-2014"
BASE = "https://archive.org/download/opm-federal-employment-data/"
STAGE = Path(os.environ.get("CPDF_STAGE", "/private/tmp/cpdf_stage_late")); STAGE.mkdir(parents=True, exist_ok=True)
api = HfApi()
ap = argparse.ArgumentParser(); ap.add_argument("--only", nargs="*"); a = ap.parse_args()


def classify(name):
    """-> (family, kind, delim, has_header, snapshot or None, extra)"""
    dod = "/dod/" in name
    base = name.rsplit("/", 1)[-1]
    if "/status/" in name:
        fam = "late_status_dod" if dod else "late_status_nondod"
        m = re.search(r"(\d{4})(\d{2})\.txt$", base)
        if name.startswith("data/2014-09"):
            m = re.match(r"(?:Non_)?DoD_(\d{4})(\d{2})\.txt$", base) or re.match(r"Non_DoD_(\d{4})(\d{2})\.txt$", base)
            return fam, "status", "|", False, f"{m[1]}-{m[2]}", None
        return fam, "status", ";", True, (f"{m[1]}-{m[2]}" if "Doc" not in base else None), None
    m = re.match(r"(Accessions|Separations) (?:Non_)?DoD (FY\d{4}Q\d)\.txt$", base)
    fam = "late_dynamic_dod" if dod else "late_dynamic_nondod"
    return fam, "dynamic", "|", False, f"{m[2]}_{m[1].lower()}", m[1][:-1].lower()


man = [x for x in json.load(open(ROOT / "archive_manifest_late.json"))
       if x["name"].endswith(".txt") and ("/status/" in x["name"] or "/accessions/" in x["name"] or "/separations/" in x["name"])]
have = set(api.list_repo_files(REPO, repo_type="dataset"))
print(len(man), "data files in archive manifest", flush=True)
for x in man:
    if a.only and not any(o in x["name"] for o in a.only): continue
    fam, kind, delim, hdr, snap, action = classify(x["name"])
    if snap and f"data/{fam}/{snap}.parquet" in have: continue
    base = x["name"].rsplit("/", 1)[-1]; src = STAGE / base.replace(" ", "_")
    for attempt in range(4):
        try:
            subprocess.run(["curl", "-sfL", "--retry", "3", "-o", str(src), BASE + quote(x["name"])], check=True)
            if src.stat().st_size != x["size"] or md5(src) != x["md5"]: raise RuntimeError("size/md5 mismatch")
            break
        except Exception as e: print("retry", base, attempt, e, flush=True)
    else: raise SystemExit("download failed " + base)
    raw = src.read_bytes()
    df, st = parse_delimited(raw, kind, delim, hdr, snap or "", base)
    if snap is None:        # 2016-12 DoD files are named Doc1/Doc2: take the month from the data itself
        d = df["file_date"].unique().tolist(); assert len(d) == 1, d
        snap = f"{d[0][:4]}-{d[0][4:6]}"
        df["snapshot"] = snap
    if action: df.insert(3, "action_type", action)
    st["lines_by_independent_count"] = raw.count(b"\r\n") - (1 if hdr else 0)    # a second way to count rows
    if st["lines_by_independent_count"] + (0 if raw.endswith(b"\r\n") else 1) != st["rows"]:
        print("ROW COUNT MISMATCH", base, st, flush=True)
    st.update(family=fam, snapshot=snap, source_file=base, source_bytes=x["size"], source_md5=x["md5"], md5_verified=True)
    out = STAGE / f"{fam}__{snap}.parquet"; df.to_parquet(out, compression="zstd", index=False)
    st["parquet_bytes"] = out.stat().st_size
    with open(STAGE / "stats_late.jsonl", "a") as j: j.write(json.dumps(st) + "\n")
    for attempt in range(6):
        try:
            api.upload_file(path_or_fileobj=str(out), path_in_repo=f"data/{fam}/{snap}.parquet", repo_id=REPO, repo_type="dataset",
                            commit_message=f"add {fam} {snap}"); break
        except Exception as e:
            print("upload error", attempt, repr(e)[:120], flush=True)
            if f"data/{fam}/{snap}.parquet" in set(api.list_repo_files(REPO, repo_type="dataset")): print("had landed", flush=True); break
    else: raise SystemExit("upload failed; kept " + str(out))
    out.unlink(); src.unlink(); del raw, df
    print("done", fam, snap, st["rows"], "wrong_fc", st["wrong_field_count"], flush=True)
print("all done", flush=True)
