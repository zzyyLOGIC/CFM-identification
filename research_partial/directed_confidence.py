"""Finite-sample Markov/union-bound inference outside the causal Core.

No independence, exposure sufficiency, asymptotics or HAC approximation.
Intervals are conditional on the explicitly supplied full-potential-outcome
range, the retained design probabilities, consistency and the original target.
They can be nearly uninformative. See DIRECTED_CONFIDENCE_ZH.md for the proof.
"""
from fractions import Fraction as Q

from cfm_id import symbolic_mean_joint as lp
from cfm_id.directed_event_contract import fingerprint

VERSION = 'directed-bounded-ht-markov/1'
REFERENCE = 'https://www.stat.berkeley.edu/~stark/SticiGui/Text/clt.htm'


def rectangle(moments, lower, upper, alpha='1/20'):
    """All named arms simultaneously; the family is fixed before observation.

    Moments are pairs of nonnegative HT estimates for normalized Y and 1-Y.
    In particular the complement is NOT 1 minus the HT outcome estimate.
    An empty inverted region is conservatively enlarged to the full domain.
    """
    lo, hi, a = Q(lower), Q(upper), Q(alpha)
    if not lo < hi or not 0 < a < 1 or not moments:
        raise ValueError('INVALID_CONFIDENCE_DOMAIN_OR_LEVEL')
    tail = a / (2 * len(moments))
    region = {}; empty = False
    for name, (y, complement) in moments.items():
        y, complement = Q(y), Q(complement)
        if y < 0 or complement < 0:
            raise ValueError('NONNEGATIVE_HT_MOMENTS_REQUIRED')
        left, right = max(Q(0), tail*y), min(Q(1), 1-tail*complement)
        empty |= left > right
        region[name] = [lo+(hi-lo)*left, lo+(hi-lo)*right]
    if empty:
        region = {name: [lo, hi] for name in moments}
    return dict(region={k:list(map(str,v)) for k,v in region.items()},
                per_tail_alpha=str(tail), empty_region_enlarged=empty)


def assess(problem, certificate, records, domain, *, alpha='1/20'):
    """Called after the public comparison replays and binds the original study."""
    lo, hi = Q(domain['lower']), Q(domain['upper']); width = hi-lo
    if width <= 0:
        raise ValueError('NONEMPTY_OUTCOME_RANGE_REQUIRED')
    support = certificate['support_and_composition']['joint_support']
    moments = {}; targets = {}
    for target in problem.study['targets']:
        axis = 0 if target['kind'] == 'OWN_INVITATION' else 1
        totals = {a:[Q(0),Q(0)] for a in (0,1)}
        for node in target['members']:
            row = records[node]; y = Q(str(row['outcome']))
            if not lo <= y <= hi:
                raise ValueError('RECORD_OUTSIDE_DECLARED_POTENTIAL_OUTCOME_RANGE')
            event = row['invited'] if axis == 0 else int(any(
                records[r]['invited'] for r in problem.study['references'][node]))
            probabilities = {a:sum((Q(p) for cell,p in support[node].items()
                if int(cell.split(':')[axis]) == a),Q(0)) for a in (0,1)}
            if any(p <= 0 for p in probabilities.values()):
                raise ValueError('BOTH_EVENTS_REQUIRE_POSITIVE_SUPPORT')
            weight = 1 / probabilities[event] / len(target['members'])
            totals[event][0] += weight * (y-lo) / width
            totals[event][1] += weight * (hi-y) / width
        for a in (0,1): moments[(target['id'], a)] = totals[a]
    # Tuple keys keep arbitrary target identifiers from colliding.
    rect = rectangle(moments,lo,hi,alpha)
    for target in problem.study['targets']:
        name = target['id']; r1,r0 = (rect['region'][(name,a)] for a in (1,0))
        targets[name] = dict(joint_mean_region=dict(r1=r1,r0=r0),
            mean_difference_interval=[str(Q(r1[0])-Q(r0[1])),str(Q(r1[1])-Q(r0[0]))])
    return dict(version=VERSION, state='CONDITIONAL_ON_DECLARED_RANGE',
        method='NONNEGATIVE_HT_MARKOV_UNION_BOUND', confidence_level=str(1-Q(alpha)),
        confidence_interval=True, targets=targets, per_tail_alpha=rect['per_tail_alpha'],
        empty_region_enlarged=rect['empty_region_enlarged'],
        simultaneous_targets=[t['id'] for t in problem.study['targets']],
        outcome_range=domain, reference=REFERENCE, scientific_approval=False,
        independence_assumed=False, exposure_sufficiency_assumed=False,
        normality_assumed=False, statistical_proof_in_causal_certificate=False,
        guarantee='FINITE_SAMPLE_CONDITIONAL_ON_DECLARED_RANGE_AND_ORIGINAL_DESIGN',
        original_problem_sha256=fingerprint(problem),
        original_certificate_binding=certificate['binding'],
        missingness_or_measurement_bias_resolved=False)


def curve(part, means, uncertainty, domain):
    """Project the same joint confidence rectangle through certified pieces.

    Every face has the required signs. Include all region crossings so linear
    interpolation in the browser equals the certificate, not a fitted curve.
    """
    cert, spec = part['certificate'], part['problem']
    if cert['parameters'] != ['r1','r0','delta']:
        raise ValueError('UNSUPPORTED_CURVE_PARAMETERS')
    if any(Q(cell['value'][1]) < 0 or Q(cell['value'][2]) > 0
           for side in ('lower','upper') for cell in cert[side]):
        raise ValueError('CONFIDENCE_PROJECTION_MONOTONICITY_NOT_VERIFIED')
    width = Q(domain['upper'])-Q(domain['lower'])
    # The ID page requests only the certified sample plug-in curve. Statistical
    # projection is an explicit research option, never an identification step.
    corners = [(means['r1'],means['r0'])]
    if uncertainty is not None:
        r = uncertainty['joint_mean_region']
        corners += [(r['r1'][0],r['r0'][1]), (r['r1'][1],r['r0'][0])]
    knots = {width*Q(i,20) for i in range(21)}
    for m1,m0 in corners:
        for side in ('lower','upper'):
            for cell in cert[side]:
                for row in [v['le_zero'] for v in cell['region']] + [cell['value']]:
                    c,x,y,z = map(Q,row)
                    if z:
                        root = -(c+x*Q(m1)+y*Q(m0))/z
                        if 0 <= root <= width: knots.add(root)
    def at(pair,d):
        v=lp.evaluate(cert,spec,dict(r1=pair[0],r0=pair[1],delta=str(d)))
        if v['status']=='INCOMPATIBLE': raise ValueError('CONFIDENCE_PROJECTION_INCOMPATIBLE')
        return v
    rows=[]
    for d in sorted(knots):
        v = at(corners[0],d)
        row = dict(delta=str(d), lower=v['lower'],upper=v['upper'])
        if uncertainty is not None:
            low, high = (at(pair,d) for pair in corners[1:])
            row.update(confidence_lower=low['lower'],confidence_upper=high['upper'])
        rows.append(row)
    return dict(rows=rows,delta_max=str(width), confidence_band=uncertainty is not None,
        band_covers_all_delta=uncertainty is not None, band_covers_all_original_targets=uncertainty is not None,
        target_unchanged=True, sample_endpoints_are_confidence_intervals=False,
        confidence_set_conditional_on_range=uncertainty is not None, scientific_approval=False,
        statistical_proof_in_causal_certificate=False,
        certificate_sha256=cert['certificate_sha256'])
