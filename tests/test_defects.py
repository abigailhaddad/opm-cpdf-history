"""Offline tests for manifest/known_defects.parquet (built by scripts/build_defects.py).
Counts were verified against raw source bytes (archive.org range reads) when the table was built."""
import json
from pathlib import Path
import duckdb, pytest

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "manifest" / "known_defects.parquet"
Q = lambda sql: duckdb.sql(sql.replace("T", f"read_parquet('{TABLE}')", 1)).fetchall()

EXPECTED = {   # (family, defect): rows
    ("status_dod", "bad_grade"): 1, ("status_dod", "numeric_pay_plan"): 1, ("status_dod", "stray_pipes"): 5,
    ("status_nondod", "bad_agency"): 4, ("status_nondod", "bad_grade"): 1, ("status_nondod", "corrupt_byte"): 1408,
    ("status_nondod", "malformed_pay"): 16, ("status_nondod", "numeric_pay_plan"): 201,
    ("status_nondod", "single_digit_education"): 101,
}

def test_columns():
    cols = [r[0] for r in duckdb.sql(f"describe select * from read_parquet('{TABLE}')").fetchall()]
    assert cols == ["fam", "snapshot", "row_num", "field", "raw_value", "defect", "note"]

def test_counts_per_family_and_defect():
    got = {(f, d): n for f, d, n in Q("select fam, defect, count(*) from T group by 1,2")}
    assert got == EXPECTED

def test_total_and_no_duplicates():
    n, u = Q("select count(*), count(distinct (fam, snapshot, row_num, field, defect)) from T")[0]
    assert n == u == sum(EXPECTED.values())

def test_row_nums_exist_in_source_files():
    rows = {(j["family"], j["snapshot"]): j["rows"] for j in map(json.loads, open(ROOT / "manifest" / "stats.jsonl"))}
    for fam, snap, lo, hi in Q("select fam, snapshot, min(row_num), max(row_num) from T group by 1,2"):
        assert (fam, snap) in rows, f"{fam} {snap} is not a parsed snapshot"
        assert 1 <= lo and hi <= rows[(fam, snap)], f"{fam} {snap} row_num out of range"

def test_four_malformed_pay_rows_are_033_blank_blank_0():
    """Raw bytes of Status_Non_DoD_1991_06.txt checked: 12 rows are '0     ', 4 are '033  0'."""
    got = dict(Q("select raw_value, count(*) from T where defect='malformed_pay' group by 1"))
    assert {k.rstrip(): v for k, v in got.items()} == {"0": 12, "033  0": 4}
    assert {r[0] for r in Q("select snapshot from T where defect='malformed_pay'")} == {"1991-06"}

def test_numeric_pay_plan_overwrite_split():
    n_over = Q("select count(*) from T where defect='numeric_pay_plan' and note like 'agency code written over%'")[0][0]
    assert n_over == 173 and sum(v for (f, d), v in EXPECTED.items() if d == "numeric_pay_plan") == 202

def test_defect_scopes():
    assert {r[0] for r in Q("select snapshot from T where defect='single_digit_education'")} <= {f"{y}-{m:02d}" for y in range(1974, 1978) for m in (3, 6, 9, 12)}
    first, last = Q("select min(snapshot), max(snapshot) from T where defect='corrupt_byte'")[0]
    assert (first, last) == ("1988-09", "1989-12")
