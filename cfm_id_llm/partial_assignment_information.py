"""Explicit partial probability information, never a complete POINT source."""
from fractions import Fraction as F

OPERATORS={'STRATIFIED_ARM_LAW','NODEWISE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'}


def declared(info):
    if hasattr(info,'model_dump'):info=info.model_dump(mode='json')
    def claim(key,value):
        row=info.get(key) or {}
        return row.get('value') is value and bool(row.get('source_ids'))
    return (info.get('operator') in OPERATORS
        and info.get('availability')=='SYMBOLIC_POPULATION_OPERATOR'
        and claim('assignment_law_complete',False)
        and claim('population_strata_complete',True)
        and claim('complete_law_and_mean_scope',False)
        and (info.get('all_positive_mean_cells') or {}).get('value') is not True)


def validate(info,nodes):
    """Check every supplied coordinate without completing any probability."""
    from .network_policy_reading import exact_number
    if not declared(info):raise ValueError('EXPLICIT_PARTIAL_ASSIGNMENT_SCOPE_REQUIRED')
    if hasattr(info,'model_dump'):info=info.model_dump(mode='json')
    def number(x):
        exact_number(x)
        return F(x)
    def masses(rows,field):
        values=[number(r[field]) for r in rows]
        if not values or any(x<=0 for x in values) or sum(values,F(0))!=1:
            raise ValueError('COMPLETE_POSITIVE_POPULATION_MASSES_REQUIRED')
    def probabilities(vector):
        if vector is None:return
        if set(vector)!=set(nodes):raise ValueError('PARTIAL_PROBABILITY_REQUIRES_EXPLICIT_NODE_KEYS')
        if any(not 0<=number(v)<=1 for v in vector.values() if v is not None):
            raise ValueError('PROBABILITY_OUTSIDE_UNIT_INTERVAL')
    rows=info['strata'] if info['operator']=='STRATIFIED_ARM_LAW' else info['profiles']
    masses(rows,'mass')
    if any(not r['label'].strip() or not r.get('source_ids') for r in rows):
        raise ValueError('POPULATION_ROW_LABEL_AND_SOURCE_REQUIRED')
    if len({r['label'] for r in rows})!=len(rows):raise ValueError('DUPLICATE_POPULATION_ROW')
    for row in rows:
        if info['operator'].startswith('NODEWISE'):
            if set(row['features'])!=set(nodes) or any(v not in (0,1) for v in row['features'].values()):
                raise ValueError('COMPLETE_BINARY_FEATURE_PROFILE_REQUIRED')
        if info['operator']=='NODEWISE_MIXTURE_ARM_LAW':
            if row.get('probabilities') is not None:raise ValueError('UNUSED_PROFILE_PROBABILITIES')
            if row['mixture_components']:
                masses(row['mixture_components'],'weight')
                for component in row['mixture_components']:
                    if not component.get('source_ids'):raise ValueError('MIXTURE_COMPONENT_SOURCE_REQUIRED')
                    probabilities(component['probabilities'])
        else:
            if row.get('mixture_components'):raise ValueError('UNUSED_PROFILE_MIXTURE')
            probabilities(row['probabilities'])
    if info['operator'].startswith('NODEWISE'):
        if len({tuple(r['features'][n] for n in nodes) for r in rows})!=len(rows):
            raise ValueError('DUPLICATE_FULL_FEATURE_CONFIGURATION')
    seen=set()
    for c in info['covered_cells']:
        key=(c['node'],c['own'],c['exposure'],c.get('stratum'),c.get('own_feature'),c.get('neighbor_feature_count'))
        if key in seen:raise ValueError('DUPLICATE_COVERED_MEAN_CELL')
        seen.add(key)
        if c['node'] not in info['outcome_nodes'] or c['own'] not in (0,1) or c['exposure']<0:
            raise ValueError('INVALID_COVERED_CELL')
        if info['operator']=='STRATIFIED_ARM_LAW':
            if c.get('stratum') not in {r['label'] for r in rows} or c.get('own_feature') is not None or c.get('neighbor_feature_count') is not None:
                raise ValueError('SHARED_STRATUM_CELL_REQUIRED')
        elif c.get('stratum') is not None or c.get('own_feature') not in (0,1) or not isinstance(c.get('neighbor_feature_count'),int) or c['neighbor_feature_count']<0:
            raise ValueError('NODEWISE_CELL_REQUIRED')
    return info
