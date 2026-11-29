from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import pytest
from cfm_id import joint_natural_entry as workflow
from cfm_id.joint_query_exchange import packet,check_packet,evaluate
from test_network_existing_entry import fixture,prepared


def bounded(contrast=True):
    case,s=fixture(True);ev=s['family']['evidence']
    s['conditions'][-1]['status']='NOT_ADOPTED'
    s['conditions'].append(dict(code='complete_bounded_model',statement='没有其他限制',status='ADOPTED',evidence=ev))
    if contrast:s['target']['value'].update(quantity='DIFFERENCE',reference_components=[dict(assignment={'A':0,'B':0},probability=None)])
    return case,s


def finish(case,s):
    r=prepared(case,s);sheet=r['condition_review']
    return workflow.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={x['code']:'ADOPTED' for x in sheet['items']}))

def bounded_count():
    case, s = bounded(False)
    s['study']['value']['outcome'] = '每班处理的标准件数量，单位标准件/班'
    s['study']['value']['outcome_kind'] = 'count'
    ev = s['family']['evidence']
    s['outcome_bounds'] = dict(
        value=dict(ranges=[
            dict(node='A', lower='0', upper='100', unit='标准件/班',
                 range_basis='DECLARED_SUPPORT',
                 assignment_scope='ALL_ASSIGNMENTS'),
            dict(node='B', lower='0', upper='20', unit='标准件/班',
                 range_basis='DECLARED_SUPPORT',
                 assignment_scope='ALL_ASSIGNMENTS'),
        ]),
        evidence=deepcopy(ev),
    )
    return case, s


def test_bounded_count_example_uses_station_ranges_in_queries_and_result():
    case, s = bounded_count()
    r = finish(case, s)
    handoff = packet(case, r)['estimate_handoff']

    by_node = {q['unit']: q for q in handoff['queries']}
    assert set(by_node) == {'A', 'B'}
    assert (by_node['A']['lower'], by_node['A']['upper']) == ('0', '100')
    assert (by_node['B']['lower'], by_node['B']['upper']) == ('0', '20')

    values = {
        q['id']: {'A': '80', 'B': '8'}[q['unit']]
        for q in handoff['queries']
    }
    result = evaluate(handoff, values)
    assert (F(result['lower']), F(result['upper'])) == (F(11), F(56))

def test_off_support_count_policy_returns_range_without_mean_query():
    case, s = bounded_count()
    s['target']['value']['weights'] = {'A': '1', 'B': '0'}
    s['information']['value']['assignment_masses'] = [
        dict(assignment={'A': 0, 'B': 0}, probability='1')
    ]

    r = finish(case, s)
    handoff = packet(case, r)['estimate_handoff']
    certificate = r['joint_entry']['native_result']['certificate']

    assert handoff['queries'] == []
    assert (certificate['lower'], certificate['upper']) == ('0', '100')

def test_full_support_count_policy_equals_observed_mean_after_query():
    case, s = bounded_count()
    s['target']['value']['weights'] = {'A': '1', 'B': '0'}
    s['information']['value']['assignment_masses'] = [
        dict(assignment={'A': 1, 'B': 1}, probability='1')
    ]

    r = finish(case, s)
    handoff = packet(case, r)['estimate_handoff']
    queries = handoff['queries']

    assert len(queries) == 1
    query = queries[0]
    assert query['unit'] == 'A'
    assert query['observed_assignment_probability'] == '1'
    assert (query['lower'], query['upper']) == ('0', '100')

    result = evaluate(handoff, {query['id']: '80'})
    assert (F(result['lower']), F(result['upper'])) == (F(80), F(80))

def test_reversed_station_range_names_station():
    case, s = bounded_count()
    s['outcome_bounds']['value']['ranges'][0]['lower'] = '101'

    with pytest.raises(
        ValueError,
        match='OBSERVATIONAL_OUTCOME_RANGE_REVERSED:A'
    ):
        prepared(case, s)

def test_mean_above_station_upper_bound_names_station_and_limit():
    case, s = bounded_count()
    r = finish(case, s)
    handoff = packet(case, r)['estimate_handoff']

    values = {
        q['id']: ('110' if q['unit'] == 'A' else '8')
        for q in handoff['queries']
    }

    with pytest.raises(
        ValueError,
        match='OBSERVATIONAL_MEAN_EXCEEDS_UPPER_BOUND:A:100'
    ):
        evaluate(handoff, values)

def test_changing_station_range_invalidates_old_certificate():
    case, s = bounded_count()
    r = finish(case, s)

    changed = deepcopy(r)
    changed['joint_entry']['reading']['outcome_bounds']['value']['ranges'][0]['upper'] = '120'

    assert not workflow.replay(case, changed['draft'], changed)

@pytest.mark.parametrize('range_case', ['missing', 'sample_extrema', 'observed_only'])
def test_unusable_outcome_range_requires_clarification(range_case):
    case, s = bounded_count()

    if range_case == 'missing':
        s.pop('outcome_bounds')
    elif range_case == 'sample_extrema':
        s['outcome_bounds']['value']['ranges'][0]['range_basis'] = 'SAMPLE_EXTREMA'
    else:
        for row in s['outcome_bounds']['value']['ranges']:
            row['assignment_scope'] = 'OBSERVED_ASSIGNMENTS_ONLY'

    r = prepared(case, s)

    assert r['joint_entry']['state'] == 'NEEDS_INPUT'
    assert r['joint_entry']['reason_code'] == 'NETWORK_INFORMATION_REQUIRED'
    assert not r['backend_called']

@pytest.mark.parametrize('mixed',[False,True])
def test_joint_policies_have_attainable_bounds_under_full_potential_outcome_worlds(mixed):
    case,s=bounded();t=s['target']['value']
    if mixed:
        t['components']=[dict(assignment={'A':1,'B':1},probability='1/4'),dict(assignment={'A':0,'B':0},probability='3/4')]
        t['reference_components']=[dict(assignment={'A':1,'B':1},probability='3/4'),dict(assignment={'A':0,'B':0},probability='1/4')]
    r=finish(case,s);assert workflow.replay(case,r['draft'],r)
    p=packet(case,r);assert check_packet(case['case_id'],p)['query_count']==4
    h=p['estimate_handoff'];nodes=['A','B'];assignments=list(product((0,1),repeat=2))
    d={z:F(0) for z in assignments}
    for sign,side in [(1,t['components']),(-1,t['reference_components'])]:
        for c in side:d[tuple(c['assignment'][n] for n in nodes)]+=sign*F(c['probability'] or '1')
    for seed in range(5):
        means={(node,z):F((seed+2*i+j)%6,5) for i,node in enumerate(nodes) for j,z in enumerate(assignments)}
        values={q['id']:str(means[(q['unit'],tuple(q['assignment']))]) for q in h['queries']}
        actual=evaluate(h,values)
        extremes=[]
        for maximize in (False,True):
            # Explicit conditional potential-outcome worlds, not the producer's residual boxes.
            # Bernoulli draws with these means are jointly constructible for every actual A.
            worlds={(i,z,a):(means[(i,a)] if z==a else F(int((d[z]>0)==maximize)))
                    for i in nodes for z in assignments for a in assignments}
            for i in nodes:
                for a in assignments:assert worlds[i,a,a]==means[i,a]  # consistency + all observed means
            effect=sum(F(1,2)*d[z]*sum(F(1,4)*worlds[i,z,a] for a in assignments) for i in nodes for z in assignments)
            extremes.append(effect)
        assert (F(actual['lower']),F(actual['upper']))==tuple(extremes)
    corrupt=deepcopy(r);corrupt['joint_entry']['projection']['parameter_queries'][0]['assignment']=[0,1]
    assert not workflow.replay(case,corrupt['draft'],corrupt)


def test_identical_policies_cancel_jointly_instead_of_subtracting_separate_bounds():
    case,s=bounded();s['target']['value']['reference_components']=deepcopy(s['target']['value']['components'])
    r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert (c['lower'],c['upper'])==('0','0') and workflow.replay(case,r['draft'],r)


def test_off_support_binary_policy_gets_range_without_invented_mean_queries():
    case,s=bounded(False)
    s['information']['value']['assignment_masses']=[dict(assignment={'A':0,'B':0},probability='1')]
    r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert (c['lower'],c['upper'])==('0','1')
    assert not packet(case,r)['estimate_handoff']['queries']


@pytest.mark.parametrize('change,reason',[
    ('extra','UNEXPRESSED_ADDITIONAL_RESTRICTION'),('sufficiency','BOUNDED_EXPOSURE_RESTRICTION_NOT_PROJECTED'),
    ('pending','UNDECIDED_RESTRICTION'),('incomplete','NETWORK_INFORMATION_REQUIRED'),
    ('missing_mean','BOUNDS_CONDITIONAL_MEAN_NOT_COVERED'),
])
def test_no_restriction_or_source_gap_can_be_erased(change,reason):
    case,s=bounded();ev=s['family']['evidence']
    if change in ('extra','pending'):s['remaining']=[dict(code='individual',statement='任何人都不能变差',status='ADOPTED' if change=='extra' else 'UNDECIDED',evidence=ev)]
    if change=='sufficiency':s['conditions'].append(dict(code='mean_sufficiency',statement='采用均值充分性',status='ADOPTED',evidence=ev))
    if change=='incomplete':s['conditions'][-1]['status']='UNKNOWN'
    if change=='missing_mean':s['information']['value']['outcome_nodes']=['A']
    r=prepared(case,s)
    assert r['joint_entry']['reason_code']==reason and not r['backend_called']

def test_station_ranges_are_listed_for_researcher_confirmation():
    case, s = bounded_count()
    r = prepared(case, s)

    item = next(
        item for item in r['condition_review']['items']
        if item['code'] == 'outcome_bounds'
    )

    assert item['label'] == '各站产量范围与单位'
    assert 'A' in item['quote'] and '[0,100]' in item['quote']
    assert 'B' in item['quote'] and '[0,20]' in item['quote']

def test_researcher_supplied_ranges_are_confirmed_separately_and_used():
    case, s = bounded_count()
    s.pop('outcome_bounds')
    s['researcher_supplied_outcome_bounds'] = [
        dict(node='A', lower='0', upper='100', unit='标准件/班',
             assignment_scope='ALL_ASSIGNMENTS'),
        dict(node='B', lower='0', upper='20', unit='标准件/班',
             assignment_scope='ALL_ASSIGNMENTS'),
    ]

    prepared_report = prepared(case, s)
    item = next(
        item for item in prepared_report['condition_review']['items']
        if item['code'] == 'researcher_supplied_outcome_bounds'
    )
    assert item['label'] == '研究者补充的产量范围（须单独确认）'
    assert '[0,100]' in item['quote'] and '[0,20]' in item['quote']

    r = finish(case, s)
    assert r['review_record']['decisions']['researcher_supplied_outcome_bounds'] == 'ADOPTED'
    handoff = packet(case, r)['estimate_handoff']
    values = {
        q['id']: {'A': '80', 'B': '8'}[q['unit']]
        for q in handoff['queries']
    }
    result = evaluate(handoff, values)
    assert (F(result['lower']), F(result['upper'])) == (F(11), F(56))