"""Generic full-assignment source conversion; no business-question keywords."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations
import pytest
from demo.tests.test_network_existing_entry import fixture,prepared,finish
from cfm_id import joint_natural_entry as flow
from cfm_id.joint_query_exchange import packet,check_packet


def example(n=3,share='1/3'):
    case,s=fixture();ev=s['family']['evidence'];claim=lambda v:dict(value=v,evidence=ev)
    nodes=['unit_'+str(i) for i in range(n)]
    zs=[{x:int(x==chosen) for x in nodes} for chosen in nodes]
    s['network']=claim(dict(nodes=nodes,edges=[list(x) for x in combinations(nodes,2)],complete=True,undirected=True))
    s['design']=claim(dict(kind='complete_randomization_binary_v1',m=1))
    s['study']['value']['outcome_kind']='binary'
    s['target']['value'].update(quantity='DIFFERENCE',weights={x:str(F(1,n)) for x in nodes},
        components=[dict(assignment={x:1 for x in nodes},probability=share)]+[dict(assignment=z,probability=str((1-F(share))/n)) for z in zs],
        reference_components=[dict(assignment=z,probability=str(F(1,n))) for z in zs])
    s['information']['value'].update(outcome_nodes=nodes,assignment_cells=zs)
    s['exact_means']=claim([dict(context=None,node=x,assignment=z,value=str(F(i+1,2*n))) for z in zs for i,x in enumerate(nodes)])
    s['conditions'].append(dict(code='complete_bounded_model',statement='Only the supplied population means and binary outcome bounds restrict this model.',status='ADOPTED',evidence=ev))
    return case,s


@pytest.mark.parametrize('n,share',[(2,'1/2'),(3,'1/3'),(4,'2/5')])
def test_generic_mixtures_replay_and_deliver_same_target(n,share):
    case,s=example(n,share);r=finish(case,s)
    c=r['joint_entry']['native_result']['certificate'];mean=F(n+1,4*n)
    assert (F(c['lower']),F(c['upper']))==(-F(share)*mean,F(share)*(1-mean))
    assert c['status']=='PARTIAL' and flow.replay(case,r['draft'],r)
    from cfm_id.entry_diagnostics import summarize
    assert summarize(r)['method']['label']=='完整安排政策求界'
    assert r['joint_entry']['reading']['target']==s['target']
    receipt=check_packet(case['case_id'],packet(case,r))
    assert receipt['query_count']==0 and receipt['mode']=='EXACT_BOUNDS'
    forged=deepcopy(r);forged['joint_entry']['problem']['target_offset']='1'
    assert not flow.replay(case,r['draft'],forged)


@pytest.mark.parametrize('status,expected',[('UNKNOWN','NEEDS_INPUT'),('UNDECIDED','NEEDS_INPUT'),('NOT_ADOPTED','UNSUPPORTED')])
def test_missing_or_refused_complete_model_never_sharp(status,expected):
    case,s=example();s['conditions'][-1]['status']=status
    r=prepared(case,s);assert r['joint_entry']['state']==expected and not r['backend_called']


@pytest.mark.parametrize('status', ['UNKNOWN','UNDECIDED','NOT_ADOPTED'])
def test_english_study_scope_keeps_the_same_proof_gate(status):
    case,s=example();s['conditions'][-1]['status']=status
    original=prepared(case,s)
    case['response_language']='en'
    result=prepared(case,s)
    for key in ('state','reason_code'):
        assert result['joint_entry'][key]==original['joint_entry'][key]
    assert not result['backend_called'] and not result.get('independent_replay')
    assert result['joint_entry']['message'].isascii()
    if status=='NOT_ADOPTED':
        assert not result['clarification_questions']
    else:
        question,=result['clarification_questions']
        assert question.isascii() and 'other rules' in question and 'unsure' in question


def test_extra_constraint_and_refused_consistency_are_not_removed():
    case,s=example();s['remaining']=[dict(code='order',statement='The all-enabled mean cannot be lower.',status='ADOPTED',evidence=s['family']['evidence'])]
    assert prepared(case,s)['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    s['remaining']=[];s['conditions'][0]['status']='NOT_ADOPTED'
    assert prepared(case,s)['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'


def test_zero_support_means_and_partial_values_do_not_become_known():
    case,s=example();s['exact_means']['value'].pop()
    assert prepared(case,s)['joint_entry']['reason_code']=='EXACT_MEAN_VALUES_MUST_MATCH_DECLARED_COVERAGE'
    case,s=example();z={x:1 for x in s['network']['value']['nodes']}
    s['information']['value']['assignment_cells'].append(z)
    s['exact_means']['value'] += [dict(context=None,node=x,assignment=z,value='1/2') for x in z]
    assert prepared(case,s)['joint_entry']['reason_code']=='EXACT_MEAN_CONDITION_HAS_ZERO_SUPPORT'


def test_common_policy_parts_cancel_without_changing_the_estimand():
    case,s=example();s['target']['value']['reference_components']=deepcopy(s['target']['value']['components'])
    r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert c['status']=='POINT' and c['lower']==c['upper']=='0' and flow.replay(case,r['draft'],r)


def test_nonuniform_object_weights_are_retained():
    case,s=example();s['target']['value']['weights']={'unit_0':'1/6','unit_1':'1/3','unit_2':'1/2'}
    r=finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert (c['lower'],c['upper'])==('-7/54','11/54') and flow.replay(case,r['draft'],r)


def test_preexisting_supported_point_formula_keeps_optional_closure():
    case,s=fixture();before=finish(case,s)
    s['conditions'].append(dict(code='complete_bounded_model',statement='Only these restrictions.',status='ADOPTED',evidence=s['family']['evidence']))
    after=finish(case,s)
    assert after['joint_entry']['native_result']['certificate']['identified_functional']==before['joint_entry']['native_result']['certificate']['identified_functional']
