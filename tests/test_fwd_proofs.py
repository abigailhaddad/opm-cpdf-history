"""The data.opm.gov comparison tables are internally consistent and say what the README says."""
import pandas as pd

def test_separations_vs_fwd_totals():
    d = pd.read_csv('proof/separations_vs_fwd.csv')
    assert ((d.dataset_rows - d.fwd_rows) == d['difference']).all()
    assert d.fwd_rows.sum() == 500320 and d.dataset_rows.sum() == 477032
    assert d[d.fwd_category_code == 'SL']['difference'].sum() == -20058

def test_2012_2014_status_matches_and_separations_short():
    s = pd.read_csv('proof/status_vs_fwd_2012_2014.csv')
    assert len(s) == 10 and (s['diff'] == 0).all()
    d = pd.read_csv('proof/dynamics_vs_fwd_2012_2014.csv')
    g = d.groupby('kind')[['fwd_rows', 'dataset_rows']].sum()
    assert g.loc['accession'].fwd_rows == g.loc['accession'].dataset_rows == 481038
    assert g.loc['separation'].fwd_rows - g.loc['separation'].dataset_rows == 20509
    c = pd.read_csv('proof/separations_by_code_vs_fwd_2012_2014.csv').set_index('fwd_category_code')
    assert c['diff'].sum() == -20509 and c.loc['SL', 'diff'] == -20265
