# OPM Central Personnel Data File, 1973–2017 (parsed)

Quarterly snapshots of the federal civilian workforce and the personnel actions behind them, parsed from the
extracts that OPM released to BuzzFeed News under FOIA: fixed-width files for 1973–2014 and delimited text files for 2014–2017.

- **Data:** [`abigailhaddad/opm-cpdf-1973-2014`](https://huggingface.co/datasets/abigailhaddad/opm-cpdf-1973-2014) on Hugging Face (parquet, one file per source file).
- **Source:** [archive.org/details/opm-federal-employment-data](https://archive.org/details/opm-federal-employment-data), the BuzzFeed News upload ([write-up](https://www.buzzfeed.com/jsvine/sharing-hundreds-of-millions-of-federal-payroll-records)). The record layouts come from OPM's FOIA response letters in that item's `docs/` folder.
- **Usage examples:** [`examples.ipynb`](examples.ipynb).
- **Code table:** `codes/sct.parquet` is OPM's Standard Code Table (`SCTFILE.TXT`) in long form, for decoding agencies, pay plans, grades, occupations and so on.
- **Known defects:** `manifest/known_defects.parquet` has one row per flagged source row (family, snapshot, row_num, field, raw value, defect, note). Rows in the data are not altered; rebuild with `scripts/build_defects.py`.
- **Per-file stats:** `manifest/stats.jsonl` (rows, source md5, short rows, per-field pattern mismatches).
- **Proof:** `proof/status_spotcheck.json` (1973–2014) and `proof/late_spotcheck.json` (2014–2017) list rows with the source URL, byte range and original line (names blanked).

## What is in it

| family | source files | what a row is |
|---|---|---|
| `status_nondod`, `status_dod` | quarterly snapshots (one file per quarter-end) | one employee record at the snapshot |
| `dynamic_nondod`, `dynamic_dod` | quarterly action files | one accession or separation, with its effective date |

DoD and non-DoD are separate releases (OPM referred the DoD request to DoD). Every column is the raw string
from the source; nothing is recoded, trimmed or typed. Added columns: `source_file`, `row_num`, `snapshot`
(`YYYY-MM`, from the **file name**), `short_row`. `layouts.yaml` is the single source of truth for column
positions and the value patterns each column is tested against.

## The 2014-09 to 2017-03 files (a different format)

The last two FOIA releases are not fixed-width. They are pipe- or semicolon-delimited text with the labels spelled out
(`GS-GENERAL SCHEDULE`, `AR-DEPARTMENT OF THE ARMY`), and **they have no `pseudo_id`**: a person cannot be followed across
snapshots except by name, and DoD names are masked. They are in the same Hugging Face dataset under four more families,
parsed by `cpdf/late.py` and `scripts/run_late.py`:

| family | files | what a row is |
|---|---|---|
| `late_status_nondod`, `late_status_dod` | one per quarter-end, 2014-09 to 2017-03 | one employee record |
| `late_dynamic_nondod`, `late_dynamic_dod` | one per fiscal quarter and action type, FY2014Q4 to FY2016Q4 | one accession or one separation (`action_type`) |

- Columns are the 19 fields of OPM's record-format spreadsheets (`last_name`, `first_name`, `file_date` or `effective_date`, `agency`,
  `subagency`, `acc_sep`, `state`, `age_range`, `ysd_range`, `education_level`, `pay_plan`, `grade`, `los_level`, `occupation`, `patco`,
  `adj_basic_pay`, `supervisory_status` (status only), `toa`, `work_schedule`, `nsftp`) plus `source_file`, `row_num`, `snapshot`, `field_count`.
  Values are raw strings. Their form changes inside the period: in the 2014-09 to 2016-09 files `agency`, `subagency` and `occupation` carry code plus label (`AR-DEPARTMENT OF THE ARMY`) and the other coded fields carry the bare code (`GS`, `13`, `15`); in the 2016-12 and 2017-03 files every coded field carries code plus label (`GS-GENERAL SCHEDULE`). Strip or split before comparing across the two.
- Dynamics snapshots are named `FY2015Q2_accessions` or `FY2015Q2_separations`. The FY2016Q4 files stop at the end of August 2016.
- The two DoD files for 2016-12 and 2017-03 are named `17-F-1232-Doc1.txt` and `Doc2.txt` in the archive; the month comes from the `file_date` column.
- `codes/translations_2014_2016/` holds OPM's own translation tables for these files, unchanged. DoD and non-DoD copies are byte-identical.
- **Row counts against OPM's own count sheets** (`manifest/late_expected_counts.json`, `scripts/verify_late.py`): every status file and every accession file matches exactly.
  **Every separation file has fewer rows than the sheet states** (DoD and non-DoD, all nine quarters). Raw line counts equal parsed rows and every file passes its md5 check, so the difference is in the released files.
  **Checked against OPM's Federal Workforce Data (data.opm.gov), 2026-12-12** (`scripts/check_separations_vs_fwd.py`, table in `proof/separations_vs_fwd.csv`; separations matched on effective month, current file versions): for FY2014Q4 the count sheet equals the data.opm.gov count exactly (non-DoD 41,622, DoD 23,596), and through FY2016Q1 the sheet is within 70 rows of it (FWD is later, so it has picked up late-reported actions; the difference grows to 148, 549 and 2,472 rows in the last three quarters), so the sheet is right and the released files are short. Over the nine quarters the files hold 477,032 separations against 500,320 on data.opm.gov (23,288 fewer, 3.4% to 5.5% a quarter, 10.4% in the cut-off FY2016Q4). Almost all of it is one code group: data.opm.gov's `OTHER SEPARATION` has 29,291 rows against 9,233 here (our `SL`, `SK` and `SI` combined; data.opm.gov does not split them, so that grouping is an assumption). Every other code is within 1.2% (SA -1.2%, SC -1.1%, SJ -0.5%, SB -0.5%, SG -0.2%, SE -0.2%, SD -0.1%, SH exact, with our `SF` added to `SG`); part of that small remainder is the same late reporting. The shortfall is spread across agencies in about the same proportion and skews to younger workers (age 20-24: 153 rows on data.opm.gov against 25 here in FY2015Q4). We do not know why the release omits them.
- `proof/late_spotcheck.json` lists rows from every file next to the raw source line (names blanked); `scripts/proof_late.py` compared the uploaded parquet with the archive bytes field by field for every row of the dynamics files and for the first and last lines of every status file.
- Non-DoD names in these years are real, as in the earlier releases. DoD names are `NAME WITHHELD BY OPM` or `NAME WITHHELD BY AGENCY`.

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
- **Corrupt source rows exist** (misaligned fields, stray bytes). They are flagged in `manifest/known_defects.parquet`, not repaired. In 173 rows (172 non-DoD, 1 DoD) the pay plan and grade fields hold a copy of the agency code, so the real pay plan and grade are lost. The agency in those rows is the real one (raw bytes of the DoD row, 1982-03 row 203063: `AF0T` in the agency field, `0T` in pay plan, `AF` in grade). Another 29 non-DoD rows have a numeric pay plan without that pattern: 24 rows `01`/`HE` in 1973-12 (agency PM00, blank appointment type, among ordinary GS rows), 1 row `06`/`**` in 1974-03, and 4 rows `00`/`03` for one person in 1982-09 to 1983-06. Cause not established; all 201 non-DoD rows are flagged `numeric_pay_plan`.
- **`pseudo_id` (1973-2014 only)** linked the same person across snapshots in every sample we tested (names matched in every testable pair), but it repeats within a snapshot for a small share of rows and is absent from the later files.
- **DoD pay bands.** In 2006–2009 many DoD employees were on pay-band plans (`YA`, `YC`, `YD`), so DoD grade series have a gap there.
- **Pay recorded in the wrong units, 1986-12 to 1988-03.** About 7,000 non-DoD and 2,000 DoD rows a quarter have pay of 1-979 (under 20 rows a quarter before, about 140 after). For the same people in neighbouring quarters the pay is about 100 times higher (median ratio 100.2 and 100.3 over 5,247 and 5,867 matched people, non-DoD), so the value is most likely pay in hundreds of dollars. This is not proven. Rows are flagged `pay_scale_break` and not changed. A further 141 rows in 1986-12 to 1987-06 with pay over $300,000 at grades 05-09 are flagged `pay_over_300k_low_grade`.
- **Placeholder pay records, 1973-76.** Rows with pay plan `99`, grade `99` and pay `099999` (1,372 non-DoD, 1,031 DoD) keep the same values for the same ids in following quarters (323 of 394 matched people in the next quarter, non-DoD). They look like pay and grade withheld, which is not proven. Flagged `pay_099999`. Pay `099999` outside plan `99` (for example 54 rows in 1999-03) is real or unexplained and is not flagged.
- **Length of service for young employees, 1975-09.** About 11,000 non-DoD rows have age 15-24 and length of service `35+`, against 43 and 9 in the quarters before and after. Of 7,951 such people, 15 had `35+` in 1975-06; the most common earlier value was `UNSP`. Treat length of service in that quarter as unreliable. Similar clusters appear in non-DoD 1973-09, 1973-12 and 1987-09 and in DoD 1973-09, 1973-12, 1975-09 and 1988-12 to 1989-12 (DoD 1988-12: 1,800 rows where length of service exceeds what the age range allows; 1989-06: 1,095). In every case checked (non-DoD 1975-09 and 1987-09, DoD 1989-06) the same people show `< 1` or `UNSP` in the quarters either side, so `35+` is a one-quarter artifact of missing length of service. They are spread over many agencies, not one. This is not in the defects table because the count depends on how "impossible" is defined.
- **Supervisory codes change meaning, 1993-12 to 1995-06.** Codes `1` and `3` are replaced by `2` over that period (non-DoD: 1 and 3 about 150,000 in 1993-12, absent by 1995-06, with `2` at 132,000). Supervisory counts across those quarters are not comparable.
- **Exact duplicate rows.** Rows identical in every field except `source_file` and `row_num`, counted per snapshot file (every status and dynamics file, both groups): extra copies beyond the first total 18,945 in non-DoD status, 3,009 in DoD status, and about 800 in each dynamics group, under 0.01% of rows. In non-DoD status they are concentrated in 1992-09 to 2002-06 (18,017 of the 18,945; 200-653 a quarter). In that window 99.1% (17,861) are agency `HE36` (Food and Drug Administration in `codes/sct.parquet`), and 97.8% (17,618) sit directly under their twin (`row_num` one apart); `proof/exact_duplicates_status_nondod_1992_2002.csv`, `scripts/check_exact_duplicates.py`. Whether they are one person on two appointments or a repeated record is not established. They are not removed. DoD status and the other quarters have not been broken down by agency.
- **Apostrophes.** In 31 non-DoD names (1977-06 to 1981-09) the source byte `0x9B` stands for an apostrophe (`O<0x9B>NEILL`); the parquet holds U+009B. Flagged `name_byte_9b`.
- **Padding differs between status and dynamics files.** `age_range` and `los_level` are left-justified in status files (`30-34 `) and right-justified in dynamics files (` 30-34`). Trim before joining or filtering.
- **Transfers swamp dynamics counts in two quarters.** Non-DoD dynamics 1995-06 has about 133,000 `AB`/`SB` rows effective 1995-03 and 2003-03 has about 316,000. These are transfers, not hires or separations: in 1995-03 the `SB` rows are agency HE (HHS, 66,547 `SB` rows) and the `AB` rows are agency SZ (Social Security Administration, 66,321), and in 2003-03 the `AB` rows are agency HS (Homeland Security, 157,997) with the `SB` rows coming from TD, DJ, TR, EM and others.
- **Checked against OPM's Federal Workforce Data for 2012-03 to 2014-06** (`scripts/check_2012_2014_vs_fwd.py`, results in `proof/*_2012_2014.csv`, run 2026-12-12 against current file versions on data.opm.gov). All ten quarter-end status snapshots match its employment files row for row, DoD and non-DoD separately (e.g. 2013-09: 2,067,262 both). All 481,038 accessions with effective month in the window match. Separations do not: 512,191 here against 532,700 there (20,509 fewer, 3.9%). Matching codes one by one (data.opm.gov has fewer codes, so our `SF` is added to `SG`, and `SK` and `SI` to `SL`), `SA`, `SB`, `SD`, `SE`, `SG`, `SH` are exact, `SC` is 242 short and `SJ` 2 short, and `SL` is 20,265 short (10,275 here against 30,540 there). So the separation shortfall seen in the 2014-09 to 2016-08 files is already there in the original release, in the same group of codes. We do not know why, and cannot tell from data.opm.gov which of our three codes the missing rows belong to.
- **Checked against OPM's Federal Workforce Data for 2005-03 to 2011-12** (`scripts/check_2005_2011_vs_fwd.py`, `proof/*_2005_2011.csv`, run 2026-12-12; DoD is identified by FWD `agency_code` AR/NV/AF/DD because files before 2010 have no `department_code`, and that rule reproduces `department_code` exactly in 2011). Status: the 9 snapshots 2009-12 to 2011-12 match row for row; the 19 from 2005-03 to 2009-09 have 6 to 21 more rows here than there. Accessions: 1,955,906 here against 1,953,569 (0.12% more). Separations: 1,649,945 here against 1,712,323 (62,378 fewer, 3.6%), of which 61,655 are `SL` (FWD 99,723, here 38,068 with `SK` and `SI` added; our own `SL` is 861). The gap is about the same share every year and in every large agency. Cause not known.
- **DoD pay in the 2014-09 to 2017-03 files is present** (99.8% or more of DoD rows have a positive number in every quarter), (checked in all 11 status snapshots). For comparison, data.opm.gov's 2011-12 employment file has no positive pay for any of its 770,700 DoD rows.
- **FBI ids are re-keyed once, 2006-06 to 2006-09.** Agency `DJ02` (about 30,000 people) has no `pseudo_id` in common between the 2006-06 and 2006-09 snapshots, nor between 2006-06 and 2006-12; ids from 2006-09 on link normally to each other. Every FBI name is masked, so names cannot bridge the gap. The rest of DJ links as usual (about 98% of ids carry over). A person-linked series that includes the FBI loses those people at that quarter and re-enters them as new; exclude `DJ02` or start after 2006-09. Found by an agency-by-agency quarter-to-quarter scan of 2002-12 to 2010-12; `scripts/check_known_breaks.py`, `proof/id_continuity_fbi_2006.csv`. The cause is not known.
- **TSA screener occupation changes code, 2005-12 to 2006-03.** In agency `HSBC` (TSA) the main occupation series is `0019` through 2005-12 (44,962 rows in 2005-12) and `1802` from 2006-03 (44,172 rows in 2006-03, 134 rows still `0019`). An occupation filter fixed on `0019` sees the TSA screener count fall from 44,962 to 134 in one quarter; `proof/tsa_occupation_2005_2006.csv`.
- **Audit coverage.** The audit scanned categorical fields for every snapshot and pay, names and duplicates for non-DoD through about 2011. Not scanned: DoD pay, names and duplicates, pay and names for 2012-14, dynamics pay, and status against dynamics.
- **Short rows.** Some 1982–87 dynamics rows are right-trimmed in the source; they are right-padded before slicing and marked `short_row`.

## Reproduce

```
pip install pandas pyarrow pyyaml huggingface_hub pytest
python3 scripts/make_fixtures.py        # real slices, names blanked
pytest
python3 scripts/run_family.py           # downloads, verifies md5, parses, uploads (resumable)
```

## License

- **Code** (`cpdf/`, `scripts/`, `tests/`): MIT, see `LICENSE`.
- **The records** are U.S. government personnel data that OPM released under FOIA; the archive.org item is marked
  [Public Domain Mark 1.0](http://creativecommons.org/publicdomain/mark/1.0/). We claim no rights in them.
- **What we added** (the parquet layout, manifests, defects table, layouts and documentation) is dedicated to the public domain under
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- The data contain the names of non-DoD employees as OPM released them. Names for DoD and for sensitive occupations are masked in the source.
