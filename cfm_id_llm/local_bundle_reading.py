"""Shared source facts, independently scoped local questions. No approvals."""
import json
from copy import deepcopy
from importlib.resources import files
from typing import Literal
from pydantic import Field, StrictInt, model_serializer
from . import joint_reading as shared
from .joint_reading import Strict, Claim, Condition, MaterialNote, Network, Design, Exposure
from .network_existing_reading import Study, OutcomeBounds
from .observed_records import SampleObservation
from . import information_scope_audit
from . import local_target_event_audit
from .information_semantics import GUIDANCE as INFORMATION_SCOPE_GUIDANCE
from . import network_population_contract as population_contract
from .source_interpretation import condition_schema

CONDITION_CODES=('randomization','consistency','fixed_network','finite_means','first_stage_exclusion')

FAMILY = 'NETWORK_LOCAL_BUNDLE'


class Arm(Strict):
    own: StrictInt = Field(ge=0, le=1)
    exposure: StrictInt = Field(ge=0)


class Outcome(Strict):
    outcome: str
    outcome_kind: Literal['binary','continuous','count','unknown']
    outcome_unit: str | None
    bounds: OutcomeBounds | None = None


class Target(Strict):
    question: str
    kind: Literal['MEAN', 'CONTRAST', 'OTHER', 'UNKNOWN']
    first: Arm | None
    second: Arm | None
    population: list[str] | None
    weights: dict[str, str] | None
    weight_basis: Literal['NORMALIZED','PROPORTIONAL_AVERAGE'] | None = Field(default=None,
        description='PROPORTIONAL_AVERAGE only when the source explicitly asks for a weighted average proportional to given sizes. Preserve raw sizes in weights; the adapter records their sum and normalizes exactly. Otherwise weights must already sum to one.')
    outcome: Outcome | None = Field(default=None,
        description='Per-question outcome when the same study asks about different measured results. Keep definition, unit and range separate. Both arms of this question use this same result and the shared period/context.')
    fixed_before_assignment: bool | None = Field(description=(
        'Whether this target population and its weights were determined before treatment. '
        'An explicitly fixed pretreatment roster evaluated in full with stated equal weights supports true; '
        'a subgroup or unequal weights require their own timing evidence. Do not leave null merely '
        'because the source states this jointly with the network timing instead of repeating it per target. '
        +population_contract.TIMING_SCOPES))
    remaining_assignment: Literal['ORIGINAL_DESIGN_CONDITIONAL', 'OTHER', 'UNKNOWN']
    same_outcome_and_context: bool | None = Field(description='Both endpoints of this question use the same outcome, period and context; different questions may specify different outcome fields.')


class Cell(Arm):
    node: str


class ScopedCondition(Condition):
    covered_nodes: list[str]
    all_assignments: bool | None = Field(description=(
        'Scope of the source declaration, not a requirement for the literal words all assignments. '
        'For randomization, true means the complete treatment-selection mechanism is stated to be '
        'independent of the potential outcomes for the covered study units. Preserve this logical '
        'scope when stated in ordinary language. An individual marginal chance, independence '
        'between assignment draws, or independence of only one unit from its own outcome is '
        'not this declaration. Keep null if the full mechanism/outcome scope is unclear, and '
        'false for an explicitly limited arrangement scope. For first_stage_exclusion, true means '
        'the source adopts the no-direct-effect-of-stage-one rule for the covered study and its '
        'declared stage-one alternatives when the final allocation is the same. This does not '
        'require a claim about quota plans outside the stated design. A restriction to only '
        'some units or alternatives must remain restricted. Other conditions use their own scope.'))
    local_scope: Literal['OBSERVED_CONSISTENCY', 'FIXED_PRETREATMENT_NETWORK', 'TARGET_EVENT_MEANS'] | None = Field(
        default=None, description='Condition-specific scope explicitly supported by the source: actual outcome versus actual complete assignment; network fixed before treatment and during the study; or finite conditional means for specified target events. Not a substitute for full assignment randomization. Null when unknown.')
    target_indices: list[StrictInt] | None = Field(default=None,
        description='Only for TARGET_EVENT_MEANS: zero-based indices of targets whose FIRST and SECOND (if any) conditional means are explicitly covered for covered_nodes. Do not infer coverage from the requested target or from one arm alone.')


class Information(Strict):
    operator: Literal['NODE_ARM_MEANS', 'NODE_FULL_LAW', 'FULL_JOINT_LAW', 'FINITE_SAMPLE', 'OTHER', 'UNKNOWN']
    availability: Literal['SYMBOLIC_POPULATION_OPERATOR', 'FINITE_SAMPLE', 'UNKNOWN']
    outcome_nodes: list[str]
    arm_cells: list[Cell] = Field(description=(
        'Only the node/own/exposure cells actually covered by this population source. '
        'When the source permits symbolic means for the requested comparison, preserve its required endpoints; '
        'do not expand to the Cartesian product of every treatment and exposure state. '
        'Explicitly supplied additional cells or a declared full law retain their stated coverage.'))
    same_scope: bool | None
    target_indices: list[StrictInt] | None = Field(default=None,
        description='Zero-based questions whose outcome is actually measured by this source. Required for per-question outcome definitions; do not infer recording from what the question requests.')
    observation: SampleObservation | None = None


class LocalNetwork(Network):
    edge_orientation: Literal['SOURCE_TO_RECEIVER','RECEIVER_TO_SOURCE','UNKNOWN'] | None = Field(default=None,
        description='仅有向关系：边数组两列分别表示影响来源到接受方，还是反向；无向时null。原文未说明方向为UNKNOWN，不能从编号或数据猜。')
    exposure_reference_direction: Literal['INCOMING','OUTGOING','UNKNOWN'] | None = Field(default=None,
        description='仅有向关系：本题同伴状态参考流入/影响本对象的上游INCOMING，或本对象流出/影响的下游OUTGOING。按问题原文填写；与边表两列排列方向分开。')

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        return {k:v for k,v in out.items() if k not in ('edge_orientation','exposure_reference_direction') or v is not None}

class Reading(Strict):
    family: Claim[Literal['NETWORK_LOCAL_BUNDLE', 'OTHER', 'UNKNOWN']]
    study: Claim[Study]
    outcome_bounds: Claim[OutcomeBounds | None] | None = None
    network: Claim[LocalNetwork]
    design: Claim[Design | None] = Field(description=(
        'Complete joint assignment mechanism expressible by Design, or null when not yet specified. '
        'When only margins, group quotas or within-group rules are given and the joint mechanism is missing, '
        'keep null and cite those known facts in evidence. Null here does not erase those source facts. '
        'Do not invent cross-group independence or fill a mathematically different complete Design.'))
    exposure: Claim[Exposure]
    targets: list[Claim[Target]] = Field(min_length=1, max_length=16)
    information: list[Claim[Information]]
    conditions: list[ScopedCondition]
    remaining: list[Condition]
    material_notes: list[MaterialNote] = Field(default_factory=list)


def contract():
    return files('cfm_id_llm').joinpath('resources/local_bundle/SKILL.md').read_text('utf8')+'\n'+INFORMATION_SCOPE_GUIDANCE+'\n'+shared.SOURCE_INTERPRETATION


def request(case, feedback=None):
    schema = condition_schema(Reading.model_json_schema(),CONDITION_CODES)
    shared.fragment_citation_schema(schema, case)
    return dict(system_prompt=contract(), user_prompt=json.dumps(dict(
        source_catalog=shared.sources(case), source_descriptions=shared.source_descriptions(case),
        output_schema=schema, reading_feedback_not_evidence=feedback), ensure_ascii=False))


def normalize_wire(raw):
    """Remove only an unambiguous empty wrapper; never change weight values."""
    wire=deepcopy(raw);changes=[]
    if not isinstance(wire,dict) or not isinstance(wire.get('targets'),list):return wire,changes
    for i,claim in enumerate(wire['targets']):
        t=claim.get('value') if isinstance(claim,dict) else None
        if not isinstance(t,dict):continue
        w=t.get('weights');pop=t.get('population')
        if (isinstance(w,dict) and set(w)=={'population'} and isinstance(w['population'],dict)
                and isinstance(pop,list) and pop and all(isinstance(n,str) for n in pop)
                and len(set(pop))==len(pop) and set(w['population'])==set(pop)
                and all(isinstance(x,str) for x in w['population'].values())):
            t['weights']=w['population']
            changes.append(dict(field=f'targets.{i}.value.weights',action='UNWRAP_POPULATION_ONLY',
                original=deepcopy(w),canonical=deepcopy(t['weights']),values_changed=False))
    return wire,changes


def wire_normalizations(raw):
    return normalize_wire(raw)[1]


def inspect(case, raw):
    wire = normalize_wire(raw)[0]
    s = Reading.model_validate(wire).model_dump(mode='json')
    if 'outcome_bounds' not in wire:s.pop('outcome_bounds',None)
    if 'outcome_unit' not in wire['study']['value']:s['study']['value'].pop('outcome_unit',None)
    for key,optional in (('targets',('weight_basis','outcome')),('information',('target_indices','observation'))):
        for claim,original in zip(s[key],wire[key]):
            for name in optional:
                if name not in original['value']:claim['value'].pop(name,None)
    for claim in s['information']:
        indices=claim['value'].get('target_indices')
        if indices is not None and (not indices or len(set(indices))!=len(indices)
                or any(i<0 or i>=len(s['targets']) for i in indices)):
            raise ValueError('LOCAL_INFORMATION_TARGET_SCOPE_INVALID')
    for claim,original in zip(s['information'],wire['information']):
        obs=claim['value'].get('observation');old=original['value'].get('observation')
        if obs is not None and old is not None and 'treatment_matches_definition' not in old:
            obs.pop('treatment_matches_definition',None)
    for c, old in zip(s['conditions'], wire['conditions']):
        # Existing readings/certificates keep their original binding. New
        # scopes require an explicit, independently audited source claim.
        for key in ('local_scope', 'target_indices'):
            if key not in old:c.pop(key, None)
        scope=c.get('local_scope');indices=c.get('target_indices')
        codes={'OBSERVED_CONSISTENCY':'consistency',
               'FIXED_PRETREATMENT_NETWORK':'fixed_network', 'TARGET_EVENT_MEANS':'finite_means'}
        if scope is not None and codes[scope]!=c['code']:
            raise ValueError('LOCAL_CONDITION_SCOPE_KIND_MISMATCH')
        if indices is not None and (scope!='TARGET_EVENT_MEANS' or not indices
                or len(indices)!=len(set(indices)) or any(i<0 or i>=len(s['targets']) for i in indices)):
            raise ValueError('LOCAL_CONDITION_TARGET_SCOPE_INVALID')
    def walk(value):
        if isinstance(value, dict):
            if 'evidence' in value:
                value['evidence'] = shared.resolve_evidence(case, value['evidence'])
                if not value['evidence'] and value.get('status') != 'UNKNOWN' and value.get('value', True) is not None:
                    raise ValueError('LOCAL_SOURCE_EVIDENCE_REQUIRED')
            for v in value.values(): walk(v)
        elif isinstance(value, list):
            for v in value: walk(v)
    walk(s)
    # One premise can have different adoption states for different groups.
    # Retain all scope records; the planner checks coverage and conflicts for
    # each actual target, rather than overwriting records by condition name.
    return s


def fields(s):
    out = {k:v for k,v in s.items() if isinstance(v, dict)}
    for key in ('targets', 'information', 'conditions', 'remaining', 'material_notes'):
        out.update({f'{key}.{i}':v for i,v in enumerate(s[key])})
    out['target_scope_crosscheck'] = dict(targets=s['targets'], study=s['study'],
        evaluation_scope=population_contract.audit_context(),
        check='逐问对照原文：不漏问、不多问、不把子群删成诱导子图；每问的名单、权重、方向和处理前固定状态分别核对。权重表必须对应正确问题。')
    out['coverage'] = dict(candidate=s)
    return out


def audit_request(case, s):
    return local_target_event_audit.augment(information_scope_audit.augment_request(
        shared.audit_request(case, s, field_catalog=fields(s), reading_contract=contract(),
            reading_schema=condition_schema(Reading.model_json_schema(),CONDITION_CODES)), s),s)


def check_audit(case, s, raw, *, current=False):
    raw=deepcopy(raw)
    version=raw.pop('local_target_event_version',None);events=raw.pop('local_target_events',None)
    audit=information_scope_audit.check(case,s,raw,fields(s),current=current)
    return local_target_event_audit.check(case,s,audit,version,events,current=current)


def check_audit_current(case, s, raw):
    return check_audit(case,s,raw,current=True)


binding = shared.binding
