"""Per-variable, per-family tests for the CPDF parser. Offline against tests/fixtures (real lines, names blanked).
Set CPDF_LIVE=1 to also run the live range-request test against archive.org."""
import json, os, re, subprocess
from pathlib import Path
import pandas as pd, pytest
from cpdf.parse import SPEC, ROOT, family_of, parse_bytes, field_pattern

FIX = Path(__file__).parent / "fixtures"
FAMILIES = list(SPEC["families"])
FIXTURES = sorted(FIX.glob("*.txt"))

def load(path):
    fam, snap, _ = path.stem.split("__")
    return fam, snap, parse_bytes(path.read_bytes(), fam, snap, path.name)[0]

CASES = [(p, f) for p in FIXTURES for f in SPEC["record_layouts"][SPEC["families"][p.stem.split("__")[0]]["layout"]]["fields"]]

# Real corrupt/odd source values found in the data (documented in README). Anything else failing a pattern fails the test.
KNOWN_BAD = {"pseudo_id": set(), "work_schedule": {"ÿ"}}

# ---- structure -------------------------------------------------------------------------------
@pytest.mark.parametrize("layout", ["status", "dynamic"])
def test_positions_contiguous_and_sum_to_line_length(layout):
    lay, end = SPEC["record_layouts"][layout], 0
    for name, f in lay["fields"].items():
        assert f["pos"][0] == end + 1, f"{layout}.{name} leaves a gap/overlap"
        end = f["pos"][1]
    assert end == lay["line_length"]

def test_every_archive_file_maps_to_exactly_one_family():
    man = [x["name"] for x in json.load(open(ROOT / "archive_manifest.json")) if not x["name"].endswith("SCTFILE.TXT")]
    fams = [family_of(n)[0] for n in man]
    assert {f: fams.count(f) for f in FAMILIES} == {"status_dod": 164, "status_nondod": 164, "dynamic_dod": 130, "dynamic_nondod": 130}
    seen = [family_of(n) for n in man]
    assert len(set(seen)) == len(seen), "two files claim the same family+snapshot"

def test_fixtures_cover_every_family():
    assert {p.stem.split("__")[0] for p in FIXTURES} == set(FAMILIES)

# ---- every variable x every fixture (family x era) ---------------------------------------------
@pytest.mark.parametrize("path,field", CASES, ids=[f"{p.stem}:{f}" for p, f in CASES])
def test_field_matches_pattern(path, field):
    fam, snap, df = load(path)
    f = SPEC["record_layouts"][SPEC["families"][fam]["layout"]]["fields"][field]
    pat = field_pattern(f, snap)
    if not pat: pytest.skip("free-text field")
    s = df[field].str.strip()
    bad = s[~s.str.fullmatch(pat)]
    bad = bad[~bad.isin(KNOWN_BAD.get(field, set()))]
    assert bad.empty, f"{fam} {snap} {field}: {bad.value_counts().head().to_dict()} !~ {pat}"

@pytest.mark.parametrize("fam", FAMILIES)
def test_each_field_carries_information_in_each_family(fam):
    """A variable that is constant in every fixture of a family means the slice is wrong (or it is masked: allow-listed)."""
    constant_ok = {"duty_station", "name", "nsftp_ind", "supervisory"}   # masked / redacted / sparse
    dfs = [load(p)[2] for p in FIXTURES if p.stem.startswith(fam + "__")]
    allv = pd.concat(dfs)
    for field in SPEC["record_layouts"][SPEC["families"][fam]["layout"]]["fields"]:
        if field in constant_ok: continue
        assert allv[field].nunique() > 1, f"{fam}.{field} is constant ({allv[field].iloc[0]!r}) across all fixtures"

# ---- behaviours called out by the source audit -----------------------------------------------
def test_row_count_equals_lines_and_padding_never_drops_rows():
    for p in FIXTURES:
        fam, snap, df = load(p)
        assert len(df) == p.read_bytes().count(b"\r\n"), p.name
        assert df["row_num"].tolist() == list(range(1, len(df) + 1))

def test_short_dynamic_row_is_right_padded_not_misparsed():
    # real 1982-style row trimmed after LOS (62 chars): later fields must be blank, earlier fields intact
    full = "003101868" + " " * 23 + "AF**" + "A " + "19821112" + " 20-24" + "GS" + "03" + "   1-2"
    assert len(full) == 62
    df, st = parse_bytes((full + "\r\n").encode(), "dynamic_dod", "1982-12", "x")
    r = df.iloc[0]
    assert (r.pseudo_id, r.agency, r.acc_sep_ind, r.effective_date, r.pay_plan, r.grade) == ("003101868", "AF**", "A ", "19821112", "GS", "03")
    assert r.duty_station == " " * 9 and r.occupation == "    " and r.adj_basic_pay == " " * 6 and r.work_schedule == " "
    assert bool(r.short_row) and st["short_rows"] == 1

def test_known_answer_status_row_typed_by_hand():
    # hand-typed from the FOIA PDF layout, offsets counted independently of layouts.yaml (and with no years-since-degree field)
    line = "000898655" + "X" * 23 + "20140630" + "AA00" + "110010001" + "50-54 " + "15" + "ES" + "00" + "20-24 " + "0905" + "P" + "161600" + "8" + "50" + "F" + "1"
    assert len(line) == 87
    r = parse_bytes((line + "\r\n").encode(), "status_nondod", "2014-06", "x")[0].iloc[0]
    assert (r.pseudo_id, r.file_date, r.agency, r.duty_station, r.age_range, r.education_level, r.pay_plan, r.grade, r.los_level,
            r.occupation, r.occ_category, r.adj_basic_pay, r.supervisory, r.appointment_type, r.work_schedule, r.nsftp_ind) == \
           ("000898655", "20140630", "AA00", "110010001", "50-54 ", "15", "ES", "00", "20-24 ", "0905", "P", "161600", "8", "50", "F", "1")

def test_december_status_files_carry_day_13_and_snapshot_comes_from_filename():
    dec = [p for p in FIXTURES if p.stem.startswith("status") and "-12__" in p.stem]
    assert dec, "need a December status fixture"
    for p in dec:
        fam, snap, df = load(p)
        assert snap.endswith("-12") and (df.file_date.str[4:] == "1213").all(), p.name
    assert family_of("Status_DoD_1973_12.txt")[1] == "1973-12"

@pytest.mark.parametrize("snap,ok,bad", [("1985-12", "A ", "AB"), ("1988-12", "S ", "ZZ"), ("1995-03", "SA", "A ")])
def test_acc_sep_vocabulary_changes_by_era(snap, ok, bad):
    f = SPEC["record_layouts"]["dynamic"]["fields"]["acc_sep_ind"]
    p = field_pattern(f, snap)
    assert re.fullmatch(p, ok.strip()) and not re.fullmatch(p, bad.strip())

def test_missing_pay_markers_per_era_are_accepted():
    f = SPEC["record_layouts"]["status"]["fields"]["adj_basic_pay"]["pattern"]
    for v in ("", "******", "000000", "161600"): assert re.fullmatch(f, v)
    assert not re.fullmatch(f, "16160X")

# ---- optional live check against the archive --------------------------------------------------
@pytest.mark.skipif(not os.environ.get("CPDF_LIVE"), reason="set CPDF_LIVE=1 for network test")
@pytest.mark.parametrize("name", ["data/1973-09-to-2014-06/non-dod/status/Status_Non_DoD_2014_06.txt",
                                  "data/1973-09-to-2014-06/dod/dynamic/SEP1986.DOD.FO05M4.TXT"])
def test_live_head_slice_parses_clean(name):
    raw = subprocess.run(["curl", "-sfL", "-r", "0-80000", "https://archive.org/download/opm-federal-employment-data/" + name],
                         capture_output=True, check=True).stdout
    raw = raw[: raw.rfind(b"\r\n") + 2]
    fam, snap = family_of(name)
    df, st = parse_bytes(raw, fam, snap, name)
    assert st["long_rows"] == 0 and not st["nonmatching"], st
