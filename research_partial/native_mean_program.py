"""Reuse the retained mean-program estimator after native mathematical replay.

This local bridge accepts only the unadjusted conditional distribution actually
proved by the native two-variable graph method. It does not approve scientific
conditions, admit a public pipeline request, or turn an arbitrary DAG into ATE.
"""
import math

import numpy as np
import pandas as pd

from cfm_id.dag_id_verify import replay
from pfn_pipeline._internal.identification.schemas import (
    ConditionalMean, DifferenceFunctional, PointEstimationRequest,
    IdentificationStatus, VerificationStatus,
)


def _unwrap(expr):
    if expr.get('operation') == 'SUM' and expr.get('over') == []:
        return _unwrap(expr['operand'])
    if expr.get('operation') == 'PRODUCT' and len(expr.get('operands', [])) == 1:
        return _unwrap(expr['operands'][0])
    return expr


def execute(problem, certificate, *, first, second, data, provenance):
    """Return the existing typed request and estimator output; no new estimator."""
    if not replay(certificate, problem)['passed']:
        raise ValueError('NATIVE_CERTIFICATE_REPLAY_FAILED')
    if len(problem.outcome) != 1 or first == second:
        raise ValueError('SINGLE_MEAN_CONTRAST_REQUIRED')
    a, y = problem.treatment, problem.outcome[0]
    expected = dict(operation='CONDITIONAL', outcome=[y], given=[a], of={'operation':'OBSERVED_JOINT'})
    if set(problem.nodes) != {a, y} or _unwrap(certificate['functional']) != expected:
        raise ValueError('CERTIFICATE_IS_NOT_UNADJUSTED_MEAN_PROGRAM')
    values = data[[a, y]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('INCOMPLETE_ESTIMATION_DATA')
    if any(int((data[a] == arm).sum()) < 2 for arm in (first, second)):
        raise ValueError('INSUFFICIENT_ARM_RECORDS')
    program = DifferenceFunctional(
        left=ConditionalMean(outcome=y, treatment=a, treatment_value=first),
        right=ConditionalMean(outcome=y, treatment=a, treatment_value=second))
    request = PointEstimationRequest(
        estimand='ATE', identification_status=IdentificationStatus.POINT,
        treatment=a, outcome=y, program=program,
        required_population_objects=program.required_population_objects(),
        validity_domain=dict(role='CONDITIONAL_LITERATURE_REPLICATION', **provenance),
        assumptions=['Source protocol and the declared causal model; not inferred from the data'],
        guarantee='Mathematical identification conditional on the supplied model; sample estimate is not an exact population fact',
        identification_backend='dag_id_solver + independent replay',
        verification_status=VerificationStatus.VERIFIED)
    try:
        from pfn_pipeline._internal.estimation.functional import ProgramExecutorEstimator
    except ModuleNotFoundError as exc:
        raise ValueError('EXTERNAL_ESTIMATOR_REQUIRED') from exc
    estimated = ProgramExecutorEstimator().estimate(request, data)
    if not math.isfinite(estimated.estimate):
        raise ValueError('NONFINITE_ESTIMATE')
    return request, estimated
