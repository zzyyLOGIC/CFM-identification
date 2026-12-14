from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import pytest
import gzip
import json
from pathlib import Path
from cfm_id import joint_natural_entry as workflow
from cfm_id.joint_query_exchange import packet,check_packet,evaluate
from demo.tests.policy_fixtures import fixture,prepared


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
    case['business_question'] = '下周两个站每班都按两站全用的同一张表排，平均每站每班处理多少标准件？'
    text = ('A、B两站相邻且关系在排班前固定。每站每班启用助手记1，未启用记0。过去按业务需要排班；允许实际排班与站点潜在产量有关，'
            '不采用无混杂。原总体四份完整排班各占1/4，逐站各排班的条件总体均值可查询。'
            '下周固定同一处理前背景，A、B等权。结果为每班处理的标准件数，单位标准件/班。'
            '采用一致性、均值有限，除明列的范围和条件外没有其他限制。')
    case['sources'][0]['text'] = text
    s['family']['evidence'][0]['quote'] = text
    s['target']['value']['description'] = case['business_question']
    permission = '允许实际排班与站点潜在产量有关'
    s['conditions'].append(dict(code='selection_on_potential_outcomes_allowed', statement=permission, status='ADOPTED',
                                evidence=[dict(source_id='s', quote=permission)]))
    s['study']['value']['outcome'] = '每班处理的标准件数量，单位标准件/班'
    s['study']['value']['outcome_kind'] = 'count'
    s['study']['value']['outcome_unit'] = '标准件/班'
    caps = '下周所有完整排班下，A每班产量范围为0至100标准件，B为0至20标准件。'
    case['sources'].append(dict(source_id='capacity',kind='OTHER',text=caps))
    s['outcome_bounds'] = dict(
        value=dict(ranges=[
            dict(node='A', lower='0', upper='100', unit='标准件/班', period='下周',
                 range_basis='DECLARED_SUPPORT',
                 assignment_scope='ALL_ASSIGNMENTS'),
            dict(node='B', lower='0', upper='20', unit='标准件/班', period='下周',
                 range_basis='DECLARED_SUPPORT',
                 assignment_scope='ALL_ASSIGNMENTS'),
        ]),
        evidence=[dict(source_id='capacity',quote=caps)],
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

    result = prepared(case, s)
    assert result['joint_entry']['reason_code'] == 'OBSERVATIONAL_OUTCOME_RANGE_REVERSED:A'
    assert result['clarification_questions'] and not result['backend_called']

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
    case['sources'].pop()  # Here the limits are first supplied by the researcher.
    case['sources'].append(dict(source_id='user_reply_1',kind='OTHER',
        text='我确认下周所有排班下A每班0至100标准件，B每班0至20标准件。'))
    s['researcher_supplied_outcome_bounds'] = [
        dict(node='A', lower='0', upper='100', unit='标准件/班',
             assignment_scope='ALL_ASSIGNMENTS', period='下周', reply_source_id='user_reply_1'),
        dict(node='B', lower='0', upper='20', unit='标准件/班',
             assignment_scope='ALL_ASSIGNMENTS', period='下周', reply_source_id='user_reply_1'),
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



def only_a_without_support(s):
    s['target']['value']['weights'] = {'A':'1','B':'0'}
    s['information']['value']['assignment_masses'] = [dict(assignment={'A':0,'B':0},probability='1')]


def add_supplement(case,s,node,lo,hi):
    ref='user_reply_1'
    case['sources'].append(dict(source_id=ref,kind='OTHER',
        text=f'另行确认下周所有完整排班下{node}站每班产量范围为[{lo},{hi}]标准件。'))
    s['researcher_supplied_outcome_bounds']=[dict(node=node,lower=lo,upper=hi,unit='标准件/班',
        period='下周',assignment_scope='ALL_ASSIGNMENTS',reply_source_id=ref)]


def test_supplement_applies_with_original_range_and_cannot_clear_a_conflict():
    case,s=bounded_count()
    only_a_without_support(s)
    add_supplement(case,s,'A','20','160')
    result=finish(case,s)
    cert=result['joint_entry']['native_result']['certificate']
    assert (cert['lower'],cert['upper'])==('20','100')
    assert workflow.replay(case,result['draft'],result)
    s['researcher_supplied_outcome_bounds'][0]['lower']='120'
    case['sources'][-1]['text']=case['sources'][-1]['text'].replace('[20,160]','[120,160]')
    blocked=prepared(case,s)
    assert blocked['joint_entry']['reason_code']=='OUTCOME_BOUNDS_CONFLICT'
    assert not blocked['backend_called'] and 'A' in blocked['clarification_questions'][0]
    with pytest.raises(ValueError,match='JOINT_REPLAY_REQUIRED'):
        packet(case,blocked)


def test_original_and_supplement_can_cover_different_stations():
    case,s=bounded_count()
    s['outcome_bounds']['value']['ranges'].pop()
    add_supplement(case,s,'B','0','20')
    result=finish(case,s)
    pkg=packet(case,result)
    assert check_packet(case['case_id'],pkg)['query_count']==2
    handoff=pkg['estimate_handoff']
    assert [(q['unit'],q['upper']) for q in handoff['queries']]==[('A','100'),('B','20')]
    s['researcher_supplied_outcome_bounds'][0]['reply_source_id']='capacity'
    assert prepared(case,s)['joint_entry']['state']=='NEEDS_INPUT'


@pytest.mark.parametrize('kind,lo,hi,expected',[
    ('count','0','3/2',('0','1')), ('count','1/4','3/4',None),
    ('binary','0','0',('0','0')), ('binary','1/4','3/4',None),
    ('continuous','0','3/2',('0','3/2')),
])
def test_per_shift_support_sets_attainable_mean_endpoints(kind,lo,hi,expected):
    case,s=bounded_count()
    only_a_without_support(s)
    s['study']['value']['outcome_kind']=kind
    row=s['outcome_bounds']['value']['ranges'][0]
    row.update(lower=lo,upper=hi)
    if expected is None:
        stopped=prepared(case,s)
        assert stopped['joint_entry']['reason_code']=='OUTCOME_BOUNDS_CONFLICT'
        assert not stopped['backend_called']
        return
    result=finish(case,s)
    cert=result['joint_entry']['native_result']['certificate']
    assert (cert['lower'],cert['upper'])==expected
    assert not packet(case,result)['estimate_handoff']['queries']
    assert workflow.replay(case,result['draft'],result)


def test_period_and_units_checked_before_use_and_explicit_conversion_can_resume():
    case,s=bounded_count()
    only_a_without_support(s)
    a=s['outcome_bounds']['value']['ranges'][0]
    a['period']='上周'
    assert '下周' in prepared(case,s)['clarification_questions'][0]
    a.update(period='下周',unit='箱/班')
    assert '换算' in prepared(case,s)['clarification_questions'][0]
    text='A的范围按箱计，每箱等于20标准件。'
    case['sources'].append(dict(source_id='conversion',kind='OTHER',text=text))
    s['outcome_unit_conversions']=[dict(value=dict(from_unit='箱/班',to_unit='标准件/班',factor='20'),
                                       evidence=[dict(source_id='conversion',quote=text)])]
    result=finish(case,s)
    cert=result['joint_entry']['native_result']['certificate']
    assert (cert['lower'],cert['upper'])==('0','2000')
    assert 'outcome_unit_conversions' in result['review_record']['decisions']


def test_integer_shift_outputs_allow_a_fractional_observed_mean():
    case,s=bounded_count()
    s['target']['value']['weights']={'A':'1','B':'0'}
    s['information']['value']['assignment_masses']=[dict(assignment={'A':1,'B':1},probability='1')]
    s['outcome_bounds']['value']['ranges'][0]['upper']='3/2'
    handoff=packet(case,finish(case,s))['estimate_handoff']
    query,=handoff['queries']
    assert query['upper']=='1'
    result=evaluate(handoff,{query['id']:'1/2'})
    assert (result['lower'],result['upper'])==('1/2','1/2')


def test_missing_selection_permission_and_out_of_scope_policies_do_not_dispatch():
    case,s=bounded_count()
    s['conditions']=[c for c in s['conditions'] if c['code']!='selection_on_potential_outcomes_allowed']
    report=prepared(case,s)
    assert '允许实际排班' in report['clarification_questions'][0] and not report['backend_called']
    for mixed in (True,False):
        case,s=bounded_count()
        t=s['target']['value']
        other=dict(assignment={'A':0,'B':0},probability=None)
        if mixed:
            t['components'][0]['probability']=other['probability']='1/2'
            t['components'].append(other)
        else:
            t.update(quantity='DIFFERENCE',reference_components=[other])
        result=prepared(case,s)
        assert result['joint_entry']['reason_code']=='BOUNDED_FIXED_POLICY_REQUIRED'
        assert not result['backend_called']


def test_accept_historical_packets_saved_by_main_before_bounded_outcomes():
    # These are frozen packets produced by main at 7897516, including the old audits.
    with gzip.open(Path(__file__).parent/'fixtures'/'network_policy_packets_7897516.json.gz','rt',encoding='utf8') as stream:
        packets=json.load(stream)
    assert set(packets)=={'binary-bounds','random-policy','observed-policy'}
    for saved in packets.values():
        assert check_packet(saved['run_id'],saved)['state']=='RECEIVED'
    broken=deepcopy(packets['binary-bounds'])
    broken['source_report']['joint_entry']['projection']['parameter_queries'][0]['probability']='1'
    with pytest.raises(ValueError,match='JOINT_REPLAY_REQUIRED'):
        check_packet(broken['run_id'],broken)


def test_homepage_count_policy_delivers_station_queries_to_estimate():
    from cfm_id import project as homepage
    from cfm_id_llm import information_scope_audit, network_source_route as route
    case,s=bounded_count()
    evidence=s['family']['evidence']
    scope={k:dict(value=v,evidence=evidence) for k,v in dict(single_question=True,
        assignment='SELF_SELECTED',target='FIXED_POLICY_LEVEL',mean_constraints='NOT_STATED',
        policy_information='FULL_ASSIGNMENT_INFORMATION').items()}
    scope.update(binding=route.binding(case),scientific_approval=False)
    audit=prepared(case,s)['joint_entry']['audit']
    from demo.tests.joint_fixtures import complete_network_audit, premise_fields
    audit.update(complete_network_audit(evidence, evidence[0]['quote']), **premise_fields(s))
    audit.update(information_scope_version=information_scope_audit.VERSION,information_scopes=[
        dict(field='information',nature='POPULATION',statistic='MEANS',results='SEPARATE_OUTCOMES',
             treatments='FULL_ASSIGNMENT',outcome_nodes=['A','B'],evidence=evidence)])
    replies=dict(direct_draft=dict(verification_route='NETWORK_OBSERVATIONAL_POLICY'),
                 network_source_route=scope,joint_source_read=s,joint_source_audit=audit)
    planned=homepage.direct_then_verify(case,lambda req,stage:replies[stage],population_ate=True)
    assert planned['joint_entry']['state']=='REVIEW_REQUIRED' and not planned['backend_called']
    sheet=planned['condition_review']
    report=workflow.complete(case,planned,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={item['code']:'ADOPTED' for item in sheet['items']}))
    result=packet(case,report)
    assert check_packet(case['case_id'],result)['query_count']==2
    q=result['estimate_handoff']['queries']
    example=Path(__file__).parents[2]/'examples'/'observational_policy_queries.json'
    assert q==json.loads(example.read_text(encoding='utf8'))
    assert [(row['unit'],row['assignment'],row['observed_assignment_probability'],row['upper'])
            for row in q]==[('A',[1,1],'1/4','100'),('B',[1,1],'1/4','20')]
    value=evaluate(result['estimate_handoff'],{q[0]['id']:'80',q[1]['id']:'8'})
    assert (value['lower'],value['upper'])==('11','56')
