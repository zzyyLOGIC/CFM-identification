"""Statistical unit, missing prerequisites and confidence/ID separation."""
from copy import deepcopy
from fractions import Fraction as Q
from math import comb
import pytest
from cfm_id_llm.paired_summary_reading import load, compile_reading
from research_partial.paired_uncertainty import assess, eligible
from research_partial.paired_summary_binding import compare
from tests_gateway.test_paired_summary_reading import payload, candidate


def spec():
    return dict(sampling=dict(independent_pairs=dict(state='ASSUMED_FOR_THEOREM',scope='FULL_STUDY',
        explanation='Synthetic independent pairs',evidence=[]),recording_error_bound='0',recording_error_evidence=[]),additional_constraints=[])


def material(values):
    return dict(binding='synthetic-test', records=[dict(pair=str(i),first=str(a),second=str(b)) for i,(a,b) in enumerate(values)],
        metadata=dict(mapping=dict(first_policy='First',second_policy='Second',outcome='Proportion')),
        sources=[dict(source_id='simulation',text='Explicit synthetic independent complete pairs, exact proportions.')])


def test_identical_observed_differences_do_not_imply_zero_sampling_error():
    m=material([('1/2','1/4')]*6); u=assess(m,spec(),adopted=True)
    assert u['independent_units']==6 and len(u['pair_differences'])==6
    assert u['descriptive_sd']==0
    assert Q(u['mean_difference_interval'][0])<0<Q(u['mean_difference_interval'][1])
    assert not u['identical_distribution_assumed'] and not u['within_pair_independence_assumed']
    assert not u['statistical_proof_in_causal_certificate']


@pytest.mark.parametrize('change',['not_adopted','missing','scope','precision','rejected'])
def test_no_inference_without_declared_independence_scope_precision_and_decision(change):
    s=spec()
    if change=='missing':s={}
    if change=='scope':s['sampling']['independent_pairs']['scope']='PARTIAL_OR_UNKNOWN'
    if change=='precision':s['sampling']['recording_error_bound']=None
    if change=='rejected':s['sampling']['independent_pairs']['state']='REJECTED'
    u=assess(material([('.6','.2'),('.4','.3')]),s,adopted=change!='not_adopted')
    assert u['state']=='NOT_AVAILABLE' and not u['confidence_interval'] and 'mean_difference_interval' not in u
    assert Q(u['estimate_exact'])==Q(1,4)


def test_rounding_expands_intervals_and_does_not_change_the_estimate():
    m=material([('.6','.2'),('.4','.3')]*100);s=spec()
    a=assess(m,s,adopted=True);s['sampling']['recording_error_bound']='1/10000';b=assess(m,s,adopted=True)
    assert a['estimate_exact']==b['estimate_exact']
    assert Q(a['mean_difference_interval'][0])-Q(b['mean_difference_interval'][0])==Q(2,10000)
    assert Q(b['mean_difference_interval'][1])-Q(a['mean_difference_interval'][1])==Q(2,10000)


def test_finite_sample_coverage_with_heterogeneous_independent_trials():
    # Exact Poisson-binomial enumeration: heterogeneous +/-1 pair differences.
    probabilities=[.2,.8]*10; mass=[1.0]
    for p in probabilities:
        nxt=[0.0]*(len(mass)+1)
        for k,w in enumerate(mass):nxt[k]+=w*(1-p);nxt[k+1]+=w*p
        mass=nxt
    target=sum(2*p-1 for p in probabilities)/20
    coverage=0
    for k,w in enumerate(mass):
        m=material([(1,0)]*k+[(0,1)]*(20-k));u=assess(m,spec(),adopted=True,alpha=.2)
        lo,hi=map(lambda x:float(Q(x)),u['mean_difference_interval'])
        coverage+=w*(lo<=target<=hi)
    assert coverage>=.8


def test_sampling_reading_never_upgrades_legacy_or_unquoted_conditions(payload):
    m=load(payload); c=candidate(m)
    assert not eligible(compile_reading(m,c))
    c['sampling']=spec()['sampling']
    with pytest.raises(ValueError):compile_reading(m,c)


@pytest.mark.parametrize('value',[0.0001,'0.0001','1/10000'])
def test_numeric_and_text_precision_normalize_without_changing_meaning(payload,value):
    payload['study_fields']['design']+=' 各组实验相互独立。'
    payload['study_fields']['data']+=' 每个比例的记录误差不超过0.0001。'
    m=load(payload);c=candidate(m);s=spec()['sampling'];s['recording_error_bound']=value
    def e(key):return [dict(source_id=key,quote=next(s['text'] for s in m['sources'] if s['source_id']==key))]
    s['independent_pairs']['evidence']=e('form_design');s['recording_error_evidence']=e('form_data');c['sampling']=s
    compiled=compile_reading(m,c)
    assert compiled['sampling']['recording_error_bound']=='1/10000'
    assert c['sampling']['recording_error_bound']==value


def test_curve_reuses_certificate_and_separates_plugin_bounds_from_coverage():
    m=material([('.6','.2'),('.4','.3')]);u=assess(m,spec(),adopted=True)
    original=deepcopy(m);r=compare(m,spec(),['0','1/10','1'],uncertainty=u)
    c=r['curve']; assert m==original and c['target_unchanged']
    assert c['confidence_band'] and c['band_covers_all_delta'] and not r['confidence_interval']
    assert Q(c['sample_zero_threshold'])==Q(1,4)
    assert c['rows'][0]['lower']==c['rows'][0]['upper']=='1/4'
    assert Q(c['rows'][-1]['lower'])==Q(-3,8) and Q(c['rows'][-1]['upper'])==Q(5,8)
    for row in c['rows']:
        assert Q(row['confidence_lower'])<=Q(row['lower'])<=Q(row['upper'])<=Q(row['confidence_upper'])
    # Independent certificate evaluation at a non-grid delta agrees with the
    # piecewise-linear display; no smoothed/fitted curve replaces mathematics.
    d=Q(137,1000);a=max((x for x in c['rows'] if Q(x['delta'])<=d),key=lambda x:Q(x['delta']))
    b=min((x for x in c['rows'] if Q(x['delta'])>=d),key=lambda x:Q(x['delta']))
    from cfm_id import symbolic_mean_joint as route
    expected=route.evaluate(r['certificate'],r['problem'],dict(m1='1/2',m0='1/4',delta=str(d)))
    for key in ('lower','upper'):
        interpolated=Q(a[key])+(d-Q(a['delta']))/(Q(b['delta'])-Q(a['delta']))*(Q(b[key])-Q(a[key]))
        assert interpolated==Q(expected[key])


def test_curve_without_sampling_basis_is_still_available():
    r=compare(material([('.2','.6'),('.3','.4')]),dict(additional_constraints=[]),['0','1'])
    assert not r['curve']['confidence_band'] and r['curve']['sample_sign']=='NEGATIVE'
    assert Q(r['curve']['sample_zero_threshold'])==Q(1,4)
    assert all('confidence_lower' not in x for x in r['curve']['rows'])
