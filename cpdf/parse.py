"""YAML-driven parser for the OPM CPDF fixed-width extracts. Raw strings in, raw strings out."""
import hashlib, re
from pathlib import Path
import pandas as pd, yaml

ROOT = Path(__file__).resolve().parent.parent
SPEC = yaml.safe_load(open(ROOT / "layouts.yaml"))
MONTHS = {"MAR": 3, "JUN": 6, "SEP": 9, "DEC": 12}


def family_of(name):
    """(family, 'YYYY-MM') for a source file name (basename or archive path)."""
    base = name.rsplit("/", 1)[-1]
    for fam, f in SPEC["families"].items():
        if ("/" in name and f["source_dir"] not in name):
            continue
        m = re.match(f["name_regex"], base)
        if m:
            g = m.groupdict()
            mon = int(g["month"]) if "month" in g else MONTHS[g["mon"]]
            return fam, f"{g['year']}-{mon:02d}"
    raise ValueError(f"no family matches {name}")


def field_pattern(field, snapshot):
    """Regex for a field in a given snapshot (YYYY-MM), honoring era overrides."""
    for e in field.get("eras", []):
        if e.get("from", "0000-00") <= snapshot <= e.get("until", "9999-99"):
            return e["pattern"]
    return field.get("pattern")


def parse_bytes(data, family, snapshot, source_file):
    """-> (DataFrame of raw strings, stats dict). Never drops a line."""
    lay = SPEC["record_layouts"][SPEC["families"][family]["layout"]]
    width = lay["line_length"]
    text = data.decode("latin-1")
    lines = text.split("\r\n")
    trailer = lines.pop() if lines and lines[-1] == "" else None   # empty after final CRLF
    stats = {"bare_lf_lines": sum("\n" in l for l in lines), "ctrl_z_trailer": trailer not in (None, "")}
    if stats["bare_lf_lines"]:   # fall back: split those on \n too, but report it
        lines = [p for l in lines for p in l.split("\n")]
    s = pd.Series(lines, dtype="string")
    n = s.str.len()
    stats.update(rows=len(s), short_rows=int((n < width).sum()), long_rows=int((n > width).sum()))
    s = s.str.pad(width, side="right", fillchar=" ").str.slice(0, width)
    df = pd.DataFrame({k: s.str.slice(v["pos"][0] - 1, v["pos"][1]) for k, v in lay["fields"].items()})
    df["short_row"] = (n < width).to_numpy()
    df.insert(0, "snapshot", snapshot)
    df.insert(0, "row_num", range(1, len(df) + 1))
    df.insert(0, "source_file", source_file.rsplit("/", 1)[-1])
    # per-field count of values that do not match the YAML pattern (flagged, never dropped)
    bad = {}
    for k, v in lay["fields"].items():
        p = field_pattern(v, snapshot)
        if p:
            ok = df[k].str.strip().str.fullmatch(p)
            bad[k] = int((~ok.fillna(False)).sum())
    stats["nonmatching"] = {k: c for k, c in bad.items() if c}
    return df, stats


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
