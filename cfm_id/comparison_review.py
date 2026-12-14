"""Compare the draft to the audited estimand. A draft never authorizes a choice."""
from cfm_id_llm.local_target_event_audit import LEGACY_VERSION, fixed_total

AMBIGUOUS = ('UNRESOLVED', 'CONFLICTING')


def draft_summary(draft, question, single):
    if not isinstance(draft, dict):
        return {}
    answers = draft.get('answers')
    if not isinstance(answers, list):
        answers = [draft]
    if not (single and len(answers) == 1):
        answers = [x for x in answers if isinstance(x,dict) and x.get('question_part') == question]
    if len(answers) != 1 or not isinstance(answers[0],dict):
        return {}
    target = answers[0].get('target')
    if not isinstance(target,dict):
        return {}
    rule = target.get('remaining_assignment')
    return dict(rule=rule if rule in ('PER_ARM_DRAW','SAME_OTHERS','OTHER') else 'UNRESOLVED',
                status=answers[0].get('status'))


def describe(case, report, index):
    e = report['joint_entry']
    reading = e['reading']
    field = f'targets.{index}'
    event = next((x for x in e['audit'].get('local_target_events',[]) if x['field']==field), {})
    basis = event.get('remaining_basis')
    if not basis:
        return None
    t = reading['targets'][index]['value']
    total = fixed_total(reading['design']['value'])
    first, second = t['first']['own'], t['second']['own']
    if total is None or total < 1 or total >= len(reading['network']['value']['nodes']):
        # Do not describe a negative count or an impossible full quota as a choice.
        return None
    draft = draft_summary(report.get('draft'), t['question'], len(reading['targets'])==1)
    remaining = [total-first, total-second]
    en = case.get('response_language') == 'en'
    # Earlier records only audited changes to the focal unit's own treatment.
    # Keep their explanation stable for certificate replay. A peer exposure
    # may be a threshold or a category, so it cannot be subtracted from m.
    peer_change = (e['audit'].get('local_target_event_version') != LEGACY_VERSION and
                   t['first']['exposure'] != t['second']['exposure'])
    if peer_change and en:
        question = 'When the situation for partners changes, how should the remaining places be assigned?'
        quota = (f'Keep {total} places in total. In each case, average over the original draw '
                 'among assignments that meet the stated conditions for this unit and its partners.')
        same = ('Keep the assignments outside the comparison fixed in both cases, '
                'even if that changes the total.')
        stop = ('This comparison holds other assignments fixed. The method averages over the '
                'original draw separately in each case and cannot verify that comparison.')
    elif peer_change:
        question = '同伴的入选情况变化时，其余名额怎么分？'
        quota = (f'总名额保持 {total} 个。两种情况下，分别在符合本人和同伴条件的安排中，'
                 '按原抽签概率取平均。')
        same = '只改变题目指定的部分，其余对象的入选名单保持相同，允许总名额变化。'
        stop = ('本次要求固定比较范围以外的安排。当前方法在两种情况下分别按原抽签规则取平均，'
                '无法核验这项比较。')
    elif en:
        quota = (f'Keep {total} places in total. If this unit gets one, the others share {total-1}. '
                 f'If it does not, the others share {total}. Apply the original draw in each case.')
        same = ('Keep the other units’ assignments the same in both cases. Only this unit changes, '
                'so the total can change.')
        question = 'When this unit switches, what happens to the other places?'
        stop = ('You chose to keep the other assignments unchanged. The original draw fixes the total. '
                'It cannot show both cases with the same assignments for everyone else. '
                'This method cannot verify that comparison or give bounds for it.')
    else:
        quota = (f'总名额保持 {total} 个。这个对象入选时，其他对象分 {total-1} 个名额。'
                 f'这个对象没入选时，其他对象分 {total} 个。两种情况都按原办法抽签。')
        same = '其他对象的入选名单保持相同，只改变这个对象是否入选，允许总名额变化。'
        question = '改变这个对象是否入选时，其他对象的名额怎么安排？'
        stop = ('您要求其他对象的安排不变。原抽签固定了总名额，无法在其他人安排完全相同的情况下，'
                '同时看到这个对象入选和没入选。当前方法无法核验这项比较或给出相应界限。')
    multi = len(reading['targets'])>1
    prefix = (f'Question {index+1}. ' if en else f'第 {index+1} 问，') if multi else ''
    return dict(field=field, basis=basis, quota=total, remaining=remaining,
                **({'peer_change': True} if peer_change else {}),
                draft_rule=draft.get('rule','UNRESOLVED'),
                disagrees=(basis in ('PER_ARM_DRAW','SAME_OTHERS')
                           and draft.get('rule') in ('PER_ARM_DRAW','SAME_OTHERS')
                           and draft['rule']!=basis),
                evidence=event['remaining_evidence'], question=prefix+question,
                choices=[prefix+quota,prefix+same], unsupported_message=stop)


def attach_choices(case, report):
    """Only expose options for a concrete gap confirmed by independent gap review."""
    e = report['joint_entry']
    if e.get('state') != 'NEEDS_INPUT' or not e.get('reading') or not e.get('gap_reviews'):
        return report
    allowed = {f['field']: f['question'] for f in e['gap_reviews'][-1]['findings']
               if f.get('question') and f['cause'] in ('MISSING_IN_SOURCE','SOURCE_CONFLICT')}
    options = []
    for i in range(len(e['reading']['targets'])):
        detail = describe(case, report, i)
        if detail and detail['basis'] in AMBIGUOUS and detail['field'] in allowed:
            # A model may also need another fact about this same target. Retain
            # the full reviewed question; suggestions fill only the allocation.
            options.append(detail)
    if options:
        e['comparison_choices'] = options
    return report
