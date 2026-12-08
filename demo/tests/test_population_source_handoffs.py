"""Adapter invariants; real natural-language acceptance is recorded separately."""
from copy import deepcopy
from fractions import Fraction as F
import pytest
from demo.tests import test_network_existing_entry as policy
from demo.tests import test_joint_natural_entry as graph
from cfm_id import joint_natural_entry as flow
from cfm_id.point_outcome_domain import validate as domain
from cfm_id.population_ate_numeric import table,substitute
from cfm_id_llm import network_source_route as route


def policy_source():
    case,s=policy.fixture(True);ev=s['family']['evidence'];claim=lambda v:dict(value=v,evidence=ev)
    law=deepcopy(s['information']['value']['assignment_masses'])
    s['information']['value']['assignment_masses']=[]
    s['averaging']=claim(dict(variable='区域',strata=[dict(label=k,probability=p,assignment_masses=deepcopy(law))
        for k,p in [('北','1/4'),('南','3/4')]],population_complete=True,pretreatment=True,shared_distribution=True))
    s['outcome_bounds']=claim(dict(ranges=[dict(node=None,lower='0',upper='1',unit=None,period='下周',range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]))
    s['exact_means']=claim([dict(node=n,assignment=dict(A=1,B=1),context=c,value=v)
        for c,values in [('北',['1/5','2/5']),('南',['3/5','4/5'])] for n,v in zip(['A','B'],values)])
    return case,s


def test_context_average_uses_population_weights_and_replays():
    case,s=policy_source();r=policy.finish(case,s)
    assert r['joint_entry']['native_result']['population_evaluation']['result']=='3/5'
    assert flow.replay(case,r['draft'],r)
    r['joint_entry']['native_result']['population_evaluation']['result']='1/2'
    assert not flow.replay(case,r['draft'],r)


@pytest.mark.parametrize('weights,expected',[(['1/2','1/2'],'1/2'),(['3/4','1/4'],'2/5')])
def test_changed_population_weights_change_result(weights,expected):
    case,s=policy_source()
    for r,p in zip(s['averaging']['value']['strata'],weights):r['probability']=p
    assert policy.finish(case,s)['joint_entry']['native_result']['population_evaluation']['result']==expected


@pytest.mark.parametrize('problem',['duplicate','unnormalized','posttreatment','out_of_range','extra'])
def test_population_constraints_not_dropped(problem):
    case,s=policy_source()
    if problem=='duplicate':s['exact_means']['value'].append(deepcopy(s['exact_means']['value'][0]))
    if problem=='unnormalized':s['averaging']['value']['strata'][0]['probability']='1/2'
    if problem=='posttreatment':s['averaging']['value']['pretreatment']=False
    if problem=='out_of_range':s['exact_means']['value'][0]['value']='6/5'
    if problem=='extra':
        s['remaining']=[dict(code='effect_order',statement='所有对象的结果都不降低',status='ADOPTED',evidence=s['family']['evidence'])]
        assert policy.prepared(case,s)['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    else:
        with pytest.raises(ValueError):policy.finish(case,s)


def test_missing_mean_does_not_get_imputed():
    case,s=policy_source();s['exact_means']['value'].pop()
    r=policy.finish(case,s)
    assert r['joint_entry']['state']=='POINT'
    assert r['joint_entry']['native_result']['population_evaluation']['state']=='FORMULA_ONLY'


@pytest.mark.parametrize('kind,lower,upper,value',[
    ('binary','1/5','1','1/2'),
    ('count',None,None,'-1/5'),
    ('count','1/5','9/5','1/2'),
])
def test_population_mean_respects_discrete_outcome_support(kind,lower,upper,value):
    from cfm_id.point_outcome_domain import check_mean
    _,s=policy_source();s['study']['value']['outcome_kind']=kind
    s['outcome_bounds']['value']['ranges'][0].update(lower=lower,upper=upper)
    with pytest.raises(ValueError,match='OUTSIDE_DECLARED_OUTCOME_DOMAIN'):check_mean(value,'A',s)


def test_redundant_randomized_population_law_is_checked_against_native_design():
    case,s=policy.fixture()
    s['information']['value']['assignment_masses']=[dict(assignment=dict(A=a,B=b),probability='1/4')
        for a,b in [(0,0),(0,1),(1,0),(1,1)]]
    assert policy.finish(case,s)['joint_entry']['state']=='POINT'
    s['information']['value']['assignment_masses'][0]['probability']='1/5'
    with pytest.raises(ValueError,match='DIFFERS_FROM_DECLARED_DESIGN'):policy.finish(case,s)


def test_exact_means_cannot_contradict_adopted_signature_sufficiency():
    from cfm_id.network_policy_population import validate
    _,s=policy.fixture();ev=s['family']['evidence'];claim=lambda v:dict(value=v,evidence=ev)
    s['network']['value']['nodes'].append('C')
    s['network']['value']['edges'].append(['B','C'])
    s['information']['value']['outcome_nodes']=['A']
    s['information']['value']['assignment_cells']=[dict(A=0,B=0,C=c) for c in (0,1)]
    s['conditions'].append(dict(code='mean_sufficiency',status='ADOPTED',statement='同状态同均值',evidence=ev))
    s['mean_sufficiency_scope']=claim(dict(covered_nodes=['A'],scope='ALL_BINARY_ASSIGNMENTS',assignments=[]))
    s['exposure']=claim(dict(grouping='exact_treated_neighbor_count',core_collaborators=None))
    s['exact_means']=claim([dict(node='A',assignment=dict(A=0,B=0,C=c),context=None,value='1/5') for c in (0,1)])
    validate(s)
    s['exact_means']['value'][1]['value']='2/5'
    with pytest.raises(ValueError,match='CONTRADICT_ADOPTED_SUFFICIENCY'):validate(s)


def test_empty_binary_domain_rejected_sample_extrema_not_used():
    _,s=policy_source();row=s['outcome_bounds']['value']['ranges'][0]
    row.update(lower='1/4',upper='3/4')
    with pytest.raises(ValueError,match='BINARY_OUTCOME_DOMAIN_EMPTY'):domain(s)
    row['range_basis']='SAMPLE_EXTREMA';assert domain(s)=={}


def test_finite_event_means_can_follow_from_scoped_bounded_outcomes(tmp_path):
    from demo.tests import test_local_bundle_entry as local
    case,draft,net,s=local.fixture(tmp_path)
    c=next(x for x in s['conditions'] if x['code']=='finite_means')
    c['all_assignments']=None
    s['outcome_bounds']=dict(value=dict(ranges=[dict(node=None,lower='0',upper='100',unit=None,period='本周',
        range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]),evidence=deepcopy(s['study']['evidence']))
    p=local.planned(case,draft,s,net)
    assert len(p['joint_entry']['derived_conditions'])==2
    result=local.entry.complete(case,p,local.approved(p))
    assert flow.replay(case,draft,result)
    s['outcome_bounds']['value']['ranges'][0]['range_basis']='SAMPLE_EXTREMA'
    assert local.planned(case,draft,s,net)['joint_entry']['state']=='NEEDS_INPUT'
    s['outcome_bounds']['value']['ranges'][0]['range_basis']='DECLARED_SUPPORT'
    c['status']='NOT_ADOPTED'
    assert local.planned(case,draft,s,net)['joint_entry']['state']=='UNSUPPORTED'


@pytest.mark.parametrize('randomization',['RANDOMIZED','UNKNOWN'])
def test_single_and_multiple_local_questions_keep_same_reader(randomization):
    for multiple in (False,True):
        s=dict(target=dict(value='LOCAL_CONTRAST'),assignment=dict(value=randomization),single_question=dict(value=not multiple))
        assert route.select(s)=='NETWORK_LOCAL_BUNDLE'


def numeric_source():
    return dict(information=dict(value=dict(kind='POPULATION_JOINT',matches_target=True)),
        population_table=dict(value=dict(complete=True,cells=[dict(treatment=t,outcome=y,probability=p)
            for t,y,p in [(0,0,'2/5'),(0,1,'1/10'),(1,0,'1/5'),(1,1,'3/10')]])),
        outcome_domain=dict(value=dict(kind='binary',lower=0,upper=1,values=None)),
        design=dict(value=dict(kind='OBSERVATIONAL',probability=None)),target=dict(value=dict(direction='1-0')))


def test_native_manski_substitution_in_both_directions():
    from types import SimpleNamespace
    from pfn_pipeline._internal.identification.schemas import ManskiBinaryATEBoundsProgram
    result=SimpleNamespace(verification_status='VERIFIED',identified_functional=None,bound_program=ManskiBinaryATEBoundsProgram(treatment='T',outcome='Y'))
    s=numeric_source();assert substitute(result,s)==['-3/10','7/10']
    s['target']['value']['direction']='0-1';assert substitute(result,s)==['-7/10','3/10']


@pytest.mark.parametrize('error',['sample','missing','duplicate','unnormalized','design_conflict'])
def test_numeric_table_never_upgraded_or_normalized(error):
    s=numeric_source();cells=s['population_table']['value']['cells']
    if error=='sample':s['information']['value']['kind']='SAMPLE'
    if error=='missing':cells.pop()
    if error=='duplicate':cells.append(deepcopy(cells[0]))
    if error=='unnormalized':cells[0]['probability']='1/2'
    if error=='design_conflict':s['design']['value'].update(kind='RANDOMIZED',probability='1/4')
    with pytest.raises(ValueError):table(s)


def test_singleton_variable_graph_keeps_native_general_id_conditions():
    case,s=graph.fixture('DAG_JOINT');s['dag_target']['value'].update(treatments=['A'],joint=False,intervention_values={'A':'1'})
    s['conditions'].append(dict(code='no_between_unit_interference',status='UNKNOWN',statement='',evidence=[]))
    r=graph.finish(case,s)
    assert r['joint_entry']['operation']=='DAG_JOINT_ID' and r['joint_entry']['state']=='POINT'
    assert flow.replay(case,r['draft'],r)
    s['remaining']=[dict(code='extra',statement='额外潜在结果等式',status='ADOPTED',evidence=s['graph']['evidence'])]
    assert graph.prepared(case,s)['joint_entry']['state']=='UNSUPPORTED'
