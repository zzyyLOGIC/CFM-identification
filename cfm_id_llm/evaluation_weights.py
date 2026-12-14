"""Exact input weights; no fitting, normalization or scientific approval."""
from fractions import Fraction


def selected(target):
    population=target.get('population')
    if not population or len(set(population))!=len(population):
        raise ValueError('EVALUATION_POPULATION_REQUIRED')
    mode=target.get('aggregation')
    explicit=target.get('aggregation_weights')
    if mode=='WEIGHTED_MEAN':
        if not isinstance(explicit,dict) or set(explicit)!=set(population):
            raise ValueError('EVALUATION_WEIGHT_SCOPE_MISMATCH')
        if any(not isinstance(v,str) for v in explicit.values()):
            raise ValueError('EVALUATION_EXACT_WEIGHT_STRINGS_REQUIRED')
        weights={n:Fraction(explicit[n]) for n in population}
        if any(w<0 for w in weights.values()) or sum(weights.values())!=1:
            raise ValueError('EVALUATION_WEIGHTS_MUST_SUM_TO_ONE')
        return weights
    if explicit is not None:raise ValueError('EVALUATION_WEIGHTS_WITHOUT_WEIGHTED_TARGET')
    if mode not in ('SINGLE','EQUAL_MEAN') or (mode=='SINGLE' and len(population)!=1):
        raise ValueError('EXPLICIT_LOCAL_EVALUATION_REQUIRED')
    return {n:Fraction(1,len(population)) for n in population}
