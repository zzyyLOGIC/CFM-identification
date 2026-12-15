"""Verify what a record describes, separately from how its outcome is coded.

The source reader and independent reviewer identify the subject and the
realised arrangement. Neither gets to infer a scientific decision from
timestamps, the presence of columns, or a codebook. The public condition
code stays unchanged for the existing planners and signed older studies.
"""
from pydantic import model_serializer, model_validator

from .joint_reading import Condition


IV = 'consistency_and_binary_outcome'
NETWORK = 'consistency'
_PLAN = {IV: 'INSTRUMENT_AND_TREATMENT', NETWORK: 'COMPLETE_ASSIGNMENT'}
_POSITIVE = {IV: 'BINARY_OUTCOME_UNDER_ACTUAL_VALUES', NETWORK: 'OUTCOME_UNDER_ACTUAL_PLAN'}
_NEGATIVE = {'EXPLICITLY_DECLINED': 'NOT_ADOPTED', 'UNDECIDED': 'UNDECIDED',
             'CONFLICT': 'CONTRADICTED'}
_SUBJECTS = ('RESULT', 'NO_RESULT_LINK', 'UNSPECIFIED')


def schema(code):
    line = dict(type=['string', 'null'], minLength=1)
    fields = dict(
        stance=dict(enum=['AS_WRITTEN', *_NEGATIVE],
                    description='Use AS_WRITTEN unless the source declines, defers or contradicts this premise.'),
        subject=dict(enum=list(_SUBJECTS), description=(
            'What is expressly attributed to the actual arrangement? RESULT for the outcome itself '
            '(including a rule expressly covering all results). NO_RESULT_LINK for a general '
            'record statement or a log of actions without that link, UNSPECIFIED '
            'for no statement. An outcome defined elsewhere does not change the subject here.')),
        actual=dict(enum=[_PLAN[code], 'PART_ONLY', 'UNSPECIFIED'],
                    description='Which realised arrangement does that statement cover? Keep partial scope.'),
        link_ref=dict(line, description='Cited source_id for the link or action log, null if absent.'),
        outcome_ref=dict(line, description='Cited source_id defining the result in that record, null if absent.'))
    if code == IV:
        fields['binary_outcome'] = dict(type=['boolean', 'null'], description=(
            'Does the outcome have exactly two possible values? Null if unknown. Which number '
            'denotes success belongs only in study, never here.'))
    elif code == NETWORK:
        fields['subject']['enum'].append('PAIRED_RECORDS')
        fields['subject']['description'] += (
            ' PAIRED_RECORDS means a result can be matched to the actual assignments in the '
            'same round, without a separate assertion that the result represents the outcome '
            'under that intervention. This keeps the scientific decision open.')
    return dict(type='object', title=code, additionalProperties=False,
                properties=fields, required=list(fields),
                description='Use original source IDs from this field’s evidence. One line may support both facts.')


def wire_schema(output, code, name='RecordCondition'):
    """Ask only for source facts. The persisted status is derived, not copied."""
    row = review_schema(output, code)['$defs'][name]
    row['required'].remove('status')
    row.setdefault('allOf', []).append({
        'if': {'properties': {'code': {'const': code}}},
        'then': {'description':'For extraction only, return record_scope without the computed status.',
                 'required': ['record_scope'], 'not': {'required': ['status']}},
        'else': {'required': ['status'], 'not': {'required': ['record_scope']}}})


def review_schema(output, code=NETWORK):
    """Field meanings are identical at extraction and review. Only writers differ."""
    for name in ('RecordCondition', 'ScopedCondition'):
        row = output['$defs'].get(name)
        if row and 'record_scope' in row['properties']:
            row['properties']['record_scope'] = schema(code)
            row['description'] = (
                f'For {code} the reader supplies record_scope and the program supplies status. '
                'The reviewer sees both the source facts and the derived status string. '
                'Other conditions use status alone. Only RESULT '
                'linked to the full actual arrangement supports adoption. A general record or '
                'actions alone leave the decision UNKNOWN. Respect refusals, doubts and conflicts.')
    return output


def assess(code, facts, evidence):
    """Map two independent source dimensions to the existing basis and stance.

    Never inspect case text, variable names, file values or a draft answer.
    Evidence resolution and approval are separate mandatory steps.
    """
    if code not in _PLAN or not isinstance(facts, dict):
        raise ValueError('RECORD_SCOPE_INVALID')
    # Previously saved evidence distinguished a whole record statement
    # from an action log. Both leave attribution undecided. Preserve
    # the original facts and digests on replay, never upgrade a link.
    if facts.get('subject') in ('WHOLE_RECORD','ACTIONS_ONLY'):
        facts = dict(facts, subject='NO_RESULT_LINK')
    fields = schema(code)['properties']
    if set(facts) != set(fields) or any(
            'enum' in rule and facts[key] not in rule['enum'] for key, rule in fields.items()):
        raise ValueError('RECORD_SCOPE_FIELDS')
    binary = facts.get('binary_outcome')
    if binary is not None and type(binary) is not bool:
        raise ValueError('RECORD_SCOPE_DOMAIN')
    refs = {item['source_id'] for item in evidence}
    link, outcome = facts['link_ref'], facts['outcome_ref']
    if any(v is not None and (not isinstance(v, str) or not v.strip() or v not in refs)
           for v in (link, outcome)):
        raise ValueError('RECORD_SCOPE_UNCITED')
    if ((facts['subject'] != 'UNSPECIFIED' or facts['actual'] != 'UNSPECIFIED') and not link
            or binary is not None and not outcome):
        raise ValueError('RECORD_SCOPE_MISSING_REFERENCE')
    if facts['stance'] in _NEGATIVE:
        if not refs:
            raise ValueError('RECORD_SCOPE_UNCITED')
        return facts['stance'], _NEGATIVE[facts['stance']]
    if facts['subject']=='PAIRED_RECORDS' and (not outcome or facts['actual']!='COMPLETE_ASSIGNMENT'):
        raise ValueError('PAIRED_RECORDS_REQUIRE_BOTH_REFERENCES')
    if binary is False:
        # A nonbinary variable cannot become binary by confirming a premise.
        return 'CONFLICT', 'CONTRADICTED'
    if (facts['subject'] == 'RESULT' and outcome
            and facts['actual'] == _PLAN[code] and (code != IV or binary is True)):
        return _POSITIVE[code], 'ADOPTED'
    if not link and binary is None:
        return 'NOT_STATED', 'UNKNOWN'
    if code == NETWORK:
        return 'ASSIGNMENT_LOG_ONLY', 'UNKNOWN'
    if binary is None:
        return 'OUTCOME_DOMAIN_UNSPECIFIED', 'UNKNOWN'
    return ('ACTUAL_VALUES_LOGGED_ONLY' if link else 'BINARY_ONLY'), 'UNKNOWN'


def project_binary_reply(reading, citation):
    """Project the revised IV outcome definition onto an existing source claim.

    This is a candidate for independent review. The reply cannot say which
    actions occurred, link a result to them, or change the author's stance.
    The caller has already checked two non-overlapping, explicit code spans.
    """
    from copy import deepcopy

    changes = []
    for i, row in enumerate(reading['conditions']):
        if row['code'] != IV or 'record_scope' not in row:
            continue
        facts = row['record_scope']
        if facts['binary_outcome'] is False:
            raise ValueError('CONFLICTING_OUTCOME_DOMAIN')
        if facts['binary_outcome'] is True:
            continue
        changes.append(dict(path=['conditions', i], before=deepcopy(row)))
        facts['binary_outcome'] = True
        # Keep the reference that defines the variable, if already known.
        # The reply is additional evidence of its domain, never a link_ref.
        if facts['outcome_ref'] is None:
            facts['outcome_ref'] = citation['source_id']
        row['evidence'].append(deepcopy(citation))
        _, row['status'] = assess(IV, facts, row['evidence'])
    return changes


class RecordCondition(Condition):
    """Persist both citations and the projection. Validate it again on replay."""
    record_scope: dict | None = None

    @model_validator(mode='before')
    @classmethod
    def decode(cls, raw):
        if not isinstance(raw, dict) or 'status' in raw or 'record_scope' not in raw:
            return raw
        facts = raw['record_scope']
        # Validate citations before projection, including malformed wire rows.
        refs = raw.get('evidence')
        if not isinstance(refs, list) or not all(isinstance(e, dict) and
                isinstance(e.get('source_id'), str) for e in refs):
            raise ValueError('RECORD_SCOPE_EVIDENCE')
        _, status = assess(raw.get('code'), facts, refs)
        return dict(raw, status=status)

    @model_validator(mode='after')
    def validate_projection(self):
        if self.record_scope is not None:
            _, status = assess(self.code, self.record_scope, [item.model_dump() for item in self.evidence])
            if self.status != status:
                raise ValueError('RECORD_SCOPE_STATUS_CHANGED')
        return self

    @model_serializer(mode='wrap')
    def serialize_record(self, handler):
        result = handler(self)
        if self.record_scope is None:
            result.pop('record_scope', None)
        return result
