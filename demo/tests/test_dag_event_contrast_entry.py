from copy import deepcopy
import pytest
from cfm_id import joint_natural_entry as flow,dag_event_contrast_entry as contrast,joint_query_exchange as exchange
from test_joint_natural_entry import fixture,prepared,finish


def contrast_fixture(sample=False,multiple=False):
    case,s=fixture('DAG_JOINT');t=s['dag_target']['value'];g=s['graph']['value']
    nodes=['X','M','Y'] if not multiple else ['X','B','M','Y']
    g.update(nodes=nodes,directed=[['X','M'],['M','Y']]+([['B','M']] if multiple else []),bidirected=[['X','Y']],
        variable_definitions={n:dict(description=n,values=['0','1']) for n in nodes})
    treatments=['X','B'] if multiple else ['X']
    first=dict(X='1',**(dict(B='0') if multiple else {}));second=dict(X='0',**(dict(B='1') if multiple else {}))
    t.update(query_kind='CONTRAST',treatments=treatments,outcome=['Y'],joint=multiple,
        intervention_values=first,reference_intervention_values=second,outcome_event={'Y':'1'})
    s['dag_information']['value'].update(variables=nodes,kind='FINITE_SAMPLE' if sample else 'FULL_JOINT_POPULATION_LAW')
    if sample:s['dag_information']['value'].update(jointly_observed=True,sample_size=80)
    return case,s


@pytest.mark.parametrize('sample',[False,True])
@pytest.mark.parametrize('multiple',[False,True])
def test_source_contrast_preserves_both_settings_event_and_native_frontdoor(sample,multiple):
    case,s=contrast_fixture(sample,multiple);r=finish(case,s);e=r['joint_entry'];c=e['native_result']['certificate']
    assert e['operation']==contrast.OPERATION and e['state']=='POINT'
    assert flow.replay(case,r['draft'],r) and contrast.replay(c,e['reading'])
    assert c['target']['first']==s['dag_target']['value']['intervention_values']
    assert c['target']['second']==s['dag_target']['value']['reference_intervention_values']
    assert c['target']['event']=={'Y':'1'}
    assert c['distribution_certificate']['graph']['bidirected']==[('X','Y')]
    assert c['functional']['operands'][0]['functional']==c['distribution_certificate']['functional']
    packet=exchange.packet(case,r);receipt=exchange.check_packet(case['case_id'],packet)
    assert receipt['query_count']==1 and receipt['estimator_executed'] is False
    assert packet['estimate_handoff']['target']['second']==c['target']['second']
    assert not sample or packet['estimate_handoff']['queries'][0]['numeric_value_available'] is False


@pytest.mark.parametrize('field',['reference_intervention_values','outcome_event'])
def test_missing_contrast_coordinates_are_not_invented(field):
    case,s=contrast_fixture();s['dag_target']['value'][field]=None
    r=prepared(case,s)
    assert r['joint_entry']['reason_code']=='DAG_CONTRAST_COORDINATES_REQUIRED'
    assert r['clarification_questions'] and not r['backend_called']


def test_domain_mismatch_and_extra_scientific_constraint_remain_blocked():
    case,s=contrast_fixture();s['dag_target']['value']['outcome_event']={'Y':'yes'}
    assert prepared(case,s)['joint_entry']['reason_code']=='DAG_CONTRAST_VALUE_OUTSIDE_DECLARED_DOMAIN'
    case,s=contrast_fixture();s['remaining']=[dict(code='positive_response',statement='每个人都不受损害',status='ADOPTED',evidence=s['family']['evidence'])]
    assert prepared(case,s)['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'


def test_unidentified_endpoint_does_not_prove_unidentified_contrast():
    case,s=contrast_fixture();g=s['graph']['value'];g['directed']=[['X','Y']]
    out=finish(case,s)
    assert out['joint_entry']['state']=='UNSUPPORTED'
    assert out['joint_entry']['reason_code']=='DAG_CONTRAST_ENDPOINT_FORMULA_NOT_AVAILABLE'
    assert not out['joint_entry']['native_result']['nonidentification_proved']
    assert not out['independent_replay'] and 'proof' not in out


@pytest.mark.parametrize('change',['event','direction','functional','population'])
def test_browser_replay_rejects_contrast_and_source_mutations(change):
    case,s=contrast_fixture(True);r=finish(case,s);bad=deepcopy(r);c=bad['joint_entry']['native_result']['certificate']
    if change=='event':c['target']['event']['Y']='0'
    elif change=='direction':c['target']['first'],c['target']['second']=c['target']['second'],c['target']['first']
    elif change=='functional':c['functional']['operands'][1]['functional']={'operation':'OBSERVED_JOINT'}
    else:case=deepcopy(case);case['business_question']+=' 改成另一人群'
    assert not flow.replay(case,bad['draft'],bad)


def test_pending_and_refused_scientific_choices_never_run_native_formula():
    case,s=contrast_fixture();r=prepared(case,s);sheet=r['condition_review']
    for decision in ('UNSURE','DECLINED'):
        choices={x['code']:'ADOPTED' for x in sheet['items']};choices['strict_positivity']=decision
        out=flow.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions=choices))
        assert not out['backend_called'] and not out['independent_replay']


def test_pending_scientific_scope_covers_both_settings_and_same_event():
    from cfm_id.condition_decisions import study_scope
    _,s=contrast_fixture(multiple=True)
    scope=study_scope(s);t=s['dag_target']['value']
    assert scope['intervention_values']==t['intervention_values']
    assert scope['reference_intervention_values']==t['reference_intervention_values']
    assert scope['outcome_event']==t['outcome_event']
    _,old=fixture('DAG_JOINT')
    assert 'reference_intervention_values' not in study_scope(old)
