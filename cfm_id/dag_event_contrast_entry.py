"""Compose evaluations of an existing, independently verified ID functional.

No ID rule, solver or mathematical certificate is changed. A failure to identify
the endpoint distribution does not prove its requested contrast unidentifiable.
"""
from copy import deepcopy
from cfm_id_llm.compact_study import digest
from . import dag_joint

OPERATION='DAG_EVENT_CONTRAST'
VERSION='dag-event-contrast/1'


def coordinates(reading):
    t=reading['dag_target']['value'];g=reading['graph']['value']
    first=t['intervention_values'];second=t.get('reference_intervention_values');event=t.get('outcome_event')
    if t['query_kind']!='CONTRAST' or t['conditioned_on']:
        raise ValueError('DAG_EVENT_CONTRAST_TARGET_REQUIRED')
    if (not isinstance(second,dict) or not isinstance(event,dict) or not event
            or set(first)!=set(t['treatments']) or set(second)!=set(t['treatments'])
            or set(event)!=set(t['outcome'])):
        raise ValueError('DAG_CONTRAST_COORDINATES_REQUIRED')
    for values in (first,second,event):
        for n,v in values.items():
            if not isinstance(v,str) or not v.strip():raise ValueError('DAG_CONTRAST_COORDINATES_REQUIRED')
            domain=g.get('variable_definitions',{}).get(n,{}).get('values',[])
            if domain and v not in domain:raise ValueError('DAG_CONTRAST_VALUE_OUTSIDE_DECLARED_DOMAIN')
    return dict(treatments=deepcopy(t['treatments']),outcome=deepcopy(t['outcome']),
        first=deepcopy(first),second=deepcopy(second),event=deepcopy(event),
        context=t['context'],period=t['period'])


def compose(reading,problem,native):
    target=coordinates(reading)
    if native['state']!='POINT' or not native.get('independent_replay'):
        return dict(state='UNSUPPORTED',reason_code='DAG_CONTRAST_ENDPOINT_FORMULA_NOT_AVAILABLE',
            endpoint_result=deepcopy(native),independent_replay=False,
            backend_called=native.get('backend_called',False),
            nonidentification_proved=False)
    c=native['certificate']
    if not dag_joint.replay(c,problem):raise ValueError('DAG_CONTRAST_ENDPOINT_REPLAY_REQUIRED')
    # Keep the full verified expression for each substitution. In particular,
    # never substitute inside a summation's bound variables or drop latent paths.
    operator=dict(operation='FIRST_MINUS_SECOND',operands=[dict(
        operation='EVALUATE_DISTRIBUTION',functional=deepcopy(c['functional']),
        intervention=deepcopy(target[side]),event=deepcopy(target['event'])) for side in ('first','second')])
    certificate=dict(kind=OPERATION,version=VERSION,status='POINT',target=target,
        graph=deepcopy(c['graph']),native_problem=deepcopy(problem),
        distribution_certificate=deepcopy(c),functional=operator,
        source_target_binding=digest(reading['dag_target']))
    certificate['certificate_sha256']=digest(certificate)
    return dict(state='POINT',reason_code=None,certificate=certificate,
        independent_replay=True,backend_called=True,production_admission=False,
        estimation_handoff_allowed=False)


def replay(c,reading):
    try:
        original=c['distribution_certificate'];p=c['native_problem']
        if not dag_joint.replay(original,p):return False
        expected=compose(reading,p,dict(state='POINT',certificate=original,independent_replay=True,backend_called=True))['certificate']
        return digest(expected)==digest(c)
    except (KeyError,ValueError,TypeError,ArithmeticError):return False
