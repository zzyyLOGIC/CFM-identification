"""Source/target fidelity and independent support checks; no fake approval."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations, product

import pytest

from pfn_pipeline._internal.identification.schemas import MultiGroupFixedQuotaDesignV25
from research_partial import directed_event_handoff as bridge
from research_partial.run_leung_handoff import refresh_binding


def inputs():
    nodes = list('abcdefg')
    design = MultiGroupFixedQuotaDesignV25(groups=(tuple('abc'), tuple('de'), tuple('fg')), treated_quotas=(1, 1, 0))
    study = dict(version=bridge.VERSION, node_order=nodes,
        designs={'one': design.model_dump(mode='json')},
        references={'a': ['b', 'd'], 'b': ['a'], 'c': [], 'd': ['a', 'b'], 'e': [], 'f': ['a', 'd'], 'g': []},
        targets=[dict(id='peer', kind='ANY_NOMINATED_INVITED', members=['a', 'd', 'f'],
                      weighting='EQUAL_PERSON', first=1, second=0)],
        outcome_definition='Explicit finite test outcome', source_manifest={'source': 'SYNTHETIC_TEST'},
        conditions=[{'role': 'EXPLICIT_TEST_ONLY'}], additional_constraints=[],
        data_role='FINITE_SAMPLE', direction='NOMINATOR_TO_NOMINEE', target_semantics=bridge.SEMANTICS)
    records = {n: dict(invited=int(n in 'ad'), outcome=float(i % 2)) for i, n in enumerate(nodes)}
    return study, records


def test_every_small_assignment_and_reference_set_matches_native_independent_checker():
    design = MultiGroupFixedQuotaDesignV25(groups=(tuple('abc'), tuple('de'), tuple('fg')), treated_quotas=(1, 1, 0))
    nodes = list('abcdefg')
    arms = [set(sum(parts, ())) for parts in product(
        *(list(combinations(g, q)) for g, q in zip(design.groups, design.treated_quotas)))]
    for bits in product((0, 1), repeat=len(nodes)):
        refs = {n for n, bit in zip(nodes, bits) if bit}
        for focal in nodes:
            expected = {k: F(0) for k in bridge.CELL_KEYS}
            for arm in arms:
                expected[f'{int(focal in arm)}:{int(bool(arm & refs))}'] += F(1, len(arms))
            assert bridge.proposed_joint(design, focal, refs) == expected
            assert bridge.verified_joint(design, focal, refs) == expected


def test_same_target_reaches_retained_ht_with_exact_cell_expansion():
    pytest.importorskip('pfn_pipeline._internal.estimation', reason='Optional full-team estimator; ID probabilities are checked separately')
    study, records = inputs()
    package = bridge.make_package(study, bridge.digest(records))
    answer = bridge.execute_reference(package, study, records)
    result = answer['estimates']['peer']
    assert result['ht'] == pytest.approx(result['expanded_cell_ht'])
    assert answer['replay']['native_support_verifier_used']
    assert not answer['scientific_approval'] and not answer['native_identification_certificate']
    assert not answer['public_pipeline_handoff']


@pytest.mark.parametrize('mutation', ['direction', 'population', 'outcome_definition', 'data_role', 'conditions'])
def test_rehash_does_not_authorize_a_source_change(mutation):
    study, records = inputs()
    package = bridge.make_package(study, bridge.digest(records))
    if mutation == 'direction':
        package['study']['references']['a'].remove('d')
        package['study']['references']['d'].append('d')
    elif mutation == 'population':
        package['study']['targets'][0]['members'][0] = 'b'
    elif mutation == 'outcome_definition':
        package['study']['outcome_definition'] = 'A different outcome'
    elif mutation == 'data_role':
        package['study']['data_role'] = 'EXACT_POPULATION'
    else:
        package['study']['conditions'].append({'role': 'invented_assumption'})
    refresh_binding(package)
    with pytest.raises(ValueError, match='SOURCE_TARGET_BINDING_CHANGED'):
        bridge.verify_package(package, study, bridge.digest(records))


@pytest.mark.parametrize('mutation', ['probability', 'coefficient', 'omit_term', 'approval', 'record'])
def test_incorrect_proof_or_record_is_rejected(mutation):
    study, records = inputs()
    package = bridge.make_package(study, bridge.digest(records))
    if mutation == 'probability':
        package['joint_support']['a']['0:0'] = '1/2'
    elif mutation == 'coefficient':
        package['target_terms']['peer'][0]['coefficient'] = '1/100'
    elif mutation == 'omit_term':
        package['target_terms']['peer'].pop()
    elif mutation == 'approval':
        package['native_identification_certificate'] = True
    else:
        records['a']['outcome'] += 1
    refresh_binding(package)
    with pytest.raises(ValueError):
        bridge.execute_reference(package, study, records)


def test_unavailable_events_are_not_fixed_by_dropping_people():
    study, records = inputs()
    study['targets'][0]['members'] = ['c']  # no nominated peer
    with pytest.raises(ValueError, match='ZERO_EVENT_SUPPORT'):
        bridge.make_package(study, bridge.digest(records))


def test_extra_restrictions_are_not_silently_ignored():
    study, records = inputs()
    study['additional_constraints'] = ['An adopted outcome inequality']
    with pytest.raises(ValueError, match='EXTRA_CONSTRAINT_NOT_SUPPORTED'):
        bridge.make_package(study, bridge.digest(records))


def test_realization_must_obey_stated_quotas_even_with_new_record_hash():
    study, records = inputs()
    records['b']['invited'] = 1
    package = bridge.make_package(study, bridge.digest(records))
    with pytest.raises(ValueError, match='REALIZED_ASSIGNMENT_VIOLATES_DESIGN'):
        bridge.execute_reference(package, study, records)
