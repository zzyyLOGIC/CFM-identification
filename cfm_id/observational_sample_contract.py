"""Symbolic instance of the existing fixed-W observational arm theorem.

The observational allocation law remains an unknown population operator which
also defines the target averaging. No fake numeric law or empirical frequencies
are passed to the finite-law Core. Only its contrast/exposure algebra is reused.
"""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from cfm_id_llm.compact_study import digest
from cfm_id_llm.evaluation_weights import selected as evaluation_weights
from pfn_pipeline.identification_composition import EffectQueryV18,compile_effect_query_terms
from pfn_pipeline.identification_observational_effects import THEOREM
from pfn_pipeline.identification_observational_r3 import _manual_exposure_classify_v26
from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec

KIND='OBSERVATIONAL_SAMPLE_SYMBOLIC'
VERSION='observational-symbolic-sample/1'
GROUPS={k.upper():k for k in ('strict_majority_ties_low','three_level_treated_neighbor_fraction',
    'pretreatment_core_collaborator_majority','exact_treated_neighbor_count','any_treated_neighbor')}


def questions(f,p,*,locations=None):
    """Retain legacy research checks; replace only the numeric-law requirement."""
    q=[x for x in p.get('clarification_questions',[]) if x not in p.get('information_questions',[])]
    if locations is not None:
        locations.update({path:[x for x in items if x in q] for path,items in p.get('source_gap_questions',{}).items()})
    def ask(path,question):
        q.append(question)
        if locations is not None:locations.setdefault(path,[]).append(question)
    pop=set(f['target']['population'] or []);nodes=set(f['study']['nodes'])
    info=f['information'][0];scope=info.get('sample_scope') or {};support=f.get('sample_arm_support') or {}
    if info.get('same_study_and_context',{}).get('value') is not True:
        ask('information.0.same_study_and_context','这份样本是否对应本次评价的对象、结果时期和背景？')
    if (set(scope.get('treatment_nodes',[]))!=nodes or scope.get('jointly_observed') is not True
            or scope.get('conditioning_recorded') is not True or not scope.get('source_ids')
            or not pop<=set(info['outcome_nodes'])):
        ask('information.0.sample_scope','这些结果是否与全体对象的采用名单共同记录，并包含本题要控制的处理前背景？请说明实际记录范围。')
    if support.get('value') is False:return q,'OBSERVATIONAL_SAMPLE_POSITIVITY_DECLINED'
    if (support.get('value') is not True or support.get('covers_both_requested_arms') is not True
            or not pop<=set(support.get('covered_nodes',[])) or not support.get('source_ids')):
        ask('sample_arm_support','本次是否采用：在相同处理前背景下，每个评价对象的两种比较状态在总体中都有可能发生？样本中出现过这些状态不能代替这项条件；不清楚或不采用都可说明。')
    return list(dict.fromkeys(q)),None


def compatible_information(f,p):
    """Recognize the sample route without approving unresolved source notes."""
    return (len(f['information'])==1 and f['information'][0]['availability']=='FINITE_SAMPLE'
        and f['information'][0]['operator']=='FINITE_SAMPLE'
        and f['target']['averaging'] in ('UNKNOWN','OBSERVED_ALLOCATION_CONDITIONAL')
        and p['state']=='NEEDS_INPUT'
        and not f['additional_restrictions']
        and not any(r['adoption']!='NOT_ADOPTED' for r in f.get('mean_relations',[])))


def eligible(f,p):
    return compatible_information(f,p) and not f['unresolved']


def admitted_weights(t):
    weights=evaluation_weights(t)
    if t['aggregation']=='WEIGHTED_MEAN':
        timing=t.get('weights_fixed_before_treatment') or {}
        if timing.get('value') is not True or not timing.get('source_ids'):
            raise ValueError('OBSERVATIONAL_SAMPLE_PRETREATMENT_WEIGHTS_REQUIRED')
    return weights


def terms(f):
    t=f['target'];a=t['first'];b=t['second'];pop=t['population']
    if not pop or len(set(pop))!=len(pop):raise ValueError('OBSERVATIONAL_SAMPLE_POPULATION_REQUIRED')
    cohort=t.get('population_fixed_before_treatment') or {}
    if len(pop)>1 and (cohort.get('value') is not True or not cohort.get('source_ids')):
        raise ValueError('OBSERVATIONAL_SAMPLE_PRETREATMENT_COHORT_REQUIRED')
    weights=admitted_weights(t)
    sign=1
    if t['kind']!='SPILLOVER_EFFECT' and a['own']==0:a,b=b,a;sign=-1
    query=EffectQueryV18({'DIRECT_EFFECT':'DIRECT','SPILLOVER_EFFECT':'SPILLOVER','LOCAL_TOTAL_EFFECT':'TOTAL'}[t['kind']],
        tuple(weights.items()),b['exposure'],a['exposure'],spillover_own_treatment=a['own'],
        # This compiler only expands the declared target. Source review and
        # scientific adoption remain mandatory in the surrounding entry.
        cohort_authority='STUDY_PROTOCOL' if len(pop)>1 else None,
        cohort_evidence=('Source-reviewed pretreatment evaluation scope: '+','.join(cohort['source_ids'])) if len(pop)>1 else None)
    out=[dict(x.json_payload(),coefficient=str(sign*x.coefficient)) for x in compile_effect_query_terms(query)]
    # Check the typed recipe against the original ordered target, independently.
    expected={(n,a['own'],a['exposure']):sign*weights[n] for n in pop}
    for n in pop:
        key=(n,b['own'],b['exposure']);expected[key]=expected.get(key,F(0))-sign*weights[n]
    got={(x['node_id'],x['own_treatment'],x['exposure_state']):F(x['coefficient']) for x in out}
    if {k:v for k,v in expected.items() if v}!=got:raise ValueError('OBSERVATIONAL_SAMPLE_RECIPE_CHANGED_TARGET')
    return out


def references(f):
    nodes=f['study']['nodes'];refs={n:set() for n in nodes}
    for a,b in f['study']['edges']:refs[a].add(b);refs[b].add(a)
    if f['exposure']['kind']=='PRETREATMENT_CORE_COLLABORATOR_MAJORITY':
        core=f['exposure']['core_collaborators']
        if not core or set(core)!=set(nodes) or any(not core[n] or not set(core[n])<=refs[n] for n in nodes):
            raise ValueError('OBSERVATIONAL_SAMPLE_REFERENCE_SCOPE_INVALID')
        refs={n:set(core[n]) for n in nodes}
    return {n:sorted(v,key=nodes.index) for n,v in refs.items()}


def certificate(f,p):
    if not eligible(f,p) or questions(f,p)!=([],None):raise ValueError('OBSERVATIONAL_SAMPLE_NOT_ADMITTED')
    if f['target']['averaging']!='OBSERVED_ALLOCATION_CONDITIONAL':raise ValueError('OBSERVATIONAL_SAMPLE_AVERAGING_REQUIRED')
    nodes=f['study']['nodes']
    if len(nodes)>12:raise ValueError('OBSERVATIONAL_SAMPLE_EVENT_ENUMERATION_LIMIT_12')
    refs=references(f);group=GROUPS[f['exposure']['kind']];exposure=ExposureSpec(group)
    rows=list(product((0,1),repeat=len(nodes)));pos={n:j for j,n in enumerate(nodes)}
    atoms=terms(f)
    for atom in atoms:
        n=atom['node_id'];r=refs[n]
        indices=[j for j,z in enumerate(rows) if z[pos[n]]==atom['own_treatment']
            and exposure.classify(sum(z[pos[k]] for k in r),len(r))==atom['exposure_state']]
        if not indices:raise ValueError('OBSERVATIONAL_SAMPLE_EMPTY_TARGET_EVENT')
        atom.update(assignment_indices=indices,operator='OBSERVED_CONDITIONAL_MEAN',support='ASSUMED_POSITIVE_POPULATION_EVENT')
    c=dict(kind=KIND,version=VERSION,status='POINT',theorem=THEOREM,source_facts_sha256=digest(f),
        study=deepcopy(f['study']),target=deepcopy(f['target']),conditioning=deepcopy(f['conditioning']),
        exposure=deepcopy(f['exposure']),reference_nodes=refs,node_order=nodes,
        assignment_rows=[list(z) for z in rows],terms=atoms,
        population_law=dict(kind='UNKNOWN_OBSERVATIONAL_JOINT_LAW',symbol='p_obs(T|W)',role='BOTH_OBSERVABLE_INFORMATION_AND_TARGET_AVERAGING'),
        proof_rule='FULL_VECTOR_CONDITIONAL_EXCHANGEABILITY_AND_CONSISTENCY_THEN_EVENT_AVERAGING',
        sample_used_as_population=False,numerical_support_checked=False,estimator_executed=False,production_admission=False)
    c['certificate_sha256']=digest(c);verify(c,f,p);return c


def verify(c,f,p):
    if not eligible(f,p) or questions(f,p)!=([],None):raise ValueError('OBSERVATIONAL_SAMPLE_NOT_ADMITTED')
    if c['certificate_sha256']!=digest({k:v for k,v in c.items() if k!='certificate_sha256'}):
        raise ValueError('OBSERVATIONAL_SAMPLE_CERTIFICATE_CHANGED')
    if (c['kind']!=KIND or c['version']!=VERSION or c['status']!='POINT' or c['theorem']!=THEOREM
            or c['source_facts_sha256']!=digest(f) or c['study']!=f['study'] or c['target']!=f['target']
            or c['conditioning']!=f['conditioning'] or c['exposure']!=f['exposure']):
        raise ValueError('OBSERVATIONAL_SAMPLE_SCOPE_CHANGED')
    if any(c[k] is not False for k in ('sample_used_as_population','numerical_support_checked','estimator_executed','production_admission')):
        raise ValueError('OBSERVATIONAL_SAMPLE_PROOF_SCOPE_INFLATED')
    if (c['population_law']!=dict(kind='UNKNOWN_OBSERVATIONAL_JOINT_LAW',symbol='p_obs(T|W)',role='BOTH_OBSERVABLE_INFORMATION_AND_TARGET_AVERAGING')
            or c['proof_rule']!='FULL_VECTOR_CONDITIONAL_EXCHANGEABILITY_AND_CONSISTENCY_THEN_EVENT_AVERAGING'):
        raise ValueError('OBSERVATIONAL_SAMPLE_AVERAGING_RULE_CHANGED')
    nodes=f['study']['nodes'];rows=[list(z) for z in product((0,1),repeat=len(nodes))];refs=references(f)
    if c['node_order']!=nodes or c['assignment_rows']!=rows or c['reference_nodes']!=refs:
        raise ValueError('OBSERVATIONAL_SAMPLE_ASSIGNMENT_DOMAIN_CHANGED')
    expected={}
    t=f['target'];pop=t['population'];weights=admitted_weights(t)
    for name,sign in (('first',1),('second',-1)):
        for n in pop:
            key=(n,t[name]['own'],t[name]['exposure']);expected[key]=expected.get(key,F(0))+sign*weights[n]
    found={}
    for atom in c['terms']:
        n=atom['node_id'];key=(n,atom['own_treatment'],atom['exposure_state'])
        if key in found or n not in refs:raise ValueError('OBSERVATIONAL_SAMPLE_TERM_COORDINATES_CHANGED')
        found[key]=F(atom['coefficient'])
        selected=[j for j,z in enumerate(rows) if z[nodes.index(n)]==key[1] and
            _manual_exposure_classify_v26(sum(z[nodes.index(k)] for k in refs[n]),len(refs[n]),GROUPS[f['exposure']['kind']])==key[2]]
        if not selected or atom['assignment_indices']!=selected or atom['operator']!='OBSERVED_CONDITIONAL_MEAN' or atom['support']!='ASSUMED_POSITIVE_POPULATION_EVENT':
            raise ValueError('OBSERVATIONAL_SAMPLE_EVENT_PARTITION_CHANGED')
    if found!={k:v for k,v in expected.items() if v}:raise ValueError('OBSERVATIONAL_SAMPLE_DIRECTION_OR_WEIGHT_CHANGED')
    return True
