"""Shared source facts, independently scoped local questions. No approvals."""
import json
from copy import deepcopy
from importlib.resources import files
from typing import Literal
from pydantic import Field, StrictInt, model_serializer
from . import joint_reading as shared
from .joint_reading import Strict, Claim, Condition, MaterialNote, Network, Design, Exposure
from .network_existing_reading import Study, OutcomeBounds
from .observed_records import MEASUREMENT_GUIDANCE, SampleObservation
from . import information_scope_audit
from .information_semantics import separate_records
from . import local_target_event_audit
from .information_semantics import (GUIDANCE as INFORMATION_SCOPE_GUIDANCE,
                                    LOCAL_DISTRIBUTION_SCOPE, ASSIGNMENT_RISK_RULE)
from . import network_population_contract as population_contract
from .source_interpretation import condition_schema
from .target_data_scope import rule_for
from . import network_evidence, record_scope, local_mean_scope

CONDITION_CODES=('randomization','consistency','fixed_network','finite_means','first_stage_exclusion',
                 network_evidence.PERIOD_CODE)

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
    first: Arm | None = Field(description='Read the requested own and peer states even if the '
        'population was selected later or another method condition fails. Use null only if the '
        'event itself is unclear or cannot be represented. Never fill an unstated peer condition.')
    second: Arm | None = Field(description='For a contrast record the reference event under the '
        'same scope rules as first. Keep the requested direction even for unsupported populations.')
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


class ScopedCondition(record_scope.RecordCondition):
    covered_nodes: list[str] = Field(description=(
        'Which units the declaration covers. Fill this also for OBSERVED_CONSISTENCY '
        'and FIXED_PRETREATMENT_NETWORK. Scope over units is separate from scope over '
        'possible assignments. A claim about the whole study can cover every unit '
        'without covering every possible assignment. Never extend a limited scope.'))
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
        'some units or alternatives must remain restricted. For single_period_response, '
        'separate the time horizon from the scope over allocations. True requires an explicit '
        'study-wide rule that effects do not carry across rounds under the allocation process '
        'being studied. A categorical rule for that process can be stated in ordinary words. '
        'Check its units and time window and keep the exact horizon. False means only a '
        'specified subset of allocations. Use null if the scope is unclear. Neither a reset '
        'schedule, a period label, nor the absence of exceptions alone establishes the rule. '
        'Do not extend it to other designs or horizons. For consistency, distinguish the '
        'actual-outcome meaning (local_scope) from the declared coverage (all_assignments). '
        'Preserve both when a scope statement explicitly applies the assumption to every '
        'assignment in the study. Cite both clauses. Never extend a limited or unknown scope.'))
    local_scope: Literal['OBSERVED_CONSISTENCY', 'FIXED_PRETREATMENT_NETWORK', 'TARGET_EVENT_MEANS'] | None = Field(
        default=None, description='Condition-specific scope explicitly supported by the source: actual outcome versus actual complete assignment; network fixed before treatment and during the study; or finite conditional means for specified target events. Not a substitute for full assignment randomization. Null when unknown.')
    target_indices: list[StrictInt] | None = Field(default=None,
        description='Only for TARGET_EVENT_MEANS: zero-based indices of targets whose FIRST and SECOND (if any) conditional means are explicitly covered for covered_nodes. Do not infer coverage from the requested target or from one arm alone.')


class Information(Strict):
    operator: Literal['NODE_ARM_MEANS', 'NODE_FULL_LAW', 'FULL_JOINT_LAW', 'BINARY_RISK_BY_ASSIGNMENT',
                      'FINITE_SAMPLE', 'OTHER', 'UNKNOWN'] = Field(
        description='For population laws, use NODE_FULL_LAW for established per-unit links to the complete '
                    'assignment. Only an explicit joint outcome vector with that assignment is FULL_JOINT_LAW.')
    availability: Literal['SYMBOLIC_POPULATION_OPERATOR', 'FINITE_SAMPLE', 'UNKNOWN']
    outcome_nodes: list[str]
    all_attainable_ref: str | None = Field(default=None, description=local_mean_scope.RULE)
    arm_cells: list[Cell] = Field(description=(
        'Use [] for laws, records and unknowns. Only NODE_ARM_MEANS takes a list of '
        'node/own/exposure cells actually covered by the stated mean source. '
        'Keep all supplied cells. Use [] with all_attainable_ref for an explicit '
        'universal claim. Do not expand to the Cartesian product.'))
    same_scope: bool | None = Field(description=rule_for('same_scope'))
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
        'keep null and cite those known facts in evidence. Also use null if the draw rule is given '
        'without a required probability or quota. Keep the known rule in the cited evidence. '
        'Do not invent cross-group independence or fill a mathematically different complete Design.'))
    exposure: Claim[Exposure]
    targets: list[Claim[Target]] = Field(min_length=1, max_length=16)
    information: list[Claim[Information]]
    conditions: list[ScopedCondition]
    remaining: list[Condition]
    material_notes: list[MaterialNote] = Field(default_factory=list)


REMAINING_RULE = (
    'Distinguish the rule for assigning the remaining units from their realized assignments. '
    'Use ORIGINAL_DESIGN_CONDITIONAL when the usual assignment process still applies given each '
    'comparison or the target explicitly averages under that process. Its numerical probabilities '
    'can be missing separately. Use OTHER for a fixed realized list or another specified rule. '
    'If unchanged arrangements could mean either, use UNKNOWN and preserve the ambiguity. '
    'Do not infer a redraw, a frozen list, or independence. A local target can have an unknown or '
    'unsupported remaining rule. Audit its representation separately from the family. A faithful '
    'UNKNOWN for an unresolved rule needs a targeted clarification, not a reread. '
    'Check all original evidence, including any later clarification, for contradictions.'
    + local_target_event_audit.REMAINDER_RULE
)


def contract():
    skill = files('cfm_id_llm').joinpath('resources/local_bundle/SKILL.md').read_text('utf8')
    return '\n'.join((skill, REMAINING_RULE, INFORMATION_SCOPE_GUIDANCE, shared.SOURCE_INTERPRETATION,
        MEASUREMENT_GUIDANCE, network_evidence.CONSISTENCY, network_evidence.PERIOD_RULE,
        'For an actual-outcome correspondence stated for the realized allocation use '
        'OBSERVED_CONSISTENCY with its covered units. This does not assert all_assignments=true.',
        LOCAL_DISTRIBUTION_SCOPE, ASSIGNMENT_RISK_RULE))


def request(case, feedback=None):
    schema = condition_schema(Reading.model_json_schema(),CONDITION_CODES)
    record_scope.wire_schema(schema, record_scope.NETWORK, 'ScopedCondition')
    schema['$defs']['Information']['allOf']=[{
        'if': {'properties': {'operator': {'const':'NODE_ARM_MEANS'}}},
        'else': {'properties': {'arm_cells': {'const':[]}}}}]
    separate_records(schema)
    schema['$defs']['Target']['properties']['fixed_before_assignment'] = network_evidence.timing_schema()
    shared.fragment_citation_schema(schema, case)
    return dict(system_prompt=contract(), user_prompt=json.dumps(dict(
        source_catalog=shared.sources(case), source_descriptions=shared.source_descriptions(case),
        output_schema=schema, reading_feedback_not_evidence=feedback), ensure_ascii=False))


def gap_repair_path(candidate, finding):
    """Map a target's scope gap to a single, already cited premise, never its value."""
    path = finding['field']
    parts = path.split('.')
    if len(parts) != 4 or parts[0] != 'targets' or parts[2] != 'conditions':
        return path
    index, code = parts[1], parts[3]
    if (code not in ('randomization', 'first_stage_exclusion', network_evidence.PERIOD_CODE)
            or index not in {str(i) for i in range(len(candidate.get('targets', [])))}):
        return None
    matches = [(i, c) for i, c in enumerate(candidate.get('conditions', [])) if c.get('code') == code]
    if len(matches) != 1:
        return None
    i, claim = matches[0]
    if (claim.get('status') != 'ADOPTED' or claim.get('all_assignments', False) is not None
            or claim.get('local_scope') or claim.get('target_indices')):
        return None
    covered = claim.get('covered_nodes')
    nodes = ((candidate.get('network') or {}).get('value') or {}).get('nodes')
    if covered != 'ALL_FILE_NODES' and not (
            isinstance(nodes, list) and nodes and isinstance(covered, list) and set(covered) == set(nodes)):
        return None
    cited = {e['source_id'] for e in claim.get('evidence', [])}
    if not cited.intersection(e['source_id'] for e in finding['evidence']):
        return None
    return f'conditions.{i}.all_assignments'


def _join_source_partitions(wire, changes):
    """One cited population table can be described in several disjoint blocks.

    Do this on fresh, line-referenced drafts only, before the independent audit.
    Keep exactly the supplied (unit, own, exposure) cells. Never complete a
    rectangular grid, pool observations or change a previously quoted reading.
    """
    claims = wire.get('information')
    if not isinstance(claims, list) or len(claims) < 2:
        return
    groups = {}
    for i, item in enumerate(claims):
        claim = Claim[Information].model_validate(item)
        value = claim.value
        if (value.operator != 'NODE_ARM_MEANS' or value.availability != 'SYMBOLIC_POPULATION_OPERATOR'
                or value.same_scope is not True or value.observation is not None
                or not claim.evidence or not value.arm_cells):
            continue
        if any(c.quote is not None or '#L' not in c.source_id for c in claim.evidence):
            continue
        if value.target_indices is None and len(wire['targets']) != 1:
            continue
        # Different node blocks can cite different edges from the same uploaded
        # graph. Those edges describe membership, never availability of means.
        # Every *study* citation and the question scope must still match.
        refs = sorted(c.source_id for c in claim.evidence
                      if c.source_id.split('#L')[0] not in ('shared_roster', 'shared_edges'))
        if not any(s.split('#L')[0] != 'uploaded_network' for s in refs):
            continue
        scope = {k: v for k, v in item['value'].items() if k not in ('outcome_nodes', 'arm_cells')}
        key = json.dumps([refs, scope], sort_keys=True, ensure_ascii=False)
        groups.setdefault(key, []).append(i)
    removed = set()
    for indices in groups.values():
        if len(indices) < 2:
            continue
        blocks = [claims[i]['value'] for i in indices]
        ids = [n for b in blocks for n in b['outcome_nodes']]
        cells = [c for b in blocks for c in b['arm_cells']]
        if (len(ids) != len(set(ids))
                or any(set(b['outcome_nodes']) != {c['node'] for c in b['arm_cells']} for b in blocks)
                or len(cells) != len({(c['node'], c['own'], c['exposure']) for c in cells})):
            continue
        citations = [claims[i]['evidence'] for i in indices]
        changes.append(dict(field='information', action='JOIN_SAME_SOURCE_NODE_BLOCKS',
                            source_indices=indices, cell_count=len(cells), values_changed=False,
                            original_citations=citations,
                            original_nodes=[b['outcome_nodes'] for b in blocks]))
        claims[indices[0]]['evidence'] = list({c['source_id']: c for group in citations for c in group}.values())
        blocks[0].update(outcome_nodes=ids, arm_cells=cells)
        removed.update(indices[1:])
    if removed:
        wire['information'] = [c for i, c in enumerate(claims) if i not in removed]


def normalize_wire(raw):
    """Keep a trace of wire conversions. Existing canonical claims are unchanged."""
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
        facts = t.get('fixed_before_assignment')
        if isinstance(facts, dict):
            graph = wire.get('network', {})
            value = graph.get('value') if isinstance(graph, dict) else None
            nodes = value.get('nodes') if isinstance(value, dict) else None
            fixed = network_evidence.resolve_timing(claim, nodes)
            t['fixed_before_assignment'] = fixed
            changes.append(dict(field=f'targets.{i}.value.fixed_before_assignment',
                                action='COMBINE_SELECTION_AND_WEIGHT_RULES',
                                original=facts, canonical=fixed))
    _join_source_partitions(wire, changes)
    return wire,changes


def wire_normalizations(raw):
    return normalize_wire(raw)[1]


def inspect_current(case, raw):
    return inspect(case, raw, current=True)


def inspect(case, raw, *, current=False):
    wire = normalize_wire(raw)[0]
    s = Reading.model_validate(wire).model_dump(mode='json')
    if 'outcome_bounds' not in wire:s.pop('outcome_bounds',None)
    if 'outcome_unit' not in wire['study']['value']:s['study']['value'].pop('outcome_unit',None)
    for key,optional in (('targets',('weight_basis','outcome')),('information',('target_indices','observation'))):
        for claim,original in zip(s[key],wire[key]):
            for name in optional:
                if name not in original['value']:claim['value'].pop(name,None)
    for claim in s['information']:
        info=claim['value']
        indices=info.get('target_indices')
        if info['operator']=='BINARY_RISK_BY_ASSIGNMENT' and (
                info['availability']!='SYMBOLIC_POPULATION_OPERATOR' or info['arm_cells']
                or info.get('observation') or not info['outcome_nodes']
                or not set(info['outcome_nodes'])<=set(s['network']['value']['nodes'])
                or len(set(info['outcome_nodes']))!=len(info['outcome_nodes'])):
            raise ValueError('LOCAL_RISK_SOURCE_SCOPE_INVALID')
        if indices is not None and (not indices or len(set(indices))!=len(indices)
                or any(i<0 or i>=len(s['targets']) for i in indices)):
            raise ValueError('LOCAL_INFORMATION_TARGET_SCOPE_INVALID')
    for claim,original in zip(s['information'],wire['information']):
        obs=claim['value'].get('observation');old=original['value'].get('observation')
        if not current and obs is not None and old is not None and 'treatment_matches_definition' not in old:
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
    local_mean_scope.expand(s)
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
    out['coverage'] = dict(candidate=s, check=(
        'Check each distinct information source and each condition’s unit scope. '
        'Distinguish what is observed in a study model from an additional sample. '
        'Cite evidence of actual records or a collection plan for any claimed second sample. '
        'Do not require all outcomes jointly when the claim is only per-unit data '
        'paired with the full allocation. Still flag any missing linkage or omitted joint law.'))
    return out


def audit_request(case, s):
    req = local_target_event_audit.augment(information_scope_audit.augment_request(
        shared.audit_request(case, s, field_catalog=fields(s), reading_contract=contract(),
            reading_schema=record_scope.review_schema(condition_schema(Reading.model_json_schema(),CONDITION_CODES))), s),s)
    req["system_prompt"] += "\n" + REMAINING_RULE + "\nAsk any user-facing question in the language of the business question."
    return local_mean_scope.augment(req,s)


def check_audit(case, s, raw, *, current=False):
    raw=deepcopy(raw)
    coverage=raw.pop(local_mean_scope.REVIEW,None)
    if any(row['value']['operator']=='BINARY_RISK_BY_ASSIGNMENT' for row in s['information']):
        # A replay without an independent description cannot authorize this
        # operator, even if a pre-existing audit format was submitted.
        if not raw.get('information_scopes'):
            raise ValueError('BINARY_RISK_SCOPE_AUDIT_REQUIRED')
    version=raw.pop('local_target_event_version',None);events=raw.pop('local_target_events',None)
    audit=information_scope_audit.check(case,s,raw,fields(s),current=current)
    checked=local_target_event_audit.check(case,s,audit,version,events,current=current)
    return local_mean_scope.check(s,checked,coverage)


def check_audit_current(case, s, raw):
    return check_audit(case,s,raw,current=True)


binding = shared.binding
