"""Unapproved source facts for existing observational and finite-policy methods."""
import json
from importlib.resources import files
from typing import Literal
from pydantic import Field,StrictInt,field_validator
from . import joint_reading as shared
from .joint_reading import Strict,Claim,Network,Exposure,Design,Condition,MaterialNote
from .information_semantics import (GUIDANCE as INFORMATION_SCOPE_GUIDANCE, SINGLE_POLICY_SOURCE,
                                    population_means, separate_records)
from . import information_scope_audit, network_evidence, record_scope
from . import whole_assignment_audit
from .observed_records import MEASUREMENT_GUIDANCE, SampleObservation, ACTION_MEANING, RecordedAction
from .source_interpretation import condition_schema
from . import source_roles
from . import target_data_scope

CONDITION_CODES=('consistency','fixed_network','finite_means','randomization',
    'full_vector_exchangeability','mean_sufficiency','first_stage_exclusion',
    'selection_on_potential_outcomes_allowed','complete_bounded_model',network_evidence.PERIOD_CODE)
REPAIR_CONDITION_SLOTS=source_roles.POLICY_OPTIONAL
ROLE_CONTEXT=source_roles.POLICY_SCOPE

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
    treatment: str = Field(description=ACTION_MEANING)

    @field_validator('treatment',mode='before',json_schema_input_type=RecordedAction)
    @classmethod
    def canonical_treatment(cls, value):
        # Source readers itemize codes once. Existing source bindings and
        # downstream contracts keep their original string representation.
        if isinstance(value,dict):
            return RecordedAction.model_validate(value).description()
        return value

    outcome: str = Field(description='原文中的结果含义、单位、编码及已给出的好坏方向；不因方向更有利就倒置目标两端。')
    outcome_unit: str | None = Field(default=None, description='目标结果的计量单位，沿用原文。明确二元指标可写0/1，未知留null。')
    outcome_kind: Literal['binary','continuous','count','unknown'] = Field(description=
        'binary为明确0/1结果或已直接给出概率的目标事件指示量，count为次数。continuous沿用原生合同名称，表示按原数值尺度处理的实值结果，'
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


DrawRule = Claim[Literal['PRESPECIFIED_RANDOM','RESPONSIVE','UNRESOLVED']]


class Target(Strict):
    description: str = Field(description=(
        'State what each policy sets. Record any explicit changes beyond assignment, '
        'including required responses. Cite any shared response definition for '
        'identical allocations in the same scope. Retain all distinct '
        'restrictions on responses, mechanisms, and populations in their own fields.'))
    quantity: Literal['MEAN','DIFFERENCE','OTHER','UNKNOWN']
    components: list[Policy]
    reference_components: list[Policy] | None = Field(default=None,description='差值的第二端完整政策或有限混合，第一端减第二端。均值目标留null。每端概率分别归一。')
    draw_rule: DrawRule | None = Field(default=None,description=(
        'Explicit selection rule for the first future mixture. Cite the rule itself. '
        'Use PRESPECIFIED_RANDOM for an external lottery with the stated probabilities, '
        'RESPONSIVE for selection based on performance or changing context, UNRESOLVED '
        'for a stated but unclear rule. Absent or a single fixed plan: null.'))
    reference_draw_rule: DrawRule | None = Field(default=None,description=(
        'Same rule for the second mixture only. Never copy the first rule without evidence.'))
    responsive_shares: Claim[Literal['POLICY_MARGINALS','SAMPLE_FREQUENCIES','UNKNOWN']] | None = Field(
        default=None, description=(
            'For a RESPONSIVE arm only, cite what the shares of the complete plans represent. '
            'POLICY_MARGINALS means overall shares specified for the target policy in this study. '
            'SAMPLE_FREQUENCIES means counts or frequencies in observed records only. '
            'Use UNKNOWN if unclear. Overall shares do not imply independent selection.'))
    weights: dict[str,str] = Field(description=(
        'Evaluation weights for every roster unit. Use zero only for explicit exclusions. '
        'For a stated ratio or size-weighted average keep raw relative amounts and choose '
        'PROPORTIONAL_AVERAGE. For equal weighting or shares use exact fractions. '
        'Keep incorrect shares intact. Do not use allocation probabilities as weights.'))
    relative_weights: dict[str,str] | None = Field(default=None, description=(
        'Source ratios retained by the program only for an explicitly proportional average. '
        'Check them against the source, all exclusions, and their normalized shares in weights.'))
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
    scope_dimensions: target_data_scope.Dimensions | None = None
    same_scope: bool | None = Field(description=target_data_scope.rule_for('same_scope') + (
        ' A policy may change the allocation while keeping the same study scope. '
        'When a separate forecast period or setting is requested, check whether the '
        'model or data cover it. Exact numbers alone do not establish that link.'))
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
    design: Claim[Design | None] | None = Field(description=(
        'Only a historical randomized design belongs here. For documented nonrandom '
        'allocation cite the process with value=null. Historical frequencies belong '
        'in information.assignment_masses. Never turn those frequencies into a lottery.'))
    exposure: Claim[Exposure] | None
    mean_sufficiency_scope: Claim[SufficiencyScope] | None = None
    target: Claim[Target]
    information: Claim[Information]
    reported_event: Claim[str] | None = Field(default=None, description=(
        'Only for a directly reported population probability of the requested event. '
        'Copy the event phrase verbatim from the source defining the probabilities and '
        'cite it. Leave null for coded rows, sample rates, unspecified events or other means.'))
    conditions: list[record_scope.RecordCondition]
    remaining: list[Condition] = Field(description=(
        'Additional scientific restrictions not already expressed. Do not duplicate the '
        'scope of the proposed change already in target.description and draw_rule. '
        'For either policy, record the reason a decision depends on current circumstances '
        'in material_notes with its citation, including any link to the outcome. Describing '
        'the selection process alone adds no separate restriction on potential outcomes. '
        'If the source also imposes a causal restriction, independence, order, numerical '
        'relation or other premise beyond that description, retain it separately. '
        'Keep every distinct restriction, refusal, contradiction and unresolved claim.'))
    material_notes: list[MaterialNote]=Field(default_factory=list)


def contract():
    # Reuse the same information semantics as the maintained A4 reader. Both
    # the fresh reading and its independent source audit receive this contract.
    skill = files('cfm_id_llm').joinpath('resources/network_existing/SKILL.md').read_text('utf8')
    return '\n'.join((skill, INFORMATION_SCOPE_GUIDANCE, shared.SOURCE_INTERPRETATION, MEASUREMENT_GUIDANCE,
        network_evidence.CONSISTENCY, source_roles.optional_rules(REPAIR_CONDITION_SLOTS),
        ROLE_CONTEXT, SINGLE_POLICY_SOURCE, EVENT_RULE,
        'A supplied mean table indexed by full allocations remains ASSIGNMENT_NODE_MEANS '
        'when outcomes elsewhere are bounded. Verify complete_bounded_model against '
        'its own scope declaration as specified in the conditions field.'))


EVENT_RULE = """Distinguish a directly supplied probability from a coded outcome column.
If the source gives the exact chance of the requested event by assignment, use
reported_event with a literal phrase from that statement. Keep probabilities on
the 0 to 1 scale. The program represents the event by its indicator. Its mean
is the event probability, even if there is no row-level codebook. Never claim
that the data file used 1 for the event, or infer a probability from a number
in [0,1]. Check event, direction, population, period and units independently.
A question asking for a chance, placement codes or observed proportions alone
do not establish this source. If the event must be reconstructed from coded
observations, verify their mapping. Do not fill missing codes."""


def _can_describe_event(info, study):
    return (population_means(info) and not info.get('observation')
            and info.get('operator') in ('ASSIGNMENT_NODE_MEANS', 'NODE_SIGNATURE_MEANS',
                                         'OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS')
            and study.get('outcome_kind') in ('unknown', 'binary'))


def repair_dependencies(candidate, paths):
    """An optional citation is part of the outcome representation, never a new data source."""
    if (candidate.get('reported_event') is None
            and set(paths).intersection(('study', 'outcome_bounds'))
            and _can_describe_event((candidate.get('information') or {}).get('value') or {},
                                    (candidate.get('study') or {}).get('value') or {})):
        return ('reported_event',)
    return ()


def _bind_reported_event(case, s):
    event = s.get('reported_event')
    if event is None:
        s.pop('reported_event', None)
        return
    info = s['information']['value']
    study = s['study']['value']
    label = event['value']
    shared.check_citations(event['evidence'], shared.sources(case))
    if not label.strip() or not any(label in item['quote'] for item in event['evidence']):
        raise ValueError('REPORTED_EVENT_SOURCE_PHRASE_REQUIRED')
    if not _can_describe_event(info, study) or not study['outcome'].strip():
        raise ValueError('REPORTED_EVENT_REQUIRES_DIRECT_PROBABILITY_MEANS')
    # Only the mathematical outcome changes representation. Do not convert
    # a column, invent a codebook, reverse a probability or supply any means.
    # Scope, mean coverage and domain are checked again by the existing plan.
    study['outcome_kind'] = 'binary'


def request(case,feedback=None):
    schema=condition_schema(Reading.model_json_schema(),CONDITION_CODES)
    target_data_scope.request_dimensions(schema,policy=True)
    separate_records(schema)
    record_scope.wire_schema(schema, record_scope.NETWORK)
    target=schema['$defs']['Target']
    target['properties'].pop('relative_weights')
    target['properties']['weight_basis']=dict(type='string',enum=['NORMALIZED','PROPORTIONAL_AVERAGE'],
        description='Only an explicit weighted average in relative units permits PROPORTIONAL_AVERAGE. '
                    'Absolute shares and percentages, even if incomplete, must stay NORMALIZED.')
    target['required'].append('weight_basis')
    shared.fragment_citation_schema(schema,case)
    return dict(system_prompt=contract(),user_prompt=json.dumps(dict(source_catalog=shared.sources(case),
        source_descriptions=shared.source_descriptions(case),output_schema=schema,
        reading_feedback_not_evidence=feedback),ensure_ascii=False))


def inspect_current(case, raw):
    return inspect(case, raw, current=True)


def inspect(case,raw,*,current=False):
    raw,_=target_data_scope.project(raw,policy=True)
    # The wire form has a basis and one map. Persist both maps for independent
    # source review and replay, while older normalized targets keep their digest.
    claim=raw.get('target') if isinstance(raw,dict) else None
    value=claim.get('value') if isinstance(claim,dict) else None
    if isinstance(value,dict) and 'weight_basis' in value:
        if (value['weight_basis'] not in ('NORMALIZED','PROPORTIONAL_AVERAGE')
                or 'relative_weights' in value or not isinstance(value.get('weights'),dict)
                or not all(isinstance(v,str) for v in value['weights'].values())):
            raise ValueError('POLICY_WEIGHT_BASIS_INVALID')
        normalized,calculation=network_evidence.canonical_target(value)
        normalized.pop('weight_basis')
        if calculation:normalized['relative_weights']=calculation['source_weights']
        raw=dict(raw,target=dict(raw['target'],value=normalized))
    s=Reading.model_validate(raw).model_dump(mode='json')
    if s['information']['value']['scope_dimensions'] is None:
        s['information']['value'].pop('scope_dimensions')
    target=s['target']['value']
    if target['relative_weights'] is None:
        target.pop('relative_weights')
    else:
        _,calc=network_evidence.canonical_target(dict(weight_basis='PROPORTIONAL_AVERAGE',
            weights=target['relative_weights']))
        if not calc or calc['weights']!=target['weights'] or set(target['weights'])!=set(s['network']['value']['nodes']):
            raise ValueError('POLICY_RELATIVE_WEIGHT_MISMATCH')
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
    if not current and obs is not None and old is not None and 'treatment_matches_definition' not in old:
        obs.pop('treatment_matches_definition',None)
    for key in ('reference_components','draw_rule','reference_draw_rule','responsive_shares'):
        if key not in raw['target']['value']:s['target']['value'].pop(key,None)
    for key in ('components','reference_components'):
        for row,old in zip(s['target']['value'].get(key) or [],raw['target']['value'].get(key) or []):
            if 'probability_bounds' not in old:row.pop('probability_bounds',None)
    def walk(value):
        if isinstance(value,dict):
            if 'evidence' in value:
                value['evidence']=shared.resolve_evidence(case,value['evidence'])
                # An unknown optional grouping and no collaborators assert no
                # exposure rule. Keep the slot in fields() for the source audit.
                missing_grouping = value is s.get('exposure') and shared.empty_exposure(value)
                if not value['evidence'] and not missing_grouping and value.get('status')!='UNKNOWN' and value.get('value',True) is not None:
                    raise ValueError('NETWORK_SOURCE_EVIDENCE_REQUIRED')
            for v in value.values():walk(v)
        elif isinstance(value,list):
            for v in value:walk(v)
    walk(s)
    _bind_reported_event(case, s)
    codes=[x['code'] for x in s['conditions']]
    if len(codes)!=len(set(codes)):raise ValueError('DUPLICATE_SCIENTIFIC_CONDITION')
    return s


def fields(s):
    out={k:v for k,v in s.items() if isinstance(v,dict)}
    if s.get('reported_event'):
        out['reported_event'] = dict(s['reported_event'], check=(
            'Verify that the source supplies probabilities of this exact target event '
            'directly. Reject a different event, units, reference population, mere '
            'codebook, sample rate or unexplained column. The binary indicator is an '
            'analytical definition. It makes no assertion about individual records.'))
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
    out['target_scope_crosscheck']=dict(target=s['target'],study=s['study'],evidence=s['target']['evidence'],
        check='Verify what changes and what remains fixed. Flag a duplicate policy definition '
              'misclassified as a separate scientific constraint, as well as any omitted constraint.')
    target=s['target']['value']
    if target['quantity'] in ('MEAN','DIFFERENCE') and target['components']:
        # This describes the mathematical input, not a fact about the study.
        out['target_scope_crosscheck']['operator_definition']=(
            'The assignment components set treatment allocations. Outcomes are evaluated '
            'under those allocations, not fixed by them. Check this interpretation against '
            'the cited study. Reject omitted changes to responses, timing, versions or '
            'other interventions. A description need not restate the operator definition.')
    if 'relative_weights' in s['target']['value']:
        out['target_scope_crosscheck']['check']+=(
            ' Independently verify that the source requests a proportional average with these '
            'relative weights. Check every ratio, exclusion and resulting share. Reject rescaling '
            'of absolute shares, an incomplete table, unstated exclusions or changed weights.')
    for key in ('draw_rule','reference_draw_rule'):
        claim=s['target']['value'].get(key)
        if claim is not None:
            out['target.value.'+key]=dict(**claim,check=(
                'Independently check which future mixture this rule governs, what it depends on, '
                'and whether any other intervention or outcome restriction was omitted.'))
    shares=s['target']['value'].get('responsive_shares')
    if shares is not None:
        out['target.value.responsive_shares']=dict(**shares,check=(
            'Verify the scope and source of all plan shares. Require the shares of the proposed '
            'policy in this population. Reject sample-only rates, historical study design '
            'probabilities, or within-group rates presented as policy marginals.'))
    out['coverage']=dict(candidate=s,check=(
        'Check the information claim together with cited DATA_DESCRIPTION notes. '
        'For any omitted sample, identify evidence of its availability for analysis. '
        'Flag missing coverage, unrepresented sources and unsupported combinations. '
        'Check all scientific restrictions separately.'))
    return out


def audit_request(case,s):
    request = information_scope_audit.augment_request(
        shared.audit_request(case,s,field_catalog=fields(s),reading_contract=contract(),
            reading_schema=record_scope.review_schema(condition_schema(Reading.model_json_schema(),CONDITION_CODES))),s)
    return whole_assignment_audit.augment(request, s)


def _audited(case, s, raw, *, current=False, **kwargs):
    raw = dict(raw)
    roles = raw.pop(whole_assignment_audit.KEY, None)
    audit = information_scope_audit.check(case, s, raw, fields(s), current=current, **kwargs)
    return whole_assignment_audit.check(s, audit, roles)


def check_audit(case,s,raw):
    return _audited(case, s, raw)


def check_audit_current(case,s,raw):
    return _audited(case, s, raw, current=True)


def check_bound_policy(case, s, report, decision):
    """Old completed adaptive policies required all previous audits too.

    Only an exact replay of the previous decision and certificate may omit
    the later premise classification. New or pending requests cannot.
    """
    entry = report['joint_entry']
    raw = entry['audit']
    sheet = dict(report.get('condition_review') or {})
    token = sheet.pop('binding', None)
    proof = report.get('proof') or {}
    from .compact_study import digest
    previous = ('network_premises' not in raw and entry.get('completed') is True
                and report.get('independent_replay') is True and decision == report.get('review_record')
                and isinstance(decision, dict) and proof.get('certificate')
                and token == decision.get('binding') == proof.get('review_binding') == digest([sheet, raw])
                and proof.get('source_binding') == shared.binding(case, s)
                and proof.get('certificate') == entry['native_result']['certificate'])
    return _audited(case, s, raw, current=True, bound_legacy_policy=previous)


binding=shared.binding
