"""Population values, scientific scope and the user decision are separate gates."""
from copy import deepcopy
from fractions import Fraction as F
import pytest

from cfm_id import joint_natural_entry as flow, network_mean_outer_entry as outer
from cfm_id.joint_query_exchange import check_packet, packet
from demo.tests.test_observational_policy_bounds import bounded, bounded_count
from demo.tests.test_policy_outer_scope import prepare, decide, audited_policy


def source(status='UNKNOWN', *, count=False):
    case,s=bounded_count() if count else bounded()
    closure=next(c for c in s['conditions'] if c['code']==outer.POLICY_CODE)
    closure.update(status=status,statement='Restriction inventory: '+status)
    if status=='UNKNOWN':
        closure['evidence']=[]
    data=[]
    for row in s['information']['value']['assignment_masses']:
        z=row['assignment']
        for n in ('A','B'):
            value=({'A':'45','B':'9'}[n] if count else str(F(1+2*z['B']+z['A']+(n=='B'),6)))
            data.append(dict(node=n,assignment=deepcopy(z),context=None,value=value))
    s['exact_means']=dict(value=data,evidence=s['family']['evidence'])
    return case,s


@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED','ADOPTED'])
@pytest.mark.parametrize('reverse',[False,True])
@pytest.mark.parametrize('w',['0','1/4','2/3'])
def test_bind_by_identity_and_preserve_scope(status,reverse,w):
    case,s=source(status)
    t=s['target']['value']
    t['weights']={'A':w,'B':str(1-F(w))}
    if reverse:
        t['components'],t['reference_components']=t['reference_components'],t['components']
        s['exact_means']['value'].reverse()
        s['information']['value']['assignment_masses'].reverse()
    r=prepare(case,s)
    assert not r.get('clarification_questions') and not r['backend_called']
    items={v['code'] for v in r['condition_review']['items']}
    enclosing=status!='ADOPTED'
    assert 'exact_means' in items and ('bound_scope' in items)==enclosing
    assert (outer.POLICY_CODE in items)!=enclosing
    answer=decide(case,r)
    assert flow.replay(case,answer['draft'],answer)
    c=answer['proof']['certificate']
    center=F(-1 if reverse else 1,8)
    assert (F(c['lower']),F(c['upper']))==(center-F(3,4),center+F(3,4))
    assert c['sharp'] is not enclosing
    receipt=check_packet(case['case_id'],packet(case,answer))
    assert not receipt['estimator_executed'] and receipt['query_count']==0
    if enclosing:
        assert c['source_completeness']['status']==status and not c['model_completeness_adopted']
        assert receipt['mode']=='REGISTER_CERTIFIED_FUNCTIONAL'
    else:
        assert receipt['mode']=='EXACT_BOUNDS'


def test_numeric_table_does_not_consume_symbolic_slots_or_bypass_review():
    case,s=source()
    units=[f'unit-{i}' for i in range(7)]
    lo,hi=({u:z for u in units} for z in (0,1))
    s['network']['value'].update(nodes=units,edges=[list(pair) for pair in zip(units,units[1:])])
    law=[dict(assignment=plan,probability='1/2') for plan in (hi,lo)]
    s['information']['value'].update(outcome_nodes=units[::-1],assignment_masses=law)
    target=s['target']['value']
    target.update(weights={u:'1/7' for u in units})
    target['components'][0]['assignment']=hi
    target['reference_components'][0]['assignment']=lo
    s['exact_means']['value']=[
        dict(node=u,assignment=plan,context=None,value=value)
        for u in units[::-1] for plan,value in ((lo,'1/4'),(hi,'3/4'))]
    report=prepare(case,s)
    assert report['condition_review']['decision_format']=='condition-decisions/1'
    assert not report.get('review_record') and not report.get('proof') and not report['backend_called']
    assert len(report['joint_entry']['projection']['parameter_values'])==14
    # Each plan reveals half the population. The unobserved half contributes
    # between -1/2 and 1/2 to the contrast, independent of row order.
    answer=decide(case,report)
    c=answer['proof']['certificate']
    assert (F(c['lower']),F(c['upper']))==(F(-1,4),F(3,4))
    assert not c['sharp'] and not c['model_completeness_adopted']
    assert flow.replay(case,answer['draft'],answer)
    s['exact_means']['value'].pop()
    missing=prepare(case,s)
    assert missing['joint_entry']['state']=='NEEDS_INPUT' and not missing.get('proof')
    assert missing['joint_entry']['reason_code']=='OBSERVED_MEAN_VALUES_REQUIRED'
    assert len(missing['clarification_questions'])==1
    assert 'unit-0' in missing['clarification_questions'][0]
    assert 'unit-1' not in missing['clarification_questions'][0]


def test_nonbinary_mean_uses_original_units_and_declared_bounds():
    case,s=source(count=True)
    r=prepare(case,s)
    done=decide(case,r)
    c=done['proof']['certificate']
    assert F(c['lower'])==F(27,4) and F(c['upper'])==F(27,4)+45
    assert not c['sharp'] and flow.replay(case,done['draft'],done)


def test_new_limits_from_a_reply_require_a_separate_decision():
    case,s=source(count=True)
    s.pop('outcome_bounds')
    case['sources'].pop()
    case['sources'].append(dict(source_id='user_reply_1',kind='OTHER',
        text='下周所有排班下，A 每班 0 至 100 标准件，B 每班 0 至 20 标准件。'))
    field='researcher_supplied_outcome_bounds'
    s[field]=[dict(node=n,lower='0',upper=hi,unit='标准件/班',assignment_scope='ALL_ASSIGNMENTS',
                   period='下周',reply_source_id='user_reply_1') for n,hi in [('A','100'),('B','20')]]
    r=audited_policy(case,s,current=True)
    assert [i['code'] for i in r['condition_review']['items'] if i.get('requires_choice')]==[field]
    for decision in ('UNSURE','DECLINED'):
        pending=decide(case,r,**{field:decision})
        assert not pending.get('proof') and not pending['backend_called']
    done=decide(case,r)
    assert flow.replay(case,done['draft'],done) and not done['proof']['certificate']['sharp']
    # A reply is valid only for the bounds method, never as a point-domain shortcut.
    from cfm_id.network_policy_population import validate
    with pytest.raises(ValueError,match='POINT_RESEARCHER_RANGE_REQUIRES_SOURCE_DOMAIN_READING'):
        validate(s)
    s[field][0]['upper']='40'
    invalid=audited_policy(case,s,current=True)
    assert invalid['joint_entry']['reason_code']=='OBSERVED_MEAN_OUTSIDE_DECLARED_DOMAIN'
    assert not invalid.get('condition_review') and not invalid.get('proof')


def test_common_plan_cancels_before_a_parameter_is_requested():
    case,s=source()
    t=s['target']['value']
    for name in ('components','reference_components'):
        t[name][0]['probability']='2/3'
        t[name].append(dict(assignment={'A':0,'B':1},probability='1/3'))
    s['exact_means']['value']=[r for r in s['exact_means']['value'] if r['assignment']['A']==r['assignment']['B']]
    r=prepare(case,s)
    assert len(r['joint_entry']['projection']['parameter_values'])==4
    c=decide(case,r)['proof']['certificate']
    assert (F(c['lower']),F(c['upper']))==(-F(5,12),F(7,12))


@pytest.mark.parametrize('status',['NOT_ADOPTED','CONTRADICTED'])
def test_refused_or_disputed_completeness_is_not_unknown(status):
    case,s=source(status)
    r=prepare(case,s)
    assert r['joint_entry']['state']=='UNSUPPORTED'
    assert not r.get('condition_review') and not r.get('proof')


def test_missing_parameter_is_not_zero_and_no_sample_substitution():
    case,s=source()
    s['exact_means']['value'].pop()
    r=prepare(case,s)
    assert r['joint_entry']['state']=='NEEDS_INPUT' and not r.get('proof')
    s['information']['value']['availability']='FINITE_SAMPLE'
    with pytest.raises(ValueError):
        prepare(case,s)


@pytest.mark.parametrize('field',['bound_scope','consistency','information','exact_means'])
def test_declining_a_review_item_never_delivers(field):
    case,s=source()
    r=decide(case,prepare(case,s),**{field:'DECLINED'})
    assert not r.get('proof') and not r['independent_replay'] and not r['backend_called']


def test_replay_protects_weaker_claim_and_data_mapping():
    case,s=source()
    result=decide(case,prepare(case,s))
    for path,key,new in [
        (('joint_entry','bound_scope'),'model_completeness_adopted',True),
        (('joint_entry','projection','parameter_values'),'m_1','0'),
        (('joint_entry','native_result','certificate'),'sharp',True),
        (('review_record','decisions'),outer.POLICY_CODE,'ADOPTED'),
        (('joint_entry',),outer.OBSERVED_FLAG,'unknown')]:
        other=deepcopy(result)
        node=other
        for part in path:
            node=node[part]
        node[key]=new
        assert not flow.replay(case,other['draft'],other)


def test_archived_symbolic_reading_replays_without_new_input_fields():
    case,s=source('ADOPTED')
    old=audited_policy(case,s)
    assert outer.OBSERVED_FLAG not in old['joint_entry']
    result=decide(case,old)
    assert result['joint_entry']['state']=='SYMBOLIC_BOUNDS'
    assert flow.replay(case,result['draft'],result)


def test_unrepresented_adopted_restriction_still_stops():
    case,s=source()
    s['remaining']=[dict(code='additional_equality',statement='Equal means under both policies',
                         status='ADOPTED',evidence=s['family']['evidence'])]
    r=prepare(case,s)
    assert not r.get('condition_review') and not r.get('proof')
    assert r['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
