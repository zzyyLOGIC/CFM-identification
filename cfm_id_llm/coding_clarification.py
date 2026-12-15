"""Append-only binary outcome clarifications for the source-audited IV and graph readers.

Keep the initial answer for display only. No prior decision, approval, proof,
or estimator handoff is inherited. Other changes take the ordinary path.
"""
from copy import deepcopy
import json
import os
import re
from typing import Literal
from pydantic import Field

from . import iv_source_reading as iv, joint_reading as graph
from .compact_study import digest
from .joint_reading import Strict
from . import source_revision, clarification_gaps, record_scope
from .source_revision import check_revision, split_replies

VERSION = 'outcome-coding/2'
LEGACY_RECEIPT = 'outcome-coding/1'
TRIAL_ENV = 'CFM_ID_TRIAL_OUTCOME_CODING'
IV = 'BINARY_IV_SOURCE'
DAG = 'DAG_JOINT_ID'


class CodeReading(Strict):
    binding: str
    reply_source_id: str
    disposition: Literal['OUTCOME_CODE_ONLY', 'FULL_READ_REQUIRED']
    event_code: Literal['0', '1'] | None
    zero_quote: str | None
    one_quote: str | None


class GraphCodeReading(CodeReading):
    # No free-text replacement of a population, period or other scope field.
    prior_context_notes: list[Literal['dag_target', 'requested_probability']] = Field(
        default_factory=list, description=(
            'Which prior_contexts mention that the outcome coding was missing? '
            'Include every such key, even if it uses a business label rather than the variable name. '
            'Return [] if neither context mentions the gap. Do not rewrite any text.'))


class CodeCheck(Strict):
    reply_source_id: str
    outcome_coding_only: bool
    event_code: Literal['0', '1'] | None
    reason: str


class ReplyDelta(Strict):
    """Facts about this reply. Readiness of the study belongs to the planner."""
    reply_source_id: str
    event_code: Literal['0', '1'] | None
    outcome_mapping: Literal['BOTH_EXPLICIT_SAME_VARIABLE', 'MISSING_CONFLICTING_OR_LIMITED']
    scope_in_reply: Literal['NO_SCOPE_INFORMATION', 'SPECIFIED_OR_CHANGED', 'UNCERTAIN']
    other_changes: Literal['NONE', 'OTHER_CONTENT', 'UNCERTAIN']
    reason: str


_ReadAll = source_revision.FullReadRequired

def _require(ok):
    if not ok:
        raise _ReadAll()


def _single_gap(operation, reading):
    if operation == IV:
        study = reading['study']['value']
        _require(not reading['remaining'] and study['binary_coding_complete'] == {
            'instrument': True, 'treatment': True, 'outcome': False})
        return dict(outcome=study['outcome'], prior_coding=study['binary_coding']['outcome'])
    _require(operation == DAG and reading['family']['value'] == 'DAG_JOINT')
    target = reading['dag_target']['value']
    _require(target['query_kind'] == 'INTERVENTIONAL_DISTRIBUTION'
             and len(target['outcome']) == 1 and not target['conditioned_on']
             and not any(reading.get(k) for k in ('constraints', 'given_probabilities', 'mean_orders')))
    y = target['outcome'][0]
    requested = reading['requested_probability']['value']
    event = requested['event']
    definition = reading['graph']['value']['variable_definitions'][y]
    _require(set(event) in ({y},set()) and graph.unresolved_binary_events(reading) == [y]
             and len(reading['remaining']) <= 1)
    # Some readers preserve a missing code as an empty event map. It can
    # only be filled for a single, already specified intervention and event.
    # A blank distribution request alone never originates a clarification.
    if not event:
        _require(requested['intervention'] and requested['intervention']==target.get('intervention_values')
                 and not requested['conditioned_on'] and not target.get('outcome_event'))
        if reading['remaining']:
            _require(_coding_label(reading['remaining'][0]))
    if reading['remaining']:
        _check_coding_note(y, reading['remaining'][0])
    # Never silently replace a conflicting target or a concrete prior value.
    mirror = target.get('outcome_event')
    _require(mirror is None or mirror == event)
    return dict(outcome=y, event=event.get(y), prior_definition=definition,
                pending=next(iter(reading['remaining']), None),
                prior_contexts={key: reading[key]['value']['context']
                                for key in ('dag_target', 'requested_probability')})


def _coding_label(gap):
    return bool(re.search(r'(?:^|[^a-z])(?:encoding|coding|code)(?:$|[^a-z])', gap['code'].lower()))


def pending_code_variable(reading):
    """Recognize an isolated, cited coding gap without deciding its value."""
    try:
        if len(reading.get('remaining', []))!=1 or not _coding_label(reading['remaining'][0]):
            return None
        return _single_gap(DAG, reading)['outcome']
    except (_ReadAll, KeyError, TypeError, IndexError, ValueError):
        return None


def _check_coding_note(y, gap):
    # An unresolved scientific restriction must never be silently consumed as a code.
    _require(gap['status'] == 'UNKNOWN' and y in gap['statement'] and gap['evidence'])
    # A paraphrase can omit the digits. In that case require an explicit
    # coding gap AND both digits with this outcome in its checked source.
    # The binary domain alone, or a pair elsewhere in a table, is insufficient.
    if not _has_pair(gap['statement']):
        _require(_coding_label(gap)
                 and any(re.search(r'(?<![A-Za-z0-9_])' + re.escape(y) + r'(?![A-Za-z0-9_])', part)
                         and _has_pair(part) for ref in gap['evidence']
                         for part in re.split(r'[;；。!?！？\n]|\.(?=\s|$)', ref.get('quote') or '')))


def _has_pair(text):
    return set(re.findall(r'(?<![\d.])[01](?!\d|\.\d)', text)) == {'0', '1'}


def _reply(case, handoff):
    previous, replies = split_replies(case, handoff)
    _require(len(replies) == 1 and handoff['questions'])
    source = replies[0]
    text = source['text'].strip()
    _require(0 < len(text) <= 512 and len(text.splitlines()) == 1 and _has_pair(text))
    return previous, source


def _question_plan(case, reading, audit, questions, entry):
    """Reconstruct the old blockers, never infer the answered field from position."""
    from cfm_id import joint_natural_entry as workflow
    planned = workflow.plan(case, workflow.base(workflow.current_protocol({}), case, reading, audit))
    proposed = workflow.proposed_gaps(planned)
    by_field = clarification_gaps.reviewed_questions(case, reading, proposed, entry, questions)
    key = 'requested_probability'
    _require(proposed[key]['reason_code'] == 'DAG_EVENT_CODING_REQUIRED')
    other = {k: v for k, v in proposed.items() if k != key}
    # A scope question is independent only while the source check still
    # reports missing coverage. Conflicts or a different scope need a full read.
    _require(other and all(v['reason_code'] == 'TARGET_DATA_SCOPE_REQUIRED' for v in other.values()))
    scope = audit['target_data_scope']
    _require(not any(scope[k] in ('CONFLICT', 'DIFFERENT')
                     for k in ('population', 'outcome', 'period', 'setting')))
    return by_field[key], other


def attach_seed(case, report, reading, audit, handoff, *, enabled=False):
    """Keep local provenance separate from the small context sent to ordinary readers."""
    # Decide at revision time only. Previously saved requests must replay with
    # the same protocol even if a later process no longer enables the trial.
    if os.environ.get(TRIAL_ENV, '1' if enabled else '0') != '1':
        return
    entry = report['joint_entry']
    operation = entry['operation']
    if operation not in (IV, DAG) or entry.get('state') != 'NEEDS_INPUT':
        return
    try:
        previous, _ = _reply(case, handoff)
        _single_gap(operation, reading)
        extra = {}
        if len(handoff['questions']) > 1:
            _require(operation == DAG and not reading['remaining'])
            _question_plan(previous, reading, audit, handoff['questions'], entry)
            extra['open_review'] = {k: entry[k] for k in
                                    ('state', 'reason_code', 'input_diagnostics', 'gap_reviews')}
        elif operation == IV:
            _require(entry.get('missing_fields') == ['study']
                     and [(f['field'], f['cause']) for f in entry.get('input_diagnostics', [])]
                     == [('study', 'MISSING_IN_SOURCE')])
        elif reading['remaining']:
            _require(entry.get('reason_code') in ('UNDECIDED_RESTRICTION','BINARY_CODE_CLARIFICATION'))
        else:
            # Missing in the audited event field, with no duplicated text in
            # remaining. The independent source check must confirm this gap.
            diagnostics = entry.get('input_diagnostics') or []
            _require(entry.get('reason_code') == 'SOURCE_AMBIGUITY' and len(diagnostics) == 1
                     and diagnostics[0]['field'] == 'requested_probability'
                     and diagnostics[0]['cause'] in ('MISSING_IN_SOURCE', 'EXPLICIT_UNKNOWN')
                     and entry['gap_reviews'][-1]['findings'] == diagnostics)
        _require(all(f['verdict'] == 'MATCH' for f in audit['findings']))
        handoff['coding_seed'] = source_revision.make_seed(VERSION, case, report, handoff, reading, audit, **extra)
    except (_ReadAll, KeyError, IndexError, TypeError, ValueError):
        return


def _request(case, source, question, gap, binding):
    schema = CodeReading.model_json_schema()
    if 'prior_contexts' in gap:
        schema = GraphCodeReading.model_json_schema()
        schema['required'].append('prior_context_notes')
    schema['properties']['reply_source_id']['const'] = source['source_id']
    return dict(system_prompt=(
        'Read the new reply against the original sources. Return JSON only. '
        'OUTCOME_CODE_ONLY requires a single previously unresolved outcome encoding, explicit '
        'meanings of both 0 and 1 for the entire original scope and no other new claim, '
        'correction, restriction, change of target, design, premise or scope. The previous '
        'question and gap are context only. If uncertain use FULL_READ_REQUIRED with null values. '
        'event_code is the code for the event asked about, not necessarily 1. '
        'Copy two separate, exact, non-overlapping spans from the reply, each including its '
        'digit and meaning. Copy binding and reply_source_id verbatim.'),
        user_prompt=json.dumps(dict(binding=binding, reply_source_id=source['source_id'],
            question=case['business_question'], source_catalog=graph.sources(case),
            source_descriptions=graph.source_descriptions(case), previous_question=question,
            previous_gap=gap, output_schema=schema), ensure_ascii=False))


def _audit_request(request, source, gap, *, partial=False, dependent=()):
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    schema['properties']['coding_check'] = (ReplyDelta if partial else CodeCheck).model_json_schema()
    schema['properties']['coding_check']['properties']['reply_source_id']['const'] = source['source_id']
    schema['required'].append('coding_check')
    body.update(previous_gap_not_evidence=gap, reply_source_id=source['source_id'])
    if partial:
        rule = ('For coding_check classify ONLY the change introduced by the latest reply text. '
                'BOTH_EXPLICIT_SAME_VARIABLE requires both meanings explicitly for the same column, '
                'unchanged coverage within that column, no conflicting evidence and no new qualification. '
                'scope_in_reply describes what this reply says about the data or target population, '
                'setting or period. A reply silent on all three carries NO_SCOPE_INFORMATION, even if '
                'the original data coverage is unknown. Any new scope detail counts as SPECIFIED_OR_CHANGED. '
                'other_changes must flag any other new fact, decision, restriction, correction or lost premise. '
                'If unsure, report uncertainty. Assess overall coverage separately in target_data_scope '
                'and remaining_gap_review. A pending question grants no permission to proceed. ')
    else:
        rule = ('For outcome_coding_only assess what the reply changes. Record disagreements '
                'about earlier claims in findings, even when the reply only adds a code. '
                'Mark outcome_coding_only true only if the previous gap concerns this coding alone, '
                'both meanings are explicit and apply to the same population, no other information '
                'was added or changed, and NO premise, restriction or conflict was lost. Otherwise mark false. ')
    if dependent:
        body['recheck_record_fields'] = list(dependent)
        rule += ('For each recheck_record_fields item, separately verify the outcome domain '
                 'and whether the original sources link the result to the actual actions. '
                 'Cite the reply and the original lines supporting each reference in findings. '
                 'A coding key alone supplies no evidence about that link. ')
    return dict(request, user_prompt=json.dumps(body, ensure_ascii=False),
                system_prompt=request['system_prompt'] + '\nIndependently audit ALL current fields using '
                'the full original sources and reply. Additionally return coding_check. Identify the '
                'requested event code directly from both meanings in the reply. ' + rule + 'Explain with evidence. '
                'Check every copy of the event, including dag_target.outcome_event when present. '
                'Check dated descriptions against the original and the update against the reply. '
                'Any conflict in the original codes, change of population, or unrelated unresolved restriction '
                'requires a full read. In findings cite the reply for each updated field, including dag_target '
                'when updated, and each updated material note.')


def _check_quotes(code, source):
    text = source['text']
    _require(code.disposition == 'OUTCOME_CODE_ONLY' and code.event_code is not None
             and code.reply_source_id == source['source_id'])
    spans = []
    for digit, quote in [('0', code.zero_quote), ('1', code.one_quote)]:
        _require(quote and quote in text and re.search(r'[^\W\d_]', quote)
                 and re.findall(r'(?<![\d.])[01](?!\d|\.\d)', quote) == [digit])
        start = text.index(quote)
        spans.append((start, start + len(quote)))
    _require(spans[0][1] <= spans[1][0] or spans[1][1] <= spans[0][0])


def _history(text, reply):
    # Free-text descriptions may have documented that a code was unknown.
    # Preserve what was originally supplied, separately from its resolution.
    return f'补答前的记录：{text}\n本次补充的结果编码：{reply}'


def _apply(operation, prior, source, code, *, replay_legacy_identity=False, project_domain=True):
    _check_quotes(code, source)
    updated = deepcopy(prior)
    allowed = {('material_notes',)}
    citation = dict(source_id=source['source_id'], quote=source['text'])
    for note in updated['material_notes']:
        if note['kind'] == 'DATA_DESCRIPTION':
            note['statement'] = _history(note['statement'], source['text'])
            note['evidence'].append(deepcopy(citation))
    if operation == IV:
        study = updated['study']
        # Preserve every original table coordinate. Only the adapter can
        # map audited event codes to the solver's binary indicator.
        if 'outcome_event_code' in study['value']:
            _require(study['value']['outcome_event_code'] is None)
        else:
            # Earlier inventories did not promise to preserve raw file
            # coordinates. Their only safe incremental update is the identity.
            _require(code.event_code == '1')
        if replay_legacy_identity:
            # Old IV records encoded the event as 1 implicitly. This is only
            # valid for replay when neither endpoint contained the new key.
            _require('outcome_event_code' not in study['value'] and code.event_code == '1')
        else:
            study['value']['outcome_event_code'] = int(code.event_code)
            allowed.add(('study', 'value', 'outcome_event_code'))
        study['value']['binary_coding']['outcome'] = source['text']
        study['value']['binary_coding_complete']['outcome'] = True
        study['evidence'].append(citation)
        allowed.update({('study', 'value', 'binary_coding', 'outcome'),
                        ('study', 'value', 'binary_coding_complete', 'outcome'),
                        ('study', 'evidence')})
    else:
        target = updated['dag_target']['value']
        y = target['outcome'][0]
        allowed.update({('graph', 'value', 'variable_definitions', y, 'description'),
                        ('requested_probability', 'value', 'event', y),
                        ('dag_target', 'value', 'outcome_event', y)})
        definition = updated['graph']['value']['variable_definitions'][y]
        definition['description'] = _history(definition['description'], source['text'])
        requested = updated['requested_probability']['value']
        requested['event'][y] = code.event_code
        if target.get('outcome_event') is not None:
            target['outcome_event'] = deepcopy(requested['event'])
        for field in ('graph', 'requested_probability', 'dag_target'):
            allowed.add((field, 'evidence'))
            value = updated[field]['value']
            if (field != 'graph' and value.get('context')
                    and (field in code.prior_context_notes or y in value['context'])):
                value['context'] = _history(value['context'], source['text'])
                allowed.add((field, 'value', 'context'))
            if value != prior[field]['value']:
                updated[field]['evidence'].append(deepcopy(citation))
        if updated['remaining']:
            # _single_gap checked that the only item is the missing event code.
            allowed.add(('remaining',))
            old = updated['remaining'].pop()
            updated['material_notes'].append(dict(kind='DATA_DESCRIPTION',
                statement='原问题：' + old['statement'] + ' 补充说明：' + source['text'],
                evidence=old['evidence'] + [citation]))
    # First enforce the protected-field boundary. Derived facts can only be
    # obtained by reapplying the same projection here and on receipt replay.
    changes = check_revision(prior, updated, allowed)
    if operation == IV and project_domain and not replay_legacy_identity:
        changes += record_scope.project_binary_reply(updated, citation)
    return updated, changes


def _derived_paths(changes):
    return ['.'.join(map(str, c['path'])) for c in changes if c['path'][0] == 'conditions']


def reconstruct_changes(prior, revised, replies, receipt):
    """A coding reply has a deterministic, replayable effect on the old fields."""
    operation = receipt['previous_operation']
    _require(operation in (DAG, IV) and len(replies) == 1)
    model = GraphCodeReading if operation == DAG else CodeReading
    code = model.model_validate(receipt['reading'], strict=True)
    _require(code.reply_source_id == replies[0]['source_id'])
    legacy = operation == IV and 'outcome_event_code' not in revised['study']['value']
    rebuilt, changes = _apply(operation, prior, replies[0], code, replay_legacy_identity=legacy,
                              project_domain='dependent_fields' in receipt)
    _require(_derived_paths(changes) == receipt.get('dependent_fields', []))
    _require(digest(rebuilt) == digest(revised))
    return changes


def _cited_codes(code, citations):
    """Only count audited spans from the actual reply, including line references."""
    line = re.compile(re.escape(code.reply_source_id) + r'#L[1-9][0-9]*')
    labels = {}
    for item in citations:
        sid = item['source_id']
        if sid == code.reply_source_id or line.fullmatch(sid):
            for digit, span in enumerate((code.zero_quote, code.one_quote)):
                if span in item['quote']:
                    labels.setdefault(sid, set()).add(digit)
    return labels


def _check_audit(operation, audit, check, code, reading, dependent=()):
    if isinstance(check, ReplyDelta):
        _require(operation == DAG and check.outcome_mapping == 'BOTH_EXPLICIT_SAME_VARIABLE'
                 and check.scope_in_reply == 'NO_SCOPE_INFORMATION' and check.other_changes == 'NONE')
    else:
        _require(check.outcome_coding_only is True)
    _require(check.event_code == code.event_code
             and check.reply_source_id == code.reply_source_id and check.reason.strip())
    if operation == IV:
        _require(reading['study']['value'].get('outcome_event_code', 1) == int(code.event_code))
    fields = ('study',) if operation == IV else ('graph', 'requested_probability')
    if operation == DAG and (reading['dag_target']['value'].get('outcome_event') is not None
            or 'dag_target' in code.prior_context_notes):
        fields += ('dag_target',)
    findings = {f['field']: f for f in audit['findings']}
    _require(all(f['verdict'] == 'MATCH' for f in findings.values()))
    for field in dependent:
        _require(operation == IV and field.startswith('conditions.'))
        row = reading['conditions'][int(field.split('.')[1])]
        actual = row['record_scope']
        reviewed = audit[iv.PREMISE_CHECKS.key][field]
        refs = {e['source_id'] for e in findings[field]['evidence']}
        _require(row['code'] == record_scope.IV and actual['binary_outcome'] is True
                 and isinstance(reviewed, dict) and reviewed.get('binary_outcome') is True
                 and (not actual['link_ref'] or actual['link_ref'] in refs)
                 and reviewed.get('outcome_ref') in refs
                 and (reviewed['outcome_ref'] == actual['outcome_ref']
                      or reviewed['outcome_ref'] in _cited_codes(code, findings[field]['evidence']))
                 and dict(reviewed, outcome_ref=actual['outcome_ref']) == actual)
    for field in (*fields, *dependent):
        refs = findings[field]['evidence']
        if dependent:
            # Both meanings are required for a projected binary domain. The
            # first line alone may only explain one of the two codes.
            labels = _cited_codes(code, refs)
            _require(set().union(*labels.values()) == {0, 1})
        else:
            _require(any(c['source_id'] in (code.reply_source_id, code.reply_source_id + '#L1')
                         for c in refs))


def _evidence_digest(case, report):
    entry = report['joint_entry']
    return digest([case, report['draft'], entry['reading'], entry['audit']])


def _premise_dispute(checked, check):
    """A pure code change has no authority to rewrite a previous premise.

    Block both directions of a change, including a reviewer now promoting
    an unresolved action log to a scientific assertion. A reply with other
    substantive information still goes through ordinary source intake.
    """
    if not isinstance(check, CodeCheck) or not check.outcome_coding_only:
        return []
    # The domain projection is deterministic. A disagreement over it or
    # the original record link is still a veto, not a reason to reroll.
    objections = [f for f in checked['findings'] if f['verdict'] != 'MATCH']
    if any(f['verdict'] != 'READING_ERROR' or
           (f['field'] != 'coverage' and not f['field'].startswith('conditions.'))
           for f in objections):
        return []
    return [f['field'] for f in objections if f['field'] != 'coverage']


def validate(case, report):
    """Bind the delta and its separate audit to the same revised study on replay."""
    if 'coding_update' not in report:
        return
    receipt = report['coding_update']
    try:
        model = GraphCodeReading if receipt['previous_operation'] == DAG else CodeReading
        code = model.model_validate(receipt['reading'], strict=True)
        pending = 'pending_questions_sha256' in report.get('study_revision', {})
        check = (ReplyDelta if pending else CodeCheck).model_validate(receipt['check'], strict=True)
        _require(receipt['version'] in (VERSION, LEGACY_RECEIPT)
                 and receipt['evidence_digest'] == _evidence_digest(case, report)
                 and code.reply_source_id == case['sources'][-1]['source_id']
                 and receipt['audit_binding'] == digest([receipt['binding'], receipt['reading'],
                                                       receipt['check'], receipt['evidence_digest']])
                 and receipt['previous_case_sha256'] == digest(dict(case, sources=case['sources'][:-1]))
                 and code.binding == receipt['binding'] and digest(report['draft']) == report['draft_sha256'])
        _check_quotes(code, case['sources'][-1])
        entry = report['joint_entry']
        _check_audit(receipt['previous_operation'], entry['audit'], check, code, entry['reading'],
                     receipt.get('dependent_fields', ()))
        if receipt['previous_operation'] == IV:
            study = entry['reading']['study']['value']
            _require(entry['operation'] == IV and study.get('outcome_event_code', 1) == int(code.event_code)
                     and study['binary_coding_complete']['outcome'] is True
                     and study['binary_coding']['outcome'] == case['sources'][-1]['text'])
        else:
            event = {receipt['outcome']: code.event_code}
            _require(receipt['previous_operation'] == DAG and entry['operation'] in (DAG, 'DAG_SINGLE_SOURCE')
                     and entry['reading']['requested_probability']['value']['event'] == event
                     and entry['reading']['dag_target']['value'].get('outcome_event') in (None, event))
    except (_ReadAll, KeyError, TypeError, IndexError, ValueError) as exc:
        raise ValueError('CLARIFICATION_EVIDENCE_CHANGED') from exc


def resume(case, context, seed, call):
    """Use the normal prepare, inspect, independent audit and planner, or restart in full."""
    from cfm_id import iv_natural_entry, joint_natural_entry
    try:
        prior_case, source = _reply(case, context)
        binding = seed['binding']
        source_revision.validate_seed(case, context, seed, VERSION)
        operation = context['previous_operation']
        reader = iv if operation == IV else graph
        # A saved IV question may predate explicit event indicators. The
        # old binding, audit and exact three coding flags are still mandatory.
        legacy = operation == IV and 'outcome_event_code' not in seed['reading']['study']['value']
        inspect_prior = reader.inspect if legacy else getattr(reader, 'inspect_current', reader.inspect)
        prior = inspect_prior(prior_case, seed['reading'])
        # The saved IV review may predate the outcome basis. Replay its original
        # checks. The revised reading below always needs a fresh, current audit.
        verify_prior = reader.check_audit if operation == IV else reader.check_audit_current
        previous_audit = verify_prior(prior_case, prior, seed['audit'])
        _require(all(f['verdict'] == 'MATCH' for f in previous_audit['findings'])
                 and reader.binding(prior_case, prior) == context['previous_reading_binding'])
        gap = _single_gap(operation, prior)
        question, other = context['questions'][0], {}
        if len(context['questions']) > 1:
            _require(operation == DAG and not prior['remaining'])
            question, other = _question_plan(prior_case, prior, previous_audit, context['questions'],
                                             seed['open_review'])
    except (_ReadAll, KeyError, TypeError, IndexError, ValueError):
        return None

    raw = call(_request(case, source, question, gap, binding), 'joint_code_read')
    try:
        model = GraphCodeReading if operation == DAG else CodeReading
        code = model.model_validate(raw, strict=True)
        code = code.model_copy(update={'reply_source_id':source_revision.reply_owner(
            case, code.reply_source_id, [source['source_id']])})
        _require(code.binding == binding)
        updated, changes = _apply(operation, prior, source, code)
        dependent = _derived_paths(changes)
        pending = clarification_gaps.RemainingGaps(case, updated, other) if other else None
    except (_ReadAll, ValueError, TypeError, KeyError):
        return None

    disputed = None
    protected = None

    def check_response(audit):
        nonlocal disputed, protected
        check_type = ReplyDelta if pending is not None else CodeCheck
        check = check_type.model_validate(audit.pop('coding_check'), strict=True)
        check = check.model_copy(update={'reply_source_id':source_revision.reply_owner(
            case, check.reply_source_id, [source['source_id']])})
        if (isinstance(check, CodeCheck) and check.event_code == code.event_code and check.reason.strip()
                and (operation == DAG or iv.PREMISE_CHECKS.key in audit)):
            # A correctly transcribed code cannot settle an objection to an
            # earlier premise. Validate the entire adverse audit before using
            # it as a stop. This path never creates a coding-update receipt.
            checked = reader.check_audit_current(case, updated, audit)
            if operation == IV:
                # An outcome-code-only answer cannot redefine the treatment.
                from . import intervention_alignment as actions
                before = actions.compare(prior_case, prior, previous_audit)
                after = actions.compare(case, updated, checked)
                if before and (not after or before['status'] != 'ALIGNED'
                               or after['status'] != 'ALIGNED'
                               or before['calculation'] != after['calculation']
                               or previous_audit[actions.KEY]['link_ref'] != checked[actions.KEY]['link_ref']):
                    raise _ReadAll()
            if operation == IV and iv.PREMISE_CHECKS.disputed_adoption(updated, checked):
                disputed = (checked, check)
                raise _ReadAll()
            paths = _premise_dispute(checked, check)
            if paths:
                protected = (checked, check, paths)
                raise _ReadAll()
        _check_audit(operation, audit, check, code, updated, dependent)
        return check

    base = source_revision.base_report(case, seed, version='direct-verification/25')
    workflow = iv_natural_entry if operation == IV else joint_natural_entry
    try:
        report, check = source_revision.audited_update(
            case, updated, call, pending=pending, audit_stage='joint_code_audit',
            prepare=lambda bounded: workflow.prepare(case, base, bounded, audited_prior=prior),
            audit_request=lambda request: _audit_request(request, source, gap,
                partial=pending is not None, dependent=dependent),
            check_response=check_response)
        if pending is not None:
            scope = report['joint_entry']['audit']['target_data_scope']
            for axis in ('population', 'period', 'setting', 'outcome'):
                _require(scope[axis] not in ('CONFLICT', 'DIFFERENT'))
                if previous_audit['target_data_scope'][axis] != 'UNKNOWN':
                    _require(scope[axis] != 'UNKNOWN')
            # A code may clarify the event, never the cohort or period.
            for axis in ('population', 'period'):
                if previous_audit['target_data_scope'][axis] == 'UNKNOWN':
                    _require(scope[axis] == 'UNKNOWN')
        report['coding_update'] = dict(version=VERSION, binding=binding, revision_version=source_revision.VERSION,
            previous_case_sha256=context['previous_case_sha256'], previous_operation=operation,
            previous_reading_binding=context['previous_reading_binding'], outcome=gap['outcome'],
            reading=code.model_dump(), check=check.model_dump(), evidence_digest=_evidence_digest(case, report))
        receipt = report['coding_update']
        if dependent:
            receipt['dependent_fields'] = dependent
        receipt['audit_binding'] = digest([binding, receipt['reading'], receipt['check'], receipt['evidence_digest']])
        try:
            source_revision.record(case, report, context, changes, 'coding_update',
                                   pending_input=pending is not None)
            validate(case, report)
        except ValueError:
            return None
        return report
    except _ReadAll:
        if protected is not None:
            audit, check, paths = protected
            held = joint_natural_entry.base(base, case, updated, audit)
            held['joint_entry'].update(disputed_premises=paths,
                unapproved_coding_check=check.model_dump(),
                attempts=[dict(reading=updated, audit=audit)],
                failure_details=[dict(kind='MODEL_SOURCE_MISMATCH',field=f['field'],reason=f['reason'])
                                 for f in audit['findings'] if f['verdict']!='MATCH'])
            return joint_natural_entry.stop(held, 'READING_RECHECK_REQUIRED','SOURCE_AUDIT_FAILED',
                'The code is clear, but the review disputed an earlier condition. No result was issued.'
                if case.get('response_language')=='en' else
                '编码已说明，复核对原研究条件仍有分歧，尚未计算。')
        if disputed is not None:
            audit, check = disputed
            held = joint_natural_entry.disputed_premise_stop(case, base, call, iv, updated, audit)
            if held is not None:
                held['joint_entry']['unapproved_coding_check'] = check.model_dump()
                return held
        return None
