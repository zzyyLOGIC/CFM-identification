"""A supplement can change only the missing code. Neither approval nor proof is inherited."""
from copy import deepcopy
import json

import pytest

from cfm_id import direct_verification, joint_natural_entry as workflow, project
from cfm_id_llm.compact_study import digest
from cfm_id_llm.network_source_route import continuation
from demo.tests import test_iv_natural_entry as iv, test_joint_natural_entry as dag


@pytest.fixture(autouse=True)
def enable_trial(monkeypatch):
    monkeypatch.setenv('CFM_ID_TRIAL_OUTCOME_CODING', '1')


def pending(kind, event_name='employed'):
    if kind == 'iv':
        case, reading = iv.fixture()
        study = reading['study']['value']
        study['binary_coding_complete'] = dict(instrument=True, treatment=True, outcome=False)
        study['binary_coding']['outcome'] = '编码未知'
        report = iv.prepared(case, reading)
        report['joint_entry']['input_diagnostics'] = [dict(field='study', cause='MISSING_IN_SOURCE')]
    else:
        case, reading = dag.fixture('DAG_JOINT')
        ev = reading['graph']['evidence']
        reading['graph']['value']['variable_definitions'] = {
            v: dict(description=v + ' is a binary variable', values=['0', '1'])
            for v in reading['graph']['value']['nodes']}
        reading['requested_probability'] = dict(value=dict(intervention={'A':'1','B':'1'},
            event={'Y':event_name + ', coding unknown'}, conditioned_on={}, population='Full cohort',
            period='Next month', context='Follow-up'), evidence=ev)
        reading['remaining'] = [dict(code='encoding', status='UNKNOWN',
            statement=f'Which code for Y means {event_name}, 0 or 1?', evidence=ev)]
        report = dag.prepared(case, reading)
    draft = dict(status='NEEDS_INPUT', reason='Coding unknown')
    report.update(draft=draft, draft_sha256=digest(draft))
    assert report['joint_entry']['state'] == 'NEEDS_INPUT'
    return case, report


def append(case, text):
    return dict(case, sources=case['sources'] + [
        dict(source_id='user_reply_unit', kind='OTHER', text=text, label='Clarification')])


def _pending_record_scope(subject='NO_RESULT_LINK', **extra):
    from cfm_id import source_condition_choices as choices
    from cfm_id_llm import iv_source_reading as reader
    from demo.tests.test_record_scope import reading_and_audit
    case, s, audit, path = reading_and_audit(subject=subject, binary_outcome=None, **extra)
    study = s['study']['value']
    study.update(outcome_event_code=None)
    study['binary_coding_complete']['outcome'] = False
    study['binary_coding']['outcome'] = 'The outcome code is not defined.'
    audit['binding'] = reader.binding(case, s)
    draft = dict(status='NEEDS_INPUT', reason='Please define the outcome codes.')
    base = dict(draft=draft, draft_sha256=digest(draft), checks=[],
                joint_entry={choices.FLAG:choices.IV_POINT_VERSION})
    report = iv.entry.plan(case, workflow.base(base,case,s,reader.check_audit_current(case,s,audit)))
    report['joint_entry']['input_diagnostics'] = [dict(field='study', cause='MISSING_IN_SOURCE')]
    return case, report, path


@pytest.mark.parametrize('event',['0','1'])
@pytest.mark.parametrize('subject,status',[('NO_RESULT_LINK','UNKNOWN'),('RESULT','ADOPTED')])
def test_binary_reply_revises_domain_only_and_restores_old_binding(event,subject,status):
    from cfm_id_llm import source_revision, coding_clarification
    case, old, path = _pending_record_scope(subject)
    provider = Provider(event)
    original = deepcopy(old)
    now = append(case,provider.text)
    context = continuation(now,case,old)
    assert context and 'coding_seed' in context
    def respond(request,stage):
        result = provider(request,stage)
        if stage=='joint_code_audit':
            payload = json.loads(request['user_prompt'])
            assert payload['recheck_record_fields']==[path]
            row = payload['fields'][path]
            assert row['record_scope']['binary_outcome'] is True
            assert row['status']==status
            result['iv_premises'][path] = deepcopy(row['record_scope'])
        return result
    result = project.direct_then_verify(now, respond, population_ate=True,clarification_handoff=context)
    assert provider.stages==['joint_code_read','joint_code_audit']
    assert old==original and not result.get('proof') and not result['backend_called']
    assert result['coding_update']['dependent_fields']==[path]
    assert result['joint_entry']['state']=='REVIEW_REQUIRED'
    before=old['joint_entry']['reading']
    reading=result['joint_entry']['reading']
    assert reading['information']==before['information'] and reading['target']==before['target']
    assert reading['study']['value']['outcome_event_code']==int(event)
    pos=int(path.split('.')[1])
    assert reading['conditions'][pos]['record_scope']==dict(before['conditions'][pos]['record_scope'],
                                                           binary_outcome=True)
    choice=next(i for i in result['condition_review']['items'] if i['code']=='consistency_and_binary_outcome')
    assert bool(choice.get('requires_choice'))==(subject!='RESULT')
    source_revision.validate(now,result)
    coding_clarification.validate(now,result)
    bad=deepcopy(result)
    bad['joint_entry']['reading']['conditions'][pos]['record_scope']['actual']='PART_ONLY'
    with pytest.raises(ValueError):
        source_revision.validate(now,bad)


@pytest.mark.parametrize('fault',['link','missing_reply','stale_domain','stance'])
def test_changed_domain_requires_independent_review_of_same_link_and_reply(fault):
    from cfm_id_llm import coding_clarification as coding
    case, old, path = _pending_record_scope()
    provider = Provider('0')
    reply = append(case,provider.text)['sources'][-1]
    code = coding.CodeReading(binding='test',reply_source_id=reply['source_id'],event_code='0',
        disposition='OUTCOME_CODE_ONLY',zero_quote=provider.zero,one_quote=provider.one)
    before = old['joint_entry']['reading']
    after,changes = coding._apply(coding.IV,before,reply,code)
    audit=deepcopy(old['joint_entry']['audit'])
    facts=audit['iv_premises'][path]
    facts['binary_outcome']=True
    for row in audit['findings']:
        if row['field']=='study' or (row['field']==path and fault!='missing_reply'):
            row['evidence'].append(dict(source_id=reply['source_id'],quote=reply['text']))
    if fault=='link':facts['subject']='RESULT'
    if fault=='stale_domain':facts['binary_outcome']=None
    if fault=='stance':facts['stance']='UNDECIDED'
    check=coding.CodeCheck(reply_source_id=reply['source_id'],event_code='0',
                           outcome_coding_only=True,reason='Rechecked')
    with pytest.raises(coding._ReadAll):
        coding._check_audit(coding.IV,audit,check,code,after,coding._derived_paths(changes))


@pytest.mark.parametrize('fault',['one_label','title_only',None])
def test_multiline_binary_domain_requires_evidence_for_both_labels(fault):
    from cfm_id_llm import coding_clarification as coding
    case,old,path=_pending_record_scope()
    reply=append(case,'Outcome key\n0 employed\n1 not employed')['sources'][-1]
    sid=reply['source_id']
    code=coding.CodeReading(binding='test',reply_source_id=sid,event_code='0',
        disposition='OUTCOME_CODE_ONLY',zero_quote='0 employed',one_quote='1 not employed')
    after,changes=coding._apply(coding.IV,old['joint_entry']['reading'],reply,code)
    audit=deepcopy(old['joint_entry']['audit'])
    ref=sid+('#L1' if fault=='title_only' else '#L2')
    audit['iv_premises'][path].update(binary_outcome=True,outcome_ref=ref)
    for row in audit['findings']:
        if row['field'] in ('study',path):
            row['evidence'].extend(dict(source_id=sid+'#L'+str(i),quote=t)
                for i,t in enumerate(reply['text'].splitlines(),1)
                if not (fault=='one_label' and row['field']==path and i==3))
    check=coding.CodeCheck(reply_source_id=sid,event_code='0',
                           outcome_coding_only=True,reason='Rechecked')
    args=(coding.IV,audit,check,code,after,coding._derived_paths(changes))
    if fault:
        with pytest.raises(coding._ReadAll):
            coding._check_audit(*args)
    else:
        coding._check_audit(*args)


class ReadAll(Exception):
    pass


class Provider:
    """Deterministic source replies, with explicit independent findings for the full reading."""
    def __init__(self, event='1', fault=None):
        self.stages = []
        self.fault = fault
        self.event = event
        self.zero, self.one = ('0 not employed', '1 employed') if event == '1' else ('0 employed', '1 not employed')
        self.text = self.zero + ', ' + self.one + '.'

    def __call__(self, request, stage):
        self.stages.append(stage)
        assert 'coding_seed' not in request['user_prompt']
        if stage == 'direct_draft':
            raise ReadAll()
        b = json.loads(request['user_prompt'])
        sid = b['reply_source_id']
        assert sid == 'user_reply_unit' and 's' in b['source_catalog']
        if stage == 'joint_code_read':
            return dict(binding='wrong' if self.fault == 'binding' else b['binding'],
                reply_source_id=sid, disposition='FULL_READ_REQUIRED' if self.fault == 'extra' else 'OUTCOME_CODE_ONLY',
                event_code=self.event, zero_quote='0 invented' if self.fault == 'quote' else self.zero, one_quote=self.one)
        assert stage == 'joint_code_audit'
        assert 'conditions.0' in b['fields'] and ('target' in b['fields'] or 'dag_target' in b['fields'])
        findings = [dict(field=k, verdict='MATCH', evidence=v.get('evidence',[]), reason='Fixture', question=None)
                    for k,v in b['fields'].items()]
        audit = dict(binding=b['input_binding'], scientific_approval=False, findings=findings,
            coding_check=dict(reply_source_id=sid, outcome_coding_only=self.fault != 'scope',
                event_code='0' if self.fault == 'disagree' else self.event, reason='Checked against the reply'))
        if self.fault == 'uncited':
            for f in findings:
                f['evidence'] = [x for x in f['evidence'] if x['source_id'] != sid]
        if self.fault == 'incomplete':
            findings.pop()
        if self.fault == 'mismatch':
            findings[0]['verdict'] = 'READING_ERROR'
        if self.fault == 'absent':
            del audit['coding_check']
        if 'dag_target' in b['fields']:
            from demo.tests.joint_fixtures import aligned_scope
            audit.update(aligned_scope(b['fields']))
        else:
            assert 'iv_premises' in b['output_schema']['required']
            audit['intervention_review']=iv.action_audit()
            path=next(k for k,v in b['fields'].items() if v.get('code')=='consistency_and_binary_outcome')
            audit['iv_premises']={'version':'iv-premises/1',path:'BINARY_OUTCOME_UNDER_ACTUAL_VALUES'}
        return audit


def start(kind, provider):
    case, report = pending(kind)
    now = append(case, provider.text)
    context = continuation(now, case, report)
    assert 'coding_seed' in context
    return now, report, context


@pytest.mark.parametrize('cause,expected', [
    ('READING_OMISSION','READING_RECHECK_REQUIRED'),
    ('MISSING_IN_SOURCE','NEEDS_INPUT'),
    ('BAD_BINDING','READING_RECHECK_REQUIRED')])
def test_coding_reply_never_clears_an_adverse_record_scope_finding(cause,expected):
    provider = Provider()
    case, old, context = start('iv', provider)
    original = deepcopy(old)
    stages = []

    def audit_issue(request, stage):
        stages.append(stage)
        if stage == 'joint_gap_review':
            b = json.loads(request['user_prompt'])
            assert len(b['gaps']) == 1
            path, gap = next(iter(b['gaps'].items()))
            assert gap['candidate']['code'] == 'consistency_and_binary_outcome'
            return dict(binding='stale' if cause=='BAD_BINDING' else b['binding'],
                scientific_approval=False, findings=[dict(field=path,
                    cause=cause if cause!='BAD_BINDING' else 'READING_OMISSION',
                    reason='Source meaning', evidence=gap['candidate']['evidence'],
                    question='Does this describe the actual outcome?' if cause=='MISSING_IN_SOURCE' else None)])
        raw = provider(request,stage)
        if stage=='joint_code_audit':
            path = next(k for k in raw['iv_premises'] if k.startswith('conditions.'))
            raw['iv_premises'][path]='ACTUAL_VALUES_LOGGED_ONLY'
            raw['coding_check']['outcome_coding_only']=False
            for row in raw['findings']:
                if row['field'] in (path,'coverage'):
                    row.update(verdict='READING_ERROR',reason='This only describes which values were recorded.')
        return raw

    result=project.direct_then_verify(case,audit_issue,population_ate=True,clarification_handoff=context)
    assert stages==['joint_code_read','joint_code_audit','joint_gap_review']
    assert old==original and result['draft']==old['draft']
    assert result['joint_entry']['state']==expected
    assert result['joint_entry']['unapproved_coding_check']['outcome_coding_only'] is False
    assert bool(result['clarification_questions'])==(expected=='NEEDS_INPUT')
    assert not any(result.get(k) for k in ('condition_review','proof','coding_update',
        'backend_called','estimation_handoff_allowed','independent_replay','scientific_approval'))


@pytest.mark.parametrize('kind', ['iv','dag'])
def test_a_code_only_reply_never_rolls_the_audit_again_for_an_unchanged_condition(kind):
    provider = Provider()
    case, before, handoff = start(kind, provider)
    original = deepcopy(before)

    def disagree(request, stage):
        raw = provider(request, stage)
        if stage == 'joint_code_audit':
            for row in raw['findings']:
                if row['field'] in ('conditions.0', 'coverage'):
                    row.update(verdict='READING_ERROR', reason='An earlier premise has a narrower scope.')
        return raw

    report = project.direct_then_verify(case, disagree, population_ate=True, clarification_handoff=handoff)
    assert provider.stages == ['joint_code_read', 'joint_code_audit']
    assert report['joint_entry']['state']=='READING_RECHECK_REQUIRED'
    assert report['joint_entry']['disputed_premises']==['conditions.0']
    assert report['joint_entry']['reading']['conditions']==original['joint_entry']['reading']['conditions']
    assert before==original
    assert not any(report.get(k) for k in ('condition_review','proof','coding_update',
        'backend_called','estimation_handoff_allowed','independent_replay','scientific_approval'))


@pytest.mark.parametrize('kind,event', [('iv','1'), ('dag','0'), ('dag','1')])
def test_code_only_reaudits_and_requires_a_new_review(kind, event):
    provider = Provider(event)
    case, old, context = start(kind, provider)
    snapshot = deepcopy(old)
    report = project.direct_then_verify(case, provider, population_ate=True, clarification_handoff=context)
    assert provider.stages == ['joint_code_read', 'joint_code_audit']
    assert report['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert old == snapshot and report['draft'] == old['draft']
    assert not any(report.get(k) for k in ('proof', 'scientific_approval', 'estimation_handoff_allowed'))
    fields = report['joint_entry']['reading']
    for field in ('conditions', 'target', 'information', 'dag_target', 'dag_information'):
        assert fields.get(field) == old['joint_entry']['reading'].get(field)
    if kind == 'dag':
        assert fields['requested_probability']['value']['event'] == {'Y':event}
    sheet = report['condition_review']
    review = dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                  decisions={item['code']:'ADOPTED' for item in sheet['items']})
    out = workflow.complete(case, report, review)
    assert out['joint_entry']['state'] == 'POINT'
    assert direct_verification.replay(case, out['draft'], json.loads(json.dumps(out)))
    changed = deepcopy(out)
    changed['coding_update']['check']['outcome_coding_only'] = False
    assert not direct_verification.replay(case, out['draft'], changed)
    changed = deepcopy(case)
    changed['sources'][-1]['text'] += ' Change study scope.'
    assert not direct_verification.replay(changed, out['draft'], out)


@pytest.mark.parametrize('fault', ['binding','quote','extra','disagree','scope','uncited','incomplete','absent','mismatch'])
def test_full_read_on_disagreement_or_new_information(fault):
    provider = Provider(fault=fault)
    if fault in ('scope','extra'):
        provider.text += ' Also restrict the population to one district.'
    case, _, context = start('iv', provider)
    with pytest.raises(ReadAll):
        project.direct_then_verify(case, provider, population_ate=True, clarification_handoff=context)
    assert provider.stages[-1] == 'direct_draft'
    assert len(provider.stages) <= 3


def test_changed_study_stale_receipt_and_non_coding_replies_are_not_reused():
    provider = Provider()
    case, old = pending('iv')
    for text in ['I do not know.', 'Only outcome 1 is defined.', 'The target is now 10 stores.']:
        assert 'coding_seed' not in continuation(append(case, text), case, old)
    now = append(case, provider.text)
    assert continuation(dict(now, business_question='Different question'), case, old) is None
    two = append(now, provider.text)
    two['sources'][-1]['source_id'] += '_other'
    assert 'coding_seed' not in continuation(two, case, old)
    context = continuation(now, case, old)
    context['coding_seed']['reading']['study']['value']['population'] = 'subgroup'
    with pytest.raises(ReadAll):
        project.direct_then_verify(now, provider, population_ate=True, clarification_handoff=context)
    assert provider.stages == ['direct_draft']


def test_default_preserves_full_read_and_saved_trial_remains_replayable(monkeypatch):
    provider = Provider()
    case, old = pending('iv')
    now = append(case, provider.text)
    context = continuation(now, case, old)
    monkeypatch.delenv('CFM_ID_TRIAL_OUTCOME_CODING')
    assert 'coding_seed' not in continuation(now, case, old)
    report = project.direct_then_verify(now, provider, population_ate=True, clarification_handoff=context)
    assert report['joint_entry']['state'] == 'REVIEW_REQUIRED'


def test_iv_reverse_event_does_not_silently_flip_the_effect():
    provider = Provider('0')
    case, _, context = start('iv', provider)
    with pytest.raises(ReadAll):
        project.direct_then_verify(case, provider, population_ate=True, clarification_handoff=context)
    assert provider.stages == ['joint_code_read','direct_draft']


@pytest.mark.parametrize('event,expected', [('0','-1/2'), ('1','1/2')])
def test_explicit_indicator_reply_reuses_only_the_audited_raw_cells(event,expected):
    case, report = pending('iv')
    reading = deepcopy(report['joint_entry']['reading'])
    reading['study']['value']['outcome_event_code'] = None
    previous = iv.prepared(case,reading)
    previous.update(draft=report['draft'],draft_sha256=report['draft_sha256'])
    previous['joint_entry']['input_diagnostics']=report['joint_entry']['input_diagnostics']
    provider=Provider(event)
    now=append(case,provider.text)
    updated=project.direct_then_verify(now,provider,population_ate=True,
        clarification_handoff=continuation(now,case,previous))
    assert provider.stages==['joint_code_read','joint_code_audit']
    assert updated['joint_entry']['reading']['information']==reading['information']
    assert updated['joint_entry']['reading']['study']['value']['outcome_event_code']==int(event)
    sheet=updated['condition_review']
    review=dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
                decisions={row['code']:'ADOPTED' for row in sheet['items']})
    result=workflow.complete(now,updated,review)
    assert result['proof']['certificate']['answer']['value']==expected
    assert direct_verification.replay(now,result['draft'],result)


@pytest.mark.parametrize('text,event', [
    ('0 表示通过，1 表示未通过。','0'), ('0 表示未通过，1 表示通过。','1'),
    ('0 means pass, 1 means fail.','0'), ('0 means fail, 1 means pass.','1'),
])
def test_both_outcome_directions_and_languages(text, event):
    case, old = pending('dag', '通过' if '表示' in text else 'pass')
    now = append(case, text)
    provider = Provider(event)
    provider.zero, provider.one = text.rstrip('。.').replace('，', ', ').split(', ')
    ctx = continuation(now, case, old)
    out = project.direct_then_verify(now, provider, population_ate=True, clarification_handoff=ctx)
    assert out['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert out['joint_entry']['reading']['requested_probability']['value']['event'] == {'Y':event}
    assert out['joint_entry']['reading']['dag_target'] == old['joint_entry']['reading']['dag_target']


def test_unresolved_restrictions_never_removed_before_ordinary_read():
    case, old = pending('dag')
    from cfm_id_llm import joint_reading
    extra = deepcopy(old['joint_entry']['reading'])
    extra['remaining'].append(dict(code='second', status='UNKNOWN',
        statement='Additional unconfirmed inequality', evidence=extra['remaining'][0]['evidence']))
    new = dag.prepared(case, joint_reading.inspect(case, extra))
    assert 'coding_seed' not in continuation(append(case, '0 failed, 1 passed'), case, new)


@pytest.mark.parametrize('kind', ['dag','iv'])
def test_declined_after_supplement_never_submits_a_proof(kind):
    provider = Provider()
    case, _, ctx = start(kind, provider)
    report = project.direct_then_verify(case, provider, population_ate=True, clarification_handoff=ctx)
    sheet = report['condition_review']
    choices = {x['code']:'ADOPTED' for x in sheet['items']}
    choices[next(iter(choices))] = 'DECLINED'
    out = workflow.complete(case, report, dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                                               decisions=choices))
    assert out['joint_entry']['reason_code'] == 'REVIEW_PREMISE_DECLINED'
    assert not out.get('proof') and not out['estimation_handoff_allowed']
    assert provider.stages == ['joint_code_read','joint_code_audit']


def test_transport_failure_does_not_start_a_second_read():
    provider = Provider()
    case, _, context = start('dag', provider)
    calls = []

    def interrupted(payload, stage):
        calls.append(stage)
        if stage == 'joint_code_audit':
            raise TimeoutError()
        return provider(payload, stage)

    with pytest.raises(TimeoutError):
        project.direct_then_verify(case, interrupted, population_ate=True, clarification_handoff=context)
    assert calls == ['joint_code_read','joint_code_audit']


def test_replacing_an_attachment_or_adding_a_design_is_not_a_code_update():
    case, old = pending('iv')
    now = append(case, 'I volunteered for the intervention.')
    assert 'coding_seed' not in continuation(now, case, old)
    replacement = deepcopy(append(case, '0 not employed, 1 employed'))
    replacement['sources'][0]['text'] += ' Only one workplace is covered.'
    assert continuation(replacement, case, old) is None


@pytest.mark.parametrize('kind', ['iv', 'dag'])
def test_audit_guidance_distinguishes_missing_code_from_disputed_target(kind):
    case, report = pending(kind)
    from cfm_id_llm import iv_source_reading, joint_reading
    reader = iv_source_reading if kind == 'iv' else joint_reading
    entry = report['joint_entry']
    reading = entry['reading']
    body = json.loads(reader.audit_request(case, reading)['user_prompt'])
    assert 'coding_scope' in body['fields']['target_scope_crosscheck']
    # A real scope objection must still be respected, even for a known coding gap.
    audit = deepcopy(entry['audit'])
    finding = next(f for f in audit['findings'] if f['field'] == 'target_scope_crosscheck')
    finding.update(verdict='NEEDS_CLARIFICATION', question='Which population?')
    updated = reader.check_audit(case, reading, audit)
    assert any(f['verdict'] == 'NEEDS_CLARIFICATION' for f in updated['findings'])
    entry['audit'] = audit
    assert continuation(append(case, '0 does not occur, 1 occurs'), case, report) is None


def mirrored_target(*, quote='Y takes values 0 and 1. The event code is unspecified.',
                    label='outcome_encoding', conflict=None):
    case, report = pending('dag')
    case['sources'].append(dict(source_id='dictionary', kind='OTHER', text=quote))
    reading = deepcopy(report['joint_entry']['reading'])
    target = reading['dag_target']['value']
    target['context'] = 'Trial cohort. The event code for Y is not known yet.'
    target['outcome_event'] = {'Y': conflict or reading['requested_probability']['value']['event']['Y']}
    reading['remaining'][0].update(code=label, statement='Which value for Y means employed?',
                                  evidence=[dict(source_id='dictionary', quote=quote)])
    return case, dag.prepared(case, reading)


def test_cited_domain_can_supply_digits_missing_from_a_paraphrase():
    case, report = mirrored_target()
    before = deepcopy(report)
    model = Provider(event='0')
    revised = append(case, model.text)
    context = continuation(revised, case, report)
    out = project.direct_then_verify(revised, model, population_ate=True, clarification_handoff=context)
    assert model.stages == ['joint_code_read', 'joint_code_audit']
    reading = out['joint_entry']['reading']
    target = reading['dag_target']['value']
    assert target['outcome_event'] == reading['requested_probability']['value']['event'] == {'Y':'0'}
    assert model.text in target['context'] and 'Trial cohort' in target['context']
    for key in ('period', 'treatments', 'outcome', 'conditioned_on', 'intervention_values'):
        assert target[key] == before['joint_entry']['reading']['dag_target']['value'][key]
    assert reading['dag_target']['evidence'][-1]['source_id'] == 'user_reply_unit'
    assert report == before and not out.get('scientific_approval')


@pytest.mark.parametrize('params', [
    {'quote':'Z takes values 0 and 1. Y is a different variable.'},
    {'quote':'Z takes values 0 and 1; Y is a different variable.'},
    {'quote':'OtherY takes values 0 and 1.'}, {'quote':'Y is a response.'},
    {'conflict':'1'}, {'conflict':'another event'}, {'label':'unresolved_order'},
])
def test_no_code_reuse_for_other_variables_restrictions_or_conflicting_target(params):
    case, old = mirrored_target(**params)
    revised = append(case, '0 not employed, 1 employed')
    assert 'coding_seed' not in continuation(revised, case, old)


def test_independent_audit_must_cite_the_mirrored_event():
    case, old = mirrored_target()
    model = Provider()
    def missing_target_citation(request, stage):
        result = model(request, stage)
        if stage == 'joint_code_audit':
            finding = next(f for f in result['findings'] if f['field'] == 'dag_target')
            finding['evidence'] = [e for e in finding['evidence'] if e['source_id'] != 'user_reply_unit']
        return result
    now = append(case, model.text)
    with pytest.raises(ReadAll):
        project.direct_then_verify(now, missing_target_citation, population_ate=True,
                                   clarification_handoff=continuation(now, case, old))
    assert model.stages[-1] == 'direct_draft'


def test_iv_previous_description_is_preserved_and_dated_without_touching_other_fields():
    case, report = pending('iv')
    data = deepcopy(report['joint_entry']['reading'])
    text = 'The original export does not explain the outcome labels.'
    data['material_notes'] = [dict(kind='DATA_DESCRIPTION', statement=text, evidence=data['study']['evidence']),
                              dict(kind='OUTPUT_REQUEST', statement='Formula only', evidence=data['study']['evidence'])]
    old = iv.prepared(case, data)
    old.update(draft=report['draft'], draft_sha256=report['draft_sha256'])
    old['joint_entry']['input_diagnostics'] = [dict(field='study', cause='MISSING_IN_SOURCE')]
    model = Provider()
    now = append(case, model.text)
    out = project.direct_then_verify(now, model, population_ate=True, clarification_handoff=continuation(now, case, old))
    revised = out['joint_entry']['reading']
    assert text in revised['material_notes'][0]['statement'] and model.text in revised['material_notes'][0]['statement']
    assert revised['material_notes'][1] == data['material_notes'][1]
    assert revised['conditions'] == data['conditions'] and revised['target'] == data['target']
    assert revised['material_notes'][0]['evidence'][-1]['source_id'] == 'user_reply_unit'


def test_prior_business_description_is_dated_but_never_rewritten():
    case, report = pending('dag')
    data = deepcopy(report['joint_entry']['reading'])
    previous = 'All registered patients. The code for recovery was not provided.'
    data['dag_target']['value']['context'] = previous
    old = dag.prepared(case, data)
    model = Provider()
    now = append(case, model.text)

    def respond(request, stage):
        answer = model(request, stage)
        if stage == 'joint_code_read':
            body = json.loads(request['user_prompt'])
            assert body['previous_gap']['prior_contexts']['dag_target'] == previous
            answer['prior_context_notes'] = ['dag_target']
        return answer

    out = project.direct_then_verify(now, respond, population_ate=True, clarification_handoff=continuation(now, case, old))
    target = out['joint_entry']['reading']['dag_target']['value']
    assert previous in target['context'] and model.text in target['context']
    assert old['joint_entry']['reading']['dag_target']['value']['context'] == previous
    assert out['joint_entry']['reading']['requested_probability']['value']['context'] == 'Follow-up'
    assert out['joint_entry']['state'] == 'REVIEW_REQUIRED'


def test_context_marker_cannot_select_a_condition_or_supply_replacement_text():
    model = Provider()
    now, old, ctx = start('dag', model)
    def illegal(request, stage):
        answer = model(request, stage)
        if stage == 'joint_code_read':
            answer['prior_context_notes'] = ['conditions.0', 'Change group']
        return answer
    with pytest.raises(ReadAll):
        project.direct_then_verify(now, illegal, population_ate=True, clarification_handoff=ctx)
    assert model.stages == ['joint_code_read', 'direct_draft']


def pending_event_without_note(value='employed, coding unknown'):
    case, first = pending('dag')
    reading = deepcopy(first['joint_entry']['reading'])
    reading['requested_probability']['value']['event']['Y'] = value
    reading['remaining'] = []
    return case, reading, dag.prepared(case, reading)


def _unresolved_group(fields, response):
    from cfm_id_llm.target_data_scope import VERSION
    response.update(target_data_scope_version=VERSION, target_data_scope=dict(
        population='UNKNOWN', outcome='SAME', period='SAME', setting='SAME',
        target_evidence=fields['dag_target']['evidence'],
        data_evidence=fields['dag_information']['evidence']))
    return response


def _two_questions(reverse=False):
    case, s, original = pending_event_without_note()
    s['dag_information']['value']['matches_target'] = None
    rows = [dict(field=k, cause='MISSING_IN_SOURCE', evidence=[], reason='Not given', question=q)
            for k, q in [('dag_information', 'Who is in the table?'),
                         ('requested_probability', 'Which value means employed?')]]
    if reverse:
        rows.reverse()

    def read(request, stage):
        if stage == 'joint_source_read':
            return s
        b = json.loads(request['user_prompt'])
        if stage == 'joint_source_audit':
            reply = deepcopy(original['joint_entry']['audit'])
            reply['binding'] = b['input_binding']
            return _unresolved_group(b['fields'], reply)
        assert stage == 'joint_gap_review' and set(b['gaps']) == {r['field'] for r in rows}
        return dict(binding=b['binding'], scientific_approval=False, findings=rows)
    asked = workflow.prepare(case, original, read)
    assert len(asked['clarification_questions']) == 2
    return case, asked


class PartialReply(Provider):
    def __call__(self, request, stage):
        response = super().__call__(request, stage)
        body = json.loads(request['user_prompt'])
        if stage == 'joint_code_read':
            assert body['previous_question'] == 'Which value means employed?'
            return response
        pending = body['remaining_gaps']
        from cfm_id_llm.joint_reading import SOURCE_INTERPRETATION
        assert request['system_prompt'].count(SOURCE_INTERPRETATION) == 1
        assert list(pending['gaps']) == ['dag_information']
        assert 'remaining_gap_review' in body['output_schema']['required']
        _unresolved_group(body['fields'], response)
        check = response['coding_check']
        check.pop('outcome_coding_only')
        check.update(scope_in_reply='SPECIFIED_OR_CHANGED' if self.fault == 'scope' else 'NO_SCOPE_INFORMATION',
                     other_changes='OTHER_CONTENT' if self.fault == 'other' else 'NONE',
                     outcome_mapping=('MISSING_CONFLICTING_OR_LIMITED' if self.fault == 'limited'
                                      else 'BOTH_EXPLICIT_SAME_VARIABLE'))
        if self.fault == 'population':
            response['target_data_scope']['population'] = 'DIFFERENT'
        if self.fault == 'swap':
            response['target_data_scope'].update(population='SAME_GROUP', period='UNKNOWN')
        if self.fault != 'no_gap_check':
            response['remaining_gap_review'] = dict(
                binding='old' if self.fault == 'stale_gap' else pending['binding'],
                scientific_approval=False, findings=[dict(
                    field='requested_probability' if self.fault == 'wrong_gap' else 'dag_information',
                    cause='SOURCE_CONFLICT' if self.fault == 'conflict' else 'MISSING_IN_SOURCE',
                    reason='Coverage still unknown', evidence=body['fields']['dag_information']['evidence'],
                    question='Who is in the table?')])
        return response


@pytest.mark.parametrize('reverse,event', [(True, '0'), (False, '1')])
def test_partial_reply_keeps_source_checked_gap_without_inheriting_decisions(reverse, event):
    from cfm_id_llm import source_revision
    case, asked = _two_questions(reverse)
    model = PartialReply(event)
    now = append(case, model.text)
    h = continuation(now, case, asked)
    out = project.direct_then_verify(now, model, population_ate=True, clarification_handoff=h)
    assert model.stages == ['joint_code_read', 'joint_code_audit']
    assert out['clarification_questions'] == ['Who is in the table?']
    assert not out.get('condition_review') and not out.get('proof')
    assert not out['estimation_handoff_allowed'] and not out['scientific_approval']
    source_revision.validate(now, out)
    e = out['joint_entry']
    assert e['state'] == 'NEEDS_INPUT'
    assert e['reading']['requested_probability']['value']['event'] == {'Y': event}
    assert e['reading']['dag_information'] == asked['joint_entry']['reading']['dag_information']
    assert e['reading']['conditions'] == asked['joint_entry']['reading']['conditions']
    assert 'unknown' in asked['joint_entry']['reading']['requested_probability']['value']['event']['Y']
    nxt = append(deepcopy(now), 'It covers a different group.')
    nxt['sources'][-1]['source_id'] = 'user_reply_group'
    assert continuation(nxt, now, out)['scientific_approval'] is False
    for field, value in [('clarification_questions', ['Changed']), ('condition_review', {}),
                         ('scientific_approval', True), ('proof', {'tampered': True})]:
        bad = dict(out, **{field:value})
        with pytest.raises(ValueError, match='STUDY_REVISION_CHANGED'):
            source_revision.validate(now, bad)
        assert continuation(nxt, now, bad) is None


@pytest.mark.parametrize('fault', ['no_gap_check','stale_gap','wrong_gap','conflict','population',
                                   'scope','extra','other','limited','swap'])
def test_partial_reply_never_accepts_unchecked_gaps_or_other_changes(fault):
    case, asked = _two_questions()
    model = PartialReply(fault=fault)
    now = append(case, model.text)
    with pytest.raises(ReadAll):
        project.direct_then_verify(now, model, population_ate=True, clarification_handoff=continuation(now,case,asked))


def test_stale_or_ambiguous_question_history_does_not_enable_a_partial_update():
    case, asked = _two_questions()
    now = append(case, Provider().text)
    for stale in [dict(asked, clarification_questions=['Wrong question?', 'Which value means employed?']),
                  dict(asked, clarification_questions=['One?', 'One?'])]:
        assert not continuation(now,case,stale).get('coding_seed')
    asked['joint_entry']['gap_reviews'][-1]['binding'] = 'stale'
    assert not continuation(now,case,asked).get('coding_seed')


def test_binary_event_cannot_reach_review_just_because_other_gaps_are_empty():
    case, reading, plan = pending_event_without_note()
    assert plan['joint_entry']['reason_code'] == 'DAG_EVENT_CODING_REQUIRED'
    assert list(workflow.proposed_gaps(plan)) == ['requested_probability']
    assert not plan.get('condition_review') and not plan.get('proof')
    model = Provider()
    revised = append(case, model.text)
    assert 'coding_seed' not in continuation(revised, case, plan)
    stages = []
    def source_check(req, stage):
        stages.append(stage)
        if stage == 'joint_source_read':
            return reading
        if stage == 'joint_source_audit':
            return plan['joint_entry']['audit']
        assert stage == 'joint_gap_review'
        body = json.loads(req['user_prompt'])
        assert set(body['gaps']) == {'requested_probability'}
        return dict(binding=body['binding'], scientific_approval=False, findings=[
            dict(field='requested_probability', cause='MISSING_IN_SOURCE', evidence=[],
                 reason='No outcome code in the original sources.', question='Which value means employed?')])
    asked = workflow.prepare(case, plan, source_check)
    assert stages == ['joint_source_read', 'joint_source_audit', 'joint_gap_review']
    assert asked['clarification_questions'] == ['Which value means employed?']
    h = continuation(revised, case, asked)
    assert h['scientific_approval'] is False and h.get('coding_seed')
    out = project.direct_then_verify(revised, model, population_ate=True, clarification_handoff=h)
    assert out['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert out['joint_entry']['reading']['requested_probability']['value']['event'] == {'Y':'1'}
    assert model.stages == ['joint_code_read', 'joint_code_audit']
    changed = deepcopy(asked)
    changed['joint_entry']['input_diagnostics'][0]['cause'] = 'SOURCE_CONFLICT'
    assert not continuation(revised, case, changed).get('coding_seed')


@pytest.mark.parametrize('code', ['0','1'])
def test_resolved_event_or_distribution_only_does_not_trigger_coding_question(code):
    case, reading, ready = pending_event_without_note(code)
    assert not ready.get('clarification_questions')
    assert ready['joint_entry']['state'] == 'REVIEW_REQUIRED'
    del reading['requested_probability']
    assert dag.prepared(case, reading)['joint_entry']['state'] == 'REVIEW_REQUIRED'


def test_disputed_mirrored_code_not_silently_overwritten_or_reviewed():
    case, reading, ready = pending_event_without_note('1')
    reading['dag_target']['value']['outcome_event'] = {'Y':'0'}
    stopped = dag.prepared(case, reading)
    assert stopped['joint_entry']['state'] == 'NEEDS_INPUT'
    assert not stopped.get('proof') and not stopped.get('condition_review')
    h = continuation(append(case, '0 employed and 1 not employed'), case, stopped)
    assert not h.get('coding_seed')
