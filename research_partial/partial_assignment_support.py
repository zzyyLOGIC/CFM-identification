"""Conservative event-probability ranges from explicitly partial source laws.

No unknown probability is written back as a data value. For a stated product
law the event probability is multilinear: its extrema over unknown Bernoulli
coordinates lie at vertices. Reuse the native exposure-probability function at
those vertices. A wholly unspecified law only supplies [0,1]. Component and
profile masses remain the original population quantities. Marginal ranges are
an outer relaxation, not a certificate of a common extremizing joint law.
"""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
from contextlib import contextmanager
from contextvars import ContextVar
from cfm_id_llm.compact_study import digest
from cfm_id_llm.partial_assignment_information import validate
from cfm_id import research_spec_observational_adapters as attributes
from cfm_id.native_evidence import payload

MAX_SHARED_VERTICES = 256
MAX_SHARED_CELL_EVALUATIONS = 8192
_INCLUDE_SHARED = ContextVar('include_shared_probability_support', default=True)
_SHARED_VERSION = ContextVar('shared_probability_support_version', default=2)


@contextmanager
def historical_shared_support():
    """Keep a saved data-only shared envelope; new submissions use v2."""
    token = _SHARED_VERSION.set(1)
    try:
        yield
    finally:
        _SHARED_VERSION.reset(token)


@contextmanager
def historical_marginal_support():
    """Replay a saved marginal-bound contract without rewriting its result.

    Source, scientific review, and all mean restrictions are still rechecked.
    This only selects the earlier valid outer relaxation for that call.
    """
    token = _INCLUDE_SHARED.set(False)
    try:
        yield
    finally:
        _INCLUDE_SHARED.reset(token)


def support(c,info,q,study,signature,terms,exposure,refs,pos,reachable):
    from pfn_pipeline.identification_observational_factorized_a4 import _primary_support,MAX_REFERENCE_DEGREE
    from pfn_pipeline.identification_observational_nodewise_adjustment import _neighbors
    data=validate(info,c.study.nodes)
    nodes=tuple(c.study.nodes);neighbors=_neighbors(study)
    rows=data['strata'] if data['operator']=='STRATIFIED_ARM_LAW' else data['profiles']
    row_by_label={r['label']:r for r in rows}
    def coordinate(row,node):
        if data['operator']=='STRATIFIED_ARM_LAW':return (row['label'],)
        return (row['features'][node],sum(row['features'][j] for j in neighbors[node]))
    def components(row):
        if data['operator']=='NODEWISE_MIXTURE_ARM_LAW':
            return [(F(x['weight']),x['probabilities']) for x in row['mixture_components']] or [(F(1),None)]
        return [(F(1),row['probabilities'])]
    @lru_cache(None)
    def event(label,node,own,state):
        if not reachable(node,state):return F(0),F(0)
        lower=upper=F(0)
        for weight,vector in components(row_by_label[label]):
            if vector is None:
                lo,hi=F(0),F(1)
            else:
                needed={node,*refs[node]}
                unknown=[n for n in nodes if n in needed and vector[n] is None]
                if len(refs[node])>MAX_REFERENCE_DEGREE or len(unknown)>MAX_REFERENCE_DEGREE+1:
                    raise ValueError('PARTIAL_PROBABILITY_RESOURCE_GUARD')
                values=[]
                for vertex in product((F(0),F(1)),repeat=len(unknown)):
                    # These are optimizer vertices, not imputed source data.
                    at=dict(zip(unknown,vertex))
                    probabilities=tuple(at.get(n,F(vector[n]) if vector[n] is not None else F(0)) for n in nodes)
                    values.append(_primary_support(probabilities,probabilities[pos[node]],own,
                        tuple(pos[j] for j in refs[node]),exposure).get(state,F(0)))
                lo,hi=min(values),max(values)
            lower+=weight*lo;upper+=weight*hi
        return lower,upper
    masses={}
    for node in data['outcome_nodes']:
        grouped=defaultdict(F)
        for row in rows:grouped[coordinate(row,node)]+=F(row['mass'])
        masses[node]=dict(grouped)
    @lru_cache(None)
    def conditional(node,own,state,coord):
        low=high=F(0)
        for row in rows:
            if coordinate(row,node)!=coord:continue
            lo,hi=event(row['label'],node,own,state)
            low+=F(row['mass'])*lo;high+=F(row['mass'])*hi
        mass=masses[node][coord]
        return low/mass,high/mass
    supplied=set()
    for row in data['covered_cells']:
        coord=(row['stratum'],) if data['operator']=='STRATIFIED_ARM_LAW' else (row['own_feature'],row['neighbor_feature_count'])
        node,own,state=row['node'],row['own'],row['exposure']
        if coord not in masses[node]:raise ValueError('CONDITIONAL_MEAN_HAS_NO_POPULATION_STRATUM')
        if conditional(node,own,state,coord)[1]==0:
            raise ValueError('CONDITIONAL_MEAN_DECLARED_ON_ZERO_SUPPORT')
        supplied.add((node,own,state,coord))
    cells=[]
    for term in terms:
        node,own,state=term.coordinates
        for coord,mass in sorted(masses[node].items()):
            lo,hi=conditional(node,own,state,coord)
            stratum=dict(label=coord[0]) if data['operator']=='STRATIFIED_ARM_LAW' else dict(own_feature=coord[0],neighbor_feature_count=coord[1])
            cells.append(dict(term=term.json_payload(),stratum=stratum,mass=str(mass),
                probability=str(lo) if lo==hi else None,probability_lower=str(lo),probability_upper=str(hi),
                observed_mean_available=(node,own,state,coord) in supplied))
    target=attributes.effect_coordinates(q,exposure_kind=c.exposure.kind)
    result = dict(version='partial-assignment-adjusted-support/1',terms=[t.json_payload() for t in terms],
        partial_probability_cells=cells,target=target,
        target_fingerprint=digest(dict(target=target,population=[{k:v for k,v in r.items() if k in ('label','mass','features')} for r in rows],signature=digest(payload(signature)))),
        information_sha256=digest(data),exchangeability_used=False,point_identification_claimed=False,
        probability_information=dict(version='partial-assignment-probability-ranges/1',
            construction='Native event probabilities at vertices of explicitly independent unknown Bernoulli coordinates; unspecified joint law has [0,1]; retain all original component/profile masses.',
            source_information=deepcopy(data),unknown_values_imputed=False,
            joint_extremizer_claimed=False,sharp_for_original_model=False))
    if not _INCLUDE_SHARED.get():
        return result
    # A missing node probability belongs to its original profile and mixture
    # component. Every target state in that component must use the SAME value.
    # Unspecified whole laws remain unspecified; their contribution below is a
    # zero lower weight, not a claim that the actual event has probability zero.
    uses = defaultdict(set)
    def cell_coordinate(cell):
        s = cell['stratum']
        return (s['label'],) if 'label' in s else (s['own_feature'], s['neighbor_feature_count'])
    for j, cell in enumerate(cells):
        if not cell['observed_mean_available'] or not F(cell['term']['coefficient']):
            continue
        node = cell['term']['node_id']
        coord = cell_coordinate(cell)
        for row in rows:
            if coordinate(row, node) != coord:
                continue
            for k, (_, vector) in enumerate(components(row)):
                if vector is not None:
                    for n in nodes:
                        if n in {node, *refs[node]} and vector[n] is None:
                            uses[row['label'], k, n].add(j)
    if any(len(v) > 1 for v in uses.values()):
        keys = sorted(uses)
        count = 2 ** len(keys)
        shared = dict(version='shared-assignment-support/'+str(_SHARED_VERSION.get()),
            unknown_coordinates=[dict(profile=b, component=k, node=n) for b, k, n in keys],
            unknown_values_imputed=False, sharp_for_original_model=False,
            source_information_sha256=digest(data), target_fingerprint=result['target_fingerprint'])
        if count > MAX_SHARED_VERTICES or count * len(cells) > MAX_SHARED_CELL_EVALUATIONS:
            shared.update(status='NOT_COMPUTED', reason='SHARED_PROBABILITY_VERTEX_LIMIT',
                          requested_vertices=count, marginal_outer_bounds_retained=True)
        else:
            vertices = []
            for vertex in product((F(0), F(1)), repeat=len(keys)):
                at = dict(zip(keys, vertex))
                weights = []
                for cell in cells:
                    value = F(0)
                    if cell['observed_mean_available']:
                        t = cell['term']; node = t['node_id']; coord = cell_coordinate(cell)
                        for row in rows:
                            if coordinate(row, node) != coord:
                                continue
                            for k, (weight, vector) in enumerate(components(row)):
                                if vector is None:
                                    continue
                                probs = tuple(at.get((row['label'], k, n),
                                    F(vector[n]) if vector[n] is not None else F(0)) for n in nodes)
                                value += F(row['mass']) * weight * _primary_support(probs,
                                    probs[pos[node]], t['own_treatment'], tuple(pos[n] for n in refs[node]),
                                    exposure).get(t['exposure_state'], F(0))
                        value /= F(cell['mass'])
                    weights.append(str(value))
                vertices.append(dict(vertex=list(map(str, vertex)), known_event_weights=weights))
            shared.update(status='READY', vertices=vertices,
                interpretation='Joint vertices of explicit product-law parameters only. Unknown whole laws and missing means are relaxed. Original mean constraints are handled separately and intersected, never imposed only at vertices.')
            if _SHARED_VERSION.get()==2:
                shared['interpretation']='Joint vertices of explicit product-law parameters only. Unknown whole laws and missing means are relaxed. Original mean constraints remain in their certificate; additional shared dual bounds are verified over the whole probability box, never by assuming vertex feasibility.'
        result['shared_probability_support'] = shared
    return result
