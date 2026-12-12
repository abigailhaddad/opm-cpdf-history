"""Exact-duplicate rows: rows identical in every field except source_file and row_num, within one snapshot file.
Writes proof/exact_duplicates_by_agency.csv: one line per (family, snapshot, agency, pay_plan) with extra_rows = rows beyond the first of each identical group,
and adjacent = how many of those extra rows sit directly under their twin (row_num differs by 1).
Usage: python scripts/check_exact_duplicates.py [FAMILY_PREFIX LO HI OUTFILE]   (reads the Hub parquet remotely, one file at a time; all files takes hours;
the agency table in proof/ was run with: status_nondod 1992-09 2002-06 proof/exact_duplicates_status_nondod_1992_2002.csv)"""
import duckdb, csv, sys
from huggingface_hub import get_token, list_repo_files
R = 'abigailhaddad/opm-cpdf-1973-2014'; H = f'hf://datasets/{R}/data'
c = duckdb.connect(); c.execute('install httpfs; load httpfs'); c.execute('set http_retries=8'); c.execute('set enable_progress_bar=false')
c.execute(f"create secret (type huggingface, token '{get_token()}')")
PRE, LO, HI, OUT = (sys.argv[1:5] + ['', '', '9999', 'proof/exact_duplicates_by_agency.csv'][len(sys.argv)-1:])[:4] if len(sys.argv) > 1 else ('', '', '9999', 'proof/exact_duplicates_by_agency.csv')
files = sorted(f for f in list_repo_files(R, repo_type='dataset') if f.startswith('data/') and f.count('/') == 2 and not f.split('/')[1].startswith('late_') and f.split('/')[1].startswith(PRE) and LO <= f.split('/')[2][:-8] <= HI)
out = open(OUT, 'w', newline=''); w = csv.writer(out)
w.writerow(['family', 'snapshot', 'agency', 'pay_plan', 'extra_rows', 'adjacent_extra_rows'])
for f in files:
    fam, snap = f.split('/')[1], f.split('/')[2][:-8]
    cols = [r[0] for r in c.sql(f"describe select * from read_parquet('{H}/{fam}/{snap}.parquet')").fetchall() if r[0] not in ('source_file', 'row_num')]
    cl = ','.join(f'"{x}"' for x in cols)
    has_pp = 'pay_plan' in cols
    rows = c.sql(f"""with t as (select *, row_number() over (partition by {cl} order by row_num) rk, lag(row_num) over (partition by {cl} order by row_num) prev
        from read_parquet('{H}/{fam}/{snap}.parquet'))
        select agency, {'pay_plan' if has_pp else "''"} pp, count(*) n, count(*) filter (where row_num - prev = 1) adj from t where rk > 1 group by 1, 2""".replace('select agency,', 'select agency,').replace('from t where', 'from (select *, row_num from t) where')).fetchall() if False else \
        c.sql(f"""with r as (select *, row_number() over (partition by {cl} order by row_num) rk, lag(row_num) over (partition by {cl} order by row_num) prev from read_parquet('{H}/{fam}/{snap}.parquet'))
        select agency, {'pay_plan' if has_pp else "''"}, count(*), count(*) filter (where row_num - prev = 1) from r where rk > 1 group by 1, 2""").fetchall()
    for a, pp, n, adj in rows: w.writerow([fam, snap, a, pp, n, adj])
    out.flush()
print('done', len(files), 'files')
