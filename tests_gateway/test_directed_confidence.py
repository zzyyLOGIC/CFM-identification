"""Finite randomization enumeration, not a Monte Carlo coverage assertion."""
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product

import pytest

from research_partial import directed_confidence as ci
from research_partial import directed_mean_comparison as cmp
from research_partial.run_leung_conditional_theorem import declared_problem
from cfm_id.directed_event_solver import derive
from cfm_id.directed_event_binding import digest
from tests_gateway.test_directed_event_handoff import inputs

DOMAIN=dict(lower='0',upper='1',source='All potential results in this synthetic test are binary by definition.')


def setup():
    study,records=inputs()
    study['targets'].append(dict(id='own',kind='OWN_INVITATION',members=list('abcde'),
        weighting='EQUAL_PERSON',first=1,second=0))
    p=declared_problem(study)
    return p,derive(p)['certificate'],records


@pytest.mark.parametrize('pattern',range(6))
def test_exact_fixed_quota_enumeration_with_global_interference(pattern):
    p,cert,_=setup(); targets=p.study['targets']; nodes=p.study['node_order']
    assignments=[set(pair) for pair in product('abc','de')]
    # Each outcome depends on the complete draw (including non-neighbors).
    potential=[{n:Q(((j+1)*(i+2)+pattern+j//2)%5,4) for i,n in enumerate(nodes)}
               for j,_ in enumerate(assignments)]
    observed=[]; true={}
    for j,a in enumerate(assignments):
        records={n:dict(invited=int(n in a),outcome=float(potential[j][n])) for n in nodes}
        observed.append(ci.assess(p,cert,records,DOMAIN,alpha='1/5'))
    # Independently enumerate conditional expectations without HT weights.
    for t in targets:
        def event(n,a):
            return int(n in a) if t['kind']=='OWN_INVITATION' else int(bool(set(p.study['references'][n])&a))
        true[t['id']]={}
        for e in (0,1):
            mu=sum(sum(potential[j][n] for j,a in enumerate(assignments) if event(n,a)==e)
                   /sum(event(n,a)==e for a in assignments) for n in t['members'])/len(t['members'])
            true[t['id']]['r'+str(e)]=mu
    covered=0
    for result in observed:
        covered+=all(Q(v['joint_mean_region'][k][0])<=mu<=Q(v['joint_mean_region'][k][1])
                     for name,v in result['targets'].items() for k,mu in true[name].items())
    assert Q(covered,len(assignments))>=Q(4,5)
    assert all(r['per_tail_alpha']=='1/40' for r in observed)


def test_complement_uses_ht_indicator_mass_and_nonzero_scale_origin():
    p,c,records=setup(); original=deepcopy(records)
    a=ci.assess(p,c,records,DOMAIN)
    shifted={n:dict(r,outcome=5*r['outcome']-2) for n,r in records.items()}
    b=ci.assess(p,c,shifted,dict(DOMAIN,lower='-2',upper='3'))
    for name in a['targets']:
        for k in ('r0','r1'):
            assert list(map(Q,b['targets'][name]['joint_mean_region'][k]))==[
                5*Q(x)-2 for x in a['targets'][name]['joint_mean_region'][k]]
    # For peer, realized event mass is not always 1: complement must be
    # estimated separately instead of using 1 - estimated mean.
    axis=1; t=p.study['targets'][0]; sy=sc=Q(0)
    for n in t['members']:
        e=int(any(records[z]['invited'] for z in p.study['references'][n]))
        if e:
            prob=sum(Q(v) for k,v in c['support_and_composition']['joint_support'][n].items() if k.endswith(':1'))
            sy+=Q(str(records[n]['outcome']))/prob/len(t['members'])
            sc+=(1-Q(str(records[n]['outcome'])))/prob/len(t['members'])
    assert sc != 1-sy
    assert Q(a['targets']['peer']['joint_mean_region']['r1'][1])==1-Q(a['per_tail_alpha'])*sc
    assert records==original


def test_empty_region_is_enlarged_not_swapped_and_invalid_range_rejected():
    r=ci.rectangle({'a':('1000','1000')},'-2','3')
    assert r['empty_region_enlarged'] and r['region']['a']==['-2','3']
    p,c,records=setup();records['a']['outcome']=2
    with pytest.raises(ValueError,match='RECORD_OUTSIDE'):
        ci.assess(p,c,records,DOMAIN)
    for a in ('0','1','-1'):
        with pytest.raises(ValueError): ci.rectangle({'a':('1','0')},'0','1',a)


def test_curve_uses_certificate_and_same_rectangle_for_all_delta():
    p,c,records=setup();package=cmp.prepare(p,c,DOMAIN)
    means,_=cmp.sample_means(p,c,records,digest(records))
    u=ci.assess(p,c,records,DOMAIN)
    for name,part in package['models'].items():
        r=ci.curve(part,means[name],u['targets'][name],DOMAIN)
        assert r['band_covers_all_delta'] and r['band_covers_all_original_targets']
        assert [r['rows'][0][k] for k in ('confidence_lower','confidence_upper')]==u['targets'][name]['mean_difference_interval']
        for a,b in zip(r['rows'],r['rows'][1:]):
            d=(Q(a['delta'])+Q(b['delta']))/2
            # Independent analytic projection of the known outer-bound formula.
            lower,upper=u['targets'][name]['joint_mean_region']['r1'],u['targets'][name]['joint_mean_region']['r0']
            expected_lo=max(0,Q(lower[0])-d)-min(1,Q(upper[1])+d)
            expected_hi=min(1,Q(lower[1])+d)-max(0,Q(upper[0])-d)
            assert (Q(a['confidence_lower'])+Q(b['confidence_lower']))/2==expected_lo
            assert (Q(a['confidence_upper'])+Q(b['confidence_upper']))/2==expected_hi
        bad=deepcopy(part);bad['certificate']['lower'][0]['value'][1]='-1'
        with pytest.raises(ValueError,match='MONOTONICITY'): ci.curve(bad,means[name],u['targets'][name],DOMAIN)
