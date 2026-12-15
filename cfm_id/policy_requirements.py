"""Choose the study inputs a policy calculation actually consumes.

The method owns its mathematical dependencies. The independently reviewed
source roles determine whether a roster-only calculation represents the
requested question. These checks are independent of the draft model answer.
"""
from dataclasses import dataclass

from cfm_id_llm import whole_assignment_audit
from . import network_mean_outer_entry as outer, whole_assignment


@dataclass(frozen=True)
class Requirements:
    randomized_whole: bool
    observational_bounds: bool
    uses_links: bool
    codes: tuple[str, ...]
    needs_role_review: bool


def _observed_plan_inputs(s, entry):
    audit = entry['audit']
    if not whole_assignment_audit.requested(s):
        return False
    info = s['information']['value']
    scopes = audit.get('information_scopes') or []
    target = s['target']['value']
    # A conditional mean indexed by an exposure, a selected population, or
    # a policy responding to circumstances has a different proof obligation.
    if (not outer.bind_observed(entry, s) or (s.get('averaging') or {}).get('value')
            or target.get('responsive_shares') or not audit.get('network_premises')
            or (audit.get('design_scope') or {}).get('basis') != 'NONRANDOM_ALLOCATION'
            or info['availability'] != 'SYMBOLIC_POPULATION_OPERATOR'
            or info['same_scope'] is not True or info['complete'] is not True
            or not info['assignment_masses'] or info.get('signature_cells')
            or len(scopes)!=1 or scopes[0]['field']!='information'
            or scopes[0]['nature']!='POPULATION' or scopes[0]['statistic']!='MEANS'
            or scopes[0]['treatments']!='FULL_ASSIGNMENT' or not scopes[0].get('evidence')
            or any(c['code']=='mean_sufficiency' and c['status'] in ('ADOPTED','CONTRADICTED')
                   for c in s['conditions'])):
        return False
    for prefix in ('','reference_'):
        plans = target.get(prefix+'components') or []
        choice = (target.get(prefix+'draw_rule') or {}).get('value')
        if (choice != ('PRESPECIFIED_RANDOM' if len(plans)>1 else None)
                or any(z.get('probability_bounds') is not None for z in plans)):
            return False
    return True


def point_codes(s, *, uses_links=True):
    """Same order for preflight, review, and every native component of a contrast."""
    experiment = s['family']['value']=='NETWORK_FINITE_POLICY'
    codes = ['consistency']
    if uses_links:
        codes.append('fixed_network')
    codes.extend(['finite_means', 'randomization' if experiment else 'full_vector_exchangeability'])
    if experiment and ((s.get('design') or {}).get('value') or {}).get('kind')=='two_stage_quota_mixture_binary_v2_7':
        codes.append('first_stage_exclusion')
    return tuple(codes)


def _selection_required(s, entry):
    """Honor declarations. An empty optional slot is not a restriction.

    Only the existing binary outer bound works with no selection premise.
    The same missing permission must not become required just because a
    reader serialized UNKNOWN instead of omitting the field.
    """
    code = 'selection_on_potential_outcomes_allowed'
    if s['study']['value']['outcome_kind'] != 'binary':
        return True
    rows = [(i, c) for i, c in enumerate(s['conditions']) if c['code'] == code]
    if not rows:
        return False
    i, row = rows[0]
    key = f'conditions.{i}'
    audit = entry['audit']
    return not (len(rows) == 1 and outer.selected(entry, s)
                and row['status'] == 'UNKNOWN' and not row.get('evidence')
                and (audit.get('network_premises') or {}).get(key) == 'OBSERVATIONAL_OR_NO_COMPARABILITY_ONLY'
                and [f['verdict'] for f in audit['findings'] if f['field'] == key] == ['MATCH'])


def resolve(case, entry):
    s = entry['reading']
    cs = {c['code']: c['status'] for c in s['conditions']}
    whole = whole_assignment.candidate(case, s, entry['audit'])
    bounds = (s['family']['value']=='NETWORK_OBSERVATIONAL_POLICY'
              and s['study']['value']['outcome_kind'] in ('binary','continuous','count')
              and cs.get('full_vector_exchangeability')=='NOT_ADOPTED')
    # Missing proof of the method's scope is a source-review gap. Asking the
    # user to assume fixed links would not answer that question.
    candidate = bounds and _observed_plan_inputs(s, entry)
    verified = candidate and whole_assignment_audit.matches(
        case, s, entry['audit'], family='NETWORK_OBSERVATIONAL_POLICY')
    review = candidate and not verified and not entry['audit'].get(whole_assignment_audit.KEY)
    links = not (whole or verified)
    if not bounds:
        return Requirements(whole, False, links, point_codes(s, uses_links=links), False)
    codes = ['consistency']
    if links:
        codes.append('fixed_network')
    codes.append('finite_means')
    if not outer.selected(entry, s):
        codes.append(outer.POLICY_CODE)
    if _selection_required(s, entry):
        codes.append('selection_on_potential_outcomes_allowed')
    return Requirements(whole, bounds, links, tuple(codes), review)
