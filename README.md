# OPM Central Personnel Data File, 1973–2014 (parsed)

Quarterly snapshots of the federal civilian workforce and the personnel actions behind them, parsed from the
fixed-width extracts that OPM released to BuzzFeed News under FOIA.

- **Data:** [`abigailhaddad/opm-cpdf-1973-2014`](https://huggingface.co/datasets/abigailhaddad/opm-cpdf-1973-2014) on Hugging Face (parquet, one file per source file).
- **Source:** [archive.org/details/opm-federal-employment-data](https://archive.org/details/opm-federal-employment-data), the BuzzFeed News upload ([write-up](https://www.buzzfeed.com/jsvine/sharing-hundreds-of-millions-of-federal-payroll-records)). The record layouts come from OPM's FOIA response letters in that item's `docs/` folder.
- **Usage examples:** [`examples.ipynb`](examples.ipynb).
- **Code table:** `codes/sct.parquet` is OPM's Standard Code Table (`SCTFILE.TXT`) in long form, for decoding agencies, pay plans, grades, occupations and so on.
- **Known defects:** `manifest/known_defects.parquet` has one row per flagged source row (family, snapshot, row_num, field, raw value, defect, note). Rows in the data are not altered; rebuild with `scripts/build_defects.py`.
- **Per-file stats:** `manifest/stats.jsonl` (rows, source md5, short rows, per-field pattern mismatches).
- **Proof:** `proof/status_spotcheck.json` lists random rows with the source URL, byte range and original line (names blanked).

## What is in it

| family | source files | what a row is |
|---|---|---|
| `status_nondod`, `status_dod` | quarterly snapshots (one file per quarter-end) | one employee record at the snapshot |
| `dynamic_nondod`, `dynamic_dod` | quarterly action files | one accession or separation, with its effective date |

DoD and non-DoD are separate releases (OPM referred the DoD request to DoD). Every column is the raw string
from the source; nothing is recoded, trimmed or typed. Added columns: `source_file`, `row_num`, `snapshot`
(`YYYY-MM`, from the **file name**), `short_row`. `layouts.yaml` is the single source of truth for column
positions and the value patterns each column is tested against.

## How it was parsed

1. Layouts were read from the FOIA letters, then **checked against the data** by four independent reviews, one per file
   family, each reading head/middle/tail slices of every file in its family. Where the PDF and the data disagree, the data wins:
   the status layout in the PDF lists a "years since degree" field that is not in the files (records are 87 characters, not 93).
2. Every file is downloaded, its md5 checked against the archive's, parsed by position, and written to parquet.
3. Every line becomes a row. Nothing is dropped. Values that do not match a column's pattern are counted per file in
   `manifest/stats.jsonl` and kept as they are.
4. `tests/` check every variable in every family against real lines from several eras (names blanked), plus hand-typed
   known-answer rows. `pytest` runs offline; `CPDF_LIVE=1 pytest` adds a network check.

## Read this before using it

- **Not total federal employment.** OPM's extract excludes, among others, the legislative and judicial branches, the White House,
  the Postal Service, TVA, the intelligence agencies, the Foreign Service and foreign nationals overseas. See the FOIA letter in the archive's `docs/`.
- **Rows are not people.** `pseudo_id` repeats within a snapshot. Check before counting heads (the notebook shows how).
- **Names.** Names are masked by OPM for sensitive occupations and agencies, and the IRS. All DoD rows are masked (`NAME WITHHELD BY AGENCY` or `NAME UNKNOWN`).
  Other non-DoD rows carry the name as released.
- **`file_date`** is the date written in the record. Every December status file says the 13th, not the 31st. Use `snapshot`.
- **Duty station** is fully masked (`#########` or `*********`) in essentially every DoD row. In non-DoD rows it is a real nine-character code (state, city, county; decode it with the `VX` table in `codes/sct.parquet`) in roughly 70–86% of rows, depending on the year, and fully masked in the rest.
- **Missing pay** is coded differently by era: blanks, `000000`, `******`, `######`.
- **Vocabulary changes by era.** The accession/separation indicator is a single letter (`A`/`S`) through September 1988 and a two-letter code after.
  Several codes are absent from OPM's own code table, so some values cannot be translated (the manifest lists them). Agency codes change shape over time.
- **Dynamics files hold late reports.** A file contains actions effective in its quarter plus earlier ones reported late. Three 1988 files are small late-report files, not full quarters.
  Do not read a drop in row counts across those files as a drop in actions.
- **Corrupt source rows exist** (misaligned fields, stray bytes). They are flagged in the manifest, not repaired.
- **Short rows.** Some 1982–87 dynamics rows are right-trimmed in the source; they are right-padded before slicing and marked `short_row`.

## Reproduce

```
pip install pandas pyarrow pyyaml huggingface_hub pytest
python3 scripts/make_fixtures.py        # real slices, names blanked
pytest
python3 scripts/run_family.py           # downloads, verifies md5, parses, uploads (resumable)
```
