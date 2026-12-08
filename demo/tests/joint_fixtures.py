"""Synthetic review helpers; no production approval or LLM result."""
from cfm_id import joint_natural_entry as entry
from cfm_id_llm import joint_reading as reader, design_scope_audit as scope
from cfm_id_llm.compact_study import digest

def prepared(case,s):
    s=reader.inspect(case,s)
    a=dict(binding=reader.binding(case,s),scientific_approval=False,findings=[dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),reason='test audit fixture',question=None) for k,v in reader.fields(s).items()])
    reader.check_audit(case,s,a)
    report=dict(version='direct-verification/25',draft={'status':'PARTIAL'},draft_sha256=digest({'status':'PARTIAL'}),checks=[])
    return entry.plan(case,entry.base(report,case,s,a))

def audit_fields(reading):
    """Explicit fixture declarations only; never used by production code."""
    if not isinstance(reading.get('design'),dict):return {}
    d=reading['design']; value=d.get('value')
    return dict(design_scope_version=scope.VERSION,design_scope=dict(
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
