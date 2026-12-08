"""Declared mathematical model for directed, design-averaged event effects.

This is an additive contract; the old undirected schemas and scientific gates
are untouched. A theorem-premise declaration is NOT an approved study receipt.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .directed_event_binding import digest, validate_study

VERSION = 'directed-event-conditional-theorem/1'
RULE = 'DESIGN_AVERAGED_EVENT_MEAN_BY_RANDOMIZATION_AND_CONSISTENCY'
REQUIRED = (
    'full_vector_randomization', 'consistency', 'fixed_pretreatment_references',
    'finite_conditional_first_moments', 'declared_event_assignment_marginals',
)


class Premise(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    state: Literal['ASSUMED_FOR_THEOREM', 'UNRESOLVED', 'REJECTED']
    scope: Literal['FULL_SOURCE_EXPERIMENT']
    explanation: str
    source: str


class PopulationInformation(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    role: Literal['SYMBOLIC_EXPERIMENTAL_POPULATION_LAW']
    nodes: list[str]
    outcome: Literal['Y_obs']
    context: Literal['W']
    coverage: Literal['POSITIVE_OWN_AND_NOMINATED_EVENT_CELLS']
    finite_sample_is_population: Literal[False]


class DirectedEventProblem(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, frozen=True)
    version: Literal['directed-event-conditional-theorem/1'] = VERSION
    study: dict
    premises: dict[str, Premise]
    information: PopulationInformation
    assignment_law: Literal['ACTUAL_SOURCE_DESIGN_Q']
    outside_recorded_contexts: Literal['NO_INDEPENDENCE_OR_NO_INTERFERENCE_ADDED']
    proof_scope: Literal['IF_DECLARED_PREMISES_HOLD']


def validate(problem):
    if type(problem) is not DirectedEventProblem:
        raise ValueError('TYPED_DIRECTED_EVENT_PROBLEM_REQUIRED')
    problem = DirectedEventProblem.model_validate(problem.model_dump(mode='python'))
    validate_study(problem.study)
    if set(problem.premises) != set(REQUIRED):
        raise ValueError('EXACT_PREMISE_REGISTER_REQUIRED')
    if any(not p.source.strip() or not p.explanation.strip() for p in problem.premises.values()):
        raise ValueError('PREMISE_SOURCE_REQUIRED')
    nodes = set(problem.study['node_order'])
    required = set().union(*(set(t['members']) for t in problem.study['targets']))
    supplied = problem.information.nodes
    if len(set(supplied)) != len(supplied) or not set(supplied) <= nodes:
        raise ValueError('INVALID_INFORMATION_NODE_SCOPE')
    if not required <= set(supplied):
        raise ValueError('SYMBOLIC_INFORMATION_DOES_NOT_COVER_TARGET')
    return problem


def fingerprint(problem):
    return digest(validate(problem).model_dump(mode='json'))


def admission_diagnostic(problem):
    """Declared hypotheses enable a conditional theorem only, not production."""
    problem = validate(problem)
    rejected = [k for k in REQUIRED if problem.premises[k].state == 'REJECTED']
    missing = [k for k in REQUIRED if problem.premises[k].state == 'UNRESOLVED']
    if rejected:
        return dict(state='METHOD_PREMISE_REJECTED', conditions=rejected)
    if missing:
        return dict(state='NEEDS_PREMISE_DECLARATION', conditions=missing)
    return dict(state='CONDITIONAL_THEOREM_ONLY', conditions=[])
