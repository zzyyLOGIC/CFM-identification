"""Directed reference sets with existing Bernoulli support kernels.

This extends the input/target contract of the existing design-conditional event
rule. It does not pass an undirected surrogate graph to any causal backend.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from pfn_pipeline._internal.identification.schemas import HeterogeneousBernoulliDesignV1
from pfn_pipeline._internal.identification.randomized_arm_family.assignment import independent_bernoulli_neighbor_count_distribution
from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec
from pfn_pipeline._internal.identification.randomized_network_arm import _verify_heterogeneous_joint_support_independently
from .directed_event_contract import RULE
from .local_observation_contract import observed_operator,information_basis

VERSION='directed-local-bernoulli/1'
GROUPS={'strict_majority_ties_low','three_level_treated_neighbor_fraction','exact_treated_neighbor_count','any_treated_neighbor'}


def diagnose(s):
    net=s['network']['value'];design=s['design']['value'];ex=s['exposure']['value'];questions=[]
    if net.get('edge_orientation') not in ('SOURCE_TO_RECEIVER','RECEIVER_TO_SOURCE'):
        questions.append('关系表的两列哪一列是影响来源或上游，哪一列是接受影响的一方或下游？')
    if net.get('exposure_reference_direction') not in ('INCOMING','OUTGOING'):
        questions.append('本题参考影响本对象的上游，还是本对象影响的下游？')
    if design is not None and design['kind']!='heterogeneous_bernoulli_binary_v1':
        return questions,'DIRECTED_LOCAL_DESIGN_NOT_CONNECTED'
    if ex['grouping'] not in GROUPS|{'UNKNOWN'}:return questions,'DIRECTED_LOCAL_EXPOSURE_NOT_CONNECTED'
    return questions,None


def references(net):
    nodes=net['nodes'];refs={n:set() for n in nodes}
    if net['undirected'] is not False or net['complete'] is not True:
        raise ValueError('COMPLETE_DIRECTED_REFERENCE_NETWORK_REQUIRED')
    if len(set(nodes))!=len(nodes) or len({tuple(e) for e in net['edges']})!=len(net['edges']):
        raise ValueError('DUPLICATE_DIRECTED_NODES_OR_EDGES')
    orientation=net.get('edge_orientation');which=net.get('exposure_reference_direction')
    if orientation not in ('SOURCE_TO_RECEIVER','RECEIVER_TO_SOURCE') or which not in ('INCOMING','OUTGOING'):
        raise ValueError('DIRECTED_REFERENCE_ROLE_REQUIRED')
    for edge in net['edges']:
        if len(edge)!=2 or edge[0]==edge[1] or not set(edge)<=set(nodes):raise ValueError('INVALID_DIRECTED_EDGE')
        source,receiver=edge if orientation=='SOURCE_TO_RECEIVER' else reversed(edge)
        if which=='INCOMING':refs[receiver].add(source)
        else:refs[source].add(receiver)
    return {n:sorted(r,key=nodes.index) for n,r in refs.items()}


def geometry(s,t):
    if diagnose(s)!=([],None):raise ValueError('DIRECTED_LOCAL_FACTS_REQUIRED')
    net=s['network']['value'];d=HeterogeneousBernoulliDesignV1.model_validate(s['design']['value'])
    if set(d.propensities)!=set(net['nodes']):raise ValueError('DIRECTED_DESIGN_ROSTER_MISMATCH')
    refs=references(net);group=s['exposure']['value']['grouping'];exposure=ExposureSpec(group)
    if group not in GROUPS:raise ValueError('DIRECTED_LOCAL_EXPOSURE_NOT_CONNECTED')
    if t['remaining_assignment']!='ORIGINAL_DESIGN_CONDITIONAL' or t['fixed_before_assignment'] is not True:
        raise ValueError('DIRECTED_TARGET_SEMANTICS_NOT_ADMITTED')
    coefficients={}
    for node,weight in t['weights'].items():
        if not F(weight):continue
        for arm,sign in [(t['first'],1)]+([(t['second'],-1)] if t['second'] else []):
            key=(node,arm['own'],arm['exposure']);coefficients[key]=coefficients.get(key,F(0))+sign*F(weight)
    terms=[];supports=[]
    for (node,a,state),weight in coefficients.items():
        if not weight:continue
        counts=independent_bernoulli_neighbor_count_distribution(d.propensities,set(refs[node]))
        own=F(d.propensities[node]) if a else 1-F(d.propensities[node])
        probability=own*sum((mass for k,mass in enumerate(counts) if exposure.classify(k,len(refs[node]))==state),F(0))
        check=_verify_heterogeneous_joint_support_independently(None,d,node,a,state,group,reference_nodes=frozenset(refs[node]))
        if probability!=check:raise ValueError('DIRECTED_LOCAL_SUPPORT_REPLAY_MISMATCH')
        if probability<=0:raise ValueError('DIRECTED_LOCAL_ZERO_TARGET_SUPPORT')
        terms.append(dict(node_id=node,own_treatment=a,exposure_state=state,coefficient=str(weight)));supports.append(str(probability))
    if not terms:raise ValueError('DIRECTED_LOCAL_ZERO_TARGET')
    return refs,terms,supports


def verify(c,s,t,review):
    refs=references(s['network']['value']);d=HeterogeneousBernoulliDesignV1.model_validate(s['design']['value'])
    if (c['version']!=VERSION or c['rule']!=RULE or c['source_sha256']!=digest(s)
            or c['target']!=t or c['review_binding']!=review['binding'] or c['reference_nodes']!=refs
            or c['scope']!='IF_DECLARED_PREMISES_HOLD' or c['sample_used_as_population'] is not False):
        raise ValueError('DIRECTED_LOCAL_CERTIFICATE_SCOPE_CHANGED')
    if c['binding']!=digest({k:v for k,v in c.items() if k!='binding'}):raise ValueError('DIRECTED_LOCAL_CERTIFICATE_CHANGED')
    expected={}
    for node,weight in t['weights'].items():
        for arm,sign in [(t['first'],1)]+([(t['second'],-1)] if t['second'] else []):
            key=(node,arm['own'],arm['exposure']);expected[key]=expected.get(key,F(0))+sign*F(weight)
    found={}
    if len(c['terms'])!=len(c['support']):raise ValueError('DIRECTED_LOCAL_SUPPORT_COUNT_CHANGED')
    for term,claimed in zip(c['terms'],c['support']):
        key=(term['node_id'],term['own_treatment'],term['exposure_state'])
        if key in found:raise ValueError('DIRECTED_LOCAL_DUPLICATE_TERM')
        found[key]=F(term['coefficient'])
        actual=_verify_heterogeneous_joint_support_independently(None,d,*key,s['exposure']['value']['grouping'],reference_nodes=frozenset(refs[key[0]]))
        if actual<=0 or actual!=F(claimed):raise ValueError('DIRECTED_LOCAL_SUPPORT_CHANGED')
    if found!={k:v for k,v in expected.items() if v}:raise ValueError('DIRECTED_LOCAL_TARGET_CHANGED')
    return True


def solve(s,t,review,*,target_index):
    if review['authority']!='SYNTHETIC_TEST':
        return dict(state='UNSUPPORTED',reason_code='DIRECTED_LOCAL_EXTERNAL_REVIEW_NOT_CONNECTED',
            message='当前新增有向局部合同先用于合成研究核验，未扩大真实研究的批准权限。')
    refs,terms,support=geometry(s,t);needed={(a['node_id'],a['own_treatment'],a['exposure_state']) for a in terms}
    for index,claim in enumerate(s['information']):
        info=claim['value'];observed=observed_operator(info);operator=observed or info['operator']
        if info['same_scope'] is not True or not {x[0] for x in needed}<=set(info['outcome_nodes']):continue
        if info.get('target_indices') is not None and target_index not in info['target_indices']:continue
        if t.get('outcome') is not None and info.get('target_indices') is None:continue
        if info['availability']!='SYMBOLIC_POPULATION_OPERATOR' and not observed:continue
        if operator=='NODE_ARM_MEANS' and not needed<={(x['node'],x['own'],x['exposure']) for x in info['arm_cells']}:continue
        if operator not in ('NODE_ARM_MEANS','NODE_FULL_LAW','FULL_JOINT_LAW'):continue
        c=dict(version=VERSION,rule=RULE,source_sha256=digest(s),target=deepcopy(t),review_binding=review['binding'],
            reference_nodes=refs,terms=terms,support=support,scope='IF_DECLARED_PREMISES_HOLD',sample_used_as_population=False)
        c['binding']=digest(c);verify(c,s,t,review)
        formula=' + '.join(f"({x['coefficient']}) * E[Y_{x['node_id']}^obs | T_i={x['own_treatment']}, S_i={x['exposure_state']}, W]" for x in terms)
        evidence=dict(kind='DIRECTED_LOCAL_CONDITIONAL',directed_certificate=c,terms=terms,population_arm_support=support,
            target_fingerprint=digest(dict(target=t,source=s['study'],references=refs)),certificate_sha256=c['binding'],identified_functional=formula)
        summary=dict(status='POINT',identified_functional=formula,constituent_arms=[dict(node_id=x['node_id'],own_treatment=x['own_treatment'],
            exposure_state=x['exposure_state'],coefficient=x['coefficient'],joint_support=p) for x,p in zip(terms,support)])
        result=dict(state='POINT',summary=summary,native_evidence=evidence,source_index=index,independent_replay=True,
            message='保留有向关系及指定上游/下游，使用原随机化事件均值规则；未把关系改成无向。')
        if observed:result['information_basis']=information_basis(info)
        if t.get('outcome') is not None:result['outcome']=deepcopy(t['outcome'])
        return result
    return dict(state='UNSUPPORTED',reason_code='DIRECTED_LOCAL_INFORMATION_COVERAGE',message='记录或总体信息未覆盖原问所需对象及状态，未补造缺失资料。')
