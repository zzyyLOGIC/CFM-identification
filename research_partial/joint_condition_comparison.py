"""Local, reviewed condition comparisons; no changes to the mathematical solver.

Conservative declaration inclusion, not a completeness test for logical implication.
Every version needs its own bound review. Samples never become population means.
"""
from fractions import Fraction as Q
from cfm_id import finite_mean_joint
from cfm_id.finite_mean_joint_contract import validate
from cfm_id.dag_backdoor_contract import Unavailable
from cfm_id_bridge.scientific_binding import sha


def _fixed(p):
    return dict(version=p.version, model=p.model, context=p.context,
        outcome_domain=p.outcome_domain, target_description=p.target_description,
        target={k: str(Q(v)) for k, v in p.target.items() if Q(v)},
        target_offset=str(Q(p.target_offset)), information=p.information,
        model_complete=p.model_complete,
        coordinates=sorted((c.id, c.description, None if c.known is None else str(Q(c.known)))
                           for c in p.coordinates))


def _constraints(p):
    # Normalize sign for GE, expand EQ, and ignore only explicitly NOT_ADOPTED rows.
    rows = {}
    for c in p.constraints:
        if c.adoption != 'ADOPTED':
            continue
        for sign in ((1, -1) if c.relation == 'EQ' else (-1,) if c.relation == 'GE' else (1,)):
            a = sorted((k, sign * Q(v)) for k, v in c.coefficients.items() if Q(v))
            b = sign * Q(c.rhs)
            scale = abs(a[0][1]) if a else abs(b) or Q(1)
            key = tuple((k, str(v / scale)) for k, v in a)
            rows[key] = min(rows.get(key, b / scale), b / scale)
    return rows


def _bounds(p):
    return {c.id: (max(Q(c.lower), Q(0)), min(Q(c.upper), Q(1)))
            if p.outcome_domain == 'BINARY' else (Q(c.lower), Q(c.upper)) for c in p.coordinates}


def compare(before, after, *, before_review=None, after_review=None):
    """Compare the same target/information under two separately reviewed declarations."""
    out = dict(version='joint-condition-comparison/1', state='NOT_COMPARED',
               scientific_approval=False, estimation_handoff_allowed=False,
               strict_model_inclusion_claimed=False, backend_called=False)
    try:
        a, b = validate(before), validate(after)
    except Unavailable as e:
        return dict(out, state=e.state, reason_code=e.reason)
    if _fixed(a) != _fixed(b):
        return dict(out, reason_code='TARGET_OR_FIXED_INFORMATION_CHANGED')
    aa, bb = _bounds(a), _bounds(b)
    ca, cb = _constraints(a), _constraints(b)
    stronger = all(k in cb and cb[k] <= v for k,v in ca.items()) and all(aa[k][0] <= bb[k][0] <= bb[k][1] <= aa[k][1] for k in aa)
    weaker = all(k in ca and ca[k] <= v for k,v in cb.items()) and all(bb[k][0] <= aa[k][0] <= aa[k][1] <= bb[k][1] for k in aa)
    relation = ('SAME_DECLARED_RESTRICTIONS' if stronger and weaker else 'STRENGTHENING'
                if stronger else 'WEAKENING' if weaker else 'NON_NESTED_OR_NOT_ESTABLISHED')
    # No reading or scientific approval is inherited from the first version.
    left = finite_mean_joint.submit(a, before_review)
    right = finite_mean_joint.submit(b, after_review)
    declared_a = {c.id:c.model_dump() for c in a.constraints}
    declared_b = {c.id:c.model_dump() for c in b.constraints}
    out.update(before=left, after=right, relation=relation,
        before_problem_sha256=sha(a), after_problem_sha256=sha(b),
        source_text_changed=a.sources != b.sources,
        source_bindings_changed=([c.source_ids for c in a.coordinates], [c.source_ids for c in a.constraints]) !=
                                ([c.source_ids for c in b.coordinates], [c.source_ids for c in b.constraints]),
        changed_constraints=[k for k in sorted(declared_a.keys() | declared_b.keys()) if declared_a.get(k)!=declared_b.get(k)],
        backend_called=left['backend_called'] or right['backend_called'])
    if not (left['independent_replay'] and right['independent_replay']):
        return dict(out, state='REVIEW_OR_SOLVE_INCOMPLETE', reason_code='BOTH_VERSIONS_MUST_PASS')
    if 'INCOMPATIBLE' in (left['state'], right['state']):
        return dict(out, state='CONDITIONS_INCOMPATIBLE', reason_code='EMPTY_MODEL_IS_NOT_AN_EFFECT_INTERVAL')
    l, r = left['certificate'], right['certificate']
    al, au, bl, bu = map(Q, (l['lower'], l['upper'], r['lower'], r['upper']))
    if (stronger and not al <= bl <= bu <= au) or (weaker and not bl <= al <= au <= bu):
        return dict(out, state='CHECK_BLOCKED', reason_code='CERTIFIED_INTERVAL_INCLUSION_FAILED')
    return dict(out, state='COMPARED', reason_code=None,
                before_interval=[l['lower'], l['upper']], after_interval=[r['lower'], r['upper']],
                width_change=str((bu-bl)-(au-al)))
