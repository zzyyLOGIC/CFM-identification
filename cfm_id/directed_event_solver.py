"""Conditional theorem instance; original count kernels and formulas are reused.

No business reader, scientific confirmation, or production POINT is issued here.
"""
from copy import deepcopy

from .directed_event_binding import digest, make_package
from .directed_event_contract import RULE, VERSION, admission_diagnostic, fingerprint, validate


def derive(problem):
    problem = validate(problem)
    admission = admission_diagnostic(problem)
    if admission['state'] != 'CONDITIONAL_THEOREM_ONLY':
        return dict(version=VERSION, status=admission['state'], conditions=admission['conditions'], certificate=None)
    try:
        support = make_package(problem.study, 'NO_SAMPLE_VALUES_USED_IN_IDENTIFICATION')
    except ValueError as exc:
        if str(exc).startswith('ZERO_EVENT_SUPPORT'):
            return dict(version=VERSION, status='TARGET_EVENT_UNDEFINED', reason=str(exc), certificate=None)
        raise
    formula = []
    for target in problem.study['targets']:
        terms = []
        for term in support['target_terms'][target['id']]:
            a, s = map(int, term['cell'].split(':'))
            terms.append(dict(coefficient=term['coefficient'], operator='EXPERIMENTAL_CONDITIONAL_MEAN',
                node=term['node'], outcome='Y_obs', own=a, nominated_event=s, context='W'))
        formula.append(dict(target_id=target['id'], operation='LINEAR_COMBINATION', terms=terms))
    certificate = dict(version=VERSION, rule=RULE, status='CONDITIONAL_POINT',
        problem_sha256=fingerprint(problem), premises=problem.model_dump(mode='json')['premises'],
        support_and_composition=support, identified_formula=formula,
        proof_steps=[
            dict(rule='CONSISTENCY_AND_FULL_VECTOR_RANDOMIZATION',
                 result='DESIGN_CONDITIONAL_POTENTIAL_MEAN_EQUALS_EXPERIMENTAL_CELL_MEAN'),
            dict(rule='POSITIVE_EVENT_SUPPORT', result='ALL_TARGET_CONDITIONAL_MEANS_DEFINED'),
            dict(rule='TOTAL_EXPECTATION_UNDER_SAME_Q', result='OWN_OR_EVENT_COORDINATE_MARGINALIZED'),
            dict(rule='FIXED_POPULATION_LINEARITY', result='DECLARED_FIRST_MINUS_SECOND_TARGET'),
        ],
        scope='IF_DECLARED_PREMISES_HOLD', scientific_approval=False,
        production_admission=False, finite_sample_proves_identification=False)
    certificate['binding'] = digest(certificate)
    return dict(version=VERSION, status='CONDITIONAL_POINT', certificate=deepcopy(certificate))
