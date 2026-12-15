"""Check what was allocated, what was recorded and what the question compares.

These diagnostics can only stop or propose a question for independent review.
They never authorize a treatment substitution, approval or calculation.
"""
from cfm_id_llm.fact_evidence import agreed_spans, matched_spans
from cfm_id_llm.information_scope_audit import claims
from cfm_id_llm.joint_reading import sources


ASSIGNMENT_GAP = 'ASSIGNMENT_TO_ACTION_UNRESOLVED'
DIFFERENT = 'RECORDED_TREATMENT_DIFFERS'


def assignment_message(case):
    return ('Did the assigned arrangement match what actually happened?'
            if case.get('response_language') == 'en' else '抽签安排和实际执行情况是否一致？')


def difference_message(case, recorded=None, requested=None):
    if case.get('response_language') == 'en':
        if recorded and requested:
            return (f'You asked about “{requested}”. The file records “{recorded}”. '
                    'To make this comparison, we need the action you asked about linked to each outcome.')
        return ('This method needs a record of the treatment in your question linked to each outcome. '
                'The files only record a different variable. Using it would change the question.')
    if recorded and requested:
        return (f'你问的是“{requested}”，表中记录的是“{recorded}”。'
                '需要把你问的行为和每条结果对应起来，才能做这项比较。')
    return '这个方法需要能与结果逐一对应的处理记录。文件只记录了另一个变量，改用它会改变原来的研究问题。'


def _issue(case, audit, *, matches, records, requested=None, recorded=None,
           assignment=(), question=None):
    """Common stop-or-review rule after method-specific evidence checks.

    Records may measure the requested action without showing who followed
    the assignment. Neither outcome of this function permits calculation.
    """
    disputed = sorted(f['field'] for f in audit['findings'] if f['verdict'] != 'MATCH')
    if matches is False:
        cause = DIFFERENT
        question = None
        message = difference_message(case, recorded, requested)
    elif matches is True and records and assignment and question:
        cause = ASSIGNMENT_GAP
        message = assignment_message(case)
    else:
        return None
    return dict(field='information' if cause == DIFFERENT else 'design', cause=cause,
                unverified_fields=disputed, reason=message, question=question,
                evidence=[*assignment, *records], requested=requested, recorded=recorded,
                assignment_refs=[v['source_id'] for v in assignment])


def reviewed_difference(case, audit, check):
    """Use the original lines bound to the intervention review, never its paraphrase."""
    if check['status'] != 'DIFFERENT':
        return None
    from cfm_id_llm.intervention_alignment import KEY
    catalog = sources(case)
    review = audit[KEY]
    refs = dict.fromkeys((review.get('record_ref'), review.get('link_ref')))
    records = [dict(source_id=sid, quote=catalog[sid]) for sid in refs if sid in catalog]
    return _issue(case, audit, matches=False, records=records,
                  requested=check.get('requested'), recorded=check.get('recorded'))


def assignment_gap(case, reading, audit):
    """A known lottery and known records can still describe different events.

    Ask the gap reviewer about both sources before rewriting a design. The
    original design objection stays in force even if the gap is confirmed.
    """
    if (reading['family']['value'] not in ('NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY')
            or (audit.get('design_scope') or {}).get('basis') != 'EXPLICIT_JOINT_RULE'):
        return None
    rows = {f['field']: f for f in audit['findings']}
    objections = {k: f['verdict'] for k, f in rows.items() if f['verdict'] != 'MATCH'}
    if (set(objections) != {'design','coverage'}
            or set(objections.values()) != {'READING_ERROR','NEEDS_CLARIFICATION'}):
        return None
    catalog = sources(case)
    # The objection and the question must point to both parts of the same
    # issue. A shared file name or an unrelated question is insufficient.
    def cited(row):
        return {e['source_id'] for e in row.get('evidence', ())
                if e.get('quote') and e['quote'] == catalog.get(e['source_id'])
                and e['source_id'].split('#')[0] != 'question'}

    problem = next(rows[k] for k,v in objections.items() if v == 'NEEDS_CLARIFICATION')
    anchors = cited(rows['design']) & cited(rows['coverage'])
    design_refs = anchors & cited(reading['design']) & cited(audit['design_scope'])
    if not design_refs or not problem.get('question'):
        return None
    study = matched_spans(catalog, reading, audit, 'study')
    evidence = set()
    info = claims(reading)
    scopes = audit.get('information_scopes', ())
    if {s['field'] for s in scopes} != set(info) or len(scopes) != len(info):
        return None
    for scope in scopes:
        field = scope['field']
        value = info[field]['value']
        if scope.get('nature') != 'FINITE_SAMPLE':
            if value.get('availability') == 'FINITE_SAMPLE':
                return None
            continue
        observation = value.get('observation') or {}
        logged = scope.get('treatment_record')
        if (value.get('availability') != 'FINITE_SAMPLE' or value.get('same_scope') is not True
                or scope.get('statistic') != 'RECORDS'
                or logged != {'recorded':True, 'matches':True}
                or observation.get('treatment_record') != logged
                or observation.get('treatment_matches_definition') is not True):
            return None
        spans = agreed_spans(catalog, info[field], rows.get(field), scope)
        related = anchors.intersection(spans, study) - design_refs
        if not related:
            return None
        evidence.update(related)
    def quotes(refs):
        return [dict(source_id=sid, quote=catalog[sid]) for sid in sorted(refs)]

    issue = _issue(case, audit, matches=True, records=quotes(evidence),
                   assignment=quotes(design_refs), question=problem['question'],
                   requested=reading['study']['value']['treatment'])
    if issue is None:
        return None
    # The request already contains the complete design and study. Only the
    # cross-references need repeating for the independent citation check.
    return dict(design=dict(reason_code=issue['cause'], proposed_questions=[issue['question']],
        candidate=dict(evidence=issue['evidence'], assignment_refs=issue['assignment_refs']),
        instruction='Check whether the documented assignment rule applies to the action being compared. '
                    'A treatment record alone does not prove compliance. Cite both the allocation '
                    'and the recorded action. If the original resolves the issue, report READING_OMISSION.'))


def mismatch(case, reading, audit):
    """A limiting record is decisive only when it covers *all* supplied sources.

    A design disagreement can be a consequence of substituting a randomized offer
    for a user's target. It stays recorded. Never suppress a disputed measurement,
    target, conflicting source, an alternate usable data source or a missing code.
    """
    info = claims(reading)
    if not info or reading['family']['value'] not in (
            'NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY', 'NETWORK_OBSERVATIONAL_POLICY'):
        return None
    scopes = {item['field']: item for item in audit.get('information_scopes', [])}
    findings = {item['field']: item for item in audit['findings']}
    if set(scopes) != set(info) or not all(
            findings.get(f, {}).get('verdict') == 'MATCH' for f in (*info, 'study')):
        return None
    objections = {k for k, f in findings.items() if f['verdict'] != 'MATCH'}
    # The scope reviewer can object to calling the requested treatment randomized
    # even when the design reviewer only checked the allocation. Keep both verdicts.
    # Only the documented single target is diagnosed and the entire run stops.
    disputed_scope = (
        'coverage' in objections and objections.issubset({'design','coverage'})
        and all(findings[k]['verdict']=='READING_ERROR' for k in objections)
        and reading['family']['value']=='NETWORK_LOCAL_BUNDLE'
        and len(reading['targets']) == 1
        and findings.get('target_scope_crosscheck', {}).get('verdict')=='MATCH'
        and findings.get('targets.0', {}).get('verdict')=='MATCH')
    if not disputed_scope and not objections.issubset({'design'}):
        return None
    evidence = []
    for key, claim in info.items():
        v, scope = claim['value'], scopes[key]
        obs = v.get('observation') or {}
        if (v.get('availability') != 'FINITE_SAMPLE' or v.get('same_scope') is not True
                or obs.get('treatment_matches_definition') is not False
                or scope.get('nature') != 'FINITE_SAMPLE' or scope.get('statistic') != 'RECORDS'
                or scope.get('measurement') != 'DIFFERENT_VARIABLE'):
            return None
        # Both reader and reviewer must cite the underlying record, not just the question.
        ids = {e['source_id'] for e in claim['evidence']}
        cited = [e for e in scope['evidence'] if e['source_id'] in ids
                 and e['source_id'].split('#')[0] != 'question' and e.get('quote')]
        if not cited:
            return None
        evidence.extend(scope['evidence'])
    en = case.get('response_language') == 'en'
    diagnostic = _issue(case, audit, matches=False, records=evidence,
                        requested=reading['study']['value'].get('treatment'))
    if 'design' in objections:
        diagnostic['reason'] += (' The assignment rule for the requested treatment also remains unverified.'
                    if en else '所问处理的分配规则也未通过核验。')
    elif disputed_scope:
        diagnostic['reason'] += (' The scope of the records also remains unverified.'
                    if en else '记录范围也未通过核验。')
    return diagnostic
