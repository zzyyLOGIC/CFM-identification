"""Local, conditional mean-comparability analysis with the existing symbolic LP.

This is a mathematical scenario calculation, not an external scientific review.
Sample means are evaluated only after the symbolic certificate has been checked.
No statement here relaxes between-network isolation or models within-network
spillovers individually. The public submit() review gate remains untouched.
"""
from copy import deepcopy
from fractions import Fraction as Q

from cfm_id import symbolic_mean_joint as route
from cfm_id.symbolic_mean_contract import validate
from cfm_id_bridge.scientific_binding import sha
from .mean_restriction_edits import compile_deviation


def affine(constant='0', **coefficients):
    return dict(constant=constant, coefficients=coefficients)


def prepare(target, sources, *, first_share='1/2', separated_networks,
            adopted_extra_restrictions=()):
    """Keep a supplied target, but permit only the supported bounded network unit.

    first_share is the fixed mixture weight, NOT an inferred randomization claim.
    delta is a hypothetical bound on mean selection bias. No positive value is
    attributed to the study, and delta=0 does not prove physical randomization.
    """
    base = dict(scientific_approval=False, production_admission=False,
                estimation_handoff_allowed=False, public_pipeline_executed=False)
    if separated_networks is not True:
        return dict(base, state='MODEL_REVIEW_REQUIRED',
                    reason='BETWEEN_NETWORK_INTERFERENCE_NOT_EXPRESSED', problem=None)
    if adopted_extra_restrictions:
        return dict(base, state='UNSUPPORTED',
                    reason='ADDITIONAL_RESTRICTIONS_NOT_EXPRESSED', problem=None)
    paired = (target.get('version') == 'paired-network-summary/1'
        and target.get('unit') == 'network_process' and target.get('weighting') == 'EQUAL_PAIRS'
        and target.get('outcome_range') == ['0', '1']
        and target.get('operation') == 'FIRST_MINUS_SECOND'
        and (target.get('first'), target.get('second')) == (1, 0))
    if not paired and (target.get('unit') != 'network_diffusion_process'
            or target.get('weighting') != 'EQUAL_TRIALS'
            or target.get('operation') != 'FIRST_MINUS_SECOND'
            or (target.get('first'), target.get('second')) != (1, 0)
            or target.get('units') != 'fraction of human participants registered'):
        return dict(base, state='UNSUPPORTED', reason='TARGET_OUTSIDE_PILOT_SCOPE', problem=None)
    p = Q(first_share)
    if not 0 < p < 1:
        raise ValueError('BOTH_REGIME_GROUPS_REQUIRED')
    source_text = dict(sources)
    source_text['sensitivity_scenario'] = (
        'Hypothetical comparison, not an additional condition claimed by the paper. '
        'x=E[Y(1)|A=0], y=E[Y(0)|A=1]; observed population conditional means '
        'are m1=E[Y|A=1], m0=E[Y|A=0]. Consistency and separate network '
        'processes are retained. The proportion outcome is bounded by definition. '
        '|x-m1|<=delta and |y-m0|<=delta. Delta is not an effect bound, '
        'cross-network transmission rate, significance level, or data estimate. '
        'Delta=0 retains mean comparability; delta=1 imposes no extra mean '
        'comparability restriction beyond [0,1]. Finite sample means are not '
        'population means. Target binding: ' + sha(target))
    params = [dict(id=k, description=description, lower='0', upper='1',
                   source_ids=['sensitivity_scenario']) for k, description in (
        ('m1', 'Unknown population outcome mean in first regime group'),
        ('m0', 'Unknown population outcome mean in second regime group'),
        ('delta', 'Hypothetical maximum difference in counterfactual group means'))]
    constraints = []
    for unknown, observed in (('x', 'm1'), ('y', 'm0')):
        compiled = compile_deviation([dict(coefficients={unknown:'1'},relation='EQ',rhs=affine(**{observed:'1'}))],
            affine(delta='1'), le_only=True, parameter_domains={'delta':['0','1']})
        for side, row in zip(('upper','lower'), compiled['generated_rows']):
            constraints.append(dict(id=f'{unknown}_deviation_{side}', **row,
                adoption='ADOPTED', source_ids=['sensitivity_scenario']))
    problem = dict(version=route.VERSION, model=route.MODEL, outcome_domain='REAL',
        context='Conditional network-level mean comparison; target=' + sha(target),
        target_description='First minus second network regime mean; fixed target=' + sha(target),
        target={'x': str(1-p), 'y': str(-p)},
        target_offset=affine(m1=str(p), m0=str(-(1-p))), parameters=params,
        coordinates=[dict(id=k, description=description, lower=affine(), upper=affine('1'),
            known=None, source_ids=['sensitivity_scenario']) for k, description in (
            ('x', 'First regime potential mean among second regime networks'),
            ('y', 'Second regime potential mean among first regime networks'))],
        constraints=constraints, sources=source_text,
        information='POPULATION_MEANS', model_complete=True, unresolved=[],
        additional_restrictions=[])
    problem = validate(problem).model_dump()
    return dict(base, state='MATHEMATICAL_SCENARIO_PREPARED', reason=None,
                target=deepcopy(target), target_sha256=sha(target), first_share=str(p),
                problem=problem, public_review=route.submit(problem, None),
                information_role='UNKNOWN_POPULATION_PARAMETERS_NOT_SAMPLE_EQUALITIES')


def certify(prepared):
    """Run the mathematical kernel only; do not invent an external review."""
    if prepared.get('state') != 'MATHEMATICAL_SCENARIO_PREPARED':
        raise ValueError('SCENARIO_NOT_PREPARED')
    if (sha(prepared['target']) != prepared['target_sha256']
            or prepared['problem']['context'] !=
            'Conditional network-level mean comparison; target=' + sha(prepared['target'])):
        raise ValueError('TARGET_CHANGED')
    problem = prepared['problem']
    cert = route.solve(problem)
    if not route.replay(cert, problem):
        raise ValueError('SYMBOLIC_CERTIFICATE_FAILED')
    package = dict(prepared, state='CONDITIONAL_MATHEMATICAL_COMPARISON',
                   certificate=cert, independent_replay=True)
    package['binding'] = sha(package)
    return package


def evaluate_sample(package, *, target, m1, m0, delta, source_binding):
    """Numerical plug-in evaluation. It never asserts a confidence interval."""
    if sha({k: v for k, v in package.items() if k != 'binding'}) != package['binding']:
        raise ValueError('SENSITIVITY_PACKAGE_CHANGED')
    if sha(target) != package['target_sha256']:
        raise ValueError('TARGET_CHANGED')
    if not source_binding:
        raise ValueError('SAMPLE_SOURCE_BINDING_REQUIRED')
    values = {k: str(Q(v)) for k, v in [('m1', m1), ('m0', m0), ('delta', delta)]}
    result = route.evaluate(package['certificate'], package['problem'], values)
    if result['status'] == 'INCOMPATIBLE':
        raise ValueError('SCENARIO_INCOMPATIBLE')
    return dict(state='SAMPLE_PLUGIN_ONLY', lower=result['lower'], upper=result['upper'],
                parameters=values, target_sha256=sha(target), sample_binding=source_binding,
                symbolic_certificate_sha256=package['certificate']['certificate_sha256'],
                certificate_value_verified=True, interval_kind='ESTIMATED_IDENTIFICATION_ENDPOINTS',
                confidence_interval=False, population_endpoints_known=False,
                scientific_approval=False, production_admission=False,
                delta_from_paper=False, pfn_executed=False)
