"""Match replies to audited fields, independently of question order or language."""
import json
from copy import deepcopy

from . import joint_reading, source_gap_review as gaps
from .compact_study import digest


def reviewed_questions(case, reading, proposed, entry, questions, *, audit=None):
    """Require one unambiguous, source-checked question per planned field."""
    checked = gaps.check(case, reading, proposed, entry['gap_reviews'][-1])
    rows = checked['findings']
    from .observed_records import disputed_pairing
    dispute=disputed_pairing(case,reading,audit,checked)
    if dispute:
        rows=[dispute]
    by_field = {row['field']: row['question'] for row in rows}
    if (entry['state'] != 'NEEDS_INPUT' or entry['reason_code'] != 'SOURCE_AMBIGUITY'
            or entry['input_diagnostics'] != rows or not rows
            or (not dispute and any(r['cause'] not in ('MISSING_IN_SOURCE', 'EXPLICIT_UNKNOWN') for r in rows))
            or len(set(questions)) != len(rows) or len(questions) != len(rows)
            or set(questions) != set(by_field.values())):
        raise ValueError('AMBIGUOUS_CLARIFICATION_FIELDS')
    return by_field


def candidate_at(reading, path, *, whole_candidate=False):
    """Require a real source path, even if its value is unknown.

    A planner may ask about an attribute inside an existing record. Bind
    its review to the entire candidate when the planner checks full scope.
    """
    value = reading
    for key in path.split('.'):
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif (isinstance(value, dict) and set(value) == {'value', 'evidence'}
              and isinstance(value['value'], dict) and key in value['value']):
            # Planner field names omit the Claim wrapper, unlike wire paths.
            value = value['value'][key]
        elif isinstance(value, list) and key.isascii() and key.isdigit() and str(int(key)) == key and int(key) < len(value):
            value = value[int(key)]
        else:
            raise ValueError('UNKNOWN_CLARIFICATION_PATH')
    return reading if whole_candidate else value


class RemainingGaps:
    """Recheck unanswered fields in the independent audit, never in the reply reader.

    The normal planner still determines the actual blockers. Only a fresh
    response for that exact set and reading can satisfy its gap check.
    """
    def __init__(self, case, reading, proposed, *, whole_candidate=False):
        # The planner chooses the representation. A model cannot substitute
        # the complete reading for a field, or vice versa.
        if not proposed or any(digest(v['candidate']) != digest(candidate_at(
                               reading, k, whole_candidate=whole_candidate))
                               for k, v in proposed.items()):
            raise ValueError('UNANSWERED_FIELD_CHANGED')
        self.proposed = deepcopy(proposed)
        self.binding = gaps.binding(case, reading, proposed)
        self.review = None
        self.consumed = False

    def include(self, request, case, reading):
        body = json.loads(request['user_prompt'])
        if digest(body['fields']['coverage']['candidate']) != digest(reading):
            raise ValueError('GAP_CANDIDATE_CHANGED')
        extra = gaps.request(case, reading, self.proposed, reading_contract=body.get('reading_contract'))
        payload = json.loads(extra['user_prompt'])
        schema = body['output_schema']
        sub = payload['output_schema']
        for name, definition in sub.pop('$defs').items():
            if schema['$defs'].setdefault(name, definition) != definition:
                raise ValueError('INCOMPATIBLE_GAP_SCHEMA')
        sub['properties']['binding']['const'] = self.binding
        schema['properties']['remaining_gap_review'] = sub
        schema['required'].append('remaining_gap_review')
        body['remaining_gaps'] = dict(binding=self.binding, gaps=payload['gaps'])
        note = (
            '\nIndependently review remaining_gaps against ALL sources, including the reply. '
            'The following rules apply ONLY to remaining_gap_review in the same response. '
            'Use remaining_gaps.binding for this nested review and input_binding for the main audit. '
            'Its candidate is fields.coverage.candidate. A faithfully recorded unknown can be a '
            'MATCH in the main audit while still missing in the sources. Never ask for resolved fields.\n')
        # Only deduplicate an identical built-in rule in the two system prompts.
        # Never shorten source material, citations, the reading or either checklist.
        shared = joint_reading.SOURCE_INTERPRETATION
        instructions = extra['system_prompt']
        if shared and shared in request['system_prompt']:
            instructions = instructions.replace(shared, 'Apply the same source interpretation rules above.', 1)
        return dict(request, system_prompt=request['system_prompt'] + note + instructions,
                    user_prompt=json.dumps(body, ensure_ascii=False))

    def receive(self, case, reading, response):
        raw = response.pop('remaining_gap_review')
        checked = gaps.check(case, reading, self.proposed, raw)
        if any(f['cause'] not in ('MISSING_IN_SOURCE', 'EXPLICIT_UNKNOWN') for f in checked['findings']):
            raise ValueError('GAP_STATUS_CHANGED')
        self.review = raw

    def consume(self, request, *, stage='joint_gap_review', call=None):
        # The planner subsequently runs source_gap_review.check on the original response.
        if (stage != 'joint_gap_review' or self.review is None
                or json.loads(request['user_prompt'])['binding'] != self.binding):
            raise ValueError('NEW_OR_CHANGED_GAPS')
        raw, self.review = self.review, None
        self.consumed = True
        return raw

    def verify(self, case, report):
        """The planner must actually request the same independently reviewed gaps."""
        entry = report['joint_entry']
        if not self.consumed or self.review is not None or report.get('condition_review'):
            raise ValueError('REMAINING_GAPS_NOT_CHECKED')
        return reviewed_questions(case, entry['reading'], self.proposed, entry,
                                  report['clarification_questions'])


class AfterAuditGaps:
    """For fields whose exact question depends on the new full source audit.

    For example a numerical quota may be missing even though a lottery is known.
    Until the assignment audit returns, there is no safe question to precompute.
    Permit one ordinary gap check, never another reading of the study.
    """
    def __init__(self, fields, reconstruct):
        self.fields = frozenset(fields)
        self.reconstruct = reconstruct
        self.binding = None

    def include(self, request, case, reading):
        return request

    def receive(self, case, reading, response):
        if 'remaining_gap_review' in response:
            raise ValueError('UNREQUESTED_GAP_REVIEW')

    def consume(self, request, *, stage, call):
        body = json.loads(request['user_prompt'])
        if self.binding is not None or set(body['gaps']) != self.fields or not self.fields:
            raise ValueError('NEW_OR_CHANGED_GAPS')
        self.binding = body['binding']
        return call(request, stage)

    def verify(self, case, report):
        entry = report['joint_entry']
        reading = entry['reading']
        proposed = self.reconstruct(reading, entry['audit'])
        if (set(proposed) != self.fields or self.binding != gaps.binding(case, reading, proposed)
                or report.get('condition_review')):
            raise ValueError('REMAINING_GAPS_NOT_CHECKED')
        return reviewed_questions(case, reading, proposed, entry, report['clarification_questions'])
