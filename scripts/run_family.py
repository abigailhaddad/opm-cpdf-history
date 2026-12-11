"""Download -> verify md5 -> parse -> parquet -> upload to HF -> delete local. Resumable.
usage: python3 -I scripts/run_family.py [family ...] [--workers 3] [--only NAME ...]
Local disk holds at most a few in-flight files; the dataset lives on the Hub."""
import sys, json, os, subprocess, time, threading, queue, shutil, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cpdf.parse import family_of, parse_bytes, md5, ROOT
from huggingface_hub import HfApi, CommitOperationAdd

REPO = "abigailhaddad/opm-cpdf-1973-2014"
BASE = "https://archive.org/download/opm-federal-employment-data/"
STAGE = Path(os.environ.get("CPDF_STAGE", "/private/tmp/cpdf_stage")); STAGE.mkdir(parents=True, exist_ok=True)
api = HfApi()
ap = argparse.ArgumentParser(); ap.add_argument("families", nargs="*"); ap.add_argument("--workers", type=int, default=3)
ap.add_argument("--only", nargs="*"); ap.add_argument("--batch", type=int, default=8)
a = ap.parse_args()

man = [x for x in json.load(open(ROOT / "archive_manifest.json")) if not x["name"].endswith("SCTFILE.TXT")]
todo = []
for x in man:
    fam, snap = family_of(x["name"])
    if a.families and fam not in a.families: continue
    if a.only and not any(x["name"].endswith(o) for o in a.only): continue
    todo.append((x, fam, snap))
have = set(api.list_repo_files(REPO, repo_type="dataset"))
todo = [t for t in todo if f"data/{t[1]}/{t[2]}.parquet" not in have]
print(len(todo), "files to do", flush=True)

q, up = queue.Queue(), queue.Queue()
for t in todo: q.put(t)

def work():
    while True:
        try: x, fam, snap = q.get_nowait()
        except queue.Empty: return
        name = x["name"].rsplit("/", 1)[-1]; src = STAGE / f"{fam}__{name}"
        for attempt in range(4):
            try:
                subprocess.run(["curl", "-sfL", "--retry", "3", "-o", str(src), BASE + x["name"]], check=True)
                if os.path.getsize(src) != x["size"] or md5(src) != x["md5"]: raise RuntimeError("size/md5 mismatch")
                break
            except Exception as e:
                print("retry", name, attempt, e, flush=True); time.sleep(5)
        else:
            up.put(("FAIL", name, fam, snap)); continue
        df, st = parse_bytes(src.read_bytes(), fam, snap, x["name"])
        st.update(family=fam, snapshot=snap, source_file=name, source_bytes=x["size"], source_md5=x["md5"],
                  md5_verified=True, rows_equal_size_div_89=(len(df) * 89 == x["size"]) if fam.startswith("status") else None)
        out = STAGE / f"{fam}__{snap}.parquet"
        df.to_parquet(out, compression="zstd", index=False); src.unlink()
        st["parquet_bytes"] = out.stat().st_size
        up.put((out, f"data/{fam}/{snap}.parquet", st))

def uploader(n_expected):
    batch, done = [], 0
    def flush():
        nonlocal batch
        if not batch: return
        ops = [CommitOperationAdd(path_in_repo=p, path_or_fileobj=str(f)) for f, p, _ in batch]
        with open(STAGE / "stats.jsonl", "a") as j:              # stats first: never lost to an upload hiccup
            for f, p, st in batch: j.write(json.dumps(st) + "\n")
        for attempt in range(6):
            try: api.create_commit(REPO, repo_type="dataset", operations=ops, commit_message=f"add {len(ops)} parsed files"); break
            except Exception as e:
                print("upload error", attempt, repr(e)[:120], flush=True); time.sleep(20)
                present = set(api.list_repo_files(REPO, repo_type="dataset"))   # a timed-out commit may have landed
                if all(p in present for _, p, _ in batch): print("commit had landed; continuing", flush=True); break
        else: raise SystemExit("upload failed; staged files kept in " + str(STAGE))
        for f, p, st in batch: f.unlink()
        print("uploaded", [p for _, p, _ in batch][-1], flush=True); batch = []
    while done < n_expected:
        item = up.get(); done += 1
        if item[0] == "FAIL": print("FAILED", item, flush=True); continue
        batch.append(item)
        if len(batch) >= a.batch: flush()
    flush()

ws = [threading.Thread(target=work) for _ in range(a.workers)]
for w in ws: w.start()
uploader(len(todo))
for w in ws: w.join()
print("done", flush=True)
