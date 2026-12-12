"""Parser for the 2014-09..2017-03 files (delimited text, one row per line, labels spelled out).

Two layouts, both 19 fields, all values kept as raw strings:
  * 2014-09..2016-09 (status, accessions, separations): pipe-delimited, NO header row, CRLF.
  * 2016-12, 2017-03 (status only): semicolon-delimited, header row, CRLF.
Status and dynamics (accession/separation) files differ in which 19 columns they hold.
No line is dropped: rows whose field count is wrong are kept, split as far as possible, and flagged.
"""
import re
import pandas as pd

STATUS_COLS = ["last_name", "first_name", "file_date", "agency", "subagency", "state", "age_range",
               "ysd_range", "education_level", "pay_plan", "grade", "los_level", "occupation",
               "patco", "adj_basic_pay", "supervisory_status", "toa", "work_schedule", "nsftp"]
DYNAMIC_COLS = ["last_name", "first_name", "effective_date", "agency", "subagency", "acc_sep", "state",
                "age_range", "ysd_range", "education_level", "pay_plan", "grade", "los_level",
                "occupation", "patco", "adj_basic_pay", "toa", "work_schedule", "nsftp"]
# header labels in the 2016-12/2017-03 files -> our column names (checked against the header line)
HEADER_2016 = ["Last Name", "First Name", "File Date", "Agency", "SubAgency", "State", "Age Range",
               "YSD Range", "Education Level", "Pay Plan", "Grade", "LOS Level", "Occupation", "PATCO",
               "Adjusted Basic Pay", "Supervisory Status", "TOA", "Work Schedule", "NSFTP Indicator"]


def parse_delimited(data, kind, delim, has_header, snapshot, source_file):
    """data: bytes. kind: 'status' or 'dynamic'. -> (DataFrame of raw strings, stats dict)."""
    cols = STATUS_COLS if kind == "status" else DYNAMIC_COLS
    text = data.decode("utf-8")           # fails loudly if a file is not UTF-8
    lines = text.split("\r\n")
    trailer = lines.pop() if lines and lines[-1] == "" else None
    stats = {"bare_lf_lines": sum("\n" in l for l in lines), "ctrl_z_trailer": trailer not in (None, "")}
    if stats["bare_lf_lines"]:
        lines = [p for l in lines for p in l.split("\n")]
    if has_header:
        header = lines.pop(0).split(delim)
        if header != HEADER_2016:
            raise ValueError(f"unexpected header in {source_file}: {header}")
    s = pd.Series(lines, dtype="string")
    n_delim = s.str.count(re.escape(delim))
    df = s.str.split(delim, n=len(cols) - 1, expand=True)
    for i in range(df.shape[1], len(cols)):
        df[i] = pd.NA
    df.columns = cols
    df = df.astype("string")
    df["field_count"] = (n_delim + 1).astype("int16").to_numpy()
    df.insert(0, "snapshot", snapshot)
    df.insert(0, "row_num", range(1, len(df) + 1))
    df.insert(0, "source_file", source_file.rsplit("/", 1)[-1])
    stats.update(rows=len(df), wrong_field_count=int((df["field_count"] != len(cols)).sum()),
                 empty_lines=int((s.str.len() == 0).sum()))
    return df, stats
