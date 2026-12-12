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

def test_2005_2011_status_and_dynamics_vs_fwd():
    s = pd.read_csv('proof/status_vs_fwd_2005_2011.csv')
    assert len(s) == 28 and (s['diff'] == (s.dataset_rows - s.fwd_rows)).all()
    assert (s[s.snap >= 200912]['diff'] == 0).all() and len(s[s.snap >= 200912]) == 9
    old = s[s.snap < 200912]
    assert len(old) == 19 and old['diff'].min() == 6 and old['diff'].max() == 21   # dataset has more rows than FWD before 2009-12
    d = pd.read_csv('proof/dynamics_vs_fwd_2005_2011.csv')
    g = d.groupby('kind')[['fwd_rows', 'dataset_rows']].sum()
    assert g.loc['accession'].fwd_rows == 1953569 and g.loc['accession'].dataset_rows == 1955906
    assert g.loc['separation'].fwd_rows == 1712323 and g.loc['separation'].dataset_rows == 1649945
    c = pd.read_csv('proof/separations_by_code_vs_fwd_2005_2011.csv').set_index('category_code')
    assert c['diff'].sum() == -62378 and c.loc['SL', 'diff'] == -61655

def test_known_breaks_proofs():
    f = pd.read_csv('proof/id_continuity_fbi_2006.csv')
    fbi = f[f.grp == 'DJ02 (FBI)'].set_index(['from_snapshot', 'to_snapshot'])
    assert fbi.loc[('2006-06', '2006-09'), 'ids_also_in_to'] == 0 and fbi.loc[('2006-06', '2006-12'), 'ids_also_in_to'] == 0
    assert (fbi.ids_also_in_to / fbi.rows_in_from).drop([('2006-06', '2006-09'), ('2006-06', '2006-12')]).min() > 0.97
    rest = f[f.grp == 'other DJ']
    assert (rest.ids_also_in_to / rest.rows_in_from).min() > 0.95
    o = pd.read_csv('proof/tsa_occupation_2005_2006.csv').set_index('snapshot')
    assert o.loc['2005-12', 'series_0019'] > 40 * o.loc['2005-12', 'series_1802']
    assert o.loc['2006-03', 'series_1802'] > 40 * o.loc['2006-03', 'series_0019']
