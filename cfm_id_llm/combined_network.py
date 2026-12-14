"""File-backed local network reading with a separate source audit by default.

The scope and the proposed reading are untrusted. Existing readers, source
audit, scientific decisions and proof replay remain the only admission path.
"""
import json
import os

from . import local_bundle_reading as local
from . import network_file_binding as files
from . import network_source_route as route
from .information_semantics import without_repeated_roles


def mode():
    """Default to one scope + reading call. Only explicit 'both' can bundle gap checks.

    Set 'off' to use separate readers. Unrecognized overrides keep that fallback.
    """
    return os.environ.get('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')


def offer_local_reading(hints):
    """Only schedule the extra local schema speculatively when it may be useful.

    The independent source scope still selects the reader in either case. A bad
    draft hint can cost an extra read, but can never exclude a local question.
    """
    nonlocal_readers = {'NETWORK_FINITE_POLICY', 'NETWORK_JOINT_MEANS',
                        'NETWORK_OBSERVATIONAL_POLICY', 'NETWORK_OBSERVATIONAL_EFFECTS'}
    return not hints or not set(hints).issubset(nonlocal_readers)


def _embed(root, schema, prefix):
    """Embed a complete JSON Schema without sharing same-named definitions."""
    def relink(node):
        if isinstance(node, list):
            return [relink(item) for item in node]
        if not isinstance(node, dict):
            return node
        result = {key: relink(value) for key, value in node.items()}
        ref = result.get('$ref')
        if isinstance(ref, str) and ref.startswith('#/$defs/'):
            result['$ref'] = '#/$defs/' + prefix + ref[len('#/$defs/'):]
        return result

    inner = relink(schema)
    for name, definition in inner.pop('$defs', {}).items():
        key = prefix + name
        if key in root.setdefault('$defs', {}):
            raise ValueError('Duplicate embedded schema definition')
        root['$defs'][key] = definition
    return inner


def _merge_sources(primary, secondary):
    for name in ('source_catalog', 'source_descriptions'):
        if primary[name] != secondary.pop(name):
            raise ValueError('Cannot combine requests with different sources')


class InvalidLocalFile(ValueError):
    """Only the local reading failed. The independently checked scope remains valid."""

    def __init__(self, scope, error):
        super().__init__(str(error))
        self.verified_scope = scope


def read_scope_and_local(case, network, handoff, call):
    """Read once. Only the checked scope can select a downstream contract."""
    return read_scope_and_candidate(case, network, handoff, call, local, local.FAMILY)


def read_scope_and_candidate(case, network, handoff, call, reader, expected):
    """Offer a schema speculatively. The independently read scope has veto power."""
    scope_request = route.request(case, None, handoff)
    request, binding = files.prepare_claim_request(reader.request(case), network,
                                                   scope_binding=route.binding(case))
    body = json.loads(request['user_prompt'])
    shape = json.loads(scope_request['user_prompt'])
    _merge_sources(body, shape)
    schema = dict(type='object', additionalProperties=False, required=['scope', 'reading'])
    schema['properties'] = {
        'scope': _embed(schema, shape.pop('output_schema'), 'Scope_'),
        'reading': {'anyOf': [_embed(schema, body.pop('output_schema'), 'Local_'), {'type': 'null'}]},
    }
    body.update(shape, output_schema=schema)
    requirement = (
        'Only if scope.target.value is LOCAL_MEAN or LOCAL_CONTRAST and scope.assignment.value is '
        'RANDOMIZED or UNKNOWN, fill reading independently from the same sources. Otherwise reading must be null.'
        if reader is local else
        'Decide the scope from the original sources before considering the proposed reading schema. '
        'The schema may be unrelated to this problem. When it fits, fill reading from the same sources. '
        'If it cannot describe the original question, keep the correct scope and set reading to null. '
        'Never recast an effect, policy, allocation, restriction or information source to fit the schema.')
    request['system_prompt'] = '\n'.join((
        'Return one JSON object with exactly two keys: scope and reading. Use only the source materials.',
        'First fill scope using the following rules. Copy binding to scope.binding.',
        scope_request['system_prompt'],
        requirement,
        'Rules below apply inside reading only. Keep every missing fact unknown. Describe missing design '
        'or record details in the relevant fields, not as additional scientific premises. '
        'Preserve all source restrictions and their status. Use network_file_binding for file references.',
        without_repeated_roles(scope_request['system_prompt'], request['system_prompt']),
        'Keep three roles distinct: what the question intervenes on, what was assigned, and what was '
        'recorded. Use the requested intervention consistently in study, targets and exposure. Use '
        'design for the assignment process, and information for what the records measure. Do not '
        'substitute assignment for receipt or vice versa. If these differ, preserve the mismatch, '
        'all explicit refusals and unknowns. Do not infer compliance or change the question.',
        'Return the enclosing object with scope and reading, never a bare reading.',
    ))
    request['user_prompt'] = json.dumps(body, ensure_ascii=False, separators=(',', ':'))
    raw = call(request, 'joint_source_read')
    if not isinstance(raw, dict) or set(raw) != {'scope', 'reading'}:
        raise ValueError('NETWORK_COMBINED_RESPONSE_SHAPE')
    scope = route.check(case, raw['scope'], handoff)
    if route.select(scope) != expected or raw['reading'] is None:
        return scope, None
    try:
        return scope, files.expand_claim_answer(raw['reading'], binding,
                                                verified_scope_binding=scope['binding'])
    except files.NetworkFileError as exc:
        raise InvalidLocalFile(scope, exc) from exc


def _audit_with_questions(audit, body, gap_request):
    """Share only identical source materials, candidate and reading instructions."""
    from . import joint_reading

    task = json.loads(gap_request['user_prompt'])
    _merge_sources(body, task)
    if (task.pop('reading_contract') != body['reading_contract']
            or task.pop('candidate') != body['fields']['coverage']['candidate']):
        raise ValueError('Incompatible source audits')
    schema = body['output_schema']
    schema['properties']['gap_review'] = _embed(schema, task.pop('output_schema'), 'Gap_')
    schema['required'].append('gap_review')
    body['gap_task'] = task
    rules = gap_request['system_prompt']
    common = joint_reading.SOURCE_INTERPRETATION
    if common and common in audit['system_prompt']:
        rules = rules.replace(common, '')
    system = '\n'.join((
        audit['system_prompt'],
        'Complete the entire source audit as usual with input_binding. The suggested gaps below '
        'are not facts. Never presume MATCH, ignore an omission or skip a source finding.',
        'Additionally return gap_review as a separate field. The following rules apply only to '
        'gap_review. Use gap_task.binding for its binding and gap_task.gaps for gaps. '
        'The candidate (including any #/candidate input reference) is fields.coverage.candidate. '
        'Review all original sources yourself. Do not use a proposed question as evidence.',
        rules,
        'Distinguish missing documentation from records that measure a different variable. If '
        'the coding is known and the required variable is explicitly unavailable, do not ask for '
        'the same coding again. Report the incompatibility with its source. Do not assume that '
        'an unknown coding means an actual mismatch.',
        'One JSON object: all original audit fields plus gap_review. Keep both bindings distinct.',
    ))
    return dict(audit, system_prompt=system, user_prompt=json.dumps(body, ensure_ascii=False))


def with_gap_review(case, call, preview):
    """Co-review predictable gaps once. Only an identical next request can consume it.

    A new question raised by the auditor includes its own evidence and wording.
    Such questions still receive a separate check, as do corrections and retries.
    The ordinary reader and gap validators both run on their original objects.
    """
    from . import source_gap_review

    pending = None

    def send(request, stage):
        nonlocal pending
        cached, pending = pending, None
        if stage == 'joint_gap_review' and cached and request == cached[0]:
            return cached[1]
        if stage != 'joint_source_audit':
            return call(request, stage)
        body = json.loads(request['user_prompt'])
        candidate = body['fields']['coverage']['candidate']
        proposed = preview(candidate)
        if not proposed:
            return call(request, stage)
        gap_request = source_gap_review.request(
            case, candidate, proposed, reading_contract=body['reading_contract'])
        combined = _audit_with_questions(request, body, gap_request)
        answer = call(combined, stage)
        if not isinstance(answer, dict) or 'gap_review' not in answer:
            return answer
        audit = dict(answer)
        extra = audit.pop('gap_review')
        try:
            source_gap_review.check(case, candidate, proposed, extra)
        except (ValueError, KeyError, TypeError):
            # An invalid optional response must not suppress a required check.
            return audit
        pending = gap_request, extra
        return audit

    return send
