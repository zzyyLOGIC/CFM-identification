"""Source decisions and record incompatibility, independent of example wording."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, local_bundle_entry as entry
from cfm_id.comparison_review import describe
from cfm_id.recorded_treatment import mismatch
from cfm_id_llm import local_bundle_reading as reader
from cfm_id_llm.compact_study import digest
from cfm_id_llm.local_target_event_audit import fixed_total
from cfm_id_llm import local_target_event_audit as events
from demo.tests.test_local_bundle_entry import fixture, approved
from demo.tests.test_information_scope_audit import source_audit


def quota(tmp_path, *, basis='PER_ARM_DRAW', count=2, multi=False, en=True):
    case, _, table, s = fixture(tmp_path)
    case['response_language']='en' if en else 'zh'
    law=next(x for x in case['sources'] if x['source_id']=='law')
    law['text']=f'Exactly {count} chosen uniformly in the draw.'
    s['design']=dict(value=dict(kind='complete_randomization_binary_v1',m=count),
                     evidence=[dict(source_id='law',quote=law['text'])])
    if not multi:
        s['targets']=s['targets'][:1]
    statement={'PER_ARM_DRAW':'Keep the same total in each case, redrawing the other places.',
               'SAME_OTHERS':'Only change this site and keep all other sites unchanged.',
               'UNRESOLVED':'Use the usual draw for the remainder.'}[basis]
    case['business_question']='Given at least one active partner, compare opening this site with leaving it closed. '+statement
    ev=[dict(source_id='question',quote=statement)]
    t=s['targets'][0]['value']
    t['remaining_assignment']={'PER_ARM_DRAW':'ORIGINAL_DESIGN_CONDITIONAL','SAME_OTHERS':'OTHER',
                               'UNRESOLVED':'UNKNOWN'}[basis]
    s['targets'][0]['evidence']=ev
    s=reader.inspect(case,s)
    a=source_audit(case,s)
    for i,item in enumerate(a['local_target_events']):
        item.update(remaining_basis='PER_ARM_DRAW' if i else basis,
                    remaining_evidence=deepcopy(item['evidence']))
    draft=dict(answers=[dict(question_part=t['question'],target={'remaining_assignment':'SAME_OTHERS'},
                             status='PARTIAL')])
    r=dict(draft=draft,draft_sha256=digest(draft),input_sha256=digest(case),network_manifest=table.manifest())
    return case, r, s, a


@pytest.mark.parametrize('total',[2,3])
@pytest.mark.parametrize('en',[True,False])
def test_ambiguous_draw_uses_actual_count_without_selecting_an_answer(tmp_path,total,en):
    c,r,s,a=quota(tmp_path,basis='UNRESOLVED',count=total,en=en)
    calls=[]
    def call(request,stage):
        calls.append(stage)
        if stage=='joint_source_read':return s
        if stage=='joint_source_audit':
            assert 'remaining_basis' in json.loads(request['user_prompt'])['output_schema']['properties']['local_target_events']['items']['required']
            return a
        assert stage=='joint_gap_review'
        body=json.loads(request['user_prompt'])
        assert set(body['gaps'])=={'targets.0'}
        return dict(binding=body['binding'],scientific_approval=False,
                    findings=[dict(field='targets.0',cause='MISSING_IN_SOURCE',evidence=[],
                                   reason='Does not specify the draw in each arm.',question='What should change?')])
    p=entry.prepare(c,r,call)
    e=p['joint_entry']
    assert e['state']=='NEEDS_INPUT' and not p.get('condition_review') and not p.get('proof')
    assert calls==['joint_source_read','joint_source_audit','joint_gap_review']
    item,=e['comparison_choices']
    assert item['remaining']==[total-1,total]
    assert all(str(n) in item['choices'][0] for n in [total,total-1])
    assert ('total' in item['choices'][0])==en


def test_explicit_source_overrides_draft_and_survives_replay(tmp_path):
    c,r,s,a=quota(tmp_path)
    checked=reader.check_audit_current(c,s,a)
    p=entry.plan(c,flow.base(r,c,s,checked))
    assert not p.get('clarification_questions')
    assert describe(c,p,0)['disagrees']
    q=entry.complete(c,p,approved(p))
    assert q['joint_entry']['state']=='BUNDLE_COMPLETE' and flow.replay(c,r['draft'],q)
    q['joint_entry']['parts'][0]['comparison']['remaining']=[0,0]
    assert not flow.replay(c,r['draft'],q)


def test_same_others_never_becomes_a_conditional_draw(tmp_path):
    c,r,s,a=quota(tmp_path,basis='SAME_OTHERS')
    p=entry.plan(c,flow.base(r,c,s,reader.check_audit_current(c,s,a)))
    assert p['joint_entry']['reason_code']=='SAME_OTHERS_OUTSIDE_QUOTA_METHOD'
    assert not p['clarification_questions'] and not p.get('condition_review')
    assert not p['backend_called'] and not p['estimation_handoff_allowed']


def test_independent_per_question_rules_and_reversed_direction(tmp_path):
    c,r,s,a=quota(tmp_path,basis='SAME_OTHERS',multi=True)
    p=entry.plan(c,flow.base(r,c,s,reader.check_audit_current(c,s,a)))
    first,second=p['joint_entry']['parts']
    assert first['state']=='UNSUPPORTED' and second['state']=='READY'
    assert second['comparison']['remaining']==[2,1] and not second['comparison']['disagrees']


def test_auditor_must_locate_the_instruction_and_reject_contradicted_targets(tmp_path):
    c,r,s,a=quota(tmp_path)
    item=a['local_target_events'][0]
    item.update(remaining_basis='SAME_OTHERS')
    checked=reader.check_audit_current(c,s,a)
    assert next(f for f in checked['findings'] if f['field']=='targets.0')['verdict']=='READING_ERROR'
    item['remaining_evidence'][0]['quote']='fabricated'
    with pytest.raises(ValueError):reader.check_audit_current(c,s,a)
    item.pop('remaining_evidence');item.pop('remaining_basis')
    with pytest.raises(ValueError,match='QUOTA_COMPARISON'):reader.check_audit_current(c,s,a)


def peer_comparison(tmp_path, basis, *, count=1, en=True, both=False, focal=None):
    c, r, s, _ = quota(tmp_path, basis=basis, count=count, en=en)
    instruction = {
        'PER_ARM_DRAW': 'For each case use the draw conditional on that situation.',
        'SAME_OTHERS': 'Keep the assignments outside the comparison fixed regardless of the total.',
        'UNRESOLVED': 'Use the usual lottery for the other sites.',
    }[basis]
    c['business_question'] = (('Open this site' if both else 'Close this site') +
        ' with at least one open partner versus close it with no open partners. ' + instruction)
    t = s['targets'][0]
    if focal is not None:
        c['business_question'] = f'For {focal} only. ' + c['business_question']
        t['value'].update(population=[focal],weights={focal:'1'})
    t['value'].update(first=dict(own=int(both),exposure=1), second=dict(own=0,exposure=0),
                      question=c['business_question'])
    t['evidence'] = [dict(source_id='question',quote=c['business_question'])]
    s = reader.inspect(c,s)
    r['input_sha256'] = digest(c)
    a = source_audit(c,s)
    a['local_target_events'][0].update(remaining_basis=basis,
        remaining_evidence=[dict(source_id='question',quote=instruction)])
    return c,r,s,a


@pytest.mark.parametrize('en,both,count', [(True,False,1),(False,False,2),(True,True,2)])
@pytest.mark.parametrize('auditor_asks', [True,False])
def test_unresolved_peer_quota_gets_one_reviewed_question(tmp_path,en,both,count,auditor_asks):
    # A one-neighbour site leaves room for both peer events at these quotas.
    c,r,s,a = peer_comparison(tmp_path,'UNRESOLVED',count=count,en=en,both=both,focal='西湾')
    if auditor_asks:
        next(f for f in a['findings'] if f['field']=='targets.0').update(
            verdict='NEEDS_CLARIFICATION',question='How are remaining places assigned?')
    stages=[]
    def call(request,stage):
        stages.append(stage)
        if stage=='joint_source_read':return s
        if stage=='joint_source_audit':
            schema=json.loads(request['user_prompt'])['output_schema']
            assert 'remaining_basis' in schema['properties']['local_target_events']['items']['required']
            return a
        assert stage in ('joint_gap_review','joint_audit_question_review')
        body=json.loads(request['user_prompt'])
        assert list(body['gaps'])==['targets.0']
        assert events.REMAINDER_RULE in request['system_prompt']
        assert len(body['gaps']['targets.0']['comparison_gap']['choices'])==2
        return dict(binding=body['binding'],scientific_approval=False,findings=[
            dict(field='targets.0',cause='MISSING_IN_SOURCE',question='Which rule should be used?',
                 reason='No unambiguous comparison rule.',evidence=[])])
    p=entry.prepare(c,r,call)
    assert len(stages)==3 and p['clarification_questions']==['Which rule should be used?']
    item,=p['joint_entry']['comparison_choices']
    assert item['peer_change'] and str(count) in item['choices'][0]
    assert ('partners' in item['question']) == en
    assert not p.get('condition_review') and not p['backend_called'] and not p.get('independent_replay')


@pytest.mark.parametrize('en,both,count', [(True,False,1),(False,False,2),(True,True,2)])
@pytest.mark.parametrize('auditor_asks', [True, False])
def test_zero_support_under_draw_precedes_choices_but_does_not_choose_target(
        tmp_path, en, both, count, auditor_asks):
    c,r,s,a = peer_comparison(tmp_path,'UNRESOLVED',count=count,en=en,both=both)
    if auditor_asks:
        next(f for f in a['findings'] if f['field']=='targets.0').update(
            verdict='NEEDS_CLARIFICATION',question='Which rule?')
    stages=[]
    def call(request,stage):
        stages.append(stage)
        return {'joint_source_read':s,'joint_source_audit':a}[stage]
    p=entry.prepare(c,r,call)
    e=p['joint_entry']
    assert stages==['joint_source_read','joint_source_audit']
    assert e['reason_code']=='HISTORICAL_EVENT_IMPOSSIBLE' and e['state']=='NEEDS_INPUT'
    assert e['support_check']['historical_only'] and e['support_check']['probability']=='0'
    assert e['reading']['targets'][0]['value']['remaining_assignment']=='UNKNOWN'
    assert len(p['clarification_questions'])==1 and not e.get('comparison_choices')
    assert not any(p.get(k) for k in ('condition_review','proof','backend_called','estimation_handoff_allowed'))


@pytest.mark.parametrize('en',[True,False])
def test_single_slot_zero_is_diagnosed_in_both_languages(tmp_path,en):
    c,r,s,a=quota(tmp_path,basis='UNRESOLVED',count=1,en=en)
    p=entry.prepare(c,r,lambda req,st: {'joint_source_read':s,'joint_source_audit':a}[st])
    assert p['joint_entry']['support_check']['arm']=='first'
    assert ('original draw' if en else '原来的抽签') in p['clarification_questions'][0]
    assert not p.get('proof') and not p['estimation_handoff_allowed']


def test_peer_rule_must_be_sourced_and_cannot_be_substituted(tmp_path):
    c,r,s,a=peer_comparison(tmp_path,'PER_ARM_DRAW',focal='谷口')
    checked=reader.check_audit_current(c,s,a)
    p=entry.plan(c,flow.base(r,c,s,checked))
    assert not p['clarification_questions'] and p['condition_review']
    assert reader.check_audit(c,s,checked)==checked
    item=a['local_target_events'][0]
    item['remaining_basis']='SAME_OTHERS'
    assert next(f for f in reader.check_audit_current(c,s,a)['findings']
                if f['field']=='targets.0')['verdict']=='READING_ERROR'
    del item['remaining_basis'],item['remaining_evidence']
    with pytest.raises(ValueError,match='QUOTA_COMPARISON'):reader.check_audit_current(c,s,a)
    a['local_target_event_version']=events.LEGACY_VERSION
    assert reader.check_audit(c,s,a)['local_target_event_version']==events.LEGACY_VERSION
    with pytest.raises(ValueError,match='LOCAL_TARGET_EVENT_AUDIT_REQUIRED'):
        reader.check_audit_current(c,s,a)


def test_peer_rule_does_not_remove_units_with_impossible_events(tmp_path):
    # One unit in this population is connected to every other unit.
    c,r,s,a=peer_comparison(tmp_path,'PER_ARM_DRAW')
    p=entry.plan(c,flow.base(r,c,s,reader.check_audit_current(c,s,a)))
    assert p['joint_entry']['reason_code']=='LOCAL_EVENT_IMPOSSIBLE'
    assert not p.get('condition_review') and not p['estimation_handoff_allowed']


def test_fixed_outside_assignments_do_not_default_to_the_lottery(tmp_path):
    c,r,s,a=peer_comparison(tmp_path,'SAME_OTHERS')
    p=entry.plan(c,flow.base(r,c,s,reader.check_audit_current(c,s,a)))
    assert p['joint_entry']['reason_code']=='SAME_OTHERS_OUTSIDE_QUOTA_METHOD'
    assert not p['backend_called'] and not p['clarification_questions']


@pytest.mark.parametrize('design,n',[
    (dict(kind='two_group_fixed_quota_binary_v1',treated_quotas=[3,4]),7),
    (dict(kind='multi_group_fixed_quota_binary_v2_5',treated_quotas=[0,5,1]),6),
    (dict(kind='rerandomized_balanced_binary_v1',base_design=dict(kind='unequal_probability_fixed_quota_binary_v1',m=14)),14),
    (dict(kind='cluster_bernoulli_binary_v2_4'),None),
    (dict(kind='two_stage_quota_mixture_binary_v2_7'),None),
    (None,None)])
def test_total_comes_from_design_only(design,n):
    assert fixed_total(design)==n


def different(tmp_path):
    c,d,t,s=fixture(tmp_path)
    c['response_language']='en'
    file=next(x for x in c['sources'] if x['source_id']=='info')
    file['text']='Assignments and outcomes are logged. We cannot tell who accepted.'
    info=s['information'][0]
    info['evidence']=[dict(source_id='info',quote=file['text'])]
    info['value'].update(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE',observation=dict(
        complete_assignment_recorded=True,complete_outcome_recording=True,
        outcomes_with_assignment=True,treatment_matches_definition=False))
    s=reader.inspect(c,s)
    a=source_audit(c,s)
    a['information_scopes'][0].update(statistic='RECORDS',nature='FINITE_SAMPLE',
                                      measurement='DIFFERENT_VARIABLE')
    return c,s,a


@pytest.mark.parametrize('scope_objection,design_objection',[(False,True),(True,True),(True,False)])
def test_documented_mismatch_stops_before_unrelated_design_reread(tmp_path,scope_objection,design_objection):
    c,s,a=different(tmp_path)
    if scope_objection:
        s['targets']=s['targets'][:1]
        a['binding']=reader.binding(c,s)
        a['findings']=[x for x in a['findings'] if x['field']!='targets.1']
        a['local_target_events']=a['local_target_events'][:1]
        next(f for f in a['findings'] if f['field']=='coverage').update(
            verdict='READING_ERROR',reason='Assignment and actual receipt are different.')
    f=next(f for f in a['findings'] if f['field']=='design')
    if design_objection:
        f.update(verdict='READING_ERROR',reason='Allocation was randomized but receipt was not.')
    stages=[]
    def call(request,stage):
        stages.append(stage)
        return {'joint_source_read':s,'joint_source_audit':a}[stage]
    p=entry.prepare(c,{},call)
    assert stages==['joint_source_read','joint_source_audit']
    assert p['joint_entry']['reason_code']=='RECORDED_TREATMENT_DIFFERS'
    assert not p.get('condition_review') and not p['clarification_questions']
    fields=p['joint_entry']['input_diagnostics'][0]['unverified_fields']
    assert ('coverage' in fields)==scope_objection
    assert ('design' in fields)==design_objection
    assert not p['independent_replay'] and not p['estimation_handoff_allowed']


@pytest.mark.parametrize('fault',['code_unknown','other_source','alternate_measurement','dispute','coverage'])
def test_mismatch_requires_independent_record_evidence(tmp_path,fault):
    c,s,a=different(tmp_path)
    if fault=='code_unknown':s['information'][0]['value']['observation']['treatment_matches_definition']=None
    if fault=='other_source':a['information_scopes'][0]['evidence']=s['targets'][0]['evidence']
    if fault=='alternate_measurement':s['information'].append(deepcopy(s['information'][0]))
    if fault in ('dispute','coverage'):
        field='coverage' if fault=='coverage' else 'information.0'
        next(f for f in a['findings'] if f['field']==field)['verdict']='READING_ERROR'
    assert mismatch(c,s,a) is None
