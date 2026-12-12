"""Offline tests for manifest/known_defects.parquet (built by scripts/build_defects.py).
Counts were verified against raw source bytes (archive.org range reads) when the table was built."""
import json
from pathlib import Path
import duckdb, pytest

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "manifest" / "known_defects.parquet"
Q = lambda sql: duckdb.sql(sql.replace("T", f"read_parquet('{TABLE}')", 1)).fetchall()

EXPECTED = {   # (family, defect): rows
    ("status_dod", "bad_grade"): 1, ("status_dod", "grade_overwritten"): 1, ("status_dod", "numeric_pay_plan"): 1,
    ("status_dod", "numeric_work_schedule"): 1, ("status_dod", "stray_pipes"): 5,
    ("status_nondod", "bad_agency"): 4, ("status_nondod", "bad_grade"): 1, ("status_nondod", "corrupt_byte"): 1408,
    ("status_nondod", "grade_overwritten"): 172, ("status_nondod", "malformed_pay"): 16,
    ("status_nondod", "numeric_pay_plan"): 201, ("status_nondod", "single_digit_education"): 101,
    # added after the 2026-12 audit
    ("status_dod", "pay_099999"): 1031, ("status_nondod", "pay_099999"): 1372,
    ("status_dod", "pay_over_300k_low_grade"): 52, ("status_nondod", "pay_over_300k_low_grade"): 89,
    ("status_dod", "pay_scale_break"): 11635, ("status_nondod", "pay_scale_break"): 42387,
    ("status_nondod", "name_byte_9b"): 31,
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
    """173 of 202 numeric pay plans have agency == grade || pay_plan: those fields hold a copy of the agency code.
    The agency itself is real (sampled 36 rows: same agency in the neighbouring quarter in 33; 3 changed jobs)."""
    n_over = Q("select count(*) from T where defect='numeric_pay_plan' and note like 'pay plan and grade fields hold a copy%'")[0][0]
    assert n_over == 173
    assert Q("select count(*) from T where defect='grade_overwritten'")[0][0] == 173
    # the pay_plan and grade flags point at the same rows
    a = set(Q("select fam, snapshot, row_num from T where defect='grade_overwritten'"))
    b = set(Q("select fam, snapshot, row_num from T where defect='numeric_pay_plan' and note like 'pay plan and grade fields hold a copy%'"))
    assert a == b and len(a) == 173

def test_six_bad_agency_or_grade_rows():
    """Raw bytes checked 2026-12-12 (archive.org range reads): the six rows that fit no pattern."""
    got = sorted(Q("select fam, snapshot, row_num, raw_value from T where defect in ('bad_agency','bad_grade')"))
    assert got == sorted([("status_dod", "1974-09", 561939, "0-"), ("status_nondod", "1973-09", 1001791, "04GS"),
                          ("status_nondod", "1973-12", 997847, "04GS"), ("status_nondod", "1974-03", 1021364, "04GS"),
                          ("status_nondod", "1974-09", 1041148, "00AD"), ("status_nondod", "1975-06", 770139, "/1")])

def test_defect_scopes():
    assert {r[0] for r in Q("select snapshot from T where defect='single_digit_education'")} <= {f"{y}-{m:02d}" for y in range(1974, 1978) for m in (3, 6, 9, 12)}
    first, last = Q("select min(snapshot), max(snapshot) from T where defect='corrupt_byte'")[0]
    assert (first, last) == ("1988-09", "1989-12")


def test_pay_scale_break_rows_are_in_range_and_period():
    assert Q("select min(snapshot), max(snapshot), min(try_cast(raw_value as int)), max(try_cast(raw_value as int)) from T where defect='pay_scale_break'")[0] == ("1986-12", "1988-03", 1, 979)

def test_pay_over_300k_rows():
    lo, hi, mn = Q("select min(snapshot), max(snapshot), min(try_cast(raw_value as int)) from T where defect='pay_over_300k_low_grade'")[0]
    assert (lo, hi) == ("1986-12", "1987-06") and mn >= 300000

def test_pay_099999_only_flags_1973_76_and_value():
    assert Q("select min(snapshot), max(snapshot), count(distinct raw_value) from T where defect='pay_099999'")[0] == ("1973-09", "1976-12", 1)

def test_name_byte_9b_period():
    assert Q("select min(snapshot), max(snapshot) from T where defect='name_byte_9b'")[0] == ("1977-06", "1981-09")
