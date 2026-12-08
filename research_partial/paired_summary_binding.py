"""Bind reviewed paired summaries to retained symbolic bounds and estimator.

No new causal solver. Statistical assessment is a separate outer adapter. Public review is performed
by the pipeline before this adapter; this module does not approve a study.
"""
from fractions import Fraction as Q
import pandas as pd
from cfm_id import symbolic_mean_joint as route
from cfm_id_bridge.scientific_binding import sha
from . import network_mean_sensitivity as sensitivity


def _mean_point_problem(material):
    """Mean comparability is weaker than distributional unconfoundedness.

    Use equalities in the retained mean model, never add a no-confounding DAG.
    The checked global lower/upper faces must be the same affine function.
    """
    t=target(material)
    prepared=sensitivity.prepare(t,{s['source_id']:s['text'] for s in material['sources']},
                                  first_share='1/2',separated_networks=True)
    p=prepared['problem']
    p['parameters']=[v for v in p['parameters'] if v['id']!='delta']
    p['sources']['mean_comparability']='The reviewed source adopts x=m1 and y=m0 for the whole fixed target. This is a mean restriction, not full distributional exchangeability.'
    p['constraints']=[dict(id='mean_comparability_'+k,coefficients={k:'1'},relation='EQ',
        rhs=dict(constant='0',coefficients={m:'1'}),adoption='ADOPTED',source_ids=['mean_comparability'])
        for k,m in (('x','m1'),('y','m0'))]
    certificate=route.solve(p)
    if not route.replay(certificate,p): raise ValueError('MEAN_CERTIFICATE_REPLAY_FAILED')
    if certificate['parameters']!=['m1','m0'] or any(v['lower']!='0' or v['upper']!='1' for v in certificate['parameter_domain']):
        raise ValueError('MEAN_PARAMETER_DOMAIN_CHANGED')
    # On [0,1]^2 the largest value of c+a*m1+b*m0 is c+max(a,0)+max(b,0).
    # These faces are already checked by the independent native LP verifier.
    def global_identity(face):
        return (face['value']==['0','1','-1'] and all(
            Q(r['le_zero'][0])+sum(max(Q(v),0) for v in r['le_zero'][1:])<=0 for r in face['region']))
    if not all(any(global_identity(f) for f in certificate[k]) for k in ('lower','upper')):
        raise ValueError('POINT_MEAN_IDENTITY_NOT_CERTIFIED')
    return p,certificate


def _estimate_mean(material,certificate):
    from pfn_pipeline._internal.estimation.functional import ProgramExecutorEstimator
    from pfn_pipeline._internal.identification.schemas import (ConditionalMean,DifferenceFunctional,
        PointEstimationRequest,IdentificationStatus,VerificationStatus)
    program=DifferenceFunctional(left=ConditionalMean(outcome='Outcome',treatment='Policy',treatment_value=1),
        right=ConditionalMean(outcome='Outcome',treatment='Policy',treatment_value=0))
    request=PointEstimationRequest(estimand='ATE',identification_status=IdentificationStatus.POINT,
        treatment='Policy',outcome='Outcome',program=program,required_population_objects=program.required_population_objects(),
        validity_domain=dict(source_binding=material['binding'],target=target(material),weighting='equal complete pairs',
            mean_certificate_sha256=certificate['certificate_sha256']),
        assumptions=['Reviewed mean comparability, consistency, separate network processes, bounded proportions'],
        guarantee='Native global lower and upper mean bounds coincide; empirical premises are not proved',
        identification_backend='symbolic_mean_joint + independent replay',verification_status=VerificationStatus.VERIFIED)
    data=pd.DataFrame([{'Policy':a,'Outcome':float(Q(r[k]))} for r in material['records'] for a,k in ((1,'first'),(0,'second'))])
    return request,ProgramExecutorEstimator().estimate(request,data)


def target(material):
    m=material['metadata']['mapping']
    return dict(version='paired-network-summary/1',unit='network_process',weighting='EQUAL_PAIRS',
        population='ALL_TABLE_PAIRS',pair_ids=[r['pair'] for r in material['records']],
        operation='FIRST_MINUS_SECOND',first=1,second=0,policies={'1':m['first_policy'],'0':m['second_policy']},
        outcome=m['outcome'],outcome_range=['0','1'],data_role='FINITE_SAMPLE',
        source_binding=material['binding'])


def identify_and_estimate(material, specification, *, comparable, uncertainty_adopted=False, include_uncertainty=False, include_estimation=True):
    from .paired_uncertainty import assess
    t=target(material); rows=material['records']
    # Complete balanced pairs are required; no hidden weighting or deletion.
    if len({r['pair'] for r in rows})!=len(rows) or len(rows)<2: raise ValueError('INVALID_PAIRS')
    means={k:sum(Q(r[k]) for r in rows)/len(rows) for k in ('first','second')}
    if any(not 0<=Q(r[k])<=1 for r in rows for k in means): raise ValueError('OUTCOME_RANGE_CHANGED')
    uncertainty=assess(material,specification,adopted=uncertainty_adopted) if include_uncertainty else None
    if uncertainty is not None:
        uncertainty['interval_is_causal_point_interval']=bool(comparable and uncertainty['confidence_interval'])
    common=dict(target=t,means={k:str(v) for k,v in means.items()},pairs=len(rows),networks=2*len(rows),
                confidence_interval=False,population_endpoints_known=False,pfn_executed=False,
                empirical_premises_proved=False,records_sha256=sha(rows),uncertainty=uncertainty)
    if comparable:
        problem,certificate=_mean_point_problem(material)
        if not include_estimation:
            return dict(common,state='POINT',formula=r'\tau=m_1-m_0',certificate=certificate,
                        problem=problem,replay=True,estimate=None,estimator=None,
                        scientific_approval=False,estimation_handoff_allowed=False)
        request,estimated=_estimate_mean(material,certificate)
        expected=means['first']-means['second']
        if abs(float(expected)-estimated.estimate)>1e-12: raise ValueError('PAIRED_TARGET_CHANGED')
        return dict(common,state='POINT',formula=r'\tau=m_1-m_0',certificate=certificate,
            problem=problem,replay=True,estimate=estimated.estimate,estimate_exact=str(expected),
            estimator='ProgramExecutorEstimator',estimation_request=request.model_dump(mode='json'))
    result=compare(material,specification,['1'],uncertainty=uncertainty,with_curve=False)
    return dict(common,state='PARTIAL',formula=result['unrestricted_formula'],
                certificate=result['certificate'],problem=result['problem'],replay=True,
                sample_bounds=result['rows'][0],estimator='Sample plug-in for identification endpoints')


def compare(material,specification,deltas,*,uncertainty=None,with_curve=True):
    t=target(material)
    if not isinstance(deltas,list) or not 1<=len(deltas)<=8: raise ValueError('请选择1至8个偏差上限。')
    values=[str(Q(d)) for d in deltas]
    if any(not 0<=Q(d)<=1 for d in values): raise ValueError('比例结果的偏差上限须在0到1之间。')
    source={s['source_id']:s['text'] for s in material['sources']}
    prepared=sensitivity.prepare(t,source,first_share='1/2',separated_networks=True,
        adopted_extra_restrictions=[c for c in specification['additional_constraints'] if c['state']!='REJECTED'])
    package=sensitivity.certify(prepared)
    rows=material['records']; m={k:sum(Q(r[k]) for r in rows)/len(rows) for k in ('first','second')}
    samples=[sensitivity.evaluate_sample(package,target=t,m1=str(m['first']),m0=str(m['second']),delta=d,
                                         source_binding=material['binding']) for d in values]
    result=dict(target=t,target_unchanged=True,input_binding=material['binding'],hypothetical_only=True,
        means={k:str(v) for k,v in m.items()},rows=samples,certificate=package['certificate'],problem=package['problem'],
        symbolic_certificate_verified=True,confidence_interval=False,population_endpoints_known=False,
        scientific_approval=False,retained_conditions=['consistency','separate_networks','bounded_proportion'],
        changed_condition='mean_comparability',
        unrestricted_formula=r'\frac{m_1-m_0-1}{2}\leq\tau\leq\frac{m_1-m_0+1}{2}',
        formula=r'L(\delta)=\frac{m_1-m_0+\max(0,m_1-\delta)-\min(1,m_0+\delta)}{2},\quad U(\delta)=\frac{m_1-m_0+\min(1,m_1+\delta)-\max(0,m_0-\delta)}{2}')
    if with_curve:
        from .paired_uncertainty import curve
        result['curve']=curve(package,t,material,uncertainty or {})
    return result
