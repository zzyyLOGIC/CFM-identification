"""Source decomposition checked against network information, not a new solver.

The auditor must report what the source says, rather than just approve an
operator label. Deterministic checks can reject inconsistent audit outputs;
they do not certify the truth or semantics of natural-language evidence.
"""
from copy import deepcopy
import json
from typing import Literal
from pydantic import Field
from . import joint_reading as shared
from .information_semantics import GUIDANCE, source_differences as differences, claim_conflicts
from .observed_records import TreatmentRecord, record_claims
from . import source_coverage

VERSION = 'network-information-scope-audit/1'


class Scope(shared.Strict):
    field: str
    treatment_record: TreatmentRecord | None = None
    measurement: Literal['DIFFERENT_VARIABLE', 'MATCHES', 'UNKNOWN', 'CONFLICT'] | None = None
    nature: Literal['POPULATION', 'FINITE_SAMPLE', 'UNKNOWN']
    statistic: Literal['DISTRIBUTION', 'MEANS', 'RECORDS', 'OTHER', 'UNKNOWN',
                       'BINARY_RISK_ALL_ASSIGNMENTS']
    results: Literal['SEPARATE_OUTCOMES', 'JOINT_OUTCOMES', 'UNSPECIFIED']
    treatments: Literal['FULL_ASSIGNMENT', 'OWN_AND_EXPOSURE', 'OTHER', 'UNKNOWN']
    outcome_nodes: list[str]
    evidence: list[shared.Citation] = Field(min_length=1)


def claims(reading):
    return dict(record_claims(reading))


def _action_facts(claim):
    return ((claim.get('value') or {}).get('observation') or {}).get('treatment_record')


def _different(claim):
    return ((claim.get('value') or {}).get('observation') or {}).get('treatment_matches_definition') is False


def augment_request(request, reading):
    request = deepcopy(request)
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    scope_schema = Scope.model_json_schema()
    scope_schema.pop('$defs', None)  # Use the same restricted Citation schema.
    scope_schema['properties']['field']['enum'] = list(claims(reading))
    records = [field for field, claim in record_claims(reading) if _action_facts(claim) is not None]
    if records:
        # Scope is embedded without its $defs. Use an inline schema for this pair.
        scope_schema['properties']['treatment_record'] = TreatmentRecord.model_json_schema()
        scope_schema['allOf'] = [{
            'if': {'properties': {'field': {'enum': records}}},
            'then': {'required': ['treatment_record']},
            'else': {'not': {'required': ['treatment_record']}},
        }]
        request['system_prompt'] += (
            '\nFor '+', '.join(records)+' independently report treatment_record from the '
            'cited sources. Separate evidence of recording from what the labels mean. '
            'The derived treatment_matches_definition alone cannot establish either fact. '
            'Check linkage to the full assignment separately.\n')
    else:
        scope_schema['properties'].pop('treatment_record')
    family = reading.get('family')
    local = isinstance(family, dict) and family.get('value') == 'NETWORK_LOCAL_BUNDLE'
    statistic = scope_schema['properties']['statistic']
    if not local:
        statistic['enum'].remove('BINARY_RISK_ALL_ASSIGNMENTS')
    else:
        statistic['description'] = (
            'BINARY_RISK_ALL_ASSIGNMENTS requires a stated population probability of the '
            'binary event under every full schedule for each listed unit. Use SEPARATE_OUTCOMES '
            'and FULL_ASSIGNMENT. This is a conditional source even if the lottery odds are '
            'not given. Reject unsupported scope, sample averages and partial tables.')
    if local:
        scope_schema['properties']['results']['description'] = (
            'For a population law with full assignments, independently verify the links. '
            'Use SEPARATE_OUTCOMES if the material establishes each outcome with the complete '
            'assignment without specifying the joint outcome vector. Use JOINT_OUTCOMES for '
            'an explicit joint vector. Unclear links remain UNSPECIFIED.')
    if any(_different(c) for c in claims(reading).values()):
        scope_schema['required'].append('measurement')
        request['system_prompt'] += """
For each information scope independently compare the requested intervention with
the variable documented in the records. Use measurement=DIFFERENT_VARIABLE only
if the original materials explicitly rule out observing the requested variable.
Cite the record definition AND the statement of unavailability in evidence.
Missing coding or unspecified measurement is UNKNOWN. Actual matches are MATCHES.
Use CONFLICT for conflicting evidence. Check all attachments and later replies.
A random offer can be unrelated to actual use. Judge the accuracy of the record
description separately from any objection to the proposed assignment law.
"""
    else:
        scope_schema['properties'].pop('measurement')
    schema['properties']['information_scope_version'] = {'const': VERSION, 'type': 'string'}
    schema['properties']['information_scopes'] = dict(type='array', items=scope_schema,
        minItems=len(claims(reading)), maxItems=len(claims(reading)))
    schema['required'] += ['information_scope_version', 'information_scopes']
    if local:
        props = schema['properties']
        props['missing_source_only'] = dict(type='boolean', description=(
            'True only for a coverage READING_ERROR whose sole correction is to append '
            'one or more omitted, source-cited outcome data sources to information. '
            'False for any other correction, uncertain omission or no error. '
            'A definition of how an observation is measured does not by itself '
            'establish a second data source.'))
        request['system_prompt'] += """
Write information_scopes from source_catalog before findings. Read the
definition of a recorded outcome together with the description of the
distribution. Identify the variables paired in each source, independently of
the proposed operator. A distribution breaking outcomes down by complete
assignment can give each unit's outcome with that assignment without giving
all outcomes together. Check the per-unit link separately from the joint
vector. Mere availability of both variables does not establish a link.
When checking coverage, separate a definition of what one observation means
from evidence of additional observed data or a plan to collect them. Cite the
distinct data or collection claim if missing. Preserve both when supplied.
Now compare the candidate against that inventory, including all omissions.
"""
    # Both network readers independently describe the source before judging it.
    request['system_prompt'] += source_coverage.offer(schema, reading)
    props = schema['properties']
    props['findings'] = props.pop('findings')
    schema['required'] = [key for key in props if key in schema['required']]
    request['system_prompt'] += '''
本次输出另含 information_scope_version 和 information_scopes，必须按 output_schema 填写。
对每份 information 原材料，先独立描述资料本身，再核对候选，不能从候选 operator 倒填：
nature：总体分布/总体均值为POPULATION；记录、频数、样本均值、拟合估计为FINITE_SAMPLE；未说清UNKNOWN。
statistic：完整概率分布DISTRIBUTION，只有均值MEANS，逐条样本RECORDS，其余OTHER或UNKNOWN。
results：每个对象各自一份结果分布是SEPARATE_OUTCOMES；全部结果一起出现在同一个分布中才是JOINT_OUTCOMES；否则UNSPECIFIED。覆盖所有对象不等于联合结果。每份分布都含完整安排，也不等于联合结果。
treatments：每份信息包含完整处理名单为FULL_ASSIGNMENT；只按本人/同伴状态为OWN_AND_EXPOSURE；只有本人或其他范围为OTHER；未说清UNKNOWN。
outcome_nodes 只列这份资料实际覆盖的结果对象，引用声明这些内容的原句。不要引用目标名单推测资料覆盖。
每个信息字段恰好一项，field与fields中的编号一致。分解是对原文的描述，不是另一份批准；程序会比较它和候选。若二者不同，在对应finding指出READING_ERROR，不用追问用户已经写明的内容。
'''
    if GUIDANCE not in (body.get('reading_contract') or ''):
        request['system_prompt'] += GUIDANCE
    request['user_prompt'] = json.dumps(body, ensure_ascii=False)
    return request


def check(case, reading, raw, field_catalog, *, current=False, bound_legacy_policy=False):
    raw = deepcopy(raw)
    version = raw.pop('information_scope_version', None)
    scopes = raw.pop('information_scopes', None)
    addition = raw.pop('missing_source_only', False)
    has_facts = source_coverage.KEY in raw
    pending_facts = raw.pop(source_coverage.KEY, None)
    if not isinstance(addition, bool):
        raise ValueError('INVALID_SOURCE_ADDITION_FLAG')
    audit = shared.check_audit(case, reading, raw, field_catalog=field_catalog, current=current,
                              bound_legacy_policy=bound_legacy_policy)
    split_records = any(_action_facts(c) is not None for _, c in record_claims(reading))
    if version is None and scopes is None and not current and not split_records and not has_facts:
        return audit  # Historical replay; new requests must use the new contract.
    if version != VERSION or not isinstance(scopes, list):
        raise ValueError('INFORMATION_SCOPE_AUDIT_REQUIRED: 按output_schema独立分解各份资料，不能省略。')
    info = claims(reading)
    if sorted(x.get('field', '') for x in scopes) != sorted(info):
        raise ValueError('INFORMATION_SCOPE_AUDIT_COVERAGE:'+json.dumps(list(info)))
    checked = []
    for raw_scope in scopes:
        scope = Scope.model_validate(raw_scope).model_dump(mode='json')
        facts = _action_facts(info[scope['field']])
        if facts is None:
            if 'treatment_record' in raw_scope:
                raise ValueError('UNEXPECTED_TREATMENT_RECORD_AUDIT')
            scope.pop('treatment_record')
        elif scope['treatment_record'] is None:
            raise ValueError('TREATMENT_RECORD_AUDIT_REQUIRED')
        if 'measurement' not in raw_scope:
            scope.pop('measurement')
        if current and _different(info[scope['field']]) and not scope.get('measurement'):
            raise ValueError('MEASUREMENT_SCOPE_REQUIRED')
        scope['evidence'] = shared.resolve_evidence(case, scope['evidence'])
        shared.check_citations(scope['evidence'], shared.sources(case))
        if len(scope['outcome_nodes']) != len(set(scope['outcome_nodes'])):
            raise ValueError('INFORMATION_SCOPE_DUPLICATE_NODES')
        checked.append(scope)
        value = info[scope['field']]['value']
        errors = differences(value, scope)
        if facts is not None:
            for name in ('recorded', 'matches'):
                if facts[name] is not scope['treatment_record'][name]:
                    errors.append('treatment_record.' + name)
        if value.get('operator')=='BINARY_RISK_BY_ASSIGNMENT' and not scope['evidence']:
            errors.append('逐安排结果概率需要独立来源依据')
        if current:
            errors.extend(claim_conflicts(value))
        if scope.get('measurement') and (_different(info[scope['field']]) !=
                                           (scope['measurement'] == 'DIFFERENT_VARIABLE')):
            errors.append('recorded variable versus requested intervention')
        finding = next(f for f in audit['findings'] if f['field'] == scope['field'])
        if errors and (finding['verdict'] == 'MATCH' or (
                facts is not None and finding['verdict'] == 'NEEDS_CLARIFICATION')):
            finding.update(verdict='READING_ERROR', question=None, evidence=scope['evidence'],
                reason='来源分解与候选不一致（'+ '、'.join(errors)+'）；按原文重新读取，不把复核记录当作新增业务条件。')
    audit.update(information_scope_version=VERSION, information_scopes=checked)
    if addition:
        # A proposed addition can only restrict a repair. It can never make a
        # disputed source pass, or coexist with a successful coverage verdict.
        omissions = [f for f in audit['findings'] if f['field']=='coverage'
                     and f['verdict']=='READING_ERROR' and f.get('evidence')]
        if not isinstance(reading.get('information'), list) or not omissions:
            raise ValueError('SOURCE_ADDITION_REQUIRES_CITED_COVERAGE_ERROR')
        audit['missing_source_only'] = True
    if has_facts:
        audit = source_coverage.check(reading, audit, pending_facts)
    return audit
