"""One source inventory for unresolved log facts and symbolic mean coverage.

An auditor may locate an omission. A proposal remains an adverse finding.
Only a separate full review of the revised reading can clear that objection.
"""
from copy import deepcopy

from . import local_mean_scope as means
from . import network_reply_dependencies as dependencies
from .compact_study import digest
from .information_semantics import source_differences, claim_conflicts
from .observed_records import record_claims, RECORD_QUESTIONS

KEY = 'pending_source_facts'
VERSION = 'source-coverage/1'
LOG = tuple(k for k in RECORD_QUESTIONS if k != 'treatment_matches_definition')
FAMILIES = ('NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY', 'NETWORK_OBSERVATIONAL_POLICY')


def _refs(row):
    return {e['source_id'] for e in row.get('evidence', ()) if '#L' in e['source_id']}


def _slots(s):
    family = (s.get('family') or {}).get('value')
    if family not in FAMILIES:
        return
    for path, claim in record_claims(s):
        value = claim.get('value') or {}
        refs = sorted(_refs(claim))
        if (not refs or not value.get('outcome_nodes') or value.get('same_scope') is not True
                or claim_conflicts(value)):
            continue
        if (family == 'NETWORK_LOCAL_BUNDLE' and means.eligible(value)
                and not value['arm_cells'] and not value.get(means.KEY)):
            yield path, [means.KEY], refs
        elif value['operator'] == value['availability'] == 'FINITE_SAMPLE':
            obs = value.get('observation') or {}
            missing = [k for k in LOG if k in obs and obs[k] is None]
            if missing and obs.get('treatment_matches_definition') is not False:
                yield path, missing, refs


def _object(props):
    return dict(type='object', properties=props, required=list(props), additionalProperties=False)


def offer(schema, s):
    slots = {}
    for path, missing, refs in _slots(s):
        source = dict(type='string', enum=refs)
        slots[path] = _object({
            k: dict(anyOf=[{'type': 'null'}, source if k == means.KEY else
                           _object(dict(value={'type': 'boolean'}, source_id=source))],
                    description=means.RULE if k == means.KEY else RECORD_QUESTIONS[k])
            for k in missing})
    if not slots:
        return ''
    schema['properties'][KEY] = _object(slots)
    schema['required'].append(KEY)
    return (
        '\nFor pending_source_facts use null unless a listed source fragment explicitly answers '
        'that precise fact. For a finite log separate assignment coverage, result coverage, '
        'and linkage in the same round. Check each for this record only. Neither a population '
        'table nor a consistency assumption supplies a missing log fact. For a universal mean '
        'claim cite the exact line even when the draw is unknown. A draw, a complete log, or '
        'a partial list cannot establish that claim. For any non-null answer mark the source '
        'field READING_ERROR and cite the line in its finding and information_scopes. '
        'These are possible omissions only. Report all other disagreements independently.')


def _values(s, facts):
    slots = {path:(missing, refs) for path, missing, refs in _slots(s)}
    if not slots or not isinstance(facts, dict) or facts.keys() != slots.keys():
        raise ValueError('SOURCE_FACT_FIELDS_CHANGED')
    for path, (missing, refs) in slots.items():
        row = facts[path]
        if not isinstance(row, dict) or set(row) != set(missing):
            raise ValueError('SOURCE_FACT_SLOTS_CHANGED')
        for k, answer in row.items():
            if answer is None:
                continue
            if k == means.KEY:
                ref = answer
            elif (isinstance(answer, dict) and set(answer) == {'value', 'source_id'}
                  and type(answer['value']) is bool):
                ref = answer['source_id']
            else:
                raise ValueError('INVALID_SOURCE_FACT')
            if ref not in refs:
                raise ValueError('SOURCE_FACT_ORIGINAL_REFERENCE_REQUIRED')
            yield path, k, ref, ref if k == means.KEY else answer['value']


def check(s, audit, facts):
    """Fail closed on an inconsistent verdict, including an unjustified MATCH."""
    findings = {f['field']: f for f in audit['findings']}
    scopes = {f['field']: f for f in audit['information_scopes']}
    for path, _, ref, _ in _values(s, facts):
        finding = findings[path]
        if (finding['verdict'] != 'READING_ERROR' or ref not in _refs(finding)
                or ref not in _refs(scopes[path])):
            raise ValueError('SOURCE_FACT_CITED_OBJECTION_REQUIRED')
    return dict(audit, **{KEY: facts})


def plan(case, reader, s, audit):
    """Intersect cited omissions with the original empty slots. Never edit a known fact."""
    if (not audit.get('information_scopes') or audit.get('scientific_approval') is not False
            or audit.get('missing_source_only') or audit.get('binding') != reader.binding(case, s)):
        return None
    edits = []
    facts = audit.get(KEY)
    if KEY in audit:
        check(s, audit, facts)
        edits = list(_values(s, facts))
    affected = {path for path, *_ in edits}
    errors = {f['field'] for f in audit['findings'] if f['verdict'] == 'READING_ERROR'}
    other = errors - affected - {'coverage'}
    if (not errors or not affected and not other
            or len(other)>1 or any(not p.startswith('conditions.') for p in other)):
        return None
    scopes = {f['field']: f for f in audit['information_scopes']}
    candidate = deepcopy(s)
    sources = dict(record_claims(candidate))
    paths = []
    for path, key, ref, value in edits:
        source = sources[path]['value']
        scope = scopes[path]
        if key == means.KEY:
            source[key] = ref
            paths.append(path + '.' + key)
        else:
            if scope['statistic'] != 'RECORDS':
                return None
            source['observation'][key] = value
            paths.append(path + '.observation.' + key)
        if source_differences(source, scope) or claim_conflicts(source):
            return None
    dependent = []
    if other:
        paired = dependencies.pairing_from_review(candidate, audit)
        if not paired:
            return None
        index, row = paired
        path = f'conditions.{index}'
        if other != {path}:
            return None
        candidate['conditions'][index] = row
        dependent.append(path)
        paths.append(path + '.record_scope.subject')
    if any(key == means.KEY for _,key,_,_ in edits):
        means.expand(candidate)
    # This is not a new source of evidence. If it cannot be round-tripped,
    # keep the original objection and the ordinary field repair.
    try:
        if digest(reader.inspect_current(case, candidate)) != digest(candidate):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return dict(kind=VERSION, candidate=candidate, paths=paths, evidence=edits, dependent=dependent,
                binding=digest([VERSION, audit, paths, candidate]))


def verify(plan, s, audit):
    """Check that the fresh audit independently cites every newly used fragment."""
    if digest(s) != digest(plan['candidate']):
        raise ValueError('SOURCE_FACT_REPAIR_CHANGED')
    findings = {f['field']: f for f in audit['findings']}
    scopes = {f['field']: f for f in audit['information_scopes']}
    dependencies.verify([p for p in plan['dependent'] if findings[p]['verdict']=='MATCH'], s, audit)
    for path, _, ref, _ in plan['evidence']:
        finding = findings[path]
        if (finding['verdict'] == 'MATCH'
                and (ref not in _refs(finding) or ref not in _refs(scopes[path]))):
            raise ValueError('SOURCE_FACT_NEW_AUDIT_CITATION_REQUIRED')
