"""Range/deviation overlays on the unchanged full-assignment decomposition.

This is an input conversion for the existing REAL/BINARY mean solvers, not a
new causal-model theorem. Each caller must retain and check its other premises.
"""
from copy import deepcopy
from fractions import Fraction as F
import json

from cfm_id.observational_policy_bounds import project as binary_project, affine
from cfm_id_llm.compact_study import digest
from .mean_restriction_edits import compile_deviation, replay_compilation, tolerance


def policy_range_facts(reading):
    """Exact identity view for the shared, source-bound range declaration."""
    study = reading['study']['value']
    return dict(study=dict(outcome_kind=study['outcome_kind'].upper(), outcome=study['outcome']),
                target=dict(policy=deepcopy(reading['target']['value']),
                            population=deepcopy(reading['network']['value']['nodes'])),
                conditioning=dict(background=study['fixed_background'], period=study['period']))


def project(reading, catalog, *, range_binding=None, mean_tolerance=None):
    problem, original = binary_project(reading, catalog)
    if range_binding is None and mean_tolerance is None:
        return problem, original
    lower, upper = ('0', '1') if range_binding is None else (
        range_binding['declaration'][k] for k in ('lower', 'upper'))
    width = F(upper) - F(lower)
    delta = None if mean_tolerance is None else tolerance(mean_tolerance, maximum=str(width))
    symbolic = problem['version'] == 'symbolic-mean-joint-1'
    residual_ids = {row['id'] for row in original['residual_means']}
    queries = {(row['unit'], tuple(row['assignment'])): row['id'] for row in original['parameter_queries']}
    provenance = []

    def add_source(sid, text):
        if sid in catalog or sid in problem['sources']:
            raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
        problem['sources'][sid] = text
        provenance.append(sid)

    if range_binding is not None:
        add_source('hypothesis/confirmed_outcome_definition',
            'User-confirmed original outcome definition; not machine-approved semantics: ' +
            json.dumps(range_binding, ensure_ascii=False, sort_keys=True))
        problem['outcome_domain'] = 'REAL'
        for parameter in problem.get('parameters', []):
            parameter.update(lower=lower, upper=upper)
        for coordinate in problem['coordinates']:
            if coordinate['id'] in residual_ids:
                coordinate.update(lower=affine(lower) if symbolic else lower,
                                  upper=affine(upper) if symbolic else upper)

    deviation = None
    if delta is not None:
        sid = 'hypothesis/full_assignment_selection_mean_deviation'
        add_source(sid, 'Hypothetical replacement for each original target unit and full assignment: '
            'abs(E[Y_i(z)|A!=z,W]-E[Y_i^obs|A=z,W]) <= ' + delta +
            '. Not exposure-level equality, a fitted bias, or scientific approval.')
        relations = []
        for residual in original['residual_means']:
            pid = queries.get((residual['unit'], tuple(residual['assignment'])))
            if pid is None:
                raise ValueError('SELECTION_DEVIATION_REQUIRES_POSITIVE_ASSIGNMENT_SUPPORT')
            if F(delta) < width:
                relations.append(dict(coefficients={residual['id']: '1'}, relation='EQ',
                                      rhs=affine(coefficients={pid: '1'})))
        compiled = compile_deviation(relations, delta)
        if not replay_compilation(relations, delta, compiled):
            raise ValueError('ASSIGNMENT_MEAN_DEVIATION_COMPILATION_FAILED')
        source_ids = list(problem['sources'])
        problem['constraints'] = [dict(id='assignment_deviation_' + str(i + 1), **row,
            adoption='ADOPTED', source_ids=source_ids) for i, row in enumerate(compiled['generated_rows'])]
        deviation = dict(version='full-assignment-selection-mean-deviation/1', tolerance=delta,
            definition='abs(E[Y_i(z)|A!=z,W]-E[Y_i^obs|A=z,W])<=delta',
            scope='original target units and positive-probability complete assignments',
            compilation=compiled, source_id=sid, zero_recovers_mean_formula_only=True,
            original_exchangeability_retained=False, vacuous_under_declared_range=F(delta) == width)
    for row in problem.get('parameters', []) + problem['coordinates']:
        row['source_ids'] = list(dict.fromkeys([*row['source_ids'], *provenance]))
    projection = dict(version='bounded-full-assignment-mean-projection/1',
        reading_sha256=digest(reading), parameter_queries=deepcopy(original['parameter_queries']),
        residual_means=deepcopy(original['residual_means']), identity=original['identity'],
        original_decomposition_sha256=digest(original), problem_sha256=digest(problem),
        outcome_range=deepcopy(range_binding), mean_deviation=deviation,
        scope='Declared outcome range and selected mean deviation only; caller retains other premises. '
              'An outer projection for the original causal model; no new scientific approval.',
        sharp_for_original_model=False)
    return problem, projection
