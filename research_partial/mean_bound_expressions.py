"""Exact display expressions for independently checked bound certificates.

This does not solve a mean problem. It composes affine endpoints and simplifies
them only by inequalities valid on the entire declared parameter box.
"""
from fractions import Fraction as F


def affine(values):
    return ('affine', tuple(map(F, values)))


def limits(expr, domains):
    op, values = expr
    if op == 'affine':
        lo = hi = values[0]
        for a, (l, u) in zip(values[1:], domains):
            lo += min(a*l, a*u); hi += max(a*l, a*u)
        return lo, hi
    ranges = [limits(x, domains) for x in values]
    fun = min if op == 'min' else max if op == 'max' else sum
    return fun(x[0] for x in ranges), fun(x[1] for x in ranges)


def no_greater(a, b, domains):
    if a == b:
        return True
    if a[0] == b[0] == 'affine':
        return limits(affine(x-y for x, y in zip(a[1], b[1])), domains)[1] <= 0
    if a[0] == 'max':
        return all(no_greater(x, b, domains) for x in a[1])
    if b[0] == 'min':
        return all(no_greater(a, x, domains) for x in b[1])
    if a[0] == 'min' and any(no_greater(x, b, domains) for x in a[1]):
        return True
    if b[0] == 'max' and any(no_greater(a, x, domains) for x in b[1]):
        return True
    return limits(a, domains)[1] <= limits(b, domains)[0]


def combine(op, expressions, domains):
    items = []
    for expr in expressions:
        items.extend(expr[1] if expr[0] == op else [expr])
    if op == 'sum':
        base = [F(0)] * (len(domains)+1)
        others = []
        for expr in items:
            if expr[0] == 'affine':
                base = [a+b for a, b in zip(base, expr[1])]
            else:
                others.append(expr)
        items = ([affine(base)] if any(base) or not others else []) + others
    else:
        survivors = []
        def dominated(a, b):
            return no_greater(a, b, domains) if op == 'max' else no_greater(b, a, domains)
        for expr in items:
            if any(dominated(expr, old) for old in survivors):
                continue
            survivors = [old for old in survivors if not dominated(old, expr)] + [expr]
        items = survivors
    if not items:
        raise ValueError('EMPTY_BOUND_EXPRESSION')
    return items[0] if len(items) == 1 else (op, tuple(items))


def endpoints(certificate, problem):
    """Caller must have replayed the native component certificates first."""
    names = [p['id'] for p in problem.get('parameters', [])]
    domains = [(F(p['lower']), F(p['upper'])) for p in problem.get('parameters', [])]
    offset = problem['target_offset']
    base = affine([offset, *['0']*len(names)] if isinstance(offset, str) else
        [offset['constant'], *[offset['coefficients'].get(n, '0') for n in names]])
    result = []
    for side, op in [('lower', 'max'), ('upper', 'min')]:
        parts = [base]
        for row in certificate['parts']:
            c, p = row['certificate'], row['problem']
            if 'parameters' not in p:
                choices = [affine([c[side], *['0']*len(names)])]
            else:
                choices = []
                for piece in c[side]:
                    mapped = dict(zip(c['parameters'], piece['value'][1:]))
                    choices.append(affine([piece['value'][0], *[mapped.get(n, '0') for n in names]]))
            parts.append(combine(op, choices, domains))
        result.append(combine('sum', parts, domains))
    return result


def render(expr):
    op, values = expr
    if op != 'affine':
        parts = [render(x) for x in values]
        if op == 'sum':
            return '+'.join(r'\left('+x+r'\right)' for x in parts)
        return '\\'+op+r'\left\{'+r',\;'.join(parts)+r'\right\}'
    text = ''
    for j, value in enumerate(values):
        if not value:
            continue
        magnitude = abs(value)
        number = str(magnitude.numerator) if magnitude.denominator == 1 else rf'\frac{{{magnitude.numerator}}}{{{magnitude.denominator}}}'
        text += ('-' if value < 0 else '+' if text else '')
        text += ('' if j and magnitude == 1 else number) + (rf'm_{{{j}}}' if j else '')
    return text or '0'


def evaluate(expr, values):
    op, args = expr
    if op == 'affine':
        return args[0] + sum((a*F(v) for a, v in zip(args[1:], values)), F(0))
    fun = min if op == 'min' else max if op == 'max' else sum
    return fun(evaluate(x, values) for x in args)
