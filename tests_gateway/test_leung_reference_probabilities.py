"""Small enumerated designs check the research adapter, not empirical success."""
from fractions import Fraction
from itertools import combinations, product

import networkx as nx
import numpy as np
import pytest

from pfn_pipeline._internal.identification.schemas import MultiGroupFixedQuotaDesignV25
from research_partial.run_leung_network_reproduction import (
    align_author_inputs, independent_zero_probability, zero_reference_probability,
)


def test_exact_probability_against_every_assignment_and_reference_subset():
    groups = (('a', 'b', 'c'), ('d', 'e'), ('f', 'g'))
    quotas = (1, 1, 0)
    design = MultiGroupFixedQuotaDesignV25(groups=groups, treated_quotas=quotas)
    nodes = sum(groups, ())
    assignments = [set(sum(parts, ())) for parts in product(
        *(list(combinations(g, q)) for g, q in zip(groups, quotas)))]
    for bits in product((False, True), repeat=len(nodes)):
        refs = {node for node, included in zip(nodes, bits) if included}
        expected = Fraction(sum(not bool(refs & arm) for arm in assignments), len(assignments))
        assert independent_zero_probability(design, refs) == expected
        for focal in nodes:
            # Includes own-reference, impossible exposure, and ineligible focal.
            assert zero_reference_probability(design, focal, refs) == expected


@pytest.mark.parametrize('focal,refs', [('missing', {'a'}), ('a', {'missing'})])
def test_unknown_id_is_not_ignored(focal, refs):
    design = MultiGroupFixedQuotaDesignV25(groups=(('a',), ('b',), ('c',)), treated_quotas=(1, 0, 0))
    with pytest.raises(ValueError, match='Unknown'):
        zero_reference_probability(design, focal, refs)


def test_ht_matches_design_averaged_target_with_unmapped_interference():
    estimate_ht_hajek = pytest.importorskip("pfn_pipeline._internal.estimation.baselines.auxiliary_adjustment.estimators", reason="Optional team estimator; ID probabilities are checked separately").estimate_ht_hajek
    # Deliberately let outcomes depend on assignments outside the listed peers.
    # This verifies the adapter's target on an enumerated example, not a proof of
    # identification for the empirical study or correctness of its measurement.
    groups = (('a', 'b', 'c'), ('d', 'e'), ('f',))
    quotas = (1, 1, 0)
    design = MultiGroupFixedQuotaDesignV25(groups=groups, treated_quotas=quotas)
    arms = [set(sum(parts, ())) for parts in product(
        *(list(combinations(g, q)) for g, q in zip(groups, quotas)))]
    population = ('a', 'd', 'f')
    refs = {'a': {'d'}, 'd': {'a', 'b'}, 'f': {'a', 'd'}}
    p1 = np.array([1-float(zero_reference_probability(design, n, refs[n])) for n in population])
    exposures, outcomes, estimates = [], [], []
    for arm in arms:
        exposure = np.array([bool(refs[n] & arm) for n in population])
        y = np.array([i + 2*('c' in arm) + 3*('e' in arm and n in arm)
                      for i, n in enumerate(population)], dtype=float)
        exposures.append(exposure)
        outcomes.append(y)
        estimate = estimate_ht_hajek(outcomes=y, indicator_a=exposure,
            indicator_b=~exposure, propensity_a=p1, propensity_b=1-p1)
        assert estimate['HT'].supported
        estimates.append(estimate['HT'].estimate)
    exposures, outcomes = np.array(exposures), np.array(outcomes)
    target = np.mean([outcomes[exposures[:, i], i].mean()
        - outcomes[~exposures[:, i], i].mean() for i in range(len(population))])
    assert np.mean(estimates) == pytest.approx(target, abs=1e-12)


def aligned_fixture():
    # Author order 2,1,3 differs from local order 1,2,3. The graph is directed.
    graph = nx.DiGraph([(1, 0)])
    graph.add_node(2)
    author = (np.array([0, 1, 0]), np.array([0, 1, -1]), graph,
        np.array([.3, .2, 1.]), np.array([[2, 1], [1, 1], [3, 1]]), {})
    local = (['1', '2', '3'], np.array([1, 0, 0]), np.array([1, 0, -1]),
        {'1': {'2'}, '2': set(), '3': set()}, np.array([.2, .3, 1.]))
    return local, author


def test_source_comparison_aligns_by_id():
    local, author = aligned_fixture()
    assert align_author_inputs(*local, author)


@pytest.mark.parametrize('mutation', ['edge', 'outcome', 'id', 'probability'])
def test_source_comparison_rejects_semantic_changes(mutation):
    local, author = aligned_fixture()
    if mutation == 'edge':
        author[2].remove_edge(1, 0)
        author[2].add_edge(0, 1)
    elif mutation == 'outcome':
        author[0][0] = 1
    elif mutation == 'id':
        author[4][0, 0] = 1
    else:
        author[3][0] = .5
    with pytest.raises(AssertionError):
        align_author_inputs(*local, author)
