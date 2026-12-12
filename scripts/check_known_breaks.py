"""Two breaks that matter for anyone linking people across snapshots or defining occupations over time.
1. FBI (agency DJ02) pseudo_ids do not link across 2006-06 -> 2006-09 (and 2006-06 -> 2006-12).
2. The TSA screener occupation (agency HSBC) is series 0019 through 2005-12 and 1802 from 2006-03.
Writes proof/id_continuity_fbi_2006.csv and proof/tsa_occupation_2005_2006.csv. Reads the Hub parquet remotely; small."""
import duckdb
H = 'hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data/status_nondod'
c = duckdb.connect(); c.execute('install httpfs; load httpfs'); c.execute("pragma memory_limit='2GB'"); c.execute('pragma threads=2')
P = lambda s: f"read_parquet('{H}/{s}.parquet')"
rows = []
for a, b in [('2005-12', '2006-03'), ('2006-03', '2006-06'), ('2006-06', '2006-09'), ('2006-06', '2006-12'), ('2006-09', '2006-12'), ('2006-12', '2007-03')]:
    for grp, cond in (('DJ02 (FBI)', "agency like 'DJ02%'"), ('other DJ', "agency like 'DJ%' and agency not like 'DJ02%'")):
        n, m = c.sql(f"""with x as (select pseudo_id from {P(a)} where {cond}), y as (select pseudo_id from {P(b)} where {cond})
                         select (select count(*) from x), (select count(*) from x join y using(pseudo_id))""").fetchone()
        rows.append((a, b, grp, n, m))
c.execute("create table t(from_snapshot varchar, to_snapshot varchar, grp varchar, rows_in_from bigint, ids_also_in_to bigint)")
c.executemany('insert into t values (?,?,?,?,?)', rows)
c.execute("copy t to 'proof/id_continuity_fbi_2006.csv' (header)")
c.execute("create table o(snapshot varchar, hsbc_rows bigint, series_0019 bigint, series_1802 bigint)")
for s in ['2005-06', '2005-09', '2005-12', '2006-03', '2006-06', '2006-09', '2006-12']:
    c.execute(f"insert into o select '{s}', count(*), count(*) filter (where trim(occupation)='0019'), count(*) filter (where trim(occupation)='1802') from {P(s)} where agency like 'HSBC%'")
c.execute("copy o to 'proof/tsa_occupation_2005_2006.csv' (header)")
print(c.sql("select * from t").df().to_string()); print(c.sql("select * from o").df().to_string())
