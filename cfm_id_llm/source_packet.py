"""Lossless transport for source reviews. No edits to the reading or its binding.

An audit has one complete candidate and a number of individually named checks.
They often quote the same candidate and the same source lines dozens of times.
Only encode identical values at known paths. Never resolve model output.
"""
from copy import deepcopy
import json

from .source_interpretation import RULES
from . import evidence_index


_REF = '$study_ref'
_LINE = '$source_line'
_DOC = '$document_lines'
_DOC_GUIDE = ('\nIn source_catalog, $document_lines gives the number of original lines. '
              'Read ID#L1 through ID#Ln in order for that document, with absent lines blank. '
              'Use the original line IDs and text as evidence. Never output this marker.')
_RULES = '[Use the identical source interpretation rules in the system instructions here.]'
_STAGES = ('joint_source_', 'joint_audit_', 'joint_gap_review',
           'joint_network_update_', 'joint_code_', 'network_source_route')
_SECTIONS = ('fields', 'candidate', 'gaps', 'reader_scope_to_verify',
             'previous_gap', 'prior_context_not_evidence', 'previous_candidate_not_evidence',
             'source_audit_findings_not_evidence', 'disputed_items_not_evidence', 'context_not_evidence')
_GUIDE = (
    '\nInput notation only: $study_ref is a path to the identical value in this input, '
    'starting at its root (numbers index arrays from zero). $source_line is the exact '
    'quote in source_catalog at that ID. Read every referenced value and the original '
    'sources. Check each named field separately, including coverage and any crosschecks. '
    'References add no evidence or approval. Never emit these markers. Follow output_schema.'
)


def _wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def _at(root, path):
    for key in path:
        root = root[key]
    return root


def _share_fields(body):
    fields = body.get('fields')
    if not isinstance(fields, dict) or not isinstance(fields.get('coverage'), dict):
        return
    coverage = fields['coverage']
    base = ['fields', 'coverage', 'candidate']
    candidate = coverage.get('candidate')
    if not isinstance(candidate, dict):
        return

    def link(container, key, path):
        if key not in container or not isinstance(container[key], (list, dict)):
            return
        try:
            other = _at(body, path)
        except (KeyError, IndexError, TypeError):
            return
        marker = {_REF: path}
        value = _wire(container[key])
        if value == _wire(other) and len(value) > len(_wire(marker)):
            container[key] = marker

    for name in fields:
        if name not in ('coverage', 'target_scope_crosscheck'):
            link(fields, name, base + [int(p) if p.isdecimal() else p for p in name.split('.')])
    check = fields.get('target_scope_crosscheck')
    if isinstance(check, dict):
        for key in ('study', 'targets', 'target', 'evaluation_scope'):
            link(check, key, base + [key])
        for key in ('dag_target', 'network_target'):
            link(check, 'target', base + [key])
    for key in ('reader_scope_to_verify', 'clarification_handoff_not_evidence'):
        link(coverage, key, [key])


def _map_lines(obj, sources):
    if isinstance(obj, list):
        return [_map_lines(v, sources) for v in obj]
    if not isinstance(obj, dict):
        return obj
    sid = obj.get('source_id')
    if (isinstance(sid, str) and '#L' in sid and set(obj) == {'source_id', 'quote'}
            and isinstance(obj['quote'], str) and sources.get(sid) == obj['quote']):
        return {_LINE: sid}
    return {k: _map_lines(v, sources) for k, v in obj.items()}


def _share_documents(catalog):
    """Use existing, exact line entries only. Do not normalize whitespace or renumber lines."""
    for sid, text in catalog.items():
        if '#L' in sid or not isinstance(text, str) or len(text) < 80:
            continue
        lines = text.split('\n')
        if all(catalog.get(f'{sid}#L{i}', '') == line for i, line in enumerate(lines, 1)):
            catalog[sid] = {_DOC: len(lines)}


def _restore(body):
    """Round-trip check for our own outgoing packet, never a provider response."""
    catalog = dict(body['source_catalog'])
    for sid, value in catalog.items():
        if isinstance(value, dict) and _DOC in value:
            catalog[sid] = '\n'.join(catalog.get(f'{sid}#L{i}', '')
                                      for i in range(1, value[_DOC] + 1))
    body = dict(body, source_catalog=catalog)
    if (evidence_index.INDEX in body or 'computed_support_by_field' in body
            or evidence_index.ARM_CELLS in _wire(body)):
        body = evidence_index.expand(deepcopy(body))
    def expand(obj):
        if isinstance(obj, list):
            return [expand(v) for v in obj]
        if not isinstance(obj, dict):
            return obj
        if _REF in obj:
            return expand(_at(body, obj[_REF]))
        if _LINE in obj:
            sid = obj[_LINE]
            return dict(source_id=sid, quote=body['source_catalog'][sid])
        return {k: expand(v) for k, v in obj.items()}

    restored = expand(body)
    if isinstance(restored.get('reading_contract'), str):
        restored['reading_contract'] = restored['reading_contract'].replace(_RULES, RULES)
    return restored


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate key')
    return result


def _encode(body):
    # Share the field plan and comparison work between the two encodings.
    # Only the catalog changes here. The string is stable across later edits.
    catalog = dict(body['source_catalog'])
    _share_documents(catalog)
    packed = _wire(dict(body, source_catalog=catalog))
    guide = _GUIDE if _REF in packed or _LINE in packed else ''
    if _DOC in packed:
        guide += _DOC_GUIDE
    if any(marker in packed for marker in evidence_index.MARKERS if marker != evidence_index.ARM_CELLS):
        guide += evidence_index.GUIDE
    if evidence_index.ARM_CELLS in packed:
        guide += evidence_index.ARM_GUIDE
    return len(packed.encode('utf-8')) + len(guide.encode('utf-8')), packed, guide


def compact_request(request, stage, *, file_index=None):
    """Keep sources, schema, field names, instructions and all checks intact."""
    if not stage.startswith(_STAGES) or not isinstance(request, dict):
        return request
    raw = request.get('user_prompt')
    if not isinstance(raw, str) or not isinstance(request.get('system_prompt'), str):
        return request
    try:
        body = json.loads(raw, object_pairs_hook=_unique)
        if not (isinstance(body, dict) and isinstance(body.get('source_catalog'), dict)
                and isinstance(body.get('output_schema'), dict)):
            return request
        def canonical(tree):
            return json.dumps(tree, sort_keys=True, ensure_ascii=False, allow_nan=False)

        original = canonical(body)
        if any(marker in original for marker in (_REF, _LINE, _DOC, _RULES, *evidence_index.MARKERS)):
            return request
        _share_fields(body)
        for section in _SECTIONS:
            if section in body:
                body[section] = _map_lines(body[section], body['source_catalog'])
        if RULES in request['system_prompt'] and isinstance(body.get('reading_contract'), str):
            body['reading_contract'] = body['reading_contract'].replace(RULES, _RULES)
        best = _encode(body)
        if file_index and file_index.tables:
            evidence_index.pack(body, file_index)
            indexed = _encode(body)
            if indexed[0] < best[0]:
                best = indexed
        # A short list can save fewer bytes than its notation guide costs.
        # Keep the existing file encoding available as a separate alternative.
        if '"arm_cells"' in raw and evidence_index.candidate_cells(body):
            compressed = _encode(body)
            if compressed[0] < best[0]:
                best = compressed
        size, packed, guide = best
        if size >= len(raw.encode('utf-8')):
            return request
        # Compare actual wire bytes after expansion, allowing object key order
        # to change but not list positions, JSON types, source facts or checks.
        if canonical(_restore(json.loads(packed))) != original:
            return request
        return dict(request, user_prompt=packed, system_prompt=request['system_prompt'] + guide)
    except (ValueError, TypeError, KeyError, IndexError, RecursionError, AttributeError):
        return request
