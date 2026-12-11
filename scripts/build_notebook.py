"""Builds examples.ipynb (then execute with: jupyter nbconvert --to notebook --execute --inplace examples.ipynb)."""
import nbformat as nbf
nb = nbf.v4.new_notebook(); C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# Using the OPM CPDF 1973–2014 files

Quarterly snapshots of the federal civilian workforce ("status" files) and the personnel actions behind them
("dynamics" files: accessions and separations), parsed from the fixed-width FOIA extracts into parquet.
Every column is the raw string from the source file; nothing is recoded. This notebook reads the parquet
straight from the Hugging Face Hub with DuckDB (no full download), and each example lists its own caveats.

Read the README first for what the source covers and excludes.
""")
code("""
import duckdb, pandas as pd, matplotlib.pyplot as plt
con = duckdb.connect()
con.execute("install httpfs; load httpfs")
try:   # only needed while the dataset is private
    from huggingface_hub import get_token
    if get_token(): con.execute(f"create secret (type huggingface, token '{get_token()}')")
except Exception: pass
HUB = "hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data"
def q(sql): return con.sql(sql).df()
""")
md("""
## 0. What is in a file
Four families: `status_dod`, `status_nondod`, `dynamic_dod`, `dynamic_nondod`; one parquet per source file,
named by the snapshot taken from the **file name** (`YYYY-MM`). Always use `snapshot`, not `file_date`:
every December status file carries the 13th as its day.
""")
code("q(f\"select * from read_parquet('{HUB}/status_dod/1995-09.parquet') limit 5\")")
md("""
## 1. Rows are not people
`pseudo_id` is a 9-digit id, but it is not unique within a snapshot. Before counting heads, see how far rows and ids differ.
""")
code("""
dup = q(f\"\"\"
select pop, snapshot, count(*) as n_rows, count(distinct pseudo_id) as ids, count(*)-count(distinct pseudo_id) as extra_rows
from (select 'dod' as pop, snapshot, pseudo_id from read_parquet('{HUB}/status_dod/*-09.parquet')
      union all
      select 'nondod' as pop, snapshot, pseudo_id from read_parquet('{HUB}/status_nondod/*-09.parquet'))
group by 1,2 order by 1,2\"\"\")
dup['extra_share'] = dup.extra_rows / dup.n_rows
dup.groupby('pop').extra_share.describe()[['min','mean','max']]
""")
md("""
Take one snapshot and look at what the repeated ids are (the same person in two rows, or two people sharing an id).
""")
code("""
q(f\"\"\"
with d as (select pseudo_id, count(*) c from read_parquet('{HUB}/status_dod/1995-09.parquet') group by 1 having c>1)
select s.* exclude (name, source_file, snapshot) from read_parquet('{HUB}/status_dod/1995-09.parquet') s
join d using (pseudo_id) order by pseudo_id limit 12\"\"\")
""")
md("""
## 2. Size of the file over time (rows per September snapshot)
Rows, not employees (see section 1). DoD and non-DoD are separate releases. The extract excludes the intelligence
agencies, USPS, the Foreign Service, the legislative and judicial branches and others (README), so this is **not** total federal employment.
""")
code("""
n = q(f\"\"\"
select 'DoD' as pop, snapshot, count(*) as n_rows from read_parquet('{HUB}/status_dod/*-09.parquet') group by 1,2
union all
select 'Non-DoD' as pop, snapshot, count(*) as n_rows from read_parquet('{HUB}/status_nondod/*-09.parquet') group by 1,2\"\"\")
n['year'] = n.snapshot.str[:4].astype(int)
p = n.pivot(index='year', columns='pop', values='n_rows')
ax = (p/1e6).plot(figsize=(9,4)); ax.set_ylabel('rows (millions)'); ax.set_title('Rows per September status snapshot'); plt.tight_layout()
plt.savefig('figures/rows_per_september_snapshot.png', dpi=130); plt.show()
""")
md("""
## 3. Median pay for one grade, with missing pay handled explicitly
`adj_basic_pay` is whole nominal dollars. Missing pay is coded differently by era: blanks before 1991, `000000`,
`******` and `######` later. Parse it as a number only after removing those, and say how many rows were removed.
""")
code("""
pay = q(f\"\"\"
select snapshot, 'Non-DoD' as pop,
       count(*) filter (where pay_plan='GS' and grade='12') as gs12_rows,
       count(*) filter (where pay_plan='GS' and grade='12' and regexp_full_match(adj_basic_pay,'\\\\d{{6}}') and adj_basic_pay<>'000000') gs12_with_pay,
       median(try_cast(adj_basic_pay as int)) filter (where pay_plan='GS' and grade='12' and regexp_full_match(adj_basic_pay,'\\\\d{{6}}') and adj_basic_pay<>'000000') median_pay
from read_parquet('{HUB}/status_nondod/*-09.parquet') group by 1
order by 1\"\"\")
pay['dropped_share'] = 1 - pay.gs12_with_pay / pay.gs12_rows
ax = pay.set_index(pay.snapshot.str[:4].astype(int)).median_pay.plot(figsize=(9,4), marker='o')
ax.set_ylabel('median basic pay, nominal $'); ax.set_title('GS-12, non-DoD, September snapshots'); plt.tight_layout()
plt.savefig('figures/gs12_median_pay.png', dpi=130); plt.show()
pay[['snapshot','gs12_rows','gs12_with_pay','dropped_share']].describe().loc[['min','max']]
""")
md("""
Nominal dollars: this chart rises mostly with pay-scale changes and inflation. Adjust before comparing across years.
""")
code("""
print(pay.dropped_share.round(3).to_string()) if (pay.dropped_share>0.01).any() else print('no snapshot loses more than 1% of GS-12 rows to missing pay')
""")
md("""
## 4. Separations by type, from the dynamics files
`acc_sep_ind` is `A`/`S` (accession / separation) through September 1988 and a two-letter code afterwards
(`SA`/`SB` transfer out, `SC` quit, `SD`–`SG` retirements, `SH` RIF, `SI` termination or removal, `SJ` expired appointment, `SK` death, `SL` other; labels from the FOIA letter, \"Note 2A\"). Group by the
**effective date**, not the file: a file also holds late-reported earlier actions. Check first that no action is
listed twice across files.
""")
code("""
dups = q(f\"\"\"
select count(*) as total_rows, count(*) - count(distinct (pseudo_id, effective_date, acc_sep_ind, agency, source_file)) as dup_within_file,
       count(*) - count(distinct (pseudo_id, effective_date, acc_sep_ind, agency)) as dup_across_files
from read_parquet('{HUB}/dynamic_nondod/*.parquet')\"\"\")
dups
""")
md("""
If `dup_across_files` is not zero, an action reported late may appear in more than one file; decide how to treat that before summing across files.
""")
code("""
sep = q(f\"\"\"
select cast(left(effective_date,4) as int) as yr, trim(acc_sep_ind) as code, count(*) as n
from read_parquet('{HUB}/dynamic_nondod/*.parquet')
where acc_sep_ind like 'S%' and cast(left(effective_date,4) as int) between 1989 and 2013
group by 1,2\"\"\")
names = {'SA':'transfer out (individual)','SB':'transfer out (mass)','SC':'quit','SD':'retirement, voluntary','SE':'retirement, early out',
         'SF':'retirement, disability','SG':'retirement, other','SH':'RIF','SI':'termination or removal (discipline/performance)',
         'SJ':'termination (expired appointment/other)','SK':'death','SL':'other separation'}   # FOIA letter, Note 2A
piv = sep.pivot_table(index='yr', columns='code', values='n', fill_value=0)
piv = piv.rename(columns=names)
ax = piv.plot.area(figsize=(10,5), linewidth=0, color=list(plt.cm.tab20.colors[:12])); ax.set_ylabel('separations in the file'); ax.set_xlabel('effective year'); ax.legend(ncol=3, fontsize=7, loc='upper left'); plt.tight_layout()
plt.savefig('figures/separations_by_code.png', dpi=130); plt.show()
""")
md("""
`SA` and `SB` are **transfers out**: people who moved to another agency, not people who left federal service. The large
one-year spikes in this chart are in the mass-transfer band. Drop `SA`/`SB` if you want departures only.

Recent years look lower partly because late-reported actions arrive in later files: the last snapshot cannot contain
them yet (the README explains the same effect in OPM's later EHRI data).
""")
nb.cells = C; nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, "examples.ipynb"); print("wrote", len(C), "cells")
