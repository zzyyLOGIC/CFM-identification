"""Check source obligations across methods, not the wording of business examples."""
from copy import deepcopy

import pytest

from cfm_id import condition_decisions as decisions, joint_natural_entry as flow
from cfm_id import iv_natural_entry as iv_entry, network_existing_entry as policy_entry
from cfm_id import joint_query_exchange, source_condition_choices as choices
from demo.tests import policy_fixtures as policy, test_iv_natural_entry as iv
from demo.tests import test_joint_natural_entry as joint


def current(case, raw, fixture, planner, *, archived=False):
    report=flow.current_protocol(fixture.prepared(case,raw))
    e=report['joint_entry']
    if archived:
        del e[decisions.SCOPE_FLAG]
    if planner is iv_entry:
        e[choices.FLAG]=choices.VERSION
    return planner.plan(case,flow.base(report,case,e['reading'],e['audit']))


def decision(report, **updates):
    sheet=report['condition_review']
    vote={item['code']:'ADOPTED' for item in sheet['items']}
    return dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={**vote,**updates})


def condition(s, code):
    return next(r for r in s['conditions'] if r['code']==code)


def open_choices(report):
    return [row['code'] for row in report['condition_review']['items'] if row.get('requires_choice')]


def policy_records(observational=False, kind='continuous'):
    case,s=policy.fixture(observational)
    s['study']['value'].update(outcome='Score' if kind=='continuous' else 'Number of deliveries',outcome_kind=kind)
    s['target']['value']['weights']={'A':'1','B':'0'}
    s['outcome_bounds']=dict(value={'ranges':[dict(node='A',unit=None,lower=None if kind=='count' else '0',
        upper='100',range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]},
        evidence=s['study']['evidence'])
    condition(s,'finite_means').update(status='UNKNOWN',statement='',evidence=[])
    return case,s


@pytest.mark.parametrize('observational',[True,False])
@pytest.mark.parametrize('kind',['continuous','count'])
def test_only_positive_weight_outcomes_need_moments(observational,kind):
    case,s=policy_records(observational,kind)
    old=current(case,s,policy,policy_entry,archived=True)
    assert open_choices(old)==['finite_means']
    recorded=flow.complete(case,old,decision(old))
    assert flow.replay(case,recorded['draft'],recorded)
    r=current(case,s,policy,policy_entry)
    assert not open_choices(r) and not r['backend_called']
    basis=r['joint_entry']['derived_conditions'][0]
    assert basis['nodes']==['A']
    if kind=='count':
        assert basis['lower_basis']=='NONNEGATIVE_COUNT'
    out=flow.complete(case,r,decision(r))
    assert out['joint_entry']['state']=='POINT' and flow.replay(case,out['draft'],out)
    assert condition(out['joint_entry']['reading'],'finite_means')['status']=='UNKNOWN'
    queries=joint_query_exchange.operator(out)['queries']
    assert queries and all(q['unit']=='A' and len(q['assignment'])==2 for q in queries)
    assert joint_query_exchange.operator(recorded)['operator_spec']==joint_query_exchange.operator(out)['operator_spec']
    out['joint_entry']['derived_conditions'][0]['nodes'].append('B')
    assert not flow.replay(case,out['draft'],out)


@pytest.mark.parametrize('issue', ['other_node','sample','only_upper','only_lower','positive_weight','explicit_pending'])
def test_uncovered_means_still_need_a_decision(issue):
    case,s=policy_records()
    row=s['outcome_bounds']['value']['ranges'][0]
    if issue=='other_node':row['node']='B'
    if issue=='sample':row['range_basis']='SAMPLE_EXTREMA'
    if issue=='only_upper':row['lower']=None
    if issue=='only_lower':row['upper']=None
    if issue=='positive_weight':s['target']['value']['weights']={'A':'999/1000','B':'1/1000'}
    if issue=='explicit_pending':
        condition(s,'finite_means').update(status='UNDECIDED',evidence=s['study']['evidence'])
    r=current(case,s,policy,policy_entry)
    assert open_choices(r)==['finite_means'] and not r['backend_called']
    assert not r['joint_entry'].get('derived_conditions')
    stopped=flow.complete(case,r,decision(r,finite_means='DECLINED'))
    assert not stopped['backend_called'] and not stopped.get('proof')


@pytest.mark.parametrize('issue',['fixed_network','consistency','finite_means','randomization','extra'])
def test_scope_proof_cannot_replace_other_requirements(issue):
    case,s=policy_records()
    if issue=='extra':
        s['remaining'].append(dict(code='extra',status='ADOPTED',statement='Unmodelled condition',
                                    evidence=s['study']['evidence']))
    else:
        condition(s,issue).update(status='NOT_ADOPTED',evidence=s['study']['evidence'])
    r=current(case,s,policy,policy_entry)
    assert r['joint_entry']['state']=='UNSUPPORTED' and not r['backend_called']


def test_joint_bounds_blank_slot_does_not_become_a_second_premise():
    case,s=joint.fixture()
    reference=joint.finish(case,s)
    s['conditions'].append(dict(code='finite_first_moments',statement='',status='UNKNOWN',evidence=[]))
    old=current(case,s,joint,flow,archived=True)
    assert open_choices(old)==['finite_first_moments']
    report=current(case,s,joint,flow)
    assert 'finite_first_moments' in report['joint_entry']['unneeded_unknown_slots']
    assert not open_choices(report)
    out=flow.complete(case,report,decision(report))
    assert out['joint_entry']['state']=='PARTIAL' and flow.replay(case,out['draft'],out)
    assert out['proof']['certificate']==reference['proof']['certificate']
    s['bounds']['value']['by_node'].pop(next(iter(s['bounds']['value']['by_node'])))
    g=current(case,s,joint,flow)
    assert g['joint_entry']['state']=='NEEDS_INPUT' and not g['backend_called']


def test_joint_moment_refusal_and_cited_uncertainty_retained():
    case,s=joint.fixture()
    s['conditions'].append(dict(code='finite_first_moments',statement='Scope is unresolved',
                                status='UNKNOWN',evidence=s['family']['evidence']))
    assert open_choices(current(case,s,joint,flow))==['finite_first_moments']
    s['conditions'][-1]['status']='NOT_ADOPTED'
    assert current(case,s,joint,flow)['joint_entry']['state']=='UNSUPPORTED'


def iv_records(sample=False,target='ATE'):
    case,s=iv.fixture(target)
    case['response_language']='en'
    if sample:
        s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],complete=None,jointly_observed=True)
        if target=='LATE':
            s['conditions'].append(dict(code='positive_first_stage',status='ADOPTED',statement='Positive in population',
                                        evidence=s['study']['evidence']))
    condition(s,'monotonicity_direction').update(status='UNKNOWN',statement='',evidence=[])
    return case,s


@pytest.mark.parametrize('sample',[False,True])
def test_ate_requires_an_explicit_scope_before_using_the_general_iv_contract(sample):
    case,s=iv_records(sample)
    old=current(case,s,iv,iv_entry,archived=True)
    assert old['joint_entry']['state']=='NEEDS_INPUT'
    r=current(case,s,iv,iv_entry)
    assert not r['backend_called'] and not r['clarification_questions']
    assert open_choices(r)==['complete_model']
    field=next(x for x in r['condition_review']['items'] if x['code']=='complete_model')
    assert field['required_scope']['monotonicity_direction']=='NOT_IMPOSED'
    assert 'discourage' in field['explanation']
    for vote in ['UNSURE','DECLINED']:
        stopped=flow.complete(case,r,decision(r,complete_model=vote))
        assert not stopped['backend_called'] and not stopped.get('proof')
    out=flow.complete(case,r,decision(r))
    assert out['joint_entry']['state']==('SYMBOLIC_BOUNDS' if sample else 'PARTIAL')
    assert flow.replay(case,out['draft'],out)
    assert condition(out['joint_entry']['reading'],'monotonicity_direction')['status']=='UNKNOWN'
    assert out['joint_entry']['research_choice_receipt']['choices']['complete_model']==field
    direct=deepcopy(s)
    condition(direct,'monotonicity_direction').update(status='NOT_ADOPTED',statement='No direction imposed',
                                                       evidence=s['study']['evidence'])
    ref=current(case,direct,iv,iv_entry)
    assert not open_choices(ref)
    cert=out['proof']['certificate']
    other=flow.complete(case,ref,decision(ref))['proof']['certificate']
    if sample:
        assert cert['model']==other['model'] and cert['functional']==other['functional']
        assert len(cert['model']['types'])==16 and cert['monotonicity'] is False
    else:
        assert cert['answer']==other['answer'] and out['joint_entry']['problem']['monotonicity'] is False
    out['joint_entry']['research_choice_receipt']['choices'].clear()
    assert not flow.replay(case,out['draft'],out)


@pytest.mark.parametrize('sample',[False,True])
def test_late_never_borrows_the_population_scope(sample):
    case,s=iv_records(sample,'LATE')
    r=current(case,s,iv,iv_entry)
    assert open_choices(r)==['monotonicity_direction']
    condition(s,'monotonicity_direction').update(status='NOT_ADOPTED',evidence=s['study']['evidence'])
    assert current(case,s,iv,iv_entry)['joint_entry']['state']=='UNSUPPORTED'


@pytest.mark.parametrize('status',['CONTRADICTED','UNDECIDED','UNKNOWN'])
def test_cited_iv_decisions_are_never_silently_resolved(status):
    case,s=iv_records()
    condition(s,'monotonicity_direction').update(status=status,statement='Check direction',evidence=s['study']['evidence'])
    r=current(case,s,iv,iv_entry)
    assert r['joint_entry']['state']==('UNSUPPORTED' if status=='CONTRADICTED' else 'NEEDS_INPUT')
    assert not r['backend_called']


def test_extra_iv_restriction_keeps_its_gate():
    case,s=iv_records()
    s['remaining'].append(dict(code='extra',status='ADOPTED',statement='Outcome restriction',
                               evidence=s['study']['evidence']))
    assert current(case,s,iv,iv_entry)['joint_entry']['reason_code']=='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED'


def test_local_count_bounds_are_rechecked_per_outcome_group(tmp_path):
    from demo.tests import test_local_bundle_entry as local
    from cfm_id import local_bundle_entry
    case,draft,table,s=local.fixture(tmp_path)
    condition(s,'finite_means').update(status='UNKNOWN',statement='',evidence=[])
    def prepare():
        old=flow.current_protocol(local.planned(case,draft,s,table))
        e=old['joint_entry']
        return local_bundle_entry.plan(case,flow.base(old,case,e['reading'],e['audit']))
    population=s['targets'][0]['value']['population']
    s['outcome_bounds']=dict(value={'ranges':[dict(node=n,unit=None,lower=None,upper='12',
        range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS') for n in population]},
        evidence=s['study']['evidence'])
    partial=prepare()
    assert open_choices(partial)==['finite_means']
    assert [b['nodes'] for b in partial['joint_entry']['derived_conditions']]==[sorted(population)]
    row=next(x for x in partial['condition_review']['items'] if x['code']=='finite_means')
    assert row['required_scopes'][0]['nodes']==s['targets'][1]['value']['population']
    s['outcome_bounds']['value']['ranges']=[dict(node=None,unit=None,lower=None,upper='12',
        range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]
    all_units=prepare()
    assert not open_choices(all_units)
    result=flow.complete(case,all_units,decision(all_units))
    assert result['joint_entry']['state']=='BUNDLE_COMPLETE'
    assert flow.replay(case,draft,result)


def test_iv_ate_enters_one_review_after_independent_read_and_audit():
    from cfm_id_llm import iv_source_reading as reader
    from cfm_id_llm.compact_study import digest
    case,s=iv_records()
    condition(s,'complete_model').update(status='UNKNOWN',statement='',evidence=[])
    # The fixture explicitly defines both values for all three fields.
    study=s['study']['value']
    # Fresh IV labels are verbatim. Include those labels in the synthetic
    # source instead of relying on the older fixture's generic summary.
    case['sources'][0]['text']+='\n同一批试点居民：收到培训邀请、实际参加培训、半年后是否就业'
    s['study']['evidence']=[*s['study']['evidence'],dict(source_id='s#L2')]
    study['binary_coding_complete']={k:v=='1为是，0为否' for k,v in study['binary_coding'].items()}
    study['outcome_event_code']=1
    checked=reader.inspect_current(case,s)
    idx=next(i for i,row in enumerate(checked['conditions']) if row['code']=='consistency_and_binary_outcome')
    audit=dict(binding=reader.binding(case,checked), scientific_approval=False,
        iv_premises={'version':reader.PREMISE_CHECKS.version,
                     f'conditions.{idx}':'BINARY_OUTCOME_UNDER_ACTUAL_VALUES'},
        intervention_review=dict(version=reader.intervention_alignment.VERSION,
            requested='参加',recorded='参加',record_ref='s#L2',proposed='参加',
            relation='SAME_ACTION',link_ref=None),
        findings=[dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),
                       reason='Synthetic contract check',question=None)
                  for k,v in reader.fields(checked).items()])
    calls=[]
    def frozen(request,stage):
        calls.append(stage)
        return {'joint_source_read':s,'joint_source_audit':audit}[stage]
    r=iv_entry.prepare(case,dict(draft={},draft_sha256=digest({}),checks=[]),frozen)
    assert calls==['joint_source_read','joint_source_audit']
    assert not r['backend_called'] and open_choices(r)==['complete_model']
    other=deepcopy(r)
    field=next(z for z in other['condition_review']['items'] if z['code']=='complete_model')
    field['required_scope']['monotonicity_direction']='ADOPTED'
    with pytest.raises(ValueError,match='IV_REVIEW_CHANGED'):
        flow.complete(case,other,decision(other))
    out=flow.complete(case,r,decision(r))
    assert flow.replay(case,out['draft'],out) and out['joint_entry']['state']=='PARTIAL'
    assert out['joint_entry']['reading']==checked
    assert calls==['joint_source_read','joint_source_audit']
