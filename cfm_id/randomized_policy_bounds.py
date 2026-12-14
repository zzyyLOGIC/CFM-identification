"""Project reviewed full-assignment means to the existing finite-mean solver.

Randomization and consistency identify supplied positive-support cell means.
Unobserved assignments retain the declared outcome bounds. No exposure
sufficiency is introduced. Every supplied mean is kept, including those with
zero target coefficient. Only an explicit scope declaration licenses a sharp
claim for the study. A complete projected LP alone gives an outer bound.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from cfm_id_bridge.scientific_binding import sha
from cfm_id_llm.joint_reading import sources
from . import finite_mean_joint as native
from . import network_mean_outer_entry as outer

VERSION='randomized-full-assignment-means/1'
CLOSURE=outer.POLICY_CODE


def assignment_law(s):
    from pfn_pipeline.network_inquiry_shadow import _make_design
    from pfn_pipeline._internal.identification.randomized_arm_family import AssignmentSpec
    from .network_policy_population import native_network
    return AssignmentSpec(_make_design(s['design']['value'])),native_network(s)


def selected(s):
    info=s['information']['value']
    if (s['family']['value']!='NETWORK_FINITE_POLICY'
            or info['operator']!='ASSIGNMENT_NODE_MEANS'
            or info['availability']!='SYMBOLIC_POPULATION_OPERATOR'
            or s['study']['value']['outcome_kind'] not in ('binary','continuous')
            or not (s.get('exact_means') or {}).get('value')
            or (s.get('averaging') or {}).get('value')
            or any(c['code']=='mean_sufficiency' and c['status']=='ADOPTED' for c in s['conditions'])):
        return False
    sides=[s['target']['value']['components'],s['target']['value'].get('reference_components') or []]
    if any(c.get('probability_bounds') is not None for side in sides for c in side):return False
    law,net=assignment_law(s)
    return any(law.full_assignment_probability(net,c['assignment'])==0 for side in sides for c in side)


def project(case,s):
    from .network_policy_population import validate
    from .observational_policy_bounds import outcome_ranges
    validate(s);catalog=sources(case);bounds=outcome_ranges(s,catalog)
    nodes=s['network']['value']['nodes'];info=s['information']['value'];t=s['target']['value']
    if len(nodes)>12:raise ValueError('FULL_ASSIGNMENT_MEAN_SCOPE_LIMIT_12')
    key=lambda z:tuple(z[n] for n in nodes)
    law,net=assignment_law(s)
    known={};support={}
    for row in s['exact_means']['value']:
        z=key(row['assignment']);p=law.full_assignment_probability(net,row['assignment'])
        if p<=0:raise ValueError('EXACT_MEAN_CONDITION_HAS_ZERO_SUPPORT')
        known[(row['node'],z)]=row['value'];support[z]=str(p)
    declared={(n,key(z)) for n in info['outcome_nodes'] for z in info['assignment_cells']}
    if set(known)!=declared:raise ValueError('EXACT_MEAN_VALUES_MUST_MATCH_DECLARED_COVERAGE')
    coefficients={}
    sides=[(1,t['components'])]+([(-1,t['reference_components'])] if t['quantity']=='DIFFERENCE' else [])
    for sign,side in sides:
        for component in side:
            z=key(component['assignment'])
            for n,w in t['weights'].items():
                k=(n,z);coefficients[k]=coefficients.get(k,F(0))+sign*F(w)*F(component['probability'] or '1')
    keys=sorted(set(known)|set(coefficients));ids={k:'mu_'+str(i) for i,k in enumerate(keys)}
    coordinates=[dict(id=ids[k],description='Mean outcome for '+k[0]+' under '+str(dict(zip(nodes,k[1]))),
        lower=str(bounds[k[0]][0]),upper=str(bounds[k[0]][1]),known=known.get(k),source_ids=list(catalog)) for k in keys]
    p=dict(version=native.VERSION,model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',
        outcome_domain='BINARY' if s['study']['value']['outcome_kind']=='binary' else 'REAL',
        context=s['study']['value']['fixed_background'],target_description=t['description'],
        target={ids[k]:str(v) for k,v in coefficients.items() if v},target_offset='0',
        coordinates=coordinates,constraints=[],sources=catalog,information='POPULATION_MEANS',
        model_complete=True,unresolved=[],additional_restrictions=[])
    projection=dict(version=VERSION,node_order=nodes,target=deepcopy(t),
        coordinates=[dict(id=ids[k],node=k[0],assignment=list(k[1]),known_support=support.get(k[1])) for k in keys],
        reading_sha256=digest(s),scope='FULL_ASSIGNMENT_MEANS_WITH_DECLARED_NODE_BOUNDS')
    native.validate(p)
    return p,projection


def complete(case,r,review):
    from . import joint_natural_entry as flow
    from .network_existing_entry import reader
    e=r['joint_entry'];p,projection=project(case,e['reading'])
    if p!=e['problem'] or projection!=e['projection']:raise ValueError('POLICY_BOUND_PROJECTION_CHANGED')
    enclosing=outer.check_policy_review(e,review)
    if enclosing:
        evidence=('Outer bounds only. The projected finite mean problem is fully specified. '
                  'Completeness of the causal restrictions remains unknown. Review: ')
    else:
        evidence='Source-audited full-assignment means, original design support, bounded complete model and current scientific review: '
    result=native.submit(p,dict(version=native.VERSION,problem_sha256=sha(native.validate(p)),
        reviewer='homepage researcher',authority=review['authority'],
        evidence=evidence+review['binding'],
        decisions={k:'ACCEPTED' for k in native.DECISIONS}))
    if enclosing:
        result=outer.wrap(result,e['reading'],p,projection)
    e.update(completed=True,state=result['state'],reason_code=result.get('reason_code'),native_result=result,
        message='已保留原政策比较，按完整安排的已知均值和结果范围求界，并核验证书。')
    if enclosing:
        messages={
            'PARTIAL':('The draw could not produce every requested plan. These bounds use the reported averages and the outcome limits.',
                       '原抽签无法产生所有目标方案。这里按已知均值和结果取值范围求界。'),
            'POINT':('The stated conditions already determine the value.','已列条件已经确定了目标值。'),
            'INCOMPATIBLE':('The stated conditions conflict.','已列条件相互冲突。')}
        e['message']=messages.get(result['state'],('Could not verify the bounds.','暂未核验界限。'))[0 if case.get('response_language')=='en' else 1]
    r.update(review_record=deepcopy(review),backend_called=result['backend_called'],independent_replay=result['independent_replay'],
        decision='CONDITIONAL_RESULT' if result['independent_replay'] else 'WITHHELD')
    if result['independent_replay']:r['proof']=dict(method=e['operation'],binder=flow.VERSION,
        certificate=result['certificate'],projection=projection,source_binding=reader.binding(case,e['reading']),review_binding=review['binding'])
    return r
