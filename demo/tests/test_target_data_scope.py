"""Compare two cited scopes without granting scientific or numerical authority."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as entry
from cfm_id_llm import joint_reading as reader, source_gap_review, target_data_scope as scope
from demo.tests.test_joint_natural_entry import fixture, prepared


@pytest.mark.parametrize('observational', [False, True])
@pytest.mark.parametrize('match', [False, None])
def test_policy_information_with_no_scope_link_cannot_reach_approval(observational,match):
    from demo.tests import policy_fixtures
    from cfm_id import network_existing_entry as policy
    case,s=policy_fixtures.fixture(observational)
    case['response_language']='en'
    s['information']['value']['same_scope']=match
    r=policy_fixtures.prepared(case,s)
    e=r['joint_entry']
    assert not r['backend_called'] and not r.get('condition_review')
    assert e['reading']['information']['value']['same_scope'] is match
    if match is False:
        assert e['reason_code']=='TARGET_DATA_SCOPE_MISMATCH'
        assert not r['clarification_questions'] and not policy.gaps(r)
    else:
        assert e['reason_code']=='TARGET_DATA_SCOPE_REQUIRED'
        gaps=policy.gaps(r)
        assert set(gaps)=={'information'}
        prompt=source_gap_review.request(case,e['reading'],gaps)['system_prompt']
        assert 'For same_scope compare' in prompt and 'unresolved dimensions' in prompt


def study():
    case, source = fixture('DAG_JOINT')
    case.update(response_language='en', business_question='What happens to all new hires in June?')
    source['dag_target']['evidence'] = [dict(source_id='question#L1')]
    case['sources'].append(dict(source_id='data', text='June figures for every new hire.', kind='OTHER'))
    source['dag_information']['evidence'] = [dict(source_id='data#L1')]
    reading = reader.inspect(case, source)
    audit = prepared(case, reading)['joint_entry']['audit']
    return case, reading, audit


@pytest.mark.parametrize('dimension,value,expected', [
    ('population','SAME_GROUP',True), ('population','EXPLICIT_REFERENCE',True),
    ('population','DIFFERENT',False), ('population','UNKNOWN',None),
    ('outcome','DIFFERENT',False), ('period','UNKNOWN',None), ('setting','CONFLICT',None)])
def test_audit_can_only_raise_objections(dimension, value, expected):
    case, reading, audit = study()
    audit['target_data_scope'][dimension] = value
    assert scope.decision(audit['target_data_scope']) is expected
    checked = reader.check_audit_current(case, reading, audit)
    item = next(x for x in checked['findings'] if x['field']=='dag_information')
    assert item['verdict'] == ('MATCH' if expected else 'READING_ERROR')
    assert reader.check_audit(case, reading, checked) == checked
    assert not checked['scientific_approval']
    assert reading['dag_information']['value']['matches_target'] is True


def test_current_receipt_cannot_omit_evidence_or_replace_one_side_with_the_other():
    case, reading, audit = study()
    for key in ('target_evidence','data_evidence'):
        for evidence in ([], [dict(source_id='data#L1' if key=='target_evidence' else 'question#L1')],
                         [dict(source_id='data#L1',quote='not in any source')]):
            altered = deepcopy(audit)
            altered['target_data_scope'][key] = evidence
            with pytest.raises(ValueError):
                reader.check_audit_current(case, reading, altered)
    del audit['target_data_scope_version'], audit['target_data_scope']
    assert reader.check_audit(case, reading, audit)==audit
    with pytest.raises(ValueError, match='TARGET_DATA_SCOPE_AUDIT_REQUIRED'):
        reader.check_audit_current(case, reading, audit)


def test_verified_difference_does_not_invite_permission_to_extrapolate():
    case, reading, audit = study()
    reading['dag_information']['value']['matches_target'] = False
    audit['binding'] = reader.binding(case,reading)
    audit['target_data_scope']['population'] = 'DIFFERENT'
    next(f for f in audit['findings'] if f['field']=='target_scope_crosscheck').update(
        verdict='NEEDS_CLARIFICATION',question='Should we transfer these numbers?')
    calls = []
    def call(request, stage):
        calls.append(stage)
        return {'joint_source_read':reading,'joint_source_audit':audit}[stage]
    report = entry.prepare(case, dict(draft={},checks=[]), call)
    assert calls==['joint_source_read','joint_source_audit']
    assert report['joint_entry']['reason_code']=='TARGET_DATA_SCOPE_MISMATCH'
    assert not report['clarification_questions'] and not report['backend_called']
    assert not report['estimation_handoff_allowed'] and not report.get('proof')
    assert any(f['verdict']=='NEEDS_CLARIFICATION' for f in report['joint_entry']['audit']['findings'])


@pytest.mark.parametrize('family,key',[('DAG_JOINT','dag_information'),('NETWORK_JOINT_MEANS','mean_information')])
def test_scope_is_distinct_from_file_type_and_policy_support(family,key):
    case, s = fixture(family)
    s[key]['value']['matches_target'] = None
    report = prepared(case,s)
    assert report['joint_entry']['reason_code']=='TARGET_DATA_SCOPE_REQUIRED'
    gaps = entry.proposed_gaps(report)
    assert list(gaps)==[key]
    assert scope.RULE in source_gap_review.request(case,s,gaps)['system_prompt']
    s[key]['value']['matches_target'] = False
    stopped = prepared(case,s)
    assert stopped['joint_entry']['state']=='UNSUPPORTED' and not entry.proposed_gaps(stopped)


def test_observational_table_is_bound_to_source_not_copied_as_intervention_cells():
    case, reading, audit = study()
    body=json.loads(reader.audit_request(case,reading)['user_prompt'])
    assert 'table_contract' in body['fields']['dag_information']
    assert 'target_data_scope' in body['output_schema']['required']
    assert 'given_probabilities' in body['fields']['dag_information']['table_contract']
    altered = deepcopy(case)
    altered['sources'][-1]['text'] += ' Changed values.'
    with pytest.raises(ValueError, match='JOINT_AUDIT_STALE'):
        reader.check_audit_current(altered,reading,audit)
