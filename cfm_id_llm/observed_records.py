"""Measurement scope, independent of population numbers and causal approval."""
from pydantic import Field
from .population_ate_reading import Strict


ACTION_MEANING = (
    'Keep the action, timing and each stated recording code with its original meaning. '
    'Distinguish assignment, offer and actual use. Never infer code meanings from '
    'column order, odds or which arm comes first. A code definition does not establish '
    'that the corresponding record is available. Check the original sources for omissions '
    'and reversals even if treatment_matches_definition is true. At review time the '
    'action and any stated value labels are displayed as a single description.')


class RecordedCode(Strict):
    code: str = Field(min_length=1, description='The original recorded value as text.')
    meaning: str = Field(min_length=1, description='What this value denotes in the source.')


class RecordedAction(Strict):
    action: str = Field(min_length=1, description='The intervention, including its timing when given.')
    codes: list[RecordedCode] = Field(description=(
        'Only treatment values explicitly defined in the source, with their meanings. '
        'Use [] if none are given. Keep outcome values in outcome.'))

    def description(self):
        action=self.action.strip()
        if not action:
            raise ValueError('TREATMENT_DESCRIPTION_REQUIRED')
        codes={}
        for row in self.codes:
            key,value=row.code.strip(),row.meaning.strip()
            if not key or not value or key in codes:
                raise ValueError('INVALID_OR_DUPLICATE_TREATMENT_CODE')
            codes[key]=value
        return action if not codes else action+' ('+', '.join(f'{k} = {v}' for k,v in codes.items())+')'


RECORD_QUESTIONS = {
    'complete_assignment_recorded': 'whether the assignments of every unit are recorded for that round',
    'outcomes_with_assignment': 'whether the outcomes can be matched to the same round of assignments',
    'complete_outcome_recording': 'which of the requested outcomes are recorded',
    'treatment_matches_definition': 'how the recorded status distinguishes the actions being compared',
}


def open_record_facts(reading):
    """Map each unset fact to the planner question which owns it.

    Coverage and coding are separate questions. Part of a coverage question
    may be answered while the rest still needs its own evidence.
    """
    for i, claim in enumerate(reading.get('information') or []):
        if not isinstance(claim, dict):
            continue
        info = claim.get('value') or {}
        if info.get('operator') != 'FINITE_SAMPLE' or info.get('availability') != 'FINITE_SAMPLE':
            continue
        obs = info.get('observation') or {}
        root = f'information.{i}.observation'
        for key in RECORD_QUESTIONS:
            if key in obs and obs[key] is None:
                path = root + '.' + key
                yield path, path if key == 'treatment_matches_definition' else root


def scoped_questions(reading, gaps):
    """Annotate only the outbound prompt. Preserve original questions for replay."""
    focus = {}
    for path, group in open_record_facts(reading):
        if group in gaps:
            focus.setdefault(group, {})[path] = RECORD_QUESTIONS[path.rsplit('.', 1)[1]]
    if not focus:
        return gaps, ''
    wire = dict(gaps)
    for group, missing in focus.items():
        wire[group] = dict(gaps[group], outstanding_record_facts=missing)
    return wire, (
        ' For each outstanding_record_facts list, verify each listed fact against the full sources. '
        'Ask only about the facts still unresolved in that list. A broader proposed question '
        'must not cause you to ask for a fact already covered by the same record. '
        'If a listed fact was overlooked, flag the omission and cite it for repair. '
        'Distinguish what the records say from how the trial was conducted. '
        'When coverage and coding both need clarification, ask about the available records '
        'in the coverage question and about the meaning of recorded values in the coding question. '
        'A clear description of who received the action is sufficient without numeric codes. '
        'Do not infer a record exists from the assignment procedure or from compliance.')


MEASUREMENT_GUIDANCE = """[measurement-scope/2]
Distinguish a measurement definition from a second data source. A definition
of how the score is recorded in a supplied population model, by itself, does
not report a separate sample. Check for an actual or planned collection of
unit records. If both are described, retain both and their different scopes.
Use the same definitions for reading and independent review. An explicit measurement
protocol can describe existing records or collection planned for the future. Record
the timing and unavailable values in material_notes with source citations. Planned
individual records stay FINITE_SAMPLE. A plan supplies neither numerical observations
nor population means, probabilities or permission to estimate. A formula request
alone specifies no collection protocol. Actual missing outcomes, incomplete records
and contradictions must remain visible. A hope for complete data is insufficient.
For each coverage field use true only for explicit coverage, false for explicit
incompleteness, null for unspecified scope. Timing alone decides none of these.
Use treatment_matches_definition=false when the recorded variable differs from the
one in the question and the latter is explicitly unavailable. For example, a
random offer does not establish who actually participated. Cite the recorded
variable and the statement of unavailability. Keep the original target.
Check the meaning of the recorded treatment separately from the number of records.
For treatment_matches_definition require both (1) an explicit protocol to collect
the treatment flag or a stated record of it and (2) matching coding of the action.
A definition of a flag plus a protocol to record outcomes alone establishes only
its coding. Keep the match null in that case, including during independent review.
Neither coding nor compliance guarantees recording of all assignments. Evaluate
complete_outcome_recording only over this record's outcome_nodes. A definition
alone does not assert that a separate file or a complete set of rows exists.
Correct a reading error through source review. Ask only about genuine missing facts."""


class SampleObservation(Strict):
    complete_assignment_recorded: bool | None = Field(description=(
        'Whether the assignment of every listed unit is recorded in the same round, '
        'under the existing protocol or as specified for future collection.'))
    outcomes_with_assignment: bool | None = Field(description=(
        'Whether outcomes are linked to the corresponding same-round assignment, '
        'under the existing protocol or as specified for future collection.'))
    complete_outcome_recording: bool | None = Field(description=(
        'Whether all listed outcome_nodes have their defined outcome recorded, '
        'under the existing protocol or as specified for future collection. '
        'Selective recording by treatment or outcome is incomplete. Unknown/false '
        'does not authorize full observation-law identification.'))
    treatment_matches_definition: bool | None = Field(default=None,
        description='True requires stated recording of the treatment and an explicit match. A code definition alone, or recorded A/B with unknown meanings, gives null. Explicit mismatch or unavailability gives false.')
