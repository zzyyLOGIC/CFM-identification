"""Explicit optional assumptions, kept apart from assignment facts and approvals."""
import re

SOURCE_ID = 'user_input_assumptions'

COMMON = {
    'consistency': '本次明确采用一致性：观察到的结果对应实际执行的完整处理安排，处理内容与研究中的定义一致。',
    'finite_means': '本次明确采用均值存在且有限：本次问题涉及的平均结果存在且有限。',
}
COMMON_EN = {
    'consistency': 'I assume that each recorded outcome is the outcome under the actual assignment, including the assignments of others when relevant. The treatment is defined as described in this study.',
    'finite_means': 'I assume that the averages involved in this question exist and are finite.',
}


def common_declaration(choices, question):
    # Preserve the scope of the user's choice. The normal source review still
    # checks for conflicts and for any premises specific to this study.
    english = re.search(r'[a-zA-Z]', question) and not re.search(r'[\u3400-\u9fff]', question)
    if english:
        return dict(source_id=SOURCE_ID, kind='OTHER', label='Assumptions selected by the user',
            text='These assumptions apply to all people or units, periods and assignments in this question.\n'
                 + '\n'.join(COMMON_EN[code] for code in choices))
    return dict(source_id=SOURCE_ID, kind='OTHER', label='用户明确勾选的通用前提',
        text='以下仅是用户本次研究声明，适用于本次所问范围内的对象、时期与处理安排；仍须核对适用范围和材料冲突，不代表审核已通过。\n'
             + '\n'.join(COMMON[code] for code in choices))


def append_choices(case, choices):
    if (not isinstance(choices, list) or any(not isinstance(code, str) or code not in COMMON for code in choices)
            or len(set(choices)) != len(choices)):
        raise ValueError('INVALID_COMMON_ASSUMPTIONS')
    if choices:
        if any(s['source_id']==SOURCE_ID for s in case['sources']):
            raise ValueError('DATA_SOURCE_ID_COLLISION')
        case['sources'].append(common_declaration(choices,case['business_question']))


def selected_lines(case):
    """Index only an intact declaration. This is a locator, never an approval."""
    docs = [s for s in case.get('sources', ()) if s.get('source_id') == SOURCE_ID]
    if len(docs) != 1:
        return {}
    doc = docs[0]
    codes = {text: code for labels in (COMMON, COMMON_EN) for code, text in labels.items()}
    choices = [codes.get(line) for line in (doc.get('text') or '').split('\n')[1:]]
    if not choices or None in choices or len(choices) != len(set(choices)):
        return {}
    expected = common_declaration(choices, case.get('business_question', ''))
    if any(doc.get(k) != value for k, value in expected.items()):
        return {}
    return {code: f'{SOURCE_ID}#L{i}' for i, code in enumerate(choices, 2)}


def describe_sources(case):
    """Share exact line references with extraction, correction and independent review."""
    labels = {s['source_id']: s.get('label', '') for s in case.get('sources', [])}
    lines = selected_lines(case)
    if lines:
        locations = ', '.join(f'{code}={line}' for code, line in lines.items())
        labels[SOURCE_ID] += (
            f' (scope={SOURCE_ID}#L1, {locations}). Check these declarations against the '
            'original lines, exceptions and later replies. Preserve conflicts and narrower '
            'scopes. No other premise, design fact or research approval follows.')
    return labels


def _applicable_lines(case, reading):
    """Only names with the same meaning in the current source contract."""
    from .network_premises import FAMILIES
    family = (reading.get('family') or {}).get('value')
    if family not in FAMILIES and family != 'DAG_JOINT':
        return {}
    # A DAG or joint means contract has no stand-alone finite_means slot.
    # In particular, do not turn a finite average into a stronger moment claim.
    allowed = {'consistency'}
    if family in ('NETWORK_LOCAL_BUNDLE','NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY'):
        allowed.add('finite_means')
    return {k: v for k, v in selected_lines(case).items() if k in allowed}


def missing_lines(case, reading):
    present = {c['code'] for c in reading.get('conditions', ())}
    return {k: v for k, v in _applicable_lines(case, reading).items() if k not in present}


def check_omissions(case, reading, audit):
    """Escalate a missed declaration to the existing bounded correction, never to MATCH.

    A full-scope opt-in can expose a missed source line. It cannot resolve a
    refusal, choose between scopes, or establish a compound or model-specific claim.
    """
    from .network_premises import FAMILIES, KEY, RULES, PREMISE_CHECKS
    family = (reading.get('family') or {}).get('value')
    lines = _applicable_lines(case, reading)
    if not lines:
        return audit
    findings = {f['field']: f for f in audit['findings']}
    coverage = findings.get('coverage')
    conditions = reading.get('conditions', ())
    missing = {k:v for k,v in lines.items() if not any(c['code']==k for c in conditions)}
    if missing and coverage and coverage['verdict'] == 'MATCH':
        from .joint_reading import resolve_evidence
        refs = [SOURCE_ID+'#L1', *missing.values()]
        evidence = resolve_evidence(case, [dict(source_id=ref) for ref in refs])
        coverage.update(verdict='READING_ERROR', question=None,
            evidence=coverage['evidence']+[c for c in evidence if c not in coverage['evidence']],
            reason='Missing condition records for declared assumptions: '+', '.join(missing)+
                   '. Check the original scope, exceptions, conflicts and later replies.')
    for code, line in lines.items():
        rows = [(i, c) for i, c in enumerate(conditions) if c['code'] == code]
        if len(rows) != 1:
            continue
        index, row = rows[0]
        if row['status'] != 'UNKNOWN' or row.get('all_assignments') is False:
            continue
        covered = row.get('covered_nodes')
        if covered and set(covered) != set(((reading.get('network') or {}).get('value') or {}).get('nodes', ())):
            continue
        if row.get('target_indices') or row.get('local_scope'):
            continue
        path = f'conditions.{index}'
        finding = findings.get(path)
        # A genuine clarification (e.g. a conflicting exception in a reply)
        # must survive even if one of the inputs contains a declaration.
        if not finding or finding['verdict'] != 'MATCH':
            continue
        if family in FAMILIES:
            basis = PREMISE_CHECKS.basis(row, (audit.get(KEY) or {}).get(path), finding)
            if basis not in ('NOT_STATED', *RULES[code].related_only):
                continue
        # Retain all original citations. The bound catalog supplies these two
        # line references to the correction, which must pass a fresh audit.
        finding.update(verdict='READING_ERROR', question=None, reason=(
            f'Check the explicit {code} declaration at {line} and its scope at {SOURCE_ID}#L1. '
            'Reconcile it with the original evidence, exceptions and replies. Keep any '
            'conflict or limited scope. Do not infer other premises or user approval.'))
    return audit
