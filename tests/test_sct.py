import pandas as pd
from cpdf.sct import parse_sct
from pathlib import Path
SCT = pd.read_parquet(Path(__file__).resolve().parent.parent / "codes" / "sct.parquet")

def test_record_count_matches_foia_letter():
    assert len(SCT) == 55031          # "SCTFILE.TXT (55,031 records)" in OPM's 2015-02-11 letter

def test_tables_are_exactly_those_listed_in_pdf_note_1():
    assert set(SCT.table_id) == {"AG", "AH", "EV", "GF", "LA", "SU", "VK", "VM", "VX", "WS", "XB"}

def test_known_translations_typed_by_hand():
    def tr(t, c): return SCT[(SCT.table_id == t) & (SCT.data_code.str.strip() == c)].translation_1.str.strip().tolist()
    assert tr("LA", "GS") == ["GENERAL SCHEDULE"]
    assert tr("AG", "AA00") == ["ADMIN CONFERENCE OF THE UNITED STATES"]

def test_synthetic_short_record_is_padded():
    rec = "LAGS       197206999999" + " " * 12
    df = parse_sct((rec + "\r\n").encode())
    assert df.iloc[0].table_id == "LA" and df.iloc[0].data_code.strip() == "GS" and df.iloc[0].translation_1.strip() == ""
