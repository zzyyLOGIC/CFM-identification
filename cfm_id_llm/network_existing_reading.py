"""Unapproved source facts for existing observational and finite-policy methods."""
import json
from importlib.resources import files
from typing import Literal
from pydantic import Field,StrictInt
from . import joint_reading as shared
from .joint_reading import Strict,Claim,Network,Exposure,Design,Condition,MaterialNote
from .information_semantics import GUIDANCE as INFORMATION_SCOPE_GUIDANCE
from . import information_scope_audit
from .observed_records import SampleObservation
from .source_interpretation import condition_schema

CONDITION_CODES=('consistency','fixed_network','finite_means','randomization',
    'full_vector_exchangeability','mean_sufficiency','first_stage_exclusion',
    'selection_on_potential_outcomes_allowed','complete_bounded_model')

class OutcomeRange(Strict):
    node: str | None = Field(
        description='具体站点名称；null表示全站共用同一个范围。'
    )
    lower: str | None = Field(description='范围下限；未知时为null。')
    upper: str | None = Field(description='范围上限；未知时为null。')
    unit: str | None = Field(description='范围单位，如“标准件/班”。')
    period: str | None = Field(default=None, description='范围适用的结果评价期。原文明确涵盖目标时期时逐字复用study.period；不要另写同义说明。处理实施时间与结果评价期分开；确实不同则保留原时期，未说明为null，不为通过检查强行统一。')
    range_basis: Literal[
        'DECLARED_SUPPORT', 'SAMPLE_EXTREMA', 'UNKNOWN'
    ] = Field(description='区分总体适用范围与样本观测最大/最小值。')
    assignment_scope: Literal[
        'ALL_ASSIGNMENTS', 'OBSERVED_ASSIGNMENTS_ONLY', 'UNKNOWN'
    ] = Field(description='该范围适用于哪些完整排班。')


class OutcomeBounds(Strict):
    ranges: list[OutcomeRange]

class UnitConversion(Strict):
    from_unit: str
    to_unit: str
    factor: str = Field(description='原文明示的正有理数，一单位from_unit等于多少to_unit。')

class ResearcherOutcomeRange(Strict):
    node: str | None = Field(
        description='具体站点；null表示全站共用此范围。'
    )
    lower: str
    upper: str
    unit: str
    period: str | None = None
    reply_source_id: str | None = Field(default=None, description='研究者在原问或后续回复中明确补充此范围的实际来源编号，可引用具体行。')
    assignment_scope: Literal['ALL_ASSIGNMENTS'] = Field(
        description='研究者确认此范围适用于所有相关完整排班。'
    )

class Study(Strict):
    treatment: str
    outcome: str = Field(description='原文中的结果含义、单位、编码及已给出的好坏方向；不因方向更有利就倒置目标两端。')
    outcome_unit: str | None = Field(default=None, description='目标结果的计量单位，沿用原文。明确二元指标可写0/1，未知留null。')
    outcome_kind: Literal['binary','continuous','count','unknown'] = Field(description=
        'binary为明确0/1结果，count为次数。continuous沿用原生合同名称，表示按原数值尺度处理的实值结果，'
        '也可包含数值评分；不声明概率分布有密度或无离散取值。结果含义、单位和已知编码必须在outcome保留，'
        '不能把无数值定义的类别自行编码。数值尺度也未说明时填unknown。此字段不提供均值存在许可。')
    period: str = Field(description='结果的评价期；处理实施时间另写在treatment，背景另写在fixed_background。不要把多个时间用途串成一个评价期。范围明确适用于本期时，在相应period字段复用此表达；不同期或未知仍如实保留。')
    fixed_background: str
    regime: Literal['EXPERIMENTAL','OBSERVATIONAL','UNKNOWN']


class Policy(Strict):
    assignment: dict[str,StrictInt]
    probability: str | None
    probability_bounds: list[str] | None = Field(default=None,
        description='When the future policy selection proportion is explicitly a range, preserve [lower,upper] here and probability=null. This is a choice parameter, not missing historical assignment probabilities or an extra outcome constraint.')


class Target(Strict):
    description: str
    quantity: Literal['MEAN','DIFFERENCE','OTHER','UNKNOWN']
    components: list[Policy]
    reference_components: list[Policy] | None = Field(default=None,description='差值的第二端完整政策或有限混合，第一端减第二端。均值目标留null。每端概率分别归一。')
    weights: dict[str,str]
    distribution_complete: bool | None = Field(description='仅指未来随机政策的全部方案是否列全。观察性固定政策填null，不是问历史总体分配表是否列全。')


class Mass(Strict):
    assignment: dict[str,StrictInt]
    probability: str


class SignatureCell(Strict):
    node: str
    own: StrictInt = Field(ge=0,le=1)
    exposure: StrictInt = Field(ge=0)


class SufficiencyScope(Strict):
    covered_nodes: list[str] = Field(description='原文明确采用该假设的对象；不采用或未说明的对象不能列入。')
    scope: Literal['ALL_BINARY_ASSIGNMENTS','LISTED_ASSIGNMENTS','UNKNOWN']
    assignments: list[dict[str,StrictInt]] = Field(description='仅限定若干完整安排时逐一记录；不能将试点出现的安排扩成所有安排。')


class Information(Strict):
    availability: Literal['SYMBOLIC_POPULATION_OPERATOR','FINITE_SAMPLE','UNKNOWN']
    operator: Literal['NODE_FULL_LAW','FULL_JOINT_LAW','ASSIGNMENT_NODE_MEANS','NODE_SIGNATURE_MEANS',
                      'OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS','FINITE_SAMPLE','OTHER','UNKNOWN'] = Field(
        description='NODE_FULL_LAW是逐对象的P(Y_i,完整T)，FULL_JOINT_LAW是P(全部Y,完整T)。区别在结果是否联合，不在T是否完整；分别覆盖所有对象不等于知道全部结果的联合依赖。只有均值不能升级为分布，范围不明用UNKNOWN。')
    outcome_nodes: list[str]
    assignment_cells: list[dict[str,StrictInt]] = Field(description='实验的ASSIGNMENT_NODE_MEANS所覆盖的完整安排。观察性算子的覆盖已随assignment_masses逐行记录，本字段留空。')
    assignment_masses: list[Mass]
    signature_cells: list[SignatureCell] = Field(default_factory=list,description='仅NODE_SIGNATURE_MEANS使用：原资料覆盖的对象、本人0/1和同伴状态格子，不从希望计算的目标倒填。')
    same_scope: bool | None
    complete: bool | None = Field(description='已有资料的覆盖清单是否列完整；不是所有理论状态都有数据，也不是目标已可识别。签名格子只需原样列全实际提供的格子，正支持和目标覆盖由数学库另查。')
    observation: SampleObservation | None = None


class ContextStratum(Strict):
    label: str
    probability: str
    assignment_masses: list[Mass]


class FiniteContextAverage(Strict):
    variable: str = Field(description='需按总体分布平均的共同处理前变量，不是固定取一个值。')
    strata: list[ContextStratum]
    population_complete: bool | None
    pretreatment: bool | None
    shared_distribution: bool | None = Field(description='两政策使用同一总体背景分布。不能将不同政策下的选择分布混用。')


class PopulationMean(Strict):
    node: str
    assignment: dict[str,StrictInt]
    context: str | None = Field(description='有限背景平均时为对应strata.label，无分层则null。')
    value: str


class Reading(Strict):
    family: Claim[Literal['NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY','OTHER','UNKNOWN']]
    study: Claim[Study]
    averaging: Claim[FiniteContextAverage | None] | None = None
    exact_means: Claim[list[PopulationMean] | None] | None = Field(default=None, description="原文明示的精确总体条件均值，不能填样本均值或模型推算值。覆盖所有给出的行，不仅目标行；没有则null。")
    outcome_bounds: Claim[OutcomeBounds | None] | None = None
    outcome_unit_conversions: list[Claim[UnitConversion]] = Field(default_factory=list)
    researcher_supplied_outcome_bounds: list[ResearcherOutcomeRange] = Field(default_factory=list)
    network: Claim[Network]
    design: Claim[Design | None] | None
    exposure: Claim[Exposure] | None
    mean_sufficiency_scope: Claim[SufficiencyScope] | None = None
    target: Claim[Target]
    information: Claim[Information]
    conditions: list[Condition]
    remaining: list[Condition]
    material_notes: list[MaterialNote]=Field(default_factory=list)


def contract():
    # Reuse the same information semantics as the maintained A4 reader. Both
    # the fresh reading and its independent source audit receive this contract.
    return files('cfm_id_llm').joinpath('resources/network_existing/SKILL.md').read_text('utf8')+'\n'+INFORMATION_SCOPE_GUIDANCE+'\n'+shared.SOURCE_INTERPRETATION


def request(case,feedback=None):
    schema=condition_schema(Reading.model_json_schema(),CONDITION_CODES)
    schema['$defs']['Citation']['properties']['source_id']['enum']=list(shared.sources(case))
    return dict(system_prompt=contract(),user_prompt=json.dumps(dict(source_catalog=shared.sources(case),
        source_descriptions=shared.source_descriptions(case),output_schema=schema,
        reading_feedback_not_evidence=feedback),ensure_ascii=False))


def inspect(case,raw):
    s=Reading.model_validate(raw).model_dump(mode='json')
    # Omitted fields are part of the identity of already signed readings.
    for key in ('outcome_bounds','outcome_unit_conversions','researcher_supplied_outcome_bounds','averaging','exact_means'):
        if key not in raw:
            s.pop(key, None)
    if 'outcome_unit' not in raw['study']['value']:
        s['study']['value'].pop('outcome_unit', None)
    if 'mean_sufficiency_scope' not in raw:s.pop('mean_sufficiency_scope',None)
    if 'signature_cells' not in raw['information']['value']:s['information']['value'].pop('signature_cells',None)
    if 'observation' not in raw['information']['value']:s['information']['value'].pop('observation',None)
    obs=s['information']['value'].get('observation');old=raw['information']['value'].get('observation')
    if obs is not None and old is not None and 'treatment_matches_definition' not in old:
        obs.pop('treatment_matches_definition',None)
    if 'reference_components' not in raw['target']['value']:s['target']['value'].pop('reference_components',None)
    for key in ('components','reference_components'):
        for row,old in zip(s['target']['value'].get(key) or [],raw['target']['value'].get(key) or []):
            if 'probability_bounds' not in old:row.pop('probability_bounds',None)
    def walk(value):
        if isinstance(value,dict):
            if 'evidence' in value:
                value['evidence']=shared.resolve_evidence(case,value['evidence'])
                if not value['evidence'] and value.get('status')!='UNKNOWN' and value.get('value',True) is not None:
                    raise ValueError('NETWORK_SOURCE_EVIDENCE_REQUIRED')
            for v in value.values():walk(v)
        elif isinstance(value,list):
            for v in value:walk(v)
    walk(s)
    codes=[x['code'] for x in s['conditions']]
    if len(codes)!=len(set(codes)):raise ValueError('DUPLICATE_SCIENTIFIC_CONDITION')
    return s


def fields(s):
    out={k:v for k,v in s.items() if isinstance(v,dict)}
    for index, conversion in enumerate(s.get('outcome_unit_conversions', [])):
        out[f'outcome_unit_conversions.{index}'] = conversion
    for index, row in enumerate(s.get('researcher_supplied_outcome_bounds', [])):
        out[f'researcher_supplied_outcome_bounds.{index}'] = dict(
            value=row, check='从原问或研究者回复核对站点、时期、单位、上下限和排班适用范围。')
    if any(c['code']=='mean_sufficiency' and c['status']=='ADOPTED' for c in s['conditions']):
        out.setdefault('mean_sufficiency_scope',dict(value=None,evidence=[],check='核对假设适用的对象和完整安排范围，不能按目标扩大。'))
    if s['family']['value']=='NETWORK_FINITE_POLICY':out.setdefault('design',dict(value=None,evidence=[]))
    for k in ('conditions','remaining','material_notes'):
        out.update({f'{k}.{i}':v for i,v in enumerate(s[k])})
    out['target_scope_crosscheck']=dict(target=s['target'],study=s['study'],evidence=s['target']['evidence'])
    out['coverage']=dict(candidate=s)
    return out


def audit_request(case,s):
    return information_scope_audit.augment_request(
        shared.audit_request(case,s,field_catalog=fields(s),reading_contract=contract(),
            reading_schema=condition_schema(Reading.model_json_schema(),CONDITION_CODES)),s)


def check_audit(case,s,raw):
    return information_scope_audit.check(case,s,raw,fields(s))


def check_audit_current(case,s,raw):
    return information_scope_audit.check(case,s,raw,fields(s),current=True)


binding=shared.binding
