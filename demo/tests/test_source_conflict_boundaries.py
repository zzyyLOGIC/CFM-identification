"""Shared source boundaries. Mutate old contract fixtures only, without inference calls."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, network_existing_entry as policy
from cfm_id_llm import (network_existing_reading as reader, policy_source_gaps,
                        target_data_scope as scope, source_revision)
from demo.tests.test_whole_assignment import inputs, plan
from demo.tests.test_target_data_scope import study

SAME = dict(population='SAME_GROUP', outcome='SAME', period='SAME', setting='SAME')


def source(**dimensions):
    """Use the existing allocation test. Bind each side to its actual source."""
    case, raw = inputs()
    raw['target']['evidence'] = [dict(source_id='question#L1')]
    raw['information']['evidence'] = [dict(source_id='s#L1')]
    old = plan(case, raw)['joint_entry']['audit']
    axes = dict(SAME, **dimensions)
    raw['information']['value']['same_scope'] = axes
    s = reader.inspect_current(case, raw)
    old.update(binding=reader.binding(case, s), target_data_scope_version=scope.VERSION,
               target_data_scope=dict(axes, target_evidence=raw['target']['evidence'],
                                      data_evidence=raw['information']['evidence']))
    return case, raw, s, old


def finding(audit, field):
    return next(f for f in audit['findings'] if f['field']==field)


def prepare(case, raw, audit):
    stages = []
    def call(req, stage):
        stages.append(stage)
        return deepcopy({'joint_source_read':raw, 'joint_source_audit':audit}[stage])
    result = policy.prepare(case, dict(draft={}, checks=[]), call)
    assert stages == ['joint_source_read','joint_source_audit']
    return result


@pytest.mark.parametrize('axes,matched', [
    ({},True), ({'population':'EXPLICIT_REFERENCE'},True),
    ({'period':'UNKNOWN'},None), ({'outcome':'UNKNOWN','setting':'SAME'},None),
    ({'setting':'DIFFERENT'},False), ({'setting':'DIFFERENT','outcome':'CONFLICT'},None)])
def test_policy_scope_is_bound_and_replayable(axes,matched):
    case, raw, s, a = source(**axes)
    info = s['information']['value']
    assert info['same_scope'] is matched
    assert info['scope_dimensions']==dict(SAME,**axes)
    assert reader.inspect(case,s)==s
    request=json.loads(reader.request(case)['user_prompt'])
    props=request['output_schema']['$defs']['Information']['properties']
    assert 'scope_dimensions' not in props and props['same_scope']['$ref']=='#/$defs/Dimensions'
    body=json.loads(reader.audit_request(case,s)['user_prompt'])
    assert 'target_data_scope' in body['output_schema']['required']
    assert 'operator_definition' in body['fields']['target_scope_crosscheck']
    checked=reader.check_audit_current(case,s,a)
    assert reader.check_audit(case,s,checked)==checked
    assert not checked['scientific_approval']
    s['information']['value']['same_scope']=not matched
    with pytest.raises(ValueError,match='POLICY_SCOPE_PROJECTION_CHANGED'):
        reader.inspect(case,s)


def test_same_boolean_different_unknowns_not_equivalent():
    case, raw, s, a=source(period='UNKNOWN')
    a['target_data_scope'].update(period='SAME',outcome='UNKNOWN')
    assert scope.decision(a['target_data_scope']) is None
    checked=reader.check_audit_current(case,s,a)
    assert finding(checked,'information')['verdict']=='READING_ERROR'
    assert s['information']['value']['same_scope'] is None
    assert not scope.disjoint_source(s,checked,raw)


def test_legacy_replay_cannot_excuse_missing_new_scope_or_changed_axes():
    case, raw, s, a=source()
    changed=deepcopy(s)
    changed['information']['value']['scope_dimensions']['population']='EXPLICIT_REFERENCE'
    with pytest.raises(ValueError,match='STALE'):
        reader.check_audit(case,changed,a)
    del a['target_data_scope'],a['target_data_scope_version']
    for check in reader.check_audit,reader.check_audit_current:
        with pytest.raises(ValueError,match='TARGET_DATA_SCOPE_AUDIT_REQUIRED'):
            check(case,s,a)
    old_case,old=inputs()
    legacy=plan(old_case,old)['joint_entry']
    assert not scope.fields(legacy['reading'])
    assert reader.check_audit(old_case,legacy['reading'],legacy['audit'])==legacy['audit']


def test_scope_can_only_veto_with_two_independent_cited_sides():
    case,raw,s,a=source(population='DIFFERENT')
    finding(a,'information').update(verdict='READING_ERROR',reason='Data values in dispute.')
    result=prepare(case,raw,a)
    e=result['joint_entry']
    assert e['state']=='UNSUPPORTED' and e['reason_code']=='TARGET_DATA_SCOPE_MISMATCH'
    assert e['scope_exclusion']['axes']==['population']
    assert e['unresolved_source_findings'][0]['field']=='information'
    assert not result['clarification_questions'] and not result.get('condition_review')
    assert not result['backend_called'] and not result['estimation_handoff_allowed']
    assert not result.get('proof')


@pytest.mark.parametrize('fault',['unknown','conflict','different_axis','missing_citation',
                                  'bad_target','unresolved_condition','unverified_source','no_refs'])
def test_scope_veto_never_replaces_disputed_or_unrelated_evidence(fault):
    case,raw,s,a=source(population='DIFFERENT')
    a=reader.check_audit_current(case,s,a)
    finding(a,'information').update(verdict='READING_ERROR')
    assert scope.disjoint_source(s,a,raw)
    if fault=='unknown': a['target_data_scope']['population']='UNKNOWN'
    if fault=='conflict': a['target_data_scope']['period']='CONFLICT'
    if fault=='different_axis': a['target_data_scope'].update(population='UNKNOWN',outcome='DIFFERENT')
    if fault=='missing_citation': finding(a,'information')['evidence']=[]
    if fault=='bad_target': finding(a,'target')['verdict']='NEEDS_CLARIFICATION'
    if fault=='unresolved_condition': finding(a,'conditions.0')['verdict']='READING_ERROR'
    if fault=='unverified_source': s['information']['value']['same_scope']=None
    if fault=='no_refs': a['target_data_scope']['target_evidence']=a['target_data_scope']['data_evidence']
    assert not scope.disjoint_source(s,a,raw)


def test_joint_graph_uses_same_disjoint_scope_veto_without_solving():
    case,s,a=study()
    s['dag_information']['value']['matches_target']=False
    a['target_data_scope']['population']='DIFFERENT'
    a['binding']=flow.reader.binding(case,s)
    finding(a,'dag_information')['verdict']='READING_ERROR'
    def call(req,stage):
        return {'joint_source_read':s,'joint_source_audit':a}[stage]
    result=flow.prepare(case,dict(draft={},checks=[]),call)
    assert result['joint_entry']['reason_code']=='TARGET_DATA_SCOPE_MISMATCH'
    assert not result['backend_called'] and not result['estimation_handoff_allowed']


def test_missing_shares_are_separate_from_fixed_and_bounded_plans():
    case, raw, s, audit=source(period='UNKNOWN')
    t=s['target']['value']
    assert not policy_source_gaps.missing_shares(t)
    t['components'].append(t['reference_components'][0])
    t['draw_rule']=dict(value='PRESPECIFIED_RANDOM',evidence=s['target']['evidence'])
    assert policy_source_gaps.missing_shares(t)==['components']
    gaps=policy_source_gaps.with_plan_gaps(s,dict(information={}))
    assert set(gaps)=={'information','target'}
    t['components'][0]['probability_bounds']=['1/4','3/4']
    assert not policy_source_gaps.missing_shares(t)
    t['components'][0]['probability_bounds']=None
    t['draw_rule']['value']='RESPONSIVE'
    assert not policy_source_gaps.missing_shares(t)


def event_dispute():
    case,raw,s,a=source(outcome='UNKNOWN')
    s['reported_event']=dict(value='binary',evidence=s['information']['evidence'])
    a['binding']=reader.binding(case,s)
    a['findings'].append(dict(field='reported_event',verdict='READING_ERROR',reason='Event unclear.',
                         evidence=s['information']['evidence']+s['target']['evidence'],question=None))
    finding(a,'information').update(verdict='READING_ERROR',evidence=a['findings'][-1]['evidence'])
    return case,s,a


@pytest.mark.parametrize('fault',['different_claim','target','condition','no_origin','other_restriction'])
def test_disputed_event_triage_is_not_a_generic_reader_retry(fault):
    case,s,a=event_dispute()
    assert set(policy_source_gaps.disputed_event(s,a))=={'reported_event','information'}
    if fault=='different_claim':s['information']['value']['same_scope']=True
    if fault=='target':finding(a,'target')['verdict']='READING_ERROR'
    if fault=='condition':finding(a,'conditions.0')['verdict']='READING_ERROR'
    if fault=='no_origin':finding(a,'reported_event')['evidence']=s['target']['evidence']
    if fault=='other_restriction':s['remaining']=[{'status':'UNKNOWN'}]
    assert not policy_source_gaps.disputed_event(s,a)


@pytest.mark.parametrize('mode',['missing','changed','omitted','stale','approved'])
def test_disputed_event_review_cannot_authorize_solver(mode):
    case,s,a=event_dispute()
    gaps=policy_source_gaps.disputed_event(s,a)
    log=[]
    def check(req,stage):
        log.append(stage)
        body=json.loads(req['user_prompt'])
        return dict(binding='stale' if mode=='stale' else body['binding'],scientific_approval=mode=='approved',
            findings=[dict(field=k,cause='READING_OMISSION' if mode=='omitted' else 'MISSING_IN_SOURCE',
                reason='Contract fixture.',question=None if mode=='omitted' else 'Is this the recorded event?',
                evidence=s['information']['evidence']+s['target']['evidence']) for k in gaps if not(mode=='changed' and k=='information')])
    result=flow.review_disputed_event(case,dict(draft={},checks=[]),s,a,gaps,check,None,[])
    assert log==['joint_audit_question_review']
    if mode=='omitted':
        assert result is None  # continue existing bounded repair
        return
    assert result['joint_entry']['state']==('NEEDS_INPUT' if mode=='missing' else 'READING_RECHECK_REQUIRED')
    assert not result.get('condition_review') and not result.get('proof')
    assert not result['backend_called'] and not result['estimation_handoff_allowed']
    if mode=='missing':
        assert len(result['clarification_questions'])==1
        assert source_revision.continuation(case,case,result) is None
