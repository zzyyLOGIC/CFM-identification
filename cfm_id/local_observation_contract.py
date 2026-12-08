"""Bind recorded variables to a symbolic observed-law functional.

This never substitutes empirical values for population means. Measurement
coverage and the nature of the source remain separately audited claims.
"""
from copy import deepcopy
from fractions import Fraction as F


def canonical_target(target):
    result=deepcopy(target)
    if target.get('weight_basis')!='PROPORTIONAL_AVERAGE':return result,None
    weights=target.get('weights')
    if not weights:return result,None
    values={n:F(v) for n,v in weights.items()}
    total=sum(values.values(),F(0))
    if any(v<0 for v in values.values()) or total<=0:
        raise ValueError('LOCAL_INVALID_PROPORTIONAL_AVERAGE')
    result['weights']={n:str(v/total) for n,v in values.items()}
    return result,dict(rule='DECLARED_PROPORTIONAL_WEIGHTED_AVERAGE',
        source_weights=deepcopy(weights),denominator=str(total),weights=deepcopy(result['weights']))


def target_study(reading,target):
    """An outcome-specific copy, never an in-place alteration of source facts."""
    outcome=target.get('outcome')
    if outcome is None:return reading
    result=deepcopy(reading)
    for key in ('outcome','outcome_kind','outcome_unit'):
        result['study']['value'][key]=outcome[key]
    result['outcome_bounds']=(dict(value=deepcopy(outcome['bounds']),evidence=[])
        if outcome.get('bounds') else None)
    return result


def observed_operator(info):
    if info['availability']!='FINITE_SAMPLE' or info['operator']!='FINITE_SAMPLE':return None
    obs=info.get('observation') or {}
    if 'treatment_matches_definition' in obs and obs['treatment_matches_definition'] is not True:return None
    if info['same_scope'] is True and all(obs.get(k) is True for k in (
            'complete_assignment_recorded','outcomes_with_assignment','complete_outcome_recording')):
        return 'NODE_FULL_LAW'
    return None


def information_basis(info):
    return dict(kind='OBSERVED_LAW_FUNCTIONAL',source_nature='FINITE_SAMPLE',
        numeric_population_known=False,empirical_values_substituted=False,
        observation=deepcopy(info['observation']),outcome_nodes=deepcopy(info['outcome_nodes']),
        operator=observed_operator(info))


def bounded_mean_basis(reading,nodes):
    """A defined bounded outcome implies finite means; sample extrema do not."""
    from .point_outcome_domain import validate
    limits=validate(reading)
    binary=reading['study']['value']['outcome_kind']=='binary'
    if not nodes or not (binary or all(n in limits and all(v is not None for v in limits[n]) for n in nodes)):
        return None
    return dict(rule='BOUNDED_OUTCOME_IMPLIES_FINITE_EVENT_MEAN',nodes=sorted(nodes),
        source=deepcopy(reading['study'] if binary else reading['outcome_bounds']))


def observational_bounded_mean_basis(facts):
    """Translate the audited observational domain to the existing moment check.

    The source declaration stays unchanged. Only all-target outcome definitions
    (or the declared binary outcome type) supply a bound; never sample extrema.
    """
    st=facts['study'];nodes=facts['target']['population'];raw=facts.get('outcome_definition_range')
    if not nodes or facts['assumptions']['finite_conditional_first_moments']['value'] is not None:return None
    binary=st['outcome_kind']=='BINARY'
    if not binary and (not raw or raw.get('basis')!='OUTCOME_DEFINITION'
            or raw.get('scope')!='ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES' or not raw.get('source_ids')):return None
    rows=[]
    if raw and raw.get('basis')=='OUTCOME_DEFINITION' and raw.get('scope')=='ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES':
        rows=[dict(node=n,lower=raw['lower'],upper=raw['upper'],range_basis='DECLARED_SUPPORT',
            assignment_scope='ALL_ASSIGNMENTS',unit=raw.get('unit')) for n in nodes]
    translated=dict(study=dict(value=dict(outcome_kind='binary' if binary else 'continuous',
        period=st['context'],outcome_unit=(raw or {}).get('unit'))),network=dict(value=dict(nodes=st['nodes'])),
        outcome_bounds=dict(value=dict(ranges=rows)))
    result=bounded_mean_basis(translated,set(nodes))
    if result:result['source']=deepcopy(st if binary else raw)
    return result
