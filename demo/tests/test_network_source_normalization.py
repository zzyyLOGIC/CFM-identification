"""Wire-level changes do not decide which scientific claims hold."""
import json
from copy import deepcopy

import pytest

from cfm_id_llm import (design_scope_audit, joint_reading, local_bundle_reading,
                        network_existing_reading, network_file_binding)
from cfm_id_llm.network_files import NetworkFileError
from demo.tests.test_uploaded_network_contrast import fixture_case


def _block(node, exposure, edge, study_line='notes#L5'):
    return dict(value=dict(operator='NODE_ARM_MEANS', availability='SYMBOLIC_POPULATION_OPERATOR',
                           same_scope=True, target_indices=[0], outcome_nodes=[node],
                           arm_cells=[dict(node=node, own=1, exposure=exposure)]),
                evidence=[dict(source_id=study_line), dict(source_id=edge)])


def test_blocks_from_one_population_operator_keep_exact_nonrectangular_coverage():
    a, b = _block('red', 0, 'shared_edges#L2'), _block('blue', 2, 'shared_edges#L4')
    wire = dict(targets=[{}], information=[a, b])
    original = deepcopy(wire)
    out, changes = local_bundle_reading.normalize_wire(wire)
    combined, = out['information']
    assert combined['value']['arm_cells'] == a['value']['arm_cells'] + b['value']['arm_cells']
    assert combined['value']['outcome_nodes'] == ['red', 'blue']
    assert [x['source_id'] for x in combined['evidence']] == ['notes#L5','shared_edges#L2','shared_edges#L4']
    assert changes[0]['cell_count'] == 2
    assert local_bundle_reading.normalize_wire(out) == (out, [])
    assert wire == original


@pytest.mark.parametrize('change', ['other-study','overlap','other-question','finite','scope',
                                    'uncited','archived','orphan','duplicate','extra-field'])
def test_never_pool_unrelated_or_invalid_claims(change):
    a, b = _block('red', 0, 'shared_edges#L2'), _block('blue', 2, 'shared_edges#L4')
    value = b['value']
    if change == 'other-study':
        b['evidence'][0]['source_id'] = 'other#L2'
    if change == 'overlap':
        value['outcome_nodes'] = ['red']
        value['arm_cells'][0]['node'] = 'red'
    if change == 'other-question':
        value['target_indices'] = [1]
    if change == 'finite':
        for entry in (a, b):
            entry['value']['availability'] = 'FINITE_SAMPLE'
    if change == 'scope':
        value['same_scope'] = None
    if change == 'uncited':
        for entry in (a, b):
            entry['evidence'].pop(0)
    if change == 'archived':
        b['evidence'][0]['quote'] = 'Original text.'
    if change == 'orphan':
        value['arm_cells'][0]['node'] = 'green'
    if change == 'duplicate':
        value['arm_cells'] *= 2
    if change == 'extra-field':
        value['unknown_constraint'] = True
    wire = dict(targets=[{}, {}], information=[a, b])
    if change == 'extra-field':
        with pytest.raises(ValueError):
            local_bundle_reading.normalize_wire(wire)
    else:
        assert local_bundle_reading.normalize_wire(wire) == (wire, [])


@pytest.mark.parametrize('text, expected', [
    ('Each repair shop runs its own independent lottery every week.', True),
    ('Every unit had an independent lottery.', True),
    ('All unit lotteries were independent of one another.', True),
    ('One lottery allocated four places, independent of expected demand.', False),
    ('Each team enters a shared lottery with the same probability.', False),
    ('Each team has its own lottery independent of demand.', False),
    ('Each shop has an independent lottery administrator.', False),
    ('Whether each team has its own independent lottery is unknown.', False),
    ('Each team has its own independent lottery only within a district.', False),
    ('Each team has its own independent lottery, but all results are linked.', False),
    ('Each team has its own independent lottery?', False),
])
def test_lottery_is_an_allocation_event_not_proof_by_itself(text, expected):
    assert design_scope_audit.explicit_independence([dict(quote=text)]) is expected


def _table(tmp_path, local=True, duplicate=False):
    case, _, graph = fixture_case(tmp_path)
    units = list(graph.nodes)
    if local:
        header = ['chance', 'store', 'peers', 'enabled']
        columns = dict(own='enabled', exposure='peers')
        flags = ['2','1']
    else:
        flags = ['1','0','0','1']
        header = ['chance', 'store', 'd', 'z', 'u', 'c']
        columns = dict(assignment=dict(zip(units, header[2:])))
    rows = [header, ['0.193', units[1], *flags], ['2/7', units[1 if duplicate else 0], *flags]]
    table = '工作表 CSV（第一列为原文件行号）\n'+''.join(
        str(i)+','+','.join(row)+'\n' for i, row in enumerate(rows, 1))
    case['sources'].append(dict(source_id='data', label='sheet.csv', kind='OTHER', text=table))
    case['sources'].append(dict(source_id='doc', label='doc.md', kind='OTHER', text='Exact probabilities.'))
    reader = joint_reading if local else network_existing_reading
    request, binding = network_file_binding.prepare_claim_request(reader.request(case), graph)
    spec = dict(from_table='data', node='store', value='chance', **columns)
    evidence = [dict(source_id=x) for x in ('data#L2','doc#L1')]
    raw = dict(network=dict(value=dict(nodes=dict(from_network=graph.token), edges=dict(from_network_of='nodes')),
                            evidence=[dict(source_id=graph.source()['source_id']+'#L1')]))
    if local:
        raw['mean_information'] = dict(value=dict(kind='POPULATION_MEANS_ONLY', values=spec, matches_target=True),
                                       evidence=evidence)
    else:
        raw['exact_means'] = dict(value=spec, evidence=evidence)
    assert json.loads(request['user_prompt'])['mean_table_binding']['rows'] == 2
    return case, raw, binding, spec


@pytest.mark.parametrize('local', [True,False])
def test_file_column_mapping_expands_before_review_with_source_rows(tmp_path, local):
    case, raw, binding, _ = _table(tmp_path, local)
    saved = deepcopy(raw)
    expanded = network_file_binding.expand_claim_answer(raw,binding)
    assert raw == saved
    claim = expanded['mean_information' if local else 'exact_means']
    values = claim['value']['values'] if local else claim['value']
    assert [v['value'] for v in values] == ['0.193','2/7']
    assert [v['node'] for v in values] == list(binding['network'].nodes)[:2][::-1]
    if local:
        assert [(v['own'], v['exposure']) for v in values] == [(1,2),(1,2)]
    else:
        assert all(list(v['assignment'].values()) == [1,0,0,1] for v in values)
    refs = joint_reading.resolve_evidence(case,claim['evidence'])
    assert [x['source_id'] for x in refs] == ['data#L2','doc#L1','data#L3','data#L4']
    assert '0.193' in refs[2]['quote']


@pytest.mark.parametrize('error', ['duplicate','source','sample','missing-column','reuse','header-only',
                                   'stale','invalid-state','missing-node','context','foreign-field','graph-only'])
def test_file_references_fail_closed(tmp_path, error):
    local = error not in ('missing-node','context')
    _, raw, binding, spec = _table(tmp_path,local,duplicate=error=='duplicate')
    if error == 'source':
        spec['from_table'] = 'other'
    if error == 'sample':
        raw['mean_information']['value']['kind'] = 'FINITE_SAMPLE'
    if error == 'missing-column':
        del spec['own']
    if error == 'reuse':
        spec['value'] = spec['own']
    if error == 'header-only':
        raw['mean_information']['evidence'].pop()
    if error == 'graph-only':
        raw['mean_information']['evidence'][1]['source_id'] = 'uploaded_network#L1'
    if error == 'stale':
        raw['network']['value']['nodes']['from_network'] = 'network_wrong'
    if error == 'invalid-state':
        spec['own'],spec['exposure'] = spec['exposure'],spec['own']
    if error == 'missing-node':
        spec['assignment'].popitem()
    if error == 'context':
        raw['averaging'] = dict(value=dict(strata=[]))
    if error == 'foreign-field':
        spec['subset'] = [1]
    with pytest.raises(NetworkFileError):
        network_file_binding.expand_claim_answer(raw,binding)
