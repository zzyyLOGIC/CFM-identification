from copy import deepcopy
import pytest
from cfm_id import joint_natural_entry as flow,joint_query_exchange as exchange
from cfm_id import iv_sample_contract as iv,observational_sample_contract as obs,observational_effect_entry as obs_entry
from test_iv_natural_entry import fixture as iv_fixture,prepared as iv_prepare,finish as iv_finish
from test_observational_effect_entry import fixture as obs_fixture,prepared as obs_prepare


def iv_sample(kind='LATE'):
    case,s=iv_fixture(kind)
    s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],complete=None,jointly_observed=True)
    if kind=='LATE':s['conditions'].append(dict(code=iv.RELEVANCE,statement='总体参加率之差为正',status='ADOPTED',evidence=s['family']['evidence']))
    return case,s


def obs_sample():
    case,s=obs_fixture('observed');ids=s['study']['source_ids'];nodes=s['study']['nodes']
    s['information']=[dict(source_ids=ids,operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',outcome_nodes=nodes,
        description='Common treatment-vector, outcome and fixed-background records',same_study_and_context=dict(source_ids=ids,value=True),
        sample_scope=dict(source_ids=ids,treatment_nodes=nodes,jointly_observed=True,conditioning_recorded=True))]
    s['sample_arm_support']=dict(source_ids=ids,value=True,covered_nodes=s['target']['population'],covers_both_requested_arms=True)
    return case,s


def obs_finish(case,s):
    r=obs_prepare(case,s);sheet=r['condition_review']
    return obs_entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={x['code']:'ADOPTED' for x in sheet['items']}))


@pytest.mark.parametrize('kind',['LATE','ATE'])
@pytest.mark.parametrize('reverse',[False,True])
def test_iv_symbolic_existing_model_and_both_directions(kind,reverse):
    case,s=iv_sample(kind)
    if reverse:s['target']['value'].update(treated=0,reference=1)
    r=iv_finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert iv.verify(c,r['joint_entry']['reading']) and flow.replay(case,r['draft'],r)
    assert c['status']==('POINT' if kind=='LATE' else 'SYMBOLIC_BOUNDS')
    assert not c['numerical_population_compatibility_checked'] and not c['sample_used_as_population']
    packet=exchange.packet(case,r);receipt=exchange.check_packet(case['case_id'],packet)
    assert receipt['query_count']==0 and not receipt['estimator_executed']


@pytest.mark.parametrize('change',['map','target','formula','pretend_numeric'])
def test_iv_symbolic_tampering_fails(change):
    case,s=iv_sample();r=iv_finish(case,s);c=deepcopy(r['joint_entry']['native_result']['certificate'])
    if change=='map':c['model']['observation_matrix'][0][0]=1-c['model']['observation_matrix'][0][0]
    elif change=='target':c['target']['treated']=0
    elif change=='formula':c['functional']['direction']=-1
    else:c['numerical_population_compatibility_checked']=True
    c['certificate_sha256']=iv.digest({k:v for k,v in c.items() if k!='certificate_sha256'})
    with pytest.raises(ValueError):iv.verify(c,r['joint_entry']['reading'])


@pytest.mark.parametrize('status',['UNKNOWN','NOT_ADOPTED'])
def test_sample_never_supplies_population_first_stage(status):
    case,s=iv_sample();s['conditions'][-1]['status']=status
    r=iv_prepare(case,s)
    assert not r['backend_called'] and not r['independent_replay']
    assert r['joint_entry']['state']==('NEEDS_INPUT' if status=='UNKNOWN' else 'UNSUPPORTED')


@pytest.mark.parametrize('reverse',[False,True])
def test_observational_symbolic_reuses_same_target_and_core_rule(reverse):
    case,s=obs_sample()
    if reverse:s['target']['first'],s['target']['second']=s['target']['second'],s['target']['first']
    r=obs_finish(case,s);e=r['joint_entry'];c=e['native_result']['certificate']
    assert obs.verify(c,e['reading']['facts'],e['existing_plan']) and flow.replay(case,r['draft'],r)
    assert not c['numerical_support_checked'] and not c['sample_used_as_population']
    assert {k:c['target']['first'][k] for k in ('own','exposure')}=={k:s['target']['first'][k] for k in ('own','exposure')}
    assert exchange.check_packet(case['case_id'],exchange.packet(case,r))['query_count']==0


@pytest.mark.parametrize('field',['consistency','full_vector_conditional_exchangeability'])
def test_observational_missing_or_declined_assumption_not_replaced(field):
    for value in (None,False):
        case,s=obs_sample();s['assumptions'][field]['value']=value
        r=obs_prepare(case,s)
        assert not r['backend_called'] and not r['independent_replay']


@pytest.mark.parametrize('change',['unknown_support','refused_support','partial_scope','missing_treatment','marginal_samples','extra'])
def test_observational_samples_do_not_grant_extra_information(change):
    case,s=obs_sample()
    if change=='unknown_support':s['sample_arm_support']['value']=None
    elif change=='refused_support':s['sample_arm_support']['value']=False
    elif change=='partial_scope':s['sample_arm_support']['covered_nodes']=[]
    elif change=='missing_treatment':s['information'][0]['sample_scope']['treatment_nodes']=[]
    elif change=='marginal_samples':s['information'][0]['sample_scope']['jointly_observed']=False
    else:s['additional_restrictions']=[dict(source_ids=s['study']['source_ids'],text='Extra individual monotonicity')]
    r=obs_prepare(case,s);assert not r['backend_called'] and not r['independent_replay']


def test_observational_symbolic_certificate_rejects_changed_events():
    case,s=obs_sample();r=obs_finish(case,s);e=r['joint_entry'];c=deepcopy(e['native_result']['certificate'])
    c['terms'][0]['assignment_indices']=[]
    c['certificate_sha256']=obs.digest({k:v for k,v in c.items() if k!='certificate_sha256'})
    with pytest.raises(ValueError):obs.verify(c,e['reading']['facts'],e['existing_plan'])


@pytest.mark.parametrize('reverse',[False,True])
def test_sample_group_keeps_source_reviewed_population_and_equal_weights(reverse):
    case,s=obs_sample();nodes=s['study']['nodes']
    s['target'].update(population=nodes,aggregation='EQUAL_MEAN')
    s['sample_arm_support']['covered_nodes']=nodes
    if reverse:s['target']['first'],s['target']['second']=s['target']['second'],s['target']['first']
    r=obs_finish(case,s);c=r['joint_entry']['native_result']['certificate']
    assert flow.replay(case,r['draft'],r)
    assert set(c['target']['population'])==set(nodes)
    assert {abs(obs.F(x['coefficient'])) for x in c['terms']}=={obs.F(1,len(nodes))}
    assert len(c['terms'])==2*len(nodes)


@pytest.mark.parametrize('change',['unknown','refused','no_source'])
def test_sample_group_needs_pretreatment_population_provenance(change):
    case,s=obs_sample();s['target'].update(population=s['study']['nodes'],aggregation='EQUAL_MEAN')
    cohort=s['target']['population_fixed_before_treatment']
    if change=='no_source':cohort['source_ids']=[]
    else:cohort['value']=None if change=='unknown' else False
    with pytest.raises(ValueError,match='PRETREATMENT_COHORT_REQUIRED'):obs.terms(s)
