"""Finite, source-audited standardization and exact mean substitution.

Only combines separately verified conditional policy functionals. No fitting,
support extrapolation, inferred context weights or partial-ID transfer.
"""
from copy import deepcopy
from fractions import Fraction as F
from .point_outcome_domain import check_mean


def contexts(s):
    return (s.get('averaging') or {}).get('value')


def validate(s):
    """Check a population table using the point-functional outcome domain."""
    validate_records(s)
    for row in (s.get('exact_means') or {}).get('value') or []:
        check_mean(row['value'],row['node'],s)


def validate_records(s):
    """Shared coverage checks. Each method must also check its outcome domain."""
    a=contexts(s);nodes=s['network']['value']['nodes'];info=s['information']['value']
    if s['family']['value']=='NETWORK_FINITE_POLICY' and info['assignment_masses']:
        check_declared_design_masses(s)
    if a:
        if s['family']['value']!='NETWORK_OBSERVATIONAL_POLICY':raise ValueError('CONTEXT_AVERAGE_REQUIRES_OBSERVATIONAL_POLICY')
        if not a['variable'] or not all(a[k] is True for k in ('population_complete','pretreatment','shared_distribution')):
            raise ValueError('CONTEXT_AVERAGE_SCOPE_NOT_ESTABLISHED')
        rows=a['strata'];labels=[r['label'] for r in rows]
        if not rows or len(labels)!=len(set(labels)) or any(not x for x in labels):raise ValueError('CONTEXT_LABELS_INVALID')
        if any(F(r['probability'])<=0 for r in rows) or sum(F(r['probability']) for r in rows)!=1:
            raise ValueError('CONTEXT_WEIGHTS_NOT_NORMALIZED')
        if info['assignment_masses']:raise ValueError('CONTEXT_LAW_DUPLICATED_AS_FIXED_BACKGROUND')
        for row in rows:
            seen=set();mass=F(0)
            for cell in row['assignment_masses']:
                z=cell['assignment']
                if set(z)!=set(nodes) or any(type(v) is not int or v not in (0,1) for v in z.values()):raise ValueError('CONTEXT_ASSIGNMENT_INVALID')
                key=tuple(z[n] for n in nodes)
                if key in seen or F(cell['probability'])<=0:raise ValueError('CONTEXT_ASSIGNMENT_DUPLICATE_OR_NONPOSITIVE')
                seen.add(key);mass+=F(cell['probability'])
            if mass!=1:raise ValueError('CONTEXT_ASSIGNMENT_LAW_NOT_NORMALIZED')
    means=(s.get('exact_means') or {}).get('value')
    if means is not None:
        if info['availability']!='SYMBOLIC_POPULATION_OPERATOR' or info['same_scope'] is not True:
            raise ValueError('EXACT_MEANS_REQUIRE_MATCHED_POPULATION_SOURCE')
        if info['operator']=='NODE_SIGNATURE_MEANS':raise ValueError('ASSIGNMENT_MEANS_CANNOT_REPLACE_SIGNATURE_MEANS')
        keys=set()
        for r in means:
            if r['node'] not in info['outcome_nodes'] or set(r['assignment'])!=set(nodes):raise ValueError('EXACT_MEAN_SCOPE_INVALID')
            if any(type(v) is not int or v not in (0,1) for v in r['assignment'].values()):raise ValueError('EXACT_MEAN_ASSIGNMENT_INVALID')
            if (not a and r['context'] is not None) or (a and r['context'] not in labels):raise ValueError('EXACT_MEAN_CONTEXT_INVALID')
            key=(r['context'],r['node'],tuple(r['assignment'][n] for n in nodes))
            if key in keys:raise ValueError('DUPLICATE_EXACT_POPULATION_MEAN')
            keys.add(key)
            law=next(x for x in a['strata'] if x['label']==r['context'])['assignment_masses'] if a else info['assignment_masses']
            cells=[x['assignment'] for x in law] if law else info['assignment_cells']
            if cells and r['assignment'] not in cells:raise ValueError('EXACT_MEAN_OUTSIDE_SOURCE_COVERAGE')
        check_mean_sufficiency(s,means)


def native_network(s):
    from pfn_pipeline._internal.identification.schemas import NetworkExposureSpec
    n=s['network']['value']
    return NetworkExposureSpec(network_id='source-population-check',node_ids=n['nodes'],undirected_edges=n['edges'])


def check_declared_design_masses(s):
    """A supplied design table is redundant only after exact native checking."""
    from pfn_pipeline.network_inquiry_shadow import _make_design
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import AssignmentSpec
    design=(s.get('design') or {}).get('value')
    if design is None:raise ValueError('DECLARED_ASSIGNMENT_LAW_MISSING')
    law=AssignmentSpec(_make_design(design));net=native_network(s);seen=set()
    for r in s['information']['value']['assignment_masses']:
        z=r['assignment']
        if set(z)!=set(net.node_ids) or any(type(v) is not int or v not in (0,1) for v in z.values()):
            raise ValueError('DECLARED_DESIGN_MASS_ASSIGNMENT_INVALID')
        key=tuple(z[n] for n in net.node_ids)
        if key in seen:raise ValueError('DUPLICATE_DECLARED_DESIGN_MASS')
        seen.add(key)
        if F(r['probability'])!=law.full_assignment_probability(net,z):
            raise ValueError('POPULATION_MASS_DIFFERS_FROM_DECLARED_DESIGN')


def check_mean_sufficiency(s,means):
    if not any(c['code']=='mean_sufficiency' and c['status']=='ADOPTED' for c in s['conditions']):return
    scope=(s.get('mean_sufficiency_scope') or {}).get('value')
    if not scope or scope['scope']!='ALL_BINARY_ASSIGNMENTS':raise ValueError('EXACT_MEAN_SUFFICIENCY_SCOPE_REQUIRED')
    from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec
    ex=(s.get('exposure') or {}).get('value')
    if not ex:raise ValueError('EXACT_MEAN_SUFFICIENCY_EXPOSURE_REQUIRED')
    exposure=ExposureSpec(**ex);net=native_network(s);values={}
    for r in means:
        n=r['node']
        if n not in scope['covered_nodes']:continue
        neighbors=exposure.reference_nodes(net,n)
        if neighbors is None:neighbors={b if a==n else a for a,b in net.undirected_edges if n in (a,b)}
        state=exposure.classify(sum(r['assignment'][x] for x in neighbors),len(neighbors))
        key=(r['context'],n,r['assignment'][n],state);value=F(r['value'])
        if key in values and values[key]!=value:raise ValueError('EXACT_MEANS_CONTRADICT_ADOPTED_SUFFICIENCY')
        values[key]=value


def conditional_readings(s):
    a=contexts(s)
    if not a:return [('1',None,deepcopy(s))]
    result=[]
    for row in a['strata']:
        child=deepcopy(s)
        child['study']['value']['fixed_background']+='；'+a['variable']+'='+row['label']
        child['information']['value']['assignment_masses']=deepcopy(row['assignment_masses'])
        result.append((row['probability'],row['label'],child))
    return result


def evaluate_report(report):
    s=report['joint_entry']['reading'];rows=(s.get('exact_means') or {}).get('value')
    if rows is None:return None
    validate(s)
    from .joint_query_exchange import operator,evaluate
    h=operator(report);nodes=s['network']['value']['nodes']
    supplied={(r['context'],r['node'],tuple(r['assignment'][n] for n in nodes)):r['value'] for r in rows}
    if h['mode']!='ESTIMATE_POINT':return dict(state='FORMULA_ONLY',reason='数值资料尚不对应当前算子。')
    values={};missing=[]
    for q in h['queries']:
        key=(q.get('source_context'),q['unit'],tuple(q.get('assignment',[])))
        if q['kind']!='full_assignment_outcome_mean' or key not in supplied:missing.append(q['id'])
        else:values[q['id']]=supplied[key]
    if missing:return dict(state='FORMULA_ONLY',missing_queries=missing,reason='保留识别公式，未补造缺失的总体均值。')
    result=evaluate(h,values)
    return dict(state='EVALUATED_POPULATION_FUNCTIONAL',result=result,values=values,
                source='EXACT_POPULATION_MEANS',estimator_executed=False)
