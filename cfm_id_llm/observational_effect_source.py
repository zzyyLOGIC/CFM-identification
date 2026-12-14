"""Default-page source audit around the existing observational reading wire."""
from copy import deepcopy
import json
from importlib.resources import files
from . import network_extended_reading as old,joint_reading as shared
from .compact_study import digest

FAMILY='NETWORK_OBSERVATIONAL_EFFECTS'

def bundle(case):
    return dict(case_id=case['case_id'],question=case['business_question'],documents={x['source_id']:x['text'] for x in case['sources']})

def refs(case):return old.reference_catalog(bundle(case),binding=digest(case),family=old.OBS)

def contract():
    from .network_design_reading import EXPOSURE_GUIDANCE
    return old.SYSTEM+'\n'+shared.SOURCE_INTERPRETATION+'\n'+old.GUIDANCE[old.OBS]+'\n'+EXPOSURE_GUIDANCE+'\n'+old.OBSERVATIONAL_OPERATOR_SEMANTICS+'\n'+old.population_contract.RULE+'\n'+old.population_contract.TIMING_SCOPES+'\n'+files('cfm_id_llm').joinpath('resources/observational_effect/SKILL.md').read_text('utf8')

def request(case,feedback=None):
    req=old.make_request(bundle(case),binding=digest(case),family=old.OBS)
    body=json.loads(req['user']);body['reading_feedback_not_evidence']=feedback
    return dict(system_prompt=req['system']+'\n'+files('cfm_id_llm').joinpath('resources/observational_effect/SKILL.md').read_text('utf8')+'\n后续回复可解决未定项，不能覆盖原文明确矛盾。',user_prompt=json.dumps(body,ensure_ascii=False))

def inspect(case,raw):
    wire=raw.get('wire',raw)
    decoded=old.parse(bundle(case),wire,binding=digest(case),family=old.OBS)
    if 'wire' in raw and (raw.get('facts')!=decoded['facts'] or raw.get('family')!=dict(value=FAMILY)):
        raise ValueError('OBSERVATIONAL_CANONICAL_READING_CHANGED')
    receipts=decoded.get('mean_coverage_expansions')
    if 'wire' in raw and raw.get('mean_coverage_expansions')!=receipts:
        raise ValueError('OBSERVATIONAL_MEAN_COVERAGE_EXPANSION_CHANGED')
    result=dict(family=dict(value=FAMILY),wire=deepcopy(wire),facts=decoded['facts'])
    if receipts:result['mean_coverage_expansions']=receipts
    return result

def repair_path(candidate,path):
    """Map a decoded audit location to the same field in an original wire.

    Only the container prefix differs. Values, references and the allowed
    update set still pass the ordinary bounded-repair and source-audit checks.
    A canonical wrapper is not a model response and is never edited here.
    """
    if path.startswith('facts.'):
        if not isinstance(candidate,dict) or 'wire' in candidate or 'facts' in candidate:return None
        return path[len('facts.'):]
    return path


def fields(case,s):
    locations={v['source_id']:v for v in refs(case)['aliases'].values()}
    out={}
    def walk(x,path):
        if isinstance(x,dict):
            if x.get('source_ids') is not None:
                # The shared audit catalog presents LF line endings. These
                # excerpts are resolved by the program, not authored by the
                # model; use the same lossless convention while preserving
                # the original source IDs and case/fact bindings.
                evidence=[dict(source_id='question' if locations[k]['doc_id']=='__question__' else locations[k]['doc_id'],
                    quote=locations[k]['text'].replace('\r\n','\n').replace('\r','\n')) for k in x['source_ids']]
                out[path]=dict(value=x,evidence=evidence)
            for k,v in x.items():
                if k!='source_ids':walk(v,path+'.'+k)
        elif isinstance(x,list):
            for i,v in enumerate(x):walk(v,path+'.'+str(i))
    walk(s['facts'],'facts')
    # Keep the existing coverage field and historical audit receipt shape.
    # The cross-field question is explicit context, not another semantic claim
    # or a new permission that would invalidate previously replayable receipts.
    out['coverage']=dict(candidate=s['facts'],scientific_declarations_crosscheck=dict(
        assumptions=s['facts']['assumptions'],additional_restrictions=s['facts']['additional_restrictions'],
        not_adopted_declarations=s['facts'].get('not_adopted_declarations',[]),
        unresolved=s['facts']['unresolved'],
        check='将采用态度与全部原文一起核对：同一条件不能一处已采用、另一处待定或不采用。已表达的未知状态不重复成为额外限制。not_adopted_declarations只存放无对应命名字段、明确不采用的其他假设/简化，不是负向数值限制或政策禁令；未决定也不能当拒绝。已有条件的拒绝必须在命名字段保留，不能放进附注后让方法通过。引用不同句子不能掩盖冲突；原文已有明确含义而候选错填时判READING_ERROR，不要求用户补条件。'))
    out['target_scope_crosscheck']=dict(candidate=s['facts']['target'],study=s['facts']['study'],conditioning=s['facts']['conditioning'],
        evaluation_scope=old.population_contract.audit_context(),
        conditional_comparability=s['facts']['assumptions']['full_vector_conditional_exchangeability'],
        check='可比性以哪些变量为条件，须在conditioning_description中按原文保存其调整角色；不能仅引用数据列名。conditioning_matches_fixed_context只有原文支持这些变量就是本次固定背景时才为true；未说明目标固定还是平均时留null。不能从采用可比性自动选择目标平均方式。旧记录没有这些可选属性时仍按原固定背景合同核对，不能要求凭空补字段。')
    if s.get('mean_coverage_expansions'):
        out['coverage']['program_expanded_mean_cells']=dict(receipts=s['mean_coverage_expansions'],
            check='covered_cells由程序按原概率律和关系展开，不是模型逐行抄录。仍须核对all_positive_mean_cells引用确实声明该operator、对象和调整坐标的全部正概率条件均值；只有完整概率表或部分均值行不能支持true。原文有局部缺失、范围缩小或矛盾时判READING_ERROR，不认可推导出的完整覆盖。此展开不授予任何科学假设。')
    descriptive=[i for i,x in enumerate(s['facts']['information']) if x['operator'] in ('OTHER','UNKNOWN','FINITE_SAMPLE')]
    from .partial_assignment_information import declared as partial_assignment
    partial=[i for i,x in enumerate(s['facts']['information']) if partial_assignment(x)]
    if partial:
        out['coverage']['partial_assignment_contract']=dict(indices=partial,
            check='核对完整的处理前分层/配置占比与不完整的处理概率分开记录。population_strata_complete=true不表示分配概率齐全。原文已知数值不得丢成null；原文未知不得补默认概率。整个probabilities=null表示该层或该混合成分的联合规律未知，不默认独立；只有probabilities为字典时才声明该层或成分独立，字典中未知节点值为null。已知混合权重配probabilities=null不会额外假定成分独立；应核对并保留这些权重，不能要求删掉成分而丢失已知信息。混合成分权重仍须全部给定，不重新归一化。只列实际提供的均值格子，保留其来源；结构化字段已完整记录的原始缺项不是需要反复重读的遗漏。不能认可其为完整POINT资料。')
    if descriptive:
        out['coverage']['descriptive_information_contract']=dict(indices=descriptive,
            allowed_fields=list(old.OtherInformation.model_fields),
            check='这些资料使用描述型合同，不具有covered_cells、profiles或adjustment_variable字段。结合study与description核对变量定义/编码、已知分布、均值覆盖与缺项；同一变量、对象和时期的定义已在study中明确保存时，不要求description重复抄写。文件有自己的不同编码、范围或冲突，仍须在对应资料中明确保留，不能借用其他范围的定义。真实遗漏仍判READING_ERROR；原文自身缺少完整概率律而候选准确保留时，应认可读取并保留缺项供数学入口判断，不能要求补造参数或删除缺失配置。')
    return out

def audit_request(case,s):
    req=request(case)
    req['system_prompt']+='\n审核目录facts.*是本轮读取字段的完整展开；字段含义、采用状态和范围仍按同一读取合同核对。'
    return shared.specialized_audit_request(case,s,field_catalog=fields(case,s),source_request=req)
def check_audit(case,s,raw):return shared.check_audit(case,s,raw,field_catalog=fields(case,s))

def semantic_request(case,s):
    from . import observational_condition_evidence
    return observational_condition_evidence.request(case,s)

def check_semantics(case,s,raw,*,historical=False):
    from . import observational_condition_evidence
    if not historical and (not isinstance(raw,dict) or raw.get('schema_version')!=3):
        raise ValueError('CONDITION_EVIDENCE_VERSION_REQUIRED: 本次独立来源清单须为schema_version=3，分别核对科学条件、对象范围与原文引用。')
    return observational_condition_evidence.check(case,s,raw)

def semantic_reconcile_request(case,s,receipt,findings,error=None):
    from . import observational_condition_evidence
    return observational_condition_evidence.reconcile_request(case,s,receipt,findings,error)

binding=shared.binding
