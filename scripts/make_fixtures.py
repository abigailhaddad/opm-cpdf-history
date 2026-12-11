"""Pull small real slices (HTTP Range) from each family at several eras; blank the name field; save as test fixtures."""
import sys, json, subprocess
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cpdf.parse import family_of, SPEC, ROOT
BASE = "https://archive.org/download/opm-federal-employment-data/"
ERAS = ["1973", "1982", "1985", "1988", "1989", "1991", "1995", "2001", "2008", "2013"]
man = [x for x in json.load(open(ROOT / "archive_manifest.json")) if not x["name"].endswith("SCTFILE.TXT")]
out = ROOT / "tests" / "fixtures"; out.mkdir(parents=True, exist_ok=True)
for fam in SPEC["families"]:
    lay = SPEC["record_layouts"][SPEC["families"][fam]["layout"]]; w = lay["line_length"]
    files = sorted((family_of(x["name"])[1], x) for x in man if x["name"] != "" and family_of(x["name"])[0] == fam)
    for era in ERAS:
        cand = [(s, x) for s, x in files if s.startswith(era)]
        if not cand: continue
        for pick in {cand[0][0]: cand[0], cand[-1][0]: cand[-1]}.values():   # first and last snapshot of that year
            snap, x = pick
            for part, rng in (("head", "0-45000"), ("tail", f"{max(0, x['size'] - 45000)}-{x['size']}")):
                raw = subprocess.run(["curl", "-sfL", "--retry", "3", "-r", rng, BASE + x["name"]], capture_output=True, check=True).stdout
                lines = raw.decode("latin-1").split("\r\n")
                lines = lines[1:-1] if part == "tail" else lines[:-1]       # drop partial boundary line
                lines = [l[:9] + " " * 23 + l[32:] for l in lines[:25]]     # blank the name field
                (out / f"{fam}__{snap}__{part}.txt").write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
print(len(list(out.glob("*.txt"))), "fixtures")
