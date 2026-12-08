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
    omissions=[dict(field=x['field'],verdict='READING_ERROR',evidence=x['evidence'],
                    reason=x['reason'],question=None)
               for x in findings if x.get('cause')=='READING_OMISSION']
    return request(case,source_reader,candidate,omissions) if omissions else None


def _schema(schema, parts):
    node=schema
    for part in parts:
        while '$ref' in node:node=schema['$defs'][node['$ref'].split('/')[-1]]
        node=node['items'] if part.isdigit() else node['properties'][part]
    return deepcopy(node)


def request(case, source_reader, candidate, findings):
    """Return None when objections cannot be mapped to existing source fields."""
    if not isinstance(candidate,dict) or not isinstance(findings,list):return None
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
        try:_get(candidate,parts)
        except (KeyError,IndexError,ValueError,TypeError):return None
        paths.append('.'.join(parts))
    paths=sorted(set(paths))
    paths=[p for p in paths if not any(p.startswith(q+'.') for q in paths if q!=p)]
    if not paths or len(paths)>8 or 'family' in paths:return None
    original=source_reader.request(case,findings);body=json.loads(original['user_prompt'])
    schema=body['output_schema']
    try:properties={p:_schema(schema,p.split('.')) for p in paths}
    except (KeyError,TypeError):return None
    token=digest(['source-field-repair/1',case,candidate,paths,findings])
    body.update(repair_binding=token,previous_candidate_not_evidence=candidate,
        source_audit_findings_not_evidence=findings,
        output_schema={'type':'object','additionalProperties':False,'required':['binding','updates'],
            'properties':{'binding':{'type':'string','const':token},
                'updates':{'type':'object','additionalProperties':False,'required':paths,'properties':properties}},
            '$defs':schema.get('$defs',{})})
    original.update(user_prompt=json.dumps(body,ensure_ascii=False),system_prompt=original['system_prompt']+
        '\n本轮是原文核对后的局部修正。按本轮output_schema只返回binding和updates；不要返回整份Reading。'
        'updates的键是完整字段路径，每项提交该字段的完整正确值及原文引用。只能根据原文修复列出的字段，'
        '审核意见和上次候选都不是证据。不要改未列字段；未说明的事实或采用态度仍保留未知。'
        '若审核意见不符合原文，可保留原字段，由随后独立复核判断；不能为了消除异议编造条件。')
    return dict(request=original,binding=token,paths=paths,candidate=deepcopy(candidate))


def apply(plan, response):
    if not isinstance(response,dict):raise ValueError('FIELD_REPAIR_OBJECT_REQUIRED')
    # A legacy provider may return a full candidate. Accept it only when the
    # exact same bounded update could reconstruct it; never accept extra edits.
    if 'binding' not in response and set(response)==set(plan['candidate']):
        updates={p:deepcopy(_get(response,p.split('.'))) for p in plan['paths']}
        full=response
    else:
        if set(response)!= {'binding','updates'} or response['binding']!=plan['binding']:
            raise ValueError('FIELD_REPAIR_BINDING_REQUIRED')
        updates=response['updates'];full=None
    if not isinstance(updates,dict) or set(updates)!=set(plan['paths']):raise ValueError('FIELD_REPAIR_PATHS_CHANGED')
    result=deepcopy(plan['candidate'])
    for path,value in updates.items():
        parts=path.split('.');parent=_get(result,parts[:-1]);key=parts[-1]
        parent[int(key) if isinstance(parent,list) else key]=deepcopy(value)
    if full is not None and full!=result:raise ValueError('FIELD_REPAIR_UNREVIEWED_CHANGE')
    return result
