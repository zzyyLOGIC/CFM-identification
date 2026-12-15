"""Shared boundary for a limited clarification of an audited source reading."""
from copy import deepcopy

from .compact_study import digest
from .joint_reading import binding, sources


VERSION = 'study-revision/1'
_RECEIPTS = ('coding_update', 'network_update')
_PRIOR_DECISIONS = ('proof', 'review_record', 'scientific_approval',
                    'estimation_handoff_allowed', 'independent_replay', 'production_admission')


class FullReadRequired(Exception):
    """A local update is insufficient. Restart from the sources, without approval."""


def reply_owner(case, ref, expected):
    """Resolve a reply ID or a fragment covering that entire nonempty reply.

    Only identity slots use this conversion. Original evidence retains its
    precise line reference; a line from a longer reply cannot stand in for it.
    """
    catalog = sources(case)
    if not isinstance(ref, str) or not ref or ref not in catalog:
        raise FullReadRequired()
    matches = []
    for sid in expected:
        body = catalog.get(sid, '')
        if not body.strip():
            continue
        # A separate source can have a fragment-like ID and identical text.
        # Only the actual line number of a one-line answer may alias the reply.
        line = 1 + len(body) - len(body.lstrip('\n'))
        if ref == sid or (ref == f'{sid}#L{line}' and catalog[ref] == body.strip('\n')):
            matches.append(sid)
    if len(matches) != 1:
        raise FullReadRequired()
    return matches[0]


def base_report(case, seed, *, version, **extra):
    """Only carry the original answer for display. Rebind to the complete new input."""
    inputs = dict(question=case['business_question'],
                  sources=[(s['source_id'], s.get('label',''), s['text']) for s in case['sources']])
    return dict(version=version, draft=deepcopy(seed['draft']), draft_sha256=digest(seed['draft']),
                input_sha256=digest(inputs), checks=[], **extra)


def audited_update(case, revised, call, *, prepare, audit_stage, audit_request,
                   check_response, pending=None):
    """Run the ordinary planner with one revised candidate and one fresh full audit.

    A route owns its field semantics. The execution budget, unresolved-gap
    review, and rules for advancing belong here. Never reuse an audit for a
    different candidate. Transport failures must still reach normal recovery.
    """
    supplied = False
    checked = None

    def bounded_call(request, stage):
        nonlocal supplied, checked
        if stage == 'joint_source_read' and not supplied:
            supplied = True
            return deepcopy(revised)
        if not supplied:
            raise FullReadRequired()
        if stage in ('joint_gap_review', 'joint_audit_question_review') and pending is not None and checked is not None:
            return pending.consume(request, stage=stage, call=call)
        if stage != 'joint_source_audit' or checked is not None:
            raise FullReadRequired()
        request = audit_request(request)
        if pending is not None:
            request = pending.include(request, case, revised)
        response = deepcopy(call(request, audit_stage))
        if pending is not None:
            pending.receive(case, revised, response)
        checked = check_response(response)
        return response

    try:
        report = prepare(bounded_call)
        if not report or checked is None or any(report.get(k) for k in _PRIOR_DECISIONS):
            raise FullReadRequired()
        entry = report['joint_entry']
        if digest(entry['reading']) != digest(revised):
            raise FullReadRequired()
        if pending is not None:
            pending.verify(case, report)
        elif (entry['state'] != 'REVIEW_REQUIRED' or not report.get('condition_review')
              or report.get('clarification_questions')):
            raise FullReadRequired()
        return report, checked
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise FullReadRequired() from exc


def make_seed(version, case, report, handoff, reading, audit, **extra):
    """Freeze only reviewed facts, never a prior decision or downstream result."""
    if (report['joint_entry'].get('state') != 'NEEDS_INPUT'
            or any(report.get(k) for k in _PRIOR_DECISIONS)
            or not report.get('draft') or digest(report['draft']) != report['draft_sha256']):
        raise ValueError('PREVIOUS_REVIEW_NOT_REUSABLE')
    seed = dict(version=version, case_digest=digest(case), context_digest=digest(handoff),
                draft=report['draft'], reading=reading, audit=audit, **extra)
    return deepcopy(dict(seed, binding=digest(seed)))


def validate_seed(case, context, seed, version):
    if (seed['version'] != version or seed['case_digest'] != digest(case)
            or seed['context_digest'] != digest(context)
            or seed['binding'] != digest({k:v for k,v in seed.items() if k != 'binding'})):
        raise ValueError('REPLY_SEED_CHANGED')


def _adapter(previous, entry, selection):
    """Return the source contract and its target field, never a solver decision."""
    from . import (iv_source_reading, joint_reading, local_bundle_reading,
                   network_existing_reading, network_source_route, observational_effect_source)

    # Policy and mean models can preserve audited intent, but their assignment
    # laws and restrictions still require a complete reading after every reply.
    contracts = {
        local_bundle_reading.FAMILY: (local_bundle_reading, 'targets', (local_bundle_reading.FAMILY,)),
        observational_effect_source.FAMILY: (observational_effect_source, 'facts.target',
                                              (observational_effect_source.FAMILY,)),
        'BINARY_IV': (iv_source_reading, 'target', ('BINARY_IV_SOURCE',)),
        'DAG_JOINT': (joint_reading, 'dag_target', ('DAG_SINGLE_SOURCE','DAG_JOINT_ID','DAG_EVENT_CONTRAST')),
        'NETWORK_FINITE_POLICY': (network_existing_reading, 'target',
                                  ('NETWORK_FINITE_POLICY','RANDOMIZED_WHOLE_ASSIGNMENT','NETWORK_RESPONSIVE_BOUNDS')),
        'NETWORK_OBSERVATIONAL_POLICY': (network_existing_reading, 'target',
                                         ('NETWORK_OBSERVATIONAL_POLICY','NETWORK_OBSERVATIONAL_BOUNDS')),
        'NETWORK_JOINT_MEANS': (joint_reading, 'network_target', ('FINITE_MEAN_JOINT','NETWORK_MEAN_OUTER')),
    }
    family = entry['reading']['family']['value']
    reader, target_key, operations = contracts[family]
    operation = entry.get('operation')
    scope = selection.get('source_scope')
    if scope is not None:
        scope = network_source_route.check(previous, scope)
        if selection.get('reader') != family or network_source_route.select(scope) != family:
            raise ValueError('INCONSISTENT_READER_SCOPE')
    if operation is None:
        # A source audit can stop before the planner chooses an operation.
        if (entry['state'] != 'NEEDS_INPUT' or entry.get('reason_code') != 'SOURCE_AMBIGUITY'
                or not scope):
            raise ValueError('READER_NOT_ESTABLISHED')
    elif operation not in operations:
        raise ValueError('UNRELATED_READER_OPERATION')
    return reader, target_key, scope


def _intent(reading, key, findings):
    targets = [f for f in findings if f['field'] == key or f['field'].startswith(key + '.')]
    if (not targets or any(f['verdict'] != 'MATCH' for f in targets)
            or any(f['verdict'] != 'MATCH' for f in findings
                   if f['field'] in ('target_scope_crosscheck','family'))):
        raise ValueError('PREVIOUS_TARGET_NOT_VERIFIED')
    if key == 'facts.target':
        facts = reading['facts']
        return facts['target'], facts['study'], facts['conditioning']
    target = reading[key] if key == 'targets' else reading[key]['value']
    study = (reading.get('study') or reading.get('graph') or {}).get('value')
    return target, study, None


def continuation(case, previous_case, report, *, guarded_updates=False):
    """Recover the verified question only for an unchanged study plus new text.

    Unrecognized, edited and stale records are read again from original sources.
    No prior assumption decision, proof or estimator receipt is passed along.
    """
    from . import coding_clarification, network_clarification, local_bundle_reading

    if not previous_case or not report or not report.get('clarification_questions'):
        return None
    try:
        entry = report['joint_entry']
        # A reply about which act is intended may change the estimand and
        # the relevant population. Never lock in the prior proposed target.
        if entry.get('intervention_alignment',{}).get('status') not in (None,'ALIGNED'):
            return None
        # A question may have been authorized while the outcome itself
        # was disputed. Do not bind the next read to that rejected study.
        if any(f.get('verdict')=='READING_ERROR' for f in (entry.get('audit') or {}).get('findings',[])):
            return None
        previous_digest = digest(previous_case)
        added = case['sources'][len(previous_case['sources']):]
        ids = [s['source_id'] for s in added]
        _split_sources(case, ids, previous_digest, user_only=False)
        if entry['case_sha256'] != previous_digest:
            return None
        validate(previous_case, report)
        coding_clarification.validate(previous_case, report)
        if 'network_update' in report:
            network_clarification.validate(previous_case, report)
        reader, key, scope = _adapter(previous_case, entry, report.get('reader_selection') or {})
        reading = reader.inspect(previous_case, entry['reading'])
        audit = reader.check_audit(previous_case, reading, entry['audit'])
        target, study, conditioning = _intent(reading, key, audit['findings'])
        if not target:
            return None
        handoff = deepcopy(dict(previous_case_sha256=previous_digest,
            previous_reading_binding=reader.binding(previous_case, reading),
            source_scope=scope, target=target, study=study, conditioning=conditioning,
            previous_operation=entry.get('operation'), questions=report['clarification_questions'],
            reply_source_ids=ids, scientific_approval=False))
        if reader is local_bundle_reading:
            network_clarification.attach_seed(case, report, reading, audit, handoff, enabled=guarded_updates)
        elif entry.get('operation') in (coding_clarification.IV, coding_clarification.DAG):
            coding_clarification.attach_seed(case, report, reading, audit, handoff, enabled=guarded_updates)
        return handoff
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


def resume(case, handoff, call, *, network, enabled):
    """Choose at most one bounded update. Keep local history out of model prompts.

    A stale or ambiguous seed invalidates even the hint about the prior target.
    A verified seed whose reply does more than fill its gap may still supply
    historical context to a full new reading. Transport errors propagate.
    """
    from . import coding_clarification, network_clarification

    routes = {'coding_seed': coding_clarification, 'local_update_seed': network_clarification}
    if not isinstance(handoff, dict):
        return None, None
    context = dict(handoff)
    keys = [key for key in routes if key in context]
    if not keys:
        if (set(context) != {'previous_case_sha256', 'previous_reading_binding', 'source_scope',
                             'target', 'study', 'conditioning', 'previous_operation', 'questions',
                             'reply_source_ids', 'scientific_approval'}
                or context['scientific_approval'] is not False or not context['questions']):
            return None, None
        try:
            _split_sources(case, context['reply_source_ids'], context['previous_case_sha256'], user_only=False)
        except (KeyError, AttributeError, TypeError, IndexError, ValueError):
            return None, None
        return context, None
    if len(keys) != 1:
        return None, None
    key = keys[0]
    seed = context.pop(key)
    try:
        split_replies(case, context)
        validate_seed(case, context, seed, routes[key].VERSION)
    except (KeyError, AttributeError, TypeError, IndexError, ValueError):
        return None, None
    if not enabled:
        return context, None
    if key == 'local_update_seed':
        manifest = network.manifest() if hasattr(network, 'manifest') else network
        if digest(manifest) != digest(seed.get('manifest')):
            return None, None
        return context, network_clarification.resume(case, context, seed, network, call)
    if network is not None:
        return None, None
    return context, coding_clarification.resume(case, context, seed, call)


def split_replies(case, handoff):
    """Recover the exact earlier study. No approval or edited file may travel with a reply."""
    ids = handoff['reply_source_ids']
    if len(ids) > len(handoff['questions']) or handoff['scientific_approval'] is not False:
        raise ValueError('REPLY_SCOPE_CHANGED')
    return _split_sources(case, ids, handoff['previous_case_sha256'])


def _split_sources(case, ids, previous_digest, *, user_only=True):
    if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)) or len(ids) > len(case['sources']):
        raise ValueError('REPLY_SCOPE_CHANGED')
    previous = dict(case, sources=case['sources'][:-len(ids)])
    replies = case['sources'][-len(ids):]
    if (digest(previous) != previous_digest
            or [s['source_id'] for s in replies] != ids
            or set(ids).intersection(sources(previous))
            or not all(s['kind'] == 'OTHER' and isinstance(s['source_id'], str) and s['source_id'].strip()
                       and (not user_only or s['source_id'].startswith('user_reply_'))
                       and s['text'].strip() for s in replies)):
        raise ValueError('REPLY_SOURCE_CHANGED')
    return previous, replies


def check_revision(prior, revised, allowed):
    """Reject any change outside exact, route-owned paths, including missing keys.

    Callers still validate the content at each allowed path and commission
    an independent audit of the full new study. This grants no approval.
    """
    protected = {'conditions', 'constraints', 'mean_orders', 'given_probabilities',
                 'targets', 'network', 'exposure'}
    if any(not path or path[0] in protected
           or (path[0] == 'target' and path != ('target', 'value', 'event')) for path in allowed):
        raise ValueError('PROTECTED_SOURCE_FIELD')

    def masked(reading):
        copy = deepcopy(reading)
        for path in allowed:
            container = copy
            for part in path[:-1]:
                if not isinstance(container, dict):
                    break
                container = container.get(part)
            else:
                if isinstance(container, dict):
                    container.pop(path[-1], None)
        return digest(copy)

    if masked(prior) != masked(revised):
        raise ValueError('REPLY_CHANGED_OTHER_FIELDS')

    # Restore the old reading on replay without duplicating the whole graph,
    # observations or prior report. Missing keys stay distinct from null.
    changes = []
    for path in sorted(allowed):
        old, new = prior, revised
        for part in path[:-1]:
            old, new = old.get(part), new.get(part)
            if not isinstance(old, dict) or not isinstance(new, dict):
                break
        else:
            k = path[-1]
            if (k in old) != (k in new) or digest(old.get(k)) != digest(new.get(k)):
                change = dict(path=list(path))
                if k in old:
                    change['before'] = deepcopy(old[k])
                changes.append(change)
    return changes


def bind_review(report):
    """Extend a freshly built review, preserving the format of earlier reviews."""
    if 'study_revision' in report:
        sheet = report['condition_review']
        fingerprint = digest(report['study_revision'])
        sheet['study_revision_sha256'] = fingerprint
        sheet['binding'] = digest([VERSION, sheet['binding'], fingerprint])


def _pending_digest(report):
    """Pin a question-only checkpoint. It carries no authority to execute."""
    entry = report['joint_entry']
    if (entry.get('state') != 'NEEDS_INPUT' or entry.get('reason_code') != 'SOURCE_AMBIGUITY'
            or report.get('condition_review') is not None or not report.get('clarification_questions')
            or report.get('decision') != 'WITHHELD' or report.get('backend_called')
            or any(report.get(k) for k in _PRIOR_DECISIONS)):
        raise ValueError('REVISION_NOT_PENDING_INPUT')
    return digest([entry['reason_code'], entry['audit'], entry['input_diagnostics'],
                   entry['gap_reviews'], report['clarification_questions']])


def record(case, report, context, changes, receipt_key, *, pending_input=False):
    """Bind the audited delta to this decision. Never put the reverse patch in a prompt."""
    entry = report['joint_entry']
    if ((not pending_input and entry.get('state') != 'REVIEW_REQUIRED')
            or any(report.get(k) for k in _PRIOR_DECISIONS)
            or not changes or 'study_revision' in report):
        raise ValueError('REVISION_NOT_PENDING_REVIEW')
    report['study_revision'] = dict(
        version=VERSION, receipt=receipt_key, receipt_sha256=digest(report[receipt_key]),
        previous_case_sha256=context['previous_case_sha256'],
        previous_reading_binding=context['previous_reading_binding'],
        reply_source_ids=list(context['reply_source_ids']), operation=entry['operation'],
        case_sha256=digest(case), reading_binding=binding(case, entry['reading']),
        changes=changes)
    if pending_input:
        report['study_revision']['pending_questions_sha256'] = _pending_digest(report)
        entry['pending_revision_sha256'] = digest(report['study_revision'])
    else:
        bind_review(report)
    validate(case, report)


def validate(case, report):
    """Reconstruct both endpoints before confirmation and on certificate replay."""
    sheet = report.get('condition_review') or {}
    receipts = [k for k in _RECEIPTS if k in report]
    try:
        if ('study_revision' not in report and 'study_revision_sha256' not in sheet
                and 'pending_revision_sha256' not in (report.get('joint_entry') or {})
                and not any('revision_version' in report[k] for k in receipts)):
            return  # Legacy records retain their original route-specific checks.
        rev = report['study_revision']
        entry = report['joint_entry']
        if receipts != [rev['receipt']]:
            raise ValueError
        receipt = report[rev['receipt']]
        if 'pending_questions_sha256' in rev:
            if (rev['pending_questions_sha256'] != _pending_digest(report)
                    or entry['pending_revision_sha256'] != digest(rev)):
                raise ValueError
        elif ('pending_revision_sha256' in entry or sheet['study_revision_sha256'] != digest(rev)):
            raise ValueError
        if (rev['version'] != VERSION or receipt['revision_version'] != VERSION
                or not rev['changes'] or rev['receipt_sha256'] != digest(receipt)
                or rev['operation'] != entry['operation'] or rev['case_sha256'] != digest(case)
                or rev['reading_binding'] != binding(case, entry['reading'])
                or receipt['previous_case_sha256'] != rev['previous_case_sha256']
                or receipt['previous_reading_binding'] != rev['previous_reading_binding']):
            raise ValueError
        previous, replies = _split_sources(case, rev['reply_source_ids'], rev['previous_case_sha256'])
        prior = deepcopy(entry['reading'])
        for change in rev['changes']:
            path = tuple(change['path'])
            field = prior
            for part in path[:-1]:
                field = field[part]
            if 'before' in change:
                field[path[-1]] = deepcopy(change['before'])
            else:
                del field[path[-1]]
        if binding(previous, prior) != rev['previous_reading_binding']:
            raise ValueError
        # A patch cannot authorize its own fields. Derive the allowable changes
        # again from the old reading, reply and the original route contract.
        from . import coding_clarification, network_clarification
        adapter = {'coding_update': coding_clarification, 'network_update': network_clarification}
        expected = adapter[rev['receipt']].reconstruct_changes(prior, entry['reading'], replies, receipt)
        if digest(expected) != digest(rev['changes']):
            raise ValueError
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, FullReadRequired) as exc:
        raise ValueError('STUDY_REVISION_CHANGED') from exc
