"""Unapproved input contracts for maintained native network methods.

The model reads targets, information and declarations. It never chooses a
theorem or approves a declaration. All three families share the source wire.
"""
from copy import deepcopy
from functools import partial
from fractions import Fraction
from typing import Literal,Annotated,Union
from pydantic import Field, StrictInt, field_validator, model_serializer, model_validator
from .network_policy_reading import (Record, Cited, Declaration, Study, Assignment,
    Exposure, FirstStageExclusion, Assumptions, Information, Note, documents, exact_number)
from .network_effect_reading import LocalArm, EffectInformation
from .network_observational_policy_reading import Regime, Conditioning, AssignmentMass, request_for_model
from .source_reference_wire import catalog, expand
from . import network_population_contract as population_contract
from .observational_mean_relations import MeanRelation, GUIDANCE as MEAN_RELATION_GUIDANCE

ARM='NETWORK_RANDOMIZED_ARM_FACTS'
MIX='NETWORK_FINITE_POLICY_FACTS'
OBS='NETWORK_OBSERVATIONAL_EFFECT_FACTS'
FAMILIES=(ARM,MIX,OBS)

class ArmTarget(Cited):
    population: list[str] | None
    first: LocalArm
    averaging: Literal['ORIGINAL_DESIGN_CONDITIONAL','OTHER','UNKNOWN']
    population_fixed_before_assignment: Declaration = Field(description=population_contract.RULE)

class PolicyComponent(Cited):
    assignment: dict[str,StrictInt]
    weight: str | None
    @field_validator('weight')
    @classmethod
    def probability(cls,v):
        exact_number(v)
        if v is not None and not 0<Fraction(v)<=1:raise ValueError('POSITIVE_POLICY_WEIGHT_REQUIRED')
        return v

class MixtureTarget(Cited):
    population: list[str] | None
    aggregation: Literal['EQUAL_MEAN','OTHER','UNKNOWN']
    components: list[PolicyComponent]
    policy_distribution_complete: Declaration

class BaseReading(Record):
    reference_context: str = Field(pattern=r'^c[0-9a-f]{12}$')
    study: Study
    additional_restrictions: list[Note] = Field(description=(
        'Only genuine scientific restrictions not already represented by a named field. '
        'For an assumption with its own field, adopted=true, explicitly not adopted=false, '
        'and undecided/unstated=null all belong exclusively in that field with its original sources. '
        'Do not repeat its refusal or pending status here as a new restriction. '
        'Keep separate additional relations, restrictions and real source conflicts; never discard them to pass validation.'))
    unresolved: list[Note] = Field(description=(
        'Genuine unresolved input or interpretation not already retained by another field. '
        'An UNKNOWN target averaging, an undecided named assumption, or a FINITE_SAMPLE information '
        'entry already preserves that uncertainty or limitation: do not repeat it here. '
        'Keep genuine contradictions and unrepresented constraints. A declared symbolic population '
        'law or mean need not have numerical values for an identification formula; absent numeric '
        'estimates alone are not an unresolved identification condition.'))

class ArmReading(BaseReading):
    version: Literal['network-arm-reading-1']
    assignment: Assignment
    exposure: Exposure
    first_stage_exclusion: FirstStageExclusion | None
    assumptions: Assumptions
    target: ArmTarget
    information: list[EffectInformation]

class FinitePolicyInformation(Cited):
    operator: Literal['NODE_FULL_LAW','FULL_JOINT_LAW','ASSIGNMENT_NODE_MEANS','FINITE_SAMPLE','OTHER','UNKNOWN'] = Field(description=(
        'NODE_FULL_LAW: each listed outcome jointly with the COMPLETE treatment vector; '
        'FULL_JOINT_LAW: ALL outcomes jointly with that vector; ASSIGNMENT_NODE_MEANS: conditional means at the explicitly listed complete assignments. '
        'Do not derive extra exposure-cell tables or strengthen a nodewise law to a joint outcome law. Other supplied information must remain OTHER and be described in additional_restrictions.'))
    availability: Literal['SYMBOLIC_POPULATION_OPERATOR','FINITE_SAMPLE','UNKNOWN']
    outcome_nodes: list[str]
    assignment_cells: list[list[StrictInt]] = Field(description='Only explicitly given assignment-cell means; empty for full laws and samples. Symbolic means need no invented numerical values.')

class MixtureReading(BaseReading):
    version: Literal['network-finite-policy-reading-1']
    assignment: Assignment
    first_stage_exclusion: FirstStageExclusion | None
    assumptions: Assumptions
    target: MixtureTarget
    information: list[FinitePolicyInformation]

class ObservationalTarget(Cited):
    kind: Literal['DIRECT_EFFECT','SPILLOVER_EFFECT','LOCAL_TOTAL_EFFECT','OTHER','UNKNOWN']
    operation: Literal['FIRST_MINUS_SECOND','OTHER','UNKNOWN']
    first: LocalArm
    second: LocalArm
    population: list[str] | None
    aggregation: Literal['SINGLE','EQUAL_MEAN','WEIGHTED_MEAN','OTHER','UNKNOWN']
    aggregation_weights: dict[str,str] | None = Field(default=None,description=(
        'For WEIGHTED_MEAN, the explicitly supplied nonnegative weight of each population member, '
        'as exact rational strings summing to one. Preserve all weights; never normalize or substitute equal weights. '
        'Leave null when the actual weights are missing, and for other aggregation modes. '
        'These are target facts, not additional scientific restrictions.'))
    weights_fixed_before_treatment: Declaration | None = Field(default=None,description=(
        'For a weighted target, retain whether the evaluation weights were fixed before treatment, '
        'with the original source. Population or network timing alone is not evidence for weight timing. '
        'This fact belongs here, not in additional_restrictions.'))
    population_fixed_before_treatment: Declaration = Field(description=population_contract.RULE)
    shared_outcome_and_context: Declaration
    averaging: Literal['OBSERVED_ALLOCATION_CONDITIONAL','SHARED_PRETREATMENT_STRATUM','OWN_AND_NEIGHBOR_BINARY_FEATURE','OTHER','UNKNOWN'] = Field(description=(
        'Target definition, not a method choice: average remaining arrangements by the observed conditional law at fixed W; '
        'or average exposure potential outcomes over a common pretreatment stratum B; or over each object\'s local C_i=(own binary X, number of ALL graph neighbours with X=1). Unknown stays UNKNOWN.'))

    @model_validator(mode='after')
    def check_weights(self):
        from .evaluation_weights import selected
        if self.aggregation_weights is not None:
            selected(dict(population=self.population,aggregation=self.aggregation,aggregation_weights=self.aggregation_weights))
        if self.aggregation!='WEIGHTED_MEAN' and self.weights_fixed_before_treatment is not None:
            raise ValueError('WEIGHT_TIMING_WITHOUT_WEIGHTED_TARGET')
        return self

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        # Historical readings and certificates retain their exact payload.
        return {k:v for k,v in out.items() if k not in ('aggregation_weights','weights_fixed_before_treatment') or v is not None}

class ScopedDeclaration(Declaration):
    covered_nodes: list[str]
    scope: Literal['ALL_BINARY_ASSIGNMENTS','OTHER','UNKNOWN'] = Field(description='处理安排的适用范围，不是协变量范围。ALL_BINARY_ASSIGNMENTS表示声明覆盖所定义的全部本人与同伴处理状态/完整二元安排；按声明给定W、B或C_i不使这个范围变成OTHER。仅在历史安排或部分处理状态成立为OTHER；未说明范围为UNKNOWN。保留原文的条件变量，不能扩大为无条件独立。')

class AnnotatedDeclaration(Declaration):
    """Optional scope is retained and checked, never erased to broaden a claim."""
    covered_nodes: list[str] | None = None
    scope: Literal['ALL_BINARY_ASSIGNMENTS','OTHER','UNKNOWN'] | None = Field(default=None,
        description=ScopedDeclaration.model_fields['scope'].description+
        '范围按声明实际含义判断，不要求出现特定“全部安排”字样。对整份处理选择与所定义潜在结果的条件独立声明，其条件变量不使处理范围变成未知；只对个别状态或个别对象的声明不能扩大。')

    @model_serializer(mode='wrap')
    def serialize(self, handler):
        out=handler(self)
        return {k:v for k,v in out.items() if k not in ('covered_nodes','scope') or v is not None}

class ConditionalDeclaration(AnnotatedDeclaration):
    conditioning_description: str | None = Field(default=None,description=(
        '原文明示这项可比性以哪些处理前变量为条件，保留全体或局部对象范围及变量含义。'
        '不能只在样本列名或引文中保留其调整角色。未说明留null，不猜调整集。'))
    conditioning_matches_fixed_context: bool | None = Field(default=None,description=(
        '上述条件变量是否正是本题conditioning定义的固定背景：明确相同为true，明确另一个调整范围为false，'
        '原文未说明目标如何使用这些变量为null。不能为选中方法把需平均的协变量改成固定背景。'))

    @model_validator(mode='after')
    def named_conditioning_required(self):
        if self.conditioning_matches_fixed_context is not None and not (self.conditioning_description or '').strip():
            raise ValueError('CONDITIONING_DESCRIPTION_REQUIRED_FOR_SCOPE_MATCH')
        return self

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        optional=('covered_nodes','scope','conditioning_description','conditioning_matches_fixed_context')
        return {k:v for k,v in out.items() if k not in optional or v is not None}


class ObservationalAssumptions(Record):
    consistency: AnnotatedDeclaration
    fixed_pretreatment_network: AnnotatedDeclaration = Field(description=(
        '记录本次关系在处理前确定且研究期间固定的声明。若原文只声明这一结构事实，scope留null，'
        '不再另猜一份处理状态范围；covered_nodes按原文记录。若原文明确只对部分对象或处理安排固定，'
        '必须保留对象范围和OTHER，不能用null消除实际限制。UNKNOWN用于原文范围确有未决含义的情形，'
        '不是所有可选scope字段的默认值。'))
    finite_conditional_first_moments: AnnotatedDeclaration = Field(description=(
        '记录原文明示的均值存在性采用态度。原文仅给出结果有限取值范围时，范围单独存入outcome_definition_range，'
        '没有另行存在性声明则本字段value=null；是否由范围推出有限均值由后续检查决定，不能把数学推论写成用户采用决定。'))
    full_vector_conditional_exchangeability: ConditionalDeclaration
    potential_outcome_exposure_sufficiency: ScopedDeclaration = Field(description='Individual potential outcomes, not merely their means, depend only on own treatment and the specified exposure, on all binary assignments for covered_nodes. Exposure definition alone does not imply this.')
    exposure_level_conditional_exchangeability: ScopedDeclaration = Field(description='Exposure potential-outcome mean independence from (own treatment, exposure) given the shared pretreatment B and fixed W. A declaration conditioned only on object-specific C_i belongs to local_covariate_exposure_mean_exchangeability; do not duplicate it here or invent shared B.')
    local_covariate_exposure_mean_exchangeability: ScopedDeclaration = Field(description='Exposure potential-outcome mean independence from (own treatment, exposure) given C_i=(own X, all-neighbour positive-X count) and fixed W. Not exchangeability given the full X vector or shared B. Scope describes which treatment states the declaration covers, separately from conditioning on C_i.')

class BernoulliComponent(Cited):
    weight: str
    probabilities: dict[str,str | None] | None = Field(description='Explicit independent Bernoulli law within this component; null node probabilities remain unknown. Entire null means this component joint law is unspecified, not independent by default.')

class PopulationStratum(Cited):
    label: str
    mass: str
    probabilities: dict[str,str | None] | None

class FeatureProfile(Cited):
    label: str
    mass: str
    features: dict[str,StrictInt]
    probabilities: dict[str,str | None] | None = None
    mixture_components: list[BernoulliComponent] = Field(default_factory=list)

class ConditionalCell(Record):
    node: str
    own: StrictInt
    exposure: StrictInt
    stratum: str | None = None
    own_feature: StrictInt | None = None
    neighbor_feature_count: StrictInt | None = None
    source_ids: list[str] | None = None

    @model_serializer(mode='wrap')
    def serialize(self, handler):
        out=handler(self)
        if self.source_ids is None:out.pop('source_ids',None)
        return out

class ObservationalInformation(Cited):
    availability: Literal['SYMBOLIC_POPULATION_OPERATOR','FINITE_SAMPLE','UNKNOWN']
    outcome_nodes: list[str]
    complete_law_and_mean_scope: Declaration = Field(description='Explicit scope declaration for this population law and its conditional outcome means. For finite tables all positive-mass rows must be listed; does not mean no other scientific restrictions exist.')
    same_study_and_context: Declaration

class FiniteLaw(ObservationalInformation):
    operator: Literal['FINITE_ASSIGNMENT_LAW'] = Field(description='Complete table of actual treatment assignments at fixed W, not a table of pretreatment feature profiles.')
    assignment_masses: list[AssignmentMass] = Field(description='Complete positive-mass assignment table at fixed W, with outcome-node conditional means covering every positive row. Never construct a table from marginals without a stated joint law.')

class ArmMeanInformation(ObservationalInformation):
    population_strata_complete: Declaration | None = Field(default=None,description=(
        'For a PARTIAL assignment law, separately cite whether all pretreatment strata/full feature profiles '
        'and their population masses are supplied. This is not completeness of treatment probabilities or means. '
        'Only relevant to STRATIFIED_ARM_LAW/NODEWISE_ARM_LAW/NODEWISE_MIXTURE_ARM_LAW. '
        'Unknown whole joint laws use probabilities=null; known independent laws with missing marginals '
        'use every node key with explicit null values. Never infer independence for an unknown law.'))
    assignment_law_complete: Declaration | None = Field(default=None,description=(
        'When outcome means are only partially supplied, separately record an explicit statement that the probability '
        'law itself is complete: all stratum/profile masses and all conditional joint treatment laws. '
        'This does not grant missing outcome means. Leave null if this separate completeness is not established. '
        'Keep complete_law_and_mean_scope=false when the mean table is partial.'))
    all_positive_mean_cells: Declaration | None = Field(default=None,description=(
        'Only when the original material explicitly provides conditional outcome means for ALL positive-probability cells '
        'of this operator and its outcome_nodes: value=true with the coverage statement sources, and covered_cells=[]. '
        'The program expands the coordinates using the stated joint law and network. A complete probability law alone '
        'does NOT grant this mean coverage. For a partial/explicit table retain its listed covered_cells and leave this null '
        'or record explicit false. Do not invent cell coordinates or unknown mean values.'))

    @model_validator(mode='after')
    def compatible_law_completeness(self):
        if (self.assignment_law_complete is not None and self.assignment_law_complete.value is False
                and self.complete_law_and_mean_scope.value is True):
            raise ValueError('PROBABILITY_LAW_COMPLETENESS_CONFLICT')
        return self

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        if self.assignment_law_complete is None:out.pop('assignment_law_complete',None)
        if self.population_strata_complete is None:out.pop('population_strata_complete',None)
        if self.all_positive_mean_cells is None:out.pop('all_positive_mean_cells',None)
        return out

class FactorizedLaw(ArmMeanInformation):
    operator: Literal['FACTORIZED_ARM_LAW'] = Field(description='One observational factorized treatment law at fixed W, with unadjusted own/exposure outcome means. Not a law conditional on strata or feature profiles.')
    probabilities: dict[str,str] = Field(description='Stated observational joint law factorizes into the listed node Bernoulli probabilities at fixed W. This is the full assignment law, not merely unrelated marginals, and grants no randomization assumption.')
    covered_cells: list[ConditionalCell] = Field(default_factory=list)

class MixtureLaw(ArmMeanInformation):
    operator: Literal['MIXTURE_ARM_LAW']
    mixture_components: list[BernoulliComponent] = Field(description='Only an explicitly stated mixture of observational factorized laws; a factorized law does not require inventing several mixture components.')
    covered_cells: list[ConditionalCell] = Field(default_factory=list)

class StratifiedLaw(ArmMeanInformation):
    operator: Literal['STRATIFIED_ARM_LAW'] = Field(description='Shared pretreatment B population masses and available within-B independent treatment probabilities and outcome means. Under explicit partial-law declarations, null probabilities preserve unknowns; entire null is an unspecified joint law, not assumed independent.')
    adjustment_variable: str = Field(description='The shared pretreatment B, its definition and labels; different from fixed W.')
    strata: list[PopulationStratum]
    covered_cells: list[ConditionalCell] = Field(default_factory=list)

class NodewiseLaw(ArmMeanInformation):
    operator: Literal['NODEWISE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'] = Field(description='Complete pretreatment X profiles/masses, outcome means indexed by local C_i. ARM has supplied independent probabilities; MIXTURE has explicitly supplied weighted components, not merely several X profiles. Explicit partial assignment laws may preserve unknown node probabilities or whole profile laws as null; unknown whole laws do not gain independence.')
    adjustment_variable: str = Field(description='Each object\'s binary pretreatment X and coding. C_i uses own X and the count of ALL undirected graph neighbours with X=1, even when treatment exposure uses only core partners.')
    profiles: list[FeatureProfile]
    covered_cells: list[ConditionalCell] = Field(default_factory=list)

class SampleScope(Cited):
    treatment_nodes: list[str] = Field(description='与各结果共同记录的完整处理向量覆盖哪些对象；按文件实际覆盖填写，不由目标推测。')
    jointly_observed: bool | None
    conditioning_recorded: bool | None = Field(description='本题固定背景中的处理前调整变量是否也在相应记录或配套资料中明确给出。未知留null，不默认为已观测。')

class SampleArmSupport(Declaration):
    covered_nodes: list[str]
    covers_both_requested_arms: bool | None = Field(description='原文是否采用：给定本题固定处理前背景，每个所列评价对象的两种比较状态在总体中都有正概率。样本中出现过某状态不证明该总体条件；未声明则value=null，不从数据代填。')

class OtherInformation(Cited):
    operator: Literal['FINITE_SAMPLE','OTHER','UNKNOWN']
    availability: Literal['FINITE_SAMPLE','SYMBOLIC_POPULATION_OPERATOR','UNKNOWN']
    outcome_nodes: list[str]
    description: str = Field(description=(
        'What is actually supplied or still unknown, with known population masses, '
        'known probabilities and mean-table coverage preserved. If an incomplete joint law cannot fit a typed '
        'operator, retain all known and missing parts here; do not omit a profile or normalize its remaining masses. '
        'OTHER has no profiles or covered_cells fields: express their known content in this cited description. '
        'Variable definitions/coding already recorded in study need not be repeated here when the same variables, '
        'population and period apply. Different source-specific coding, missing definitions or conflicts must remain explicit. '
        'No invented population model. OTHER information is retained and blocks this adapter.'))
    complete_law_and_mean_scope: Declaration | None = None
    same_study_and_context: Declaration | None = None
    sample_scope: SampleScope | None = None

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        return {k:v for k,v in out.items() if k not in ('complete_law_and_mean_scope','same_study_and_context','sample_scope') or v is not None}

PopulationInformation=Annotated[Union[FiniteLaw,FactorizedLaw,MixtureLaw,StratifiedLaw,NodewiseLaw,OtherInformation],Field(discriminator='operator')]

class OutcomeDefinitionRange(Cited):
    lower: str | None
    upper: str | None
    unit: str | None
    basis: Literal['OUTCOME_DEFINITION','SAMPLE_EXTREMA','OTHER','UNKNOWN']
    scope: Literal['ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES','OBSERVED_ONLY','OTHER','UNKNOWN']

    @field_validator('lower','upper')
    @classmethod
    def finite_bound(cls,value):
        exact_number(value)
        return value

class ObservationalEffectsReading(BaseReading):
    version: Literal['network-observational-effects-reading-1']
    regime: Regime
    conditioning: Conditioning = Field(description='The fixed pretreatment background W held constant across the target. Do not include B or C_i/X being averaged over: those are the adjustment variables in target.averaging and information. Fixed background and averaging distribution are separate target dimensions.')
    exposure: Exposure
    target: ObservationalTarget
    assumptions: ObservationalAssumptions
    information: list[PopulationInformation]
    sample_arm_support: SampleArmSupport | None = Field(default=None,description='有限样本路线的总体正支持声明；未提供则留null。它不是样本频率，也不新增随机化或暴露充分性。')
    not_adopted_declarations: list[Note] = Field(default_factory=list,description=(
        '只保留原文明示本次不采用、且没有对应命名条件字段的其他假设或简化。'
        '是否对应须同时核对保持相同的变量、暴露映射、个体结果或均值、给定条件及对象范围，不能仅按关键词归类。'
        '保留完整含义及引文，不视为本次采用的额外限制。已有命名条件的拒绝仍须填该条件value=false，不能移到这里逃避方法检查。'
        '尚未决定、矛盾、禁止某种处理/政策、限制结果大小的负向约束不能放入此处；它们仍是必要待定事项或真实限制。'))
    mean_relations: list[MeanRelation] = Field(default_factory=list,max_length=16,description='Source-bound relations between the original two potential means; retain scope, role and adoption. '+MEAN_RELATION_GUIDANCE)
    outcome_definition_range: OutcomeDefinitionRange | None = Field(default=None,description=(
        'Only a stated outcome range and unit. Distinguish bounds applying to all original target potential outcomes '
        'from observed sample extrema; never infer a scientific range from a finite table. Unknown stays null. '
        'This named field retains the original definition; do not duplicate it in additional_restrictions.'))

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        if self.outcome_definition_range is None:out.pop('outcome_definition_range',None)
        if self.sample_arm_support is None:out.pop('sample_arm_support',None)
        if not self.mean_relations:out.pop('mean_relations',None)
        if not self.not_adopted_declarations:out.pop('not_adopted_declarations',None)
        return out

# Model-facing fields contain only coordinates used by that declared operator.
# The canonical record above still accepts historical explicit null/empty slots;
# _information_shape rejects any nonempty slot belonging to another operator.
# Absence only fills nonassertions, never probabilities, cells or assumptions.
class ArmCellWire(Record):
    node: str
    own: StrictInt
    exposure: StrictInt
    source_ids: list[str] | None = Field(default=None,description='可选逐行引用；给出时必须来自本次来源目录并接受独立核对。未逐行引用时保留上层资料范围的引用。')

class StratumCellWire(ArmCellWire):
    stratum: str

class NodewiseCellWire(ArmCellWire):
    own_feature: StrictInt
    neighbor_feature_count: StrictInt

class ProfileWire(Cited):
    source_ids: list[str] = Field(description='本条完整X配置、总体质量、已提供的处理概率及明确缺项的共同来源。必须覆盖features、mass以及probabilities/mixture_components的已知内容；上层information的引用不自动成为本条引用。不能用特征分布来源替代处理概率来源，也不能因概率未知省略整条配置。')
    label: str
    mass: str
    features: dict[str,StrictInt]

class FactorizedProfileWire(ProfileWire):
    probabilities: dict[str,str | None] | None

class MixtureProfileWire(ProfileWire):
    mixture_components: list[BernoulliComponent] = Field(description='All components and weights when supplied; empty means the whole profile joint law is unspecified under an explicitly partial assignment law. Do not invent components.')

class FactorizedLawWire(FactorizedLaw):
    covered_cells: list[ArmCellWire] = Field(default_factory=list)

class MixtureLawWire(MixtureLaw):
    covered_cells: list[ArmCellWire] = Field(default_factory=list)

class StratifiedLawWire(StratifiedLaw):
    covered_cells: list[StratumCellWire] = Field(default_factory=list)

class NodewiseLawWire(NodewiseLaw):
    operator: Literal['NODEWISE_ARM_LAW']
    profiles: list[FactorizedProfileWire]
    covered_cells: list[NodewiseCellWire] = Field(default_factory=list)

class NodewiseMixtureLawWire(NodewiseLaw):
    operator: Literal['NODEWISE_MIXTURE_ARM_LAW']
    profiles: list[MixtureProfileWire]
    covered_cells: list[NodewiseCellWire] = Field(default_factory=list)

class ObservationalReadingWire(ObservationalEffectsReading):
    information: list[Annotated[Union[FiniteLaw,FactorizedLawWire,MixtureLawWire,
        StratifiedLawWire,NodewiseLawWire,NodewiseMixtureLawWire,OtherInformation],
        Field(discriminator='operator')]]

MODELS={ARM:ArmReading,MIX:MixtureReading,OBS:ObservationalEffectsReading}
GUIDANCE={
 ARM:'本题只问一个对象在本人处理和同伴状态确定时的平均结果，不作两端相减。target.population只记录明确评价对象。averaging记录其余安排是否按原随机试点条件分布平均；不能把指定的其他平均分布换成原设计。',
 MIX:'本题问随机政策的平均结果。target.components逐个记录未来完整处理方案和选择该方案的概率，不是过去试点的分配律。政策分布完整性另读；不能将随机政策换成固定政策、把权重重新归一化或补未提及对象。',
 OBS:'本题是观察性网络的局部效应。target保留第一端减第二端、共同评价范围和averaging的真实含义。OBSERVED_ALLOCATION_CONDITIONAL是在固定W下按实际采用规律对剩余安排平均，不是跨背景平均。另两种averaging问的是暴露潜在结果经过共同B或各自C_i调整后的平均效应，需要分别读取更强的个体暴露充分性与条件均值交换性，不能由暴露定义或其他交换性声明推出。信息中的factorized是观察分布的因子分解，不是随机实验许可。',
}
OBSERVATIONAL_OPERATOR_SEMANTICS='''观察性信息字段的数学含义（读取和来源复核共用）：
FINITE_ASSIGNMENT_LAW：固定背景W下列全实际完整使用名单的正概率质量；各被说明对象的条件均值覆盖这些行。
FACTORIZED_ARM_LAW：固定W下实际使用联合律是各站Bernoulli分布的乘积，probabilities是该乘积的参数；不只是若干边际比例。
MIXTURE_ARM_LAW：固定W下完整使用联合律是所列乘积分布的有限混合，mixture_components保留每项质量和各站概率。
STRATIFIED_ARM_LAW：按处理前共同分层B记录总体质量和分配资料；probabilities字典表示原文明确声明的层内独立分配，covered_cells记录层内本人/同伴状态下的结果均值。
NODEWISE_ARM_LAW：按完整处理前X配置记录总体质量和分配资料；probabilities字典表示原文明确声明的配置内独立分配。结果均值按局部C_i而非整个X索引。
NODEWISE_MIXTURE_ARM_LAW：按完整X配置记录总体质量、已声明的混合成分及权重；成分内probabilities字典表示原文明确声明的独立分配，结果均值仍按局部C_i索引。
上面后三类有完整与明确缺项两种记录：只有分层/配置占比完整、population_strata_complete=true且assignment_law_complete=false、complete_law_and_mean_scope=false（均有原文引用）时，才使用缺项表示。probabilities整个为null表示该层或该混合成分的联合规律未知，既不声明独立，也不声明各点概率相同。字典内的null只表示在已明确独立的规律中缺一个节点概率。若混合成分及其权重已知、成分联合规律未知，必须保留该成分和权重并填probabilities=null；不能因为沿用混合类型就把它认作乘积分布，更不能删掉已知成分。mixture_components=[]只用于连混合组成也未提供的整层未知规律。缺项表示不构成完整POINT资料。
原文必须支持这些联合律含义，不能从边际比例擅自推导。上述operator和参数已经表达的联合分布/因子分解不再另填additional_restrictions；该字段只容纳合同尚未表达的额外科学限制。复核应按这些定义理解字段，不能要求模型为同一语义再加一条限制。
Population-mean representation: these typed population operators describe which observational means are available for a symbolic identification formula. covered_cells contains coordinates and source references, not a numeric mean-value field. This remains its meaning when a supplied table contains numerical means. Preserve the original table in the cited sources and its actual coordinate coverage; do not invent a value field, duplicate the table as OTHER/additional_restrictions, or reject an otherwise faithful reading merely because numeric means are not copied into coordinate-only fields. Probability parameters, stratum masses and mixture weights DO have numeric fields and must be copied exactly when known. Symbolic mean coverage does not certify a numerical answer or a later data extraction. Contradictory tables, wrong coordinates, sample-versus-population confusion and unsupported completeness remain reading errors. A separate constraint on potential means or an interventional distribution must still be retained in mean_relations or additional_restrictions; it is not ordinary observational table data. A route that needs numerical means must extract and check them from the original bound sources separately; this scope contract never supplies invented values.'''
DECLARATION_STATUS_GUIDANCE='''区分研究采用态度与逻辑推导说明：“本次明确不采用此条件”才是false；“不能由定义推出/不据此假定”只否认推导依据，不等于声明条件为假或本次拒绝采用。如没有另行采用或拒绝声明，value=null。后续明确采用可以解决原先未决定，但不能覆盖明确矛盾。此规则对读取和来源复核相同。'''
DECLARATION_SCOPE_GUIDANCE='''Match the proposition before its adoption status: study units, arrangements being compared, variables held equal, exposure mapping, individual outcomes versus means, and conditioning variables must agree with the named field. Read contextual definitions, but do not silently add a variable to the equal-state comparison. Equality given the same peer status alone and equality given both the same own treatment and peer status are different propositions. An explicit refusal to impose one proposition is not a logical assertion that it is false and does not automatically refuse a stronger or weaker proposition. Likewise, withholding an equality of means is not a declaration about individual-outcome equality. If only a differently scoped simplification is explicitly not adopted, retain that exact refusal and its evidence in not_adopted_declarations (OTHER/NOT_ADOPTED in the independent inventory); leave the unmatched named declaration null/UNSTATED unless another passage states its status. Do not mark an adopted restriction, a contradiction or an undecided statement as a refusal note. A refusal that does match a named prerequisite must stay in that named field. These rules do not depend on the method eventually selected and do not grant scientific approval.
中文同义：先核对声明的完整命题，再记录采用态度；不自行补入“本人状态也相同”等限定。不同命题的不采用态度不能沿强弱关系推导。同范围同含义的命名条件照常记录，范围不同的明确不采用原样保留，不能把已采用限制或真实矛盾转成不采用附注。'''
SYSTEM='''读取所选业务目标与原始材料，只返回符合Schema的JSON，不选择数学定理、不判断识别、不批准假设。
每个有source_ids的对象，其引用须共同支持全部语义字段；只用本次source_catalog的s编号，照抄reference_context。上游定位和模型回答不是证据。
研究单位的关系网络不是变量DAG；study保留完整对象/边、处理编码、结果及时期。固定背景与调整变量不同；明确的条件不能删掉。
Declaration.value=true仅指明确采用或拟采用；明确不采用为false，未声明或未决定为null。作用域和采用态度独立。已有专门字段完整表达的内容不重复到additional_restrictions；真正未表达的约束必须保留。unresolved保留未表达的缺项和冲突，不填写助手职责说明。
information逐来源记录范围。有限记录、样本频率和拟合概率只能是FINITE_SAMPLE，不升级为总体律。总体算子可为符号，不要求编造均值数值。概率和质量用精确有理数字符串；只有原文明确完整时才声明完整，不能补零或重新归一化。表行、覆盖范围和定义均需原文依据。
未用的列表为空、对象或数值为null，未知类别用UNKNOWN；不为了适配填默认值。'''+ '\n'+DECLARATION_STATUS_GUIDANCE+'\n'+DECLARATION_SCOPE_GUIDANCE

def reference_catalog(bundle, *, binding, family):
    return catalog(bundle,documents(bundle),binding=binding,version=MODELS[family].model_fields['version'].annotation.__args__[0])

def make_request(bundle, *, binding, family):
    from .network_design_reading import ASSIGNMENT_GUIDANCE,EXPOSURE_GUIDANCE,STAGE_GUIDANCE
    from .source_interpretation import RULES as SOURCE_INTERPRETATION
    refs=reference_catalog(bundle,binding=binding,family=family)
    result=request_for_model(bundle,refs,ObservationalReadingWire if family==OBS else MODELS[family])
    result['system']=SYSTEM+'\n'+SOURCE_INTERPRETATION+'\n'+GUIDANCE[family]+'\n'+EXPOSURE_GUIDANCE
    if family!=OBS:result['system']+='\n'+ASSIGNMENT_GUIDANCE+'\n'+STAGE_GUIDANCE
    else:result['system']+='\n'+OBSERVATIONAL_OPERATOR_SEMANTICS+'\n'+population_contract.RULE+'\n'+population_contract.TIMING_SCOPES
    return result

def parse(bundle, raw, *, binding, family):
    refs=reference_catalog(bundle,binding=binding,family=family);model=MODELS[family]
    wire=model.model_validate(deepcopy(raw))
    if wire.reference_context!=refs['context']:raise ValueError('STALE_QUERY_REFERENCE_CONTEXT')
    c=model.model_validate(expand(wire.model_dump(),refs));nodes=c.study.nodes
    if len(nodes)!=len(set(nodes)) or any(not n.strip() for n in nodes):raise ValueError('INVALID_NODE_ROSTER')
    if any(len(e)!=2 or e[0]==e[1] or not set(e)<=set(nodes) for e in c.study.edges):raise ValueError('INVALID_NETWORK_EDGE')
    if len({frozenset(e) for e in c.study.edges})!=len(c.study.edges):raise ValueError('DUPLICATE_NETWORK_EDGE')
    if c.target.population is not None and (len(set(c.target.population))!=len(c.target.population) or not set(c.target.population)<=set(nodes)):
        raise ValueError('INVALID_TARGET_POPULATION')
    if family==OBS:
        for name,d in c.assumptions:
            if not isinstance(d,AnnotatedDeclaration):continue
            if d.covered_nodes is not None:
                if len(set(d.covered_nodes))!=len(d.covered_nodes) or not set(d.covered_nodes)<=set(nodes):
                    raise ValueError('INVALID_DECLARATION_NODE_SCOPE:'+name)
                needed=nodes if name=='fixed_pretreatment_network' else c.target.population
                if d.value is True and (needed is None or not set(needed)<=set(d.covered_nodes)):
                    raise ValueError('DECLARATION_DOES_NOT_COVER_TARGET:'+name)
            if d.value is True and d.scope not in (None,'ALL_BINARY_ASSIGNMENTS'):
                raise ValueError('RESTRICTED_DECLARATION_SCOPE_NOT_CONNECTED:'+name)
    for s in c.information:
        if len(set(s.outcome_nodes))!=len(s.outcome_nodes) or not set(s.outcome_nodes)<=set(nodes):raise ValueError('INVALID_INFORMATION_ROSTER')
        if (s.operator=='FINITE_SAMPLE')!=(s.availability=='FINITE_SAMPLE'):raise ValueError('SAMPLE_POPULATION_PAIR_MISMATCH')
        if family==ARM:
            from .effect_information_rules import require_scope
            require_scope(s,nodes=nodes,exposure=c.exposure,edges=c.study.edges)
        elif family==MIX:
            from .information_field_rules import require_assignment_scope
            require_assignment_scope(s,nodes)
    result=dict(facts=c.model_dump(),reference_binding=dict(context=refs['context'],context_sha256=refs['context_sha256'],aliases={k:r['source_id'] for k,r in refs['aliases'].items()}))
    if family==OBS:
        from .observational_mean_coverage import expand_declared_coverage
        facts,receipts=expand_declared_coverage(c)
        result['facts']=facts
        if receipts:result['mean_coverage_expansions']=receipts
    return result

def contracts():
    from .fact_reading_contracts import FactReadingContract,TargetContextHandoff
    from . import query_conditioning_contract as context
    return tuple(FactReadingContract(reader_id=f,reference_format='short_refs',version_field='extended_fact_contract',
        wire_version=m.model_fields['version'].annotation.__args__[0],make_request=partial(make_request,family=f),
        parse=partial(parse,family=f),reference_catalog=partial(reference_catalog,family=f),model=m,documents=documents,
        target_context=TargetContextHandoff(context.preserve_contrast_request,context.contrast_conditioning_constraints,
            context.MATCH_DECISION,context.CONTRAST_DESCRIPTION)) for f,m in MODELS.items())
