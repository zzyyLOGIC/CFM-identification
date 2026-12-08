"""Partition explicit mean constraints, then reuse unchanged native solvers.

Components share fixed parameters, never unknown mean coordinates. Every row
is retained; a row coupling two means forces them into the same component.
This is a computation wrapper, not a new causal model or scientific approval.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_bridge.scientific_binding import sha
from cfm_id import symbolic_mean_joint as symbolic, finite_mean_joint as numeric
from cfm_id.symbolic_mean_contract import Parameter, vector
from cfm_id.finite_mean_joint_contract import rational as Q
from cfm_id.dag_backdoor_contract import fail
from . import mean_component_cache

VERSION='separable-mean-certificate/1'


def partition(problem):
    p=deepcopy(problem)
    if p['version'] not in ('symbolic-mean-joint-1','finite-mean-joint-1'):
        raise ValueError('MEAN_PROBLEM_VERSION_REQUIRED')
    symbolic_input=p['version']=='symbolic-mean-joint-1'
    ids=[c['id'] for c in p['coordinates']]
    if not ids or len(ids)!=len(set(ids)):raise ValueError('EXACT_DISTINCT_MEAN_COORDINATES_REQUIRED')
    if len(ids)>4096 or len(p['constraints'])>4096:fail('RESOURCE_LIMIT','COMPOSITION_INPUT_LIMIT')
    if not set(p['target'])<=set(ids):raise ValueError('UNKNOWN_TARGET_COORDINATE')
    for v in p['target'].values():Q(v)
    params=p.get('parameters',[]);names=[x['id'] for x in params]
    if len(params)>4096:fail('RESOURCE_LIMIT','COMPOSITION_INPUT_LIMIT')
    if len(names)!=len(set(names)):raise ValueError('DUPLICATE_PARAMETER')
    for x in params:
        Parameter.model_validate(x)
        if Q(x['lower'])>Q(x['upper']) or not set(x['source_ids'])<=p['sources'].keys():
            raise ValueError('INVALID_PARAMETER_DOMAIN_OR_SOURCE')
    if symbolic_input:vector(p['target_offset'],names)
    else:Q(p['target_offset'])
    parent={x:x for x in ids}
    def root(x):
        while parent[x]!=x:x=parent[x]
        return x
    for row in p['constraints']:
        keys=list(row['coefficients'])
        if not set(keys)<=set(ids):raise ValueError('UNKNOWN_CONSTRAINT_COORDINATE')
        for x in keys[1:]:parent[root(x)]=root(keys[0])
    groups={}
    for x in ids:groups.setdefault(root(x),[]).append(x)
    blocks=[]
    for index,group in enumerate(groups.values()):
        part=deepcopy(p);part['coordinates']=[c for c in p['coordinates'] if c['id'] in group]
        part['constraints']=[c for c in p['constraints'] if
            (c['coefficients'] and next(iter(c['coefficients'])) in group) or (not c['coefficients'] and index==0)]
        part['target']={k:v for k,v in p['target'].items() if k in group}
        part['target_offset']={'constant':'0','coefficients':{}} if symbolic_input else '0'
        if symbolic_input:
            affines=[c[k] for c in part['coordinates'] for k in ('lower','upper','known') if c[k] is not None]
            affines += [c['rhs'] for c in part['constraints']]
            used=set().union(*(set(v['coefficients']) for v in affines))
            if not used<=set(names):raise ValueError('UNKNOWN_PARAMETER')
            part['parameters']=[v for v in params if v['id'] in used]
            if not used:
                part.update(version='finite-mean-joint-1',model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',target_offset='0')
                part.pop('parameters')
                for c in part['coordinates']:
                    for k in ('lower','upper','known'):
                        if c[k] is not None:c[k]=c[k]['constant']
                for c in part['constraints']:c['rhs']=c['rhs']['constant']
        engine=symbolic if part['version']=='symbolic-mean-joint-1' else numeric
        schema=(symbolic.Problem if engine is symbolic else numeric.JointMeanProblem).model_json_schema()['properties']
        for key in ('parameters','coordinates','constraints'):
            if key in part and len(part[key])>schema[key]['maxItems']:
                fail('RESOURCE_LIMIT','CONNECTED_MEAN_BLOCK_LIMIT:'+key+':'+str(len(part[key])))
        engine.validate(part)
        blocks.append(part)
    # Row identity, including duplicate IDs and unused declarations, matters.
    constraint_ids=[c['id'] for c in p['constraints']]
    if len(constraint_ids)!=len(set(constraint_ids)):raise ValueError('DUPLICATE_CONSTRAINT')
    if sum(len(b['constraints']) for b in blocks)!=len(p['constraints']):raise ValueError('CONSTRAINT_LOST')
    return blocks


def solve(problem):
    blocks=partition(problem);parts=[]
    for p in blocks:
        engine=symbolic if p['version']=='symbolic-mean-joint-1' else numeric
        c=mean_component_cache.solve_component(engine,p)
        parts.append(dict(problem=p,certificate=c))
    cert=dict(version=VERSION,problem_sha256=sha(problem),parts=parts,
        target_offset=deepcopy(problem['target_offset']),parameters=deepcopy(problem.get('parameters',[])),
        scientific_approval=False,estimation_handoff_allowed=False,
        interpretation='Sum of independent mean-coordinate optima, conditional on common parameter values and feasibility of every component. No causal-model sharpness claim.')
    cert['certificate_sha256']=sha(cert)
    return cert


def replay(cert,problem):
    try:
        clean=deepcopy(cert);signature=clean.pop('certificate_sha256')
        if signature!=sha(clean) or cert['version']!=VERSION or cert['problem_sha256']!=sha(problem):return False
        blocks=partition(problem)
        if len(blocks)!=len(cert['parts']) or cert['target_offset']!=problem['target_offset'] or cert['parameters']!=problem.get('parameters',[]):return False
        if cert['scientific_approval'] is not False or cert['estimation_handoff_allowed'] is not False:return False
        for p,row in zip(blocks,cert['parts']):
            if p!=row['problem']:return False
            engine=symbolic if p['version']=='symbolic-mean-joint-1' else numeric
            if mean_component_cache.replay_component(engine,row['certificate'],p) is not True:return False
        return True
    except (ValueError,KeyError,TypeError):return False


def evaluate(cert,problem,values):
    if not replay(cert,problem):raise ValueError('COMPOSITION_REPLAY_FAILED')
    params=problem.get('parameters',[])
    if set(values)!={x['id'] for x in params}:raise ValueError('EXACT_PARAMETER_VALUES_REQUIRED')
    for p in params:
        if not Q(p['lower'])<=Q(values[p['id']])<=Q(p['upper']):raise ValueError('PARAMETER_OUTSIDE_DOMAIN')
    offset=problem['target_offset']
    total=Q(offset) if isinstance(offset,str) else Q(offset['constant'])+sum((Q(v)*Q(values[k]) for k,v in offset['coefficients'].items()),F(0))
    lo=hi=total
    for row in cert['parts']:
        p=row['problem'];c=row['certificate']
        ans=symbolic.evaluate(c,p,{x['id']:values[x['id']] for x in p['parameters']}) if 'parameters' in p else c
        if ans['status']=='INCOMPATIBLE':return dict(status='INCOMPATIBLE')
        lo+=Q(ans['lower']);hi+=Q(ans['upper'])
    return dict(status='POINT' if lo==hi else 'PARTIAL',lower=str(lo),upper=str(hi),sharp_for_original_model=False)


def formula(cert,problem,*,separate=False):
    """Render checked component expressions; no parsing of model-written math."""
    if not replay(cert,problem):raise ValueError('COMPOSITION_REPLAY_FAILED')
    if any(row['certificate'].get('status')=='INCOMPATIBLE' for row in cert['parts']):
        raise ValueError('INCOMPATIBLE_COMPONENT_HAS_NO_INTERVAL')
    names=[x['id'] for x in problem.get('parameters',[])];symbols={k:'m_{'+str(i+1)+'}' for i,k in enumerate(names)}
    domains={p['id']:(Q(p['lower']),Q(p['upper'])) for p in problem.get('parameters',[])}
    def no_greater(a,b):
        maximum=a.get('',F(0))-b.get('',F(0))
        for k in names:
            delta=a.get(k,F(0))-b.get(k,F(0));lo,hi=domains[k]
            maximum+=delta*(hi if delta>=0 else lo)
        return maximum<=0
    def affine(values,keys):return dict(zip(['',*keys],map(Q,values)))
    def tex(v):return str(v.numerator) if v.denominator==1 else rf'\frac{{{v.numerator}}}{{{v.denominator}}}'
    def text(terms):
        out=''
        for k in ['',*names]:
            v=terms.get(k,F(0))
            if v:out+=('-' if v<0 else '+' if out else '')+('' if k and abs(v)==1 else tex(abs(v)))+symbols.get(k,'')
        return out or '0'
    offset=problem['target_offset'];base={'':Q(offset)} if isinstance(offset,str) else {'':Q(offset['constant']),**{k:Q(v) for k,v in offset['coefficients'].items()}}
    endpoints=[]
    for side,op in [('lower',r'\max'),('upper',r'\min')]:
        total=deepcopy(base);envelopes=[]
        for row in cert['parts']:
            c=row['certificate'];p=row['problem']
            choices=[{'':Q(c[side])}] if 'parameters' not in p else [affine(x['value'],c['parameters']) for x in c[side]]
            # Remove only affine expressions dominated over the ENTIRE declared
            # parameter box; never simplify using guessed numeric means.
            survivors=[]
            dominated=(lambda a,b:no_greater(a,b)) if side=='lower' else (lambda a,b:no_greater(b,a))
            for value in choices:
                if any(dominated(value,old) for old in survivors):continue
                survivors=[old for old in survivors if not dominated(old,value)]+[value]
            unique={text(x):x for x in survivors}
            if not unique:raise ValueError('EMPTY_SYMBOLIC_ENDPOINT')
            if len(unique)==1:
                for k,v in next(iter(unique.values())).items():total[k]=total.get(k,F(0))+v
            else:envelopes.append(op+r'\left\{'+r',\;'.join(unique)+r'\right\}')
        prefix=text(total);endpoints.append((prefix+'+' if prefix!='0' and envelopes else '' if envelopes else prefix)+'+'.join(envelopes))
    if separate:return endpoints
    return r'\tau\in\left['+r',\;'.join(endpoints)+r'\right]'
