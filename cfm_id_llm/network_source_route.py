"""Select a reading contract from source attributes, never from answer success."""
import json
from typing import Generic,Literal,TypeVar
from pydantic import Field
from .population_ate_reading import Strict
from . import joint_reading as source
from .compact_study import digest
from .information_semantics import SOURCE_ROLES
from .source_roles import MEAN_INDEX_RULE

T=TypeVar('T')
OBSERVATIONAL_ASSIGNMENTS = frozenset({'SELF_SELECTED', 'NONRANDOM_ALLOCATION'})
_FIXED = ('FIXED_POLICY_LEVEL', 'FIXED_POLICY_CONTRAST')
_MIXTURE = ('FINITE_POLICY_MIXTURE_MEAN', 'FINITE_POLICY_MIXTURE_CONTRAST')
_POLICY_HINTS = ('mean_constraints', 'policy_information', 'policy_mean_index')

class Claim(Strict,Generic[T]):
    value:T
    evidence:list[source.Citation]

class Scope(Strict):
    binding:str
    scientific_approval:Literal[False]
    single_question:Claim[bool | None]
    target:Claim[Literal['LOCAL_MEAN','LOCAL_CONTRAST','FIXED_POLICY_LEVEL','FIXED_POLICY_CONTRAST','FINITE_POLICY_MIXTURE_MEAN','FINITE_POLICY_MIXTURE_CONTRAST','RESPONSIVE_POLICY','OTHER','UNKNOWN']]
    assignment:Claim[Literal['RANDOMIZED','SELF_SELECTED','NONRANDOM_ALLOCATION','OTHER','UNKNOWN']]
    mean_constraints:Claim[Literal['DECLARED','NOT_STATED','UNKNOWN']]
    local_scope: Claim[Literal['STANDARD','SCOPED_OR_MULTIPLE','UNKNOWN']] | None = None
    policy_information:Claim[Literal['FULL_ASSIGNMENT_INFORMATION','SIGNATURE_MEANS','BOUNDED_MEAN_MODEL','FINITE_SAMPLE_RECORDS','OTHER','UNKNOWN']] | None = None
    policy_mean_index:Claim[Literal['FULL_ASSIGNMENT','OWN_AND_PEER','MIXED','UNKNOWN']] | None = None
    target_changed_by_reply: Claim[bool | None] | None = None

RULES='''从全部原文和附件核对问题的形状，输出JSON，不解题，不选择更容易识别的目标，不批准科学条件。
local_scope只描述局部问题：有多问、明确子群或自定义评价权重时SCOPED_OR_MULTIPLE，单问全体等权时STANDARD，非局部或不明UNKNOWN。多问不要只保留第一问；目标均为局部比较时target仍为LOCAL_CONTRAST，single_question=false。
问题数按用户实际要求回答的目标数确定；资料表有多个均值格子、对多名对象分别记录结果、列出可用的若干信息，不等于提出多问。全体等权仍为STANDARD；不能因列出完整名单或等权系数而改成子群或自定义权重。
LOCAL_MEAN是某一明确本人/同伴状态下的平均结果；一批问题混合局部均值与局部差值仍按LOCAL_CONTRAST保留整批，不改成固定全网政策。
LOCAL_CONTRAST是比较本人/同伴状态，未固定其他对象的完整安排；即使关系图只有几个节点，也不能改成两份全网固定名单。
FIXED_POLICY_LEVEL/CONTRAST是一份完整安排的均值/两份完整安排之差；FINITE_POLICY_MIXTURE_MEAN是未来按给定概率选择多份完整政策求平均；FINITE_POLICY_MIXTURE_CONTRAST是两套这种政策混合的平均结果之差。
Separate how the historical study assigned treatment (assignment) from how the proposed policy would choose a plan (target). Cite each rule separately. If either proposed arm selects among complete plans in response to changing circumstances, use RESPONSIVE_POLICY, even when overall shares are reported. This reader can record that dependence. Do not equate historical shares with an external draw. This applies only to a proposed decision rule, not historical self-selection, evaluation weights or a policy explicitly fixed within each pre-defined stratum.
assignment只看历史实际安排。随机分配用RANDOMIZED，对象自行选择用SELF_SELECTED。明确由他人、组织或业务规则非随机分配用NONRANDOM_ALLOCATION。后两者只进入观察资料的读取，不代表已采用可比性。过去的决定方式与将来想试的政策分开判断。仅给实际概率、因子分解或声称可比不能证明如何分配。
Classify how assignments actually occurred. Use NONRANDOM_ALLOCATION for documented nonrandom decisions by another party or an operational rule. A proposed allocation, a known distribution, or silence about a lottery does not establish this. Keep an unspecified process UNKNOWN and an incompatible or mixed mechanism OTHER.
区分随机分配的性质和具体概率规则：原文明示实际随机抽取，但尚未说明独立抽签、固定名额、分组或各名单概率时，assignment仍为RANDOMIZED。缺少的具体规则由后续设计字段保持未知并追问；不能据此填写任何设计或概率。UNKNOWN仅指实际是否随机分配也没有说明。审核reader_scope时也遵循这一区分，不能把“具体联合规则未知”判成“随机性质未知”。
mean_constraints指明确提到的额外均值等式、不等式或均值顺序，包括待定/不采用的声明；只说需要求均值、已知条件均值表或可比较性不是额外均值约束。
区分具体关系与概括性闭合声明：明确给出一条均值关系及其采用态度用DECLARED；仅说“没有其他限制”“不另加效果不降、均值顺序等限制”表示没有具体额外关系，用NOT_STATED，不为这类闭合说明另选联合约束入口。后续详细读取仍须保留原文态度，不能因此删除材料里实际给出的关系。
policy_information只读政策问题已有资料的形式：FULL_ASSIGNMENT_INFORMATION为完整安排的总体律或对应条件均值；SIGNATURE_MEANS为本人和同伴状态的总体条件均值；BOUNDED_MEAN_MODEL为明确给出了结果/均值范围的有限均值模型。单纯二元结果定义或希望求界不足以认定完整有限模型。mean_sufficiency（本人和同伴状态决定平均结果）是充分性前提，不是这里的额外均值等式或顺序。多种资料并存须在引用中保留。上述有限模型或额外均值约束优先联合均值读取的规则，仅用于固定政策目标；不能套用到观察性LOCAL_CONTRAST。观察性局部比较仍保留原平均方式和总体资料，由观察性局部读取合同同时表达额外均值关系；不能因mean_constraints=DECLARED就判定该入口有误。有限逐对象或逐次观测记录用FINITE_SAMPLE_RECORDS，不将其当完整均值模型。非政策问题的policy_information留UNKNOWN，不把局部状态均值误当成政策信息。每次新读取均填写policy_information，不能从模型答案的POINT/PARTIAL反推。
未知留UNKNOWN/null；未声明额外均值关系可填NOT_STATED。单一问题single_question=true，多问题false，不明确null。除UNKNOWN/null/NOT_STATED外均给原文片段引用。可以引用多段。'''

RULES += '\n' + SOURCE_ROLES + '\nFor mean_constraints: ' + MEAN_INDEX_RULE + (
    ' Use NOT_STATED if the only statements are reuse, ranges or a single-round '
    'scope. A specific additional relation remains DECLARED even if refused. '
    'Keep all independent premises for the full reading.')


def binding(case):return digest(['network-source-route/1',case])

RULES += """
For a policy, record the indexing of any supplied population means separately from
the outcome bounds. In policy_mean_index use FULL_ASSIGNMENT for means per unit
and complete allocation, OWN_AND_PEER for means indexed by own and peer states,
MIXED for both and UNKNOWN if neither is established. Cite the table and the
explanation of its values. A set of allocation flags, one per unit, can encode a
complete allocation. Do not infer the index from a proposal, probability, outcome
range, sample or the presence of links. A bounded model may have either index.
Preserve every extra equality, order or inequality between means separately.
"""


def request(case,feedback=None,continuation=None):
    schema=Scope.model_json_schema()
    schema['properties']['binding']['const']=binding(case)
    source.fragment_citation_schema(schema,case)
    schema.setdefault('required',[]).append('policy_information')
    schema['required'].append('policy_mean_index')
    schema['required'].append('local_scope')
    instructions=RULES
    if continuation:
        schema['required'].append('target_changed_by_reply')
        instructions+=(
            '\n这是用户回答追问后的同一研究。对照原问题、上次已核对的目标和新增回答。'
            'target_changed_by_reply 必须判断目标是否改变，无论是否改变都要引用本轮回答。'
            '补充抽签规则、资料范围或决定前提本身不改变比较对象，相关设计和资料须按全部原文重新判断。'
            '如果回答改变目标，按新目标读取，引用作出改变的原话。')
    return dict(system_prompt=instructions,user_prompt=json.dumps(dict(binding=binding(case),
        source_catalog=source.sources(case),source_descriptions=source.source_descriptions(case),
        output_schema=schema,format_feedback_not_evidence=feedback,
        clarification_handoff_not_evidence=continuation),ensure_ascii=False))

def check(case,raw,continuation=None):
    result=Scope.model_validate(raw).model_dump(mode='json')
    if result['binding']!=binding(case):raise ValueError('NETWORK_SOURCE_ROUTE_STALE')
    for key in ('single_question','target','assignment','mean_constraints'):
        c=result[key];c['evidence']=source.resolve_evidence(case,c['evidence'])
        if c['value'] not in (None,'UNKNOWN','NOT_STATED') and not c['evidence']:
            raise ValueError('NETWORK_SOURCE_ROUTE_EVIDENCE:'+key)
    info=result.get('policy_information')
    local=result.get('local_scope')
    if local is not None:
        local['evidence']=source.resolve_evidence(case,local['evidence'])
        if local['value']!='UNKNOWN' and not local['evidence']:raise ValueError('NETWORK_SOURCE_ROUTE_EVIDENCE:local_scope')
    else:result.pop('local_scope',None)
    if info is not None:
        info['evidence']=source.resolve_evidence(case,info['evidence'])
        if info['value']!='UNKNOWN' and not info['evidence']:
            raise ValueError('NETWORK_SOURCE_ROUTE_EVIDENCE:policy_information')
    else:result.pop('policy_information',None)  # Saved pre-extension route records remain readable.
    index=result.get('policy_mean_index')
    if index is not None:
        index['evidence']=source.resolve_evidence(case,index['evidence'])
        if index['value']!='UNKNOWN' and not index['evidence']:
            raise ValueError('NETWORK_SOURCE_ROUTE_EVIDENCE:policy_mean_index')
    else:result.pop('policy_mean_index',None)
    change=result.get('target_changed_by_reply')
    if continuation:
        if not change or change['value'] is None:raise ValueError('CLARIFICATION_TARGET_CHANGE_UNRESOLVED')
        change['evidence']=source.resolve_evidence(case,change['evidence'])
        reply_ids=set(continuation['reply_source_ids'])
        if not any(e['source_id'].split('#L')[0] in reply_ids for e in change['evidence']):
            raise ValueError('CLARIFICATION_REPLY_EVIDENCE_REQUIRED')
        prior_scope=continuation.get('source_scope')
        if prior_scope and change['value'] is False and result['target']['value']!=prior_scope['target']['value']:
            raise ValueError('UNCHANGED_QUESTION_TARGET_DRIFT: 核对用户补充是否改变原目标；不能把仅确认前提改成完整政策比较')
    elif change is None:result.pop('target_changed_by_reply',None)
    return result

def clarification_label(question):
    """Bound the display label only. Full prompts stay in the review and handoff."""
    if len(question) <= 200:
        return question
    return question[:130].rstrip() + ' … ' + question[-67:].lstrip()


def continuation(case, previous_case, report, *, guarded_updates=False):
    """Compatibility entry point for clients that predate the shared revision flow."""
    from .source_revision import continuation as continue_study
    return continue_study(case, previous_case, report, guarded_updates=guarded_updates)


def scoped_audit(request,scope,clarification_handoff):
    request=dict(request);body=json.loads(request['user_prompt'])
    if scope['target']['value']=='RESPONSIVE_POLICY':
        # A candidate that dropped the dependence cannot be used to approve
        # an ordinary lottery, even if its marginal percentages match.
        target=(body['fields'].get('target') or {}).get('value') or {}
        if not any((target.get(k) or {}).get('value')=='RESPONSIVE'
                   for k in ('draw_rule','reference_draw_rule')):
            raise ValueError('RESPONSIVE_POLICY_SCOPE_MISMATCH: Check the proposed choice rule against its source.')
    # Only attributes actually selecting this reader constrain
    # its route. All study conditions/information are separately
    # and fully audited below; unused routing hints are not a
    # second scientific contract that the reader cannot edit.
    routing_scope=audit_attributes(scope)
    body['reader_scope_to_verify']=routing_scope
    body['reader_scope_contract']=RULES
    body['fields']['coverage']['reader_scope_to_verify']=routing_scope
    # Some policy labels describe overlapping properties of a single table.
    # Retain their citations for the substantive checks, even when the label
    # itself has no say in which reader is invoked.
    if scope['target']['value'] in (*_FIXED,*_MIXTURE,'RESPONSIVE_POLICY'):
        refs=[]
        for key in _POLICY_HINTS:
            if key not in routing_scope:
                for ref in (scope.get(key) or {}).get('evidence',[]):
                    if ref not in refs:refs.append(ref)
        if refs:
            body['fields']['coverage']['policy_sources_to_check']=dict(
                evidence=refs, claims={key:scope[key] for key in _POLICY_HINTS
                    if key not in routing_scope and (scope.get(key) or {}).get('value') not in (None,'UNKNOWN')},
                check=(
                    'Check the original allocation law, how each outcome is indexed, each '
                    'range, every relation between means, and any model closure separately '
                    'against the complete candidate. Verify every claim against the originals. '
                    'Reject any omission or conflict. Full allocation data and a bounded '
                    'response model can coexist. Verify both rather than requiring one '
                    'exclusive label for these independent attributes. The citations are '
                    'pointers, not evidence of adoption.'))
    if clarification_handoff:body['fields']['coverage']['clarification_handoff_not_evidence']=clarification_handoff
    request['user_prompt']=json.dumps(body,ensure_ascii=False)
    request['system_prompt']+='\n按reader_scope_contract独立核对reader_scope_to_verify与原文及当前候选是否一致，包含实际分配方式和局部状态/完整名单的区别；只核对所列的分派属性。未传入的局部范围字段不是固定政策的必填项。完整候选中的人群、权重、全部科学条件和资料范围仍逐项完整审核。路线提示不是证据，不要沿错误入口改问或索要该题不需要的材料。范围不符在coverage中判READING_ERROR。'
    return request


def _uses_policy_hints(target, assignment):
    """These are the only branches choosing between two policy contracts."""
    return target in (*_FIXED,*_MIXTURE) and assignment in ('RANDOMIZED','UNKNOWN')


def audit_attributes(scope):
    """Only asserted route attributes constrain the downstream source audit.

    UNKNOWN means the classifier did not determine a value. The full reader
    must resolve it from sources or preserve a real gap; it must not be forced
    to repeat the classifier's uncertainty or approve an inferred design.
    """
    keys=['target','assignment','single_question']
    if _uses_policy_hints(scope['target']['value'],scope['assignment']['value']):
        keys.extend(_POLICY_HINTS)
    return {k:scope[k] for k in keys if k in scope and scope[k]['value'] not in (None,'UNKNOWN')}


def select(scope):
    if (scope['target']['value'] in ('LOCAL_MEAN','LOCAL_CONTRAST')
            and scope['assignment']['value'] in ('RANDOMIZED','UNKNOWN')):
        # The local source reader can retain an unknown design and obtain a
        # source-audited clarification. Selecting it does not assert randomization;
        # its planner blocks until the actual assignment and premises are known.
        return 'NETWORK_LOCAL_BUNDLE'
    if scope['single_question']['value'] is not True:return None
    t=scope['target']['value'];a=scope['assignment']['value']
    if a in OBSERVATIONAL_ASSIGNMENTS:
        # Who made the choice matters for provenance, not for whether we
        # must check the observational law, support and scientific premises.
        if t=='LOCAL_CONTRAST':
            return 'NETWORK_OBSERVATIONAL_EFFECTS'
        if t in (*_FIXED,*_MIXTURE,'RESPONSIVE_POLICY'):
            return 'NETWORK_OBSERVATIONAL_POLICY'
        return None
    if t=='RESPONSIVE_POLICY':
        # The existing policy reader preserves responsive selection, both
        # arms and any additional restrictions. No fixed-mixture execution.
        if a in ('RANDOMIZED','UNKNOWN'):return 'NETWORK_FINITE_POLICY'
        return None
    if not _uses_policy_hints(t,a):return None
    # A range on unknown outcomes does not turn a full-allocation mean table
    # into an exposure table. The policy planner still has to verify the law,
    # all means, model closure and the actual support of each proposed plan.
    if ((scope.get('policy_information') or {}).get('value')=='BOUNDED_MEAN_MODEL'
            and (scope.get('policy_mean_index') or {}).get('value')=='FULL_ASSIGNMENT'
            and scope['mean_constraints']['value']=='NOT_STATED'):
        return 'NETWORK_FINITE_POLICY'
    if t in _MIXTURE:
        info=(scope.get('policy_information') or {}).get('value')
        if scope['mean_constraints']['value']=='DECLARED' or info=='BOUNDED_MEAN_MODEL':
            return 'NETWORK_JOINT_MEANS'
        return 'NETWORK_FINITE_POLICY'
    # A bounded finite model need not have additional equalities or orders.
    # Its supported information, completeness and scientific gates remain in
    # the selected reader and native planner, not in this routing inventory.
    if t in _FIXED:
        info=(scope.get('policy_information') or {}).get('value')
        if scope['mean_constraints']['value']=='NOT_STATED' and info in ('FULL_ASSIGNMENT_INFORMATION','SIGNATURE_MEANS','FINITE_SAMPLE_RECORDS'):
            return 'NETWORK_FINITE_POLICY'
        return 'NETWORK_JOINT_MEANS'
    return None
