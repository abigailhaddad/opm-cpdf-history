"""Build manifest/known_defects.parquet: one row per source row with a known defect.
Rows are NOT altered in the main data; this table only points at them (family, snapshot, row_num).
Rules are plain SQL over the published parquet, so anyone can re-run them."""
import duckdb, sys
from huggingface_hub import get_token
H = 'hf://datasets/abigailhaddad/opm-cpdf-1973-2014/data'
con = duckdb.connect(); con.execute('install httpfs; load httpfs'); con.execute('set http_retries=8')
con.execute(f"create secret (type huggingface, token '{get_token()}')")
S = lambda fam: f"read_parquet('{H}/{fam}/*.parquet', filename=false)"
parts = []
for fam in ('status_nondod', 'status_dod'):
    parts += [
     f"select '{fam}' as fam, snapshot, row_num, 'work_schedule' as field, work_schedule as raw_value, 'corrupt_byte' as defect, 'not a letter, digit or *' as note from {S(fam)} where not regexp_full_match(trim(work_schedule), '[0-9A-Z*]?')",
     f"select '{fam}', snapshot, row_num, 'pay_plan', pay_plan, 'stray_pipes', 'literal || in pay plan' from {S(fam)} where pay_plan = '||'",
     f"select '{fam}', snapshot, row_num, 'education_level', education_level, 'single_digit_education', 'one digit then a blank; all State Dept 1974-77; leading zero probably missing, not proven' from {S(fam)} where regexp_full_match(education_level, '[0-9] ')",
     # numeric pay plan: in most rows the pay_plan+grade fields hold a rotated copy of the agency code (agency == grade||pay_plan).
     # Checked 2026-12-12: the agency is the real one (same agency in neighbouring quarters, 33 of 36 sampled), so the real pay plan and grade are what is lost.
     f"select '{fam}', snapshot, row_num, 'pay_plan', pay_plan, 'numeric_pay_plan', case when agency = grade || pay_plan then 'pay plan and grade fields hold a copy of the agency code; real pay plan and grade lost' else 'numeric pay plan; cause not established' end from {S(fam)} where pay_plan in ('00', '01', '04', '06', '0T')",
     f"select '{fam}', snapshot, row_num, 'grade', grade, 'grade_overwritten', 'pay plan and grade fields hold a copy of the agency code; real pay plan and grade lost' from {S(fam)} where agency = grade || pay_plan and pay_plan in ('00', '01', '04', '06', '0T')",
     f"select '{fam}', snapshot, row_num, 'work_schedule', work_schedule, 'numeric_work_schedule', 'work schedule codes are letters; a digit is not a valid code' from {S(fam)} where work_schedule in ('1', '9')",
     f"select '{fam}', snapshot, row_num, 'adj_basic_pay', adj_basic_pay, 'malformed_pay', 'digits mixed with blanks, not six digits' from {S(fam)} where regexp_matches(adj_basic_pay, '[0-9]') and not regexp_full_match(trim(adj_basic_pay), '[0-9]{{6}}')",
     f"select '{fam}', snapshot, row_num, 'agency', agency, 'bad_agency', case when agency = grade || pay_plan then 'agency field holds grade+pay plan (reversed order); real agency lost; pay plan and grade look valid' else 'does not match agency pattern; cause not established (see README)' end from {S(fam)} where not regexp_full_match(trim(agency), '[A-Z]{{2}}([A-Z0-9*]{{2}})?')",
     f"select '{fam}', snapshot, row_num, 'grade', grade, 'bad_grade', 'does not match grade pattern' from {S(fam)} where not regexp_full_match(trim(grade), '([0-9A-Z]{{1,2}}|\\*\\*|)')",
    ]
for fam in ('dynamic_nondod', 'dynamic_dod'):
    parts.append(f"select '{fam}', snapshot, row_num, 'acc_sep_ind', acc_sep_ind, 'bad_acc_sep_code', 'not a valid accession/separation code in any era' from {S(fam)} where not regexp_full_match(trim(acc_sep_ind), '([AS]|A[A-E]|S[A-L])')")
sql = ' union all '.join(parts)
con.execute(f"copy ({sql}) to 'manifest/known_defects.parquet' (format parquet, compression zstd)")
print(con.sql("select fam, defect, count(*) as n, min(snapshot) as first_snapshot, max(snapshot) as last_snapshot from read_parquet('manifest/known_defects.parquet') group by 1,2 order by 1,2").df().to_string(index=False))
print('total', con.sql("select count(*) from read_parquet('manifest/known_defects.parquet')").fetchone()[0])
