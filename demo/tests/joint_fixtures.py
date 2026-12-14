"""Synthetic review helpers; no production approval or LLM result."""
from cfm_id import joint_natural_entry as entry
from cfm_id_llm import joint_reading as reader, design_scope_audit as scope
from cfm_id_llm.compact_study import digest


def aligned_scope(reading):
    """Explicit same-group testimony for synthetic fixtures with matching sources."""
    from cfm_id_llm.target_data_scope import VERSION, fields
    pair=fields(reading)
    if not pair or reading[pair[1]]['value']['matches_target'] is not True:
        return {}
    target,data=(reading[k]['evidence'] for k in pair)
    return dict(target_data_scope_version=VERSION,target_data_scope=dict(
        population='SAME_GROUP',outcome='SAME',period='SAME',setting='SAME',
        target_evidence=target,data_evidence=data))

def prepared(case,s):
    s=reader.inspect(case,s)
    a=dict(binding=reader.binding(case,s),scientific_approval=False,findings=[dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),reason='test audit fixture',question=None) for k,v in reader.fields(s).items()])
    reader.check_audit(case,s,a)
    report=dict(version='direct-verification/25',draft={'status':'PARTIAL'},draft_sha256=digest({'status':'PARTIAL'}),checks=[])
    return entry.plan(case,entry.base(report,case,s,a))

def premise_fields(reading):
    """Mock a matching reviewer for synthetic prompts only, never research evidence."""
    from cfm_id_llm import network_premises as premises
    if (reading.get('family') or {}).get('value') not in premises.FAMILIES:
        return {}
    answers = {}
    for i, claim in enumerate(reading.get('conditions', [])):
        rule = premises.RULES.get(claim['code'])
        if rule:
            answers[f'conditions.{i}'] = {
                'ADOPTED': rule.assertion, 'NOT_ADOPTED': 'EXPLICITLY_DECLINED',
                'UNKNOWN': 'NOT_STATED', 'UNDECIDED': 'UNDECIDED',
                'CONTRADICTED': 'CONFLICT'}[claim['status']]
    return dict(network_premises=dict(version=premises.VERSION, **answers)) if answers else {}


def audit_fields(reading):
    """Explicit fixture declarations only; never used by production code."""
    premises=premise_fields(reading)
    if not isinstance(reading.get('design'),dict):return premises
    d=reading['design']; value=d.get('value')
    return dict(**premises,design_scope_version=scope.VERSION,design_scope=dict(
        basis='EXPLICIT_JOINT_RULE' if value else 'NOT_STATED',
        rule=scope.KINDS[value['kind']] if value else 'UNKNOWN',evidence=d['evidence']))


def complete_network_audit(evidence, statement):
    """Explicit complete-network receipt for synthetic source-audit mocks."""
    from copy import deepcopy
    from cfm_id_llm.network_completeness_audit import VERSION
    assert any(statement in row['quote'] for row in evidence)
    return dict(network_completeness_version=VERSION,
        network_completeness=dict(basis='COMPLETE_DECLARED',
            evidence=deepcopy(evidence), coverage_statement=statement))
