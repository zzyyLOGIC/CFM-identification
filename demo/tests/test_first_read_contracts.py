"""Shared source references and bounded repairs; no approval is inferred."""
from copy import deepcopy
import json
import pytest
from cfm_id_llm import joint_reading as shared, network_existing_reading as network
from cfm_id_llm import source_gap_review as gaps, source_field_repair as repair
from cfm_id_llm import observational_effect_source as observational
from cfm_id_llm.source_interpretation import RULES
from demo.tests.test_joint_natural_entry import fixture
from demo.tests.test_network_existing_entry import fixture as network_fixture
from demo.tests.test_observational_effect_entry import fixture as observational_fixture


def test_policy_read_audit_and_gap_review_use_resolved_source_fragments():
    case, wire = network_fixture()
    checked = network.inspect(case, wire)
    requests = [network.request(case), network.audit_request(case, checked),
                gaps.request(case, checked, {'study': {'candidate': checked['study']}})]
    for request in requests:
        body = json.loads(request['user_prompt'])
        citation = body['output_schema']['$defs']['Citation']
        assert set(citation['properties']) == {'source_id'}
        for sid in citation['properties']['source_id']['enum']:
            resolved = shared.resolve_evidence(case, [{'source_id': sid}])
            assert resolved[0]['quote'] == body['source_catalog'][sid]
        assert 's' not in citation['properties']['source_id']['enum']
    # Historical valid quotes retain their meaning; altered quotes still fail.
    assert network.inspect(case, wire) == checked
    broken = deepcopy(wire)
    broken['target']['evidence'][0]['quote'] = 'Different target not in the source'
    with pytest.raises(ValueError, match='CITATION_NOT_IN_SOURCE'):
        network.inspect(case, broken)


@pytest.mark.parametrize('mode', ['observed', 'stratum', 'nodewise'])
def test_observational_reading_and_audit_share_source_rules(mode):
    case, wire = observational_fixture(mode)
    request = observational.request(case)
    checked = observational.inspect(case, wire)
    audit = observational.audit_request(case, checked)
    assert RULES in request['system_prompt'] and RULES in audit['system_prompt']
    assert request['system_prompt'] in json.loads(audit['user_prompt'])['reading_contract']
    assert json.loads(audit['user_prompt'])['output_schema']['properties']['scientific_approval']['const'] is False


def test_finite_mean_declaration_rule_is_shared_with_independent_inventory():
    from cfm_id_llm import population_ate_reading as ate, observational_condition_evidence as inventory
    from cfm_id_llm.source_interpretation import FINITE_MOMENT_DECLARATION_RULE
    case, wire = observational_fixture('observed')
    checked = observational.inspect(case, wire)
    for prompt in [observational.request(case)['system_prompt'],
                   observational.audit_request(case, checked)['system_prompt'],
                   observational.contract(), inventory.request(case, checked)['system_prompt'],
                   ate.request(case)['system_prompt'], ate.AUDIT]:
        assert FINITE_MOMENT_DECLARATION_RULE in prompt
    # Both contracts still ask for source adoption separately from a range;
    # attaching instructions cannot change a stored reading or approve it.
    assert checked == observational.inspect(case, wire)
    assert json.loads(inventory.request(case, checked)['user_prompt'])['output_schema']['properties']['scientific_approval']['const'] is False


@pytest.mark.parametrize('mode', ['observed', 'stratum', 'nodewise'])
def test_symbolic_mean_coordinates_preserve_sources_and_do_not_override_failed_audit(mode):
    from cfm_id_llm.network_extended_reading import OBSERVATIONAL_OPERATOR_SEMANTICS
    case, wire = observational_fixture(mode)
    before = deepcopy(case)
    checked = observational.inspect(case, wire)
    request = observational.request(case)
    audit_request = observational.audit_request(case, checked)
    assert OBSERVATIONAL_OPERATOR_SEMANTICS in request['system_prompt']
    assert OBSERVATIONAL_OPERATOR_SEMANTICS in json.loads(audit_request['user_prompt'])['reading_contract']
    assert case == before and checked == observational.inspect(case, wire)
    # A representation clarification must not turn any failed source audit
    # into a match, or remove a cited table to avoid checking its contents.
    fields = observational.fields(case, checked)
    bad = dict(binding=observational.binding(case, checked), scientific_approval=False,
        findings=[dict(field=k, verdict='READING_ERROR' if k=='coverage' else 'MATCH',
            evidence=v.get('evidence', []), reason='Conflicting population table coverage' if k=='coverage' else 'fixture',
            question=None) for k,v in fields.items()])
    receipt = observational.check_audit(case, checked, bad)
    assert next(x for x in receipt['findings'] if x['field']=='coverage')['verdict'] == 'READING_ERROR'
    assert not receipt['scientific_approval']


@pytest.mark.parametrize('path,value', [
    ('dag_target.value.period', 'same follow-up window'),
    ('dag_target.value.intervention_values.A', '0'),
    ('graph.value.directed.0', ['Z', 'B']),
])
def test_optional_nested_field_repair_keeps_all_unmentioned_fields(path, value):
    case, wire = fixture('DAG_JOINT')
    findings = [dict(field=path, verdict='READING_ERROR')]
    plan = repair.request(case, shared, wire, findings)
    assert plan and plan['paths'] == [path]
    patched = repair.apply(plan, dict(binding=plan['binding'], updates={path: value}))
    expected = deepcopy(wire)
    parent = expected
    parts = path.split('.')
    for part in parts[:-1]:parent = parent[int(part)] if isinstance(parent, list) else parent[part]
    parent[int(parts[-1]) if isinstance(parent, list) else parts[-1]] = value
    assert patched == expected and wire != patched
    shared.inspect(case, patched)
    altered = deepcopy(patched)
    altered['conditions'][0]['status'] = 'NOT_ADOPTED'
    with pytest.raises(ValueError, match='FIELD_REPAIR_UNREVIEWED_CHANGE'):
        repair.apply(plan, altered)


def test_nullable_repair_never_adds_missing_fields_or_skips_reader_validation():
    case, wire = fixture('DAG_JOINT')
    for path in ['dag_target.value.unspecified', 'graph.value.directed.99', 'network.value.nodes']:
        assert repair.request(case, shared, wire, [dict(field=path, verdict='READING_ERROR')]) is None
    path = 'dag_target.value.treatments'
    plan = repair.request(case, shared, wire, [dict(field=path, verdict='READING_ERROR')])
    bad = repair.apply(plan, dict(binding=plan['binding'], updates={path: 'A'}))
    with pytest.raises(ValueError):shared.inspect(case, bad)


@pytest.mark.parametrize('column', ['hub_id', 'participant_id', 'BRANCH_ID'])
def test_roster_identifier_header_keeps_actual_ids_and_original_file(tmp_path, column):
    from cfm_id_llm.network_files import load_network
    n=tmp_path/'roster.csv';e=tmp_path/'links.csv'
    n.write_text(column+'\n001\n002\n003\n', encoding='utf8')
    e.write_text('source,target\n001,002\n', encoding='utf8')
    sources=[]
    net=load_network(n,e,dict(kind='UNDIRECTED', completeness='COMPLETE',description='Full pretreatment links'),shared_tables=sources)
    assert net.nodes==('001','002','003') and net.edges==( ('001','002'), )
    assert sources[0]['text'].startswith(column) and sources[0]['text'].count('003')==1
    n.write_text('hub_id,region_id\n001,R1\n002,R2\n', encoding='utf8')
    with pytest.raises(ValueError,match='NETWORK_COLUMN_REQUIRED'):
        load_network(n,e,dict(kind='UNDIRECTED', completeness='COMPLETE',description='Full pretreatment links'))
