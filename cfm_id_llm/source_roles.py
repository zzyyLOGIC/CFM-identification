"""Ownership of source statements shared by first reading, audit and bounded repairs.

Only the owner of an *empty* optional slot can receive a misplaced statement.
These declarations do not authorize a scientific decision or change the solver.
"""
from .network_evidence import CONSISTENCY, PERIOD_CODE, PERIOD_RULE


GRAPH_OPTIONAL = {
    'consistency': CONSISTENCY + (
        ' Check the meaning of the recorded endpoint. A statement that it is the '
        'result corresponding to the treatments actually received can define this '
        'link without repeating each treatment name. A statement about which '
        'treatments were logged, with no link to the endpoint, cannot.'),
    'no_between_unit_interference': (
        'Only an explicit statement about one unit not affecting another. A graph '
        'over variables, an independent error model or a table alone is insufficient.'),
}
POLICY_OPTIONAL = {PERIOD_CODE: PERIOD_RULE}
MEAN_INDEX_RULE = (
    'Compare the unit, full assignment, period, outcome and context of each mean. '
    'When the source reuses the very same response for the identical coordinate '
    'in both policy averages, that is one quantity, not an extra equality. '
    'A range on individual unknown means alone is also not a relation between means. '
    'A note about that alignment may be STUDY_CONTEXT if the target already preserves it. '
    'Never merge different assignments, settings, units, time periods or treatment versions. '
    'Always keep restrictions across distinct coordinates, including equalities, orders '
    'and inequalities. If identity is ambiguous, do not assume it.')
POLICY_SCOPE = MEAN_INDEX_RULE + (
    ' For policies changing only assignment, describe what each sets, the intended '
    'responses and any alignment explicitly stated in target.description with citations. '
    'Holding the same population, measurement procedure or setting fixed only defines the '
    'comparison when it specifies what is being compared. Preserve any claim about '
    'invariant responses, exclusion of an effect, or restrictions across assignments '
    'as a scientific premise. A statement excluding carryover has its own time scope. '
    'Retain additional restrictions in their own fields or remaining.')


def optional_rules(slots):
    return ('Optional named premises. Use conditions for each explicit declaration, '
            'including a refusal or uncertainty, with original scope and citations. '
            'Do not duplicate in material_notes or remaining. Omit absent optional slots. '
            + ' '.join(f'{code}: {rule}' for code, rule in slots.items()))
