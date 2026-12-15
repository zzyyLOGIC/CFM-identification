"""Bounded field repair after source audit, followed by a full independent audit.

Unmentioned fields are preserved byte-for-value. Neither a repair nor a source
auditor is allowed to approve scientific assumptions or bypass source checks.
"""
from copy import deepcopy
import json
from .compact_study import digest


def contract_findings(error, candidate):
    """Locate repeated scope fields without deciding whether their meanings agree.

    The model must return source-cited values and a new full audit must approve
    them. A real difference in period or unit remains a blocking mismatch.
    """
    from .source_excerpts import UncitedExcerpt
    if isinstance(error, UncitedExcerpt):
        return [dict(field=path, verdict='READING_ERROR', evidence=[], question=None,
                     contract_error=str(error),
                     reason='Choose a verbatim excerpt in the existing evidence for this claim. '
                            'Use an original column name or a short literal phrase. '
                            'Do not paraphrase, infer or change the meaning. Leave unknown if absent.')
                for path in error.paths]
    if str(error) in {
            'NETWORK_DIFFERS_FROM_UPLOADED_ROSTER_OR_EDGES',
            'DIRECTED_UPLOAD_ARROWS_CHANGED',
            'DIRECTED_UPLOAD_WAS_CHANGED_TO_UNDIRECTED',
            'UNDIRECTED_UPLOAD_WAS_CHANGED_TO_DIRECTED',
            'INCOMPLETE_UPLOAD_DECLARED_COMPLETE',
            'INVALID_NETWORK_EDGE'} and isinstance(candidate, dict) and 'network' in candidate:
        return [dict(field='network', verdict='READING_ERROR', evidence=[], question=None,
                     contract_error=str(error),
                     reason='Check the network claim against the uploaded roster and links. '
                            'Use the file reference for both arrays. Preserve direction, '
                            'scope and conflicts. The file does not establish timing.')]
    kinds = {'POINT_OUTCOME_DOMAIN_PERIOD_MISMATCH': 'period',
             'POINT_OUTCOME_DOMAIN_UNIT_MISMATCH': 'outcome_unit'}
    key = kinds.get(str(error))
    if key is None or not isinstance(candidate, dict):return None
    paths = ['study']
    if candidate.get('outcome_bounds') is not None:paths.append('outcome_bounds')
    for i, claim in enumerate(candidate.get('targets', [])):
        if (claim.get('value') or {}).get('outcome') is not None:
            paths.append(f'targets.{i}')
    if len(paths) == 1:return None
    reason = ('研究字段与结果范围的'+('评价时期' if key == 'period' else '单位')+
        '不一致。请依据原文区分结果评价期、处理时间和背景说明；'
        '同一范围使用同一个明确的时期和单位表达，处理时间另留在处理定义中。'
        '如果原文确实不同，保留区别，不删除范围、不改目标、不把未知改成相同。'
        '本反馈只指出字段冲突，不证明两者相同；修正后仍要完整独立复核。')
    return [dict(field=p, verdict='READING_ERROR', evidence=[], reason=reason,
                 contract_error=str(error), question=None) for p in paths]


def _get(value, parts):
    for part in parts:value=value[int(part)] if isinstance(value,list) else value[part]
    return value


def gap_request(case, source_reader, candidate, findings):
    """A located omission may use the same bounded correction as an audit error.

    Question-review evidence is feedback, never a source value or an approval.
    Coarse findings with no editable source path still use the existing full
    reread; no guessed field is introduced to make a patch possible.
    """
    locate = getattr(source_reader, 'gap_repair_path', None)
    omissions = []
    for item in findings:
        if item.get('cause') != 'READING_OMISSION':
            continue
        path = locate(candidate, item) if locate else item['field']
        if not path:
            return None
        omissions.append(dict(field=path,verdict='READING_ERROR',evidence=item['evidence'],
                              reason=item['reason'],question=None))
    return request(case,source_reader,candidate,omissions,from_gap=True) if omissions else None


def _separate_guard(rule, field):
    """Can this inline object rule refer only to *other* fields?

    A condition can control which status is writable without changing its
    scope. Never peel a guard on the requested value or an unknown constraint.
    """
    if not isinstance(rule, dict) or set(rule) - {
            'properties', 'required', 'description', 'if', 'then', 'else', 'not'}:
        return False
    if field in rule.get('properties', {}) or field in rule.get('required', ()):
        return False
    return all(_separate_guard(rule[key], field)
               for key in ('if', 'then', 'else', 'not') if key in rule)


def _schema(schema, parts):
    """Locate an existing field through nullable/variant schemas, not by guess.

    Preserve all possible leaf schemas; the ordinary full reader validation
    still checks the containing discriminator, scope and cross-field rules.
    A reader can explicitly include an optional companion claim in the plan.
    """
    def descend(node, remaining):
        if not remaining:return deepcopy(node)
        while '$ref' in node:node=schema['$defs'][node['$ref'].split('/')[-1]]
        # condition_schema wraps the original type and its permitted codes
        # in allOf. Do not treat those restrictions as alternatives, or
        # pick an arbitrary branch of a more complex intersection.
        if 'allOf' in node:
            parts=node['allOf']
            if (remaining[0] in node.get('properties', {}) and parts
                    and all(_separate_guard(rule, remaining[0]) for rule in parts)):
                return descend(node['properties'][remaining[0]], remaining[1:])
            if (len(parts)!=2 or set(parts[0])!={'$ref'}
                    or set(parts[1])!={'properties'}
                    or set(parts[1]['properties'])!={'code'} or remaining[0]=='code'):
                raise KeyError(remaining[0])
            return descend(parts[0],remaining)
        for keyword in ('anyOf','oneOf'):
            if keyword in node:
                choices=[]
                for branch in node[keyword]:
                    try:child=descend(branch,remaining)
                    except KeyError:continue
                    if child not in choices:choices.append(child)
                if not choices:raise KeyError(remaining[0])
                return choices[0] if len(choices)==1 else {'anyOf':choices}
        part,*tail=remaining
        if node.get('type')=='array':
            if not part.isdigit():raise KeyError(part)
            return descend(node['items'],tail)
        if part in node.get('properties',{}):
            return descend(node['properties'][part],tail)
        if isinstance(node.get('additionalProperties'),dict):
            return descend(node['additionalProperties'],tail)
        raise KeyError(part)
    return descend(schema,parts)


def _reachable_definitions(properties, definitions):
    """Keep the transitive schema for the allowed fields, including recursive types."""
    pending = [properties]
    required = set()
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        if not isinstance(node, dict):
            continue
        pending.extend(node.values())
        if '$ref' not in node:
            continue
        ref = node['$ref']
        if not isinstance(ref, str) or not ref.startswith('#/$defs/'):
            return definitions
        key = ref[len('#/$defs/'):]
        if key not in definitions:
            return definitions
        if key not in required:
            required.add(key)
            pending.append(definitions[key])
    return {k:v for k,v in definitions.items() if k in required}


def _source_addition(case, reader, candidate, findings, reading, audit, *, declarations=None):
    """Ask only for omitted rows. The previous inventory is not editable."""
    key = 'conditions' if declarations else 'information'
    inventory = candidate.get(key)
    if (not isinstance(inventory, list) or not isinstance(reading, dict)
            or not isinstance(reading.get(key), list)
            or audit.get('binding') != reader.binding(case, reading)
            or reader.inspect(case, candidate) != reading):
        return None
    errors = [f for f in audit['findings'] if f['verdict']=='READING_ERROR']
    if (errors != findings or len(errors)!=1 or errors[0]['field']!='coverage'
            or not errors[0].get('evidence')):
        return None
    for f in audit['findings']:
        if f['field'].startswith(key+'.') and f['verdict'] != 'MATCH':
            return None
    req = reader.request(case)
    body = json.loads(req['user_prompt'])
    schema = body['output_schema']
    array = schema.get('properties',{}).get(key,{})
    if array.get('type') != 'array' or not array.get('items'):
        return None
    token = digest(['append-declarations/1' if declarations else 'append-source/1',case,candidate,findings])
    props = {'binding':{'type':'string','const':token},
             'additions':{'type':'array','items':deepcopy(array['items'])}}
    body.update(repair_binding=token, previous_candidate_not_evidence=candidate,
                source_audit_findings_not_evidence=findings,
                output_schema={'type':'object','additionalProperties':False,
                    'required':list(props),'properties':props,
                    '$defs':_reachable_definitions(props,schema.get('$defs',{}))})
    instruction = (
        '\nThis correction may only append missing information sources. Copy repair_binding '
        'as binding. Return only NEW source claims in additions. Keep the existing inventory '
        'untouched. Cite original evidence for each additional source and only its actual '
        'coverage. Neither the previous candidate nor the objection is evidence. If no '
        'separate source is supported return additions=[] and leave the objection unresolved.')
    if declarations:
        body['missing_declaration_lines'] = declarations
        body['condition_meanings'] = array.get('description','')
        instruction = (
            '\nReturn repair_binding as binding. In additions, return only the missing '
            'condition records identified by missing_declaration_lines. Cite the exact '
            'original declaration and scope lines. Check any exceptions and replies. '
            'Keep conflicts, refusals and limited scope. The diagnosis is not evidence. '
            'Leave unsupported items out. No scientific decisions are granted here.')
    req.update(user_prompt=json.dumps(body,ensure_ascii=False),system_prompt=req['system_prompt']+instruction)
    return dict(request=req, binding=token, paths=[key], append_only=True,
                declarations=declarations, candidate=deepcopy(candidate))


def request(case, source_reader, candidate, findings, *, reading=None, audit=None, from_gap=False):
    """Return None when objections cannot be mapped to existing source fields."""
    if not isinstance(candidate,dict) or not isinstance(findings,list):return None
    if not from_gap and (audit or {}).get('missing_source_only') is True:
        plan = _source_addition(case, source_reader, candidate, findings, reading, audit)
        if plan is not None:
            return plan
    elif (not from_gap and reading and audit and len(findings)==1
          and findings[0].get('field')=='coverage'):
        from .study_declarations import missing_lines
        missing = missing_lines(case, reading)
        refs = {e['source_id'] for e in findings[0].get('evidence', [])}
        if missing and set(missing.values()) <= refs:
            plan = _source_addition(case, source_reader, candidate, findings, reading, audit,
                                    declarations=missing)
            if plan is not None:
                return plan
    if reading is not None and audit is not None and any(
            f.get('field','').startswith(('remaining.', 'material_notes.')) for f in findings):
        from .source_role_repair import prepare
        return prepare(case,source_reader,candidate,reading,audit)
    paths=[]
    for f in findings:
        if f.get('verdict')!='READING_ERROR':continue
        path=f.get('field','')
        # A reader may expose decoded audit fields while receiving a compact
        # wire. It owns this structural mapping; no semantic value is inferred.
        mapped=getattr(source_reader,'repair_path',None)
        if mapped is not None:path=mapped(candidate,path)
        if not path:return None
        parts=path.split('.')
        if parts[0] in ('coverage','target_scope_crosscheck'):continue
        # An annotation can contain a misplaced target definition or a
        # substantive restriction. Editing that string alone cannot transfer
        # it to its proper owner. Without a bound audit there is no role patch.
        # A declaration gap identifies the whole inventory. Preserve its
        # existing contract, including the subsequent independent full audit.
        if parts[0] in ('material_notes','remaining') and not (from_gap and path=='remaining'):
            return None
        try:_get(candidate,parts)
        except (KeyError,IndexError,ValueError,TypeError):return None
        paths.append('.'.join(parts))
    paths=sorted(set(paths))
    paths=[p for p in paths if not any(p.startswith(q+'.') for q in paths if q!=p)]
    if not paths or len(paths)>8 or 'family' in paths:return None
    original=source_reader.request(case,findings);body=json.loads(original['user_prompt'])
    schema=body['output_schema']
    # Only the source contract (never the model or the verdict text) can name
    # an empty, optional citation needed to explain the disputed field.
    dependencies = getattr(source_reader, 'repair_dependencies', None)
    if dependencies:
        for key in dependencies(candidate, paths):
            if (key in schema['properties'] and key not in schema.get('required', ())
                    and candidate.get(key) is None and key not in paths):
                paths.append(key)
        paths.sort()
        if len(paths)>8:return None
    try:properties={p:_schema(schema,p.split('.')) for p in paths}
    except (KeyError,TypeError):return None
    # An item-only repair loses descriptions on the enclosing array. Keep
    # the original condition definitions even when the code itself was wrong.
    if any(path.startswith('conditions.') for path in paths):
        meaning = schema.get('properties', {}).get('conditions', {}).get('description')
        if meaning:
            body['condition_meanings'] = meaning
    token=digest(['source-field-repair/1',case,candidate,paths,findings])
    if body.get('reading_feedback_not_evidence') == findings:
        body.pop('reading_feedback_not_evidence')
    body.update(repair_binding=token,previous_candidate_not_evidence=candidate,
        source_audit_findings_not_evidence=findings,
        output_schema={'type':'object','additionalProperties':False,'required':['binding','updates'],
            'properties':{'binding':{'type':'string','const':token},
                'updates':{'type':'object','additionalProperties':False,'required':paths,'properties':properties}},
            '$defs':_reachable_definitions(properties,schema.get('$defs',{}))})
    original.update(user_prompt=json.dumps(body,ensure_ascii=False),system_prompt=original['system_prompt']+
        '\n本轮是原文核对后的局部修正。按本轮output_schema只返回binding和updates；不要返回整份Reading。'
        'updates的键是完整字段路径，每项提交该字段的完整正确值及原文引用。只能根据原文修复列出的字段，'
        '审核意见和上次候选都不是证据。不要改未列字段；未说明的事实或采用态度仍保留未知。'
        '若原文无法支持修正，保留原字段和分歧；不能为了消除异议编造条件。')
    return dict(request=original,binding=token,paths=paths,candidate=deepcopy(candidate))


def apply(plan, response):
    if not isinstance(response,dict):raise ValueError('FIELD_REPAIR_OBJECT_REQUIRED')
    if plan.get('append_only'):
        if set(response) != {'binding','additions'} or response['binding'] != plan['binding']:
            raise ValueError('FIELD_REPAIR_BINDING_REQUIRED')
        if not isinstance(response['additions'], list):
            raise ValueError('SOURCE_ADDITIONS_LIST_REQUIRED')
        result = deepcopy(plan['candidate'])
        declarations = plan.get('declarations')
        inventory = result['conditions' if declarations else 'information']
        for item in response['additions']:
            if not isinstance(item,dict) or not item.get('evidence') or item in inventory:
                raise ValueError('NEW_SOURCE_WITH_EVIDENCE_REQUIRED')
            if declarations:
                from .study_declarations import SOURCE_ID
                code = item.get('code')
                refs = {e.get('source_id') for e in item['evidence'] if isinstance(e,dict)}
                if (not isinstance(code,str) or code not in declarations
                        or not {declarations[code], SOURCE_ID+'#L1'} <= refs
                        or any(c['code']==code for c in inventory)):
                    raise ValueError('EXACT_MISSING_DECLARATION_REQUIRED')
            inventory.append(deepcopy(item))
        return result
    # A legacy provider may return a full candidate. Accept it only when the
    # exact same bounded update could reconstruct it; never accept extra edits.
    expected=set(plan['paths'])
    if 'binding' not in response and set(response)==set(plan['candidate']):
        # An omitted optional companion may remain absent on a no-op. Never
        # accept an implicit deletion of a field present in the original.
        expected={p for p in expected if '.' in p or p in response}
        updates={p:deepcopy(_get(response,p.split('.'))) for p in expected}
        full=response
    else:
        if set(response)!= {'binding','updates'} or response['binding']!=plan['binding']:
            raise ValueError('FIELD_REPAIR_BINDING_REQUIRED')
        updates=response['updates'];full=None
    if not isinstance(updates,dict) or set(updates)!=expected:raise ValueError('FIELD_REPAIR_PATHS_CHANGED')
    result=deepcopy(plan['candidate'])
    for path,value in updates.items():
        parts=path.split('.');parent=_get(result,parts[:-1]);key=parts[-1]
        parent[int(key) if isinstance(parent,list) else key]=deepcopy(value)
    if full is not None and digest(full)!=digest(result):raise ValueError('FIELD_REPAIR_UNREVIEWED_CHANGE')
    return result
