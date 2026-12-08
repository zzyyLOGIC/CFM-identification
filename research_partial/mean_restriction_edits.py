"""Shared exact compilation of *already authorized* mean restrictions.

This adapter knows no business examples, causal routes or scientific decisions.
Callers must establish the original source, adoption and scope before compiling.
Known means are substituted, never relaxed. Solving and certificate verification
remain in the existing finite/symbolic mean engines.
"""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations

from cfm_id.finite_mean_joint_contract import rational


MAX_ROWS = 4096  # composition ceiling; native per-block limits still apply


def tolerance(value, *, maximum=None):
    """One exact, bounded input rule for all editable mean relations."""
    try:
        q = rational(value.strip() if isinstance(value, str) else value)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        raise ValueError('允许偏离请填写非负小数或分数，例如0.05或1/20。') from None
    if maximum is not None and not 0 <= q <= rational(maximum):
        raise ValueError('允许偏离需在0到'+maximum+'之间。')
    if q < 0:
        raise ValueError('允许偏离的数值不能为负。')
    return str(q)


def _coefficients(values):
    if not isinstance(values, dict) or any(not isinstance(k, str) or not k for k in values):
        raise ValueError('均值或参数标识无效。')
    return {k: str(rational(v)) for k, v in values.items()}


def _rhs(value):
    if isinstance(value, str):
        return str(rational(value))
    if not isinstance(value, dict) or set(value) != {'constant', 'coefficients'}:
        raise ValueError('只支持数值或已声明参数的线性表达式。')
    return dict(constant=str(rational(value['constant'])), coefficients=_coefficients(value['coefficients']))


def _shift(value, offset):
    if isinstance(offset, dict):
        base = dict(constant=value, coefficients={}) if isinstance(value, str) else deepcopy(value)
        base['constant'] = str(Fraction(base['constant']) + Fraction(offset['constant']))
        for k, v in offset['coefficients'].items():
            base['coefficients'][k] = str(Fraction(base['coefficients'].get(k, '0')) + Fraction(v))
        return base
    offset = Fraction(offset)
    if isinstance(value, str):
        return str(Fraction(value) + offset)
    return dict(constant=str(Fraction(value['constant']) + offset), coefficients=deepcopy(value['coefficients']))


def _negate(value):
    if isinstance(value, str):
        return str(-Fraction(value))
    return dict(constant=str(-Fraction(value['constant'])),
                coefficients={k: str(-Fraction(v)) for k, v in value['coefficients'].items()})


def difference(left, right, *, relation='EQ'):
    """A same-unit mean relation; identical coordinates cancel exactly."""
    if not all(isinstance(k, str) and k for k in (left, right)) or relation not in ('EQ', 'LE', 'GE'):
        raise ValueError('均值关系无效。')
    return dict(coefficients={} if left == right else {left: '1', right: '-1'}, relation=relation, rhs='0')


def all_pair_equalities(coordinates):
    """All pairs in a source-established class, never just adjacent members."""
    if not isinstance(coordinates, list) or any(not isinstance(k, str) or not k for k in coordinates):
        raise ValueError('均值关系范围无效。')
    if len(set(coordinates)) != len(coordinates):
        raise ValueError('均值关系范围含重复对象。')
    if len(coordinates) * (len(coordinates) - 1) > MAX_ROWS:
        raise ValueError('COMPOSITION_INPUT_LIMIT')
    return [difference(a, b) for a, b in combinations(coordinates, 2)]


def compile_deviation(rows, value, *, known=None, le_only=False, parameter_domains=None):
    """Compile a'x=b / <=b / >=b with absolute RHS slack, not relative slack.

EQ produces both sides. GE can retain its sense (symbolic network adapter) or
be negated to LE (legacy finite adapter). Coefficients are never rescaled:
delta is measured in the original left-hand expression's units.
"""
    domains = {}
    if isinstance(value, dict):
        delta = _rhs(value)
        if not isinstance(parameter_domains, dict) or set(parameter_domains) != set(delta['coefficients']):
            raise ValueError('符号偏差需要明确的参数范围。')
        minimum = Fraction(delta['constant'])
        for k, limits in parameter_domains.items():
            if not isinstance(limits, (list, tuple)) or len(limits) != 2:
                raise ValueError('符号偏差的参数范围无效。')
            lo, hi = map(rational, limits)
            if lo > hi:
                raise ValueError('符号偏差的参数范围无效。')
            domains[k] = [str(lo), str(hi)]
            coefficient = Fraction(delta['coefficients'][k])
            minimum += coefficient * (lo if coefficient >= 0 else hi)
        if minimum < 0:
            raise ValueError('允许偏离在声明的参数范围内不能为负。')
    else:
        if parameter_domains:
            raise ValueError('数值偏差不需要附加参数。')
        delta = tolerance(value)
    if not isinstance(rows, list) or len(rows) > MAX_ROWS or type(le_only) is not bool:
        raise ValueError('均值限制的数量或格式无效。')
    fixed = _coefficients({} if known is None else known)
    original, generated, mapping = [], [], []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'coefficients', 'relation', 'rhs'}:
            raise ValueError('只能转换明确的均值关系，不能附带修改目标或来源。')
        if row['relation'] not in ('EQ', 'LE', 'GE'):
            raise ValueError('只支持均值等式和线性不等式。')
        base = dict(coefficients=_coefficients(row['coefficients']), relation=row['relation'], rhs=_rhs(row['rhs']))
        original.append(base)
        senses = ('LE', 'GE') if base['relation'] == 'EQ' else (base['relation'],)
        if len(generated) + len(senses) > MAX_ROWS:
            raise ValueError('COMPOSITION_INPUT_LIMIT')
        indices = []
        for sense in senses:
            terms = deepcopy(base['coefficients'])
            rhs = _shift(base['rhs'], delta if sense == 'LE' else _negate(delta))
            if le_only and sense == 'GE':
                terms = {k: str(-Fraction(v)) for k, v in terms.items()}
                rhs = _negate(rhs)
                sense = 'LE'
            rhs = _shift(rhs, -sum((Fraction(v) * Fraction(fixed[k]) for k, v in terms.items() if k in fixed), Fraction(0)))
            terms = {k: v for k, v in terms.items() if k not in fixed}
            indices.append(len(generated))
            # Keep even empty/contradictory rows: infeasibility is for the solver.
            generated.append(dict(coefficients=terms, relation=sense, rhs=_rhs(rhs)))
        mapping.append(indices)
    return dict(version='mean-restriction-compilation/1', tolerance=delta, parameter_domains=domains,
                original_rows=original, known_means=fixed, le_only=le_only,
                generated_rows=generated, row_mapping=mapping)


def replay_compilation(rows, value, record, *, known=None, le_only=False, parameter_domains=None):
    """Rebuild from caller-retained premises, not from editable receipt fields."""
    try:
        return compile_deviation(rows, value, known=known, le_only=le_only, parameter_domains=parameter_domains) == record
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError):
        return False
