"""Per-question source grounding of local arms, inside the existing audit.

Separate own treatment from peer state. A definition of a peer-state code does
not declare which state a particular question compares. This decomposition is
checked for contradictions, not treated as scientific approval or source truth.
"""
from copy import deepcopy
import json
from typing import Literal
from pydantic import Field, StrictInt
from . import joint_reading as shared

LEGACY_VERSION = 'local-target-event-audit/1'
VERSION = 'local-target-event-audit/2'


REMAINDER_RULE = """
Under a fixed quota, check the rule for the remaining assignments when either
the unit's own treatment or its peer exposure changes, including peer-only contrasts.
PER_ARM_DRAW uses the original lottery separately conditional on each stated
combination, keeping the quota. SAME_OTHERS holds the assignments outside that
comparison fixed or uses one common distribution for them, even if the total changes.
The same draw rule and the same realized assignments can yield different answers.
Generic instructions about a draw that do not distinguish these choices are
ambiguous. An explicit instruction to use the original draw conditional on each
case is sufficient. Never treat a peer-state label as a count by default.
The historical mechanism alone never chooses the target. Represent PER_ARM_DRAW
as ORIGINAL_DESIGN_CONDITIONAL and SAME_OTHERS as OTHER. Use UNKNOWN for a
genuinely ambiguous target. A later explicit decision about the comparison
resolves a generic instruction. A reply about the draw alone does not.
"""


def fixed_total(design):
    """A total is fixed by the specified design, never by the realized count."""
    kind = (design or {}).get('kind')
    if kind == 'rerandomized_balanced_binary_v1':
        return fixed_total(design.get('base_design'))
    if kind in ('complete_randomization_binary_v1', 'unequal_probability_fixed_quota_binary_v1'):
        return design['m']
    if kind in ('two_group_fixed_quota_binary_v1', 'multi_group_fixed_quota_binary_v2_5'):
        return sum(design['treated_quotas'])
    return None


def needs_rule(reading, target, *, legacy=False):
    return (target['kind'] == 'CONTRAST' and target.get('first') is not None
            and target.get('second') is not None
            and (target['first']['own'] != target['second']['own'] or
                 (not legacy and target['first']['exposure'] != target['second']['exposure']))
            and fixed_total(reading['design']['value']) is not None)


class Scope(shared.Strict):
    field: str
    remaining_basis: Literal['PER_ARM_DRAW', 'SAME_OTHERS', 'UNRESOLVED', 'CONFLICTING', 'OTHER', 'NA'] | None = None
    remaining_evidence: list[shared.Citation] | None = None
    first_own: StrictInt | None
    first_exposure: StrictInt | None
    second_own: StrictInt | None
    second_exposure: StrictInt | None
    peer_basis: Literal['THIS_QUESTION', 'EXPLICIT_SHARED', 'NOT_STATED', 'NOT_APPLICABLE', 'CONFLICTING']
    evidence: list[shared.Citation] = Field(min_length=1)


def augment(request, reading):
    request=deepcopy(request);body=json.loads(request['user_prompt']);schema=body['output_schema']
    item=Scope.model_json_schema();item.pop('$defs',None)
    item['properties']['field']['enum']=[f'targets.{i}' for i in range(len(reading['targets']))]
    coupled = [f'targets.{i}' for i,t in enumerate(reading['targets']) if needs_rule(reading,t['value'])]
    if coupled:
        item['required'] += ['remaining_basis','remaining_evidence']
        request['system_prompt'] += """
In local_target_events, independently examine the original question, instructions
and follow-up replies. For """ + ', '.join(coupled) + """ supply remaining_basis,
and cite exactly the source of the target instruction in remaining_evidence.
Use UNRESOLVED for generic or missing instructions, CONFLICTING for incompatible
instructions, OTHER for a different specified rule. Cite the question if missing.
Use NA and null for unaffected questions. An explicit decision must be supported
by the target instructions, never inferred from a factual quota. If only the
averaging rule is ambiguous, ask about it once, without asking for the design again.
"""
    else:
        for key in ('remaining_basis', 'remaining_evidence'):
            item['properties'].pop(key)
    schema['properties'].update(local_target_event_version=dict(type='string',const=VERSION),
        local_target_events=dict(type='array',items=item,minItems=len(reading['targets']),maxItems=len(reading['targets'])))
    schema['required']+=['local_target_event_version','local_target_events']
    request['system_prompt']+='''
另按schema输出local_target_event_version、local_target_events，每问恰好一条。先独立读该问的原句及明确适用的共同说明，再核对候选两端；不可按候选或另一问倒填。
first_own/second_own是本人的两种处理状态；first_exposure/second_exposure是该问实际指定的同伴状态。自己开与不开只确定own，不决定exposure。说明“有邻居开记1”只是编码定义，不能推出每问都限定邻居状态为1；第一问的限定也不自动适用于第二问。
减去方向还要按本问的结果含义核对：问节省或减少多少时通常是原方案减新方案；问新方案相对原方案的变化时是新减旧，不固定为own=1减own=0。
peer_basis：本问明确指定用THIS_QUESTION；原文明确共同适用或明确反向比较同一对情形用EXPLICIT_SHARED；没说用NOT_STATED，非局部状态目标用NOT_APPLICABLE，相互矛盾用CONFLICTING。后面三种的exposure字段均留null。引用本问及适用范围的原句，不引用别问作为本问依据。
已知own但同伴状态未知时，源分解可保留own，候选first/second可留null（当前Arm合同不能填半个事件），原问必须保留。候选填写任何没有原文支持的状态，判READING_ERROR并重读，不默认批准，也不要求用户认可模型猜测。已明确超出入口范围的目标也不能编造两端或删去原问；由规划器解释已知边界，不为用不到的字段追问。
'''
    request['user_prompt']=json.dumps(body,ensure_ascii=False)
    return request


def check(case, reading, audit, version, raw, *, current=False):
    if version is None and raw is None and not current:
        return audit
    legacy = version == LEGACY_VERSION and not current
    if (version != VERSION and not legacy) or not isinstance(raw,list):
        raise ValueError('LOCAL_TARGET_EVENT_AUDIT_REQUIRED')
    expected={f'targets.{i}':x['value'] for i,x in enumerate(reading['targets'])}
    if sorted(x.get('field','') for x in raw)!=sorted(expected):
        raise ValueError('LOCAL_TARGET_EVENT_AUDIT_COVERAGE')
    checked=[]
    for item in raw:
        scope=Scope.model_validate(item).model_dump(mode='json')
        scope['evidence']=shared.resolve_evidence(case,scope['evidence'])
        shared.check_citations(scope['evidence'],shared.sources(case))
        unknown=scope['peer_basis'] in ('NOT_STATED','NOT_APPLICABLE','CONFLICTING')
        if unknown and any(scope[k] is not None for k in ('first_exposure','second_exposure')):
            raise ValueError('LOCAL_TARGET_EVENT_UNKNOWN_PEER_HAS_VALUE')
        t=expected[scope['field']];errors=[]
        if not needs_rule(reading,t,legacy=legacy):
            if scope.get('remaining_basis') not in (None,'NA') or scope.get('remaining_evidence'):
                raise ValueError('UNEXPECTED_REMAINING_RULE')
            scope.pop('remaining_basis',None)
            scope.pop('remaining_evidence',None)
        elif not legacy or any(k in item for k in ('remaining_basis','remaining_evidence')):
            basis = scope.get('remaining_basis')
            if basis in (None, 'NA') or not scope.get('remaining_evidence'):
                raise ValueError('QUOTA_COMPARISON_RULE_AND_CITATIONS_REQUIRED')
            ev = shared.resolve_evidence(case, scope['remaining_evidence'])
            shared.check_citations(ev, shared.sources(case))
            scope['remaining_evidence'] = ev
            required = {'PER_ARM_DRAW':'ORIGINAL_DESIGN_CONDITIONAL',
                        'SAME_OTHERS':'OTHER', 'OTHER':'OTHER'}.get(basis)
            f = next(x for x in audit['findings'] if x['field']==scope['field'])
            if required and required != t['remaining_assignment'] and f['verdict']=='MATCH':
                f.update(verdict='READING_ERROR', question=None, evidence=ev,
                         reason='The remaining assignments in this comparison differ from the source instruction. '
                                'Check the two arms against the original target and any explicit clarification.')
        else:
            # Historical certificates predate this audit attribute.
            scope.pop('remaining_basis',None)
            scope.pop('remaining_evidence',None)
        for arm in ('first','second'):
            wanted={k:scope[arm+'_'+k] for k in ('own','exposure')};got=t[arm]
            if got is not None and any(got[k]!=wanted[k] for k in wanted):errors.append(arm)
            elif got is None and all(v is not None for v in wanted.values()):errors.append(arm)
        finding=next(f for f in audit['findings'] if f['field']==scope['field'])
        if errors and finding['verdict']=='MATCH':
            finding.update(verdict='READING_ERROR',question=None,evidence=scope['evidence'],
                reason='本问原文的本人/同伴状态与候选两端不一致（'+','.join(errors)+'）；不得借用另一问的同伴条件或把编码定义当作本问限定。按原文重读，未知保留空值，不补条件。')
        checked.append(scope)
    audit.update(local_target_event_version=version,local_target_events=checked)
    return audit
