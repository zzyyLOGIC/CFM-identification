"""Leung (2021, arXiv v4) equation (12), as a numerical reference only.

This is NOT an inference theorem, an assumption decision, or a confidence
interval. In particular, fixed-quota assignments in the current contract are
not the independent-unit assignment sequence in the paper's formal setup.
Directed exposure and exact marginal probabilities remain unchanged. Only
the distance kernel uses the undirected projection of the full source graph,
as explicitly done in the paper's section 5.1. No PSD repair is substituted.
"""
from fractions import Fraction
import math

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

VERSION = 'network-hac-numerical-reference/1'
REFERENCE = 'https://arxiv.org/pdf/1911.07085v4'
MAX_NODES = 5000


def bandwidth_values(values):
    if (not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 9
            or any(type(x) is not int or not 0 <= x <= 8 for x in values)
            or len(set(values)) != len(values)):
        raise ValueError('BANDWIDTHS_REQUIRE_DISTINCT_INTEGERS_0_TO_8')
    return sorted(values)


def kernel_reference(node_order, references, members, contributions, bandwidths):
    """Two arm-HT contributions; center within target, paths on full graph.

    Chunking bounds distance-array memory. No subgraph induced by members:
    non-target units may lie on relevant paths. Returns no per-person data.
    """
    bands = bandwidth_values(bandwidths)
    nodes = list(node_order)
    if not 1 <= len(nodes) <= MAX_NODES or len(set(nodes)) != len(nodes):
        raise ValueError('NETWORK_HAC_NODE_LIMIT_OR_DUPLICATE')
    index = {n: i for i, n in enumerate(nodes)}
    if set(references) != set(nodes) or any(n not in index for refs in references.values() for n in refs):
        raise ValueError('NETWORK_HAC_REFERENCE_SCOPE_CHANGED')
    if not members or len(set(members)) != len(members) or not set(members) <= set(nodes):
        raise ValueError('NETWORK_HAC_TARGET_SCOPE_CHANGED')
    z = np.asarray(contributions, dtype=float)
    if z.shape != (len(members), 2) or not np.isfinite(z).all():
        raise ValueError('NETWORK_HAC_INVALID_CONTRIBUTIONS')
    pairs = {(index[a], index[b]) for a, refs in references.items() for b in refs if a != b}
    pairs |= {(b, a) for a, b in list(pairs)}
    rows, cols = zip(*pairs) if pairs else ([], [])
    graph = csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(nodes), len(nodes)))
    selected = np.array([index[m] for m in members])
    centered = z - z.mean(axis=0)
    matrices = {b: np.zeros((2, 2)) for b in bands}
    counts = {b: 0 for b in bands}
    for start in range(0, len(selected), 64):
        distances = dijkstra(graph, directed=False, unweighted=True,
                             indices=selected[start:start+64], limit=max(bands))[:, selected]
        for b in bands:
            weights = distances <= b
            matrices[b] += centered[start:start+64].T @ (weights @ centered)
            counts[b] += int(weights.sum())
    output = []
    contrast = np.array([1., -1.])
    for b in bands:
        covariance = matrices[b] / len(members)**2
        covariance = (covariance + covariance.T) / 2
        variance = float(contrast @ covariance @ contrast)
        if not np.isfinite(covariance).all() or not math.isfinite(variance):
            raise ValueError('NETWORK_HAC_NONFINITE_RESULT')
        output.append(dict(bandwidth=b, covariance_of_arm_means=covariance.tolist(),
            contrast_variance=variance, standard_error=math.sqrt(variance) if variance > 0 else None,
            state='COMPUTED_REFERENCE' if variance > 0 else 'NONPOSITIVE_VARIANCE',
            covariance_psd=bool(np.linalg.eigvalsh(covariance).min() >= -1e-12),
            kernel_ordered_pair_count=counts[b], psd_repair_applied=False,
            zero_distance_comparison_only=(b == 0)))
    return dict(population=len(members), means=z.mean(axis=0).tolist(),
                estimate=float(np.mean(z[:, 0]-z[:, 1])), rows=output)


def assess(certificate, specification, records, estimates, bandwidths=(0, 1, 2, 3)):
    """Called only after the public API has rechecked review, records and HT.

    The certificate support is reused, never reconstructed from observed event
    frequencies. Every numerical contrast must agree with the retained HT.
    """
    from cfm_id.directed_event_binding import digest
    bands = bandwidth_values(bandwidths)
    study = specification['study']
    base = dict(version=VERSION, role='NUMERICAL_REFERENCE_ONLY', confidence_interval=False,
        confidence_band=False, coverage_verified=False, statistical_assumptions_adopted=False,
        statistical_proof_in_causal_certificate=False, reference=REFERENCE,
        reference_location='Equation (12), section 5.1; Table I uses bandwidths 0,1,2,3',
        source_binding=dict(study_sha256=digest(study), records_sha256=digest(records),
                            certificate_sha256=certificate['binding']),
        graph_role='UNDIRECTED_FULL_SOURCE_PATHS_ONLY', exposure_direction_unchanged=True,
        between_components_independence_assumed=False, bandwidths=bands,
        inference_gaps=['FIXED_QUOTA_VS_INDEPENDENT_UNIT_ASSIGNMENT_SETUP',
            'ANI_AND_NETWORK_GROWTH_NOT_ADOPTED_OR_VERIFIED',
            'FINITE_POPULATION_BIAS_NOT_AUTOMATICALLY_NONNEGATIVE',
            'DISCONNECTED_GRAPH_DOES_NOT_PROVE_ABSENCE_OF_CROSS_COMPONENT_DEPENDENCE'],
        explanation='这是网络距离加权的标准误复算，尚未确认统计覆盖条件；不提供置信区间或显著性判断。')
    if len(study['node_order']) > MAX_NODES:
        return dict(base, state='UNSUPPORTED_SIZE', targets={},
                    reason=f'当前参考计算最多支持 {MAX_NODES} 个对象；原识别和估计保留。')
    support = certificate['support_and_composition']['joint_support']
    targets = {}
    for target in study['targets']:
        component = 0 if target['kind'] == 'OWN_INVITATION' else 1
        contributions = []
        for node in target['members']:
            event = records[node]['invited'] if component == 0 else int(
                any(records[j]['invited'] for j in study['references'][node]))
            p1 = float(sum((Fraction(p) for k, p in support[node].items()
                            if int(k.split(':')[component]) == 1), Fraction(0)))
            if not 0 < p1 < 1:
                raise ValueError('NETWORK_HAC_EVENT_SUPPORT_CHANGED')
            y = records[node]['outcome']
            contributions.append([y / p1 if event else 0., y / (1-p1) if not event else 0.])
        result = kernel_reference(study['node_order'], study['references'], target['members'],
                                  contributions, bands)
        if not math.isclose(result['estimate'], estimates[target['id']]['ht'], abs_tol=1e-12, rel_tol=1e-12):
            raise ValueError('NETWORK_HAC_TARGET_HT_MISMATCH')
        targets[target['id']] = result
    return dict(base, state='COMPUTED_REFERENCE', targets=targets)
