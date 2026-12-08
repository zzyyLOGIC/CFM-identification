"""Lift native LP dual witnesses to all unknown probabilities and mean values.

A finite convex-hull relaxation is used ONLY to search for dual multipliers.
Search mean values are not data. Every returned multiplier is checked against
the original mean-row normals, then evaluated symbolically at all joint
probability vertices. Weak duality and multi-affinity make those envelopes
valid for every interior probability and every declared mean parameter.
No feasibility conclusion about the original study follows from a search LP.
"""
from copy import deepcopy
from fractions import Fraction as F
from math import comb
from cfm_id import finite_mean_joint as native
from cfm_id.dag_backdoor_contract import Unavailable
from cfm_id.finite_mean_joint_solver import compile_rows, _blocks
from cfm_id.symbolic_mean_contract import vector
from cfm_id_llm.compact_study import digest
from . import mean_bound_expressions as expr, mean_component_cache

VERSION = 'shared-probability-mean-dual-envelope/1'
SEARCH_FRACTIONS = ('1/4', '1/2', '3/4')
MAX_SEARCH_BASES = 10000
MAX_HULL_VERTICES = 8


def _key(c):
    t = c['term']
    return t['node_id'], t['own_treatment'], t['exposure_state'], digest(c['stratum'])


def _binding(problem, env, mapping):
    """The lift operates on the original potential means, never residuals."""
    ids = [c['id'] for c in problem['coordinates']]
    cells = env['cells']
    if (len(mapping) != len(cells) or ids != [x['id'] for x in mapping]
            or len(set(ids)) != len(ids) or problem['outcome_domain'] != 'REAL'
            or problem['target_offset'] != dict(constant='0', coefficients={})
            or problem['parameters'] != env['template']['parameters']):
        raise ValueError('JOINT_MEAN_COORDINATE_BINDING_CHANGED')
    lookup = {(q['node'], q['own'], q['exposure'], digest(q['stratum'])):q['id'] for q in env['queries']}
    lo, hi = F(env['domain']['lower']), F(env['domain']['upper'])
    delta=(env.get('selection_mean_deviation') or {}).get('tolerance')
    for cell, mapped, co in zip(cells, mapping, problem['coordinates']):
        if any(mapped[k] != v for k, v in cell.items()):
            raise ValueError('JOINT_MEAN_CELL_CHANGED')
        p = F(cell['probability_lower']) if cell['observed_mean_available'] else F(0)
        if delta=='0':p=F(1)
        coefficients = {lookup[_key(cell)]:str(p)} if p else {}
        if (co['known'] is not None
                or co['lower'] != dict(constant=str((1-p)*lo), coefficients=coefficients)
                or co['upper'] != dict(constant=str((1-p)*hi), coefficients=coefficients)
                or F(problem['target'][co['id']]) != F(cell['mass'])*F(cell['term']['coefficient'])):
            raise ValueError('JOINT_MEAN_DEFINITION_CHANGED')
    return ids, lookup


def _rows(problem, env, mapping, weights):
    """A mu <= b(q,m): fixed normals; symbolic RHS at one joint vertex."""
    names = [p['id'] for p in problem['parameters']]
    ids, lookup = _binding(problem, env, mapping)
    out = {}
    def add(tag, coefficients, rhs):
        out[tag] = ([F(coefficients.get(k, '0')) for k in ids], rhs)
    for co, cell, weight in zip(problem['coordinates'], env['cells'], weights):
        cid = co['id']; p = F(weight)
        if not 0 <= p <= 1 or (not cell['observed_mean_available'] and p):
            raise ValueError('JOINT_MEAN_WEIGHT_CHANGED')
        pid = lookup.get(_key(cell))
        for side, sign in (('lower', -1), ('upper', 1)):
            limit = F(env['domain'][side])
            add(side+':'+cid, {cid:sign}, [sign*limit, *[F(0)]*len(names)])
            rhs = [sign*(1-p)*limit, *[sign*p if n == pid else F(0) for n in names]]
            add('constraint+:joint_'+side+'_'+cid, {cid:sign}, rhs)
            delta=(env.get('selection_mean_deviation') or {}).get('tolerance')
            if delta is not None and F(delta)<F(env['domain']['upper'])-F(env['domain']['lower']):
                add('constraint+:joint_selection_'+side+'_'+cid,{cid:sign},
                    [(1-p)*F(delta),*[F(sign) if n==pid else F(0) for n in names]])
    for row in problem['constraints']:
        if row['adoption'] != 'ADOPTED':
            raise ValueError('JOINT_MEAN_ADOPTION_REQUIRED')
        a = row['coefficients']; b = vector(row['rhs'], names)
        if row['relation'] in ('LE', 'EQ'):
            add('constraint+:'+row['id'], a, b)
        if row['relation'] in ('GE', 'EQ'):
            add('constraint-:'+row['id'], {k:-F(v) for k,v in a.items()}, [-v for v in b])
    return out


def _vertices(env):
    # Equal weight vectors may be merged only for the SEARCH relaxation.
    # The symbolic witness is always checked at the complete original list.
    return list(dict.fromkeys(tuple(v['known_event_weights']) for v in env['support']['vertices']))


def search_problem(problem, env, mapping, values):
    ids, lookup = _binding(problem, env, mapping)
    vertices = _vertices(env)
    if len(vertices) > MAX_HULL_VERTICES:
        return None, 'JOINT_PROBABILITY_HULL_LIMIT'
    p = deepcopy(problem)
    p.update(version='finite-mean-joint-1', model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS')
    names = [v['id'] for v in p.pop('parameters')]
    if set(values) != set(names):
        raise ValueError('JOINT_SEARCH_PARAMETER_SET_CHANGED')
    at = [F(1), *[F(values[n]) for n in names]]
    evaluate = lambda v: str(sum((a*b for a,b in zip(vector(v,names),at)), F(0)))
    p['target_offset'] = evaluate(p['target_offset'])
    for co in p['coordinates']:
        co.update(lower=env['domain']['lower'], upper=env['domain']['upper'])
    for row in p['constraints']:
        row['rhs'] = evaluate(row['rhs'])
    lambdas = ['joint_probability_weight_'+str(i) for i in range(len(vertices)-1)]
    if set(lambdas)&set(ids):
        raise ValueError('JOINT_SEARCH_AUXILIARY_COLLISION')
    sources = list(p['sources'])
    for k in lambdas:
        p['coordinates'].append(dict(id=k, description='Optimizer convex weight; not supplied probability or a scientific assumption',
            lower='0', upper='1', known=None, source_ids=sources))
    # Eliminate the last simplex weight: lambda_last = 1-sum(lambda).
    if len(lambdas) > 1:
        p['constraints'].append(dict(id='joint_probability_simplex', coefficients={k:'1' for k in lambdas},
            relation='LE', rhs='1', adoption='ADOPTED', source_ids=sources))
    for j, (co, cell) in enumerate(zip(problem['coordinates'], env['cells'])):
        cid = co['id']; pid = lookup.get(_key(cell))
        m = F(values[pid]) if pid is not None else F(0)
        for side, sign in (('lower', -1), ('upper', 1)):
            bound = F(env['domain'][side]); base = F(vertices[-1][j])
            # sign*mu <= sign*(bound + p*(m-bound)).
            coefficients = {cid:str(sign)}
            for k, vertex in zip(lambdas, vertices[:-1]):
                value = -sign*(F(vertex[j])-base)*(m-bound)
                if value:
                    coefficients[k] = str(value)
            p['constraints'].append(dict(id='joint_'+side+'_'+cid, coefficients=coefficients,
                relation='LE', rhs=str(sign*(bound+base*(m-bound))), adoption='ADOPTED', source_ids=sources))
            delta=(env.get('selection_mean_deviation') or {}).get('tolerance')
            if delta is not None and F(delta)<F(env['domain']['upper'])-F(env['domain']['lower']):
                coefficients={cid:str(sign)}
                for k,vertex in zip(lambdas,vertices[:-1]):
                    value=F(delta)*(F(vertex[j])-base)
                    if value:coefficients[k]=str(value)
                p['constraints'].append(dict(id='joint_selection_'+side+'_'+cid,coefficients=coefficients,
                    relation='LE',rhs=str(sign*m+(1-base)*F(delta)),adoption='ADOPTED',source_ids=sources))
    if len({r['id'] for r in p['constraints']}) != len(p['constraints']):
        raise ValueError('JOINT_SEARCH_ROW_COLLISION')
    limits=native.JointMeanProblem.model_json_schema()['properties']
    if any(len(p[k])>limits[k]['maxItems'] for k in ('coordinates','constraints')):
        return None, 'JOINT_PROBABILITY_NATIVE_SIZE_LIMIT'
    try:
        validated = native.validate(p)
    except ValueError as error:
        if str(error)=='RATIONAL_SIZE_LIMIT':
            return None, 'JOINT_PROBABILITY_RATIONAL_SIZE_LIMIT'
        raise
    keys, rows, objective = compile_rows(validated)
    cost = sum(comb(len(rr),len(indices)) for indices,rr,cc in _blocks(keys,rows,objective))
    if cost > MAX_SEARCH_BASES:
        return None, 'JOINT_PROBABILITY_SEARCH_LIMIT'
    return p, None


def _witness(problem, env, mapping, side, dual):
    sign = -1 if side == 'lower' else 1
    rows = [_rows(problem, env, mapping, v['known_event_weights']) for v in env['support']['vertices']]
    kept = {k:v for k,v in dual.items() if k in rows[0] and F(v)}
    if any(F(v) < 0 for v in kept.values()):
        raise ValueError('JOINT_PROBABILITY_NEGATIVE_DUAL')
    expected = [sign*F(problem['target'].get(c['id'],'0')) for c in problem['coordinates']]
    normals = [sum((F(v)*rows[0][k][0][j] for k,v in kept.items()),F(0)) for j in range(len(expected))]
    if normals != expected:
        raise ValueError('JOINT_PROBABILITY_DUAL_IDENTITY_FAILED')
    names = [p['id'] for p in problem['parameters']]
    offset = vector(problem['target_offset'], names)
    values = [[str(offset[j]+sign*sum((F(v)*row[k][1][j] for k,v in kept.items()),F(0)))
               for j in range(len(offset))] for row in rows]
    return dict(dual=kept, vertex_values=values)


def _samples(problem):
    return [{p['id']:str(F(p['lower'])+F(t)*(F(p['upper'])-F(p['lower'])))
             for p in problem['parameters']} for t in SEARCH_FRACTIONS]


def build(problem, env, mapping):
    _binding(problem, env, mapping)
    out = dict(version=VERSION, problem_sha256=digest(problem), mapping=deepcopy(mapping),
        search_values_are_not_data=True, retained_all_constraints=True,
        sharp_for_original_model=False, scientific_approval=False, estimation_handoff_allowed=False,
        searches=[], witnesses=dict(lower=[],upper=[]))
    for values in _samples(problem):
        p, reason = search_problem(problem, env, mapping, values)
        if reason:
            out.update(status='NOT_COMPUTED', reason=reason)
            break
        try:
            c = mean_component_cache.solve_component(native,p)
        except Unavailable as e:
            if e.state != 'RESOURCE_LIMIT':
                raise
            out.update(status='NOT_COMPUTED', reason=e.reason)
            break
        if not mean_component_cache.replay_component(native,c,p):
            raise ValueError('JOINT_SEARCH_CERTIFICATE_FAILED')
        out['searches'].append(dict(parameter_values=values,problem=p,certificate=c))
        if c['status'] != 'INCOMPATIBLE':
            for side in ('lower','upper'):
                w = _witness(problem,env,mapping,side,c[side+'_dual'])
                if w not in out['witnesses'][side]:
                    out['witnesses'][side].append(w)
    if 'status' not in out:
        out.update(status='READY' if all(out['witnesses'].values()) else 'NOT_COMPUTED')
        if out['status'] == 'NOT_COMPUTED':
            out['reason'] = 'NO_FEASIBLE_DUAL_SEARCH_POINT'
    out['certificate_sha256'] = digest(out)
    return out


def replay(problem, env, cert):
    try:
        clean=deepcopy(cert);signature=clean.pop('certificate_sha256')
        if signature != digest(clean) or cert['version'] != VERSION or cert['problem_sha256'] != digest(problem):
            return False
        if any(cert[k] is not False for k in ('sharp_for_original_model','scientific_approval','estimation_handoff_allowed')):
            return False
        if cert['search_values_are_not_data'] is not True or cert['retained_all_constraints'] is not True:
            return False
        mapping=cert['mapping'];_binding(problem,env,mapping)
        samples=_samples(problem);witnesses=dict(lower=[],upper=[])
        if len(cert['searches']) > len(samples):
            return False
        for sample,row in zip(samples,cert['searches']):
            p,reason=search_problem(problem,env,mapping,sample)
            if reason or row['parameter_values'] != sample or row['problem'] != p:
                return False
            c=row['certificate']
            if not mean_component_cache.replay_component(native,c,p):
                return False
            if c['status'] != 'INCOMPATIBLE':
                for side in ('lower','upper'):
                    w=_witness(problem,env,mapping,side,c[side+'_dual'])
                    if w not in witnesses[side]:witnesses[side].append(w)
        if witnesses != cert['witnesses']:
            return False
        if cert['status'] == 'READY':
            return len(cert['searches'])==len(samples) and all(witnesses.values())
        # A non-computed extension is only a diagnostic; it changes no bound.
        return cert['status']=='NOT_COMPUTED' and bool(cert.get('reason'))
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, Unavailable):
        return False


def endpoints(problem, cert):
    domains=[(F(p['lower']),F(p['upper'])) for p in problem['parameters']]
    out=[]
    for side,inside,outside in (('lower','min','max'),('upper','max','min')):
        pieces=[expr.combine(inside,[expr.affine(v) for v in w['vertex_values']],domains) for w in cert['witnesses'][side]]
        out.append(expr.combine(outside,pieces,domains))
    return out
