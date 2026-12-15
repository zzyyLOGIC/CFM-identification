"""Cross-check the requested, measured and proposed intervention on both IV routes."""
from copy import deepcopy
import json

import pytest

from cfm_id import iv_natural_entry as entry, joint_natural_entry as workflow
from cfm_id_llm import intervention_alignment as actions, iv_source_reading as reader
from cfm_id_llm.compact_study import digest
from demo.tests.test_iv_natural_entry import fixture, action_audit, prepared


def example(kind='LATE', sample=False, question='activating', proposed='ordering',
            relation='SAME_ACTION', note=None, reply=False):
    case, wire = fixture(kind)
    case.update(business_question=f'Does {question} change demand?',response_language='en')
    case['sources'][0]['text']+='\nOrdered records ordering the device.'
    if note:
        if reply:
            case['sources'].append(dict(source_id='user_reply_1',text=note,kind='OTHER'))
        else:
            case['sources'][0]['text']+='\n'+note
    wire['study']['value']['treatment']='Ordered'
    wire['study']['value']['binary_coding']['treatment']='1 ordered, 0 did not order'
    wire['target']['value']['description']=f'Difference for {proposed} vs no action'
    if sample:
        wire['information']['value'].update(kind='FINITE_SAMPLE',cells=[],same_scope=True,jointly_observed=True)
        wire['conditions'].append(dict(code='positive_first_stage',statement='Positive population first stage',
                                       status='ADOPTED',evidence=wire['family']['evidence']))
    r = prepared(case,wire)
    s = r['joint_entry']['reading']
    raw = dict(r['joint_entry']['audit'],intervention_review=dict(version=actions.VERSION,
               requested=question,recorded='Ordered',record_ref='s#L2',proposed=proposed,relation=relation,
               link_ref=('user_reply_1#L1' if reply else 's#L3') if note else None))
    return case,s,raw


def plan(case,s,raw):
    audit=reader.check_audit(case,s,raw)
    return entry.plan(case,workflow.base(dict(draft={},draft_sha256=digest({}),checks=[]),case,s,audit))


@pytest.mark.parametrize('kind',['LATE','ATE'])
@pytest.mark.parametrize('sample',[True,False])
def test_even_two_agreeing_paraphrases_cannot_replace_the_action(kind,sample):
    case,s,a=example(kind,sample)
    assert all(f['verdict']=='MATCH' for f in a['findings'])
    r=plan(case,s,a)
    assert r['joint_entry']['state']=='NEEDS_INPUT'
    assert len(r['clarification_questions'])==1 and 'Ordered' in r['clarification_questions'][0]
    assert not r.get('condition_review') and not r['backend_called']
    assert 'problem' not in r['joint_entry']


@pytest.mark.parametrize('phrase,expected',[
    ('Activating means ordering the device.',True),
    ('Activating and ordering are different.',False),
    ('Activating does not mean ordering.',False),
    ('The file covers ordering and activating.',False),
    ('Receiving a device means ordering it.',False)])
def test_no_bridge_by_cooccurrence_or_negation(phrase,expected):
    r=plan(*example(relation='EXPLICIT_DEFINITION',note=phrase))
    assert bool(r.get('condition_review')) == expected


def test_known_mismatch_stops_without_approval_or_another_question():
    r=plan(*example(proposed='activating',relation='DIFFERENT',note='Orders are recorded. Activation is not tracked.'))
    assert r['joint_entry']['reason_code']=='RECORDED_TREATMENT_DIFFERS'
    assert not r.get('condition_review') and not r['clarification_questions'] and not r['backend_called']


@pytest.mark.parametrize('question,proposed',[('ordering','ordering'),('ordering','activating')])
def test_solver_link_is_checked_even_when_question_and_column_agree(question,proposed):
    r=plan(*example(question=question,proposed=proposed))
    assert bool(r.get('condition_review'))==(proposed==question)


def test_reply_selects_measured_act_and_binds_confirmation_and_replay():
    case,s,a=example(relation='EXPLICIT_DEFINITION',note='I mean ordering versus not ordering.',reply=True)
    r=plan(case,s,a)
    sheet=r['condition_review']
    assert 'Ordered' in sheet['items'][0]['quote']
    decision=dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={i['code']:'ADOPTED' for i in sheet['items']})
    out=entry.complete(case,r,decision)
    assert out['independent_replay'] and workflow.replay(case,out['draft'],out)
    changed=deepcopy(out)
    changed['joint_entry']['intervention_alignment']['calculation']['field']='Activated'
    assert not workflow.replay(case,out['draft'],changed)
    changed=deepcopy(r)
    changed['joint_entry']['audit'][actions.KEY]['relation']='UNRESOLVED'
    with pytest.raises(ValueError):
        entry.complete(case,changed,decision)
    no=plan(*example(relation='EXPLICIT_DEFINITION',note='1 means a delay and 0 means on time.',reply=True))
    assert not no.get('condition_review')


@pytest.mark.parametrize('key,value',[('requested','ordering'),('recorded','activation'),
                                       ('record_ref','s#L7'),('proposed','order'),('link_ref','missing')])
def test_each_span_must_exist_in_its_own_source(key,value):
    case,s,a=example()
    a[actions.KEY][key]=value
    with pytest.raises(ValueError,match='INTERVENTION'):
        plan(case,s,a)


def test_new_audits_require_receipt_old_bound_audits_still_replay():
    from demo.tests.test_record_scope import reading_and_audit
    case,s,raw,_=reading_and_audit()
    schema=json.loads(reader.audit_request(case,s)['user_prompt'])['output_schema']
    assert actions.KEY in schema['required']
    raw.pop(actions.KEY)
    assert actions.KEY not in reader.check_audit(case,s,raw)
    with pytest.raises(ValueError,match='INTERVENTION_REVIEW_REQUIRED'):
        reader.check_audit_current(case,s,raw)
    raw[actions.KEY]=action_audit()
    assert actions.compare(case,s,reader.check_audit_current(case,s,raw))['status']=='ALIGNED'


@pytest.mark.parametrize('a,b,expected',[('using','used',True),('renewing','renewed',True),
    ('installing','installation',True),('opting in','opting out',False),('opened','reopened',False),
    ('参加','参加',True),('申请','领取',False)])
def test_action_forms(a,b,expected):
    assert actions._same(a,b) is expected


@pytest.mark.parametrize('record,field,code,target,ok',[
    ('locker use','Locker','1 used the locker, 0 did not use the locker','using the parcel locker',True),
    ('locker use','Locker','1 used the locker','using the office locker',False),
    ('locker use','Locker','1 reserved a locker','using the parcel locker',False),
    ('locker use','Locker','1 did not use the locker','using the parcel locker',False),
    ('locker use','Locker','1 used a locker','using the shuttle and locker',False),
    ('locker use','Station','1 used a locker','using the parcel locker',False),
    ('locker reservation','Locker','1 used a locker','using the parcel locker',False)])
def test_object_first_needs_matching_verb_field_and_object(record,field,code,target,ok):
    row=actions.Review(**dict(action_audit(),requested='using',proposed='using',recorded=record))
    match=actions._object_first_match(row,'Does using our parcel locker help?',target,field,code)
    assert match is ok


def test_object_match_does_not_override_an_explicit_disagreement():
    for relation in ('UNRESOLVED','DIFFERENT'):
        row=actions.Review(**dict(action_audit(),requested='testing',proposed='test',
                                  recorded='filter test',relation=relation))
        assert not actions._object_first_match(row,'Does testing a filter help?',
            'test the filter','Filter','1 tested a filter')


def reviewed_discrepancy():
    case,s,_=example(proposed='activating',relation='DIFFERENT',
                     note='Orders were recorded. Activation was not tracked.')
    # The study's descriptive context is separate from the paired source lines.
    case['sources'][0]['text']+='\nOther agencies could participate.'
    ev=lambda key:dict(source_id=key,quote=actions.source.sources(case)[key])
    s['study']['evidence']=[ev('s#L2'),ev('s#L4')]
    s['target']['evidence']=[ev('question#L1'),ev('s#L2'),ev('s#L3')]
    s['information']['evidence']=[ev('s#L2'),ev('s#L3')]
    s=reader.inspect(case,s)
    findings=[dict(field=k,verdict='MATCH',reason='checked against source',question=None,
                   evidence=row.get('evidence',[])) for k,row in reader.fields(s).items()]
    next(f for f in findings if f['field']=='coverage').update(
        verdict='READING_ERROR',reason='The description omits a detail.',evidence=[ev('s#L4')])
    audit=reader.check_audit(case,s,dict(binding=reader.binding(case,s),scientific_approval=False,
        findings=findings,intervention_review=dict(version=actions.VERSION,requested='activating',
        recorded='Ordered',record_ref='s#L2',proposed='activating',relation='DIFFERENT',link_ref='s#L3')))
    return case,s,audit


def test_coverage_only_stop_never_builds_a_problem():
    case,s,a=reviewed_discrepancy()
    reason,message,info=entry.audited_exclusion(case,s,a)
    assert reason=='RECORDED_TREATMENT_DIFFERS' and 'Ordered' in message
    assert info['intervention_alignment']['status']=='DIFFERENT' and 'problem' not in info
    assert next(f['verdict'] for f in a['findings'] if f['field']=='coverage')=='READING_ERROR'


@pytest.mark.parametrize('conflict',['target','study','information','target_scope_crosscheck',
                                     'other_source','shared_span','uncited','same','unstated'])
def test_disputed_or_uncited_measurements_do_not_skip_review(conflict):
    case,s,a=reviewed_discrepancy()
    rows={r['field']:r for r in a['findings']}
    if conflict in rows:
        rows[conflict]['verdict']='READING_ERROR'
    elif conflict=='shared_span':
        rows['coverage']['evidence']=s['information']['evidence']
    elif conflict=='other_source':
        rows['coverage']['evidence']=[dict(source_id='new#L1',quote='Another set of records')]
    elif conflict=='uncited':
        rows['information']['evidence']=[]
    else:
        a[actions.KEY]['relation']='SAME_ACTION' if conflict=='same' else 'UNRESOLVED'
    assert entry.audited_exclusion(case,s,a) is None


def unmatched_log():
    case,s,a=reviewed_discrepancy()
    s['study']['value']['binary_coding_complete']=dict(instrument=True,treatment=False,outcome=True)
    s['information']['value'].update(kind='OTHER',cells=[],complete=False,same_scope=False)
    findings={f['field']:f for f in a['findings']}
    for key in ('conditions.1','coverage'):
        findings[key].update(verdict='READING_ERROR',reason='An unresolved premise.',
                             evidence=s['target']['evidence'][1:])
    a['binding']=reader.binding(case,s)
    return case,s,a


def test_unavailable_action_has_a_specific_stop_even_with_separate_premise_dispute():
    c,s,a=unmatched_log()
    saved=deepcopy((s,a))
    reason,message,diagnostic=entry.audited_exclusion(c,s,a)
    assert reason=='RECORDED_TREATMENT_DIFFERS'
    assert 'activating' in message and 'Ordered' in message
    assert diagnostic['intervention_alignment']['status']=='DIFFERENT'
    issue,=diagnostic['input_diagnostics']
    assert issue['requested']=='activating' and issue['recorded']=='Ordered'
    assert issue['unverified_fields']==['conditions.1','coverage'] and not issue['question']
    assert [r['source_id'] for r in issue['evidence']]==['s#L2','s#L3']
    assert all(r['quote']==actions.source.sources(c)[r['source_id']] for r in issue['evidence'])
    assert 'problem' not in diagnostic and (s,a)==saved


@pytest.mark.parametrize('fault',['law','cells','known','no_header','wrong_link','proposed','record',
                                  'dispute','alternate','same','question','unverified'])
def test_ancillary_objection_cannot_be_used_to_hide_measurement_doubt(fault):
    c,s,a=unmatched_log()
    rows={f['field']:f for f in a['findings']}
    if fault=='law':s['information']['value']['kind']='FINITE_SAMPLE'
    if fault=='cells':s['information']['value']['cells']=[{}]
    if fault=='known':s['study']['value']['binary_coding_complete']['treatment']=True
    if fault=='no_header':rows['information']['evidence']=s['target']['evidence'][2:]
    if fault=='wrong_link':a[actions.KEY]['link_ref']='s#L4'
    if fault=='proposed':a[actions.KEY]['proposed']='ordering'
    if fault=='record':a[actions.KEY]['recorded']='unknown'
    if fault=='dispute':rows['information']['verdict']='READING_ERROR'
    if fault=='alternate':rows['coverage']['evidence']=s['study']['evidence']
    if fault=='same':a[actions.KEY]['relation']='SAME_ACTION'
    if fault=='question':rows['target_scope_crosscheck']['evidence']=s['target']['evidence'][1:]
    if fault=='unverified':rows['target']['verdict']='NEEDS_CLARIFICATION'
    assert entry.audited_exclusion(c,s,a) is None
