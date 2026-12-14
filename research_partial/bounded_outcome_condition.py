"""Source-bound, user-confirmed outcome definition for an optional comparison.

This is not an NLP range extractor or scientific approval. In particular, an
empirical minimum/maximum is not a potential-outcome bound. The caller retains
the original reviewed target and all remaining premises.
"""
from copy import deepcopy
from cfm_id.finite_mean_joint_contract import rational
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources

SCOPE = 'ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES'
FIELDS = {'lower', 'upper', 'unit', 'source_id', 'quote', 'basis', 'scope', 'confirmed'}


def missing_basic_conditions(facts, required):
    """Reuse POINT's audited-domain implication without changing declarations.

    A refused condition is never inferred back into the analysis. The existing
    implication accepts only an unstated moment declaration with a valid
    all-target bounded outcome definition (including the binary domain).
    Other basic premises still require their own adopted source declarations.
    """
    from cfm_id.local_observation_contract import observational_bounded_mean_basis
    missing=[]
    for name in required:
        if facts['assumptions'][name]['value'] is True:
            continue
        if name=='finite_conditional_first_moments' and observational_bounded_mean_basis(facts):
            continue
        missing.append(name)
    return missing


def declaration(case, facts, value):
    if facts['study']['outcome_kind'] != 'CONTINUOUS':
        raise ValueError('这项范围补充只用于连续结果；不能改写原结果类型。')
    if not isinstance(value, dict) or set(value) != FIELDS:
        raise ValueError('请完整填写结果定义的上下限、单位和原文依据。')
    if (value['basis'] != 'OUTCOME_DEFINITION' or value['scope'] != SCOPE
            or value['confirmed'] is not True):
        raise ValueError('需确认这是结果定义对原评价对象在所有相关安排下的范围，不能使用样本极值。')
    try:
        lo, hi = (rational(value[k].strip() if isinstance(value[k], str) else value[k])
                  for k in ('lower', 'upper'))
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        raise ValueError('上下限请填写有限的小数或分数。') from None
    if lo >= hi:
        raise ValueError('结果下限必须小于上限。')
    unit = value['unit']
    if not isinstance(unit, str) or not unit.strip() or len(unit) > 80:
        raise ValueError('请填写原结果的单位；不能在这里改换量纲。')
    sid, quote = value['source_id'], value['quote']
    catalog = sources(case)
    if (not isinstance(sid, str) or sid not in catalog or not isinstance(quote, str)
            or not quote.strip() or len(quote) > 8000 or quote.strip() not in catalog[sid]):
        raise ValueError('范围依据必须引用原分析材料中的原文。')
    # Evidence membership is checked mechanically; its meaning is the user's
    # explicit assertion, never silently represented as automatic verification.
    return dict(value, lower=str(lo), upper=str(hi), unit=unit.strip(), quote=quote.strip())


def bind(case, facts, value):
    raw = declaration(case, facts, value)
    return dict(version='bounded-outcome-condition/1', declaration=raw,
        outcome=deepcopy(facts['study']['outcome']), target=deepcopy(facts['target']),
        conditioning=deepcopy(facts['conditioning']), source_sha256=digest(case),
        user_confirmed_semantics=True, machine_checked_quote_membership=True,
        machine_verified_range_semantics=False, scientific_approval=False,
        sample_extrema_allowed=False)


def bind_reading(case, facts):
    """Validate an audited range; callers must separately bind its user decision.

    Multiple source fragments may jointly define the range. No quote or unit
    is synthesized, and this receipt does not itself grant scientific approval.
    """
    raw=deepcopy(facts.get('outcome_definition_range'))
    if not raw or raw.get('basis')!='OUTCOME_DEFINITION' or raw.get('scope')!=SCOPE:
        raise ValueError('OUTCOME_DEFINITION_RANGE_REQUIRED')
    lo,hi=(rational(raw[k]) for k in ('lower','upper'))
    if lo>=hi or not isinstance(raw['unit'],str) or not raw['unit'].strip():
        raise ValueError('FINITE_ORDERED_OUTCOME_RANGE_AND_UNIT_REQUIRED')
    catalog=sources(case);ids=raw['source_ids']
    from cfm_id_llm.observational_effect_source import refs
    locations={v['source_id']:v for v in refs(case)['aliases'].values()}
    if not ids or len(set(ids))!=len(ids) or not set(ids)<=locations.keys():
        raise ValueError('ORIGINAL_OUTCOME_RANGE_SOURCES_REQUIRED')
    evidence=[]
    for k in ids:
        loc=locations[k];sid='question' if loc['doc_id']=='__question__' else loc['doc_id']
        quote=loc['text'].replace('\r\n','\n').replace('\r','\n')
        if sid not in catalog or quote not in catalog[sid]:raise ValueError('OUTCOME_RANGE_QUOTE_CHANGED')
        evidence.append(dict(source_id=sid,quote=quote))
    return dict(version='audited-outcome-definition/1',declaration=dict(raw,lower=str(lo),upper=str(hi)),
        evidence=evidence,
        outcome=deepcopy(facts['study']['outcome']),target=deepcopy(facts['target']),
        conditioning=deepcopy(facts['conditioning']),source_sha256=digest(case),
        user_confirmation_required=True,scientific_approval=False,sample_extrema_allowed=False)
