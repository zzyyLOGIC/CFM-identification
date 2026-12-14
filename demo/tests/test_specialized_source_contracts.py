"""Specialized readers retain their contract through audit, repair and choice."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, iv_natural_entry as iv_entry
from cfm_id_llm import joint_reading as shared, iv_source_reading as iv_reader
from cfm_id_llm import observational_effect_source as obs_reader
from cfm_id_llm import source_field_repair, source_gap_review
from cfm_id_llm.source_interpretation import field_meanings
from demo.tests.test_iv_natural_entry import fixture as iv_fixture, prepared as iv_prepared
from demo.tests.test_observational_effect_entry import fixture as obs_fixture


@pytest.mark.parametrize('route',['iv','observed','stratum','nodewise'])
def test_audit_carries_actual_reader_contract_and_only_its_schema(route):
    if route=='iv':reader=iv_reader;case,raw=iv_fixture()
    else:reader=obs_reader;case,raw=obs_fixture(route)
    reading=reader.inspect(case,raw)
    req=reader.request(case);body=json.loads(req['user_prompt'])
    audit=json.loads(reader.audit_request(case,reading)['user_prompt'])
    assert req['system_prompt'] in audit['reading_contract']
    expected=field_meanings(body['output_schema'])
    assert expected
    assert json.dumps(expected,ensure_ascii=False) in audit['reading_contract']
    assert audit['input_binding']==reader.binding(case,reading)
    assert audit['output_schema']['properties']['scientific_approval']['const'] is False


def test_nested_union_meanings_are_distinct_and_schema_is_not_mutated():
    schema={'properties':{'items':{'type':'array','items':{'oneOf':[
        {'description':'sample records','properties':{'value':{'description':'sample frequency'}}},
        {'description':'population law','properties':{'value':{'description':'population probability'}}}
    ]}}}}
    before=deepcopy(schema);meanings=field_meanings(schema)
    assert meanings['items[].oneOf[0].value']=='sample frequency'
    assert meanings['items[].oneOf[1].value']=='population probability'
    assert schema==before


def test_specialized_audit_does_not_fall_back_to_unrelated_schema():
    with pytest.raises(KeyError):
        shared.specialized_audit_request({}, {},field_catalog={},
            source_request={'system_prompt':'IV','user_prompt':'{}'})


def test_iv_missing_first_stage_and_data_are_separate_repair_locations():
    case,s=iv_fixture();s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],complete=None,same_scope=None)
    r=iv_prepared(case,s);gaps=iv_entry.gaps(r)
    assert set(gaps)=={'information','conditions'}
    assert gaps['conditions']['candidate']==s['conditions']
    assert len(gaps['conditions']['proposed_questions'])==1
    assert '第一阶段' not in gaps['information']['proposed_questions'][0]
    findings=[dict(field='conditions',cause='READING_OMISSION',evidence=[],reason='source already states first-stage premise')]
    repair=source_field_repair.gap_request(case,iv_reader,s,findings)
    assert repair['paths']==['conditions']
    fixed=deepcopy(s['conditions']);fixed.append(dict(code='positive_first_stage',status='ADOPTED',statement='population participation rises',evidence=s['family']['evidence']))
    result=source_field_repair.apply(repair,dict(binding=repair['binding'],updates={'conditions':fixed}))
    assert result['target']==s['target'] and result['information']==s['information']
    with pytest.raises(ValueError,match='PATHS_CHANGED'):
        source_field_repair.apply(repair,dict(binding=repair['binding'],updates={'target':s['target']}))


def test_iv_extra_restriction_is_reviewed_at_original_location_without_approval():
    case,s=iv_fixture();s['remaining']=[dict(code='other',status='ADOPTED',
        statement='Treatment never decreases any individual outcome',evidence=s['family']['evidence'])]
    r=iv_prepared(case,s);gaps=iv_entry.gaps(r)
    assert set(gaps)=={'remaining'} and gaps['remaining']['declaration_stop']
    reply=dict(binding=source_gap_review.binding(case,r['joint_entry']['reading'],gaps),scientific_approval=False,
        findings=[dict(field='remaining',cause='DECLARATION_CONFIRMED',reason='real additional restriction',
            evidence=s['family']['evidence'],question=None)])
    checked=source_gap_review.check(case,r['joint_entry']['reading'],gaps,reply)
    assert checked['findings'][0]['question'] is None
    assert not r['backend_called'] and r['joint_entry']['state']=='UNSUPPORTED'


@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED'])
def test_dag_unit_premise_is_one_explicit_choice_with_original_reading_unchanged(status):
    from demo.tests.test_dag_single_source_entry import fixture
    from demo.tests.test_joint_natural_entry import prepared
    from demo.tests.test_condition_decisions import modern,decision
    from cfm_id import condition_decisions
    case,s=fixture();s['conditions'][-1]['status']=status;original=shared.inspect(case,s)
    prior=prepared(case,s)
    prior['joint_entry'][condition_decisions.UNIT_CHOICE_FLAG]=condition_decisions.UNIT_CHOICE_VERSION
    r=modern(case,prior,flow.plan)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED' and not r['clarification_questions']
    item=next(x for x in r['condition_review']['items'] if x['code']=='no_between_unit_interference')
    assert item['requires_choice'] and item['source_status']==[status]
    assert r['joint_entry']['reading']==original and not r['backend_called']
    accept=decision(r);done=flow.complete(case,r,accept)
    assert done['independent_replay'] and flow.replay(case,done['draft'],done)
    assert done['joint_entry']['reading']==original
    decline=decision(r);decline['decisions'][item['code']]='DECLINED'
    stopped=flow.complete(case,r,decline)
    assert stopped['joint_entry']['state']=='UNSUPPORTED' and not stopped['backend_called']
    assert not stopped.get('proof')


def test_historical_dag_pending_unit_sheet_keeps_its_old_confirmation_contract():
    from demo.tests.test_dag_single_source_entry import fixture
    from demo.tests.test_joint_natural_entry import prepared
    from demo.tests.test_condition_decisions import modern,decision
    case,s=fixture();s['conditions'][-1]['status']='UNDECIDED'
    r=modern(case,prepared(case,s),flow.plan)
    assert not any(x.get('requires_choice') for x in r['condition_review']['items'])
    repeated=flow.plan(case,flow.base(r,case,r['joint_entry']['reading'],r['joint_entry']['audit']))
    assert repeated['condition_review']==r['condition_review']


@pytest.mark.parametrize('text',['编码未说明','The code meanings are absent','0/1, meaning unknown'])
def test_unknown_binary_meanings_are_missing_facts_even_with_nonempty_description(text):
    case,s=iv_fixture()
    s['study']['value']['binary_coding']['outcome']=text
    s['study']['value']['binary_coding_complete']={'instrument':True,'treatment':True,'outcome':False}
    r=iv_prepared(case,s)
    assert r['joint_entry']['state']=='NEEDS_INPUT' and not r['backend_called']
    assert set(r['joint_entry']['missing_fields'])=={'study'}
    assert len(r['clarification_questions'])==1
    assert s['study']['value']['outcome'] in r['clarification_questions'][0]
    assert iv_entry.gaps(r)['study']['candidate']==s['study']


def test_new_iv_reading_requires_coding_inventory_but_old_records_still_parse():
    case,s=iv_fixture()
    assert 'binary_coding_complete' not in iv_reader.inspect(case,s)['study']['value']
    with pytest.raises(ValueError,match='COMPLETENESS_REQUIRED'):iv_reader.inspect_current(case,s)
    s['study']['value']['binary_coding_complete']={k:True for k in ('instrument','treatment','outcome')}
    with pytest.raises(ValueError,match='IV_EVENT_CODING_CONFLICT'):iv_reader.inspect_current(case,s)
    s['study']['value']['outcome_event_code']=1
    assert iv_reader.inspect_current(case,s)['study']['value']==s['study']['value']
    assert iv_prepared(case,s)['joint_entry']['state']=='REVIEW_REQUIRED'
