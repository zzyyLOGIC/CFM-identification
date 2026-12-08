"""Symbolic sample interface to the existing finite binary-IV model.

No empirical frequencies are supplied to the population-law solver. The
certificate checks the same response types and their linear observation map;
it does not claim a numerical feasibility check on an unknown population law.
"""
from copy import deepcopy
from itertools import product
from cfm_id_llm.compact_study import digest
from .iv_types import enumerate_types

KIND='IV_SAMPLE_SYMBOLIC'
VERSION='iv-symbolic-sample/1'
RELEVANCE='positive_first_stage'
RELEVANCE_LABEL='邀请或资格在总体上确实提高了接受处理的概率'


def validate(s):
    t=s['target']['value'];info=s['information']['value']
    if info['kind']!='FINITE_SAMPLE' or info['cells']:
        raise ValueError('IV_SAMPLE_MUST_NOT_CONTAIN_POPULATION_CELLS')
    if info['same_scope'] is not True or info.get('jointly_observed') is not True:
        raise ValueError('IV_JOINT_SAMPLE_SCOPE_REQUIRED')
    if t['kind'] not in ('LATE','ATE') or {t['treated'],t['reference']}!={0,1}:
        raise ValueError('IV_SAMPLE_TARGET_INVALID')
    from .iv_natural_entry import LABELS
    conditions={c['code']:c for c in s['conditions']}
    required=set(LABELS)-{'monotonicity_direction'}
    mono=conditions['monotonicity_direction']['status']=='ADOPTED'
    if t['kind']=='LATE':required|={'monotonicity_direction',RELEVANCE}
    if any(conditions.get(k,{}).get('status')!='ADOPTED' for k in required):
        raise ValueError('IV_SAMPLE_PREMISES_REQUIRED')
    if t['kind']=='ATE' and conditions['monotonicity_direction']['status'] not in ('ADOPTED','NOT_ADOPTED'):
        raise ValueError('IV_SAMPLE_MONOTONICITY_DECISION_REQUIRED')
    if any(c['status'] not in ('NOT_ADOPTED','UNKNOWN') for c in s['remaining']):
        raise ValueError('IV_SAMPLE_EXTRA_RESTRICTION_NOT_CONNECTED')
    return t,mono


def certificate(s):
    t,mono=validate(s);types=[list(x) for x in enumerate_types(mono)]
    coords=[list(x) for x in product((0,1),repeat=3)]
    matrix=[[int(row[z]==d and row[2+d]==y) for row in types] for z,d,y in coords]
    effect=[row[3]-row[2] for row in types]
    first=[row[1]-row[0] for row in types]
    itt=[row[2+row[1]]-row[2+row[0]] for row in types]
    sign=t['treated']-t['reference']
    model=dict(types=types,observed_coordinates=coords,observation_matrix=matrix,
        probability_symbols=[f'p_{z}{d}{y}' for z,d,y in coords],
        latent_masses='nonnegative, sum to one',equations='A q = p',
        effect_coefficients=effect,first_stage_coefficients=first,itt_coefficients=itt)
    formula=(dict(operation='WALD_RATIO',direction=sign,numerator='E[Y|Z=1]-E[Y|Z=0]',
        denominator='E[D|Z=1]-E[D|Z=0]',denominator_requirement='STRICTLY_POSITIVE')
        if t['kind']=='LATE' else dict(operation='FINITE_RESPONSE_TYPE_BOUNDS',direction=sign,
        lower='min over q>=0, sum(q)=1, A q=p',upper='max over q>=0, sum(q)=1, A q=p',
        objective=[sign*x for x in effect]))
    c=dict(kind=KIND,version=VERSION,status='POINT' if t['kind']=='LATE' else 'SYMBOLIC_BOUNDS',
        target=deepcopy(t),study=deepcopy(s['study']['value']),source_reading_sha256=digest(s),
        monotonicity=mono,model=model,functional=formula,
        proof_scope='IF_ADOPTED_IV_MODEL_AND_SUPPORT_HOLD',
        numerical_population_compatibility_checked=False,sample_used_as_population=False,
        estimator_executed=False,production_admission=False)
    c['certificate_sha256']=digest(c)
    verify(c,s)
    return c


def verify(c,s):
    t,mono=validate(s)
    if c['certificate_sha256']!=digest({k:v for k,v in c.items() if k!='certificate_sha256'}):
        raise ValueError('IV_SYMBOLIC_CERTIFICATE_CHANGED')
    if (c['kind']!=KIND or c['version']!=VERSION or c['source_reading_sha256']!=digest(s)
            or c['target']!=t or c['study']!=s['study']['value'] or c['monotonicity']!=mono
            or c['proof_scope']!='IF_ADOPTED_IV_MODEL_AND_SUPPORT_HOLD'):
        raise ValueError('IV_SYMBOLIC_SOURCE_OR_TARGET_CHANGED')
    if any(c[k] is not False for k in ('numerical_population_compatibility_checked',
        'sample_used_as_population','estimator_executed','production_admission')):
        raise ValueError('IV_SYMBOLIC_SCOPE_INFLATED')
    # Independent coordinate enumeration; no numeric substitute for p.
    rows=[list(x) for x in product((0,1),repeat=4) if not mono or x[1]>=x[0]]
    m=c['model'];coords=[list(x) for x in product((0,1),repeat=3)]
    if m['types']!=rows or m['observed_coordinates']!=coords:
        raise ValueError('IV_SYMBOLIC_RESPONSE_TYPES_CHANGED')
    expected=[[int(row[z]==d)*int(row[2+d]==y) for row in rows] for z,d,y in coords]
    if m['observation_matrix']!=expected or m['probability_symbols']!=[f'p_{z}{d}{y}' for z,d,y in coords]:
        raise ValueError('IV_SYMBOLIC_OBSERVATION_MAP_CHANGED')
    if m['latent_masses']!='nonnegative, sum to one' or m['equations']!='A q = p':
        raise ValueError('IV_SYMBOLIC_MODEL_CONSTRAINTS_CHANGED')
    effect=[r[3]-r[2] for r in rows];first=[r[1]-r[0] for r in rows]
    itt=[sum((1 if z else -1)*y*expected[k][j] for k,(z,d,y) in enumerate(coords)) for j in range(len(rows))]
    if (m['effect_coefficients']!=effect or m['first_stage_coefficients']!=first or m['itt_coefficients']!=itt):
        raise ValueError('IV_SYMBOLIC_LINEAR_IDENTITY_CHANGED')
    f=c['functional'];sign=t['treated']-t['reference']
    if t['kind']=='LATE':
        if any(a!=b*d for a,b,d in zip(itt,effect,first)) or any(x not in (0,1) for x in first):
            raise ValueError('IV_COMPLIER_IDENTITY_FAILED')
        expected_formula=dict(operation='WALD_RATIO',direction=sign,numerator='E[Y|Z=1]-E[Y|Z=0]',
            denominator='E[D|Z=1]-E[D|Z=0]',denominator_requirement='STRICTLY_POSITIVE')
        status='POINT'
    else:
        expected_formula=dict(operation='FINITE_RESPONSE_TYPE_BOUNDS',direction=sign,
            lower='min over q>=0, sum(q)=1, A q=p',upper='max over q>=0, sum(q)=1, A q=p',
            objective=[sign*x for x in effect]);status='SYMBOLIC_BOUNDS'
    if f!=expected_formula or c['status']!=status:raise ValueError('IV_SYMBOLIC_FUNCTIONAL_CHANGED')
    return True
