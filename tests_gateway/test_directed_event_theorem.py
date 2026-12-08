"""Theorem identity, source fidelity and rejection gates, not real-world proof."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import combinations, product

import pytest

from cfm_id.directed_event_binding import digest
from cfm_id.directed_event_contract import DirectedEventProblem
from cfm_id.directed_event_solver import derive
from cfm_id.directed_event_verify import replay
from cfm_id.directed_event_exchange import execute_local
from research_partial.run_leung_conditional_theorem import declared_problem, changed
from tests_gateway.test_directed_event_handoff import inputs


def test_certificate_roundtrip_and_same_target_estimator():
    pytest.importorskip("pfn_pipeline._internal.estimation", reason="Optional full-team estimator; mathematical ID/replay is tested independently")
    study, records = inputs()
    p = declared_problem(study)
    c = derive(p)['certificate']
    restored = DirectedEventProblem.model_validate_json(p.model_dump_json())
    assert replay(c, restored)['passed']
    receipt = execute_local(c, restored, records, expected_records_sha256=digest(records))
    assert receipt['numerical_receipt']['estimates']['peer']['ht'] == pytest.approx(
        receipt['numerical_receipt']['estimates']['peer']['expanded_cell_ht'])
    assert not receipt['scientific_approval'] and not receipt['public_pipeline_handoff']


@pytest.mark.parametrize('state,expected', [('UNRESOLVED', 'NEEDS_PREMISE_DECLARATION'), ('REJECTED', 'METHOD_PREMISE_REJECTED')])
def test_missing_or_rejected_premise_never_produces_a_certificate(state, expected):
    study, _ = inputs()
    raw = declared_problem(study).model_dump(mode='python')
    raw['premises']['full_vector_randomization']['state'] = state
    answer = derive(DirectedEventProblem.model_validate(raw))
    assert answer['status'] == expected and answer['certificate'] is None


@pytest.mark.parametrize('change', ['sign', 'own', 'event', 'outcome', 'rule', 'approval', 'status'])
def test_modified_proof_is_rejected_even_after_rehash(change):
    study, _ = inputs()
    p = declared_problem(study)
    c = derive(p)['certificate']
    term = c['identified_formula'][0]['terms'][0]
    if change == 'sign': term['coefficient'] = str(-F(term['coefficient']))
    elif change == 'own': term['own'] = 1-term['own']
    elif change == 'event': term['nominated_event'] = 1-term['nominated_event']
    elif change == 'outcome': term['outcome'] = 'Y_other'
    elif change == 'rule': c['proof_steps'].pop()
    elif change == 'approval': c['scientific_approval'] = True
    else: c['status'] = 'POINT'
    with pytest.raises(ValueError): replay(changed(c), p)


def test_sample_does_not_become_population_information():
    study, _ = inputs()
    raw = declared_problem(study).model_dump(mode='python')
    raw['information']['finite_sample_is_population'] = True
    with pytest.raises(ValueError): DirectedEventProblem.model_validate(raw)


def test_missing_symbolic_scope_is_not_auto_completed():
    study, _ = inputs()
    raw = declared_problem(study).model_dump(mode='python')
    raw['information']['nodes'].pop()
    with pytest.raises(ValueError, match='SYMBOLIC_INFORMATION_DOES_NOT_COVER_TARGET'):
        derive(DirectedEventProblem.model_validate(raw))


def test_zero_event_not_reported_as_nonidentification():
    study, _ = inputs()
    study['targets'][0]['members'] = ['c']
    answer = derive(declared_problem(study))
    assert answer['status'] == 'TARGET_EVENT_UNDEFINED' and answer['certificate'] is None


def test_formula_identity_on_entire_finite_outcome_basis():
    # All basis schedules span arbitrary interference outcomes on this design.
    # No exposure-sufficiency condition is used, and no fitted estimate is used.
    study, _ = inputs()
    p = declared_problem(study)
    c = derive(p)['certificate']
    replay(c, p)
    d = study['designs']['one']
    arms = [set(sum(parts, ())) for parts in product(
        *(list(combinations(g, q)) for g, q in zip(d['groups'], d['treated_quotas'])))]
    members = study['targets'][0]['members']
    cells = {(n, j): (int(n in arm), int(bool(set(study['references'][n]) & arm)))
             for n in members for j, arm in enumerate(arms)}
    for outcome_node in members:
        for outcome_arm in range(len(arms)):
            # Potential outcome 1 at exactly one node/assignment, 0 otherwise.
            target, observed_formula = F(0), F(0)
            for n in members:
                for s, sign in ((1, 1), (0, -1)):
                    event_arms = [j for j in range(len(arms)) if cells[n, j][1] == s]
                    target += F(sign, len(members)) * F(
                        int(n == outcome_node and outcome_arm in event_arms), len(event_arms))
            for term in c['identified_formula'][0]['terms']:
                n = term['node']
                compatible = [j for j in range(len(arms)) if cells[n, j] == (term['own'], term['nominated_event'])]
                observed_formula += F(term['coefficient']) * F(
                    int(n == outcome_node and outcome_arm in compatible), len(compatible))
            assert target == observed_formula


def test_same_marginals_allow_cross_context_dependence_and_outcome_interference():
    # Keep the local quota laws, but vary the coupling between contexts.
    study, _ = inputs()
    local_nodes = study['node_order'][:]
    first_design = study['designs']['one']
    second_design = deepcopy(first_design)
    second_design['groups'] = [[n+'2' for n in g] for g in first_design['groups']]
    study['designs']['two'] = second_design
    study['node_order'] += [n+'2' for n in local_nodes]
    study['references'].update({n+'2': [j+'2' for j in study['references'][n]] for n in local_nodes})
    p = declared_problem(study)
    certificate = derive(p)['certificate']
    replay(certificate, p)
    local_arms = [set(sum(parts, ())) for parts in product(
        *(list(combinations(g, q)) for g, q in zip(first_design['groups'], first_design['treated_quotas'])))]
    pairs = {
        'independent': list(product(range(len(local_arms)), repeat=2)),
        'coupled': [(j, j) for j in range(len(local_arms))],
        'shifted': [(j, (j+2) % len(local_arms)) for j in range(len(local_arms))],
    }
    contrasts = []
    members = study['targets'][0]['members']
    for coupling in pairs.values():
        assignments = [local_arms[j] | {n+'2' for n in local_arms[k]} for j, k in coupling]
        cells = {(n, j): (int(n in arm), int(bool(set(study['references'][n]) & arm)))
                 for n in members for j, arm in enumerate(assignments)}
        # The target population is in context one; outcomes depend on context two.
        outcomes = {j: int('a2' in arm) for j, arm in enumerate(assignments)}
        direct, expanded = F(0), F(0)
        for n in members:
            for s, sign in ((1, 1), (0, -1)):
                rows = [j for j in range(len(assignments)) if cells[n, j][1] == s]
                direct += F(sign, len(members)) * F(sum(outcomes[j] for j in rows), len(rows))
        for term in certificate['identified_formula'][0]['terms']:
            rows = [j for j in range(len(assignments)) if
                    cells[term['node'], j] == (term['own'], term['nominated_event'])]
            expanded += F(term['coefficient']) * F(sum(outcomes[j] for j in rows), len(rows))
        assert expanded == direct
        contrasts.append(direct)
    # Identical marginals do not imply identical conditional outcome means.
    assert len(set(contrasts)) > 1
