"""Compare the 2014-07..2016-08 separation files in this dataset with OPM's Federal Workforce Data
(data.opm.gov, current versions of separations_YYYYMM, matched on effective month).
Usage: python scripts/check_separations_vs_fwd.py WORKDIR
Downloads the 27 monthly parquet files (about 20 MB) into WORKDIR if missing; writes proof/separations_vs_fwd.csv.
FWD uses coarser codes: its 'RETIREMENT - OTHER' (SG) holds our SF+SG, and its 'OTHER SEPARATION' (SL) holds our SL+SK+SI.
The SG match (exact in most quarters) supports the first mapping; the second is an assumption, so SL is compared with SL+SK+SI."""
import duckdb, json, os, sys, urllib.request
from huggingface_hub import get_token
W = sys.argv[1]; os.makedirs(W, exist_ok=True)
api = 'https://data.opm.gov/api/v1/files/separations'
lst = json.load(urllib.request.urlopen(api))
cur = {(x['year'], x['month']): x['version'] for x in lst if x['current']}
for (y, m), v in sorted(cur.items()):
    if '2014-07' <= f'{y}-{m}' <= '2016-09':
        fn = f'{W}/sep_{y}{m}_v{v}.parquet'
        if not os.path.exists(fn): urllib.request.urlretrieve(f'{api}/{y}/{m}/{v}/download', fn)
H = 'hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data'
c = duckdb.connect(); c.execute('install httpfs; load httpfs'); c.execute(f"create secret (type huggingface, token '{get_token()}')")
Q = lambda col: f"case when {col} between '201407' and '201409' then 'FY2014Q4' when {col} between '201410' and '201412' then 'FY2015Q1' when {col} between '201501' and '201503' then 'FY2015Q2' when {col} between '201504' and '201506' then 'FY2015Q3' when {col} between '201507' and '201509' then 'FY2015Q4' when {col} between '201510' and '201512' then 'FY2016Q1' when {col} between '201601' and '201603' then 'FY2016Q2' when {col} between '201604' and '201606' then 'FY2016Q3' when {col} between '201607' and '201608' then 'FY2016Q4' end"
c.execute(f"create table fwd as select {Q('personnel_action_effective_date_yyyymm')} q, (department_code='DOD') dod, separation_category_code sc, count(*) n from read_parquet('{W}/sep_*.parquet') group by all")
c.execute(f"""create table ours as select {Q('substr(effective_date,1,6)')} q, dod, case when acc_sep='SF' then 'SG' when acc_sep in ('SK','SI') then 'SL' else acc_sep end sc, count(*) n from (
 select *, true dod from read_parquet('{H}/late_dynamic_dod/*.parquet') union all by name select *, false dod from read_parquet('{H}/late_dynamic_nondod/*.parquet')) where action_type='separation' group by all""")
c.execute("""copy (select q as fiscal_quarter, case when dod then 'DoD' else 'non-DoD' end as group_, sc as fwd_category_code, a.n as fwd_rows, coalesce(b.n,0) as dataset_rows, coalesce(b.n,0)-a.n as difference
 from fwd a left join ours b using(q,dod,sc) where q is not null order by 1,2,3) to 'proof/separations_vs_fwd.csv' (header)""")
print(c.sql("select fwd_category_code, sum(fwd_rows) fwd, sum(dataset_rows) ours, sum(difference) diff from 'proof/separations_vs_fwd.csv' group by 1 order by 1").df().to_string())
print(c.sql("select fiscal_quarter, sum(fwd_rows) fwd, sum(dataset_rows) ours, sum(difference) diff, round(100.0*sum(difference)/sum(fwd_rows),2) pct, sum(difference) filter (where fwd_category_code='SL') diff_sl from 'proof/separations_vs_fwd.csv' group by 1 order by 1").df().to_string())
