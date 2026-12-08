"""Conditional numeric outer bounds, reusing the existing exact finite LP.

Values substitute population-mean parameters; they are not new observations,
empirical approvals, or estimates. The probability hull is a relaxation, so a
native LP's sharpness does not imply sharpness for the original causal model.
The symbolic result and its certificate are never modified.
"""
from copy import deepcopy
from fractions import Fraction as F
import re

from cfm_id import finite_mean_joint as native
from cfm_id.dag_backdoor_contract import Unavailable
from cfm_id_llm.compact_study import digest
from . import shared_probability_bounds as shared
from . import constrained_probability_bounds as joint, mean_component_cache

VERSION = 'conditional-numeric-shared-probability/1'
SCOPE = 'OUTER_BOUND_CONDITIONAL_ON_PARAMETER_VALUES'
FLAGS = ('sharp_for_original_model', 'scientific_approval',
         'estimation_handoff_allowed', 'parameter_values_source_verified',
         'unknown_probabilities_imputed')


def describe(projected):
    if not shared.replay(projected):
        raise ValueError('NUMERIC_BASELINE_REPLAY_FAILED')
    env = shared._envelope(projected)
    if not env or env['support']['status'] != 'READY':
        return dict(available=False, parameters=[])
    parameters = deepcopy(shared._data_problem(projected).get('parameters', []))
    return dict(available=bool(parameters), parameters=parameters,
                joint_optimization_available=bool(env.get('joint_mean_constraints')),
                value_basis='CONDITIONAL_PARAMETER_VALUES', bound_scope=SCOPE)


def _values(projected, values):
    view = describe(projected)
    if not view['available']:
        raise ValueError('当前结果没有可代入的共同概率均值公式。')
    params = view['parameters']
    if not isinstance(values, dict) or set(values) != {p['id'] for p in params}:
        raise ValueError('请填写本公式列出的全部总体均值，不增减或替换字段。')
    clean = {}
    for p in params:
        v = values[p['id']]
        if type(v) not in (str, int) or len(str(v)) > 100:
            raise ValueError('均值请填写有限的整数、小数或分数，例如 25 或 1/4。')
        if not re.fullmatch(r'[+-]?(?:\d+/\d+|\d+(?:\.\d*)?|\.\d+)', str(v).strip(), flags=re.ASCII):
            raise ValueError('均值请填写有限的整数、小数或分数。')
        try:
            f = F(v)
        except (ValueError, ZeroDivisionError):
            raise ValueError('均值请填写有限的整数、小数或分数。') from None
        if max(f.numerator.bit_length(), f.denominator.bit_length()) > 128:
            raise ValueError('数值精度超出当前计算范围。')
        if not F(p['lower']) <= f <= F(p['upper']):
            raise ValueError('均值超出原结果定义范围：' + p['description'])
        clean[p['id']] = str(f)
    return clean


def _original(projected, values):
    # A globally incompatible baseline can carry a parameter-free box witness.
    subset = {p['id']: values[p['id']] for p in projected['problem'].get('parameters', [])}
    return shared.evaluate(projected, subset)


def _problem(projected, values):
    env = shared._envelope(projected)
    mapping = (env.get('joint_mean_constraints') or {}).get('mapping')
    if not mapping:
        return None, 'NO_JOINT_MEAN_COORDINATES'
    return joint.search_problem(shared._data_problem(projected), env, mapping, values)


def _result(original, certificate):
    if original['status'] == 'INCOMPATIBLE' or (certificate and certificate['status'] == 'INCOMPATIBLE'):
        return dict(status='INCOMPATIBLE')
    lo, hi = F(original['lower']), F(original['upper'])
    if certificate:
        lo, hi = max(lo, F(certificate['lower'])), min(hi, F(certificate['upper']))
    if lo > hi:
        return dict(status='INCOMPATIBLE')
    return dict(status='POINT' if lo == hi else 'PARTIAL', lower=str(lo), upper=str(hi))


def _receipt(projected, values, original, problem, certificate, reason):
    result = _result(original, certificate)
    tightened = (original['status'] != 'INCOMPATIBLE' and
                 (result['status'] == 'INCOMPATIBLE' or
                  F(result['lower']) > F(original['lower']) or F(result['upper']) < F(original['upper'])))
    row = dict(version=VERSION, projected_sha256=digest(projected), parameter_values=values,
        value_basis='CONDITIONAL_PARAMETER_VALUES', bound_scope=SCOPE,
        original_evaluation=original, result=result, tightened=tightened,
        optimization='COMPUTED' if certificate else 'ORIGINAL_BOUND_RETAINED', reason=reason,
        numeric_problem=problem, numeric_certificate=certificate,
        closure_bound=True, original_analysis_unchanged=True,
        **{name: False for name in FLAGS})
    row['certificate_sha256'] = digest(row)
    return row


def calculate(projected, values):
    values = _values(projected, values)
    original = _original(projected, values)
    problem = certificate = reason = None
    if original['status'] == 'INCOMPATIBLE':
        reason = 'ORIGINAL_CONDITIONS_INCOMPATIBLE'
    else:
        problem, reason = _problem(projected, values)
        if problem is not None:
            try:
                certificate = mean_component_cache.solve_component(native, problem)
            except Unavailable as error:
                if error.state != 'RESOURCE_LIMIT':
                    raise
                reason = 'JOINT_PROBABILITY_SOLVER_LIMIT'
    result = _receipt(projected, values, original, problem, certificate, reason)
    if not replay(projected, result):
        raise ValueError('NUMERIC_PROBABILITY_CERTIFICATE_FAILED')
    return result


def replay(projected, receipt):
    try:
        values = _values(projected, receipt['parameter_values'])
        original = _original(projected, values)
        problem = certificate = reason = None
        if original['status'] == 'INCOMPATIBLE':
            reason = 'ORIGINAL_CONDITIONS_INCOMPATIBLE'
        else:
            problem, reason = _problem(projected, values)
            if problem is not None:
                certificate = receipt['numeric_certificate']
                if certificate is None:
                    # This diagnostic makes no new mathematical claim. Only
                    # the independently replayed original bound is retained.
                    reason = 'JOINT_PROBABILITY_SOLVER_LIMIT'
                elif not mean_component_cache.replay_component(native, certificate, problem):
                    return False
        expected = _receipt(projected, values, original, problem, certificate, reason)
        return expected == receipt
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, Unavailable):
        return False
