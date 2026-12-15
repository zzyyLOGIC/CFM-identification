"""Compare the question and supplied information in the existing source audit.

The reader and auditor assess each dimension independently. Only the rule
for combining their respective dimensions is shared. A disagreement can
block a reading, never approve a study or change a mathematical input.
"""
from typing import Literal
import json

from pydantic import Field

from . import joint_reading as shared


VERSION = 'target-data-scope/1'
AXES = ('population', 'outcome', 'period', 'setting')
POLICY_FAMILIES = ('NETWORK_FINITE_POLICY', 'NETWORK_OBSERVATIONAL_POLICY')
RULE = """For matches_target compare the requested population, outcome meaning,
period and setting with the information actually supplied. Require a link for
the population: the same group (including its defining restrictions) named
in both, or a clear reference tying the data to that group. Use the whole
source, including headings and replies. Equivalent wording is fine. Resolve
references to the same group or mix against the sampling frame described in
the material. A study heading can supply the unit name for a statement about
all such units. Verify the inclusion rules, time and setting. Representing
that same population by a probability model does not by itself change its
scope. Do not use this to transfer results to a subset or another cohort. A
shared date, variables, topic, or being the only attachment cannot alone
link an unspecified population to a narrower group. Leave null when the
link is missing or contradictory. Use false for an explicitly different
group, measure, period or setting. Use true only when all align. A single
shared study window/setting need not be repeated in every file. Unknown
numeric codes for a clearly named event are a separate gap. Sample size,
missing policy cells, positivity and identifiability do not decide scope.
Keep gaps in their own fields. Do not duplicate scope differences or missing
codes in remaining; retain all independent restrictions and conflicts."""


def rule_for(field):
    """Keep the same scope test across readers with different wire names."""
    return RULE.replace('matches_target', field)


Axis = Literal['SAME', 'DIFFERENT', 'UNKNOWN', 'CONFLICT']


class Dimensions(shared.Strict):
    population: Literal['SAME_GROUP', 'EXPLICIT_REFERENCE', 'DIFFERENT', 'UNKNOWN', 'CONFLICT'] = Field(
        description=(
            'Compare the group definitions, including all inclusion and exclusion criteria. '
            'SAME_GROUP needs matching groups in the sources. EXPLICIT_REFERENCE needs a direct '
            'link to the stated group or its mix. Distinguish a model of the study group from '
            'a different population. Do not require the same individual records for a distribution. '
            'If the source describes a model but does not link its population to the requested '
            'group, use UNKNOWN. A narrower population, a sample selected on a different rule, '
            'or a different setting must never be silently equated.'))
    outcome: Axis = Field(description='Same outcome definition and time horizon, independent of file codes.')
    period: Axis = Field(description='Compare study periods, including a shared time window stated once.')
    setting: Axis = Field(description='Compare study conditions and any requested background restrictions.')


class Scope(Dimensions):
    target_evidence: list[shared.Citation] = Field(min_length=1)
    data_evidence: list[shared.Citation] = Field(min_length=1)


def fields(reading):
    family = (reading.get('family') or {}).get('value')
    if family in POLICY_FAMILIES:
        # Older policy readings have only a Boolean and a different signed audit.
        info = (reading.get('information') or {}).get('value') or {}
        return ('target', 'information') if info.get('scope_dimensions') else None
    pair = {'DAG_JOINT': ('dag_target', 'dag_information'),
            'NETWORK_JOINT_MEANS': ('network_target', 'mean_information')}.get(
                family)
    if pair and all(isinstance((reading.get(k) or {}).get('value'), dict) for k in pair):
        return pair
    return None


def decision(scope):
    axes = [scope[k] for k in AXES]
    if 'CONFLICT' in axes:
        return None
    if 'DIFFERENT' in axes:
        return False
    return None if 'UNKNOWN' in axes else True


def _refs(row):
    return {e['source_id'] for e in row.get('evidence', ())}


def _review_refs(audit, field):
    return {e['source_id'] for e in audit['target_data_scope'][field]}


def disjoint_source(reading, audit, wire):
    """A veto only. Do not copy values from an inapplicable table to settle an audit.

    A disagreement about the target, an alternative source, a new restriction,
    or conflicting scope evidence still requires the ordinary review path.
    """
    pair = fields(reading)
    if not pair or audit.get('target_data_scope_version') != VERSION:
        return None
    target, data = pair
    flag = 'same_scope' if data == 'information' else 'matches_target'
    claim = reading[data]
    independent = audit['target_data_scope']
    if claim['value'][flag] is not False or decision(independent) is not False:
        return None
    findings = {f['field']: f for f in audit['findings']}
    if (findings.get('family', {}).get('verdict') != 'MATCH'
            or findings.get(target, {}).get('verdict') != 'MATCH'
            or findings.get(data, {}).get('verdict') != 'READING_ERROR'
            or any(f['verdict'] != 'MATCH' and f['field'] not in (data, 'coverage')
                   for f in findings.values())
            or any(c['status'] != 'NOT_ADOPTED' for c in reading.get('remaining', []))):
        return None
    # Compare exact source fragments, not just file names or phrases in a
    # reviewer's free-form reason. Require separate data evidence.
    left = _refs(reading[target]) & _refs(findings[target]) & _review_refs(audit, 'target_evidence')
    right = _refs(claim) & _refs(findings[data]) & _review_refs(audit, 'data_evidence')
    if not left or not right - left:
        return None
    axes = [k for k in AXES if independent[k] == 'DIFFERENT']
    original = ((wire.get(data) or {}).get('value') or {}).get(flag)
    dims = original if isinstance(original,dict) else claim['value'].get('scope_dimensions')
    if dims:
        axes = [k for k in axes if dims[k]=='DIFFERENT']
        if not axes or decision(dims) is not False:
            return None
    return dict(field=data, match_field=flag, axes=axes, target_refs=sorted(left),
                data_refs=sorted(right))


def request_dimensions(schema, *, policy=False):
    """Request the same four checks independently. Neither model chooses the reduction."""
    schema['$defs']['Dimensions']=Dimensions.model_json_schema()
    if policy:
        properties = schema['$defs']['Information']['properties']
        properties.pop('scope_dimensions')
        properties['same_scope'] = {
            '$ref':'#/$defs/Dimensions',
            'description':properties['same_scope']['description'] +
            ' Report the four comparisons separately. If two event descriptions '
            'may differ and no source settles their equivalence, report UNKNOWN '
            'for outcome. Keep missing plan probabilities separate.'}
        return
    for key in ('DagInformation','MeanInformation'):
        schema['$defs'][key]['properties']['matches_target']={
            '$ref':'#/$defs/Dimensions','description':RULE +
            ' Report a separate verdict per dimension. The program derives true, false or null.'}


def project(raw, *, policy=False):
    """Preserve legacy booleans and all other claims, including citations."""
    if not isinstance(raw,dict):
        return raw,[]
    result=dict(raw)
    conversions=[]
    key = 'same_scope' if policy else 'matches_target'
    for field in (('information',) if policy else ('dag_information','mean_information')):
        claim=raw.get(field)
        value=claim.get('value') if isinstance(claim,dict) else None
        axes=value.get(key) if isinstance(value,dict) else None
        if policy and isinstance(value,dict) and 'scope_dimensions' in value:
            # Canonical, already bound reading. Never take a separately
            # supplied aggregate over its source dimensions, even on replay.
            saved=Dimensions.model_validate(value['scope_dimensions']).model_dump()
            if axes is not decision(saved):
                raise ValueError('POLICY_SCOPE_PROJECTION_CHANGED')
            continue
        if not isinstance(axes,dict):
            continue
        dimensions=Dimensions.model_validate(axes).model_dump()
        match=decision(dimensions)
        projected = dict(value, **{key:match})
        if policy:
            projected['scope_dimensions'] = dimensions
        result[field]=dict(claim,value=projected)
        conversions.append(dict(field=field+'.value.'+key,action='COMPARE_SCOPE_DIMENSIONS',
                                dimensions=dimensions,canonical=match))
    return result,conversions


def augment(request, reading):
    pair = fields(reading)
    if not pair:
        return request
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']
    key='same_scope' if pair[1]=='information' else 'matches_target'
    detail = Scope.model_json_schema()
    detail.pop('$defs', None)  # Cite the same enumerated source fragments.
    detail['description'] = (
        f'Independently compare {pair[0]} and {pair[1]} from original sources. '
        'Cite the question or target definition and, separately, the data description. '
        'SAME_GROUP requires the same defining group on both sides. EXPLICIT_REFERENCE '
        'requires a source explicitly linking them. Unspecified coverage is UNKNOWN. '
        f'Do not copy {key}. Check it against this comparison. An accurate null '
        'is MATCH. An accurate false is MATCH too. Keep an explicit difference in '
        f'{key}, with no request to assume transfer and no extra restriction. ' + rule_for(key))
    schema['properties'].update(target_data_scope_version=dict(type='string', const=VERSION),
                                target_data_scope=detail)
    schema['required'] += ['target_data_scope_version', 'target_data_scope']
    return dict(request, user_prompt=json.dumps(body, ensure_ascii=False))


def check(case, reading, audit, version, raw, *, current=False):
    pair = fields(reading)
    if version is None and raw is None and not current and pair!=('target','information'):
        return audit  # Replay of a receipt created before this additional check.
    if not pair:
        if version is not None or raw is not None:
            raise ValueError('UNEXPECTED_TARGET_DATA_SCOPE')
        return audit
    if version != VERSION:
        raise ValueError('TARGET_DATA_SCOPE_AUDIT_REQUIRED: compare the question and data independently')
    scope = Scope.model_validate(raw).model_dump(mode='json')
    for key, field in zip(('target_evidence', 'data_evidence'), pair):
        scope[key] = shared.resolve_evidence(case, scope[key])
        shared.check_citations(scope[key], shared.sources(case))
        # A source may contain both definitions, or a later reply may
        # establish a link. Keep the original anchors in either case.
        origins = {e['source_id'].split('#L')[0] for e in reading[field]['evidence']}
        if origins and not any(e['source_id'].split('#L')[0] in origins for e in scope[key]):
            raise ValueError('TARGET_DATA_SCOPE_EVIDENCE: cite the original source for ' + field +
                             ' in ' + key + ' as well as any clarification')
    finding = next(f for f in audit['findings'] if f['field'] == pair[1])
    key='same_scope' if pair[1]=='information' else 'matches_target'
    source=reading[pair[1]]['value']
    dims=source.get('scope_dimensions')
    # Two unknowns can concern different things. Do not lose that distinction
    # by comparing just the collapsed Boolean.
    def meaning(axis):
        return 'SAME' if axis in ('SAME_GROUP','EXPLICIT_REFERENCE') else axis
    disagreement=dims and any(meaning(dims[k])!=meaning(scope[k]) for k in AXES)
    if finding['verdict'] == 'MATCH' and (source[key] is not decision(scope) or disagreement):
        finding.update(verdict='READING_ERROR', question=None,
                       evidence=scope['target_evidence'] + scope['data_evidence'],
                       reason=f'Recheck {key} against the source. ' + rule_for(key))
    audit.update(target_data_scope_version=VERSION, target_data_scope=scope)
    return audit
