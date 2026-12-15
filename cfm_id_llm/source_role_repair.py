"""Reclassify a cited statement without asking a model to rewrite the study.

An adapter may also register an empty named slot with the same row shape.
An existing named premise, target, stance or evidence span is never editable.
"""
from copy import deepcopy
import json

from .compact_study import digest
from .joint_reading import Condition, CoreCondition, MaterialNote


_LISTS = ('remaining', 'material_notes')
_PREFIXES = tuple(key+'.' for key in _LISTS)
VERSION = 'source-role-repair/2'
_KINDS = MaterialNote.model_json_schema()['properties']['kind']['enum']
_STATES = Condition.model_json_schema()['properties']['status']['enum']
_KEEP = {'role': 'KEEP'}
_INSTRUCTIONS = """Classify only the disputed statements. Never paraphrase, delete or split them.
Check the original sources, including refusals and scope. Prior labels and review comments
are not evidence. The server will keep the exact statement and its original citations.
For a misplaced restriction, choose DATA_DESCRIPTION, OUTPUT_REQUEST or STUDY_CONTEXT only
if the entire statement is descriptive and has no separate scientific force. A description
of how a choice is made can also explain why it depends on circumstances.
For a misplaced note, use EXTRA_CONDITION only for a separate restriction without a
dedicated slot. Use a distinct code and its actual status. Never alias a reserved code.
Keep causal restrictions, equalities, inequalities, independence and any additional limits
as restrictions. Never infer adoption from plausibility. If a statement is partly right,
has mixed roles, needs different words or citations, or needs an unavailable field, use KEEP.
An available named slot may retain a definition together with its scope and supporting
facts when they state one premise. Preserve any separate scientific restriction.
Return one JSON object with only binding and updates under output_schema.
Copy repair_binding exactly."""


def _choice(name, slots=(), protected=()):
    def obj(**properties):
        return dict(type='object', additionalProperties=False,
                    properties=properties, required=list(properties))
    if name == 'remaining':
        choices = obj(role={'enum': ['KEEP', *_KINDS]})
        if slots:
            return {'oneOf':[choices, obj(role={'const':'NAMED_CONDITION'},
                                          code={'enum':sorted(slots)})]}
        return choices
    choices = [obj(role={'const': 'KEEP'}),
               obj(role={'const': 'EXTRA_CONDITION'},
                   code={'type': 'string', 'minLength': 1, 'not': {'enum': sorted(protected)}},
                   status={'enum': _STATES})]
    if slots:
        choices.append(obj(role={'const':'NAMED_CONDITION'},
                           code={'enum':sorted(slots)}, status={'enum':_STATES}))
    return {'oneOf': choices}


def cites(row, finding):
    # Require the full original spans, not just another sentence in the same file.
    expected = {digest(item) for item in row['evidence']}
    return bool(expected) and expected <= {digest(item) for item in finding['evidence']}


def only_statement_errors(audit):
    """All positive scope findings must be present. Coverage may summarize an error."""
    verdicts = {f['field']: f['verdict'] for f in audit.get('findings', [])}
    targets = [k for k in verdicts if k in ('target','network_target','dag_target','facts.target')
               or k.startswith('targets.')]
    errors = {k for k,v in verdicts.items() if v != 'MATCH'}
    return bool(targets and errors-{'coverage'}
                and all(verdicts.get(k)=='MATCH' for k in ('family','target_scope_crosscheck',*targets))
                and all(verdicts[k]=='READING_ERROR' and
                        (k=='coverage' or k.startswith(_PREFIXES)) for k in errors))


def prepare(case, reader, wire, reading, audit):
    """Only for an already checked, fully located disagreement about list items."""
    if (not all(isinstance(reading.get(k), list) for k in _LISTS)
            or audit.get('scientific_approval') is not False
            or audit.get('binding') != reader.binding(case, reading)):
        return None
    fields = reader.fields(reading)
    findings = audit['findings']
    if sorted(fields) != sorted(f['field'] for f in findings) or 'coverage' not in fields:
        return None
    protected = set(CoreCondition.model_json_schema()['properties']['code']['enum'])
    protected.update(getattr(reader, 'CONDITION_CODES', ()))
    protected.update(c['code'] for c in reading.get('conditions', []))
    issues = {}
    for f in findings:
        field = f['field']
        if f['verdict'] == 'MATCH':
            continue
        if f['verdict'] != 'READING_ERROR':
            return None
        if field == 'coverage':
            continue
        name, _, index = field.partition('.')
        if name not in _LISTS or not index.isdecimal() or int(index) >= len(reading[name]):
            return None
        row = reading[name][int(index)]
        # A disputed question may be the reader's own proposed follow-up.
        # Neither moving it into the assumptions nor silently deleting it
        # resolves its provenance. Leave the full source check in charge.
        if name == 'material_notes' and row['statement'].rstrip().endswith(('?', '？')):
            return None
        if (not cites(row, f) or not row['statement'].strip()
                or not isinstance(wire.get(name), list) or int(index) >= len(wire[name])):
            return None
        if name == 'remaining' and (row['status'] != 'ADOPTED' or row['code'] in protected):
            return None
        issues[field] = dict(statement=row, reason=f['reason'])
    if not issues or len(issues) > 8:
        return None
    body = json.loads(reader.request(case)['user_prompt'])
    # A named slot is specific to the verified family. Never overwrite even
    # an unknown slot or allow the same code through the extra-condition path.
    occupied = {c['code'] for c in reading.get('conditions', [])}
    declared = (reader.optional_conditions(reading) if hasattr(reader,'optional_conditions')
                else getattr(reader, 'REPAIR_CONDITION_SLOTS', {}))
    slots = {code:rule for code,rule in declared.items()
             if code not in occupied and code in protected}
    protected.update(c['code'] for c in reading.get('remaining',[]))
    token = digest([VERSION, case, wire, audit, slots, sorted(protected)])
    updates = {k: _choice(k.split('.')[0], slots, protected) for k in issues}
    schema = dict(type='object', additionalProperties=False, required=['binding','updates'],
                  properties=dict(binding={'const':token}, updates=dict(type='object',
                  additionalProperties=False, properties=updates, required=list(updates))))
    body = dict(repair_binding=token, source_catalog=body['source_catalog'],
                source_descriptions=body.get('source_descriptions', {}),
                disputed_items_not_evidence=issues,
                context_not_evidence={k:reading[k] for k in
                    ('study','targets','target','dag_target','network_target','conditions') if k in reading},
                output_schema=schema)
    instructions = _INSTRUCTIONS + '\n' + getattr(reader, 'ROLE_CONTEXT', '')
    if slots:
        body['empty_condition_slots'] = slots
        instructions += (
            ' For a statement fully covered by one empty_condition_slots entry, use '
            'NAMED_CONDITION and that code once. From remaining the original status is fixed. '
            'From material_notes also return the status stated by the source. Never infer '
            'adoption from a data column. The full statement and citations are retained '
            'and must pass a new independent audit. '
            'If any part of the restriction exceeds that definition, use KEEP.')
    request = dict(system_prompt=instructions, user_prompt=json.dumps(body, ensure_ascii=False))
    return dict(kind=VERSION, paths=list(issues), binding=token, candidate=deepcopy(wire),
                before=deepcopy(reading), request=request, protected=protected, slots=slots)


def _move(original, changes):
    result = deepcopy(original)
    moved = {}
    for name in _LISTS:
        rows = original.get(name, [])
        if name in original:
            result[name] = [deepcopy(row) for i, row in enumerate(rows) if f'{name}.{i}' not in changes]
    for field, decision in changes.items():
        name, index = field.split('.')
        old = original[name][int(index)]
        dest = 'material_notes' if name == 'remaining' else 'remaining'
        row = dict(statement=old['statement'], evidence=deepcopy(old['evidence']))
        if decision['role']=='NAMED_CONDITION':
            dest='conditions'
            row.update(code=decision['code'],status=old['status'] if name=='remaining' else decision['status'])
        elif dest == 'material_notes':
            row['kind'] = decision['role']
        else:
            row.update(code=decision['code'], status=decision['status'])
        target = result.setdefault(dest, [])
        moved[field] = f'{dest}.{len(target)}'
        target.append(row)
    return result, moved


def apply(plan, response):
    if (not isinstance(response, dict) or set(response) != {'binding', 'updates'}
            or response['binding'] != plan['binding']):
        raise ValueError('ROLE_REPAIR_BINDING_REQUIRED')
    updates = response['updates']
    if not isinstance(updates, dict) or set(updates) != set(plan['paths']):
        raise ValueError('ROLE_REPAIR_PATHS_CHANGED')
    changes = {}
    unused=set(plan.get('slots',{}))
    for path in plan['paths']:
        value = updates[path]
        if value == _KEEP:
            continue
        if not isinstance(value, dict):
            raise ValueError('ROLE_REPAIR_DECISION_REQUIRED')
        if value.get('role')=='NAMED_CONDITION':
            note = path.startswith('material_notes.')
            keys = {'role','code','status'} if note else {'role','code'}
            if (set(value)!=keys or not isinstance(value['code'],str)
                    or value['code'] not in unused or (note and value['status'] not in _STATES)):
                raise ValueError('ROLE_REPAIR_INVALID_NAMED_CONDITION')
            unused.remove(value['code'])
        elif path.startswith('remaining.'):
            if set(value) != {'role'} or value['role'] not in _KINDS:
                raise ValueError('ROLE_REPAIR_NOTE_REQUIRED')
        elif (set(value) != {'role', 'code', 'status'} or value['role'] != 'EXTRA_CONDITION'
              or not isinstance(value['code'], str) or not value['code'].strip()
              or value['code'].strip().casefold() in {k.casefold() for k in plan['protected']}
              or value['status'] not in _STATES):
            raise ValueError('ROLE_REPAIR_RESTRICTION_REQUIRED')
        changes[path] = value
    # Any unresolved item keeps the entire adverse audit in force.
    if set(changes) != set(plan['paths']):
        return deepcopy(plan['candidate']), None
    raw, moved = _move(plan['candidate'], changes)
    expected, _ = _move(plan['before'], changes)
    return raw, dict(paths=moved, expected=digest(expected))


def audit_request(request, reading, change):
    """One new full audit. Do not send the repairer's decision or prior verdict."""
    if digest(reading) != change['expected']:
        raise ValueError('ROLE_REPAIR_OTHER_FIELDS_CHANGED')
    body = json.loads(request['user_prompt'])
    names = list(change['paths'].values())
    if not all(name in body['fields'] for name in names):
        raise ValueError('ROLE_REPAIR_MISSING_AUDIT_FIELD')
    schema = body['output_schema']
    schema['properties']['statement_roles'] = dict(type='object', additionalProperties=False,
        required=names, properties={name:{'enum':['DESCRIPTION_ONLY','SCIENTIFIC_RESTRICTION',
                                                     'UNRESOLVED']} for name in names})
    schema['required'].append('statement_roles')
    extra = """
Independently decide statement_roles for the listed fields from the cited sources in context.
Check every named finding and coverage as usual. In each listed finding cite all original
spans for that statement and explain whether it limits the scientific model. A descriptive
statement with no additional premise is DESCRIPTION_ONLY. Any separate restriction on the
model, outcomes or their relationships is SCIENTIFIC_RESTRICTION. If mixed or unclear, return
UNRESOLVED. A named premise is SCIENTIFIC_RESTRICTION even when expressly refused.
Check its exact code, adoption status and scope against its own evidence. Reject a
lost restriction, invented adoption, changed adoption status or altered scope."""
    return dict(request, system_prompt=request['system_prompt']+extra,
                user_prompt=json.dumps(body, ensure_ascii=False))


def check(reading, audit, change, votes):
    """A positive finding alone is insufficient to remove a potential restriction."""
    destinations = set(change['paths'].values())
    if not isinstance(votes, dict) or set(votes) != destinations:
        raise ValueError('ROLE_REPAIR_MISSING_INDEPENDENT_CHECK')
    findings = {f['field']:f for f in audit['findings']}
    for path in destinations:
        name, index = path.split('.')
        expected = 'DESCRIPTION_ONLY' if name == 'material_notes' else 'SCIENTIFIC_RESTRICTION'
        if (votes[path] != expected or findings[path]['verdict'] != 'MATCH'
                or not cites(reading[name][int(index)], findings[path])):
            raise ValueError('ROLE_REPAIR_CLASSIFICATION_DISPUTED')
    return dict(version=VERSION, moved=change['paths'], statement_roles=votes)


def period_question(original, objection, revised, audit, change, votes):
    """Keep the original note when an attempted time assumption is disputed.

    The named slot was empty. Only a separate, cited review of the original
    note can ask about carryover. A disagreement cannot adopt the new slot.
    """
    from .network_evidence import PERIOD_CODE
    if (len(change['paths']) != 1 or not only_statement_errors(objection)
            or original.get('remaining') or revised.get('remaining')
            or any(c['code'] == PERIOD_CODE for c in original.get('conditions', []))):
        return {}
    source, dest = next(iter(change['paths'].items()))
    if (not source.startswith('material_notes.') or not dest.startswith('conditions.')
            or votes != {dest: 'UNRESOLVED'} or digest(revised) != change['expected']
            or audit.get('network_premises', {}).get(dest) not in ('NOT_STATED', 'PERIOD_LABEL_ONLY')):
        return {}
    old_errors = {f['field']: f for f in objection['findings'] if f['verdict'] != 'MATCH'}
    outstanding = [f for f in audit['findings'] if f['verdict'] != 'MATCH']
    if (set(old_errors) - {'coverage'} != {source} or len(outstanding) != 1
            or outstanding[0]['field'] != dest or outstanding[0]['verdict'] != 'NEEDS_CLARIFICATION'
            or not outstanding[0].get('question')):
        return {}
    note = original['material_notes'][int(source.split('.')[1])]
    premise = revised['conditions'][int(dest.split('.')[1])]
    if (premise['code'] != PERIOD_CODE or premise['status'] not in ('UNKNOWN','ADOPTED')
            or any(premise[k] != note[k] for k in ('statement','evidence'))
            or not cites(note, old_errors[source]) or not cites(note, outstanding[0])):
        return {}
    return {source: dict(candidate=note, reason_code='PERIOD_EFFECT_UNRESOLVED',
        proposed_questions=[], instruction=(
            'Check whether this statement actually settles whether earlier assignments '
            'affect later outcomes. A reset of operations or a fresh draw by itself '
            'does not establish this. If the sources already say what happens, explicitly '
            'reject the restriction, or this is only an irrelevant time label, report '
            'READING_OMISSION without a question. If the intended scope is genuinely '
            'ambiguous and relevant to repeating the plan, cite the statement and ask '
            'only about that link in the terms of this study. Do not ask for independent '
            'outcomes, unchanged means, or confirmation of a proposed assumption.'))}
