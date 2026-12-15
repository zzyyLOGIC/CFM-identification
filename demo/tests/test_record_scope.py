"""Source evidence is separate from event coding and from approval."""
from copy import deepcopy
from itertools import product
import json

import pytest

from cfm_id import iv_natural_entry, joint_natural_entry, source_condition_choices
from cfm_id_llm import iv_source_reading as iv, local_bundle_reading as local
from cfm_id_llm import network_existing_reading as policy, network_premises, record_scope as scope
from cfm_id_llm.compact_study import digest
from demo.tests.test_local_bundle_entry import approved
from demo.tests.test_required_information import iv_study
from demo.tests.test_iv_natural_entry import action_audit


def facts(code, ref='s', **overrides):
    data = dict(subject='RESULT', stance='AS_WRITTEN', actual='COMPLETE_ASSIGNMENT',
                link_ref=ref, outcome_ref=ref)
    if code == scope.IV:
        data.update(actual='INSTRUMENT_AND_TREATMENT', binary_outcome=True)
    return dict(data, **overrides)


@pytest.mark.parametrize('code', [scope.IV, scope.NETWORK])
def test_no_action_log_codebook_or_partial_arrangement_can_grant_consistency(code):
    ev = [dict(source_id='s')]
    full = facts(code)['actual']
    for relation, plan, decision, domain in product(
            ('RESULT', 'NO_RESULT_LINK', 'WHOLE_RECORD', 'ACTIONS_ONLY', 'UNSPECIFIED'),
            (full, 'PART_ONLY', 'UNSPECIFIED'),
            ('AS_WRITTEN', 'EXPLICITLY_DECLINED', 'UNDECIDED', 'CONFLICT'),
            (True, False, None) if code == scope.IV else (True,)):
        wire = facts(code, subject=relation, actual=plan, stance=decision)
        if code == scope.IV:
            wire['binary_outcome'] = domain
        basis, status = scope.assess(code, wire, ev)
        allowed = (relation == 'RESULT' and plan == full
                   and domain is True and decision == 'AS_WRITTEN')
        assert (status == 'ADOPTED') == allowed
        rules = iv.PREMISE_CHECKS if code == scope.IV else network_premises.PREMISE_CHECKS
        assert rules.rules[code].choices()[basis] == status
        if decision != 'AS_WRITTEN':
            assert basis == decision


def reading_and_audit(**overrides):
    case, raw = iv_study()
    row = next(c for c in raw['conditions'] if c['code'] == scope.IV)
    row.pop('status')
    row['record_scope'] = facts(scope.IV, **overrides)
    original = deepcopy(raw)
    s = iv.inspect_current(case, raw)
    assert raw == original and iv.inspect(case, s) == s
    fields = iv.fields(s)
    path = next(k for k, v in fields.items() if v.get('code') == scope.IV)
    findings = [dict(field=k, verdict='MATCH', reason='checked', evidence=v.get('evidence', []),
                     question=None) for k, v in fields.items()]
    audit = dict(binding=iv.binding(case, s), scientific_approval=False, findings=findings,
                 intervention_review=action_audit(),
                 iv_premises={'version':iv.PREMISE_CHECKS.version, path:deepcopy(row['record_scope'])})
    return case, s, audit, path


def prepared(**values):
    case, s, a, path = reading_and_audit(**values)
    audit = iv.check_audit_current(case, s, a)
    r = dict(draft={}, draft_sha256=digest({}), checks=[],
             joint_entry={source_condition_choices.FLAG:source_condition_choices.IV_POINT_VERSION})
    return case, iv_natural_entry.plan(case, joint_natural_entry.base(r, case, s, audit))


def test_scope_is_bound_before_decision_and_certificate_replay():
    c, p = prepared()
    assert not p['backend_called'] and not p.get('proof')
    result = iv_natural_entry.complete(c, p, approved(p))
    assert result['proof']['certificate']['answer']['value'] == '1/2'
    assert joint_natural_entry.replay(c, {}, result)
    row = next(r for r in result['joint_entry']['reading']['conditions'] if r['code'] == scope.IV)
    row['record_scope']['actual'] = 'PART_ONLY'
    assert not joint_natural_entry.replay(c, {}, result)
    with pytest.raises(ValueError, match='RECORD_SCOPE_STATUS_CHANGED'):
        iv.inspect(c, result['joint_entry']['reading'])


def test_uncertain_scope_needs_a_real_choice_and_rejection_stops():
    c, pending = prepared(subject='NO_RESULT_LINK')
    item = next(i for i in pending['condition_review']['items'] if i['code'] == scope.IV)
    assert item['requires_choice'] and item['source_status'] == ['UNKNOWN']
    assert not pending['backend_called'] and not pending.get('proof')
    for value in ('EXPLICITLY_DECLINED', 'CONFLICT'):
        c, refusal = prepared(stance=value)
        assert refusal['joint_entry']['reason_code'] == 'IV_PREMISE_NOT_ADOPTED'
        assert not refusal.get('condition_review') and not refusal.get('proof')


def test_independent_evidence_can_block_but_not_silently_confirm_or_erase_a_veto():
    case, s, a, path = reading_and_audit()
    request = json.loads(iv.audit_request(case,s)['user_prompt'])
    assert 'supply record_scope only' not in request['reading_contract']
    assert 'derived status string' in request['reading_contract']
    source = json.loads(iv.request(case)['user_prompt'])['output_schema']
    rule = source['$defs']['RecordCondition']
    assert 'status' not in rule['required'] and rule['allOf'][0]['then']['required']==['record_scope']
    schema = request['output_schema']['properties']['iv_premises']['properties'][path]
    assert set(schema['required']) == set(facts(scope.IV))
    for override in (dict(actual='PART_ONLY'), dict(subject='ACTIONS_ONLY'),
                     dict(binary_outcome=None), dict(stance='EXPLICITLY_DECLINED')):
        raw = deepcopy(a)
        raw['iv_premises'][path].update(override)
        review = iv.check_audit_current(case, s, raw)
        assert next(f['verdict'] for f in review['findings'] if f['field']==path)=='READING_ERROR'
    for invalid in ('BINARY_OUTCOME_UNDER_ACTUAL_VALUES', facts(scope.IV,link_ref='not-cited'),
                    facts(scope.IV,binary_outcome=1)):
        raw = deepcopy(a)
        raw['iv_premises'][path] = invalid
        with pytest.raises(ValueError):
            iv.check_audit_current(case, s, raw)
    with pytest.raises(ValueError):
        iv.check_audit(case, s, {k:v for k,v in a.items() if k!='iv_premises'})
    next(f for f in a['findings'] if f['field']==path)['verdict'] = 'READING_ERROR'
    assert iv.check_audit_current(case, s, a)['findings']==a['findings']


@pytest.mark.parametrize('source', [local, policy])
def test_network_routes_share_one_rule_without_guessing_scope(source):
    case, _ = iv_study()
    body = json.loads(source.request(case)['user_prompt'])
    kind = 'ScopedCondition' if source is local else 'RecordCondition'
    wire = body['output_schema']['$defs'][kind]['properties']
    assert wire['record_scope'] == scope.schema(scope.NETWORK)
    extras = dict(covered_nodes=['r'],all_assignments=False) if source is local else {}
    cls = local.ScopedCondition if source is local else scope.RecordCondition
    raw = dict(code=scope.NETWORK,statement='Actual record',evidence=[dict(source_id='s')],
               record_scope=facts(scope.NETWORK),**extras)
    row = cls.model_validate(raw).model_dump()
    assert row['status']=='ADOPTED' and all(row[k]==v for k,v in extras.items())
    raw['record_scope']['subject']='NO_RESULT_LINK'
    assert cls.model_validate(raw).status=='UNKNOWN'
    raw['code']='randomization'
    with pytest.raises(ValueError):
        cls.model_validate(raw)


@pytest.mark.parametrize('change', ['none','local_scope','one_unit','duplicate','refusal_conflict',
                                    'unreviewed_target','design_error','unknown_coverage','other_premise',
                                    'refusal_uncited','design_only','every_unit_but_one_target'])
def test_early_stop_only_for_verified_study_wide_refusal(change):
    names = ['W', 'M', 'T', 'R']
    refs = [dict(source_id='protocol', quote='We reject the link to the recorded outcome.')]
    row = dict(code='consistency', status='NOT_ADOPTED', covered_nodes=names[::-1],
               all_assignments=None, evidence=deepcopy(refs))
    reading = dict(family=dict(value='NETWORK_LOCAL_BUNDLE'), conditions=[row],
                   network=dict(value=dict(nodes=names)))
    fields = {k:dict(field=k, verdict='MATCH', evidence=deepcopy(refs)) for k in
              ('family','study','network','targets.0','targets.1','target_scope_crosscheck',
               'design','conditions.0','coverage')}
    fields['design']['verdict']='NEEDS_CLARIFICATION'
    if change=='one_unit':
        row['covered_nodes']=['M']
    if change=='duplicate':
        row['covered_nodes']=['W','M','T','T']
    if change=='refusal_conflict':
        reading['conditions'].append(dict(row,status='ADOPTED'))
    if change=='refusal_uncited':
        fields['conditions.0']['evidence']=[]
    if change=='design_only':
        row['status']='UNKNOWN'
    if change=='every_unit_but_one_target':
        row['target_indices']=[0]
    if change=='unreviewed_target':
        fields['targets.1']['verdict']='READING_ERROR'
    if change=='design_error':
        fields['design']['verdict']='READING_ERROR'
    if change=='unknown_coverage':
        fields['coverage']['verdict']='NEEDS_CLARIFICATION'
    if change=='local_scope':
        row['local_scope']='OBSERVED_CONSISTENCY'
    if change=='other_premise':
        row['code']='fixed_network'
    audit = dict(findings=list(fields.values()))
    before = deepcopy((reading,audit))
    stopped = joint_natural_entry._network_refusal(dict(response_language='en'),reading,audit)
    assert bool(stopped) == (change in ('none','local_scope'))
    assert (reading,audit)==before
    if stopped:
        assert 'rejects' in stopped[1] and 'draw' in stopped[1]
