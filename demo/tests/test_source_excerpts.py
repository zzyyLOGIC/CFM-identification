"""A literal name is not a scientific conclusion."""
import json
from copy import deepcopy

import pytest

from cfm_id import iv_natural_entry as entry
from cfm_id_llm import iv_source_reading as reader, source_excerpts, source_field_repair
from cfm_id_llm.compact_study import digest
from demo.tests.test_iv_natural_entry import fixture, finish


def current():
    case, wire = fixture()
    case['business_question']='What is the effect of a Visit?'
    wire['target']['value']['description']='Effect of a Visit'
    case['sources'][0]['text'] += '\nSpring intake\nMail,Visit,Placed\n入职前确定的范围'
    wire['study']['evidence'] = [dict(source_id='s#L'+str(i)) for i in (2, 3, 4)]
    wire['study']['value'].update(context='Spring intake\n入职前确定的范围',
        instrument='Mail', treatment='Visit', outcome='Placed', outcome_event_code=1,
        binary_coding_complete=dict(instrument=True, treatment=True, outcome=True))
    return case, wire


@pytest.mark.parametrize('field,wording', [
    ('context','Spring intake\nFree coaching'), ('context','培训参加的效果'),
    ('instrument','Mail offering free advice'), ('outcome','Place'), ('treatment','visit')])
def test_repair_only_uncited_wording_without_rearranging_arms(field, wording):
    case, wire = current()
    original = deepcopy(wire)
    wire['study']['value'][field] = wording
    with pytest.raises(source_excerpts.UncitedExcerpt) as info:
        source_excerpts.check(reader.inspect_current(case,wire), reader.SOURCE_EXCERPTS)
    findings = source_field_repair.contract_findings(info.value, wire)
    plan = source_field_repair.request(case, reader, wire, findings)
    path = 'study.value.' + field
    assert plan['paths'] == [path]
    change = dict(binding=plan['binding'], updates={path:original['study']['value'][field]})
    assert source_field_repair.apply(plan,change) == original
    change['updates']['conditions'] = []
    with pytest.raises(ValueError, match='PATHS_CHANGED'):
        source_field_repair.apply(plan,change)


@pytest.mark.parametrize('fault',['none','extra','swapped','stale','refused'])
def test_live_excerpt_check_precedes_but_never_replaces_the_audit(fault):
    case, wire = current()
    stage_log = []
    if fault == 'extra':
        wire['study']['value']['context'] = 'Postal reminders for training'
    if fault == 'swapped':
        wire['study']['value'].update(instrument='Visit', treatment='Mail')
    if fault == 'refused':
        next(c for c in wire['conditions'] if c['code']=='exclusion_restriction')['status']='NOT_ADOPTED'

    def call(request, stage):
        stage_log.append(stage)
        body = json.loads(request['user_prompt'])
        if stage == 'joint_source_read':
            return wire
        if stage == 'joint_source_read_retry1':
            path = 'study.value.context'
            if fault == 'swapped':
                return dict(binding=body['repair_binding'],updates={'study':wire['study']})
            assert list(body['output_schema']['properties']['updates']['properties']) == [path]
            return dict(binding=body['repair_binding'],updates={path:'Spring intake'})
        assert 'audit' in stage
        path=next(k for k,v in body['fields'].items() if v.get('code')=='consistency_and_binary_outcome')
        return dict(binding='bad' if fault=='stale' else body['input_binding'],
            iv_premises={'version':reader.PREMISE_CHECKS.version,path:'BINARY_OUTCOME_UNDER_ACTUAL_VALUES'},
            intervention_review=dict(version='intervention-review/1',requested='Visit',recorded='Visit',
                                     record_ref='s#L3',proposed='Visit',relation='SAME_ACTION',link_ref=None),
            scientific_approval=False,findings=[dict(field=k,reason='Checked each role.',
            verdict='READING_ERROR' if fault=='swapped' and k=='study' else 'MATCH',
            evidence=v.get('evidence',[]), question=None) for k,v in body['fields'].items()])

    report = entry.prepare(case,dict(version='test',draft={},draft_sha256=digest({}),checks=[]),call)
    assert not report.get('backend_called')
    if fault in ('none','extra'):
        assert report['joint_entry']['state']=='REVIEW_REQUIRED'
        assert stage_log == (['joint_source_read','joint_source_read_retry1','joint_source_audit_retry1']
            if fault=='extra' else ['joint_source_read','joint_source_audit'])
        assert finish(case,report['joint_entry']['reading'])['independent_replay']
    else:
        assert report['joint_entry']['state'] in ('READING_RECHECK_REQUIRED','UNSUPPORTED')
        if fault == 'stale':
            assert stage_log == ['joint_source_read','joint_source_audit','joint_audit_format_retry']
        if fault == 'refused':
            assert report['joint_entry']['state']=='UNSUPPORTED'
            assert stage_log == ['joint_source_read','joint_source_audit']


def test_unknown_role_stays_empty_and_saved_readings_still_replay():
    case, wire = current()
    wire['study']['value']['context'] = ''
    reading=reader.inspect_current(case, wire)
    source_excerpts.check(reading, reader.SOURCE_EXCERPTS)
    assert reading['study']['value']['context']==''
    case, archived = fixture()
    assert finish(case, archived)['independent_replay']


def test_legacy_excerpts_can_only_survive_an_unchanged_verified_prefix():
    case, wire = fixture()
    prior = reader.inspect(case, wire)
    resumed = deepcopy(prior)
    resumed['study']['evidence'].append(dict(source_id='reply',quote='Additional encoding'))
    source_excerpts.check(resumed,reader.SOURCE_EXCERPTS,audited_prior=prior)
    for field in ('instrument','context'):
        forged = deepcopy(resumed)
        forged['study']['value'][field]='Added by the reader'
        with pytest.raises(source_excerpts.UncitedExcerpt,match=field):
            source_excerpts.check(forged,reader.SOURCE_EXCERPTS,audited_prior=prior)
    resumed['study']['evidence'].pop(0)
    with pytest.raises(source_excerpts.UncitedExcerpt):
        source_excerpts.check(resumed,reader.SOURCE_EXCERPTS,audited_prior=prior)
