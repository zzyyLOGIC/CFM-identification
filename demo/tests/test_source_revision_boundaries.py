"""Boundaries between target definitions, prior source audits and new replies."""
from copy import deepcopy

import pytest

from cfm_id import joint_natural_entry as flow, project
from cfm_id_llm import network_existing_reading as reader
from cfm_id_llm import network_source_route as route, source_field_repair as repair
from demo.tests.test_network_existing_entry import fixture, finish, prepared


def mixture(rule):
    case,wire=fixture()
    text='An external lottery selects the proposed schedule before outcomes are known.'
    case['sources'].append(dict(source_id='plans',kind='OTHER',text=text))
    wire['target']['value']['draw_rule']=dict(value=rule,evidence=[dict(source_id='plans',quote=text)])
    return case,wire


def test_future_draw_has_its_own_reviewable_source_and_bound_target():
    case,wire=mixture('PRESPECIFIED_RANDOM')
    report=finish(case,wire)
    entry=report['joint_entry']
    assert entry['state']=='POINT' and flow.replay(case,report['draft'],report)
    assert 'target.value.draw_rule' in reader.fields(entry['reading'])
    assert 'external lottery' in report['condition_review']['items'][0]['quote']
    assert entry['reading']['design']==wire['design']
    entry['reading']['target']['value']['draw_rule']['value']='RESPONSIVE'
    assert not flow.replay(case,report['draft'],report)


@pytest.mark.parametrize('second',[True,False])
@pytest.mark.parametrize('rule,state',[('UNRESOLVED','NEEDS_INPUT'),('RESPONSIVE','UNSUPPORTED')])
def test_marginals_do_not_license_an_adaptive_or_unclear_policy(rule,state,second):
    case,wire=mixture(rule)
    t=wire['target']['value']
    if second:
        t.update(quantity='DIFFERENCE',reference_components=deepcopy(t['components']),
                 reference_draw_rule=t.pop('draw_rule'))
    report=prepared(case,wire)
    assert report['joint_entry']['state']==state and not report['backend_called']
    assert bool(report['clarification_questions'])==(state=='NEEDS_INPUT')


def test_future_draw_cannot_authorize_historical_randomization_or_drop_other_limits():
    case,wire=mixture('PRESPECIFIED_RANDOM')
    historical=next(c for c in wire['conditions'] if c['code']=='randomization')
    historical['status']='NOT_ADOPTED'
    report=prepared(case,wire)
    assert not report.get('condition_review') and not report['backend_called']
    historical['status']='ADOPTED'
    wire['remaining']=[dict(code='other',statement='An extra outcome constraint',
        status='ADOPTED',evidence=historical['evidence'])]
    assert prepared(case,wire)['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    wire['target']['value']['draw_rule']['evidence']=[]
    with pytest.raises(ValueError,match='EVIDENCE_REQUIRED'):
        reader.inspect(case,wire)


def test_category_error_is_not_a_single_note_edit_or_a_new_target():
    case,wire=fixture()
    wire['material_notes']=[dict(kind='STUDY_CONTEXT',statement='Questionable classification',
                                 evidence=wire['target']['evidence'])]
    findings=[dict(field=k,verdict='READING_ERROR') for k in ('material_notes.0','coverage')]
    assert repair.request(case,reader,wire,findings) is None
    findings.extend(dict(field=k,verdict='MATCH') for k in ('family','target','target_scope_crosscheck'))
    assert not project._route_disputes([dict(audit=dict(findings=findings))])
    findings[-1]['verdict']='READING_ERROR'
    assert project._route_disputes([dict(audit=dict(findings=findings))])


def test_web_handoff_is_bound_to_an_unchanged_source_and_respects_opt_out(tmp_path,monkeypatch):
    from demo.tests.test_network_clarification import scenario,change
    case,old,now,*_=scenario(tmp_path,monkeypatch)
    monkeypatch.delenv(change.TRIAL_ENV)
    assert 'local_update_seed' in route.continuation(now,case,old,guarded_updates=True)
    revised=deepcopy(now)
    revised['sources'][0]['text']+=' A different study.'
    assert route.continuation(revised,case,old,guarded_updates=True) is None
    monkeypatch.setenv(change.TRIAL_ENV,'0')
    assert 'local_update_seed' not in route.continuation(now,case,old,guarded_updates=True)


def test_english_coding_reply_is_not_a_scientific_approval(monkeypatch):
    from demo.tests.test_coding_clarification import pending,append
    case,old=pending('dag')
    now=append(case,'1 means employed and 0 means not employed.')
    monkeypatch.delenv('CFM_ID_TRIAL_OUTCOME_CODING',raising=False)
    handoff=route.continuation(now,case,old,guarded_updates=True)
    assert 'coding_seed' in handoff and not handoff['scientific_approval']
    monkeypatch.setenv('CFM_ID_TRIAL_OUTCOME_CODING','0')
    assert 'coding_seed' not in route.continuation(now,case,old,guarded_updates=True)


@pytest.mark.parametrize('fault',[None,'different_intervention','second_claim','conflicting_event',
                                  'missing_source','unrelated_statement','known_code'])
def test_empty_event_requires_a_cited_single_coding_gap_and_fresh_audit(fault):
    from demo.tests.test_coding_clarification import pending,append,Provider,dag
    case,old=pending('dag')
    case['response_language']='en'
    reading=deepcopy(old['joint_entry']['reading'])
    event=reading['requested_probability']['value']
    event['event']={}
    if fault=='different_intervention':event['intervention']['A']='0'
    if fault=='second_claim':reading['remaining'].append(dict(reading['remaining'][0],code='another'))
    if fault=='conflicting_event':reading['dag_target']['value']['outcome_event']={'Y':'1'}
    if fault=='missing_source':reading['remaining'][0]['evidence']=[]
    if fault=='unrelated_statement':reading['remaining'][0]['code']='range'
    if fault=='known_code':event['event']={'Y':'0'}
    report=dag.prepared(case,reading)
    provider=Provider(event='0')
    revised=append(case,provider.text)
    handoff=route.continuation(revised,case,report,guarded_updates=True)
    if fault:
        assert not (handoff or {}).get('coding_seed')
        return
    assert report['clarification_questions']==['What do 0 and 1 mean in Y?']
    assert 'coding_seed' in handoff
    out=project.direct_then_verify(revised,provider,population_ate=True,clarification_handoff=handoff)
    assert provider.stages==['joint_code_read','joint_code_audit']
    assert out['joint_entry']['state']=='REVIEW_REQUIRED' and not out['backend_called']
    assert out['joint_entry']['reading']['requested_probability']['value']['event']=={'Y':'0'}
