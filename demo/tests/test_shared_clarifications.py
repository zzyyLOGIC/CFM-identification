"""One field at a time, through the same source audit used by the web engine."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry, local_bundle_entry, project
from cfm_id_llm import network_source_route, network_clarification, source_revision
from demo.tests.test_network_clarification import scenario, audit, approved, Restart


QUESTIONS = {'information': 'Which results did you record?', 'design': 'How was the draw run?'}


def gap_review(body, reverse=False):
    fields = list(body['gaps'])
    if reverse:
        fields.reverse()
    return dict(binding=body['binding'], scientific_approval=False, findings=[
        dict(field=k, cause='MISSING_IN_SOURCE', evidence=[], reason='Unknown from the sources',
             question=QUESTIONS[k]) for k in fields])


def initial(tmp_path, monkeypatch, reverse=False, prob='2/5'):
    case, old, now, table, _, raw = scenario(tmp_path, monkeypatch, ('design','information'), prob)
    monkeypatch.delenv(network_clarification.TRIAL_ENV)
    def provider(request, stage):
        if stage=='joint_source_read':
            return deepcopy(old['joint_entry']['reading'])
        if stage=='joint_source_audit':
            return deepcopy(old['joint_entry']['audit'])
        assert stage=='joint_audit_question_review'
        return gap_review(json.loads(request['user_prompt']),reverse)
    base={k:old[k] for k in ('draft','draft_sha256','version','network_manifest','reader_selection')}
    report=local_bundle_entry.prepare(case, base, provider)
    assert report['joint_entry']['state']=='NEEDS_INPUT'
    assert set(report['clarification_questions'])==set(QUESTIONS.values())
    return case, report, now['sources'][-2:], table, raw


def answer(case, report, rows, table, template, field, calls, fault=None):
    reply=next(row for row in rows if row['source_id']=='user_reply_'+field)
    now=dict(case,sources=[*case['sources'],reply])
    ctx=network_source_route.continuation(now,case,report,guarded_updates=True)
    assert ctx and 'local_update_seed' in ctx
    seed=ctx['local_update_seed']
    scope=deepcopy(template['scope'])
    scope['binding']=network_source_route.binding(now)
    scope['target_changed_by_reply']['evidence']=[dict(source_id=reply['source_id'],quote=reply['text'])]
    if field=='information':
        scope['assignment']=deepcopy(ctx['source_scope']['assignment'])
    raw=dict(binding=seed['binding'],disposition='FILL_GAPS_ONLY',scope=scope,
             record_timing='RECORDED' if field=='information' else 'NOT_UPDATED',
             design=None,information=None)
    raw[field]=deepcopy(template[field])
    def provider(request,stage):
        calls.append(stage)
        if stage in ('joint_source_read','network_source_route','direct_draft'):
            raise Restart()
        body=json.loads(request['user_prompt'])
        if stage=='joint_network_update_read':
            if len(ctx['questions'])>1:
                assert body['questions_by_field']==QUESTIONS
            if fault=='target':
                raw['scope']['target_changed_by_reply']['value']=True
            if fault=='unrelated':
                raw['disposition']='FULL_READ_REQUIRED'
            if fault=='no_evidence':
                raw['scope']['target_changed_by_reply']['evidence']=[]
            if fault=='silent_lottery':
                raw['scope']['assignment']=template['scope']['assignment']
            return raw
        if stage in ('joint_audit_question_review','joint_gap_review'):
            g=gap_review(body)
            if fault=='second_design':
                g['binding']='changed'
            return g
        assert stage=='joint_network_update_audit'
        assert body['updated_fields']==[field]
        s=body['fields']['coverage']['candidate']
        a=audit(now,s)
        a['reply_check']=dict(reviewed_reply_ids=ctx['reply_source_ids'],only_missing_design_or_records=True,
            same_questions_population_weights_and_network=True, no_premise_or_restriction_changed=True,
            record_timing=raw['record_timing'],reason='Full study verified against the sources.')
        if 'remaining_gaps' in body:
            g=gap_review(body['remaining_gaps'])
            if fault=='gap_field':
                g['findings'][0]['field']='design'
            if fault=='gap_missing':
                return a
            if fault=='omission':
                g['findings'][0].update(cause='READING_OMISSION',question=None,evidence=scope['target_changed_by_reply']['evidence'])
            a['remaining_gap_review']=g
        if fault=='new_rule':
            a['reply_check']['no_premise_or_restriction_changed']=False
        if fault=='changed_scope':
            a['reply_check']['same_questions_population_weights_and_network']=False
        return a
    result=project.direct_then_verify(now,provider,network=table,population_ate=True,
                                      network_flow='source_parallel',clarification_handoff=ctx)
    return now,result


@pytest.mark.parametrize('first,second', [('design','information'),('information','design')])
@pytest.mark.parametrize('reverse,prob', [(True,'2/5'),(False,'1/4')])
def test_two_replies_in_either_order_do_not_rebuild_the_draft(tmp_path,monkeypatch,first,second,reverse,prob):
    case,old,*other=initial(tmp_path,monkeypatch,reverse,prob)
    before=deepcopy(old)
    stage=[]
    midway,pending=answer(case,old,*other,first,stage)
    assert old==before
    expected=['joint_network_update_read','joint_network_update_audit']
    assert stage==expected+(['joint_audit_question_review'] if second=='design' else [])
    assert pending['clarification_questions']==[QUESTIONS[second]]
    assert not any(pending.get(k) for k in ('condition_review','proof','scientific_approval','estimation_handoff_allowed'))
    assert pending['network_update']['pending_fields']==[second]
    source_revision.validate(midway,pending)
    network_clarification.validate(midway,pending)
    stage.clear()
    now,ready=answer(midway,pending,*other,second,stage)
    assert stage==expected
    assert ready['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not any(ready.get(k) for k in ('proof','review_record','scientific_approval','estimation_handoff_allowed'))
    s=ready['joint_entry']['reading']
    assert {prob}==set(s['design']['value']['propensities'].values())
    assert s['information'][0]['value']['availability']=='FINITE_SAMPLE'
    for k in ('targets','exposure','network','conditions','remaining'):
        assert s[k]==before['joint_entry']['reading'][k]
    assert ready['draft']==before['draft']
    completed=joint_natural_entry.complete(now,ready,approved(ready))
    assert joint_natural_entry.replay(now,ready['draft'],completed)
    changed=deepcopy(now)
    changed['sources'][-2]['text']+=' Use only the two busiest branches.'
    assert not joint_natural_entry.replay(changed,ready['draft'],completed)


@pytest.mark.parametrize('fault', ['target','unrelated','no_evidence','silent_lottery',
                                   'gap_field','gap_missing','omission','new_rule','changed_scope','second_design'])
def test_partial_reply_cannot_skip_full_audit_or_supply_other_facts(tmp_path,monkeypatch,fault):
    inputs=initial(tmp_path,monkeypatch)
    first='information' if fault in ('silent_lottery','second_design') else 'design'
    calls=[]
    with pytest.raises(Restart):
        answer(*inputs,first,calls,fault)
    assert {'joint_source_read','network_source_route'} & set(calls)


@pytest.mark.parametrize('kind', ['policy','means'])
def test_web_clarification_carries_intent_only_and_requires_new_reading(tmp_path,monkeypatch,kind):
    from demo.backend.engine import Engine, Run
    from demo.tests import test_network_existing_entry as policies, test_joint_natural_entry as means
    from demo.tests.test_source_revision_boundaries import mixture

    if kind=='policy':
        case,reading=mixture('UNRESOLVED')
        report=policies.prepared(case,reading)
        target='target'
        text='A lottery determines which schedule is used.'
    else:
        case,reading=means.fixture()
        reading['design']=None
        report=means.prepared(case,reading)
        target='network_target'
        text='Each store has a separate 40% chance.'
    assert report['joint_entry']['state']=='NEEDS_INPUT'
    old=deepcopy(report)
    engine=Engine(tmp_path)
    run=Run(owner='test',reading_mode='direct_verify',case=case,result=report)
    seen=[]
    monkeypatch.setattr(engine,'_direct_verify',lambda r,draft:seen.append((r.clarification_handoff,draft)))
    engine._clarify(run,text)
    [(handoff,draft)]=seen
    assert report==old and draft is None and run.result is None
    assert handoff and handoff['target']==report['joint_entry']['reading'][target]['value']
    assert handoff['scientific_approval'] is False
    assert not set(handoff).intersection({'proof','review_record','draft','coding_seed','local_update_seed'})
    assert run.case['sources'][-1]['text']==text
    assert handoff['reply_source_ids']==[run.case['sources'][-1]['source_id']]
    args=dict(network=None,enabled=True)
    assert source_revision.resume(run.case,handoff,None,**args)==(handoff,None)
    # Legacy route import must delegate to the same boundary.
    assert network_source_route.continuation(run.case,case,report)==handoff
    for bad in (dict(handoff,scientific_approval=True),dict(handoff,proof={'method':'old'}),
                dict(handoff,reply_source_ids=['something_else'])):
        assert source_revision.resume(run.case,bad,None,**args)==(None,None)
    changed=deepcopy(run.case)
    changed['sources'][0]['text']+=' Use only open sites.'
    assert source_revision.resume(changed,handoff,None,**args)==(None,None)
    assert source_revision.continuation(changed,case,report) is None
    bad=deepcopy(report)
    bad['joint_entry']['operation']='DAG_JOINT_ID'
    assert source_revision.continuation(run.case,case,bad) is None
    bad=deepcopy(report)
    field='target.value.draw_rule' if kind=='policy' else target
    finding=next(f for f in bad['joint_entry']['audit']['findings'] if f['field']==field)
    finding.update(verdict='NEEDS_CLARIFICATION',question='Which policy?')
    assert source_revision.continuation(run.case,case,bad) is None


def test_earlier_reply_keeps_its_own_source_and_cannot_be_swapped(tmp_path,monkeypatch):
    case,old,*rest=initial(tmp_path,monkeypatch)
    mid,pending=answer(case,old,*rest,'information',[])
    now,ready=answer(mid,pending,*rest,'design',[])
    notes=pending['joint_entry']['reading']['material_notes']
    assert notes[-1]['statement']==mid['sources'][-1]['text']
    assert ready['joint_entry']['reading']['material_notes']==notes
    for fault in ('receipt','question','gap','prior_decision','reading','source'):
        bad=deepcopy(pending)
        full=deepcopy(now)
        if fault=='receipt':
            bad['network_update']['pending_fields']=['information']
        if fault=='question':
            bad['clarification_questions']=['Which services are offered?']
        if fault=='gap':
            bad['joint_entry']['input_diagnostics'][0]['field']='information'
        if fault=='prior_decision':
            bad['scientific_approval']=True
        if fault=='reading':
            bad['joint_entry']['reading']['targets']=[]
        if fault=='source':
            full['sources'][-2]['text']+=' Different cohort.'
        assert source_revision.continuation(full,mid,bad,guarded_updates=True) is None


def test_old_iv_implicit_identity_does_not_authorize_an_inverted_or_missing_code(monkeypatch):
    from cfm_id_llm import coding_clarification as coding
    from demo.tests import test_coding_clarification as codes
    monkeypatch.setenv(coding.TRIAL_ENV,'1')
    provider=codes.Provider('1')
    case,old,context=codes.start('iv',provider)
    fresh=project.direct_then_verify(case,provider,population_ate=True,clarification_handoff=context)
    prior=old['joint_entry']['reading']
    assert 'outcome_event_code' not in prior['study']['value']
    old_style=deepcopy(fresh['joint_entry']['reading'])
    assert old_style['study']['value'].pop('outcome_event_code')==1
    receipt=fresh['coding_update']
    replies=case['sources'][-1:]
    assert coding.reconstruct_changes(prior,old_style,replies,receipt)
    bad=deepcopy(receipt)
    bad['reading']['event_code']='0'
    with pytest.raises(source_revision.FullReadRequired):
        coding.reconstruct_changes(prior,old_style,replies,bad)
    modern=deepcopy(prior)
    modern['study']['value']['outcome_event_code']=None
    with pytest.raises(source_revision.FullReadRequired):
        coding.reconstruct_changes(modern,old_style,replies,receipt)


def test_patch_cannot_self_authorize_a_new_research_field(tmp_path,monkeypatch):
    case,old,*rest=initial(tmp_path,monkeypatch)
    mid,pending=answer(case,old,*rest,'design',[])
    revised=deepcopy(pending['joint_entry']['reading'])
    revised['study']['value']['outcome']='A different measure.'
    with pytest.raises(ValueError,match='REPLY_CHANGED_OTHER_FIELDS'):
        network_clarification.reconstruct_changes(old['joint_entry']['reading'],revised,
            mid['sources'][-1:],pending['network_update'])
