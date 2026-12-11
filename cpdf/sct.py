"""CPDF Standard Code Table (SCTFILE.TXT) -> long-format DataFrame. Layout: FOIA letter p.6 (positions 1-based inclusive)."""
import pandas as pd
CODE_FIELDS = [("table_id", 1, 2), ("data_code", 3, 11), ("code_from_1", 12, 17), ("code_until_1", 18, 23),
               ("code_from_2", 24, 29), ("code_until_2", 30, 35)]
TRANS = [(i, 36 + (i - 1) * 52 + 0, 75 + (i - 1) * 52) for i in range(1, 7)]   # translation i: 40 chars, then from/until (6+6)
# translation starts: 36, 88, 140, 192, 244, 296 ; each followed by from (6) and until (6) dates
def parse_sct(data):
    lines = [l for l in data.decode("latin-1").split("\r\n") if l.strip("\x1a ")]
    s = pd.Series(lines, dtype="string").str.pad(347, side="right", fillchar=" ").str.slice(0, 347)
    out = {n: s.str.slice(a - 1, b) for n, a, b in CODE_FIELDS}
    for i, a, _ in TRANS:
        out[f"translation_{i}"] = s.str.slice(a - 1, a + 39)
        out[f"trans_from_{i}"] = s.str.slice(a + 39, a + 45)
        out[f"trans_until_{i}"] = s.str.slice(a + 45, a + 51)
    df = pd.DataFrame(out)
    df.insert(0, "row_num", range(1, len(df) + 1))
    return df
