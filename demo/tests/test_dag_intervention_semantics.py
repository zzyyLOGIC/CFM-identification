"""All source readers/audits interpret model interventions by the same rule.

This is a source interpretation contract, not a fallback that adopts unknown
conditions. The existing condition-decision tests cover those runtime gates.
"""
import json
from cfm_id_llm import joint_reading, source_gap_review, dag_reading, dag_id_reading
from cfm_id_llm import joint_prompt_english
from cfm_id_llm.source_interpretation import DAG_INTERVENTION_SEMANTICS
from demo.tests.test_joint_natural_entry import fixture


def test_intervention_contract_reaches_default_and_specialized_read_audit():
    case, wire = fixture('DAG_JOINT')
    checked = joint_reading.inspect(case, wire)
    requests = [joint_reading.request(case), joint_reading.audit_request(case, checked),
                source_gap_review.request(case, checked, {'dag_target': {'candidate': checked['dag_target']}})]
    for request in requests:
        assert DAG_INTERVENTION_SEMANTICS in request['system_prompt']
    audit_schema = json.loads(requests[1]['user_prompt'])['output_schema']
    assert audit_schema['properties']['scientific_approval']['const'] is False
    # Legacy source routes and optional English profile must not demand a
    # different literal source sentence for exactly the same model query.
    for prompt in [dag_reading.SYSTEM, dag_id_reading.SYSTEM,
                   joint_prompt_english.READ, joint_prompt_english.AUDIT]:
        assert DAG_INTERVENTION_SEMANTICS in prompt
