"""Cross-route examples for partial records and decisions made without a model."""
from copy import deepcopy
import json

import pytest

from cfm_id import iv_natural_entry, joint_natural_entry as flow
from cfm_id import local_bundle_entry, source_condition_choices
from cfm_id_llm import (clarification_gaps, iv_source_reading, network_clarification as updates,
                         network_source_route, source_revision)
from cfm_id_llm.compact_study import digest
from demo.tests.test_iv_natural_entry import fixture as iv_fixture
from demo.tests.test_network_clarification import audit, scenario


@pytest.mark.parametrize('text,ref,valid',[
    ('0 ok, 1 late', 'r', True), ('0 ok, 1 late', 'r#L1', True),
    ('0 ok, 1 late', 'r#L2', False), ('0 ok, 1 late', 'other#L1', False),
    ('0 ok\n1 late', 'r#L1', False), ('ok\nchanged the cohort', 'r#L1', False),
    ('0 ok', 'r#L01', False), ('ok', 'r#L1#L1', False),
    ('\r\nok\n', 'r#L2', True)])
def test_receipt_identity(text,ref,valid):
    case=dict(business_question='Question',sources=[dict(source_id=k,text=text)for k in ('r','other')])
    if valid:
        assert source_revision.reply_owner(case,ref,['r'])=='r'
    else:
        with pytest.raises(source_revision.FullReadRequired):
            source_revision.reply_owner(case,ref,['r'])


def test_another_file_with_a_line_like_name_is_not_a_reply():
    case = dict(business_question='Question', sources=[
        dict(source_id='r', text='yes'), dict(source_id='r#L7', text='yes')])
    with pytest.raises(source_revision.FullReadRequired):
        source_revision.reply_owner(case, 'r#L7', ['r'])


def iv_result(kind='LATE',rates=('1/2','1/2'), *,different_y=False,unknown=None,
              extra=False, sample=False):
    case,s=iv_fixture(kind)
    info=s['information']['value']
    for cell in info['cells']:
        from fractions import Fraction
        v=Fraction(rates[cell['z']])
        cell['probability']=str((v if cell['d'] else 1-v) if cell['y']==(
            1 if different_y and cell['z'] else 0) else 0)
    if sample:
        info.update(kind='FINITE_SAMPLE',cells=[],jointly_observed=True)
    for c in s['conditions']:
        if c['code'] in ('complete_model',unknown):
            c.update(status='UNKNOWN', statement='', evidence=[])
    if extra:
        s['remaining']=[dict(code='rate_rule',statement='More limits',status='ADOPTED',
                             evidence=s['study']['evidence'])]
    s=iv_source_reading.inspect(case,s)
    a=dict(binding=iv_source_reading.binding(case,s),scientific_approval=False,
           findings=[dict(field=k,verdict='MATCH',reason='simulation',question=None,
                          evidence=v.get('evidence',[])) for k,v in iv_source_reading.fields(s).items()])
    iv_source_reading.check_audit(case,s,a)
    r=flow.base(dict(draft={},draft_sha256=digest({}),checks=[],
        joint_entry={source_condition_choices.FLAG:source_condition_choices.VERSION}),case,s,a)
    return iv_natural_entry.plan(case,r)


@pytest.mark.parametrize('rate',['0','1/7','3/5','1'])
def test_empty_target_diagnostic_is_not_a_causal_result(rate):
    r=iv_result(rates=(rate,rate))
    e=r['joint_entry']
    assert e['state']=='UNSUPPORTED' and e['reason_code']=='NO_POSITIVE_COMPLIER_MASS_LATE_UNDEFINED'
    assert e['target_check']['takeup_by_instrument']==[rate,rate]
    assert not any(r.get(k) for k in ('condition_review','proof','estimation_handoff_allowed',
                                       'independent_replay','scientific_approval','backend_called'))


@pytest.mark.parametrize('kw',[dict(kind='ATE'),dict(unknown='monotonicity_direction'),
    dict(unknown='instrument_independence'),dict(rates=('2/7','3/7')),dict(different_y=True),
    dict(extra=True),dict(sample=True)])
def test_zero_gate_never_supplies_missing_facts_or_loses_conflict(kw):
    r=iv_result(**kw)
    assert 'target_check' not in r['joint_entry']
    assert not r.get('proof') and not r['backend_called']
    if kw.get('extra'):
        assert r['joint_entry']['reason_code']=='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED'
    else:
        assert 'complete_model' in {x['code']for x in r['condition_review']['items']if x.get('requires_choice')}


OBS='information.0.observation'
CODING=OBS+'.treatment_matches_definition'


def remaining_review(body):
    return dict(binding=body['binding'], scientific_approval=False,findings=[
        dict(field=field,cause='MISSING_IN_SOURCE',evidence=[],reason='Not in any source',
             question='What is missing for '+field+'?') for field in reversed(list(body['gaps']))])


def partial_case(tmp_path,monkeypatch,*,treatment=None):
    case,base,now,tab,_,template=scenario(tmp_path,monkeypatch,('design','information'),'2/7')
    s=deepcopy(base['joint_entry']['reading'])
    c=dict(source_id='files',kind='OTHER',text='All outcomes were recorded this week.',label='weekly log')
    if treatment and treatment.get('matches') is True:
        c['text'] += ' The codebook defines 1 as open and 0 as closed.'
    case['sources'].append(c)
    s['information']=deepcopy(template['information'])
    info=s['information'][0]
    info['evidence']=[dict(source_id='files',quote=c['text'])]
    info['value']['observation'].update(complete_assignment_recorded=None,
            outcomes_with_assignment=None,treatment_matches_definition=treatment)
    base['reader_selection']['source_scope']['binding']=network_source_route.binding(case)
    def provider(request,stage):
        if stage=='joint_source_read':return deepcopy(s)
        if stage=='joint_source_audit':return audit(case,json.loads(request['user_prompt'])['fields']['coverage']['candidate'])
        assert stage in ('joint_gap_review','joint_audit_question_review')
        return remaining_review(json.loads(request['user_prompt']))
    inputs={k:base[k]for k in ('draft','draft_sha256','version','network_manifest','reader_selection')}
    result=local_bundle_entry.prepare(case,inputs,provider)
    assert set(f['field'] for f in result['joint_entry']['input_diagnostics'])=={'design',OBS,CODING}
    return case,result,tab,now['sources'][-2],template


def supplement(case,report,tab,reply,template,keys=(),fault=''):
    now=dict(case,sources=case['sources']+[reply])
    ctx=network_source_route.continuation(now,case,report,guarded_updates=True)
    seed=ctx['local_update_seed']
    ref=dict(source_id=reply['source_id'],quote=reply['text'])
    scope=deepcopy(template['scope'])
    scope.update(binding=network_source_route.binding(now),
                 target_changed_by_reply=dict(value=False,evidence=[ref]))
    if keys:scope['assignment']=deepcopy(ctx['source_scope']['assignment'])
    raw=dict(binding=seed['binding'],disposition='FILL_GAPS_ONLY',scope=scope,
             design=None if keys else template['design'],information=None,
             record_timing='RECORDED' if keys else 'NOT_UPDATED',
             record_facts=[dict(field=OBS+'.'+key,fact=dict(value=True,evidence=[ref]))for key in keys])
    if fault=='omit_evidence':raw['record_facts'][0]['fact']['evidence']=[]
    calls=[]
    def provider(req,stage):
        calls.append(stage)
        body=json.loads(req['user_prompt'])
        if stage=='joint_network_update_read':
            assert body['output_schema']['properties']['information']=={'type':'null'}
            return raw
        if stage in ('joint_gap_review','joint_audit_question_review'):
            gap=remaining_review(body)
            if fault=='stale':gap['binding']='stale'
            return gap
        assert stage=='joint_network_update_audit'
        a=audit(now,body['fields']['coverage']['candidate'])
        a['reply_check']=dict(reviewed_reply_ids=[reply['source_id']+'#L1'],record_timing=raw['record_timing'],
            same_questions_population_weights_and_network=True,only_missing_design_or_records=True,
            no_premise_or_restriction_changed=True,reason='All other details unchanged.')
        if 'remaining_gaps'in body:
            a['remaining_gap_review']=remaining_review(body['remaining_gaps'])
            if fault=='stale':a['remaining_gap_review']['binding']='stale'
        return a
    _,out=source_revision.resume(now,ctx,provider,network=tab,enabled=True)
    return now,out,calls


def test_nested_record_questions_preserve_review_in_three_turns(tmp_path,monkeypatch):
    c,r,t,draw,template=partial_case(tmp_path,monkeypatch)
    original=deepcopy(r)
    first,mid,calls=supplement(c,r,t,draw,template)
    assert r==original and calls==['joint_network_update_read','joint_network_update_audit']
    assert set(mid['network_update']['pending_fields'])=={OBS,CODING}
    assert not mid.get('proof') and not mid.get('condition_review')
    updates.validate(first,mid)
    reply=dict(source_id='user_reply_codes',kind='OTHER',text='We recorded 1 for open and 0 for closed.',label='code')
    second,mid2,calls=supplement(first,mid,t,reply,template,['treatment_matches_definition'])
    assert len(calls)==2 and mid2['network_update']['pending_fields']==[OBS]
    last=dict(source_id='user_reply_links',kind='OTHER',text='We kept each full list linked to all results.',label='record')
    third,out,calls=supplement(second,mid2,t,last,template,['complete_assignment_recorded','outcomes_with_assignment'])
    assert len(calls)==2 and out['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not out.get('proof') and not out.get('estimation_handoff_allowed')
    updates.validate(third,out)
    old=original['joint_entry']['reading']; new=out['joint_entry']['reading']
    for name in ('targets','conditions','exposure','network'):
        assert new[name]==old[name]
    assert all(new['information'][0]['value']['observation'].values())
    assert new['information'][0]['evidence'][0]==old['information'][0]['evidence'][0]


@pytest.mark.parametrize('keys,fault',[(['complete_outcome_recording'],''),
    (['treatment_matches_definition']*2,''),(['outcomes_with_assignment'],'omit_evidence'),
    (['treatment_matches_definition'],'stale'),(['other_field'],'')])
def test_existing_record_or_unchecked_reply_cannot_be_substituted(tmp_path,monkeypatch,keys,fault):
    c,r,t,_,template=partial_case(tmp_path,monkeypatch)
    reply=dict(source_id='user_reply_detail',kind='OTHER',text='We kept the full log.',label='log')
    _,out,_=supplement(c,r,t,reply,template,keys,fault)
    assert out is None


def test_bad_candidate_path_never_authorizes_a_review():
    reading={'information':[{'value':{'observation':None},'evidence':[]}]}
    for path in ('information.0.other','information.00.observation','information.-1.observation'):
        with pytest.raises(ValueError):
            clarification_gaps.candidate_at(reading,path,whole_candidate=True)


@pytest.mark.parametrize('which', ['complete_assignment_recorded','outcomes_with_assignment'])
def test_part_of_one_record_question_is_audited_and_retained(tmp_path,monkeypatch,which):
    """Multiple facts may belong to one user question. Keep the unanswered ones."""
    from cfm_id_llm import source_gap_review
    c,r,t,draw,template=partial_case(tmp_path,monkeypatch)
    first,mid,_=supplement(c,r,t,draw,template)
    replies={'complete_assignment_recorded':'Every site is listed on the assignment sheet.',
             'outcomes_with_assignment':'Results have the same round ID as the assignment sheet.'}
    other=next(f for f in replies if f!=which)
    def reply(key):
        return dict(source_id='user_reply_'+key,kind='OTHER',text=replies[key],label='Record')
    second,partial,calls=supplement(first,mid,t,reply(which),template,[which])
    assert calls==['joint_network_update_read','joint_network_update_audit']
    assert partial['network_update']['fields']==[OBS+'.'+which]
    assert set(partial['network_update']['pending_fields'])=={OBS,CODING}
    assert not partial.get('condition_review') and not partial['backend_called']
    updates.validate(second,partial)
    current=partial['joint_entry']['reading']
    facts=current['information'][0]['value']['observation']
    assert facts[which] is True and facts[other] is None
    props=local_bundle_entry.factual_gaps(current)
    original=deepcopy(props)
    req=source_gap_review.request(second,current,props)
    wire=json.loads(req['user_prompt'])
    assert props==original and wire['binding']==source_gap_review.binding(second,current,original)
    assert list(wire['gaps'][OBS]['outstanding_record_facts'])==[OBS+'.'+other]
    assert list(wire['gaps'][CODING]['outstanding_record_facts'])==[CODING]
    for changed in (OBS,OBS+'.'+other):
        stale=deepcopy(partial)
        stale['network_update']['fields']=[changed]
        with pytest.raises(ValueError):
            updates.validate(second,stale)
    third,final,calls=supplement(second,partial,t,reply(other),template,[other])
    assert len(calls)==2 and final['network_update']['pending_fields']==[CODING]
    assert final['joint_entry']['reading']['targets']==current['targets']
    assert not final.get('condition_review') and not final['backend_called']
    updates.validate(third,final)


def test_positive_instrument_support_is_reviewed_independently_of_coding():
    case,reading=iv_fixture('LATE')
    rule='For positive_instrument_support check whether the stated allocation procedure'
    assert rule in iv_source_reading.request(case)['system_prompt']
    assert rule in iv_source_reading.audit_request(case,reading)['user_prompt']
    result=iv_result(unknown='positive_instrument_support')
    choices={i['code'] for i in result['condition_review']['items'] if i.get('requires_choice')}
    assert choices=={'positive_instrument_support','complete_model'}
    assert not result['backend_called'] and not result.get('proof')
