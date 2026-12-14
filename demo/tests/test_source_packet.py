"""Transport size can change. The study and the work the reviewer owes cannot."""
from copy import deepcopy
import json

import pytest

from cfm_id_llm import source_packet as packets
from cfm_id_llm.source_interpretation import RULES, premise_checks
from cfm_id_llm.source_revision import check_revision, split_replies
from cfm_id_llm.compact_study import digest


def _body():
    source = 'On each calendar day, the arrangement was drawn before demand was observed. ' * 12
    cited = dict(source_id='methods#L2', quote=source)
    another = dict(source_id='reply#L1', quote=source)
    condition = dict(code='fixed_network', status='NOT_ADOPTED', evidence=[another])
    target = dict(value={'weight': 1, 'direction': 'second minus first'}, evidence=[cited])
    reading = dict(target=target, conditions=[condition])
    scope = dict(target='POLICY', evidence=[cited])
    fields = {'target': target, 'conditions.0': condition,
              'target_scope_crosscheck': dict(target=target, check='Check both dates.'),
              'coverage': dict(candidate=reading, reader_scope_to_verify=scope)}
    return json.loads(json.dumps(dict(source_catalog={'methods#L2':source, 'reply#L1':source},
        fields=fields, reader_scope_to_verify=scope, input_binding='immutable',
        reading_contract=RULES, output_schema={'names':list(fields)})))


def _request(body):
    return dict(system_prompt='Review all fields.\n' + RULES,
                user_prompt=json.dumps(body, ensure_ascii=False))


@pytest.mark.parametrize('stage', ['joint_source_audit', 'joint_network_update_audit',
                                   'joint_code_audit', 'joint_source_audit_retry1'])
def test_lossless_and_does_not_change_audit_scope(stage):
    original = _body()
    request = _request(original)
    packet = packets.compact_request(request, stage)
    assert request == _request(original)
    assert packet['system_prompt'].startswith(request['system_prompt'])
    sent = json.loads(packet['user_prompt'])
    assert len(packet['user_prompt']) < len(request['user_prompt']) * .7
    assert sent['output_schema'] == original['output_schema']
    assert sent['source_catalog'] == original['source_catalog']
    assert sent['fields'].keys() == original['fields'].keys()
    assert sent['fields']['conditions.0']['$study_ref'][-2:] == ['conditions', 0]
    assert packets._restore(sent) == original


def test_no_coercion_of_types_or_citations():
    body = _body()
    body['fields']['target']['value']['weight'] = True
    body['fields']['conditions.0']['evidence'][0]['quote'] = 'On each calendar day'
    body['fields']['target_scope_crosscheck']['target']['evidence'][0]['source_id'] = 'reply#L1'
    sent = json.loads(packets.compact_request(_request(body), 'joint_source_audit')['user_prompt'])
    assert sent['fields']['target']['value']['weight'] is True
    assert sent['fields']['conditions.0']['evidence'][0]['quote'] == 'On each calendar day'
    assert sent['fields']['target_scope_crosscheck']['target']['evidence'] == [{'$source_line':'reply#L1'}]
    assert packets._wire(packets._restore(sent)) == packets._wire(body)


@pytest.mark.parametrize('marker', ['$study_ref', '$source_line', '$document_lines', packets._RULES])
def test_untrusted_markers_are_data(marker):
    body = _body()
    body['source_catalog']['free'] = marker
    request = _request(body)
    assert packets.compact_request(request, 'joint_source_audit') is request


def test_only_full_documents_reproducible_from_exact_lines_are_shared():
    body = _body()
    data = body['source_catalog']
    row = 'Repeated text with the same spelling but a distinct line identifier. ' * 7
    data.update({'rules': row + '\n\n' + row + '\n', 'rules#L1': row, 'rules#L3': row,
                 'missing': row + '\nNo later observations.', 'missing#L1': row,
                 'changed': row + '\n  ', 'changed#L1': row})
    packet = packets.compact_request(_request(body), 'joint_source_read')
    sent = json.loads(packet['user_prompt'])
    assert sent['source_catalog']['rules'] == {'$document_lines': 4}
    assert sent['source_catalog']['missing'] == data['missing']
    assert sent['source_catalog']['changed'] == data['changed']
    assert packets._restore(sent) == body


def test_preserve_other_requests_missing_shared_rules_and_duplicate_keys():
    request = _request(_body())
    assert packets.compact_request(request, 'direct_draft') is request
    request['system_prompt'] = 'No shared rules here.'
    body = json.loads(packets.compact_request(request, 'joint_gap_review')['user_prompt'])
    assert body['reading_contract'] == RULES
    request['user_prompt'] = '{"source_catalog":{},' + request['user_prompt'][1:]
    assert packets.compact_request(request, 'joint_source_audit') is request


def test_compound_model_premise_is_separate_from_completeness_and_support():
    from cfm_id_llm import joint_reading
    from cfm_id_llm.source_interpretation import condition_schema, field_meanings
    schema = condition_schema(joint_reading.Reading.model_json_schema(), ())
    meanings = field_meanings(schema)['conditions']
    for code in ('recursive_scm', 'graph_complete', 'strict_positivity'):
        rule = premise_checks([code])
        assert rule and rule in meanings
    assert 'mutually independent disturbances' in meanings
    assert 'strict_positivity' not in premise_checks(['fixed_network', 'randomization'])


def test_revision_boundary_rejects_hidden_scope_and_condition_changes():
    prior = _body()['fields']['coverage']['candidate']
    allowed = {('target','value','event')}
    changed = deepcopy(prior)
    changed['target']['value']['event'] = '0'
    check_revision(prior, changed, allowed)
    changed['conditions'][0]['status'] = 'ADOPTED'
    with pytest.raises(ValueError, match='REPLY_CHANGED'):
        check_revision(prior, changed, allowed)
    with pytest.raises(ValueError, match='PROTECTED'):
        check_revision(prior, changed, allowed | {('conditions',)})
    changed['conditions'] = prior['conditions']
    changed['target']['value']['weight'] = True
    with pytest.raises(ValueError, match='REPLY_CHANGED'):
        check_revision(prior, changed, allowed)


def test_reply_is_bound_to_the_original_document_and_current_question():
    old = dict(business_question='Which policy?', sources=[])
    ids = ['user_reply_1']
    handoff = dict(previous_case_sha256=digest(old), reply_source_ids=ids, questions=['Which draw?'],
                   scientific_approval=False)
    new = dict(old, sources=[dict(source_id=ids[0], kind='OTHER', text='Every pair was equally likely.')])
    assert split_replies(new, handoff) == (old, new['sources'])
    with pytest.raises(ValueError, match='REPLY_SOURCE'):
        split_replies(dict(new, business_question='A different target'), handoff)
    with pytest.raises(ValueError, match='REPLY_SCOPE'):
        split_replies(new, dict(handoff, scientific_approval=True))
