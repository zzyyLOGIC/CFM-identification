"""Outer-mean relaxation, not a new sharp network or missing-data theorem."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import pytest

from cfm_id import symbolic_mean_joint as lp
from cfm_id.directed_event_binding import digest
from cfm_id.directed_event_contract import DirectedEventProblem
from cfm_id.directed_event_solver import derive
from research_partial.run_leung_conditional_theorem import declared_problem
from research_partial import directed_mean_comparison as c
from tests_gateway.test_directed_event_handoff import inputs


@pytest.fixture(scope='module')
def case():
    study, records=inputs(); problem=declared_problem(study)
    proof=derive(problem)['certificate']
    domain={'lower':'0','upper':'1','source':'Explicit hypothetical binary potential-outcome range for testing.'}
    return problem,proof,records,domain,c.prepare(problem,proof,domain)


def test_existing_symbolic_solver_covers_point_outer_bounds_and_clipping(case):
    problem,proof,records,domain,package=case
    assert c.verify(package,problem,proof,domain)
    part=package['models']['peer']
    for r1,r0,delta in product(map(F,('0','1/4','3/4','1')),repeat=3):
        v=lp.evaluate(part['certificate'],part['problem'],dict(r1=str(r1),r0=str(r0),delta=str(delta)))
        assert F(v['lower']) == max(0,r1-delta)-min(1,r0+delta)
        assert F(v['upper']) == min(1,r1+delta)-max(0,r0-delta)
    assert part['public_review_state']=='REVIEW_REQUIRED'
    assert not package['sharp_for_full_network'] and not package['scientific_approval']


def test_negative_and_changed_bounds_are_not_hidden_in_a_success(case):
    problem,proof,records,domain,package=case
    # Same algebra on a non-binary score scale, both effect signs, no new Core.
    score={'lower':'-2','upper':'3','source':'Explicit hypothetical score potential outcome limits [-2,3].'}
    model=c.model(problem,'peer',score); cert=lp.solve(model)
    assert lp.replay(cert,model)
    v=lp.evaluate(cert,model,{'r1':'-1','r0':'2','delta':'0'})
    assert v['lower']==v['upper']=='-3'
    with pytest.raises(ValueError,match='SOURCE_TARGET_OR_CLAIM_CHANGED'):
        c.verify(package,problem,proof,score)


@pytest.mark.parametrize('change',['target','direction','unknown_constraint'])
def test_study_changes_cannot_be_called_the_same_comparison(case,change):
    problem,proof,_,domain,package=case
    raw=problem.model_dump(mode='json')
    if change=='target':raw['study']['targets'][0]['members'].pop()
    elif change=='direction':raw['study']['references']['a']=['b']
    else:raw['study']['additional_constraints']=['individual monotonic response']
    altered=DirectedEventProblem.model_validate(raw)
    with pytest.raises(ValueError):c.verify(package,altered,proof,domain)


@pytest.mark.parametrize('change',['sharp','approval','interpretation','model','certificate'])
def test_rehash_does_not_authorize_wrong_interpretation_or_proof(case,change):
    p,proof,_,domain,package=case; bad=deepcopy(package)
    if change=='sharp':bad['sharp_for_full_network']=True
    elif change=='approval':bad['scientific_approval']=True
    elif change=='interpretation':bad['interpretation']='SHARP_NETWORK_IDENTIFIED_SET'
    elif change=='model':bad['models']['peer']['problem']['target']['u0']='1'
    else:
        from cfm_id_bridge.scientific_binding import sha
        cert=bad['models']['peer']['certificate'];cert['lower'][0]['value'][0]='17'
        cert['certificate_sha256']=sha({k:v for k,v in cert.items() if k!='certificate_sha256'})
    bad['binding']=digest({k:v for k,v in bad.items() if k!='binding'})
    with pytest.raises(ValueError):c.verify(bad,p,proof,domain)


def test_sample_is_not_population_and_unbounded_ht_is_not_clipped(case):
    p,proof,records,domain,package=case
    result=c.evaluate_samples(package,p,proof,records,expected_records_sha256=digest(records),
        expected_domain=domain,deltas=['0','1/10','1'])
    assert float(F(result['rows'][0]['estimates']['peer']['lower']))==result['means']['peer']['ht']
    assert result['rows'][-1]['estimates']['peer']=={'lower':'-1','upper':'1'}
    assert all(result[k] is False for k in ('confidence_interval','population_endpoints_known',
        'sharp_for_full_network','delta_estimated_from_data','scientific_approval'))
    changed=deepcopy(records);changed['a']['outcome']=100
    with pytest.raises(ValueError,match='SOURCE_RECORDS_CHANGED'):
        c.evaluate_samples(package,p,proof,changed,expected_records_sha256=digest(records),expected_domain=domain,deltas=['0'])
    with pytest.raises(ValueError,match='HT_PLUGIN_OUTSIDE_POPULATION_DOMAIN_NO_CLIPPING'):
        c.evaluate_samples(package,p,proof,changed,expected_records_sha256=digest(changed),expected_domain=domain,deltas=['0'])


def test_unknown_or_rejected_premise_is_not_a_partial_certificate(case):
    p,_,_,_,_=case
    for value,status in [('UNRESOLVED','NEEDS_PREMISE_DECLARATION'),('REJECTED','METHOD_PREMISE_REJECTED')]:
        raw=p.model_dump(mode='json');raw['premises']['consistency']['state']=value
        answer=derive(DirectedEventProblem.model_validate(raw))
        assert answer['status']==status and answer['certificate'] is None
