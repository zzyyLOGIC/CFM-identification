"""Explicit inputs must survive extraction, independently of the model's answer."""
from copy import deepcopy
import json

import pytest

from cfm_id_llm import (joint_reading, local_bundle_reading as local, network_premises,
                        source_field_repair, study_declarations as declarations)
from demo.backend.study_choices import append_choices
from demo.tests.test_information_scope_audit import source_audit
from demo.tests.test_local_bundle_entry import fixture


@pytest.mark.parametrize('question', ['Which locations should open?', '哪些网点应开放？'])
@pytest.mark.parametrize('codes', [['finite_means'], ['consistency'],
                                    ['finite_means', 'consistency'], ['consistency', 'finite_means']])
def test_only_unchanged_source_lines_are_indexed(question, codes):
    case = dict(business_question=question, sources=[])
    append_choices(case, [])
    assert not declarations.selected_lines(case)
    append_choices(case, codes)
    original = deepcopy(case)
    refs = declarations.selected_lines(case)
    assert list(refs) == codes
    lines = joint_reading.sources(case)
    for i, code in enumerate(codes, 2):
        assert refs[code] == f'user_input_assumptions#L{i}'
        assert lines[refs[code]] == case['sources'][0]['text'].splitlines()[i-1]
    assert case == original
    for key in ('kind', 'text', 'label', 'source_id'):
        changed = deepcopy(case)
        changed['sources'][0][key] += ' except in the first month'
        assert not declarations.selected_lines(changed)
    case['sources'] *= 2
    assert not declarations.selected_lines(case)


@pytest.mark.parametrize('code,related', [('consistency','ASSIGNMENT_LOG_ONLY'),
                                           ('finite_means','OUTCOME_DOMAIN_ONLY')])
def test_missed_explicit_condition_repairs_only_that_field_then_requires_a_fresh_audit(tmp_path,code,related):
    case, _, _, wire = fixture(tmp_path)
    idx = next(i for i, c in enumerate(wire['conditions']) if c['code']==code)
    path = f'conditions.{idx}'
    row = wire['conditions'][idx]
    row.update(status='UNKNOWN', covered_nodes=[], all_assignments=None)
    before = local.inspect(case,wire)
    old = source_audit(case,before)
    old['network_premises'][path] = related
    assert local.check_audit_current(case,before,old) == old
    append_choices(case,[code])
    reading = local.inspect(case,wire)
    with pytest.raises(ValueError,match='STALE'):
        local.check_audit_current(case,reading,old)
    raw = source_audit(case,reading)
    raw['network_premises'][path] = related
    checked = local.check_audit_current(case,reading,raw)
    errors = [f for f in checked['findings'] if f['verdict']!='MATCH']
    assert [f['field'] for f in errors] == [path]
    assert errors[0]['verdict']=='READING_ERROR' and errors[0]['question'] is None
    assert 'user_input_assumptions#L2' in errors[0]['reason']
    assert reading['conditions'][idx]['status']=='UNKNOWN' and not checked['scientific_approval']
    assert all(f['verdict']=='MATCH' for f in raw['findings'])
    plan = source_field_repair.request(case, local, wire, errors, reading=reading, audit=checked)
    assert plan['paths']==[path]
    for req in (local.request(case), local.audit_request(case,reading), plan['request']):
        body = json.loads(req['user_prompt'])
        label = body['source_descriptions']['user_input_assumptions']
        assert 'scope=user_input_assumptions#L1' in label and code+'=user_input_assumptions#L2' in label
        assert body['source_catalog']['user_input_assumptions#L2'] in case['sources'][-1]['text']
    amended = deepcopy(wire)
    amended['conditions'][idx].update(status='ADOPTED', covered_nodes=wire['network']['value']['nodes'],
        all_assignments=True, statement=case['sources'][-1]['text'].splitlines()[1],
        evidence=[dict(source_id='user_input_assumptions#L1'),dict(source_id='user_input_assumptions#L2')])
    reread = local.inspect(case,amended)
    with pytest.raises(ValueError,match='STALE'):
        local.check_audit_current(case,reread,checked)
    fresh = local.check_audit_current(case,reread,source_audit(case,reread))
    assert not fresh['scientific_approval'] and all(f['verdict']=='MATCH' for f in fresh['findings'])


@pytest.mark.parametrize('family', [*sorted(network_premises.FAMILIES), 'DAG_JOINT'])
def test_opt_in_cannot_overwrite_limits_refusals_or_conflicts(family):
    case = dict(sources=[], business_question='Which plan?')
    append_choices(case,['consistency'])
    row = dict(code='consistency',status='UNKNOWN')
    audit = dict(findings=[dict(field='conditions.0',verdict='MATCH',question=None)],
                 network_premises={'conditions.0':'NOT_STATED'})
    def run(rows, result=audit):
        reading = dict(family=dict(value=family),conditions=rows)
        return declarations.check_omissions(case,reading,deepcopy(result))
    assert run([row])['findings'][0]['verdict']=='READING_ERROR'
    for change in [dict(code='complete_model'),dict(code='consistency_and_binary_outcome'),
                   dict(code='finite_means'),dict(all_assignments=False),dict(covered_nodes=['a']),
                   dict(local_scope='OBSERVED_CONSISTENCY'),dict(target_indices=[1]),
                   *(dict(status=s) for s in ('NOT_ADOPTED','UNDECIDED','CONTRADICTED','ADOPTED'))]:
        assert run([dict(row,**change)])==audit
    assert run([row,dict(row,status='NOT_ADOPTED')])==audit
    for verdict in ('READING_ERROR','NEEDS_CLARIFICATION'):
        prior=deepcopy(audit)
        prior['findings'][0].update(verdict=verdict,reason='A conflicting exception.')
        assert run([row], prior)==prior


def test_entirely_omitted_condition_can_only_be_appended_with_original_lines(tmp_path):
    case, _, _, wire = fixture(tmp_path)
    append_choices(case, ['consistency','finite_means'])
    row = next(c for c in wire['conditions'] if c['code']=='consistency')
    wire['conditions'].remove(row)
    original = deepcopy(wire)
    reading = local.inspect(case,wire)
    checked = local.check_audit_current(case,reading,source_audit(case,reading))
    errors = [f for f in checked['findings'] if f['verdict']!='MATCH']
    assert [f['field'] for f in errors] == ['coverage']
    plan = source_field_repair.request(case, local, wire, errors, reading=reading, audit=checked)
    assert plan['append_only'] and plan['paths']==['conditions']
    assert plan['declarations']=={'consistency':'user_input_assumptions#L2'}
    data = json.loads(plan['request']['user_prompt'])
    assert data['missing_declaration_lines']==plan['declarations']
    def apply(*rows):
        return source_field_repair.apply(plan,dict(binding=plan['binding'],additions=list(rows)))
    citations = [dict(source_id=f'user_input_assumptions#L{i}') for i in (1,2)]
    addition = dict(row,evidence=citations,statement=case['sources'][-1]['text'].splitlines()[1])
    for wrong in (dict(addition,code='fixed_network'), dict(addition,code='finite_means'),
                  dict(addition,evidence=citations[1:]), row):
        with pytest.raises(ValueError,match='EXACT_MISSING_DECLARATION'):
            apply(wrong)
    with pytest.raises(ValueError):
        apply(addition,dict(addition,statement='Another scope'))
    assert apply()==original
    result=apply(addition)
    assert result==dict(original,conditions=original['conditions']+[addition]) and original==wire
    amended=local.inspect(case,result)
    with pytest.raises(ValueError,match='STALE'):
        local.check_audit_current(case,amended,checked)
    audit=local.check_audit_current(case,amended,source_audit(case,amended))
    assert all(f['verdict']=='MATCH' for f in audit['findings']) and not audit['scientific_approval']


@pytest.mark.parametrize('family,expected', [
    ('BINARY_IV',set()),('NETWORK_JOINT_MEANS',{'consistency'}),('DAG_JOINT',{'consistency'}),
    ('NETWORK_FINITE_POLICY',{'consistency','finite_means'}),
    ('NETWORK_OBSERVATIONAL_POLICY',{'consistency','finite_means'})])
def test_do_not_expand_an_opt_in_into_a_compound_premise(family,expected):
    case=dict(business_question='What changes?',sources=[])
    append_choices(case,['consistency','finite_means'])
    assert set(declarations.missing_lines(case,dict(family=dict(value=family),conditions=[])))==expected


@pytest.mark.parametrize('mode',['unchecked','read','omitted','unchanged','audit_disagrees'])
def test_flow_keeps_the_decision_and_the_independent_audit_separate(tmp_path, mode):
    from cfm_id import local_bundle_entry
    from cfm_id_llm.compact_study import digest
    case, draft, table, wire = fixture(tmp_path)
    index = next(i for i, c in enumerate(wire['conditions']) if c['code']=='consistency')
    condition = wire['conditions'].pop(index)
    if mode!='unchecked':
        append_choices(case,['consistency'])
        condition.update(statement=case['sources'][-1]['text'].splitlines()[1],
                         evidence=[dict(source_id=f'user_input_assumptions#L{i}') for i in (1,2)])
    if mode=='unchecked':
        wire['conditions'].append(dict(condition,status='UNKNOWN',covered_nodes=[],
                                      all_assignments=None,evidence=[],statement=''))
    if mode=='read':
        wire['conditions'].append(condition)
    calls=[]
    def call(request,stage):
        calls.append(stage)
        body=json.loads(request['user_prompt'])
        if stage=='joint_source_read':
            return deepcopy(wire)
        if stage=='joint_source_read_retry1':
            assert body['missing_declaration_lines']=={'consistency':'user_input_assumptions#L2'}
            if mode=='unchanged':
                return dict(binding=body['repair_binding'],additions=[])
            wire['conditions'].append(condition)
            return dict(binding=body['repair_binding'],additions=[condition])
        assert stage in ('joint_source_audit','joint_source_audit_retry1')
        reading=local.inspect(case,wire)
        assert set(body['fields'])==set(local.fields(reading))
        a=source_audit(case,reading)
        if mode=='audit_disagrees' and stage.endswith('retry1'):
            a['network_premises'][f"conditions.{len(wire['conditions'])-1}"]='ASSIGNMENT_LOG_ONLY'
        return a
    report=dict(version='direct-verification/25',draft=draft,draft_sha256=digest(draft),
                checks=[],network_manifest=table.manifest())
    result=local_bundle_entry.prepare(case,report,call)
    expected=['joint_source_read','joint_source_audit']
    if mode not in ('unchecked','read'):
        expected.append('joint_source_read_retry1')
        if mode!='unchanged':
            expected.append('joint_source_audit_retry1')
    assert calls==expected
    assert not result.get('estimation_handoff_allowed') and not result.get('review_record')
    if mode in ('unchanged','audit_disagrees'):
        assert result['joint_entry']['state']=='READING_RECHECK_REQUIRED'
        assert not result.get('condition_review')
    else:
        assert result['joint_entry']['state']=='REVIEW_REQUIRED'
        assert [x['code'] for x in result['condition_review']['items']
                if x.get('requires_choice')]==(['consistency'] if mode=='unchecked' else [])
        assert result['joint_entry']['reading']['targets']==local.inspect(case,wire)['targets']


def test_combined_network_reader_and_auditor_share_the_same_opt_in(tmp_path,monkeypatch):
    from cfm_id import project
    from cfm_id_llm import combined_network, network_source_route
    from demo.tests.test_combined_network_reads import _wire
    from demo.tests.test_network_clarification import audit
    case,draft,table,packet = _wire(tmp_path,monkeypatch)
    append_choices(case,['consistency'])
    packet['scope']['binding']=network_source_route.binding(case)
    row=next(c for c in packet['reading']['conditions'] if c['code']=='consistency')
    row.update(statement=case['sources'][-1]['text'].splitlines()[1],
               evidence=[dict(source_id=f'user_input_assumptions#L{i}') for i in (1,2)])
    calls=[]
    def call(req,stage):
        calls.append(stage)
        if stage=='direct_draft':
            return draft
        body=json.loads(req['user_prompt'])
        assert 'consistency=user_input_assumptions#L2' in body['source_descriptions']['user_input_assumptions']
        if stage=='joint_source_read':
            assert body['network_file_binding']['reference']==table.token
            return deepcopy(packet)
        assert stage=='joint_source_audit'
        _, raw=combined_network.read_scope_and_local(case,table,None,lambda *_:packet)
        return audit(case,local.inspect(case,raw))
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE','read')
    result=project.direct_then_verify(case,call,network=table,population_ate=True)
    assert calls==['direct_draft','joint_source_read','joint_source_audit']
    assert result['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not any(x.get('requires_choice') for x in result['condition_review']['items'])
    assert not result.get('independent_replay') and not result.get('estimation_handoff_allowed')
