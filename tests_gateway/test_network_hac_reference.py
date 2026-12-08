"""Independent kernel checks; numerical reference never certifies inference."""
from copy import deepcopy

import networkx as nx
import numpy as np
import pytest

from research_partial.network_hac_reference import kernel_reference, assess


def test_distances_use_nontarget_intermediary_and_full_graph():
    # b is not in target; its path must still connect a and c at distance 2.
    nodes = list('abcd'); refs = dict(a=['b'], b=['c'], c=[], d=[])
    z = np.array([[1., 0.], [3., 1.], [2., 4.]])
    result = kernel_reference(nodes, refs, list('acd'), z, [0, 1, 2])
    graph = nx.Graph(); graph.add_nodes_from(nodes)
    graph.add_edges_from((a, b) for a, ns in refs.items() for b in ns)
    dist = dict(nx.all_pairs_shortest_path_length(graph))
    c = z-z.mean(axis=0)
    for row in result['rows']:
        b = row['bandwidth']
        w = np.array([[dist[a].get(d, float('inf')) <= b for d in 'acd'] for a in 'acd'])
        expected = c.T @ w @ c / 9
        assert np.allclose(row['covariance_of_arm_means'], expected)
    assert result['rows'][0]['kernel_ordered_pair_count'] == 3
    assert result['rows'][2]['kernel_ordered_pair_count'] == 5


def test_order_invariance_and_negative_variance_not_clipped_or_repaired():
    nodes = list('abcd'); refs = dict(a=['b'], b=['c'], c=['d'], d=[])
    z = [[1., 0.], [-2., 0.], [2., 0.], [-1., 0.]]
    result = kernel_reference(nodes, refs, nodes, z, [1])
    row = result['rows'][0]
    assert row['contrast_variance'] < 0
    assert row['standard_error'] is None and not row['psd_repair_applied']
    shuffled = kernel_reference(nodes[::-1], refs, nodes[::-1], z[::-1], [1])
    assert shuffled['rows'] == result['rows']


def test_constant_observations_do_not_create_zero_width_confidence_interval():
    r = kernel_reference(['a','b'], {'a':['b'],'b':[]}, ['a','b'], [[2.,0.],[2.,0.]], [0,1])
    assert all(x['standard_error'] is None and x['state']=='NONPOSITIVE_VARIANCE' for x in r['rows'])


@pytest.mark.parametrize('bands', [[True], [1.5], [-1], [9], [1,1], [], '2'])
def test_bandwidth_validation(bands):
    with pytest.raises(ValueError): kernel_reference(['a'], {'a':[]}, ['a'], [[1.,0.]], bands)


def test_certificate_probabilities_and_retained_target_are_used():
    from tests_gateway.test_directed_event_handoff import inputs
    from research_partial.run_leung_conditional_theorem import declared_problem
    from cfm_id.directed_event_solver import derive
    from cfm_id.directed_event_exchange import execute_local
    from cfm_id.directed_event_binding import digest
    study, records = inputs(); spec = declared_problem(study)
    certificate = derive(spec)['certificate']
    original = deepcopy([study, records, certificate])
    estimates = execute_local(certificate, spec, records,
        expected_records_sha256=digest(records))['numerical_receipt']['estimates']
    result = assess(certificate, spec.model_dump(mode='json'), records, estimates)
    assert result['targets']['peer']['estimate'] == pytest.approx(estimates['peer']['ht'])
    assert not result['confidence_interval'] and not result['confidence_band']
    assert not result['coverage_verified'] and not result['statistical_assumptions_adopted']
    assert [study, records, certificate] == original
    estimates['peer']['ht'] += 1
    with pytest.raises(ValueError, match='TARGET_HT_MISMATCH'):
        assess(certificate, spec.model_dump(mode='json'), records, estimates)
