"""Stop only on a documented mismatch, with no scientific or mathematical approval."""
from cfm_id_llm.information_scope_audit import claims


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
    message = ('This method needs a record of the treatment in your question linked to each outcome. '
               'The files only record a different variable. Using it would change the question.'
               if en else '这个方法需要能与结果逐一对应的处理记录。文件只记录了另一个变量，'
               '改用它会改变原来的研究问题。')
    if 'design' in objections:
        message += (' The assignment rule for the requested treatment also remains unverified.'
                    if en else '所问处理的分配规则也未通过核验。')
    elif disputed_scope:
        message += (' The scope of the records also remains unverified.'
                    if en else '记录范围也未通过核验。')
    return dict(field='information', cause='RECORDED_TREATMENT_DIFFERS',
                unverified_fields=sorted(objections),
                reason=message, question=None, evidence=evidence)
