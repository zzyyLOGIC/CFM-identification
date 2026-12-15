"""Source meanings shared by network extraction, correction and independent review.

The reader records the source's stance. The reviewer separately names what the
source actually covers. Agreement is necessary, never a scientific approval.
"""
from .premise_basis import BasisChecks, MissingCitation as MissingCitation, Rule
from .network_evidence import CONSISTENCY, FINITE_MEANS, PERIOD_CODE, PERIOD_RULE


_COMPLETE = Rule(
    'RESTRICTIONS_EXHAUSTIVE', ('BOUNDS_OR_TABLE_ONLY',),
    'The stated model allows only the supplied information, ranges and restrictions. '
    'A known outcome range or coverage of every observed cell alone does not say this. '
    'An equivalent explicit scope statement can both rule out further information '
    'and allow every unspecified mean to vary freely within its stated range. '
    'Require both parts covering every relevant unknown, preserve any joint limits '
    'and cite the declaration. Silence, lack of knowledge alone and partial coverage '
    'do not establish completeness.')

RULES = {
    PERIOD_CODE: Rule('NO_CROSS_PERIOD_EFFECTS', ('PERIOD_LABEL_ONLY',), PERIOD_RULE,
                      require_source_spans=True),
    'randomization': Rule(
        'DRAW_INDEPENDENT_OF_OUTCOMES', ('DRAW_ONLY', 'OWN_PROSPECTS_ONLY'),
        'The actual full draw is independent of how the covered units would fare under '
        'the possible assignments. Ordinary language about drawing without regard to '
        'how any unit would do suffices. Independent draws between units, their odds, '
        'or a proposed policy alone do not. Independence of each draw from just that '
        'unit’s own prospects leaves the other units and arrangements open.'),
    'consistency': Rule('OUTCOME_UNDER_ACTUAL_PLAN', ('ASSIGNMENT_LOG_ONLY',), CONSISTENCY,
                        check_disputed_adoption=True),
    'fixed_network': Rule(
        'FIXED_BEFORE_AND_DURING', ('LINKS_OR_TIMING_ONLY',),
        'The links were in place before assignment and held fixed throughout. '
        'A complete file, a date, or a fixed roster alone does not establish both.'),
    'finite_means': Rule('MEANS_STATED_FINITE', ('OUTCOME_DOMAIN_ONLY',), FINITE_MEANS),
    'full_vector_exchangeability': Rule(
        'COMPARABLE_FULL_PLANS', ('ASSIGNMENT_LAW_ONLY',),
        'The entire actual assignment is independent of potential outcomes given '
        'the specified background. Known probabilities alone do not establish comparability.'),
    'mean_sufficiency': Rule(
        'SAME_STATE_SAME_MEAN', ('GROUPING_ONLY',),
        'Holding own and peer states fixed suffices for the same unit’s mean across '
        'the covered arrangements. Defining a group or reporting its mean alone does not.'),
    'first_stage_exclusion': Rule(
        'NO_SEPARATE_FIRST_STAGE_EFFECT', ('TWO_STAGE_RULE_ONLY',),
        'At the same final allocation, the initial quota plan has no separate effect '
        'on outcomes. A two-stage drawing procedure alone does not assert this.'),
    'selection_on_potential_outcomes_allowed': Rule(
        'SELECTION_EXPLICITLY_ALLOWED', ('OBSERVATIONAL_OR_NO_COMPARABILITY_ONLY',),
        'The model permits dependence of actual assignments on potential outcomes. '
        'Observational data or declining comparability alone do not state this permission.'),
    'complete_bounded_model': _COMPLETE,
    'finite_mean_model_complete': _COMPLETE,
}

FAMILIES = frozenset(('NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY',
                      'NETWORK_OBSERVATIONAL_POLICY', 'NETWORK_JOINT_MEANS'))
VERSION = 'network-premises/1'
KEY = 'network_premises'
PREMISE_CHECKS = BasisChecks(KEY, VERSION, 'NETWORK_PREMISE', FAMILIES, RULES)
augment = PREMISE_CHECKS.augment


def check(reading, audit, receipt, *, current):
    # The cross-period declaration has no legacy representation.
    if (receipt is None and (reading.get('family') or {}).get('value') in FAMILIES
            and any(c['code'] == PERIOD_CODE for c in reading['conditions'])):
        raise ValueError('PERIOD_SCOPE_AUDIT_REQUIRED')
    return PREMISE_CHECKS.check(reading, audit, receipt, current=current)
