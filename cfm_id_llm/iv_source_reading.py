"""Unapproved binary-IV facts; original prose and table coordinates are audited."""
import json
from importlib.resources import files
from typing import Literal
from pydantic import Field,StrictInt,model_serializer
from . import joint_reading as shared
from .joint_reading import Strict,Claim,Condition,MaterialNote
from .source_interpretation import RULES as SOURCE_INTERPRETATION
from .source_excerpts import Excerpt
from .premise_basis import ACTUAL_OUTCOME, BasisChecks, Rule
from . import record_scope, intervention_alignment


_RECORD = record_scope.IV
_RECORD_RULE = Rule(
    'BINARY_OUTCOME_UNDER_ACTUAL_VALUES',
    ('BINARY_ONLY', 'ACTUAL_VALUES_LOGGED_ONLY', 'OUTCOME_DOMAIN_UNSPECIFIED'),
    'Check both the binary outcome definition and its correspondence to the actual '
    'instrument AND actual treatment. ' + ACTUAL_OUTCOME +
    ' Check the scope of the words describing the record. Cite both parts '
    'in the finding, including the '
    'original lines supporting the claim. A statement only about which values '
    'were logged does not define what the outcome represents. The meaning of 0 '
    'versus 1 is checked separately and may still be missing.',
    require_source_spans=True, check_disputed_adoption=True)
PREMISE_CHECKS = BasisChecks('iv_premises', 'iv-premises/1', 'IV_PREMISE',
                             frozenset({'BINARY_IV'}), {_RECORD: _RECORD_RULE})

# Keep the persisted Study shape. Only fresh readings must copy the source
# labels. The scientific terms, target and codebook still need interpretation.
SOURCE_EXCERPTS = {'study': (Excerpt('context', multiple=True),
                             Excerpt('instrument'), Excerpt('treatment'), Excerpt('outcome'))}
_LABEL = ('Copy the exact file column name when available, otherwise one short verbatim '
          'phrase from study.evidence. No explanation here. Leave empty if unknown.')

class Study(Strict):
    population:str
    period:str = Field(description=(
        'Use the study period in the source. If only the outcome horizon is available, '
        'preserve its original wording. A success threshold does not specify the date '
        'of measurement. ' + shared.OUTCOME_WINDOW))
    context:str = Field(description=(
        'Use the study heading or short excerpts that specify the setting. Copy each '
        'excerpt exactly from study.evidence, one per line with no added words. '
        'Retain any relevant scope restriction. Leave empty if unknown.'))
    instrument:str = Field(description='Instrument label. '+_LABEL)
    treatment:str = Field(description='Actual treatment label. '+_LABEL)
    outcome:str = Field(description='Recorded outcome label. '+_LABEL)
    binary_coding:dict[str,str]
    outcome_event_code: StrictInt | None = Field(default=None, ge=0, le=1,
        description='The original file value for the outcome event asked about, 0 or 1. '
                    'If the source does not define the mapping, use null. Never infer direction from a name.')
    binary_coding_complete:dict[Literal['instrument','treatment','outcome'],bool | None] | None = Field(default=None,
        description='分别核对三个变量的0与1业务含义是否都由原文明确给出。两端均明确为true；原文明确遗漏编码为false；无法判断为null。描述中写“未说明”不表示编码完整。不能从常见用法或变量名称猜测。')

    @model_serializer(mode='wrap')
    def compatible(self,handler):
        out=handler(self)
        if self.binary_coding_complete is None:out.pop('binary_coding_complete',None)
        if 'outcome_event_code' not in self.model_fields_set:out.pop('outcome_event_code',None)
        return out

class Target(Strict):
    description:str
    kind:Literal['ATE','LATE','OTHER','UNKNOWN']
    treated:StrictInt | None
    reference:StrictInt | None

class Cell(Strict):
    z:StrictInt=Field(ge=0,le=1)
    d:StrictInt=Field(ge=0,le=1)
    y:StrictInt=Field(ge=0,le=1)
    probability:str

class Information(Strict):
    kind:Literal['EXACT_POPULATION_CONDITIONAL_LAW','FINITE_SAMPLE','OTHER','UNKNOWN']
    cells:list[Cell]
    complete:bool | None
    same_scope:bool | None
    jointly_observed:bool | None = Field(default=None,description='有限样本是否在同一批记录中共同观测工具、实际处理和结果。分开的边际表不是共同记录；未知留null。')

    @model_serializer(mode='wrap')
    def serialize(self,handler):
        out=handler(self)
        if self.jointly_observed is None:out.pop('jointly_observed',None)
        return out

class Reading(Strict):
    family:Claim[Literal['BINARY_IV','OTHER','UNKNOWN']]
    study:Claim[Study]
    target:Claim[Target]
    information:Claim[Information]
    conditions:list[record_scope.RecordCondition]
    remaining:list[Condition]
    material_notes:list[MaterialNote]=Field(default_factory=list)

MODEL_SCOPE = """Read two independent facts: which cells are given, and what their codes mean.
Keep the action the user asks about in target.description using their own verb. Keep the
recorded act and column in study.treatment and its code. If these may be different stages,
describe the gap without renaming the target or inventing a definition. A later answer can
choose a different act. Treat that as a change of target and reconsider who and what it covers.
Separate source labels from their interpretation. In study.value, context and the three
variable labels are literal excerpts, even if the response language differs. Cite their
lines, including any table header, in study.evidence. Put the business meanings of
both codes in binary_coding, population and timing in their own fields and the requested
comparison in target. Preserve the stated assignment procedure and probabilities in
material_notes (STUDY_CONTEXT) if not already covered by a condition and its evidence.
Keep scientific restrictions, including exceptions and refusals, in the condition inventory.
The audit must check each label's role, scope and completeness against all original
materials. A verbatim label is not evidence of its interpretation or of any assumption.
Keep instrument and restriction descriptions as broad or narrow as the sources.
Do not infer the content or purpose of a communication from its observed effect.
Do not restrict a general no-interference statement to only the measured endpoint.
In information.cells preserve the ORIGINAL z,d,y codes without flipping or renaming values.
Exact shares of each treatment/outcome pair within each instrument group in an explicitly
specified probability model are conditional probabilities, even without the word population.
Retain all supplied cells for such a law even when an event code is unspecified. Never
use observed counts, sample proportions, rounded summaries or the sum of a column as
evidence of an exact law. A real ambiguity about the kind of information is UNKNOWN,
not OTHER. Use OTHER only for a clearly different kind, such as separate marginal tables.
For the requested outcome, check both meanings and the event against all sources. When
the event code is missing, set binary_coding_complete.outcome=false and outcome_event_code=null.
This gap alone does not make the table incomplete. When known, keep the original event code
in study and leave the cells in file order and orientation. Never invert the treatment comparison.
The declaration that the listed rules are exhaustive belongs to
complete_model. It does not itself state an attitude to any unmentioned restriction.
If the source says nothing about the direction of participation, record
monotonicity_direction as UNKNOWN with empty evidence. Never cite a completeness
statement, self-selection or aggregate take-up as a direction decision.
Preserve any explicit adoption, refusal, doubt or conflict and its source.
The user separately chooses whether to allow both directions for an all-person
average. Do not make this choice in reading, review or gap detection. A target
restricted to compliers still requires its own direction condition.
Apply these distinctions in reading, independent audit and clarification.
For positive_instrument_support check whether the stated allocation procedure gives
each instrument value a positive chance in this population. Cite the procedure
itself if it establishes both possibilities. No separate restatement is required.
A random toss deciding between the two actions can establish this without stating
the exact odds. Do not assign equal odds, extend to an excluded subgroup, or infer
support from seeing both codes, two conditional tables or observed counts.
This concerns assignment, not whether participation changes.
Do not treat an exhaustive list of table cells as an exhaustive list of restrictions.
For every premise preserve uncertainty, explicit decisions, conflicts and their scope.
Use UNKNOWN where evidence is missing. Eligibility for review is not approval."""


def contract():
    skill=files('cfm_id_llm').joinpath('resources/iv_source/SKILL.md').read_text('utf8')
    return '\n'.join((skill,SOURCE_INTERPRETATION,MODEL_SCOPE,_RECORD+': '+_RECORD_RULE.meaning))
def request(case,feedback=None):
    schema=shared.fragment_citation_schema(Reading.model_json_schema(),case)
    record_scope.wire_schema(schema, _RECORD)
    schema['$defs']['Study']['required'].extend(('binary_coding_complete','outcome_event_code'))
    language=('\nExcept for literal excerpts, write the study, target, code meanings and condition statements in plain '
              'English. Cite the original sources without translating the evidence.' if case.get('response_language')=='en' else '')
    return dict(system_prompt=contract()+language,user_prompt=json.dumps(dict(source_catalog=shared.sources(case),
        source_descriptions=shared.source_descriptions(case),output_schema=schema,reading_feedback_not_evidence=feedback),ensure_ascii=False))
def inspect(case,raw):
    s=Reading.model_validate(raw).model_dump(mode='json')
    for v in [s[k] for k in ('family','study','target','information')]+s['conditions']+s['remaining']+s['material_notes']:
        v['evidence']=shared.resolve_evidence(case,v['evidence'])
        if not v['evidence'] and v.get('status')!='UNKNOWN' and v.get('value')!='UNKNOWN':raise ValueError('IV_SOURCE_EVIDENCE_REQUIRED')
    codes=[v['code'] for v in s['conditions']]
    if len(codes)!=len(set(codes)):raise ValueError('DUPLICATE_IV_CONDITION')
    return s

def inspect_current(case,raw):
    s=inspect(case,raw)
    completeness=s['study']['value'].get('binary_coding_complete')
    if not isinstance(completeness,dict) or set(completeness)!={'instrument','treatment','outcome'}:
        raise ValueError('IV_BINARY_CODING_COMPLETENESS_REQUIRED: 分别记录instrument、treatment、outcome的编码是否明确，不根据惯例补齐。')
    study=s['study']['value']
    if ('outcome_event_code' not in study or
            (study['outcome_event_code'] is not None) != (completeness['outcome'] is True)):
        raise ValueError('IV_EVENT_CODING_CONFLICT: Record the original code of the requested event only '
                         'when both meanings are established. Otherwise record an unresolved mapping and null.')
    return s
def fields(s):
    out={k:s[k] for k in ('family','study','target','information')}
    for k in ('conditions','remaining','material_notes'):out.update({f'{k}.{i}':v for i,v in enumerate(s[k])})
    out['target_scope_crosscheck']=dict(target=s['target'],study=s['study'],evidence=s['target']['evidence'])
    out['coverage']=dict(candidate=s)
    return out
def audit_request(case,s):
    audit=shared.specialized_audit_request(case,s,field_catalog=fields(s),source_request=request(case))
    return intervention_alignment.augment(PREMISE_CHECKS.augment(audit,s),s)


def check_audit(case,s,raw,*,current=False):
    payload=dict(raw)
    action=payload.pop(intervention_alignment.KEY,None)
    basis=payload.pop(PREMISE_CHECKS.key,None)
    audit=shared.check_audit(case,s,payload,field_catalog=fields(s),current=current)
    audit=PREMISE_CHECKS.check(s,audit,basis,current=current)
    try:
        return intervention_alignment.check(case,s,audit,action,current=current)
    except ValueError as exc:
        if current and any(f['verdict']!='MATCH' for f in audit['findings']):
            from .premise_basis import MissingCitation
            raise MissingCitation('target_scope_crosscheck',audit,'IV_INTERVENTION') from exc
        raise


def check_audit_current(case,s,raw):
    return check_audit(case,s,raw,current=True)


binding=shared.binding
