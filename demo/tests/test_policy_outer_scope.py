"""The original randomized plan and a complete mean LP have distinct scopes."""
from copy import deepcopy
from fractions import Fraction as F

import pytest

from cfm_id import joint_natural_entry as flow, network_existing_entry as entry
from cfm_id import network_mean_outer_entry as outer
from cfm_id.condition_comparison import ConditionComparison, _entries
from cfm_id.run_feedback import summarize as feedback
from cfm_id.entry_diagnostics import summarize
from cfm_id.joint_query_exchange import check_packet, packet
from cfm_id_llm.compact_study import digest
from demo.tests.test_randomized_policy_bounds import example
from demo.tests.test_responsive_policy_bounds import prepared as audited_policy


def source(status='UNKNOWN', n=3, share='1/3'):
    case, s = example(n, share)
    text = 'One unit is drawn uniformly. The links are fixed. All population means under that draw are supplied.'
    case['sources'][0]['text'] = s['family']['evidence'][0]['quote'] = text
    for c in s['conditions'][:-1]:
        c['statement'] = text
    declaration = s['conditions'][-1]
    declaration.update(status=status, statement='Study model scope: '+status)
    if status=='UNKNOWN':
        declaration['evidence'] = []
    return case, s


def prepare(case, s):
    # Use a synthetic current independent audit, then the actual public planner.
    r = audited_policy(case, s)
    e = r['joint_entry']
    return entry.plan(case, flow.base(flow.current_protocol(r), case, e['reading'], e['audit']))


def decide(case, r, **changes):
    sheet = r['condition_review']
    decisions = {item['code']:'ADOPTED' for item in sheet['items']}
    decisions.update(changes)
    return flow.complete(case, r, dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                                        decisions=decisions))


@pytest.mark.parametrize('status', ['UNKNOWN','UNDECIDED'])
@pytest.mark.parametrize('n,share', [(2,'1/2'), (3,'1/3'), (5,'3/5')])
def test_conservative_and_sharp_share_numbers_but_never_scope(status, n, share):
    case, s = source(status, n, share)
    r = prepare(case, s)
    assert not r['backend_called'] and not r.get('clarification_questions')
    codes = {i['code'] for i in r['condition_review']['items']}
    assert 'bound_scope' in codes and outer.POLICY_CODE not in codes
    result = decide(case, r)
    assert flow.replay(case, result['draft'], result)
    c = result['proof']['certificate']
    assert c['kind']==outer.KIND and c['status']=='PARTIAL'
    assert c['source_completeness']==s['conditions'][-1]
    assert c['sharp'] is c['sharp_for_original_model'] is c['model_completeness_adopted'] is False
    assert c['native_certificate']['sharp'] is True
    assert c['target']==result['joint_entry']['reading']['target']['value']
    assert outer.POLICY_CODE not in result['review_record']['decisions']
    mean = F(n+1, 4*n)
    assert (F(c['lower']),F(c['upper'])) == (-F(share)*mean, F(share)*(1-mean))
    p = packet(case,result)
    h = p['estimate_handoff']
    assert h['sharp'] is False and h['identified_functional']['operation']=='CERTIFIED_OUTER_INTERVAL'
    receipt = check_packet(case['case_id'],p)
    assert receipt['mode']=='REGISTER_CERTIFIED_FUNCTIONAL' and receipt['query_count']==0
    assert not receipt['estimator_executed']
    assert not _entries(dict(state='PARTIAL',independent_replay=True,direct_verification=result))
    assert '保守' in summarize(result)['method']['label']
    case2,s2 = source('ADOPTED', n, share)
    exact = decide(case2,prepare(case2,s2))
    proof = exact['proof']['certificate']
    assert proof['sharp'] and (proof['lower'], proof['upper'])==(c['lower'],c['upper'])
    assert 'bound_scope' not in exact['review_record']['decisions']
    assert packet(case2,exact)['estimate_handoff']['mode']=='EXACT_BOUNDS'


@pytest.mark.parametrize('scope, label', [('UNKNOWN','Verified outer bounds'),
                                          ('ADOPTED','Verified sharp bounds')])
def test_full_plan_scope_in_feedback_and_editable_conditions(scope, label):
    case, s = source(scope)
    result = decide(case, prepare(case, s))
    view = dict(state='PARTIAL', independent_replay=True, direct_verification=result)
    assert feedback(dict(result=view), language='en')['title'] == label
    assert not ConditionComparison().prepare(view, context=dict(problem=case))['available']
    result['independent_replay'] = view['independent_replay'] = False
    assert feedback(dict(result=view), language='en')['title'] != label


def test_nonuniform_weights_reversed_target_cancellation_and_single_plan():
    case, s = source()
    t = s['target']['value']
    t['weights'] = {'unit_0':'1/6','unit_1':'1/3','unit_2':'1/2'}
    t['components'], t['reference_components'] = t['reference_components'], t['components']
    c = decide(case,prepare(case,s))['proof']['certificate']
    assert (c['lower'],c['upper'])==('-11/54','7/54')
    t['components'] = deepcopy(t['reference_components'])
    c = decide(case,prepare(case,s))['proof']['certificate']
    assert c['status']=='POINT' and c['lower']==c['upper']=='0' and not c['sharp']
    t.update(quantity='MEAN',reference_components=None)
    c = decide(case,prepare(case,s))['proof']['certificate']
    assert (c['lower'],c['upper'])==('7/27','16/27')


@pytest.mark.parametrize('status', ['NOT_ADOPTED','CONTRADICTED'])
def test_rejection_or_conflict_is_not_pending(status):
    case, s = source(status)
    result = prepare(case,s)
    assert result['joint_entry']['state']=='UNSUPPORTED' and not result.get('proof')
    assert not result.get('condition_review') and not result['backend_called']


@pytest.mark.parametrize('status,state', [('ADOPTED','UNSUPPORTED'),('UNDECIDED','NEEDS_INPUT'),
    ('CONTRADICTED','UNSUPPORTED'),('UNKNOWN','NEEDS_INPUT')])
def test_unrepresented_condition_keeps_its_original_stop(status, state):
    case, s = source()
    s['remaining'] = [dict(code='order',statement='An additional order restriction applies.',
                           status=status,evidence=s['family']['evidence'])]
    r = prepare(case,s)
    assert r['joint_entry']['state']==state and not r['backend_called']
    assert not r.get('condition_review') and not r.get('proof')


def test_missing_scope_slot_and_incomplete_mean_table_do_not_turn_into_outer_results():
    case, s = source()
    s['conditions'].pop()
    assert prepare(case,s)['joint_entry']['state']=='NEEDS_INPUT'
    case, s = source()
    s['exact_means']['value'].pop()
    assert prepare(case,s)['joint_entry']['reason_code']=='EXACT_MEAN_VALUES_MUST_MATCH_DECLARED_COVERAGE'


@pytest.mark.parametrize('choice,state',[('UNSURE','REVIEW_REQUIRED'),('DECLINED','UNSUPPORTED')])
def test_no_implicit_approval_of_bound_scope(choice,state):
    case,s = source()
    r = decide(case,prepare(case,s),bound_scope=choice)
    assert r['joint_entry']['state']==state and not r['backend_called']
    assert not r.get('proof') and not r['independent_replay']


def test_current_audit_is_mandatory_before_outer_calculation():
    case,s = source()
    r = prepare(case,s)
    del r['joint_entry']['audit']['network_premises']
    with pytest.raises(ValueError,match='NETWORK_PREMISE_AUDIT_REQUIRED'):
        decide(case,r)


@pytest.mark.parametrize('field',['sharp','target','upper','scope','native','decision'])
def test_wrapping_again_or_rehashing_cannot_promote_to_exact(field):
    case,s = source()
    r = decide(case,prepare(case,s))
    e = r['joint_entry']
    c = e['native_result']['certificate']
    if field=='sharp':c['sharp']=True
    elif field=='target':c['target']['weights']['unit_0']='0'
    elif field=='upper':c['upper']='1'
    elif field=='scope':e['bound_scope']['sharp_for_original_model']=True
    elif field=='native':c['native_certificate']['upper']='1'
    else:r['review_record']['decisions'][outer.POLICY_CODE]='ADOPTED'
    del c['certificate_sha256']
    c['certificate_sha256']=digest(c)
    r['proof']['certificate']=deepcopy(c)
    assert not flow.replay(case,r['draft'],r)
    with pytest.raises(ValueError,match='JOINT_REPLAY_REQUIRED'):
        packet(case,r)
