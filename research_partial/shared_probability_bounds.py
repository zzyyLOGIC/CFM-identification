"""Joint probability envelopes using the unchanged bounded-mean solvers.

For fixed observed means, the unconstrained consistency endpoints are
multi-affine in explicitly independent unknown Bernoulli coordinates. Their
extrema over the parameter box occur at joint vertices. Every vertex reuses
the native mean solver. Additional mean restrictions are NOT enforced only
at vertices: that would miss feasible interior probabilities. Instead these
data-only outer bounds are intersected with the original constrained bounds.
For supported mean constraints, v2 additionally lifts native dual witnesses
to all mean parameters and common probabilities; it never tests feasibility
only at probability vertices. Legacy v1 records keep their original result.
Unknown whole laws remain relaxed, and no causal-model sharpness is claimed.
"""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from cfm_id_llm.compact_study import digest
from . import separable_mean_bounds as bounds, mean_bound_expressions as expr

VERSION = 'shared-probability-outer-envelope/2'
LEGACY_VERSION = 'shared-probability-outer-envelope/1'
DEVIATION_VERSION = 'shared-probability-outer-envelope/3'
INTERSECTION = 'max(original lower, min(vertex lowers)); min(original upper, max(vertex uppers))'


def cell_key(cell):
    t = cell['term']
    return t['node_id'], t['own_treatment'], t['exposure_state'], digest(cell['stratum'])


def _problem(template, cells, queries, weights, domain, mean_tolerance=None):
    p = deepcopy(template)
    p.update(coordinates=[], constraints=[], target={}, target_offset=dict(constant='0', coefficients={}))
    mapping = {(q['node'], q['own'], q['exposure'], digest(q['stratum'])):q['id'] for q in queries}
    if len(weights) != len(cells):
        raise ValueError('SHARED_PROBABILITY_CELL_COUNT_CHANGED')
    for j, (cell, value) in enumerate(zip(cells, weights)):
        weight = F(value); coefficient = F(cell['mass'])*F(cell['term']['coefficient'])
        if not 0 <= weight <= 1 or (not cell['observed_mean_available'] and weight):
            raise ValueError('INVALID_SHARED_MEAN_WEIGHT')
        if not coefficient:
            continue
        if weight:
            pid = mapping[cell_key(cell)]
            offset = p['target_offset']['coefficients']
            offset[pid] = str(F(offset.get(pid, '0')) + coefficient*weight)
        if weight < 1:
            cid = 'residual_'+str(j+1)
            p['coordinates'].append(dict(id=cid, description='Consistency residual mean at a joint optimizer vertex',
                lower=dict(constant=domain['lower'], coefficients={}),
                upper=dict(constant=domain['upper'], coefficients={}), known=None, source_ids=list(p['sources'])))
            p['target'][cid] = str(coefficient*(1-weight))
            if mean_tolerance is not None and F(mean_tolerance)<F(domain['upper'])-F(domain['lower']):
                from .mean_restriction_edits import compile_deviation,replay_compilation
                rows=[dict(coefficients={cid:'1'},relation='EQ',rhs=dict(constant='0',coefficients={mapping[cell_key(cell)]:'1'}))]
                compiled=compile_deviation(rows,mean_tolerance)
                if not replay_compilation(rows,mean_tolerance,compiled):raise ValueError('SHARED_SELECTION_DEVIATION_FAILED')
                p['constraints'] += [dict(id='selection_gap_'+str(j+1)+'_'+str(k+1),**row,adoption='ADOPTED',source_ids=list(p['sources']))
                    for k,row in enumerate(compiled['generated_rows'])]
    if not p['coordinates']:
        p['coordinates'] = [dict(id='zero', description='Constant target auxiliary coordinate',
            lower=dict(constant='0', coefficients={}), upper=dict(constant='0', coefficients={}),
            known=dict(constant='0', coefficients={}), source_ids=list(p['sources']))]
        p['target'] = dict(zero='0')
    return p


def build(problem, proof, queries, *, lower, upper, mean_mapping=None,mean_tolerance=None):
    support = proof.get('shared_probability_support') or {}
    if support.get('status') != 'READY':
        return None
    template = deepcopy(problem)
    for key in ('coordinates', 'constraints', 'target', 'target_offset'):
        template.pop(key)
    # This explicitly labelled relaxation has no adopted mean restrictions.
    # They are all retained in the separate original constrained certificate.
    template['target_description'] = 'Original target; data-only joint-probability outer relaxation'
    cells = deepcopy(proof['partial_probability_cells']); domain = dict(lower=lower, upper=upper)
    delta=None
    if mean_tolerance is not None:
        from .mean_restriction_edits import tolerance
        delta=tolerance(mean_tolerance,maximum=str(F(upper)-F(lower)))
        if any(not c['observed_mean_available'] or F(c['probability_upper'])<=0 for c in cells):
            raise ValueError('SHARED_DEVIATION_REQUIRES_ALL_REFERENCE_MEANS')
    entries = []
    for vertex in support['vertices']:
        p = _problem(template, cells, queries, vertex['known_event_weights'], domain,delta)
        c = bounds.solve(p)
        if not bounds.replay(c, p):
            raise ValueError('SHARED_PROBABILITY_VERTEX_REPLAY_FAILED')
        entries.append(dict(problem=p, certificate=c))
    version=VERSION if support['version']=='shared-assignment-support/2' else LEGACY_VERSION
    if delta is not None:version=DEVIATION_VERSION
    out = dict(version=version, support=deepcopy(support), cells=cells, template=template,
        queries=deepcopy(queries), domain=domain, entries=entries,
        original_mean_constraints_retained_in_separate_certificate=True,
        intersection_rule=INTERSECTION,
        unknown_values_imputed=False, sharp_for_original_model=False,
        scientific_approval=False, estimation_handoff_allowed=False)
    if delta is not None:out['selection_mean_deviation']=dict(tolerance=delta,
        definition='abs(u-m)<=delta for every original target state and stratum; zero-probability vertices are optimizer closure points, not imputed source probabilities')
    if version in (VERSION,DEVIATION_VERSION) and mean_mapping and problem['constraints']:
        from . import constrained_probability_bounds as constrained
        out['joint_mean_constraints']=constrained.build(problem,out,mean_mapping)
    out['certificate_sha256'] = digest(out)
    return out


def _envelope(projected):
    return projected.get('shared_probability_bounds') or (projected.get('projection') or {}).get('shared_probability_bounds')


def _data_problem(projected):
    return (projected.get('data_problem') or
            ((projected.get('projection') or {}).get('mean_relations') or {}).get('data_problem') or projected['problem'])


def refresh_constraints(problem, envelope):
    """Reuse probability evidence; rebind dual witnesses after condition edits."""
    env=deepcopy(envelope)
    if 'joint_mean_constraints' in env:
        from . import constrained_probability_bounds as constrained
        env['joint_mean_constraints']=constrained.build(problem,env,env['joint_mean_constraints']['mapping'])
        env.pop('certificate_sha256')
        env['certificate_sha256']=digest(env)
    return env


def replay(projected):
    """Replay each LP and its data-only construction; source scope is checked
    by the parent workflow, which reconstructs the probability support receipt.
    """
    try:
        p, c = projected['problem'], projected['certificate']
        if not bounds.replay(c, p):
            return False
        env = _envelope(projected)
        if env is None:
            return True
        clean = deepcopy(env); signature = clean.pop('certificate_sha256')
        if signature != digest(clean) or env['version'] not in (VERSION,LEGACY_VERSION,DEVIATION_VERSION):
            return False
        delta=None
        if env['version']==DEVIATION_VERSION:
            from .mean_restriction_edits import tolerance
            delta=tolerance(env['selection_mean_deviation']['tolerance'],maximum=str(F(env['domain']['upper'])-F(env['domain']['lower'])))
            if any(not c['observed_mean_available'] or F(c['probability_upper'])<=0 for c in env['cells']):return False
        elif 'selection_mean_deviation' in env:return False
        if any(env[k] is not False for k in ('unknown_values_imputed', 'sharp_for_original_model', 'scientific_approval', 'estimation_handoff_allowed')):
            return False
        if env['original_mean_constraints_retained_in_separate_certificate'] is not True:
            return False
        if env['intersection_rule'] != INTERSECTION:
            return False
        # A condition comparison may change constraints, never the mean data.
        incompatible = any(row['certificate'].get('status') == 'INCOMPATIBLE' for row in c['parts'])
        if not incompatible and p.get('parameters', []) != env['template'].get('parameters', []):
            return False
        vertices = env['support']['vertices']
        if env['support']['status'] != 'READY' or len(vertices) != len(env['entries']) or not vertices:
            return False
        coordinates = env['support']['unknown_coordinates']
        from .partial_assignment_support import MAX_SHARED_VERTICES, MAX_SHARED_CELL_EVALUATIONS
        if (len(coordinates) > MAX_SHARED_VERTICES.bit_length()-1
                or len(vertices)*len(env['cells']) > MAX_SHARED_CELL_EVALUATIONS
                or len({digest(x) for x in coordinates}) != len(coordinates)):
            return False
        if [v['vertex'] for v in vertices] != [list(v) for v in product(('0', '1'), repeat=len(coordinates))]:
            return False
        for vertex, row in zip(vertices, env['entries']):
            expected = _problem(env['template'], env['cells'], env['queries'], vertex['known_event_weights'], env['domain'],delta)
            if expected != row['problem'] or not bounds.replay(row['certificate'], expected):
                return False
        if 'joint_mean_constraints' in env:
            from . import constrained_probability_bounds as constrained
            if env['version'] not in (VERSION,DEVIATION_VERSION) or not constrained.replay(_data_problem(projected),env,env['joint_mean_constraints']):
                return False
        return True
    except (ValueError, KeyError, TypeError, IndexError):
        return False


def expressions(projected):
    if not replay(projected):
        raise ValueError('SHARED_PROBABILITY_ENVELOPE_REPLAY_FAILED')
    p, c = projected['problem'], projected['certificate']
    old = expr.endpoints(c, p)
    env = _envelope(projected)
    if env is None:
        return old
    domains = [(F(v['lower']), F(v['upper'])) for v in p.get('parameters', [])]
    pieces = [expr.endpoints(row['certificate'], row['problem']) for row in env['entries']]
    shared = [expr.combine('min', [v[0] for v in pieces], domains),
              expr.combine('max', [v[1] for v in pieces], domains)]
    candidates=[[old[0],shared[0]],[old[1],shared[1]]]
    if (env.get('joint_mean_constraints') or {}).get('status')=='READY':
        from . import constrained_probability_bounds as constrained
        tighter=constrained.endpoints(_data_problem(projected),env['joint_mean_constraints'])
        for side in range(2):candidates[side].append(tighter[side])
    return [expr.combine('max',candidates[0],domains),expr.combine('min',candidates[1],domains)]


def formula(projected, *, separate=False):
    if _envelope(projected) is None:
        return bounds.formula(projected['certificate'], projected['problem'], separate=separate)
    endpoints = [expr.render(x) for x in expressions(projected)]
    return endpoints if separate else r'\tau\in\left['+r',\;'.join(endpoints)+r'\right]'


def evaluate(projected, values):
    if not replay(projected):
        raise ValueError('SHARED_PROBABILITY_ENVELOPE_REPLAY_FAILED')
    p, c = projected['problem'], projected['certificate']
    original = bounds.evaluate(c, p, values)
    if original['status'] == 'INCOMPATIBLE' or _envelope(projected) is None:
        return original
    ordered = [values[v['id']] for v in p.get('parameters', [])]
    lo, hi = (expr.evaluate(x, ordered) for x in expressions(projected))
    if lo > hi:
        return dict(status='INCOMPATIBLE')
    return dict(status='POINT' if lo == hi else 'PARTIAL', lower=str(lo), upper=str(hi), sharp_for_original_model=False)
