"""Separate unverified outcome links from missing policy facts before a repair.

Nothing in this module can make a disputed reading usable for a calculation.
Only a separate review of the original sources can authorize a question.
"""
from .target_data_scope import POLICY_FAMILIES


def missing_shares(target):
    """Only proposed lotteries, never a fixed plan, a range, or historical odds."""
    missing = []
    for prefix in ('', 'reference_') if target['quantity']=='DIFFERENCE' else ('',):
        sides = target.get(prefix+'components') or []
        rule = target.get(prefix+'draw_rule') or {}
        if (len(sides)>1 and rule.get('value')=='PRESPECIFIED_RANDOM'
                and not any(p.get('probability_bounds') is not None for p in sides)
                and any(p.get('probability') is None for p in sides)):
            missing.append(prefix+'components')
    return missing


def with_plan_gaps(reading, gaps):
    """Bring a separately missing draw rule to the same source check as the scope."""
    target=reading['target']['value']
    missing=missing_shares(target)
    if not missing or 'target' in gaps:
        return gaps
    return dict(gaps,target=dict(candidate=reading['target'],reason_code='FUTURE_PLAN_SHARES',
        missing_components=missing,proposed_questions=[],
        instruction='Check the chances of the listed plans under the proposed lottery. '
                    'If given in the sources, identify the omission. If missing, ask for '
                    'the proposed chances only. Historical odds answer a different question.'))


def disputed_event(reading, audit):
    """Triage one disputed link, not an arbitrary set of adverse findings."""
    if (reading.get('family',{}).get('value') not in POLICY_FAMILIES
            or not reading.get('reported_event') or reading.get('remaining')):
        return {}
    info=reading['information']['value']
    if (info.get('same_scope') is not None or info.get('observation')
            or info.get('availability')!='SYMBOLIC_POPULATION_OPERATOR'):
        return {}
    # A disputed source value or a changed intervention needs a repair. An
    # exact, cited event with a missing link to the question needs triage.
    findings={f['field']:f for f in audit['findings']}
    fields={k for k,f in findings.items() if f['verdict']!='MATCH'}
    allowed={'reported_event','study','information','outcome_bounds',
             'exact_means','coverage','target_scope_crosscheck'}
    if (not {'reported_event','information'} <= fields or not fields <= allowed
            or any(findings[k]['verdict']!='READING_ERROR' for k in fields)
            or any(findings.get(k,{}).get('verdict')!='MATCH' for k in ('family','target'))):
        return {}
    def refs(row):
        return {e['source_id'] for e in row['evidence']}
    target=refs(reading['target']) & refs(findings['target'])
    event=refs(reading['reported_event']) & refs(reading['information'])
    objection=refs(findings['reported_event']) & refs(findings['information'])
    question={k for k in target & objection if k.split('#')[0]=='question'}
    if not question or not (event & objection) - question:
        return {}
    return with_plan_gaps(reading,dict(
        reported_event=dict(candidate=reading['reported_event'],reason_code='DISPUTED_EVENT_LINK',
            proposed_questions=[],target_refs=sorted(question),event_refs=sorted((event & objection)-question),
            instruction='Compare the requested outcome with the event the source measures. '
                        'Check the original definition and supplied values. If an event was '
                        'misread or the link is already stated, flag READING_OMISSION. '
                        'If the two differ explicitly, use INFORMATION_NOT_SUPPORTED. '
                        'If equivalence is genuinely unstated, ask about it without assuming it.'),
        information=dict(candidate=reading['information'],reason_code='TARGET_DATA_SCOPE_REQUIRED',
            proposed_questions=[],instruction='Check the population, time and setting separately. '
            'Do not repeat the event question. If only the event link is missing, '
            'cover that same gap with the identical question.')))
