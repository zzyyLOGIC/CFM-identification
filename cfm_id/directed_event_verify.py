"""Replay a directed-event theorem instance without importing its producer.

Trusted mathematical rule: randomization + consistency identify a design-
conditional potential mean by the experimental conditional mean. The independent
Core support verifier and exact total-expectation checks instantiate that rule.
This is not Lean verification or empirical proof of the rule's premises.
"""
from fractions import Fraction as F

from .directed_event_binding import digest, verify_package
from .directed_event_contract import RULE, VERSION, REQUIRED, fingerprint, validate


def replay(certificate, expected_problem):
    p = validate(expected_problem)
    if any(p.premises[k].state != 'ASSUMED_FOR_THEOREM' for k in REQUIRED):
        raise ValueError('THEOREM_PREMISE_NOT_DECLARED')
    keys = {'version', 'rule', 'status', 'problem_sha256', 'premises', 'support_and_composition',
            'identified_formula', 'proof_steps', 'scope', 'scientific_approval',
            'production_admission', 'finite_sample_proves_identification', 'binding'}
    if set(certificate) != keys:
        raise ValueError('THEOREM_CERTIFICATE_FIELDS_CHANGED')
    if (certificate['version'] != VERSION or certificate['rule'] != RULE
        or certificate['status'] != 'CONDITIONAL_POINT' or certificate['scope'] != 'IF_DECLARED_PREMISES_HOLD'):
        raise ValueError('THEOREM_RULE_OR_SCOPE_CHANGED')
    if any(certificate[k] is not False for k in
           ('scientific_approval', 'production_admission', 'finite_sample_proves_identification')):
        raise ValueError('CONDITIONAL_PROOF_CANNOT_APPROVE_STUDY')
    if certificate['binding'] != digest({k: v for k, v in certificate.items() if k != 'binding'}):
        raise ValueError('THEOREM_CERTIFICATE_CHANGED')
    if certificate['problem_sha256'] != fingerprint(p) or certificate['premises'] != p.model_dump(mode='json')['premises']:
        raise ValueError('THEOREM_SOURCE_OR_PREMISE_BINDING_CHANGED')
    steps = certificate['proof_steps']
    expected_steps = [
        ('CONSISTENCY_AND_FULL_VECTOR_RANDOMIZATION', 'DESIGN_CONDITIONAL_POTENTIAL_MEAN_EQUALS_EXPERIMENTAL_CELL_MEAN'),
        ('POSITIVE_EVENT_SUPPORT', 'ALL_TARGET_CONDITIONAL_MEANS_DEFINED'),
        ('TOTAL_EXPECTATION_UNDER_SAME_Q', 'OWN_OR_EVENT_COORDINATE_MARGINALIZED'),
        ('FIXED_POPULATION_LINEARITY', 'DECLARED_FIRST_MINUS_SECOND_TARGET'),
    ]
    if (len(steps) != len(expected_steps) or any(set(s) != {'rule', 'result'} or
        (s['rule'], s['result']) != expected for s, expected in zip(steps, expected_steps))):
        raise ValueError('IDENTIFICATION_DERIVATION_CHANGED')
    checked = verify_package(certificate['support_and_composition'], p.study,
                             'NO_SAMPLE_VALUES_USED_IN_IDENTIFICATION')
    targets = {t['id']: t for t in p.study['targets']}
    formulas = certificate['identified_formula']
    if len(formulas) != len(targets) or {f['target_id'] for f in formulas} != set(targets):
        raise ValueError('FORMULA_TARGET_COVERAGE_CHANGED')
    for formula in formulas:
        if set(formula) != {'target_id', 'operation', 'terms'} or formula['operation'] != 'LINEAR_COMBINATION':
            raise ValueError('FORMULA_OPERATION_CHANGED')
        expected = {(t['node'], t['cell']): F(t['coefficient'])
                    for t in certificate['support_and_composition']['target_terms'][formula['target_id']]}
        found = {}
        for term in formula['terms']:
            if set(term) != {'coefficient', 'operator', 'node', 'outcome', 'own', 'nominated_event', 'context'}:
                raise ValueError('FORMULA_TERM_FIELDS_CHANGED')
            if (term['operator'] != 'EXPERIMENTAL_CONDITIONAL_MEAN' or term['outcome'] != p.information.outcome
                or term['context'] != p.information.context or type(term['own']) is not int
                or type(term['nominated_event']) is not int or term['own'] not in (0, 1) or term['nominated_event'] not in (0, 1)):
                raise ValueError('FORMULA_INFORMATION_SEMANTICS_CHANGED')
            key = (term['node'], f"{term['own']}:{term['nominated_event']}")
            if key in found:
                raise ValueError('DUPLICATE_FORMULA_CELL')
            found[key] = F(term['coefficient'])
        if found != expected:
            raise ValueError('FORMULA_DOES_NOT_MATCH_VERIFIED_TARGET')
    return dict(passed=True, status='CONDITIONAL_POINT', proof_scope='IF_DECLARED_PREMISES_HOLD',
        source_target_bound=True, mean_terms=checked['mean_terms'],
        scientific_approval=False, production_admission=False,
        certificate_kind='DIRECTED_EVENT_CONDITIONAL_THEOREM', lean_verified=False)
