"""Builds examples.ipynb, organised as questions a reader might ask.
Execute with: jupyter nbconvert --to notebook --execute --inplace examples.ipynb"""
import nbformat as nbf
nb = nbf.v4.new_notebook(); C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Federal civilian workforce, 1973–2014: questions you can answer with this data

This notebook is organised as questions. Each section states the question, answers it with a query or chart, and says
what to be careful about. You can read it top to bottom or jump to the question you care about.

| | Question |
|---|---|
| 1 | [What is in the data, and which years?](#1.-What-is-in-the-data-and-which-years?) |
| 2 | [How do I load it?](#2.-How-do-I-load-it?) |
| 3 | [How big was the workforce each year?](#3.-How-big-was-the-workforce-each-year?) |
| 4 | [Which agencies were the biggest?](#4.-Which-agencies-were-the-biggest?) |
| 5 | [How did pay change?](#5.-How-did-pay-change?) |
| 6 | [How did the age of the workforce change?](#6.-How-did-the-age-of-the-workforce-change?) |
| 7 | [How many people were hired each year?](#7.-How-many-people-were-hired-each-year?) |
| 8 | [How many people left each year, and how?](#8.-How-many-people-left-each-year,-and-how?) |
| 9 | [Can I trust it? What should I check?](#9.-Can-I-trust-it?-What-should-I-check?) |

Source: OPM's Central Personnel Data File extracts, released to BuzzFeed News under FOIA
([archive.org](https://archive.org/details/opm-federal-employment-data)), parsed from fixed-width text into parquet.
Code and tests: [github.com/abigailhaddad/opm-cpdf-history](https://github.com/abigailhaddad/opm-cpdf-history).
Read the README for what the source leaves out.
""")

md("""
## 1. What is in the data, and which years?

There are two kinds of file, each split into **DoD** and **non-DoD** (OPM released them separately):

- **Status** files: a snapshot of employees at the end of each quarter. One row is one employee record. September 1973 to June 2014.
- **Dynamics** files: personnel actions. One row is one **accession** (someone joining or transferring in) or **separation**
  (someone leaving or transferring out), with its effective date. March 1982 to June 2014.

Every column is stored exactly as it appears in the source (a string, not recoded). A column called `snapshot` (`YYYY-MM`)
comes from the file name; use it, not `file_date` (every December file's `file_date` says the 13th).
""")
code("""
import time, duckdb, pandas as pd, matplotlib.pyplot as plt
pd.set_option('display.width', 200); pd.set_option('display.max_columns', 30)
con = duckdb.connect()
con.execute("install httpfs; load httpfs")
con.execute("set http_retries = 8")
try:   # optional: a Hugging Face token raises the rate limit; the data is public and works without one
    from huggingface_hub import get_token
    if get_token(): con.execute(f"create secret (type huggingface, token '{get_token()}')")
except Exception: pass
HUB = "hf://datasets/abigailhaddad/opm-cpdf-1973-2014"

def q(sql):   # run SQL, return a DataFrame; retries when Hugging Face answers 429 (too many requests)
    for attempt in range(6):
        try: return con.sql(sql).df()
        except duckdb.HTTPException as e:
            if '429' not in str(e) or attempt == 5: raise
            time.sleep(20 * (attempt + 1))

CORRECTED = ['agency', 'pay_plan', 'grade', 'work_schedule', 'adj_basic_pay']   # fields where a flagged value is not real data
def status_clean(fam, pattern='*'):
    # A SQL subquery over status files with the corrected fields: any value that manifest/known_defects.parquet flags
    # (for the fields in CORRECTED) is replaced by NULL. The raw parquet is not altered; compare with the raw columns any time.
    flags = ", ".join(f"bool_or(field = '{f}') as f_{f}" for f in CORRECTED)
    repl = ", ".join(f"case when coalesce(d.f_{f}, false) then null else s.{f} end as {f}" for f in CORRECTED)
    return (f"(select s.* replace ({repl}) from read_parquet('{HUB}/data/{fam}/{pattern}.parquet') s "
            f"left join (select snapshot, row_num, {flags} from read_parquet('{HUB}/manifest/known_defects.parquet') "
            f"where fam = '{fam}' group by 1, 2) d using (snapshot, row_num))")

# Which snapshots exist in each of the four families? (one small manifest file, one row per source file)
q(f\"\"\"
select family, min(snapshot) as first, max(snapshot) as last, count(*) as n_files, sum(rows) as n_rows
from read_json_auto('{HUB}/manifest/stats.jsonl') group by family order by family\"\"\")
""")
md("A status row looks like this (DoD names are masked by OPM; masked duty stations are `#########`):")
code("q(f\"select * exclude (source_file, row_num) from read_parquet('{HUB}/data/status_dod/1995-09.parquet') limit 5\")")

md("""
## 2. How do I load it?

**One snapshot, into pandas** (about 1M rows, a few seconds):
""")
code("""
df = pd.read_parquet(f"{HUB}/data/status_nondod/2005-09.parquet")   # needs: pip install huggingface_hub fsspec
df.shape
""")
md("""
**Many snapshots, with SQL** (DuckDB reads only the columns and files a query needs; a glob like `*-09.parquet` means
"every September"):

```python
q(f"select snapshot, count(*) as n from read_parquet('{HUB}/data/status_nondod/*-09.parquet') group by 1 order by 1")
```

**Decoding the codes.** Columns hold OPM's codes (`GS`, `0905`, a four-letter agency code). The translations are in
`codes/sct.parquet`, one row per code with up to six dated translations. Section 4 decodes agencies.
""")
code("""
sct = q(f"select table_id, trim(data_code) as code, trim(translation_1) as name from read_parquet('{HUB}/codes/sct.parquet')")
sct.groupby('table_id').size().rename('codes').to_frame().T
""")

md("""
## 3. How big was the workforce each year?

**Answer:** rows per September snapshot, DoD and non-DoD side by side.

**Be careful:** this is *rows in OPM's extract*, not total federal employment. The extract leaves out the legislative and
judicial branches, the Postal Service, the intelligence agencies, the Foreign Service and others. And rows are not
people: some `pseudo_id`s appear twice in a snapshot (the table below shows how often).
""")
code("""
size = q(f\"\"\"
select 'DoD' as pop, snapshot, count(*) as n_rows, count(distinct pseudo_id) as n_ids from read_parquet('{HUB}/data/status_dod/*-09.parquet') group by 1, 2
union all
select 'Non-DoD' as pop, snapshot, count(*) as n_rows, count(distinct pseudo_id) as n_ids from read_parquet('{HUB}/data/status_nondod/*-09.parquet') group by 1, 2\"\"\")
size['year'] = size.snapshot.str[:4].astype(int)
ax = (size.pivot(index='year', columns='pop', values='n_rows') / 1e6).plot(figsize=(9, 4))
ax.set_ylabel('rows (millions)'); ax.set_title('Rows per September status snapshot'); plt.tight_layout()
plt.savefig('figures/rows_per_september_snapshot.png', dpi=130); plt.show()
""")
md("Rows versus distinct ids, for a few years:")
code("""
t = size[size.year.isin([1975, 1985, 1995, 2005, 2013])].copy()
t['rows_minus_ids'] = t.n_rows - t.n_ids
t.sort_values(['pop', 'year'])[['pop', 'year', 'n_rows', 'n_ids', 'rows_minus_ids']].reset_index(drop=True)
""")
md("""
The repeated ids are small in number. In one snapshot, look at what they are (same person in two agencies, or an id reused):
""")
code("""
q(f\"\"\"
with d as (select pseudo_id from read_parquet('{HUB}/data/status_dod/1995-09.parquet') group by 1 having count(*) > 1)
select s.pseudo_id, s.agency, s.age_range, s.pay_plan, s.grade, s.occupation, s.adj_basic_pay
from read_parquet('{HUB}/data/status_dod/1995-09.parquet') s join d using (pseudo_id) order by s.pseudo_id limit 10\"\"\")
""")

md("""
## 4. Which agencies were the biggest?

**Answer:** count rows by agency in one snapshot and decode the agency code with the code table.
Change `YEAR` to look at another September.

**Be careful:** the first two letters of the four-character agency code identify the department or agency; the last two the
sub-element. OPM's code table lists a department that has sub-elements under its two-letter code (`TR` is Treasury) and an
independent agency as `XX00` (`SZ00` is the Social Security Administration); the query looks up both. The table gives the
name used most recently, so a renamed agency shows its latest name for every year.
""")
code("""
YEAR = 2005
top = q(f\"\"\"
select substr(agency, 1, 2) as dept, count(*) as n_rows
from {status_clean('status_nondod', f'{YEAR}-09')} where agency is not null group by 1 order by 2 desc limit 12\"\"\")
ag = sct[sct.table_id == 'AG'].set_index('code').name
top['name'] = top.dept.map(ag).fillna((top.dept + '00').map(ag)).fillna('(not in code table)')   # departments: 2-letter code; independent agencies: XX00
top[['dept', 'name', 'n_rows']]
""")

md("""
## 5. How did pay change?

**Answer:** median basic pay for one grade, by year. The example is GS-12 in non-DoD agencies; change `PLAN` and `GRADE`.

**Be careful:**
- `adj_basic_pay` is whole **nominal** dollars. Adjust for inflation before comparing years.
- Missing pay is coded differently by era (blank, `000000`, `******`, `######`). The query keeps only six-digit values
  other than `000000`, and the table afterwards says how many rows that removed.
- The query reads the **corrected** fields (`status_clean` in section 2): where `manifest/known_defects.parquet` flags a
  pay plan, grade or pay value as corrupt, it is treated as missing instead of being read as real. The raw files are unchanged.
""")
code("""
PLAN, GRADE = 'GS', '12'
pay = q(f\"\"\"
select snapshot,
       count(*) filter (where pay_plan = '{PLAN}' and grade = '{GRADE}') as n_rows,
       count(*) filter (where pay_plan = '{PLAN}' and grade = '{GRADE}' and regexp_full_match(adj_basic_pay, '[0-9]{{6}}') and adj_basic_pay <> '000000') as n_with_pay,
       median(try_cast(adj_basic_pay as int)) filter (where pay_plan = '{PLAN}' and grade = '{GRADE}' and regexp_full_match(adj_basic_pay, '[0-9]{{6}}') and adj_basic_pay <> '000000') as median_pay
from {status_clean('status_nondod', '*-09')} group by 1 order by 1\"\"\")
pay['year'] = pay.snapshot.str[:4].astype(int); pay['share_dropped'] = 1 - pay.n_with_pay / pay.n_rows
ax = pay.set_index('year').median_pay.plot(figsize=(9, 4), marker='o')
ax.set_ylabel('median basic pay, nominal $'); ax.set_title(f'{PLAN}-{GRADE}, non-DoD, September snapshots'); plt.tight_layout()
plt.savefig('figures/gs12_median_pay.png', dpi=130); plt.show()
print(f"largest share of {PLAN}-{GRADE} rows dropped for missing pay in any year: {pay.share_dropped.max():.1%}")
""")

md("""
## 6. How did the age of the workforce change?

**Answer:** the share of employees aged 55 or older, by year. Ages are given in five-year bands (`50-54`, `55-59`, …,
`75+`), so 55 is a band edge and the cut is exact.

**Be careful:** the denominator is rows with a usable age band. Rows with an unspecified or masked age (`UNSP`, `***`)
are left out; the table shows how many.
""")
code("""
age = q(f\"\"\"
select 'DoD' as pop, snapshot,
       count(*) filter (where regexp_full_match(trim(age_range), '[0-9]{{2}}(-[0-9]{{2}}|[+])')) as n_usable,
       count(*) filter (where regexp_full_match(trim(age_range), '[0-9]{{2}}(-[0-9]{{2}}|[+])') and try_cast(left(trim(age_range), 2) as int) >= 55) as n_55plus,
       count(*) as n_all
from read_parquet('{HUB}/data/status_dod/*-09.parquet') group by 1, 2
union all
select 'Non-DoD' as pop, snapshot,
       count(*) filter (where regexp_full_match(trim(age_range), '[0-9]{{2}}(-[0-9]{{2}}|[+])')),
       count(*) filter (where regexp_full_match(trim(age_range), '[0-9]{{2}}(-[0-9]{{2}}|[+])') and try_cast(left(trim(age_range), 2) as int) >= 55),
       count(*)
from read_parquet('{HUB}/data/status_nondod/*-09.parquet') group by 1, 2\"\"\")
age['year'] = age.snapshot.str[:4].astype(int); age['share_55_plus'] = age.n_55plus / age.n_usable
ax = age.pivot(index='year', columns='pop', values='share_55_plus').plot(figsize=(9, 4))
ax.set_ylabel('share aged 55 or older'); ax.set_title('Share of rows aged 55+, September snapshots'); plt.tight_layout()
plt.savefig('figures/share_55_plus.png', dpi=130); plt.show()
print('rows without a usable age band, max share in any year:', f"{(1 - age.n_usable / age.n_all).max():.2%}")
""")

md("""
## 7. How many people were hired each year?

**Answer:** count accessions in the dynamics files by type, by effective year. The codes (FOIA letter, Note 1A):
`AA` transfer in (individual), `AB` transfer in (mass), `AC` new hire (competitive), `AD` new hire (excepted service),
`AE` new hire (SES). **New hires are `AC`, `AD`, `AE`**; `AA` and `AB` are people moving between agencies.

**Be careful:**
- Before December 1988 the files only say `A` (an accession) or `S` (a separation), with no type. The chart starts in 1989.
- Group by the **effective date**, not the file: a file also holds earlier actions that were reported late.
- The same action can appear in more than one file (section 10 counts how many). This chart uses non-DoD files; change `DYN` for DoD.
""")
code("""
DYN = 'dynamic_nondod'
acc = q(f\"\"\"
select cast(left(effective_date, 4) as int) as yr, trim(acc_sep_ind) as code, count(*) as n
from read_parquet('{HUB}/data/{DYN}/*.parquet')
where acc_sep_ind like 'A%' and trim(acc_sep_ind) <> 'A' and cast(left(effective_date, 4) as int) between 1989 and 2013
group by 1, 2\"\"\")
acc_names = {'AA': 'transfer in (individual)', 'AB': 'transfer in (mass)', 'AC': 'new hire (competitive)',
             'AD': 'new hire (excepted service)', 'AE': 'new hire (SES)'}                      # FOIA letter, Note 1A
piv = acc.pivot_table(index='yr', columns='code', values='n', fill_value=0).rename(columns=acc_names)
ax = piv.plot.area(figsize=(10, 4.5), linewidth=0, color=list(plt.cm.tab10.colors[:5]))
ax.set_ylabel('accessions'); ax.set_xlabel('effective year'); ax.legend(fontsize=8, loc='upper right'); plt.tight_layout()
plt.savefig('figures/accessions_by_code.png', dpi=130); plt.show()
""")

md("""
## 8. How many people left each year, and how?

**Answer:** the same count for separations. Codes (FOIA letter, Note 2A): `SA`/`SB` transfer out (individual / mass),
`SC` quit, `SD` retirement (voluntary), `SE` retirement (early out), `SF` retirement (disability), `SG` retirement (other),
`SH` reduction in force, `SI` termination or removal (discipline/performance), `SJ` termination (expired appointment/other),
`SK` death, `SL` other.

**Be careful:**
- `SA` and `SB` are **transfers out**: people who moved to another agency, not people who left federal service.
  The big one-year spikes in the chart are in the mass-transfer band. Drop `SA`/`SB` to see departures only.
- Late-reported actions arrive in later files, so the last year or two can read low.
- The files hold fewer separations than OPM's current Federal Workforce Data (2012-2014: 3.9% fewer, almost all in `SK`/`SI`/`SL`; README), so counts of those three codes are lower bounds.
- Same date and same-file-versus-across-file cautions as section 7.
""")
code("""
sep = q(f\"\"\"
select cast(left(effective_date, 4) as int) as yr, trim(acc_sep_ind) as code, count(*) as n
from read_parquet('{HUB}/data/{DYN}/*.parquet')
where acc_sep_ind like 'S%' and trim(acc_sep_ind) <> 'S' and cast(left(effective_date, 4) as int) between 1989 and 2013
group by 1, 2\"\"\")
sep_names = {'SA': 'transfer out (individual)', 'SB': 'transfer out (mass)', 'SC': 'quit', 'SD': 'retirement, voluntary',
             'SE': 'retirement, early out', 'SF': 'retirement, disability', 'SG': 'retirement, other', 'SH': 'RIF',
             'SI': 'termination or removal (discipline/performance)', 'SJ': 'termination (expired appointment/other)',
             'SK': 'death', 'SL': 'other separation'}                                        # FOIA letter, Note 2A
piv = sep.pivot_table(index='yr', columns='code', values='n', fill_value=0).rename(columns=sep_names)
ax = piv.plot.area(figsize=(10, 5), linewidth=0, color=list(plt.cm.tab20.colors[:12]))
ax.set_ylabel('separations'); ax.set_xlabel('effective year'); ax.legend(ncol=3, fontsize=7, loc='upper left'); plt.tight_layout()
plt.savefig('figures/separations_by_code.png', dpi=130); plt.show()
""")
md("Departures only (everything except transfers out), as a table:")
code("""
dep = piv.drop(columns=['transfer out (individual)', 'transfer out (mass)']).sum(axis=1).rename('departures')
dep.to_frame().T
""")

md("""
## 9. How fast did people move up the General Schedule?

`pseudo_id` is a stable hash of the person's name, so the same person can be followed across the September snapshots of
non-DoD files (DoD names are masked, and the ids are not usable the same way, so this section is non-DoD only). Two
rules keep it honest: an id that appears more than once in a snapshot is dropped from that snapshot (it is not one person),
and only General Schedule rows with a two-digit grade 01 to 15 count. A person who is not in the GS in both years is not in the
year-to-year table at all, so this is promotion among people who stayed in the GS, not a measure of who left.

Check the link first: for non-DoD people present once in both the 1990 and 1991 files, does the unmasked name agree?
""")
code("""
q(f\"\"\"
select count(*) as people_in_both, avg((a.name = b.name)::int) as same_name
from (select * from read_parquet('{HUB}/data/status_nondod/1990-09.parquet')
      where name not like 'NAME %' and not regexp_matches(name, '^[*# ]+$')
      qualify count(*) over (partition by pseudo_id) = 1) a
join (select * from read_parquet('{HUB}/data/status_nondod/1991-09.parquet')
      qualify count(*) over (partition by pseudo_id) = 1) b using (pseudo_id)\"\"\")
""")
md("""
**Share of GS employees whose grade rose, fell or stayed the same from one September to the next** (non-DoD; one pair of years
per row, chosen to be a few decades apart, so each row reads two files):
""")
code("""
def one(y):   # one row per id: ids that appear more than once in that September file are dropped
    return f"(select pseudo_id, pay_plan, grade from read_parquet('{HUB}/data/status_nondod/{y}-09.parquet') qualify count(*) over (partition by pseudo_id) = 1)"
def gs(y):
    return f"(select pseudo_id, cast(grade as int) as g from {one(y)} where pay_plan = 'GS' and regexp_full_match(grade, '(0[1-9]|1[0-5])'))"

rows = []
for y in (1975, 1985, 1995, 2003):
    r = q(f\"\"\"
    with t as (select a.g as g0, b.g as g1,
        case when a.g <= 4 then '1-4' when a.g <= 7 then '5-7' when a.g <= 10 then '8-10' when a.g <= 12 then '11-12' else '13-15' end as starting_grades
        from {gs(y)} a join {gs(y + 1)} b using (pseudo_id))
    select {y} as year, starting_grades, count(*) as people, round(100 * avg((g1 > g0)::int), 1) as pct_up,
           round(100 * avg((g1 = g0)::int), 1) as pct_same, round(100 * avg((g1 < g0)::int), 1) as pct_down
    from t group by 2 order by 2\"\"\")
    rows.append(r)
promo = pd.concat(rows)
promo.pivot(index='starting_grades', columns='year', values='pct_up')
""")
md("""
Entry cohorts: GS employees at grade 7 or below in September of year Y who were **not in any pay plan** in the September file
of Y-1 (so new, or returning after a gap of more than a year). What share are in the GS at grade 11 or above ten years later?
The denominator is the whole cohort, so people who left count against it. People in a different pay plan, or not readable,
in year Y+10 also count as "not at 11 or above".
""")
code("""
coh_rows = []
for y in (1975, 1985, 1995, 2003):
    coh_rows.append(q(f\"\"\"
    with coh as (select a.pseudo_id from {gs(y)} a
                 where a.g <= 7 and a.pseudo_id not in (select pseudo_id from read_parquet('{HUB}/data/status_nondod/{y - 1}-09.parquet')))
    select {y} as cohort_year, count(*) as cohort_size,
           count(*) filter (where h.g >= 11) as gs11_or_higher_after_10y,
           round(100.0 * count(*) filter (where h.g >= 11) / count(*), 1) as pct
    from coh left join {gs(y + 10)} h using (pseudo_id)\"\"\"))
pd.concat(coh_rows)
""")
md("""
Cautions: a person absent in Y-1 may be a rehire, not a first job. Pay-band systems (e.g. DoD's NSPS from 2006) are outside
the GS grades, so a move into one reads as leaving. Grade is the grade in the September file, so a promotion and a demotion
inside one year cancel.
""")

md("""
## 10. Can I trust it? What should I check?

Every file was checked against its source checksum, and rows were compared field by field against the original bytes
(see the README and `proof/`). What the data cannot tell you is below; each item has a quick check you can run.

**a. Rows are not people.** Run the table in section 3.

**b. Some actions are in more than one dynamics file.** Late-reported actions can repeat. Count them before summing across files:
""")
code("""
q(f\"\"\"
select count(*) as total_rows,
       count(*) - count(distinct (pseudo_id, effective_date, acc_sep_ind, agency, source_file)) as repeats_within_a_file,
       count(*) - count(distinct (pseudo_id, effective_date, acc_sep_ind, agency)) as repeats_across_files
from read_parquet('{HUB}/data/{DYN}/*.parquet')\"\"\")
""")
md("""
**c. Three 1988 dynamics files are tiny.** They hold only late-reported 1987 actions, not full quarters:
""")
code("""
q(f\"\"\"
select snapshot, count(*) as n_rows, min(effective_date) as earliest, max(effective_date) as latest
from read_parquet('{HUB}/data/{DYN}/198[78]-*.parquet') group by 1 order by 1\"\"\")
""")
md("""
**d. Missing values are coded differently by era.** For example, pay (section 5) is blank, `000000`, `******` or `######`.
Count them for any column you plan to use:
""")
code("""
q(f\"\"\"
select snapshot,
       count(*) filter (where trim(adj_basic_pay) = '') as blank,
       count(*) filter (where adj_basic_pay = '000000') as zeros,
       count(*) filter (where adj_basic_pay like '%*%') as stars,
       count(*) filter (where adj_basic_pay like '%#%') as hashes
from read_parquet('{HUB}/data/status_nondod/*-09.parquet') group by 1 order by 1\"\"\").iloc[::5]
""")
md("""
**e. Duty station is masked for DoD.** Essentially every DoD row shows `#########` (or `*********`), so DoD cannot be placed
geographically. In non-DoD rows the nine-character code (state, city, county) is real in roughly 70–86% of rows,
depending on the year, and fully masked in the rest. Check the share for the years you use before mapping anything.

**f. Codes missing from OPM's code table.** Some values in the data have no translation (for example some non-numeric grades).
They are kept as raw codes. `manifest/stats.jsonl` lists, per file, the values that did not fit the expected pattern.

**g. Known defects, and the corrected fields.** `manifest/known_defects.parquet` has one row per source row with a known
defect (what the value was, which defect, and a note). Rows in the data are never altered; the notebook's `status_clean()`
helper turns flagged values in `agency`, `pay_plan`, `grade`, `work_schedule` and `adj_basic_pay` into NULL, and the queries in
sections 4 and 5 use it. Education codes with a missing leading zero are flagged but **not** changed, because the fix is a guess.
Counts by defect:
""")
code("""
q(f\"\"\"
select fam, defect, field, count(*) as n_rows, min(snapshot) as first_snapshot, max(snapshot) as last_snapshot
from read_parquet('{HUB}/manifest/known_defects.parquet') group by all order by 1, 2\"\"\")
""")
md("""
In the raw data, the pay plan and grade of the flagged `numeric_pay_plan` rows hold a copy of the agency code (for example
agency `IB00`, pay plan `00`, grade `IB`). The same rows through `status_clean()`, for one snapshot:
""")
code("""
q(f\"\"\"
select r.agency as raw_agency, r.pay_plan as raw_pay_plan, r.grade as raw_grade,
       c.pay_plan as corrected_pay_plan, c.grade as corrected_grade, count(*) as n_rows
from read_parquet('{HUB}/data/status_nondod/1978-06.parquet') r
join {status_clean('status_nondod', '1978-06')} c using (row_num)
where r.pay_plan <> coalesce(c.pay_plan, '') or r.grade <> coalesce(c.grade, '') group by all order by n_rows desc\"\"\")
""")
md("""
**h. Coverage.** The extract excludes the intelligence agencies, the Postal Service, the Foreign Service, the legislative and
judicial branches and others (README). It is not total federal employment.
""")
nb.cells = C; nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, "examples.ipynb"); print("wrote", len(C), "cells")
