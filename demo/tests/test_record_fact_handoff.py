"""Offline source contracts. No external reader, approvals, or saved business questions."""
from copy import deepcopy
import json

import pytest
from pydantic import ValidationError

from cfm_id import local_bundle_entry, network_existing_entry
from cfm_id.local_observation_contract import observed_operator
from cfm_id_llm import (local_bundle_reading as local,
                        network_existing_reading as policy, network_clarification,
                        observed_records, source_field_repair as repair)
from demo.tests.test_decision_flow import partial_case, supplement, OBS, CODING
from demo.tests.test_local_bundle_entry import fixture
from demo.tests.test_network_clarification import audit
from demo.tests.test_network_existing_entry import fixture as policy_fixture


def sample(recorded, matches):
    return dict(complete_assignment_recorded=True, outcomes_with_assignment=True,
                complete_outcome_recording=True,
                treatment_matches_definition=dict(recorded=recorded, matches=matches))


@pytest.mark.parametrize('reader', [local, policy])
@pytest.mark.parametrize('known,unknown', [('recorded', 'matches'), ('matches', 'recorded')])
def test_distinct_unknowns_target_only_one_fact(tmp_path, reader, known, unknown):
    if reader is local:
        case, _, _, raw = fixture(tmp_path)
        info = raw['information'][0]['value']
        key = CODING
    else:
        case, raw = policy_fixture(False)
        info = raw['information']['value']
        key = 'information'
    info.update(availability='FINITE_SAMPLE', operator='FINITE_SAMPLE',
                observation=sample(True, True))
    info['observation']['treatment_matches_definition'][unknown] = None
    s = reader.inspect_current(case, raw)
    assert reader.inspect(case, s) == s
    path, claim = next(observed_records.record_claims(s))
    obs = claim['value']['observation']
    assert obs['treatment_record'] == {known: True, unknown: None}
    assert obs['treatment_matches_definition'] is None
    assert observed_operator(claim['value']) is None
    gaps = {key: dict(reason_code='pending')}
    prompt, _ = observed_records.scoped_questions(s, gaps)
    field = path+'.observation.treatment_record.'+unknown
    assert prompt[key]['outstanding_record_facts'] == {field: observed_records.ACTION_QUESTIONS[unknown]}
    assert 'outstanding_record_facts' not in gaps[key]
    body = json.loads(reader.audit_request(case, s)['user_prompt'])
    schema = body['output_schema']['properties']['information_scopes']['items']
    assert schema['allOf'][0]['if']['properties']['field']['enum'] == [path]
    assert set(schema['properties']['treatment_record']['required']) == {'recorded', 'matches'}
    assert 'treatment_record' not in json.loads(reader.request(case)['user_prompt'])[
        'output_schema']['$defs']['SampleObservation']['properties']
    obs['treatment_matches_definition'] = True
    with pytest.raises(ValidationError, match='TREATMENT_RECORD_DECISION_MISMATCH'):
        reader.inspect(case, s)


def test_audit_cannot_pass_swapped_facts_even_if_aggregate_stays_unknown(tmp_path):
    case, _, _, raw = fixture(tmp_path)
    raw['information'][0]['value'].update(availability='FINITE_SAMPLE',
        operator='FINITE_SAMPLE', observation=sample(None, True))
    s = local.inspect_current(case, raw)
    good = audit(case, s)
    assert local.check_audit_current(case, s, good)['information_scopes'][0]['treatment_record']['matches']
    broken = deepcopy(good)
    broken['information_scopes'][0]['treatment_record'] = dict(recorded=True, matches=None)
    checked = local.check_audit_current(case, s, broken)
    finding = next(f for f in checked['findings'] if f['field']=='information.0')
    assert finding['verdict']=='READING_ERROR' and not finding['question']
    assert local.check_audit(case, s, checked) == checked
    del broken['information_scopes'][0]['treatment_record']
    for check in (local.check_audit_current, local.check_audit):
        with pytest.raises(ValueError, match='TREATMENT_RECORD_AUDIT_REQUIRED'):
            check(case, s, broken)


def test_replies_only_fill_missing_record_facts_and_recompute_decision(tmp_path, monkeypatch):
    case, report, table, draw, template = partial_case(
        tmp_path, monkeypatch, treatment=dict(recorded=None, matches=True))
    first, mid, _ = supplement(case, report, table, draw, template)
    prior = deepcopy(mid)
    before = mid['joint_entry']['reading']
    paths = network_clarification._record_paths(before)
    assert paths[OBS+'.treatment_record.recorded'] == CODING
    assert OBS+'.treatment_record.matches' not in paths
    reply = dict(source_id='user_reply_log',kind='OTHER',label='log',
                 text='The actual status was recorded for every location.')
    second, updated, calls = supplement(first, mid, table, reply, template,
                                        ['treatment_record.recorded','complete_assignment_recorded'])
    assert calls == ['joint_network_update_read','joint_network_update_audit']
    assert mid == prior
    network_clarification.validate(second, updated)
    reading = updated['joint_entry']['reading']
    info = reading['information'][0]['value']
    assert info['observation']['treatment_matches_definition'] is True
    assert info['observation']['outcomes_with_assignment'] is None
    assert observed_operator(info) is None
    assert updated['network_update']['pending_fields'] == [OBS]
    assert not updated.get('proof') and not updated.get('estimation_handoff_allowed')
    for field in ('targets','conditions','network','design'):
        assert reading[field] == before[field]
    assert local_bundle_entry.factual_gaps(reading).keys() == {OBS}


def test_partial_answer_never_completes_the_other_half(tmp_path, monkeypatch):
    case, report, table, draw, template = partial_case(
        tmp_path, monkeypatch, treatment=dict(recorded=None, matches=None))
    first, mid, _ = supplement(case, report, table, draw, template)
    logged = dict(source_id='user_reply_log', kind='OTHER', label='status',
                  text='The log includes the status for every location.')
    second, partial, calls = supplement(first, mid, table, logged, template,
                                        ['treatment_record.recorded','complete_assignment_recorded'])
    assert len(calls) == 2
    reading = partial['joint_entry']['reading']
    assert reading['information'][0]['value']['observation']['treatment_matches_definition'] is None
    assert set(network_clarification._record_paths(reading)) == {
        OBS+'.treatment_record.matches', OBS+'.outcomes_with_assignment'}
    network_clarification.validate(second, partial)
    coded = dict(source_id='user_reply_codes', kind='OTHER', label='codes',
                 text='1 means open, 0 means closed. Each outcome links to the whole schedule.')
    third, final, calls = supplement(second, partial, table, coded, template,
                                     ['treatment_record.matches','outcomes_with_assignment'])
    assert calls == ['joint_network_update_read','joint_network_update_audit']
    network_clarification.validate(third, final)
    assert final['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert not final.get('proof') and not final.get('estimation_handoff_allowed')
    changed = deepcopy(final)
    obs = changed['joint_entry']['reading']['information'][0]['value']['observation']
    obs['treatment_record']['recorded'] = None
    with pytest.raises((ValueError, network_clarification._FullRead)):
        network_clarification.validate(third, changed)


def test_policy_questions_retain_unresolved_scope_without_repeating_design():
    info = dict(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE',
                observation=sample(True, None), same_scope=None, complete=True)
    reading = {'information': {'value': info}}
    record = observed_records.SampleObservation.model_validate(info['observation'])
    info['observation'] = record.model_dump(mode='json')
    report = dict(clarification_questions=['Which draw?', 'Which labels and period?'],
                  joint_entry=dict(reason_code='NETWORK_INFORMATION_REQUIRED',reading=reading,
                                   missing_fields=['design','information']))
    gaps = network_existing_entry.gaps(report)
    wire, _ = observed_records.scoped_questions(reading, gaps)
    assert wire['design']['proposed_questions'] == ['Which draw?']
    assert wire['information']['proposed_questions'] == ['Which labels and period?']
    assert set(wire['information']['outstanding_record_facts']) == {
        'information.same_scope', 'information.observation.treatment_record.matches'}


@pytest.mark.parametrize('observational', [False, True])
def test_rate_repair_can_cite_an_event_but_cannot_change_values_or_assumptions(observational):
    case, s = policy_fixture(observational)
    sentence = 'The table gives the exact chance of on-time delivery under each allocation.'
    case['sources'][0]['text'] += ' '+sentence
    s['study']['value'].update(outcome='on-time delivery',outcome_kind='unknown')
    original = deepcopy(s)
    objections = [dict(field='study',verdict='READING_ERROR',reason='Verify the outcome',evidence=[])]
    plan = repair.request(case, policy, s, objections)
    assert set(plan['paths']) == {'study', 'reported_event'}
    assert repair.apply(plan, deepcopy(s)) == s
    with pytest.raises(ValueError, match='FIELD_REPAIR_UNREVIEWED_CHANGE'):
        repair.apply(plan, dict(s, conditions=[]))
    event = dict(value='on-time delivery',evidence=[dict(source_id='s',quote=sentence)])
    response = dict(binding=plan['binding'],updates=dict(study=s['study'],reported_event=event))
    revised = repair.apply(plan, response)
    assert s == original and revised['information'] == original['information']
    checked = policy.inspect_current(case, revised)
    assert checked['study']['value']['outcome_kind'] == 'binary'
    assert 'reported_event' in policy.fields(checked)
    assert checked['information']['value'].get('observation') is None
    response['updates']['conditions'] = []
    with pytest.raises(ValueError,match='FIELD_REPAIR_PATHS_CHANGED'):
        repair.apply(plan, response)
    s['information']['value'].update(availability='FINITE_SAMPLE',operator='FINITE_SAMPLE')
    assert repair.request(case, policy, s, objections)['paths'] == ['study']


def test_mixed_sources_cannot_be_merged_into_one_population_claim(tmp_path):
    case, _, _, raw = fixture(tmp_path)
    raw['information'][0]['value']['observation'] = dict(sample(None,None),
        treatment_matches_definition=None, outcomes_with_assignment=None)
    s = local.inspect_current(case, raw)
    receipt = local.check_audit_current(case, s, audit(case, s))
    f = next(f for f in receipt['findings'] if f['field']=='information.0')
    assert f['verdict']=='READING_ERROR'
    assert local.check_audit(case, s, receipt) == receipt
