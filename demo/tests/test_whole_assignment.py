"""Audited whole plans without a fixed network, independent of case text."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, joint_query_exchange as exchange
from cfm_id import network_existing_entry as policy, whole_assignment as method
from cfm_id_llm import network_existing_reading as reader, whole_assignment_audit as scope
from cfm_id_llm import network_completeness_audit, information_scope_audit
from cfm_id_llm.compact_study import digest
from demo.tests.joint_fixtures import audit_fields
from demo.tests.policy_fixtures import fixture


def inputs():
    case, s = fixture()
    text = ('Both units enter at the outset. A fair draw selects exactly one of the two, '
            'independently of their potential outcomes. The outcome is binary and recorded '
            'under the actual complete assignment. We know the exact rates for both units '
            'under both placements. Links formed afterwards. The link table is complete. '
            'We decline the fixed network assumption.')
    case.update(business_question='Compare putting a van at A versus B, weighting A twice as much.',
                response_language='en')
    case['sources'][0]['text'] = text
    for row in list(s.values())+s['conditions']:
        if isinstance(row,dict) and row.get('evidence'):
            row['evidence'][0]['quote'] = text
    a, b = {'A':1,'B':0}, {'A':0,'B':1}
    s['target']['value'].update(description=case['business_question'], quantity='DIFFERENCE',
        components=[dict(assignment=a, probability=None)],
        reference_components=[dict(assignment=b, probability=None)], weights={'A':'2/3','B':'1/3'})
    s['information']['value']['assignment_cells'] = [a, b]
    s['design']['value'] = dict(kind='complete_randomization_binary_v1',m=1)
    s['conditions'][1].update(status='NOT_ADOPTED',statement='We decline the fixed network assumption.')
    s['conditions'][2].update(status='UNKNOWN',statement='No separate claim.',evidence=[])
    return case, s


def plan(case, raw, roles=None, draft_status='PARTIAL'):
    s = reader.inspect(case, raw)
    evidence = s['study']['evidence']
    audit = dict(**audit_fields(s), binding=reader.binding(case,s), scientific_approval=False,
        network_completeness_version=network_completeness_audit.VERSION,
        network_completeness=dict(basis='COMPLETE_DECLARED',
            coverage_statement='The link table is complete.', evidence=evidence),
        information_scope_version=information_scope_audit.VERSION,
        information_scopes=[dict(field='information',nature='POPULATION',statistic='MEANS',
            results='UNSPECIFIED',treatments='FULL_ASSIGNMENT',
            outcome_nodes=s['information']['value']['outcome_nodes'], evidence=evidence)],
        findings=[dict(field=k, verdict='MATCH', reason='Offline source audit', question=None,
                       evidence=v.get('evidence',[])) for k,v in reader.fields(s).items()])
    if roles is not False:
        audit[scope.KEY] = {k: v[0] for k, v in scope.ROLES.items()}
        audit[scope.KEY].update(roles or {})
    a = reader.check_audit_current(case, s, audit)
    draft = dict(answers=[dict(status=draft_status)])
    r = dict(version='test',draft=draft,draft_sha256=digest(draft),checks=[])
    return policy.plan(case,flow.base(flow.current_protocol(r),case,s,a))


def accept(case,r,choice='ADOPTED'):
    sheet=r['condition_review']
    decisions={x['code']:'ADOPTED' for x in sheet['items']}
    assert 'fixed_network' not in decisions
    decisions['whole_assignment_scope']=choice
    return flow.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions=decisions))


def test_changed_placement_not_a_changed_graph():
    case,s=inputs()
    request=reader.audit_request(case,reader.inspect(case,s))
    assert scope.KEY in json.loads(request['user_prompt'])['output_schema']['required']
    r=plan(case,s)
    e=r['joint_entry']
    assert e['state']=='REVIEW_REQUIRED' and not r.get('proof') and not r['backend_called']
    assert e['operation']==method.OPERATION and not flow._network_refusal(case,e['reading'],e['audit'])
    assert e['reading']['conditions'][1]['status']=='NOT_ADOPTED'
    assert set(e['required_conditions'])=={'consistency','finite_means','randomization'}
    for choice,state in [('DECLINED','UNSUPPORTED'),('UNSURE','REVIEW_REQUIRED')]:
        blocked=accept(case,r,choice)
        assert blocked['joint_entry']['state']==state and not blocked.get('proof')
        assert not blocked['backend_called'] and not blocked['estimation_handoff_allowed']
    result=accept(case,r)
    assert result['joint_entry']['state']=='POINT' and flow.replay(case,result['draft'],result)
    packet=exchange.packet(case,result)
    assert exchange.check_packet('adapter',packet)['query_count']==4
    h=packet['estimate_handoff']
    assert h['operator_spec']['forms'][0]==['2/3','1/3','-2/3','-1/3']
    assert [q['assignment'] for q in h['queries']]==[[1,0],[1,0],[0,1],[0,1]]
    assert 'population_evaluation' not in result['joint_entry']['native_result']
    assert 'edges' not in str(h['queries'])
    assert result['draft']['answers'][0]['status']=='PARTIAL'


@pytest.mark.parametrize('key',list(scope.ROLES))
@pytest.mark.parametrize('flag',['USES_LINKS','UNCLEAR'])
def test_link_selection_or_unresolved_role_never_activates(key, flag):
    case,s=inputs()
    r=plan(case,s,{key:flag})
    e=r['joint_entry']
    assert flow._network_refusal(case,e['reading'],e['audit'])
    assert e['state']=='UNSUPPORTED' and not r.get('condition_review') and not r.get('proof')


def test_no_authority_on_a_historical_or_incomplete_audit():
    case,s=inputs()
    r=plan(case,s,False)
    e=r['joint_entry']
    assert flow._network_refusal(case,e['reading'],e['audit'])
    assert not r.get('condition_review') and not r.get('proof')
    with pytest.raises(ValueError,match='INVALID_WHOLE_ASSIGNMENT_SCOPE'):
        plan(case,s,{'draw':'OK'})


def test_graph_selected_population_remains_outside_a_fixed_roster():
    case, raw = inputs()
    raw['family']['value'] = 'OTHER'
    raw['target']['value']['weights'] = {}
    s = reader.inspect(case, raw)
    assert scope.requested(s)
    a = dict(binding=reader.binding(case,s), scientific_approval=False,
             findings=[dict(field=k, verdict='MATCH', evidence=v.get('evidence',[]))
                       for k,v in reader.fields(s).items()])
    a[scope.KEY] = {k:v[0] for k,v in scope.ROLES.items()}
    assert not method.candidate(case, s, a)
    assert not method.link_boundary(case, flow.base({},case,s,a))
    a[scope.KEY]['population']='USES_LINKS'
    r=method.link_boundary(case, flow.base({},case,s,a))
    assert r['joint_entry']['reason_code']=='WHOLE_PLAN_LINK_DEPENDENT_SCOPE'
    assert not r['backend_called'] and not r['clarification_questions']
    fields = {row['field']:row for row in a['findings']}
    fields['target']['verdict']='READING_ERROR'
    assert not method.link_boundary(case, flow.base({},case,s,a))
    fields['target']['verdict']='MATCH'
    fields['family']['verdict']='READING_ERROR'
    assert policy._policy_boundary(case,s,a)[0]=='WHOLE_PLAN_LINK_DEPENDENT_SCOPE'
    assert not method.candidate(case,s,a)
    for k in ('target_scope_crosscheck','target','study','information','conditions.1'):
        fields[k]['verdict']='READING_ERROR'
        assert not policy._policy_boundary(case,s,a)
        fields[k]['verdict']='MATCH'
    fields['family']['verdict']='NEEDS_CLARIFICATION'
    assert not policy._policy_boundary(case,s,a)
    fields['family']['verdict']='READING_ERROR'
    a['binding']='different-study'
    assert not policy._policy_boundary(case,s,a)


def test_weighted_single_plan_with_independent_draws_and_no_assumed_network():
    case, s=inputs()
    text='A and B each have an independent coin toss. Their chances are 20% and 75%, respectively.'
    case['sources'].append(dict(source_id='draw',text=text,kind='OTHER'))
    s['design']=dict(value=dict(kind='heterogeneous_bernoulli_binary_v1',
                                 propensities={'A':'1/5','B':'3/4'}),
                     evidence=[dict(source_id='draw',quote=text)])
    s['conditions'][1].update(status='UNKNOWN',evidence=[],statement='Timing not stated.')
    s['target']['value'].update(quantity='MEAN',reference_components=None,weights={'A':'0','B':'1'})
    s['information']['value']['outcome_nodes']=['B']
    r=accept(case,plan(case,s,draft_status='NOT_POINT'))
    assert flow.replay(case,r['draft'],r)
    assert r['proof']['certificate']['plans']==[
        dict(assignment=[1,0],coefficient='1',draw_probability='1/20')]
    assert [q['unit'] for q in exchange.operator(r)['queries']]==['B']


def test_interference_is_allowed_and_changing_links_does_not_change_the_math():
    case,s=inputs()
    r1=accept(case,plan(case,s))
    s['network']['value']['edges']=[]
    r2=accept(case,plan(case,s))
    assert r1['proof']['source_binding']!=r2['proof']['source_binding']
    assert r1['proof']['certificate']['plans']==r2['proof']['certificate']['plans']
    assert 'network' not in r2['joint_entry']['problem']
    assert flow.replay(case,r2['draft'],r2)


def test_reverse_comparison_reverses_the_operator():
    case,s=inputs()
    t=s['target']['value']
    t['components'],t['reference_components']=t['reference_components'],t['components']
    r=accept(case,plan(case,s))
    assert [q['assignment'] for q in exchange.operator(r)['queries']]==[[0,1],[0,1],[1,0],[1,0]]
    assert r['proof']['certificate']['plans'][0]['coefficient']=='1'
    assert flow.replay(case,r['draft'],r)


@pytest.mark.parametrize('change',('randomization','consistency','finite_means','extra','off_support',
                                    'outcome_scope','source_cell','different_period'))
def test_existing_restrictions_remain_blocking(change):
    case,s=inputs()
    if change in ('consistency','randomization','finite_means'):
        c=next(x for x in s['conditions'] if x['code']==change)
        c.update(status='NOT_ADOPTED',evidence=s['study']['evidence'])
    elif change=='extra':
        s['remaining'].append(dict(code='restriction',statement='An extra equality',status='ADOPTED',
                                   evidence=s['study']['evidence']))
    elif change=='off_support':
        s['target']['value']['components'][0]['assignment']={'A':1,'B':1}
    elif change=='outcome_scope':
        s['information']['value']['outcome_nodes']=['A']
    elif change=='different_period':
        s['information']['value']['same_scope']=False
    else:
        s['information']['value']['assignment_cells'].pop()
    r=plan(case,s)
    assert r['joint_entry']['state']=='UNSUPPORTED'
    assert not r.get('condition_review') and not r.get('proof') and not r.get('backend_called')


def test_finite_lottery_weights_cancel_and_exact_means_are_optional():
    case,s=inputs()
    target=s['target']['value']
    a,b=s['information']['value']['assignment_cells']
    for key,probs in [('components',['3/4','1/4']),('reference_components',['1/4','3/4'])]:
        target[key]=[dict(assignment=z,probability=p) for z,p in zip((a,b),probs)]
        prefix=key.removesuffix('components')
        target[prefix+'draw_rule']=dict(value='PRESPECIFIED_RANDOM',evidence=s['study']['evidence'])
    s['exact_means']=dict(value=[dict(node=n,context=None,assignment=z,value=v)
        for z,v in ((a,'3/4'),(b,'1/4')) for n in ('A','B')],evidence=s['study']['evidence'])
    result=accept(case,plan(case,s))
    assert flow.replay(case,result['draft'],result)
    assert result['joint_entry']['native_result']['population_evaluation']['result']=='1/4'
    terms=result['proof']['certificate']['plans']
    assert [p['coefficient'] for p in terms]==['1/2','-1/2']
    assert all(p['draw_probability']=='1/2' for p in terms)
    target['reference_components']=deepcopy(target['components'])
    zero=accept(case,plan(case,s))
    assert not exchange.operator(zero)['queries']
    assert flow.replay(case,zero['draft'],zero)


def test_bound_certificate_cannot_change_the_plan_or_audit():
    case,s=inputs()
    r=accept(case,plan(case,s))
    for key in ('coefficient','assignment','draw_probability','roles','scope','target','formula','review'):
        forged=deepcopy(r)
        e=forged['joint_entry']
        if key=='roles':e['audit'][scope.KEY]['outcomes']='UNCLEAR'
        elif key=='scope':e['problem']['nodes'].reverse()
        elif key=='target':e['reading']['target']['value']['description']+=' changed'
        elif key=='review':forged['review_record']['decisions']['whole_assignment_scope']='DECLINED'
        elif key=='formula':forged['proof']['certificate']['identified_functional']='0'
        else:forged['proof']['certificate']['plans'][0][key]=[0,1] if key=='assignment' else '1/7'
        assert not flow.replay(case,forged['draft'],forged)
        with pytest.raises(ValueError):exchange.packet(case,forged)
