"""Distinguish complete file extraction from a complete research network.

This is a source-audit decomposition, not proof that real-world relations are
complete. It adds no model call and preserves historical audit receipts.
"""
from copy import deepcopy
import json
from typing import Literal
from . import joint_reading as shared

VERSION='network-completeness-source-audit/1'
GUIDANCE='''关系完整性与文件读取完整性是两件事。已读取表格所有行、表中列齐节点、关系在处理前固定、明确水流或影响方向，都不能单独证明没有遗漏关系。complete=true须有用户对本题关系范围完整性的说明（也可来自用户明确选择的关系文件完整性选项）；仅提交一份边表而未说明其覆盖范围时留null。明确只给部分关系则false。不能为了计算暴露或得到结果将未知改为true；也不要反向要求已明确提供完整关系的用户重复确认。'''


class Scope(shared.Strict):
    basis:Literal['COMPLETE_DECLARED','PARTIAL_DECLARED','ROWS_ONLY','NOT_STATED','CONFLICTING']
    evidence:list[shared.Citation]
    coverage_statement:str | None


def applies(reading):
    return isinstance(reading.get('network'),dict) and isinstance(reading['network'].get('value'),dict)


def augment(request,reading):
    if not applies(reading):return request
    request=deepcopy(request);body=json.loads(request['user_prompt']);schema=body['output_schema']
    scope=Scope.model_json_schema();scope.pop('$defs',None)
    schema['properties'].update(network_completeness_version=dict(type='string',const=VERSION),network_completeness=scope)
    schema['required']+=['network_completeness_version','network_completeness']
    request['system_prompt']+='\n'+GUIDANCE+'''
另外输出network_completeness_version和network_completeness，先只读原文如何说明关系的覆盖范围，不从候选complete倒填。COMPLETE_DECLARED表示原文明确全网/本题所需关系已列全；PARTIAL_DECLARED明确只给部分；只有边表行或固定时间说明用ROWS_ONLY；没有相关材料用NOT_STATED；原文矛盾用CONFLICTING。coverage_statement仅摘录说明覆盖范围的原句；没有这种说明留null，不能将“处理前固定”改述成“完整”。evidence引用相应原文。
'''
    request['user_prompt']=json.dumps(body,ensure_ascii=False)
    return request


def check(case,reading,audit,version,raw,*,current=False):
    if version is None and raw is None and not current:return audit
    if not applies(reading):
        if version is not None or raw is not None:raise ValueError('UNEXPECTED_NETWORK_COMPLETENESS_AUDIT')
        return audit
    if version!=VERSION:raise ValueError('NETWORK_COMPLETENESS_AUDIT_REQUIRED')
    scope=Scope.model_validate(raw).model_dump(mode='json')
    scope['evidence']=shared.resolve_evidence(case,scope['evidence'])
    shared.check_citations(scope['evidence'],shared.sources(case))
    statement=scope['coverage_statement']
    if scope['basis'] in ('COMPLETE_DECLARED','PARTIAL_DECLARED'):
        if not statement or not any(statement in x['quote'] for x in scope['evidence']):
            raise ValueError('NETWORK_COVERAGE_STATEMENT_MUST_QUOTE_SOURCE')
    expected={'COMPLETE_DECLARED':True,'PARTIAL_DECLARED':False}.get(scope['basis'])
    finding=next(x for x in audit['findings'] if x['field']=='network')
    if reading['network']['value']['complete'] is not expected and finding['verdict']=='MATCH':
        finding.update(verdict='READING_ERROR',question=None,evidence=scope['evidence'],
            reason='关系覆盖范围与原文不一致：'+GUIDANCE)
    audit.update(network_completeness_version=VERSION,network_completeness=scope)
    return audit
