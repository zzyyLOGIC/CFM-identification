"""Condition classifications constrain acceptance. They never supply consent."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as workflow
from cfm_id_llm import (local_bundle_reading as local, network_premises as policy,
                        source_field_repair)
from demo.tests.test_information_scope_audit import source_audit
from demo.tests.test_local_bundle_entry import fixture


def evidence(text):
    return [dict(source_id='brief#L2', quote=text)]


def example(code, status, text, basis, family='NETWORK_LOCAL_BUNDLE'):
    claim = dict(code=code, status=status, evidence=evidence(text))
    reading = dict(family=dict(value=family), conditions=[claim])
    audit = dict(binding='test', scientific_approval=False, findings=[
        dict(field='conditions.0', verdict='MATCH', evidence=evidence(text), question=None)])
    receipt = {'version': policy.VERSION, 'conditions.0': basis}
    return reading, audit, receipt


@pytest.mark.parametrize('family', sorted(policy.FAMILIES))
@pytest.mark.parametrize('code,basis,text', [
    ('randomization','DRAW_ONLY','Each branch enters a separate draw.'),
    ('randomization','OWN_PROSPECTS_ONLY','A branch’s draw is unrelated to its own performance.'),
    ('consistency','ASSIGNMENT_LOG_ONLY','表格记录了各部门最终是否派了人。'),
    ('fixed_network','LINKS_OR_TIMING_ONLY','We have a list of suppliers.'),
    ('mean_sufficiency','GROUPING_ONLY','Count the participating customers in the group.'),
    ('finite_means','OUTCOME_DOMAIN_ONLY','每笔订单准时记 1，迟到记 0。'),
    ('complete_bounded_model','BOUNDS_OR_TABLE_ONLY','Returns range between 0 and 20.'),
    ('full_vector_exchangeability','ASSIGNMENT_LAW_ONLY','The historical plan shares are known.'),
])
def test_related_facts_cannot_approve_a_condition(family,code,basis,text):
    reading, audit, receipt = example(code,'ADOPTED',text,basis,family)
    saved = deepcopy(reading)
    result = policy.check(reading, audit, receipt, current=True)
    assert result['findings'][0]['verdict']=='READING_ERROR'
    assert result['findings'][0]['question'] is None
    assert saved==reading and result['scientific_approval'] is False
    # The same contextual statement is a faithful unknown, not a refusal.
    r,a,p = example(code,'UNKNOWN',text,basis,family)
    assert policy.check(r,a,p,current=True)['findings'][0]['verdict']=='MATCH'


@pytest.mark.parametrize('status,basis', [
    ('ADOPTED','OUTCOME_UNDER_ACTUAL_PLAN'), ('UNKNOWN','NOT_STATED'),
    ('UNDECIDED','UNDECIDED'), ('NOT_ADOPTED','EXPLICITLY_DECLINED'),
    ('CONTRADICTED','CONFLICT')])
def test_statuses_and_prior_objections_remain_distinct(status,basis):
    for candidate in ('ADOPTED','UNKNOWN','UNDECIDED','NOT_ADOPTED','CONTRADICTED'):
        reading,audit,receipt=example('consistency',candidate,'Study protocol.',basis)
        finding=policy.check(reading,audit,receipt,current=True)['findings'][0]
        assert (finding['verdict']=='MATCH') == (candidate==status)
        finding.update(verdict='READING_ERROR',reason='Wrong time period.')
        policy.check(reading,audit,receipt,current=True)
        assert finding['reason']=='Wrong time period.'


def test_same_condition_different_scopes_cannot_share_a_receipt():
    r,a,p=example('consistency','ADOPTED','These observations follow the actual plan.',
                  'OUTCOME_UNDER_ACTUAL_PLAN')
    r['conditions'][0]['covered_nodes']=['East']
    r['conditions'].append(dict(code='consistency',status='NOT_ADOPTED',covered_nodes=['West'],
                                evidence=evidence('West used another plan.')))
    a['findings'].append(dict(field='conditions.1',verdict='MATCH',question=None,
                              evidence=r['conditions'][1]['evidence']))
    with pytest.raises(ValueError,match='COVERAGE'):
        policy.check(r,a,p,current=True)
    p['conditions.1']='EXPLICITLY_DECLINED'
    assert all(f['verdict']=='MATCH' for f in policy.check(r,a,p,current=True)['findings'])
    p['conditions.1']=p['conditions.0']
    assert [f['verdict'] for f in policy.check(r,a,p,current=True)['findings']]==['MATCH','READING_ERROR']


def test_citation_repair_cannot_erase_an_existing_objection():
    r,a,p=example('fixed_network','UNKNOWN','The list is dated.','LINKS_OR_TIMING_ONLY')
    a['findings'][0]['evidence']=[]
    a['findings'].append(dict(field='information',verdict='READING_ERROR',
                              reason='Not the same group.',question=None,evidence=evidence('Other group.')))
    with pytest.raises(policy.MissingCitation) as caught:
        policy.check(r,a,p,current=True)
    new=deepcopy(a)
    new['findings'][0]['evidence']=evidence('The list is dated.')
    new['findings'][1]['verdict']='MATCH'
    checked=caught.value.retain_objections(new)
    assert checked['findings'][1]==a['findings'][1]
    assert new['findings'][1]['verdict']=='MATCH'
    with pytest.raises(ValueError,match='STALE'):
        caught.value.retain_objections(dict(new,binding='different'))


def test_web_requests_and_repairs_share_one_contract(tmp_path):
    case,_,_,wire=fixture(tmp_path)
    reading=local.inspect(case,wire)
    schema=json.loads(local.request(case)['user_prompt'])['output_schema']
    rule=policy.RULES['randomization'].meaning
    meaning=schema['properties']['conditions']['description']
    assert rule in meaning
    ask=json.loads(local.audit_request(case,reading)['user_prompt'])
    assert rule in ask['reading_contract'] and policy.KEY in ask['output_schema']['required']
    citation_rule=ask['output_schema']['properties'][policy.KEY]['description']
    assert 'MATCH except NOT_STATED' in citation_rule and 'same finding' in citation_rule
    field=next('conditions.'+str(i) for i,c in enumerate(reading['conditions']) if c['code']=='randomization')
    plan=source_field_repair.request(case,local,wire,[dict(field=field,verdict='READING_ERROR')])
    assert json.loads(plan['request']['user_prompt'])['condition_meanings']==meaning
    audit=source_audit(case,reading)
    assert local.check_audit_current(case,reading,audit)[policy.KEY]==audit[policy.KEY]
    for invalid in ('OUTCOME_UNDER_ACTUAL_PLAN', None, ['DRAW_ONLY']):
        bad=deepcopy(audit)
        bad[policy.KEY][field]=invalid
        with pytest.raises(ValueError,match='BASIS_INVALID'):
            local.check_audit_current(case,reading,bad)
    del audit[policy.KEY]
    with pytest.raises(ValueError,match='NETWORK_PREMISE_AUDIT_REQUIRED'):
        local.check_audit_current(case,reading,audit)
    assert policy.KEY not in local.check_audit(case,reading,audit)


@pytest.mark.parametrize('verdict', ['MATCH','READING_ERROR','NEEDS_CLARIFICATION'])
@pytest.mark.parametrize('code',['consistency','fixed_network'])
def test_clear_refusal_is_visible_even_if_data_form_is_unsupported(verdict,code):
    reading,audit,_=example(code,'NOT_ADOPTED','We decline this premise.',
                            'EXPLICITLY_DECLINED','NETWORK_FINITE_POLICY')
    for name in ['family','study','network','target','target_scope_crosscheck','information','coverage']:
        audit['findings'].append(dict(field=name,verdict=verdict if name=='information' else 'MATCH'))
    row,message=workflow._network_refusal(dict(response_language='en'),reading,audit)
    assert row['code']==code and 'explicitly rejects' in message
    assert ('unresolved' in message)==(verdict!='MATCH')
    audit['findings'][-1]['verdict']='NEEDS_CLARIFICATION'
    assert workflow._network_refusal({},reading,audit) is None
    audit['findings'][-1]['verdict']='MATCH'
    reading['conditions'][0]['covered_nodes']=['North']
    assert workflow._network_refusal({},reading,audit) is None
