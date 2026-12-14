"""One field meaning and file reference contract for reading and independent audit."""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from jsonschema import Draft202012Validator

from cfm_id_llm import local_bundle_reading as local, network_existing_reading as policy
from cfm_id_llm import network_file_binding as binding, source_field_repair
from cfm_id_llm.network_files import NetworkFileError
from demo.tests.test_local_bundle_entry import fixture
from demo.tests.test_network_existing_entry import fixture as policy_fixture


def bound_fixture(tmp_path):
    case, draft, table, reading = fixture(tmp_path)
    case['sources'].append(table.source())
    return case, table, reading


@pytest.mark.parametrize('reader', [local, policy])
def test_source_audit_uses_the_readers_actual_field_meanings(tmp_path, reader):
    if reader is local:
        case, _, _, reading = fixture(tmp_path)
    else:
        case, reading = policy_fixture()
    schema = json.loads(reader.request(case)['user_prompt'])['output_schema']
    audit = json.loads(reader.audit_request(case, reading)['user_prompt'])
    meaning = schema['$defs']['Study']['properties']['outcome_kind']['description']
    assert meaning in audit['reading_contract']
    assert schema['properties']['remaining']['description'] in audit['reading_contract']
    assert audit['fields']['coverage']['candidate'] == reading


@pytest.mark.parametrize('reader', [local, policy])
def test_default_network_contract_accepts_exact_file_references_without_approval(tmp_path, reader):
    case, table, reading = bound_fixture(tmp_path)
    original = reader.request(case)
    before = deepcopy(original)
    request, ref = binding.prepare_claim_request(original, table)
    assert original == before
    body = json.loads(request['user_prompt'])
    assert body['network_file_binding']['scientific_approval'] is False
    graph = deepcopy(reading['network'])
    graph['evidence'] = [dict(source_id=table.source()['source_id']+'#L1')]
    graph['value'].update(nodes={'from_network': table.token}, edges={'from_network': table.token})
    schema = body['output_schema']
    validator = Draft202012Validator({'$defs': schema['$defs'], **schema['properties']['network']})
    validator.validate(graph)
    candidate = {'network': graph, 'conditions': reading['conditions'], 'targets': reading['targets']}
    expanded = binding.expand_claim_answer(candidate, ref)
    assert expanded['network']['value']['nodes'] == list(table.nodes)
    assert expanded['network']['value']['edges'] == [list(e) for e in table.edges]
    assert expanded['conditions'] == candidate['conditions'] and expanded['targets'] == candidate['targets']
    assert candidate['network']['value']['nodes'] == {'from_network': table.token}


@pytest.mark.parametrize('reader', [local, policy])
def test_one_exact_digest_can_bind_both_arrays(tmp_path, reader):
    case, table, reading = bound_fixture(tmp_path)
    request, ref = binding.prepare_claim_request(reader.request(case), table)
    body = json.loads(request['user_prompt'])
    graph = deepcopy(reading['network'])
    graph['evidence'] = [dict(source_id=table.source()['source_id']+'#L1')]
    graph['value'].update(body['network_file_binding']['file_reference'],complete=None,undirected=None)
    schema = body['output_schema']
    Draft202012Validator({'$defs': schema['$defs'], **schema['properties']['network']}).validate(graph)
    wire = {'network':graph}
    out = binding.expand_claim_answer(wire,ref)['network']['value']
    assert out['nodes']==list(table.nodes) and out['edges']==[list(x) for x in table.edges]
    assert out['complete'] is None and out['undirected'] is None
    assert graph['value']['edges']=={'from_network_of':'nodes'}
    for wrong in (None,list(table.nodes),{'from_network':table.token[:-1]},
                  {'from_network':table.token,'extra':True},{'from_network_of':'edges'}):
        broken=deepcopy(wire)
        broken['network']['value']['nodes']=wrong
        with pytest.raises(NetworkFileError,match='NETWORK_REFERENCE_STALE_OR_WRONG'):
            binding.expand_claim_answer(broken,ref)
    graph['evidence']=[]
    with pytest.raises(NetworkFileError,match='NETWORK_FILE_CITATION_REQUIRED'):
        binding.expand_claim_answer(wire,ref)


@pytest.mark.parametrize('complete', [None, False, True])
@pytest.mark.parametrize('undirected', [None, False, True])
def test_file_reference_cannot_approve_completeness_or_direction(tmp_path, complete, undirected):
    case, table, reading = bound_fixture(tmp_path)
    request, ref = binding.prepare_claim_request(local.request(case), table)
    graph = reading['network']
    graph['value'].update(nodes={'from_network': table.token}, edges={'from_network': table.token},
                          complete=complete, undirected=undirected)
    graph['evidence'] = [dict(source_id=table.source()['source_id']+'#L1', quote=None)]
    expanded = binding.expand_claim_answer(reading, ref)
    assert expanded['network']['value']['complete'] is complete
    assert expanded['network']['value']['undirected'] is undirected


@pytest.mark.parametrize('bad', ['token', 'citation', 'extra_key', 'other_file'])
def test_wrong_or_uncited_reference_is_rejected(tmp_path, bad):
    case, table, reading = bound_fixture(tmp_path)
    request, ref = binding.prepare_claim_request(local.request(case), table)
    reading['network']['evidence'] = [dict(source_id=table.source()['source_id'], quote=table.source()['text'])]
    reading['network']['value']['edges'] = {'from_network': table.token}
    if bad == 'citation':
        reading['network']['evidence'] = [dict(source_id='graph', quote='A different source')]
    elif bad == 'token':
        reading['network']['value']['edges']['from_network'] = 'another-token'
    elif bad == 'extra_key':
        reading['network']['value']['edges']['approved'] = True
    else:
        reading['network']['value']['edges']['from_network'] = replace(table, description='另一项研究').token
    with pytest.raises(NetworkFileError):
        binding.expand_claim_answer(reading, ref)


def test_bounded_repair_can_reference_the_same_file_without_changing_other_fields(tmp_path):
    case, table, reading = bound_fixture(tmp_path)
    findings = [dict(field='network', verdict='READING_ERROR', evidence=[], question=None, reason='关系漏读')]
    plan = source_field_repair.request(case, local, reading, findings)
    request, ref = binding.prepare_claim_request(plan['request'], table)
    graph = deepcopy(reading['network'])
    graph['value'].update(nodes={'from_network': table.token}, edges={'from_network': table.token})
    graph['evidence'] = [dict(source_id=table.source()['source_id']+'#L1')]
    patch = dict(binding=plan['binding'], updates={'network': graph})
    expanded = binding.expand_claim_answer(patch, ref)
    Draft202012Validator(json.loads(request['user_prompt'])['output_schema']).validate(patch)
    result = source_field_repair.apply(plan, expanded)
    assert result['network']['value'] == reading['network']['value']
    assert {k:v for k,v in result.items() if k != 'network'} == {k:v for k,v in reading.items() if k != 'network'}


def test_missing_literal_arrays_are_not_silently_supplied(tmp_path):
    case, table, reading = bound_fixture(tmp_path)
    _, ref = binding.prepare_claim_request(local.request(case), table)
    reading['network']['value']['edges'] = []
    assert binding.expand_claim_answer(reading, ref) == reading
    request = {'user_prompt': json.dumps({'output_schema': {'properties': {'other': {}}}})}
    assert binding.prepare_claim_request(request, table) == (request, None)
    assert binding.prepare_claim_request(local.request(case), None) == (local.request(case), None)
    case['sources'] = [s for s in case['sources'] if s['source_id'] != table.source()['source_id']]
    with pytest.raises(NetworkFileError, match='SOURCE_NOT_IN_REQUEST'):
        binding.prepare_claim_request(local.request(case), table)
