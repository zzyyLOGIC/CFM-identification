"""Known policy means over declared choice proportions, using existing LP.

Each causal policy mean must first have an independently replayed point
certificate. The remaining range is over policy choices, not causal ignorance.
No outcomes or probabilities are estimated, filled, or renormalized here.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from cfm_id_bridge.scientific_binding import sha

KIND='POLICY_CHOICE_RANGE'


def requested(s):
    t=s['target']['value']
    return any(c.get('probability_bounds') is not None for side in (t['components'],t.get('reference_components') or []) for c in side)


def check_side(side):
    bounds=[]
    for c in side:
        b=c.get('probability_bounds');p=c['probability']
        if b is None:
            if p is None:
                if len(side)!=1:raise ValueError('POLICY_CHOICE_PROPORTION_REQUIRED')
                p='1'
            b=[p,p]
        if len(b)!=2:raise ValueError('POLICY_CHOICE_TWO_ENDPOINTS_REQUIRED')
        lo,hi=map(F,b)
        if not 0<=lo<=hi<=1:raise ValueError('POLICY_CHOICE_INVALID_INTERVAL')
        if p is not None and (lo!=F(p) or hi!=F(p)):raise ValueError('POLICY_CHOICE_CONFLICTING_POINT_AND_RANGE')
        bounds.append((lo,hi))
    if not sum(a for a,b in bounds)<=1<=sum(b for a,b in bounds):
        raise ValueError('POLICY_CHOICE_NORMALIZATION_INFEASIBLE')
    return bounds


def complete(case,r,review):
    from . import network_existing_entry as entry,joint_natural_entry as flow,finite_mean_joint as solver
    from .network_policy_population import contexts,validate
    from .native_evidence import payload
    e=r['joint_entry'];s=e['reading'];t=s['target']['value'];validate(s)
    if contexts(s):return flow.stop(r,'UNSUPPORTED','CHOICE_RANGE_CONTEXT_NOT_CONNECTED',
        '已保留各背景及方案比例范围；当前范围转换尚未接入分层背景，未取其中一层替代。')
    means=(s.get('exact_means') or {}).get('value')
    if means is None:return flow.stop(r,'UNSUPPORTED','CHOICE_RANGE_EXACT_MEANS_REQUIRED',
        '已保留方案选择比例范围。当前范围计算需要对应政策的精确总体均值，未把样本均值或未知均值代入。')
    nodes=s['network']['value']['nodes']
    known={(x['node'],tuple(x['assignment'][n] for n in nodes)):F(x['value']) for x in means}
    sources={'question':case['business_question'],**{x['source_id']:x['text'] for x in case['sources']}}
    sid=list(sources);coordinates=[];constraints=[];coefficients={};components=[]
    sides=[(1,t['components'])]+([(-1,t['reference_components'])] if t['quantity']=='DIFFERENCE' else [])
    for side_index,(sign,side) in enumerate(sides):
        bounds=check_side(side);ids=[]
        for index,(component,(lo,hi)) in enumerate(zip(side,bounds)):
            child=deepcopy(s);fixed=deepcopy(component);fixed.update(probability=None);fixed.pop('probability_bounds',None)
            child['target']['value'].update(quantity='MEAN',components=[fixed],reference_components=None,distribution_complete=None)
            answer,inputs,trace=entry._execute(child,review,reviewed_entry=e)
            if answer.status!='POINT':
                e['candidate_findings']=trace
                return flow.stop(r,'UNSUPPORTED','CHOICE_COMPONENT_NOT_IDENTIFIED',entry.native_stop_message(answer))
            z=tuple(component['assignment'][n] for n in nodes)
            if any((n,z) not in known for n,w in t['weights'].items() if F(w)):
                return flow.stop(r,'UNSUPPORTED','CHOICE_COMPONENT_MEANS_UNAVAILABLE',
                    '已核验各政策公式，但比例范围计算缺少相应总体均值；没有从其他安排或样本补数。')
            mean=sum((F(w)*known[(n,z)] for n,w in t['weights'].items() if F(w)),F(0))
            key=f'p{side_index}_{index}';ids.append(key)
            coordinates.append(dict(id=key,description='方案选择指标的期望，即选择比例：'+str(component['assignment']),
                lower=str(lo),upper=str(hi),known=str(lo) if lo==hi else None,source_ids=sid))
            coefficients[key]=str(sign*mean)
            components.append(dict(id=key,side=side_index,assignment=component['assignment'],mean=str(mean),
                bounds=[str(lo),str(hi)],native_inputs=inputs,native_outcome=payload(answer)))
        constraints.append(dict(id=f'normalization_{side_index}',coefficients={k:'1' for k in ids},
            relation='EQ',rhs='1',adoption='ADOPTED',source_ids=sid))
    problem=dict(version=solver.VERSION,model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',outcome_domain='REAL',
        context=s['study']['value']['fixed_background'],target_description=t['description'],target=coefficients,target_offset='0',
        coordinates=coordinates,constraints=constraints,sources=sources,information='POPULATION_MEANS',
        model_complete=True,unresolved=[],additional_restrictions=[])
    p=solver.validate(problem)
    native=solver.submit(problem,dict(version=solver.VERSION,problem_sha256=sha(p),reviewer='homepage researcher',
        evidence='Source-bound policy choices and separately replayed policy means: '+review['binding'],authority=review['authority'],
        decisions={k:'ACCEPTED' for k in solver.DECISIONS}))
    if not native.get('independent_replay'):
        return flow.stop(r,native['state'],native.get('reason_code'),'已核验政策均值；方案比例的联合范围计算尚未完成。')
    cert=dict(kind=KIND,target=deepcopy(t),study=deepcopy(s['study']['value']),components=components,
        problem=problem,native=native,lower=native['certificate']['lower'],upper=native['certificate']['upper'],
        point_identified_for_each_policy=True,range_reason='DECLARED_POLICY_CHOICE_PROPORTIONS',
        identified_functional=' + '.join('('+v+')*'+k for k,v in coefficients.items()))
    e.update(completed=True,state=native['state'],reason_code=None,native_result=dict(state=native['state'],certificate=cert,
        independent_replay=True),message='各方案的平均结果已分别识别；所示范围来自你给定的方案选择比例，未把它当作因果效果本身不可识别。')
    r.update(review_record=deepcopy(review),backend_called=True,independent_replay=True,decision='CONDITIONAL_RESULT')
    r['proof']=dict(method=e['operation'],binder=flow.VERSION,certificate=cert,
        source_binding=entry.reader.binding(case,s),review_binding=review['binding'])
    return r
