"""Tests for cpdf/late.py (2014-09..2017-03 delimited files). Fixtures are synthetic: no real records."""
import pytest
from cpdf.late import parse_delimited, HEADER_2016, STATUS_COLS, DYNAMIC_COLS

STATUS_PIPE = "DOE|JANE|201409|TD-DEPARTMENT OF TRANSPORTATION|TD11-OFFICE|25|25-29|0 - 4 years|13|GS|11|1 - 2 years|2210-IT MANAGEMENT|A|85000.00|8|15|F|1"
DYN_PIPE = "ROE|RICHARD|20140727|CM-DEPARTMENT OF COMMERCE|CM63-BUREAU|AD|48|65 or more|Unspecified|04|GS|03|Less than 1 year|0303-CLERK|C|26617.00|30|I|2"
STATUS_SEMI = "NAME WITHHELD BY OPM;NAME WITHHELD BY OPM;201612;AR-ARMY;ARMC-MEDICAL;REDACTED;50-54;10 - 14 years;17-MASTER'S;GS-GENERAL SCHEDULE;13;10 - 14 years;0610;P;96164.00;8-ALL OTHER;10-CAREER;F-FULL-TIME;1-NSFTP"

def b(lines, term="\r\n"): return (term.join(lines) + term).encode()

def test_pipe_status_columns_and_values():
    df, st = parse_delimited(b([STATUS_PIPE, STATUS_PIPE]), "status", "|", False, "2014-09", "x.txt")
    assert list(df.columns)[:3] == ["source_file", "row_num", "snapshot"] and list(df.columns[3:-1]) == STATUS_COLS
    assert st["rows"] == 2 and st["wrong_field_count"] == 0
    r = df.iloc[0]
    assert (r.last_name, r.pay_plan, r.grade, r.adj_basic_pay, r.nsftp) == ("DOE", "GS", "11", "85000.00", "1")
    assert list(df.row_num) == [1, 2]

def test_dynamic_columns():
    df, st = parse_delimited(b([DYN_PIPE]), "dynamic", "|", False, "FY2014Q4_accessions", "a.txt")
    assert list(df.columns[3:-1]) == DYNAMIC_COLS
    assert df.iloc[0].acc_sep == "AD" and df.iloc[0].effective_date == "20140727"

def test_semicolon_with_header():
    df, st = parse_delimited(b([";".join(HEADER_2016), STATUS_SEMI]), "status", ";", True, "2016-12", "n.txt")
    assert st["rows"] == 1 and df.iloc[0].last_name == "NAME WITHHELD BY OPM" and df.iloc[0].file_date == "201612"

def test_wrong_header_is_an_error():
    bad = HEADER_2016[:]; bad[3] = "Employer"
    with pytest.raises(ValueError):
        parse_delimited(b([";".join(bad), STATUS_SEMI]), "status", ";", True, "2016-12", "n.txt")

def test_wrong_field_count_is_kept_and_flagged():
    short = "A|B|201409"; long_ = STATUS_PIPE + "|EXTRA"
    df, st = parse_delimited(b([STATUS_PIPE, short, long_]), "status", "|", False, "2014-09", "x.txt")
    assert len(df) == 3 and st["wrong_field_count"] == 2
    assert list(df.field_count) == [19, 3, 20]
    assert df.iloc[1].agency is None or str(df.iloc[1].agency) == "<NA>"       # missing fields are null, not dropped rows
    assert df.iloc[2].nsftp == "1|EXTRA"                                        # extra delimiter lands in the last field

def test_no_row_dropped_when_blank_line_present():
    df, st = parse_delimited(b([STATUS_PIPE, "", STATUS_PIPE]), "status", "|", False, "2014-09", "x.txt")
    assert len(df) == 3 and st["empty_lines"] == 1

def test_non_utf8_fails_loudly():
    with pytest.raises(UnicodeDecodeError):
        parse_delimited(b"\xff\xfe|x\r\n", "status", "|", False, "2014-09", "x.txt")

# ---- manifest-level checks (offline): the saved stats against OPM's own count sheets ----
import json
from pathlib import Path
_R = Path(__file__).resolve().parent.parent
_exp = {(e["family"], e["snapshot"]): e["expected"] for e in json.load(open(_R / "manifest/late_expected_counts.json"))}
_got = {(j["family"], j["snapshot"]): j for j in map(json.loads, open(_R / "manifest/stats_late.jsonl"))}

def test_all_58_files_present_and_clean():
    assert set(_exp) == set(_got) and len(_got) == 58
    assert all(j["md5_verified"] and j["wrong_field_count"] == 0 and j["empty_lines"] == 0 and j["bare_lf_lines"] == 0 for j in _got.values())
    assert all(j["rows"] == j["lines_by_independent_count"] for j in _got.values())   # parsed rows == CRLF count, a second way

def test_status_and_accessions_match_opm_counts_exactly():
    for k, j in _got.items():
        if "separations" not in k[1]: assert j["rows"] == _exp[k], k

def test_every_separation_file_is_short_of_opm_count():
    """Documented, unexplained: all 18 separation files have fewer rows than OPM's sheet states (between 2% and 6%)."""
    sep = {k: j for k, j in _got.items() if k[1].endswith("separations")}
    assert len(sep) == 18
    for k, j in sep.items():
        gap = (_exp[k] - j["rows"]) / _exp[k]
        assert 0.02 < gap < 0.06, (k, gap)
