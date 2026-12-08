"""Select a reading contract from source attributes, never from answer success."""
import json
from typing import Generic,Literal,TypeVar
from pydantic import Field
from .population_ate_reading import Strict
from . import joint_reading as source
from .compact_study import digest

T=TypeVar('T')
class Claim(Strict,Generic[T]):
    value:T
    evidence:list[source.Citation]

class Scope(Strict):
    binding:str
    scientific_approval:Literal[False]
    single_question:Claim[bool | None]
    target:Claim[Literal['LOCAL_MEAN','LOCAL_CONTRAST','FIXED_POLICY_LEVEL','FIXED_POLICY_CONTRAST','FINITE_POLICY_MIXTURE_MEAN','FINITE_POLICY_MIXTURE_CONTRAST','OTHER','UNKNOWN']]
    assignment:Claim[Literal['RANDOMIZED','SELF_SELECTED','OTHER','UNKNOWN']]
    mean_constraints:Claim[Literal['DECLARED','NOT_STATED','UNKNOWN']]
    local_scope: Claim[Literal['STANDARD','SCOPED_OR_MULTIPLE','UNKNOWN']] | None = None
    policy_information:Claim[Literal['FULL_ASSIGNMENT_INFORMATION','SIGNATURE_MEANS','BOUNDED_MEAN_MODEL','FINITE_SAMPLE_RECORDS','OTHER','UNKNOWN']] | None = None
    target_changed_by_reply: Claim[bool | None] | None = None

RULES='''从全部原文和附件核对问题的形状，输出JSON，不解题，不选择更容易识别的目标，不批准科学条件。
local_scope只描述局部问题：有多问、明确子群或自定义评价权重时SCOPED_OR_MULTIPLE，单问全体等权时STANDARD，非局部或不明UNKNOWN。多问不要只保留第一问；目标均为局部比较时target仍为LOCAL_CONTRAST，single_question=false。
问题数按用户实际要求回答的目标数确定；资料表有多个均值格子、对多名对象分别记录结果、列出可用的若干信息，不等于提出多问。全体等权仍为STANDARD；不能因列出完整名单或等权系数而改成子群或自定义权重。
LOCAL_MEAN是某一明确本人/同伴状态下的平均结果；一批问题混合局部均值与局部差值仍按LOCAL_CONTRAST保留整批，不改成固定全网政策。
LOCAL_CONTRAST是比较本人/同伴状态，未固定其他对象的完整安排；即使关系图只有几个节点，也不能改成两份全网固定名单。
FIXED_POLICY_LEVEL/CONTRAST是一份完整安排的均值/两份完整安排之差；FINITE_POLICY_MIXTURE_MEAN是未来按给定概率选择多份完整政策求平均；FINITE_POLICY_MIXTURE_CONTRAST是两套这种政策混合的平均结果之差。
assignment只读实际处理怎样产生：由抽签分配RANDOMIZED；对象自行选择SELF_SELECTED。已知实际联合概率、某种因子分解或声明可比较性，均不能证明实施过随机抽签。资料内的混合构成项也不一定是未来政策混合。
区分随机分配的性质和具体概率规则：原文明示实际随机抽取，但尚未说明独立抽签、固定名额、分组或各名单概率时，assignment仍为RANDOMIZED。缺少的具体规则由后续设计字段保持未知并追问；不能据此填写任何设计或概率。UNKNOWN仅指实际是否随机分配也没有说明。审核reader_scope时也遵循这一区分，不能把“具体联合规则未知”判成“随机性质未知”。
mean_constraints指明确提到的额外均值等式、不等式或均值顺序，包括待定/不采用的声明；只说需要求均值、已知条件均值表或可比较性不是额外均值约束。
区分具体关系与概括性闭合声明：明确给出一条均值关系及其采用态度用DECLARED；仅说“没有其他限制”“不另加效果不降、均值顺序等限制”表示没有具体额外关系，用NOT_STATED，不为这类闭合说明另选联合约束入口。后续详细读取仍须保留原文态度，不能因此删除材料里实际给出的关系。
policy_information只读政策问题已有资料的形式：FULL_ASSIGNMENT_INFORMATION为完整安排的总体律或对应条件均值；SIGNATURE_MEANS为本人和同伴状态的总体条件均值；BOUNDED_MEAN_MODEL为明确给出了结果/均值范围的有限均值模型。单纯二元结果定义或希望求界不足以认定完整有限模型。mean_sufficiency（本人和同伴状态决定平均结果）是充分性前提，不是这里的额外均值等式或顺序。多种资料并存须在引用中保留。上述有限模型或额外均值约束优先联合均值读取的规则，仅用于固定政策目标；不能套用到观察性LOCAL_CONTRAST。观察性局部比较仍保留原平均方式和总体资料，由观察性局部读取合同同时表达额外均值关系；不能因mean_constraints=DECLARED就判定该入口有误。有限逐对象或逐次观测记录用FINITE_SAMPLE_RECORDS，不将其当完整均值模型。非政策问题的policy_information留UNKNOWN，不把局部状态均值误当成政策信息。每次新读取均填写policy_information，不能从模型答案的POINT/PARTIAL反推。
未知留UNKNOWN/null；未声明额外均值关系可填NOT_STATED。单一问题single_question=true，多问题false，不明确null。除UNKNOWN/null/NOT_STATED外均给原文片段引用。可以引用多段。'''

def binding(case):return digest(['network-source-route/1',case])

def request(case,feedback=None,continuation=None):
    schema=Scope.model_json_schema()
    schema['properties']['binding']['const']=binding(case)
    source.fragment_citation_schema(schema,case)
    schema.setdefault('required',[]).append('policy_information')
    schema['required'].append('local_scope')
    return dict(system_prompt=RULES,user_prompt=json.dumps(dict(binding=binding(case),
        source_catalog=source.sources(case),source_descriptions=source.source_descriptions(case),
        output_schema=schema,format_feedback_not_evidence=feedback,
        clarification_handoff_not_evidence=continuation),ensure_ascii=False)+(
        '\n这是用户回答追问后的同一研究。对照原问题、上次已审核的目标和新增回答；仅确认一项科学前提不改变比较对象。target_changed_by_reply必须给出当前判断；若改变目标须引用本次回答中改变目标的原话。保留真实修改，不能为了沿旧路线忽略用户的新目标。' if continuation else ''))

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

def continuation(case,previous_case,report):
    """Carry audited intent, not approval, across an append-only clarification."""
    from copy import deepcopy
    from . import observational_effect_source,iv_source_reading,local_bundle_reading
    if not previous_case or not report:return None
    before=deepcopy(case);before['sources']=previous_case['sources']
    if before!=previous_case or case['sources'][:len(previous_case['sources'])]!=previous_case['sources']:return None
    added=case['sources'][len(previous_case['sources']):]
    e=report.get('joint_entry') or {};sel=report.get('reader_selection') or {}
    readers={'NETWORK_OBSERVATIONAL_EFFECTS':observational_effect_source,
        'BINARY_IV_SOURCE':iv_source_reading,'NETWORK_LOCAL_BUNDLE':local_bundle_reading,
        'DAG_SINGLE_SOURCE':source,'DAG_JOINT_ID':source,'DAG_EVENT_CONTRAST':source}
    reader=readers.get(e.get('operation'))
    if reader is None and sel.get('reader')==observational_effect_source.FAMILY:reader=observational_effect_source
    if not added or reader is None or e.get('case_sha256')!=digest(previous_case):return None
    s=reader.inspect(previous_case,e['reading']);a=reader.check_audit(previous_case,s,e['audit'])
    target_findings=[f for f in a['findings'] if f['field'] in ('target_scope_crosscheck','facts.target','target','dag_target') or f['field'].startswith('targets.')]
    if not target_findings or any(f['verdict']!='MATCH' for f in target_findings):return None
    if not report.get('clarification_questions'):return None
    if reader is observational_effect_source:
        target=s['facts']['target'];study=s['facts']['study'];conditioning=s['facts']['conditioning']
    else:
        target=(s.get('dag_target') or s.get('target') or {}).get('value',s.get('targets'))
        study=(s.get('study') or s.get('graph') or {}).get('value');conditioning=None
    return dict(previous_case_sha256=digest(previous_case),previous_reading_binding=reader.binding(previous_case,s),
        source_scope=deepcopy(sel.get('source_scope')),target=deepcopy(target),
        study=deepcopy(study),conditioning=deepcopy(conditioning),previous_operation=e.get('operation'),
        questions=deepcopy(report['clarification_questions']),reply_source_ids=[x['source_id'] for x in added],
        scientific_approval=False)

def audit_attributes(scope):
    """Only asserted route attributes constrain the downstream source audit.

    UNKNOWN means the classifier did not determine a value. The full reader
    must resolve it from sources or preserve a real gap; it must not be forced
    to repeat the classifier's uncertainty or approve an inferred design.
    """
    keys=['target','assignment','single_question']
    if scope['target']['value'] not in ('LOCAL_MEAN','LOCAL_CONTRAST'):
        keys+=['mean_constraints','policy_information']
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
    if t=='LOCAL_CONTRAST' and a=='SELF_SELECTED':return 'NETWORK_OBSERVATIONAL_EFFECTS'
    if t in ('FIXED_POLICY_LEVEL','FIXED_POLICY_CONTRAST','FINITE_POLICY_MIXTURE_MEAN','FINITE_POLICY_MIXTURE_CONTRAST') and a=='SELF_SELECTED':return 'NETWORK_OBSERVATIONAL_POLICY'
    if t in ('FINITE_POLICY_MIXTURE_MEAN','FINITE_POLICY_MIXTURE_CONTRAST') and a in ('RANDOMIZED','UNKNOWN'):
        info=(scope.get('policy_information') or {}).get('value')
        if scope['mean_constraints']['value']=='DECLARED' or info=='BOUNDED_MEAN_MODEL':
            return 'NETWORK_JOINT_MEANS'
        return 'NETWORK_FINITE_POLICY'
    # A bounded finite model need not have additional equalities or orders.
    # Its supported information, completeness and scientific gates remain in
    # the selected reader and native planner, not in this routing inventory.
    if t in ('FIXED_POLICY_LEVEL','FIXED_POLICY_CONTRAST') and a in ('RANDOMIZED','UNKNOWN'):
        info=(scope.get('policy_information') or {}).get('value')
        if scope['mean_constraints']['value']=='NOT_STATED' and info in ('FULL_ASSIGNMENT_INFORMATION','SIGNATURE_MEANS','FINITE_SAMPLE_RECORDS'):
            return 'NETWORK_FINITE_POLICY'
        return 'NETWORK_JOINT_MEANS'
    return None
