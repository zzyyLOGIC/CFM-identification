"""Measurement scope, independent of population numbers and causal approval."""
from pydantic import Field, StrictBool, model_serializer, model_validator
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


class TreatmentRecord(Strict):
    """Independent source facts before the existing three-valued decision."""
    recorded: StrictBool | None = Field(description=(
        'An explicit record of this action or a protocol to log it. False only if '
        'explicitly unavailable. A codebook alone gives null.'))
    matches: StrictBool | None = Field(description=(
        'The codes or labels mean the action being compared. False only if explicitly '
        'different. Matching labels do not establish that the record exists.'))

    def decision(self):
        if self.recorded is False or self.matches is False:
            return False
        if self.recorded is True and self.matches is True:
            return True
        return None


RECORD_QUESTIONS = {
    'complete_assignment_recorded': 'whether the assignments of every unit are recorded for that round',
    'outcomes_with_assignment': 'whether the outcomes can be matched to the same round of assignments',
    'complete_outcome_recording': 'which of the requested outcomes are recorded',
    'treatment_matches_definition': 'how the recorded status distinguishes the actions being compared',
}
ACTION_QUESTIONS = {
    'recorded': 'whether the treatment status is recorded or will be collected',
    'matches': 'which recorded labels represent the actions being compared',
}


def record_claims(reading):
    """The policy reader has one source, the local reader can have several."""
    info = reading.get('information')
    if isinstance(info, dict):
        yield 'information', info
    elif isinstance(info, list):
        for i, claim in enumerate(info):
            yield f'information.{i}', claim


def unknown_facts(obs):
    """Return only the missing components, never treating a refusal as missing."""
    for key, label in RECORD_QUESTIONS.items():
        if key not in obs or obs[key] is not None:
            continue
        if key == 'treatment_matches_definition' and obs.get('treatment_record') is not None:
            for fact, meaning in ACTION_QUESTIONS.items():
                if obs['treatment_record'][fact] is None:
                    yield 'treatment_record.' + fact, meaning
        else:
            yield key, label


def measurement_question(obs):
    """Keep the grouped question key stable for both legacy and split facts."""
    facts = obs.get('treatment_record')
    if facts is None:
        return '文件中的处理编码分别代表什么？请说明哪些值对应问题中的两种处理。'
    if facts['recorded'] is False or facts['matches'] is False:
        return '现有记录与要比较的行为不符。还有记录该行为的其他资料吗？'
    if facts['matches'] is True:
        return '每个对象实际接受的安排是否有记录，或计划记录？'
    if facts['recorded'] is True:
        return '记录中的哪些取值分别代表要比较的两种安排？'
    return '实际安排是否有记录？如果有，记录中的各个取值代表什么？'


def coverage_question(obs):
    checks = {
        'complete_assignment_recorded': '同一轮中每个对象的安排是否都有记录',
        'outcomes_with_assignment': '结果能否与同一轮的安排对应',
        'complete_outcome_recording': '哪些对象有结果记录',
    }
    missing = [label for key, label in checks.items() if obs.get(key) is None]
    return '，'.join(missing) + '？' if missing else None


def open_record_facts(reading):
    """Map each unset fact to the planner question which owns it.

    Coverage and coding are separate questions. Part of a coverage question
    may be answered while the rest still needs its own evidence.
    """
    for field, claim in record_claims(reading):
        if not isinstance(claim, dict):
            continue
        info = claim.get('value') or {}
        if info.get('operator') != 'FINITE_SAMPLE' or info.get('availability') != 'FINITE_SAMPLE':
            continue
        obs = info.get('observation') or {}
        root = field + '.observation'
        for key, _ in unknown_facts(obs):
            action = key == 'treatment_matches_definition' or key.startswith('treatment_record.')
            group = root + '.treatment_matches_definition' if action else root
            yield root + '.' + key, 'information' if field == 'information' else group


def disputed_pairing(case, reading, audit, gap):
    """Resolve conflicting instructions to reread the same evidence, never a fact.

    Both source passes left exactly one join unresolved. If the gap reviewer
    cites only those same passages verbatim, request the missing relationship.
    A new source or a more specific quote still goes through normal repair.
    """
    rows=gap['findings']
    if (len(rows)!=1 or rows[0]['cause']!='READING_OMISSION'
            or not isinstance(reading.get('family'),dict)
            or reading['family'].get('value')!='NETWORK_LOCAL_BUNDLE'
            or not audit or not audit.get('findings')
            or any(f['verdict']!='MATCH' for f in audit['findings'])):
        return None
    row=rows[0]
    group=row['field']
    if list(open_record_facts(reading))!=[(group+'.outcomes_with_assignment',group)]:
        return None
    key=group.removesuffix('.observation')
    claims=dict(record_claims(reading))
    if key not in claims:
        return None
    claim=claims[key]
    obs=claim['value']['observation']
    if (claim['value']['same_scope'] is not True
            or any(obs.get(k) is not True for k in RECORD_QUESTIONS if k!='outcomes_with_assignment')):
        return None
    scopes=[s for s in audit.get('information_scopes',[]) if s['field']==key]
    if (len(scopes)!=1 or scopes[0]['nature']!='FINITE_SAMPLE' or scopes[0]['statistic']!='RECORDS'
            or scopes[0]['treatments']!='FULL_ASSIGNMENT'):
        return None
    agreement=[(f'conditions.{i}',c) for i,c in enumerate(reading['conditions']) if c['code']=='consistency']
    if len(agreement)!=1:
        return None
    path,c=agreement[0]
    facts=c.get('record_scope')
    if (c['status']!='UNKNOWN' or not facts or facts['subject'] not in ('NO_RESULT_LINK','UNSPECIFIED')
            or facts['actual']!='UNSPECIFIED' or facts['stance']!='AS_WRITTEN'
            or facts!=(audit.get('network_premises') or {}).get(path)):
        return None
    checked={f['field']:f for f in audit['findings']}.get(key,{})
    if not row['evidence'] or any(e not in checked.get('evidence',()) or e not in claim['evidence']
                                  for e in row['evidence']):
        return None
    english=case.get('response_language')=='en'
    return dict(row,cause='SOURCE_CONFLICT',
        reason=('The readings disagree about whether the records belong to the same round.'
                if english else '两次核对对记录能否按同一轮安排配对有分歧。'),
        question=('Can each recorded result be matched to the assignments of all units in that same round?'
                  if english else '每条结果都能对应到同一轮所有对象的实际安排吗？'))


def scoped_questions(reading, gaps):
    """Annotate only the outbound prompt. Preserve original questions for replay."""
    focus = {}
    for path, group in open_record_facts(reading):
        if group in gaps:
            labels = ACTION_QUESTIONS if '.treatment_record.' in path else RECORD_QUESTIONS
            focus.setdefault(group, {})[path] = labels[path.rsplit('.', 1)[1]]
    if 'information' in focus:
        # The single policy field can own a scope question as well. Preserve
        # those obligations when narrowing its request about record details.
        value = reading['information']['value']
        for key, label in (('same_scope', 'whether the records cover this study and period'),
                           ('complete', 'whether the list of covered units and assignments is complete')):
            if value.get(key) is None:
                focus['information']['information.' + key] = label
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
Set matches=false if a record explicitly describes a different variable.
Set recorded=false when the requested action is explicitly unavailable. A
random offer does not establish who actually participated. Cite the recorded
variable and the statement of unavailability. Keep the original target.
Check the meaning of the recorded treatment separately from the number of records.
For treatment_matches_definition require both (1) an explicit protocol to collect
the treatment flag or a stated record of it and (2) matching coding of the action.
On first reading supply recorded and matches separately. At review their combined
value is true only if both hold, false for explicit unavailability or mismatch,
and null otherwise. A match in a codebook alone never makes null a reading error.
Check outcomes_with_assignment separately. Reporting under the actual arrangement
does not by itself establish a link to the full same-round assignment in a file.
A definition of a flag plus a protocol to record outcomes alone establishes only
its coding. Keep recorded null then, and the combined decision null at review.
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
    treatment_matches_definition: StrictBool | None = Field(default=None,
        description='Report recorded and matches separately. The combined value at review is true only for two explicit yes answers, false for an explicit no and null otherwise.')
    treatment_record: TreatmentRecord | None = None

    @classmethod
    def __get_pydantic_json_schema__(cls, schema, handler):
        view = handler.resolve_ref_schema(handler(schema))
        # On the wire there is only one source for these facts. The boolean is
        # computed locally. Keep the old boolean-only shape for old records.
        facts = view['properties'].pop('treatment_record')
        slot = view['properties']['treatment_matches_definition']
        slot.pop('anyOf', None)
        slot.update(next(item for item in facts['anyOf'] if '$ref' in item))
        # Required for new reads. Persisted records from before the additional
        # check are parsed with their original shape by inspect().
        if 'treatment_matches_definition' not in view['required']:
            view['required'].append('treatment_matches_definition')
        view['properties']['treatment_matches_definition'].pop('default', None)
        return view

    @model_validator(mode='before')
    @classmethod
    def recorded_action(cls, value):
        if not isinstance(value, dict):
            return value
        action = value.get('treatment_matches_definition')
        if isinstance(action, dict):
            if 'treatment_record' in value:
                raise ValueError('DUPLICATE_TREATMENT_RECORD')
            facts = TreatmentRecord.model_validate(action)
            return dict(value, treatment_record=facts, treatment_matches_definition=facts.decision())
        return value

    @model_validator(mode='after')
    def check_decision(self):
        if self.treatment_record is not None and (
                'treatment_matches_definition' not in self.model_fields_set
                or self.treatment_matches_definition is not self.treatment_record.decision()):
            raise ValueError('TREATMENT_RECORD_DECISION_MISMATCH')
        return self

    @model_serializer(mode='wrap')
    def retain_source_facts(self, serializer):
        record = serializer(self)
        if self.treatment_record is None:
            record.pop('treatment_record', None)
        return record
