"""Local research bridge: a discrete policy formula to a sample plug-in estimate.

This does NOT approve a causal graph from data or enter the public/PFN pipeline.
The graph is an explicit conditional working model. Missing scientific adoption
keeps causal release closed even when mathematical replay and estimation work.
"""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math

import numpy as np
import pandas as pd

from cfm_id.dag_id_contract import as_problem
from cfm_id.dag_id_solver import identify
from cfm_id.dag_id_verify import evaluate, replay


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def check_records(records, target):
    """Only complete, unweighted, finite village records are admitted here."""
    if target['unit'] != 'village' or target['weighting'] != 'equal_village':
        raise ValueError('VILLAGE_WEIGHTING_NOT_SUPPORTED')
    if target['population_rows'] != [r['source_row'] for r in records]:
        raise ValueError('POPULATION_CHANGED')
    if len(set(target['population_rows'])) != len(records) or not records:
        raise ValueError('INVALID_SOURCE_ROWS')
    if target['operation'] != 'FIRST_MINUS_SECOND' or target['first'] == target['second']:
        raise ValueError('INVALID_POLICY_CONTRAST')
    if target['information_role'] != 'FINITE_SAMPLE':
        raise ValueError('SAMPLE_IS_NOT_POPULATION_LAW')
    codes = target['policy_codes']
    if not {target['first'], target['second']} <= set(codes):
        raise ValueError('UNKNOWN_POLICY')
    for r in records:
        if r['policy'] not in codes or not math.isfinite(r['outcome']) or r['outcome'] < 0:
            raise ValueError('INVALID_RECORD')
        if int(r['outcome']) != r['outcome']:
            raise ValueError('THIS_BRIDGE_REQUIRES_COUNTS')
    counts = Counter(r['policy'] for r in records)
    if any(counts[c] < 2 for c in codes):
        raise ValueError('POLICY_SAMPLE_MISSING_OR_TOO_SMALL')
    # No estimated propensity, sample deletion, or normalisation of unequal
    # probabilities. This pilot supports the published fixed arm counts only.
    if set(target['assignment_marginals']) != {str(c) for c in codes}:
        raise ValueError('ASSIGNMENT_COVERAGE_MISSING')
    for c in codes:
        if Fraction(target['assignment_marginals'][str(c)]) != Fraction(counts[c], len(records)):
            raise ValueError('ASSIGNMENT_COUNTS_MISMATCH')


def prepare(records, target, source_manifest, condition_register):
    check_records(records, target)
    # An explicit proposed graph, not a graph learned or certified from rows.
    problem = as_problem(['A', 'Y'], [['A', 'Y']], [], 'A', ['Y'],
                         'Conditional village-policy model; target=' + digest(target))
    certificate = identify(problem)
    checked = replay(certificate, problem)
    if not checked['passed']:
        raise ValueError('MATHEMATICAL_REPLAY_FAILED')
    package = dict(version='village-policy-research-1', target=deepcopy(target),
                   source_manifest=deepcopy(source_manifest), records_sha256=digest(records),
                   conditions=deepcopy(condition_register), problem=problem.model_dump(),
                   certificate=certificate, mathematical_replay=checked,
                   scientific_approval=False, production_admission=False,
                   role='CONDITIONAL_MODEL_PROBE_NOT_SCIENTIFIC_APPROVAL')
    package['binding'] = digest(package)
    return package


def verify_package(package, records):
    if digest({k: v for k, v in package.items() if k != 'binding'}) != package['binding']:
        raise ValueError('PACKAGE_CHANGED')
    if digest(records) != package['records_sha256']:
        raise ValueError('DATA_CHANGED')
    check_records(records, package['target'])
    expected = as_problem(['A', 'Y'], [['A', 'Y']], [], 'A', ['Y'],
                          'Conditional village-policy model; target=' + digest(package['target']))
    if expected.model_dump() != package['problem']:
        raise ValueError('TARGET_MODEL_BINDING_CHANGED')
    if not replay(package['certificate'], expected)['passed']:
        raise ValueError('CERTIFICATE_REPLAY_FAILED')


def reference_estimate(package, records):
    """Run the unchanged library's expression interpreter on an empirical law.

    The certificate uses an unknown population distribution symbolically. Its
    empirical plug-in is an estimate, never an exact population fact or a new
    certified causal conclusion. This isolated computation cannot release it.
    """
    verify_package(package, records)
    target = package['target']
    joint = Counter(tuple(sorted((('A', r['policy']), ('Y', int(r['outcome'])))))
                    for r in records)
    joint = {k: n / len(records) for k, n in joint.items()}
    means, counts, variances = {}, {}, {}
    for policy in (target['first'], target['second']):
        variables, table = evaluate(package['certificate']['functional'], ['A', 'Y'],
                                    joint, env={'A': policy})
        if set(variables) != {'Y'} or not math.isclose(sum(table.values()), 1.0, abs_tol=1e-12):
            raise ValueError('INVALID_DISTRIBUTION_RESULT')
        means[policy] = sum(dict(key)['Y'] * mass for key, mass in table.items())
        observed = np.array([r['outcome'] for r in records if r['policy'] == policy], dtype=float)
        counts[policy] = len(observed)
        variances[policy] = float(observed.var(ddof=1))
        if not math.isclose(means[policy], float(observed.mean()), abs_tol=1e-12):
            raise ValueError('FORMULA_SAMPLE_ALIGNMENT_FAILED')
    first, second = target['first'], target['second']
    value = means[first] - means[second]
    # Independently compare the known-design HT point estimate. Equality is
    # valid here because the observed arm sizes equal their fixed design sizes.
    ht = sum(r['outcome'] * (1 / float(Fraction(target['assignment_marginals'][str(first)]))
             if r['policy'] == first else -1 / float(Fraction(target['assignment_marginals'][str(second)]))
             if r['policy'] == second else 0) for r in records) / len(records)
    if not math.isclose(value, ht, abs_tol=1e-12):
        raise ValueError('KNOWN_DESIGN_ESTIMATOR_MISMATCH')
    se = math.sqrt(sum(variances[c] / counts[c] for c in (first, second)))
    # Reuse the retained general estimator, separately from the PFN backend.
    # Scientific release remains closed; this only checks numerical handoff.
    from cfm_id.dag_id_contract import DagIdProblem
    from .native_mean_program import execute
    request, numerical = execute(DagIdProblem.model_validate(package['problem']), package['certificate'],
        first=first, second=second,
        data=pd.DataFrame({'A':[r['policy'] for r in records], 'Y':[r['outcome'] for r in records]}),
        provenance=dict(binding=package['binding'], source='Gossip replication archive',
                        scientific_approval=False, data_role='finite village records'))
    if not math.isclose(numerical.estimate, value, abs_tol=1e-12) or not math.isclose(numerical.standard_error, se, abs_tol=1e-12):
        raise ValueError('EXISTING_ESTIMATOR_ALIGNMENT_FAILED')
    return dict(role='SAMPLE_PLUG_IN_REFERENCE_ONLY', target_sha256=digest(target),
                package_binding=package['binding'], estimator='EMPIRICAL_LAW_IN_NATIVE_ID_FORMULA',
                existing_estimator='pfn_pipeline._internal.estimation.functional.ProgramExecutorEstimator',
                existing_estimator_executed=True, existing_estimation_request=request.model_dump(mode='json'),
                native_expression_evaluated=True, mathematical_replay_passed=True,
                records=len(records), arm_counts=counts, arm_means=means, difference=value,
                known_design_ht=ht, neyman_se_under_no_between_village_interference=se,
                approximate_95_interval_under_same_conditions=[value-1.96*se, value+1.96*se],
                interval_is_identification_bound=False, pfn_executed=False,
                scientific_approval=False, causal_release_allowed=False)


def release_status(package):
    """This research probe has no authority to fabricate researcher approval."""
    missing = [c['id'] for c in package['conditions'] if c['source_status'] == 'NOT_ESTABLISHED']
    return dict(state='NEEDS_SCIENTIFIC_REVIEW', missing_source_conditions=missing,
                needs_explicit_research_adoption=True, causal_estimate=None,
                estimator_handoff_to_public_pipeline=False, pfn_executed=False)
