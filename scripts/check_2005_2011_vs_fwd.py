"""Compare 2005-01..2011-12 in this dataset with OPM's Federal Workforce Data (data.opm.gov, current file versions).
Status snapshots vs `employment_YYYYMM`; dynamics vs `accessions_YYYYMM` / `separations_YYYYMM`, matched on effective month.
Usage: python scripts/check_2005_2011_vs_fwd.py WORKDIR   (downloads several hundred MB into WORKDIR; delete it afterwards)
DoD = FWD agency_code AR/NV/AF/DD (Army, Navy, Air Force, DoD proper): FWD files before 2010 have no department_code; the rule
reproduces department_code='DOD' exactly in every 2011 employment row (6,184,143 DoD, 10,810,993 not).
Writes proof/status_vs_fwd_2005_2011.csv, proof/dynamics_vs_fwd_2005_2011.csv and proof/separations_by_code_vs_fwd_2005_2011.csv."""
import duckdb, json, os, sys, urllib.request
from huggingface_hub import get_token, list_repo_files
W = sys.argv[1]; os.makedirs(W, exist_ok=True)
api = 'https://data.opm.gov/api/v1/files'
LO, HI = '2005-01', '2011-12'
def fetch(ds):
    cur = {(x['year'], x['month']): x['version'] for x in json.load(urllib.request.urlopen(f'{api}/{ds}')) if x['current']}
    got = []
    for (y, m), v in sorted(cur.items()):
        if LO <= f'{y}-{m}' <= HI:
            fn = f'{W}/{ds}_{y}{m}.parquet'
            if not os.path.exists(fn): urllib.request.urlretrieve(f'{api}/{ds}/{y}/{m}/{v}/download', fn)
            got.append(f'{y}{m}')
    return got
fwd_emp = fetch('employment'); fwd_acc = fetch('accessions'); fwd_sep = fetch('separations')
print('FWD files: employment', len(fwd_emp), 'accessions', len(fwd_acc), 'separations', len(fwd_sep))
H = 'hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data'
c = duckdb.connect(); c.execute('install httpfs; load httpfs'); c.execute('set enable_progress_bar=false'); c.execute('set http_retries=8')
c.execute(f"create secret (type huggingface, token '{get_token()}')")
files = set(list_repo_files('abigailhaddad/opm-cpdf-1973-2014', repo_type='dataset'))
def snaps(fam):
    return sorted(f.split('/')[-1][:-8] for f in files if f.startswith(f'data/{fam}/') and LO <= f.split('/')[-1][:-8] <= HI)
SN = snaps('status_nondod'); assert SN == snaps('status_dod'), 'DoD and non-DoD status snapshots differ'
L = lambda fam, sn: '[' + ','.join(f"'{H}/{fam}/{x}.parquet'" for x in sn) + ']'
print('dataset status snapshots', len(SN), SN[0], SN[-1])
print('dataset snapshots with no FWD employment file:', [s for s in SN if s.replace('-', '') not in fwd_emp])
c.execute(f"""copy (
 with f as (select regexp_extract(filename,'employment_(\\d{{6}})',1) ym, count(*) fwd_rows, count(*) filter (where substr(agency_code,1,2) in ('AR','NV','AF','DD')) fwd_dod from read_parquet('{W}/employment_*.parquet', filename=true) group by 1),
 o as (select replace(snapshot,'-','') ym, 'dod' g, count(*) n from read_parquet({L('status_dod', SN)}) group by all
       union all select replace(snapshot,'-',''), 'nondod', count(*) from read_parquet({L('status_nondod', SN)}) group by all),
 p as (select ym, sum(n) filter (where g='dod') dataset_dod, sum(n) filter (where g='nondod') dataset_nondod, sum(n) dataset_rows from o group by 1)
 select ym as snap, dataset_rows, fwd_rows, dataset_rows-fwd_rows as diff, dataset_dod, fwd_dod, dataset_nondod, fwd_rows-fwd_dod as fwd_nondod from p join f using(ym) order by 1) to 'proof/status_vs_fwd_2005_2011.csv' (header)""")
DS = sorted(f.split('/')[-1][:-8] for f in files if f.startswith('data/dynamic_nondod/') and LO <= f.split('/')[-1][:-8] <= HI)
print('dataset dynamics files', len(DS), DS[0], DS[-1])
c.execute(f"""create table fwd as
 select 'accession' kind, personnel_action_effective_date_yyyymm em, substr(agency_code,1,2) in ('AR','NV','AF','DD') dod, count(*) n from read_parquet('{W}/accessions_*.parquet') group by all
 union all select 'separation', personnel_action_effective_date_yyyymm, substr(agency_code,1,2) in ('AR','NV','AF','DD'), count(*) from read_parquet('{W}/separations_*.parquet') group by all""")
c.execute(f"""create table ours as
 select case when acc_sep_ind like 'A%' then 'accession' else 'separation' end kind, substr(effective_date,1,6) em, dod, count(*) n from (
 select *, true dod from read_parquet({L('dynamic_dod', DS)}) union all by name
 select *, false dod from read_parquet({L('dynamic_nondod', DS)})) group by all""")
c.execute("""copy (select coalesce(a.kind,b.kind) kind, coalesce(a.em,b.em) effective_month, case when coalesce(a.dod,b.dod) then 'DoD' else 'non-DoD' end grp, coalesce(a.n,0) fwd_rows, coalesce(b.n,0) dataset_rows, coalesce(b.n,0)-coalesce(a.n,0) diff
 from fwd a full join ours b on a.kind=b.kind and a.em=b.em and a.dod=b.dod where coalesce(a.em,b.em) between '200501' and '201112' order by 1,2,3) to 'proof/dynamics_vs_fwd_2005_2011.csv' (header)""")
m = "case when acc_sep_ind='SF' then 'SG' when acc_sep_ind in ('SK','SI') then 'SL' else acc_sep_ind end"
c.execute(f"""create table f2 as select separation_category_code sc, count(*) n from read_parquet('{W}/separations_*.parquet') where personnel_action_effective_date_yyyymm between '200501' and '201112' group by 1""")
c.execute(f"""create table o2 as select {m} sc, count(*) n from (select * from read_parquet({L('dynamic_dod', DS)}) union all by name select * from read_parquet({L('dynamic_nondod', DS)})) where acc_sep_ind like 'S%' and substr(effective_date,1,6) between '200501' and '201112' group by 1""")
c.execute("""copy (select coalesce(f2.sc,o2.sc) as category_code, coalesce(f2.n,0) as fwd_rows, coalesce(o2.n,0) as dataset_rows, coalesce(o2.n,0)-coalesce(f2.n,0) as diff from f2 full join o2 using(sc) order by 1) to 'proof/separations_by_code_vs_fwd_2005_2011.csv' (header)""")
print(c.sql("select * from 'proof/status_vs_fwd_2005_2011.csv'").df().to_string())
print(c.sql("select kind, sum(fwd_rows) fwd, sum(dataset_rows) ours, sum(diff) diff, count(*) filter (where diff<>0) cells_differ, count(*) cells from 'proof/dynamics_vs_fwd_2005_2011.csv' group by 1").df().to_string())
print(c.sql("select * from 'proof/separations_by_code_vs_fwd_2005_2011.csv'").df().to_string())
