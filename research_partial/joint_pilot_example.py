"""Explicitly synthetic certificate fixtures, never estimates from a paper's data."""
from copy import deepcopy
from cfm_id.finite_mean_joint_contract import JointMeanProblem, DECISIONS
from cfm_id_bridge.scientific_binding import sha


def problem():
    return JointMeanProblem.model_validate(dict(
        version='finite-mean-joint-1', model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',
        outcome_domain='BINARY', context='Synthetic local verifier pilot; not an empirical study',
        target_description='Policy A mean minus policy B mean', target={'a':'1','b':'-1'},target_offset='0',
        coordinates=[dict(id=k,description='Policy '+k+' population mean',lower='0',upper='1',known=None,
                          source_ids=['fixture']) for k in ('a','b')],
        constraints=[dict(id='aggregate',coefficients={'a':'1','b':'1'},relation='EQ',rhs='1',
                         adoption='ADOPTED',source_ids=['fixture'])],
        sources={'fixture':'Synthetic complete finite model. Means in [0,1], a+b=1. '
                 'Optional hypothetical order a>=b and difference a-b<=1/4 are not empirical claims.'},
        information='POPULATION_MEANS',model_complete=True,unresolved=[],additional_restrictions=[]))


def variants():
    a=problem().model_dump();b=deepcopy(a)
    b['constraints'].append(dict(id='order',coefficients={'a':'1','b':'-1'},relation='GE',rhs='0',
                                adoption='ADOPTED',source_ids=['fixture']))
    c=deepcopy(b)
    c['constraints'].append(dict(id='gap',coefficients={'a':'1','b':'-1'},relation='LE',rhs='1/4',
                                adoption='ADOPTED',source_ids=['fixture']))
    d=deepcopy(c);d['constraints'][-1]['rhs']='0'
    e=deepcopy(b);e['constraints'].append(dict(id='conflict',coefficients={'a':'1','b':'-1'},relation='LE',rhs='-1/4',
                                             adoption='ADOPTED',source_ids=['fixture']))
    return {k:JointMeanProblem.model_validate(v) for k,v in
            [('baseline',a),('order',b),('bounded_gap',c),('point',d),('incompatible',e)]}


def synthetic_review(p):
    return dict(version=p.version,problem_sha256=sha(p),reviewer='local synthetic pilot',
                evidence='Synthetic mathematical fixture only; no real research assumptions approved.',
                authority='SYNTHETIC_TEST',decisions=dict.fromkeys(DECISIONS,'ACCEPTED'))
