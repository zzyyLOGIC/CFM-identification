"""Reuse reviewed local network questions when only design or observation facts were missing.

The previous draft is historical. Only an append-only reply can fill a missing
design or specify the records that will be available. The ordinary reader's
full source audit, planner, user decisions and certificate checks still apply.
"""
from copy import deepcopy
import json
import os
from typing import Literal

from pydantic import Field, StrictBool

from . import joint_reading as source, local_bundle_reading as local, network_source_route as route
from .compact_study import digest
from .joint_reading import Claim, Design, Strict
from . import clarification_gaps, network_evidence, source_revision
from .source_revision import check_revision, split_replies
from .observed_records import open_record_facts, TreatmentRecord
from . import network_reply_dependencies as dependencies, local_mean_scope

VERSION = 'local-network-clarification/2'
Timing = Literal['PLANNED', 'RECORDED', 'UNRESOLVED', 'NOT_UPDATED']
TRIAL_ENV = 'CFM_ID_TRIAL_NETWORK_FOLLOWUP'


class RecordFact(Strict):
    field: str
    fact: Claim[StrictBool]


class Update(Strict):
    binding: str
    disposition: Literal['FILL_GAPS_ONLY', 'FULL_READ_REQUIRED']
    scope: route.Scope | None
    design: Claim[Design] | None
    information: list[Claim[local.Information]] | None
    record_timing: Timing
    record_facts: list[RecordFact] = Field(default_factory=list)
    attainable_sources: dict[str,str] = Field(default_factory=dict)


class IndependentCheck(Strict):
    reviewed_reply_ids: list[str]
    record_timing: Timing
    only_missing_design_or_records: StrictBool
    same_questions_population_weights_and_network: StrictBool
    no_premise_or_restriction_changed: StrictBool
    reason: str = Field(min_length=1)


_FullRead = source_revision.FullReadRequired

def _require(ok):
    if not ok:
        raise _FullRead()


def _replies(case, context):
    prior, replies = split_replies(case, context)
    return prior, [s['source_id'] for s in replies]


def _record_paths(reading):
    """Map writable, still unknown facts to the planner's actual questions."""
    from cfm_id.local_bundle_entry import factual_gaps
    gaps = factual_gaps(reading)
    return {path: question for path, question in open_record_facts(reading) if question in gaps}


def _record_delta(paths, touched):
    """Name an entire question only when all its missing facts were supplied.

    A partial reply records individual changes, leaving the unanswered group
    open. Recompute the same names on replay from the actual before/after pair.
    """
    still_open = {group for path, group in paths.items() if path not in touched}
    return list(dict.fromkeys(path if group in still_open else group
                              for path, group in paths.items() if path in touched))


def _records(fields):
    return any(f == 'information' or f.startswith('information.') for f in fields)


def _open_fields(reading):
    result = []
    if reading['design']['value'] is None:
        result.append('design')
    info = reading['information']
    if not info or all(i['value']['availability'] == 'UNKNOWN' and
                       i['value']['operator'] == 'UNKNOWN' and not i['value']['outcome_nodes']
                       and not i['value']['arm_cells'] and i['value'].get('observation') is None
                       and i['value']['same_scope'] is None and i['value'].get('target_indices') is None
                       for i in info):
        result.append('information')
    else:
        result.extend(dict.fromkeys(_record_paths(reading).values()))
    return result


def _check_previous(case, context, reading, audit):
    scope = route.check(case, context['source_scope'])
    _require(route.select(scope) == local.FAMILY and reading['family']['value'] == local.FAMILY
             and reading['study']['value']['regime'] in ('UNKNOWN', 'EXPERIMENTAL')
             and context['previous_reading_binding'] == local.binding(case, reading)
             and context['target'] == reading['targets'] and context['study'] == reading['study']['value'])
    fields = _open_fields(reading)
    _require(fields and scope['mean_constraints']['value'] != 'DECLARED')
    _require(all(f['verdict'] == 'MATCH' or (f['verdict'] == 'NEEDS_CLARIFICATION'
                 and f['field'].split('.')[0] in fields) for f in audit['findings']))
    _require(not reading['remaining'] and all(c['status'] in ('UNKNOWN','ADOPTED') for c in reading['conditions']))
    return fields


def _proposed(reading, audit):
    from cfm_id import local_bundle_entry, joint_natural_entry
    return joint_natural_entry.merge_audited_gaps(
        reading, audit, local_bundle_entry.factual_gaps(reading))


def _reviewed_fields(previous, reading, audit, entry, questions, fields):
    """A partial reply needs an independently checked one-to-one field inventory."""
    proposed = _proposed(reading, audit)
    _require(set(proposed) == set(fields))
    return clarification_gaps.reviewed_questions(previous, reading, proposed, entry, questions,audit=audit)


def attach_seed(case, report, reading, audit, handoff, *, enabled=False):
    # Select the protocol at revision time only. An explicit 0 disables it.
    if os.environ.get(TRIAL_ENV, '1' if enabled else '0') != '1':
        return
    entry = report['joint_entry']
    if entry.get('state') != 'NEEDS_INPUT' or entry.get('reason_code') not in ('SOURCE_AMBIGUITY', 'LOCAL_INPUT_REQUIRED'):
        return
    try:
        previous, _ = _replies(case, handoff)
        _require(report['reader_selection']['reader'] == local.FAMILY
                 and entry.get('operation') in (None, local.FAMILY))
        fields = _check_previous(previous, handoff, reading, audit)
        _require(all(k in fields or k.split('.')[0] in fields for k in entry.get('missing_fields', [])))
        checked = local.check_audit_current(previous, reading, audit)
        extra = {}
        if any('.observation' in field for field in fields) or (len(fields) > 1 and entry.get('gap_reviews')):
            _reviewed_fields(previous, reading, checked, entry, handoff['questions'], fields)
            extra['open_review'] = {k:entry[k] for k in
                                    ('state', 'reason_code', 'input_diagnostics', 'gap_reviews')}
        handoff['local_update_seed'] = source_revision.make_seed(
            VERSION, case, report, handoff, reading, audit,
            manifest=report.get('network_manifest'), direct_version=report['version'],
            scope_binding=route.binding(case), **extra)
    except (ValueError, TypeError, KeyError, IndexError, _FullRead):
        return


def _read_request(case, context, seed, fields):
    from .source_interpretation import premise_checks
    from .source_field_repair import _reachable_definitions
    schema = Update.model_json_schema()
    source.fragment_citation_schema(schema, case)
    scope = schema['$defs']['Scope']
    if 'design' in fields:
        network_evidence.offer_repeated_fields(schema, include_information=False)
        ref = scope['properties']['assignment']['$ref'].split('/')[-1]
        props = schema['$defs'][ref]['properties']
        props['evidence'] = dict(anyOf=[props['evidence'], dict(type='string', const='USE_DESIGN_EVIDENCE')],
            description='For a design update cite the reply and the original assignment rule. '
                        'Use USE_DESIGN_EVIDENCE to refer to those same citations in design.evidence.')
    scope['required'].extend(('local_scope', 'policy_information', 'target_changed_by_reply'))
    if 'scope_binding' in seed:
        # The outer digest commits to both the previous reading and the
        # current case's route digest. No second transcription is needed.
        _require(seed['scope_binding'] == route.binding(case))
        scope['properties'].pop('binding')
        scope['required'].remove('binding')
        binding_rule = 'Copy binding exactly once at the root. Do not add a binding inside scope. '
    else:
        scope['properties']['binding']['const'] = route.binding(case)
        binding_rule = 'Use scope_binding for scope.binding and binding at the root. '
    schema['properties']['binding']['const'] = seed['binding']
    # A reply cannot replace reviewed fields. Match the schema to _apply and
    # omit definitions reachable only through a field that must stay null.
    for name in ('design', 'information'):
        if name not in fields:
            schema['properties'][name] = dict(type='null')
    record_paths = _record_paths(seed['reading'])
    if record_paths:
        schema['$defs']['RecordFact']['properties']['field']['enum'] = list(record_paths)
    else:
        schema['properties'].pop('record_facts')
    choices=dependencies.offered_references(seed['reading']) if 'design' in fields else {}
    if choices:
        schema['properties']['attainable_sources']=dict(type='object',additionalProperties=False,
            properties={k:dict(type='string',enum=refs) for k,refs in choices.items()},
            description='For a design reply only, name the original citations for sources that '
                        'explicitly give every attainable mean. Otherwise return {}. '+local_mean_scope.RULE)
    else:
        schema['properties'].pop('attainable_sources')
    schema['$defs'] = _reachable_definitions(schema['properties'], schema['$defs'])
    prior = seed['reading']
    body = dict(binding=seed['binding'], scope_binding=route.binding(case),
                source_catalog=source.sources(case), source_descriptions=source.source_descriptions(case),
                reply_source_ids=context['reply_source_ids'], missing_fields=fields,
                condition_meanings=premise_checks(local.CONDITION_CODES),
                prior_context_not_evidence=dict(questions=context['questions'], study=context['study'],
                    targets=context['target'], nodes=prior['network']['value']['nodes'],
                    exposure=prior['exposure']['value'], previous_design=prior['design'],
                    previous_information=prior['information'], premises=prior['conditions']),
                output_schema=schema)
    if 'scope_binding' in seed:
        body.pop('scope_binding')
    fill_rule = 'Fill exactly the listed missing_fields. '
    if 'open_review' in seed:
        body['questions_by_field'] = {f['field']:f['question'] for f in seed['open_review']['input_diagnostics']}
        fill_rule = ('Fill only the missing_fields actually answered by the reply, irrespective of question '
                     'order. If the reply answers just one, leave the unanswered field null. Do not infer '
                     'the allocation from a record or vice versa. If neither is answered use FULL_READ_REQUIRED. ')
    if record_paths:
        body['question_for_record_field'] = record_paths
        fill_rule += ('For existing records leave information null. In record_facts give only the '
                      'listed unknown attributes explicitly answered, with verbatim reply evidence. '
                      'Use [] and NOT_UPDATED for a design-only reply. For record changes use '
                      'RECORDED for observations or PLANNED for future collection. Each fact requires its own '
                      'evidence. Do not copy records or infer their coverage from a draw. ')
    return dict(user_prompt=json.dumps(body, ensure_ascii=False), system_prompt=(
        'Return JSON only. Independently classify the actual assignment and target in scope using all '
        'sources. ' + binding_rule + 'Check every reply, '
        'including multiple answers to the same question. A question label is not evidence. '
        'FILL_GAPS_ONLY is reserved for a reply that only supplies missing assignment or record coverage '
        'facts. If it modifies existing facts, a target, its population, weights, timing, treatment, '
        'exposure, premises, restrictions, adds other information or is uncertain, use FULL_READ_REQUIRED '
        'with null scope, design and information. Never infer a scientific approval from a lottery. '
        'For FILL_GAPS_ONLY cite EVERY reply in scope.target_changed_by_reply. ' + fill_rule +
        'Use null for all other fields outside scope. Each new design and information '
        'claim must cite its supporting reply fragments as well as any relevant original evidence. '
        'For design updates, scope.assignment.evidence must also cite the reply even if it '
        'only gives a parameter. Use "USE_DESIGN_EVIDENCE" to avoid copying the same citations. '
        'Return finite observations as FINITE_SAMPLE with observation details. Never upgrade a plan or '
        'sample to exact population information. A future recording plan is not realized data.\n'
        'For record_timing use PLANNED for future data, RECORDED only for existing observations, '
        'UNRESOLVED if unclear or mixed and NOT_UPDATED if information is not supplied in this reply.\n'
        + route.RULES + '\n' + local.contract()))


def _ids(evidence):
    return {e['source_id'].split('#L')[0] for e in evidence}


def _fact_slot(record, key):
    obs = record['value']['observation']
    if key.startswith('treatment_record.'):
        return obs['treatment_record'], key.split('.')[1]
    return obs, key


def _fill_fact(record, key, value):
    slot, name = _fact_slot(record, key)
    _require(slot[name] is None and type(value) is bool)
    slot[name] = value
    if key.startswith('treatment_record.'):
        obs = record['value']['observation']
        obs['treatment_matches_definition'] = TreatmentRecord.model_validate(slot).decision()


def _apply_facts(prior, revised, facts, reply_ids):
    """Use existing records in place. The model cannot replace a roster or scope."""
    paths = _record_paths(prior)
    seen = set()
    for patch in facts:
        path = patch.field
        _require(path in paths and path not in seen)
        seen.add(path)
        _, index, _, key = path.split('.', 3)
        dst = revised['information'][int(index)]
        evidence = patch.fact.model_dump(mode='json')['evidence']
        _require(_ids(evidence).intersection(reply_ids))
        _fill_fact(dst, key, patch.fact.value)
        dst['evidence'].extend(e for e in evidence if e not in dst['evidence'])
    return _record_delta(paths, seen)


def _check_facts(prior, revised, filled, reply_ids):
    """Reconstruct the only permitted record changes, also on certificate replay."""
    paths = _record_paths(prior)
    records = deepcopy(prior['information'])
    touched = set()
    for path, question in paths.items():
        if question not in filled and path not in filled:
            continue
        _, index, _, key = path.split('.', 3)
        src, dst = revised['information'][int(index)], records[int(index)]
        slot, name = _fact_slot(src, key)
        val = slot[name]
        if val is None:
            continue
        _fill_fact(dst, key, val)
        refs = src['evidence']
        _require(refs[:len(dst['evidence'])] == dst['evidence']
                 and _ids(refs).intersection(reply_ids))
        dst['evidence'] = refs
        touched.add(path)
    _require(set(_record_delta(paths, touched)) == {f for f in filled if f.startswith('information.')}
             and digest(revised['information']) == digest(records))


def _apply(case, context, seed, fields, reply_ids, raw):
    if 'design' in fields and isinstance(raw, dict) and isinstance(raw.get('design'), dict):
        raw = deepcopy(raw)
        assignment = raw['scope'].get('assignment') if isinstance(raw.get('scope'), dict) else None
        if isinstance(assignment, dict) and assignment.get('evidence') == 'USE_DESIGN_EVIDENCE':
            _require(isinstance(raw['design'].get('evidence'), list))
            assignment['evidence'] = deepcopy(raw['design']['evidence'])
        for kind, claim in network_evidence.repeated_fields(raw, ['propensities']):
            network_evidence.expand_repeated(kind, claim, seed['reading']['network']['value']['nodes'], ())
    if 'scope_binding' in seed and isinstance(raw, dict) and isinstance(raw.get('scope'), dict):
        _require(seed['scope_binding'] == route.binding(case) and raw.get('binding') == seed['binding'])
        # Expand a protocol reference only. Never overwrite a received digest,
        # scope decision, citation, design, or any other research field.
        if 'binding' not in raw['scope']:
            raw = dict(raw, scope=dict(raw['scope'], binding=seed['scope_binding']))
    update = Update.model_validate_json(json.dumps(raw, allow_nan=False), strict=True)
    _require(update.binding == seed['binding'] and update.disposition == 'FILL_GAPS_ONLY' and update.scope)
    scope = route.check(case, update.scope.model_dump(mode='json'), context)
    previous = context['source_scope']
    _require(scope['target_changed_by_reply']['value'] is False and
             set(reply_ids) <= _ids(scope['target_changed_by_reply']['evidence'])
             and route.select(scope) == local.FAMILY
             and scope['mean_constraints']['value'] != 'DECLARED')
    if 'design' in fields and update.design is None:
        _require('open_review' in seed and scope['assignment']['value'] == previous['assignment']['value'])
    else:
        _require(scope['assignment']['value'] == 'RANDOMIZED')
    for field in ('single_question', 'target', 'local_scope'):
        old = (previous.get(field) or {}).get('value')
        _require(old in (None, 'UNKNOWN') or old == (scope.get(field) or {}).get('value'))
    revised = deepcopy(seed['reading'])
    filled = [k for k in ('design', 'information') if getattr(update,k) is not None]
    if update.record_facts:
        _require(update.information is None and update.record_timing in ('PLANNED','RECORDED'))
        filled.extend(_apply_facts(seed['reading'], revised, update.record_facts, reply_ids))
    paths = _record_paths(seed['reading']) if update.record_facts else {}
    _require(filled and all(paths.get(f,f) in fields for f in filled)
             and (filled == fields or 'open_review' in seed))
    claims = []
    if update.design is not None:
        revised['design'] = update.design.model_dump(mode='json')
        claims.append(revised['design'])
        _require(_ids(scope['assignment']['evidence']).intersection(reply_ids))
        study = revised['study']
        if study['value']['regime'] == 'UNKNOWN':
            study['value']['regime'] = 'EXPERIMENTAL'
            study['evidence'].extend(deepcopy(scope['assignment']['evidence']))
    if update.information is not None:
        _require(update.record_timing in ('PLANNED','RECORDED'))
        _require(update.information and all(i.value.operator == i.value.availability == 'FINITE_SAMPLE'
                                           and i.value.observation is not None for i in update.information))
        revised['information'] = [i.model_dump(mode='json') for i in update.information]
        claims.extend(revised['information'])
    elif update.record_facts:
        claims.extend(p.fact.model_dump(mode='json') for p in update.record_facts)
    else:
        _require(update.record_timing == 'NOT_UPDATED')
    cited = [_ids(v['evidence']).intersection(reply_ids) for v in claims]
    _require(all(cited) and set(reply_ids) == set().union(*cited))
    # Existing summaries may describe gaps in the initial submission. Preserve
    # that history and date it explicitly. Copy only the actual user replies,
    # never an inferred date, consent, completed observation or population law.
    prefix = 'At initial submission, before the reply: '
    for note in revised['material_notes']:
        if (not note['statement'].startswith(prefix)
                and not any(ref.startswith('user_reply_') for ref in _ids(note['evidence']))):
            note['statement'] = prefix + note['statement']
    if _records(filled):
        record_ids = set().union(*(_ids(i['evidence']) for i in revised['information']))
        for reply in case['sources'][-len(reply_ids):]:
            if reply['source_id'] in record_ids:
                revised['material_notes'].append(dict(kind='DATA_DESCRIPTION',
                    statement=reply['text'], evidence=[dict(source_id=reply['source_id'],quote=reply['text'])]))
    dependencies.select_references(seed['reading'],revised,update.attainable_sources)
    checked = local.inspect(case, revised)
    dependencies.project(seed['reading'],checked,reply_ids,update.record_timing)
    changes = _changes(seed['reading'], checked, filled, reply_ids, timing=update.record_timing)
    return checked, scope, update.record_timing, changes, filled


def _changes(prior, revised, filled, reply_ids=(), *, timing=None):
    opened = set(_open_fields(prior))
    _require(filled and len(set(filled)) == len(filled)
             and set(filled) <= opened.union(_record_paths(prior)))
    derived=[]
    if timing is not None:
        revised,derived=dependencies.changes(prior,revised,filled,reply_ids,timing)
    allowed = {(name,) for name in filled if '.' not in name} | {('material_notes',)}
    if any(f.startswith('information.') for f in filled):
        _check_facts(prior, revised, filled, reply_ids)
        allowed.add(('information',))
    if 'design' in filled and prior['study']['value']['regime'] == 'UNKNOWN':
        _require(revised['study']['value']['regime'] == 'EXPERIMENTAL')
        allowed.update({('study', 'value', 'regime'), ('study', 'evidence')})
    _require(set(_open_fields(revised)) == opened - set(filled))
    return check_revision(prior, revised, allowed)+derived


def reconstruct_changes(prior, revised, replies, receipt):
    """Replay grants access only to design or records that were actually missing."""
    _require(receipt['reply_source_ids'] == [s['source_id'] for s in replies]
             and prior['family']['value'] == local.FAMILY)
    changes=_changes(prior,revised,receipt['fields'],receipt['reply_source_ids'],
                     timing=receipt['record_timing'] if 'dependent_fields' in receipt else None)
    _require(dependencies.review_fields(changes)==receipt.get('dependent_fields',[]))
    return changes


def _audit_request(request, context, scope, fields, dependent=()):
    request = route.scoped_audit(request, scope, context)
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    schema['properties']['reply_check'] = IndependentCheck.model_json_schema()
    schema['required'].append('reply_check')
    body['updated_fields'] = fields
    if dependent:
        body['dependent_fields_for_independent_review']=dependent
        request=dict(request,system_prompt=request['system_prompt']+"""
Review each dependent field anew. A complete same-round pairing of records alone is
PAIRED_RECORDS, not a decision to adopt consistency. Verify the reply citation and
the outcome definition. If the reply also explicitly asserts consistency or changes
any premise, flag the change. For computed indices require the original source to
supply every attainable mean. A lottery only describes what can occur.
""")
    body['reply_source_ids'] = context['reply_source_ids']
    return dict(request, user_prompt=json.dumps(body, ensure_ascii=False),
                system_prompt=request['system_prompt'] + """
Independently review the complete original sources AND each new reply. Return the normal full
audit and reply_check. Confirm that the replies only fill previously missing assignment rules or
record coverage. Check all targets, population, weights, comparison direction, timing, exposure,
network, scientific declarations and restrictions. A change or conflict in ANY of these must be
flagged even if it does not affect the formula. A stated lottery is not permission to accept a
scientific premise. Keep unknowns unknown. Distinguish future recording plans from observations
already collected and from population laws. Infer reply_check.record_timing independently from sources.
Use PLANNED for future data, RECORDED for existing data, UNRESOLVED if uncertain, NOT_UPDATED
for a design-only reply. A field under information.i.observation updates that record.
Notes dated before the reply describe the initial
submission only. A note citing an earlier reply still belongs to that reply. Check the historical notes and the current records against their respective
sources. Do not disregard a substantive conflict or change of scope. In findings for each updated field (design and/or
information.i), cite the actual supporting reply fragments. Do not use the prior context as evidence.""")


def _verify_check(check, ids, fields, audit, timing, pending_fields=()):
    _require(check.record_timing == timing and ((timing in ('PLANNED','RECORDED')) if _records(fields) else timing == 'NOT_UPDATED'))
    _require(check.only_missing_design_or_records and check.same_questions_population_weights_and_network
             and check.no_premise_or_restriction_changed and check.reason.strip()
             and sorted(check.reviewed_reply_ids) == sorted(ids))
    cited = set()
    required = {'.'.join(f.split('.')[:2]) for f in fields if f.startswith('information.')}
    for finding in audit['findings']:
        _require(finding['verdict'] == 'MATCH' or
                 (finding['verdict'] == 'NEEDS_CLARIFICATION' and finding['field'] in pending_fields))
        if finding['field'].split('.')[0] in fields or finding['field'] in required:
            refs = _ids(finding['evidence']).intersection(ids)
            _require(refs)
            cited.update(refs)
            required.discard(finding['field'])
    _require(not required and cited == set(ids))


def _evidence(case, report):
    entry = report['joint_entry']
    return digest([case, report['draft'], report.get('network_manifest'), report['reader_selection'],
                   entry['reading'], entry['audit']])


def validate(case, report):
    """Also bind the reviewed changes to the user decision on certificate replay."""
    try:
        receipt = report['network_update']
        entry = report['joint_entry']
        ids = receipt['reply_source_ids']
        pending = receipt.get('pending_fields', [])
        _require(receipt['version'] == VERSION and ids and entry['operation'] == local.FAMILY
                 and receipt['evidence_sha256'] == _evidence(case, report)
                 and receipt['previous_case_sha256'] == digest(dict(case, sources=case['sources'][:-len(ids)]))
                 and ids == [s['source_id'] for s in case['sources'][-len(ids):]])
        if pending:
            source_revision.validate(case, report)
            _require('pending_questions_sha256' in report['study_revision']
                     and not set(pending).intersection(receipt['fields'])
                     and pending==_open_fields(entry['reading']))
            _reviewed_fields(case,entry['reading'],entry['audit'],entry,report['clarification_questions'],pending)
        else:
            _require(digest(receipt) == report['condition_review']['network_update_sha256'])
        check = IndependentCheck.model_validate(receipt['check'], strict=True)
        _verify_check(check, ids, receipt['fields'], entry['audit'], receipt['record_timing'],pending)
        dependencies.verify(receipt.get('dependent_fields',[]),entry['reading'],entry['audit'])
    except (_FullRead, KeyError, IndexError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError('NETWORK_CLARIFICATION_EVIDENCE_CHANGED') from exc


def _unverified_draw(case, base, revised, response, check):
    """Hold a fully cited reply that fails the program's independent design check.

    Both the reader and reviewer already used the whole reply. Asking them
    to issue a fresh draft and repeat the exact claim cannot establish the
    missing source evidence. This path can only withhold a result.
    """
    from cfm_id import joint_natural_entry as flow
    from . import design_scope_audit
    try:
        audit = local.check_audit_current(case, revised, response)
        objections = [(f['field'], f['verdict']) for f in audit['findings'] if f['verdict'] != 'MATCH']
        scope = audit['design_scope']
        if (objections != [('design', 'READING_ERROR')]
                or scope['basis'] != 'EXPLICIT_JOINT_RULE' or scope['rule'] != 'INDEPENDENT_UNITS'
                or scope.get('assignment_table') or scope.get('missing_parameter')
                or design_scope_audit.KINDS.get(revised['design']['value']['kind']) != scope['rule']):
            return None
        # Incomplete quotations can still be repaired in the ordinary flow.
        finding = next(f for f in response['findings'] if f['field'] == 'design')
        for refs in (revised['design']['evidence'], scope['evidence'], finding['evidence']):
            ids = check.reviewed_reply_ids
            if {source_revision.reply_owner(case, ref['source_id'], ids) for ref in refs
                    if ref['source_id'].split('#L')[0] in ids} != set(ids):
                return None
        result = flow.base(base, case, revised, audit)
    except (_FullRead, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None
    result['joint_entry'].update(unapproved_network_check=check.model_dump(),
        attempts=[dict(reading=revised, audit=audit)],
        unresolved_source_findings=[f for f in audit['findings'] if f['verdict'] != 'MATCH'])
    return flow.stop(result, 'READING_RECHECK_REQUIRED', 'SOURCE_AUDIT_FAILED',
        'We could not verify that the draws were independent across units. No result was issued.'
        if case.get('response_language') == 'en' else '暂时无法核实各对象是否独立抽签，未计算结果。')


def resume(case, context, seed, network, call):
    """Read the reply, audit the revised study, then verify any remaining gap."""
    from cfm_id import local_bundle_entry as entry
    try:
        prior, ids = _replies(case, context)
        source_revision.validate_seed(case, context, seed, VERSION)
        if 'scope_binding' in seed:
            _require(seed['scope_binding'] == route.binding(case))
        manifest = network.manifest() if hasattr(network,'manifest') else network
        _require(digest(manifest) == digest(seed['manifest']))
        reading = local.inspect(prior, seed['reading'])
        audit = local.check_audit_current(prior, reading, seed['audit'])
        fields = _check_previous(prior, context, reading, audit)
        if 'open_review' in seed:
            _reviewed_fields(prior, reading, audit, seed['open_review'], context['questions'], fields)
    except (_FullRead, ValueError, KeyError, TypeError, IndexError):
        return None

    raw = call(_read_request(case, context, seed, fields), 'joint_network_update_read')
    try:
        revised, scope, timing, changes, filled = _apply(case, context, seed, fields, ids, raw)
        dependent=dependencies.review_fields(changes)
        remaining = [k for k in fields if k not in filled]
        pending = None
        if remaining:
            _require(remaining == _open_fields(revised))
            if 'design' in remaining:
                # Its question depends on the independent joint-assignment ruling.
                pending = clarification_gaps.AfterAuditGaps(remaining, _proposed)
            else:
                proposals = entry.preview_input_gaps(revised)
                _require(set(proposals) == set(remaining))
                pending = clarification_gaps.RemainingGaps(case, revised, proposals, whole_candidate=True)
    except (_FullRead, ValueError, KeyError, TypeError, IndexError):
        return None

    checked_design = None

    def check_response(audit):
        nonlocal checked_design
        check = IndependentCheck.model_validate(audit.pop('reply_check'), strict=True)
        check = check.model_copy(update={'reviewed_reply_ids':[
            source_revision.reply_owner(case, ref, ids) for ref in check.reviewed_reply_ids]})
        _verify_check(check, ids, filled, audit, timing, remaining)
        if not remaining and filled == ['design']:
            checked_design = (deepcopy(audit), check)
        return check

    base = source_revision.base_report(case, seed, version=seed['direct_version'],
        reader_selection=dict(reader=local.FAMILY, reason='INDEPENDENT_SOURCE_ATTRIBUTES',
                              source_scope=scope, attempts=[dict(scope=scope)], scientific_approval=False))
    if manifest is not None:
        base['network_manifest'] = deepcopy(manifest)
    try:
        report, check = source_revision.audited_update(
            case, revised, call, pending=pending, audit_stage='joint_network_update_audit',
            prepare=lambda bounded: entry.prepare(case, base, bounded),
            audit_request=lambda request: _audit_request(request, context, scope, filled,dependent),
            check_response=check_response)
        report['network_update'] = dict(version=VERSION, previous_case_sha256=context['previous_case_sha256'],
            revision_version=source_revision.VERSION,
            previous_reading_binding=context['previous_reading_binding'], reply_source_ids=ids,
            fields=filled, dependent_fields=dependent, record_timing=timing,
            check=check.model_dump(), evidence_sha256=_evidence(case, report))
        if pending is None:
            entry.bind_review(report)
        else:
            # A missing design can stop the auditor before the planner sets an operation.
            _require(report['joint_entry'].setdefault('operation',local.FAMILY) == local.FAMILY)
            report['network_update']['pending_fields'] = remaining
        try:
            source_revision.record(case, report, context, changes, 'network_update',
                                   pending_input=pending is not None)
            validate(case, report)
        except ValueError:
            return None
        return report
    except _FullRead:
        if checked_design is not None:
            return _unverified_draw(case, base, revised, *checked_design)
        return None
