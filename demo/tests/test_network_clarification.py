"""Synthetic adapter contracts. Neither an LLM nor a scientific approval service is called."""
from copy import deepcopy
import json

import pytest

from cfm_id import project, local_bundle_entry as entry, joint_natural_entry as flow
from cfm_id_llm import local_bundle_reading as reader, network_source_route as route
from cfm_id_llm import network_clarification as change
from cfm_id_llm.compact_study import digest
from demo.tests.test_local_bundle_entry import fixture, approved
from demo.tests.test_information_scope_audit import source_audit


def audit(case, reading):
    a = source_audit(case, dict(reading, information=reading['information'] or [{'evidence':[]}]),
                     fields=reader.fields(reading))
    a['binding'] = reader.binding(case, reading)
    if not reading['information']:
        a['information_scopes'] = []
    elif reading['information'][0]['value']['availability'] == 'FINITE_SAMPLE':
        a['information_scopes'][0].update(nature='FINITE_SAMPLE', statistic='RECORDS', results='UNSPECIFIED')
        record = (reading['information'][0]['value'].get('observation') or {}).get('treatment_record')
        if record is not None:
            a['information_scopes'][0]['treatment_record'] = deepcopy(record)
    return a


def scenario(tmp_path, monkeypatch, gaps=('design',), prob='1/3', *, design_reply=None):
    monkeypatch.setenv(change.TRIAL_ENV,'1')
    case, draft, table, reading = fixture(tmp_path)
    if 'design' in gaps:
        case['sources'] = [s for s in case['sources'] if s['source_id'] != 'law']
        reading['design'] = dict(value=None, evidence=[])
        reading['study']['value']['regime'] = 'UNKNOWN'
    if 'information' in gaps:
        case['sources'] = [s for s in case['sources'] if s['source_id'] != 'info']
        reading['information'] = []
    reading = reader.inspect(case, reading)
    a = audit(case, reading)
    ev = reading['targets'][0]['evidence']
    def claim(v, e=ev):
        return dict(value=v,evidence=e)
    scope = dict(binding=route.binding(case), scientific_approval=False, single_question=claim(False),
                 target=claim('LOCAL_CONTRAST'), local_scope=claim('SCOPED_OR_MULTIPLE'),
                 assignment=claim('UNKNOWN' if 'design' in gaps else 'RANDOMIZED', reading['design']['evidence']),
                 mean_constraints=claim('NOT_STATED', []), policy_information=claim('UNKNOWN', []))
    old = dict(version='direct-verification/24', draft=draft, draft_sha256=digest(draft),
        network_manifest=table.manifest(), reader_selection=dict(reader=reader.FAMILY, source_scope=scope),
        joint_entry=dict(operation=reader.FAMILY, state='NEEDS_INPUT', reason_code='LOCAL_INPUT_REQUIRED',
            missing_fields=list(gaps),case_sha256=digest(case), reading=reading, audit=a),
        clarification_questions=['How was allocation decided?' if k=='design' else 'What was recorded?' for k in gaps])
    now = deepcopy(case)
    quotes = {}
    for k in gaps:
        text = (design_reply or 'Each site was randomly assigned independently with probability '+prob+'.' if k == 'design'
                else 'We recorded the complete rollout and results for every site in the same period.')
        sid = 'user_reply_'+k
        now['sources'].append(dict(kind='OTHER', source_id=sid, label=k, text=text))
        quotes[k] = [dict(source_id=sid,quote=text)]
    h = route.continuation(now, case, old)
    assert h.get('local_update_seed')
    fresh = dict(scope, binding=route.binding(now), target_changed_by_reply=claim(False, sum(quotes.values(), [])))
    d = info = None
    if 'design' in gaps:
        fresh['assignment'] = claim('RANDOMIZED',quotes['design'])
        d = claim(dict(kind='heterogeneous_bernoulli_binary_v1',
                       propensities={n:prob for n in table.nodes}),quotes['design'])
    if 'information' in gaps:
        obs = dict(complete_assignment_recorded=True, outcomes_with_assignment=True,
                   complete_outcome_recording=True, treatment_matches_definition=True)
        info = [claim(dict(operator='FINITE_SAMPLE', availability='FINITE_SAMPLE', outcome_nodes=list(table.nodes),
                           arm_cells=[], same_scope=True, observation=obs), quotes['information'])]
    raw = dict(binding=h['local_update_seed']['binding'], disposition='FILL_GAPS_ONLY', scope=fresh,
               record_timing='RECORDED' if info is not None else 'NOT_UPDATED',
               design=d, information=info)
    return case, old, now, table, h, raw


class Restart(Exception):
    pass


def run(data, stages, corrupt=None):
    case, old, now, table, h, raw = data
    def call(request, stage):
        stages.append(stage)
        assert 'local_update_seed' not in request['user_prompt']
        if stage == 'direct_draft':
            raise Restart()
        body = json.loads(request['user_prompt'])
        if stage == 'joint_network_update_read':
            assert body['source_catalog']['question'] == now['business_question']
            schema = body['output_schema']
            for key in ('design', 'information'):
                closed = key not in body['missing_fields']
                assert (schema['properties'][key] == {'type':'null'}) == closed
                assert key in schema['required']
            assert ('CompleteRandomizationDesignV1' in schema['$defs']) == ('design' in body['missing_fields'])
            assert ('Information' in schema['$defs']) == ('information' in body['missing_fields'])
            return deepcopy(raw)
        assert stage == 'joint_network_update_audit'
        assert 'reply_check' in body['output_schema']['required']
        assert body['reader_scope_to_verify']['assignment']['value']=='RANDOMIZED'
        s = body['fields']['coverage']['candidate']
        a = audit(now, s)
        a.update(reply_check=dict(reviewed_reply_ids=h['reply_source_ids'],only_missing_design_or_records=True,
            same_questions_population_weights_and_network=True, no_premise_or_restriction_changed=True,
            record_timing=raw['record_timing'],reason='Offline simulated scope verification'))
        if corrupt:
            corrupt(a)
        return a
    return project.direct_then_verify(now,call,network=table,population_ate=True,clarification_handoff=h)


@pytest.mark.parametrize('gaps,prob',[(('design',),'2/5'),(('information',),'1/3'),(('design','information'),'3/7')])
def test_same_two_weighted_targets_no_prior_approval(tmp_path,monkeypatch,gaps,prob):
    data = scenario(tmp_path,monkeypatch,gaps,prob)
    case,old,now,table,h,raw=data
    before = deepcopy(data[1])
    stages=[]
    r=run(data,stages)
    assert stages == ['joint_network_update_read','joint_network_update_audit']
    assert r['joint_entry']['state']=='REVIEW_REQUIRED' and not r.get('proof')
    s=r['joint_entry']['reading']
    for key in ('targets','network','exposure','conditions','remaining'):
        assert s[key]==old['joint_entry']['reading'][key]
    assert set(s['design']['value']['propensities'].values())=={prob}
    assert old==before and r['draft']==old['draft'] and not r['scientific_approval']
    if 'information' in gaps:
        assert s['information'][0]['value']['availability']=='FINITE_SAMPLE'
    review=approved(r)
    final=entry.complete(now,r,review)
    assert final['joint_entry']['state']=='BUNDLE_COMPLETE'
    assert flow.replay(now,final['draft'],final)
    for mutation in ('check','receipt','case','target'):
        changed=deepcopy(final)
        source=deepcopy(now)
        if mutation=='check':changed['network_update']['check']['no_premise_or_restriction_changed']=False
        if mutation=='receipt':changed.pop('network_update')
        if mutation=='case':source['sources'][-1]['text']+=' Restrict this to the first site.'
        if mutation=='target':changed['joint_entry']['reading']['targets'][0]['value']['weights']={}
        assert not flow.replay(source,changed['draft'],changed)
    review['decisions']['randomization']='DECLINED'
    refused=entry.complete(now,r,review)
    assert not refused.get('proof') and not refused['estimation_handoff_allowed']


@pytest.mark.parametrize('fault',['changed','scope','self_selection','extra','partial','timing','stale','misquote',
                                   'review','lost_premise','review_reply','field_evidence','missing_audit'])
def test_uncertain_reply_requires_new_reading(tmp_path,monkeypatch,fault):
    data=scenario(tmp_path,monkeypatch,('design','information'))
    case,old,now,table,h,raw=data
    if fault=='changed':raw['scope']['target_changed_by_reply']['value']=True
    if fault=='scope':raw['scope']['single_question']['value']=True
    if fault=='self_selection':raw['scope']['assignment']['value']='SELF_SELECTED'
    if fault=='extra':raw['weights']={}
    if fault=='partial':raw['information']=None
    if fault=='stale':h['local_update_seed']['reading']['targets'].pop()
    if fault=='misquote':raw['design']['evidence'][0]['quote']='Never said'
    def corrupt(a):
        if fault=='timing':a['reply_check']['record_timing']='PLANNED'
        if fault=='review':a['reply_check']['same_questions_population_weights_and_network']=False
        if fault=='lost_premise':a['reply_check']['no_premise_or_restriction_changed']=False
        if fault=='review_reply':a['reply_check']['reviewed_reply_ids']=[]
        if fault=='field_evidence':next(f for f in a['findings'] if f['field']=='design')['evidence']=[]
        if fault=='missing_audit':a.pop('local_target_events')
    calls=[]
    with pytest.raises(Restart):
        run(data,calls,corrupt)
    assert calls[-1]=='direct_draft'
    if fault=='stale':assert calls==['direct_draft']


@pytest.mark.parametrize('complement,expected', [
    ("all the other sites' draws", 'REVIEW_REQUIRED'),
    ("the other sites' ratings", 'READING_RECHECK_REQUIRED'),
    ("the other regions' draws", 'READING_RECHECK_REQUIRED'),
    ("the other sites' draws only within each region", 'READING_RECHECK_REQUIRED')])
def test_design_reply_is_audited_once_and_cannot_approve_itself(tmp_path, monkeypatch, complement, expected):
    data = scenario(tmp_path, monkeypatch, prob='2/5', design_reply=(
        f"Each site has a 40% chance. Each site's draw is independent of {complement}."))
    stages = []
    result = run(data, stages)
    assert stages == ['joint_network_update_read', 'joint_network_update_audit']
    assert result['joint_entry']['state'] == expected
    assert not result.get('proof') and not result['estimation_handoff_allowed']
    assert not result.get('scientific_approval') and not result.get('backend_called')
    if expected == 'READING_RECHECK_REQUIRED':
        assert not result.get('network_update') and not result.get('condition_review')
        assert not result.get('clarification_questions')
        rejected, = result['joint_entry']['unresolved_source_findings']
        assert (rejected['field'], rejected['verdict']) == ('design', 'READING_ERROR')
    else:
        assert result['network_update']['fields'] == ['design']


def test_no_reuse_without_trial_or_on_prior_decision(tmp_path,monkeypatch):
    case,old,now,table,h,raw=scenario(tmp_path,monkeypatch)
    for key in ('proof','review_record','scientific_approval'):
        changed=dict(old,**{key:True})
        assert 'local_update_seed' not in route.continuation(now,case,changed)
    monkeypatch.delenv(change.TRIAL_ENV)
    assert 'local_update_seed' not in route.continuation(now,case,old)
    assert route.continuation(dict(now,business_question='different'),case,old) is None



@pytest.mark.parametrize("size", [1, 199, 200, 201, 380, 1000])
def test_long_clarification_limits_only_the_display_label(size):
    from cfm_id_llm.schemas import SourceDocument
    question = ("abc研究" * size)[:size]
    answer = "The partners followed their usual procedure. " * 9
    source = SourceDocument(source_id="user_reply_001", kind="OTHER",
                            label=route.clarification_label(question), text=answer)
    assert source.text.strip() == answer.strip()
    assert len(source.label) <= 200
    if size <= 200:
        assert source.label == question
    else:
        assert source.label.startswith(question[:100]) and source.label.endswith(question[-50:])
