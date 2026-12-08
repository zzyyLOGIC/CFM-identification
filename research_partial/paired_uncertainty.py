"""Bounded independent-pair inference, separate from causal certificates.

Hoeffding (1963), Theorem 2. Pairs need not be identically distributed and
the two network outcomes inside a pair may be dependent. No normality,
person-level binomial variance, or network-label permutation is assumed.
The target is the equally weighted expectation of these original trials.
"""
from fractions import Fraction as Q
import math
from statistics import stdev

VERSION = 'independent-bounded-pairs/1'
REFERENCE = 'https://doi.org/10.1080/01621459.1963.10500830'


def eligible(specification):
    s = specification.get('sampling') or {}
    p = s.get('independent_pairs') or {}
    return (p.get('state') == 'ASSUMED_FOR_THEOREM' and p.get('scope') == 'FULL_STUDY'
            and s.get('recording_error_bound') is not None)


def _upward_sqrt_log_radius(n, tails, alpha, width):
    # Decimal endpoints are widened before rational certificate evaluation.
    return Q(math.ceil(width * math.sqrt(math.log(tails / alpha) / (2*n)) * 10**12) + 1, 10**12)


def assess(material, specification, *, adopted, alpha=0.05):
    if not isinstance(alpha, (int, float)) or isinstance(alpha, bool) or not 0 < alpha < 1:
        raise ValueError('INVALID_CONFIDENCE_LEVEL')
    rows = material['records']; n = len(rows)
    if n < 2 or len({r['pair'] for r in rows}) != n:
        raise ValueError('INVALID_INDEPENDENT_PAIR_UNITS')
    pairs = [dict(pair=r['pair'], difference=str(Q(r['first'])-Q(r['second']))) for r in rows]
    means = {k: sum(Q(r[k]) for r in rows)/n for k in ('first', 'second')}
    d = means['first']-means['second']
    leave = [(n*d-Q(r['difference']))/(n-1) for r in pairs]
    result = dict(version=VERSION, pairs=n, independent_units=n, pair_differences=pairs,
        descriptive_sd=stdev(float(Q(r['difference'])) for r in pairs),
        leave_one_pair_out=[str(min(leave)), str(max(leave))],
        pair_diagnostics_descriptive_only=True, estimate_exact=str(d), confidence_interval=False,
        reference=REFERENCE, source_binding=material['binding'],
        coverage_target='EQUAL_MEAN_OF_ORIGINAL_TRIAL_EXPECTATIONS',
        normality_assumed=False, identical_distribution_assumed=False,
        within_pair_independence_assumed=False, statistical_proof_in_causal_certificate=False)
    if not adopted or not eligible(specification):
        return dict(result, state='NOT_AVAILABLE', reason='未采用覆盖全部配对的试验独立性，或未说明记录精度；保留识别和描述统计，不给抽样区间。')
    error = Q(specification['sampling']['recording_error_bound'])
    if not 0 <= error <= 1 or any(not 0 <= Q(r[k]) <= 1 for r in rows for k in means):
        raise ValueError('BOUNDED_PROPORTION_DOMAIN_CHANGED')
    # D_j in [-1,1]; each recorded difference has error at most 2*error.
    radius = _upward_sqrt_log_radius(n, 2, alpha, 2) + 2*error
    interval = [str(max(Q(-1), d-radius)), str(min(Q(1), d+radius))]
    # Two marginal sample means, each in [0,1], four tails total. This one
    # joint region supports simultaneous projection for every delta, with no
    # independence required between outcomes in the same pair.
    margin = _upward_sqrt_log_radius(n, 4, alpha, 1) + error
    region = {k: [str(max(Q(0), v-margin)), str(min(Q(1), v+margin))] for k,v in means.items()}
    return dict(result, state='AVAILABLE', confidence_interval=True,
        confidence_level=1-alpha, method='HOEFFDING_INDEPENDENT_BOUNDED_PAIRS',
        mean_difference_interval=interval, joint_mean_region=region,
        recording_error_bound=str(error), radius=str(radius), joint_mean_radius=str(margin),
        inference_evidence=specification['sampling'],
        guarantee='FINITE_SAMPLE_AT_LEAST_NOMINAL_COVERAGE_UNDER_ADOPTED_INDEPENDENCE_AND_PRECISION',
        joint_with_separate_point_interval=False,
        explanation='只要求各组配对实验相互独立，保留组内相关；不同试验可以有不同分布。区间较保守，不代表原论文的显著性检验。')


def curve_knots(certificate, m1, m0):
    """Exact piece boundaries, and zero crossings; no fitted curve or answer."""
    if certificate['parameters'] != ['m1', 'm0', 'delta']:
        raise ValueError('UNSUPPORTED_CURVE_PARAMETERS')
    a, b = Q(m1), Q(m0)
    knots = {Q(0), Q(1)}
    for side in ('lower', 'upper'):
        for cell in certificate[side]:
            for row in [r['le_zero'] for r in cell['region']] + [cell['value']]:
                c,x,y,z = map(Q,row)
                if z:
                    root = -(c+x*a+y*b)/z
                    if 0 <= root <= 1: knots.add(root)
    return knots


def curve(package, target, material, uncertainty):
    """Evaluate retained independently verified symbolic pieces, not a new LP.

    Monotonicity in m1/m0 is checked on every affine face before projecting
    the simultaneous mean confidence rectangle. Bands contain the entire
    identified interval for all delta together, not just one causal value.
    """
    from . import network_mean_sensitivity as sensitivity
    cert = package['certificate']; rows = material['records']
    means = {k: sum(Q(r[k]) for r in rows)/len(rows) for k in ('first','second')}
    knots = curve_knots(cert, means['first'], means['second'])
    confidence = uncertainty.get('state') == 'AVAILABLE'
    if confidence:
        if any(Q(cell['value'][1]) < 0 or Q(cell['value'][2]) > 0
               for side in ('lower','upper') for cell in cert[side]):
            raise ValueError('CONFIDENCE_PROJECTION_MONOTONICITY_NOT_VERIFIED')
        r = uncertainty['joint_mean_region']
        corners = [(r['first'][0],r['second'][1]), (r['first'][1],r['second'][0])]
        for a,b in corners: knots |= curve_knots(cert,a,b)
    def evaluate(a,b,delta):
        return sensitivity.evaluate_sample(package,target=target,m1=str(a),m0=str(b),delta=str(delta),source_binding=material['binding'])
    values=[]
    for delta in sorted(knots | {Q(i,20) for i in range(21)}):
        v=evaluate(means['first'],means['second'],delta)
        row=dict(delta=str(delta),lower=v['lower'],upper=v['upper'])
        if confidence:
            lo=evaluate(*corners[0],delta); hi=evaluate(*corners[1],delta)
            row.update(confidence_lower=lo['lower'],confidence_upper=hi['upper'])
        values.append(row)
    # All zero crossings and piece boundaries are present; this is exact for
    # the sample plug-in curve, not a population robustness guarantee.
    first=values[0]; direction='POSITIVE' if Q(first['lower'])>0 else 'NEGATIVE' if Q(first['upper'])<0 else 'NONE'
    loss=next((v['delta'] for v in values if (direction=='POSITIVE' and Q(v['lower'])<=0) or (direction=='NEGATIVE' and Q(v['upper'])>=0)),None)
    return dict(version='paired-mean-comparison-curve/1',rows=values,
        confidence_band=confidence, confidence_level=uncertainty.get('confidence_level') if confidence else None,
        band_kind='SIMULTANEOUS_OUTER_CONFIDENCE_REGION_FOR_IDENTIFIED_SETS' if confidence else None,
        band_covers_all_delta=True if confidence else False,
        sample_sign=direction,sample_zero_threshold=loss,threshold_is_estimated=True,
        sample_endpoints_are_confidence_intervals=False,
        target_unchanged=True,source_binding=material['binding'],
        certificate_sha256=cert['certificate_sha256'],
        statistical_proof_in_causal_certificate=False,
        explanation='实线是样本代入的识别界限。阴影另计抽样误差，在采用的独立性和精度下同时覆盖各个δ的总体识别区间；不证明这些条件在现实中成立。')
