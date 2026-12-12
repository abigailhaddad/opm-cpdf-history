"""Compare 2012-03..2014-06 in this dataset with OPM's Federal Workforce Data (data.opm.gov, current file versions).
Status snapshots vs `employment_YYYYMM`; dynamics vs `accessions_YYYYMM` / `separations_YYYYMM`, matched on effective month.
Usage: python scripts/check_2012_2014_vs_fwd.py WORKDIR   (downloads about 300 MB into WORKDIR; delete it afterwards)
Writes proof/status_vs_fwd_2012_2014.csv and proof/dynamics_vs_fwd_2012_2014.csv."""
import duckdb, json, os, sys, urllib.request
from huggingface_hub import get_token
W = sys.argv[1]; os.makedirs(W, exist_ok=True)
api = 'https://data.opm.gov/api/v1/files'
def fetch(ds, lo, hi, months=None):
    cur = {(x['year'], x['month']): x['version'] for x in json.load(urllib.request.urlopen(f'{api}/{ds}')) if x['current']}
    for (y, m), v in sorted(cur.items()):
        if lo <= f'{y}-{m}' <= hi and (months is None or m in months):
            fn = f'{W}/{ds}_{y}{m}.parquet'
            if not os.path.exists(fn): urllib.request.urlretrieve(f'{api}/{ds}/{y}/{m}/{v}/download', fn)
fetch('employment', '2012-03', '2014-06', ('03', '06', '09', '12'))
fetch('accessions', '2012-01', '2014-06'); fetch('separations', '2012-01', '2014-06')
H = 'hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data'
c = duckdb.connect(); c.execute('install httpfs; load httpfs'); c.execute('set enable_progress_bar=false'); c.execute(f"create secret (type huggingface, token '{get_token()}')")
SN = ['2012-03','2012-06','2012-09','2012-12','2013-03','2013-06','2013-09','2013-12','2014-03','2014-06']
L = lambda fam: '[' + ','.join(f"'{H}/{fam}/{x}.parquet'" for x in SN) + ']'
snaps = "('2012-03','2012-06','2012-09','2012-12','2013-03','2013-06','2013-09','2013-12','2014-03','2014-06')"
c.execute(f"""copy (
 with f as (select regexp_extract(filename,'employment_(\\d{{6}})',1) ym, count(*) fwd_rows, count(*) filter (where department_code='DOD') fwd_dod from read_parquet('{W}/employment_*.parquet', filename=true) group by 1),
 o as (select replace(snapshot,'-','') ym, 'dod' g, count(*) n from read_parquet({L('status_dod')}) group by all
       union all select replace(snapshot,'-',''), 'nondod', count(*) from read_parquet({L('status_nondod')}) group by all),
 p as (select ym, sum(n) filter (where g='dod') dataset_dod, sum(n) filter (where g='nondod') dataset_nondod, sum(n) dataset_rows from o group by 1)
 select ym as snap, dataset_rows, fwd_rows, dataset_rows-fwd_rows as diff, dataset_dod, fwd_dod, dataset_nondod, fwd_rows-fwd_dod as fwd_nondod from p join f using(ym) order by 1) to 'proof/status_vs_fwd_2012_2014.csv' (header)""")
c.execute(f"""create table fwd as
 select 'accession' kind, personnel_action_effective_date_yyyymm em, department_code='DOD' dod, count(*) n from read_parquet('{W}/accessions_*.parquet') group by all
 union all select 'separation', personnel_action_effective_date_yyyymm, department_code='DOD', count(*) from read_parquet('{W}/separations_*.parquet') group by all""")
c.execute(f"""create table ours as
 select case when acc_sep_ind like 'A%' then 'accession' else 'separation' end kind, substr(effective_date,1,6) em, dod, count(*) n from (
 select *, true dod from read_parquet({L('dynamic_dod')}) union all by name
 select *, false dod from read_parquet({L('dynamic_nondod')})) group by all""")
c.execute("""copy (select a.kind, a.em effective_month, case when a.dod then 'DoD' else 'non-DoD' end grp, a.n fwd_rows, coalesce(b.n,0) dataset_rows, coalesce(b.n,0)-a.n diff
 from fwd a left join ours b using(kind, em, dod) where a.em between '201203' and '201406' order by 1,2,3) to 'proof/dynamics_vs_fwd_2012_2014.csv' (header)""")
print(c.sql("select * from 'proof/status_vs_fwd_2012_2014.csv'").df().to_string())
print(c.sql("select kind, sum(fwd_rows) fwd, sum(dataset_rows) ours, sum(diff) diff from 'proof/dynamics_vs_fwd_2012_2014.csv' group by 1").df().to_string())

# By separation code. data.opm.gov has fewer codes: its SG (retirement - other) holds our SF+SG and its SL (other separation) holds our SL+SK+SI.
# SG matches exactly with SF added, which supports that mapping; the SL mapping is an assumption.
m = "case when acc_sep_ind='SF' then 'SG' when acc_sep_ind in ('SK','SI') then 'SL' else acc_sep_ind end"
c.execute(f"""create table f2 as select separation_category_code sc, count(*) n from read_parquet('{W}/separations_*.parquet') where personnel_action_effective_date_yyyymm between '201203' and '201406' group by 1""")
c.execute(f"""create table o2 as select {m} sc, count(*) n from (select * from read_parquet({L('dynamic_dod')}) union all by name select * from read_parquet({L('dynamic_nondod')})) where acc_sep_ind like 'S%' and substr(effective_date,1,6) between '201203' and '201406' group by 1""")
c.execute("""copy (select f2.sc as fwd_category_code, f2.n as fwd_rows, coalesce(o2.n,0) as dataset_rows, coalesce(o2.n,0)-f2.n as diff from f2 left join o2 using(sc) order by 1) to 'proof/separations_by_code_vs_fwd_2012_2014.csv' (header)""")
print(c.sql("select * from 'proof/separations_by_code_vs_fwd_2012_2014.csv'").df().to_string())
