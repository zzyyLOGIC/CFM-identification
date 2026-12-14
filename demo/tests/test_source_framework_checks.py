"""Cross-route checks. None of these fixtures are inputs to the business demo."""
from copy import deepcopy
import json
import pytest

from cfm_id import (direct_verification, iv_natural_entry as iv, joint_natural_entry as flow,
                    local_bundle_entry as local, local_observation_contract as facts,
                    network_requirement_checks as checks)
from cfm_id_llm import (local_bundle_reading as reader, network_existing_reading as policy,
                        network_file_binding as files, network_premises, source_role_repair as roles)
from cfm_id_llm.compact_study import digest
from demo.tests.test_information_scope_audit import source_audit
from demo.tests.test_iv_natural_entry import fixture as iv_fixture, prepared as iv_prepared
from demo.tests.test_local_bundle_entry import fixture, approved
from demo.tests.test_network_existing_entry import fixture as policy_fixture
from demo.tests.test_source_role_repair import _findings


def test_upload_note_is_bound_separately_without_promoting_other_claims(tmp_path):
    case,_,table,_=fixture(tmp_path)
    case['sources']=[row for row in case['sources'] if row['source_id']!='uploaded_network']
    case['sources'].extend(table.sources())
    wire, binding=files.prepare_claim_request(reader.request(case),table)
    assert json.loads(wire['user_prompt'])['source_catalog']['network_description']==table.description
    manifest=table.manifest()
    assert direct_verification.bound_network(case,manifest).token==table.token
    row=dict(code='fixed_network',status='NOT_ADOPTED',covered_nodes='ALL_FILE_NODES',
             evidence=[dict(source_id='uploaded_network#L1')])
    answer=dict(network=dict(value=dict(nodes={'from_network':table.token},
                edges={'from_network_of':'nodes'}), evidence=deepcopy(row['evidence'])),conditions=[row])
    expanded=files.expand_claim_answer(answer,binding)['conditions'][0]
    assert expanded['status']=='NOT_ADOPTED' and expanded['covered_nodes']==list(table.nodes)
    assert expanded['evidence'][1]['source_id']=='network_description#L1'
    assert row['covered_nodes']=='ALL_FILE_NODES'
    row['code']='randomization'
    with pytest.raises(ValueError,match='REPEATED_FIELD_SOURCE_REQUIRED'):
        files.expand_claim_answer(answer,binding)
    case['sources'][-1]['text']='Changed after binding.'
    with pytest.raises(ValueError,match='NETWORK_DESCRIPTION_BINDING_MISMATCH'):
        direct_verification.bound_network(case,manifest)


def test_stop_uses_audited_active_weights_and_quota(tmp_path):
    case,_,_,s=fixture(tmp_path)
    s['design']['value']=dict(kind='complete_randomization_binary_v1',m=1)
    t=s['targets'][0]['value']
    def check():
        return checks.impossible_local_event(case,s,source_audit(case,s),t,0)
    assert check()['probability']=='0'
    s['design']['value']['m']=2
    assert check() is None
    s['design']['value']['m']=1
    audit=source_audit(case,s)
    next(f for f in audit['findings'] if f['field']=='design')['verdict']='READING_ERROR'
    assert checks.impossible_local_event(case,s,audit,t,0) is None
    t['remaining_assignment']='UNKNOWN'
    assert check() is None


@pytest.mark.parametrize('kind,code,stop',[
    ('ATE','instrument_independence',True), ('LATE','exclusion_restriction',True),
    ('ATE','monotonicity_direction',False), ('LATE','monotonicity_direction',True)])
def test_iv_objection_follows_target_without_overriding_a_dispute(kind,code,stop):
    case,s=iv_fixture(kind)
    row=next(c for c in s['conditions'] if c['code']==code)
    row['status']='CONTRADICTED'
    e=iv_prepared(case,s)['joint_entry']
    a=e['audit'];reading=e['reading']
    next(f for f in a['findings'] if f['field']=='coverage')['verdict']='READING_ERROR'
    assert bool(iv.audited_exclusion(case,reading,a)) is stop
    next(f for f in a['findings'] if f['field']=='target')['verdict']='READING_ERROR'
    assert iv.audited_exclusion(case,reading,a) is None


def test_exact_means_must_cover_target_and_design():
    case,s=policy_fixture()
    nodes=['A','B']
    def proof():return facts.exact_policy_mean_basis(s,set(nodes))
    cells=[dict(A=a,B=b) for a in (0,1) for b in (0,1)]
    info=s['information']['value']
    info['assignment_cells']=cells
    s['exact_means']=dict(evidence=s['information']['evidence'],value=[
        dict(node=n,assignment=z,context=None,value='2/3') for n in nodes for z in cells])
    assert proof()['cells']==4
    info['availability']='FINITE_SAMPLE'
    assert proof() is None
    info['availability']='SYMBOLIC_POPULATION_OPERATOR'
    s['exact_means']['value'].pop()
    assert proof() is None
    s['exact_means']['value'].append(deepcopy(s['exact_means']['value'][0]))
    assert proof() is None


def test_misplaced_premise_moves_only_to_an_empty_registered_slot():
    case,s=policy_fixture()
    statement='Earlier allocations have no effect on this period.'
    case['sources'].append(dict(source_id='brief',kind='OTHER',text=statement))
    row=dict(code='timing',statement=statement,status='ADOPTED',evidence=[dict(source_id='brief#L1')])
    s['remaining']=[row]
    src=policy.inspect(case,s)
    a=_findings(policy,case,src,['remaining.0','coverage'])
    plan=roles.prepare(case,policy,s,src,a)
    def submit(code):
        return roles.apply(plan,dict(binding=plan['binding'],updates={
            'remaining.0':dict(role='NAMED_CONDITION',code=code)}))
    with pytest.raises(ValueError,match='INVALID_NAMED'):
        submit('consistency')
    moved,change=submit('single_period_response')
    assert moved['conditions'][-1]==dict(row,code='single_period_response')
    assert not moved['remaining'] and s['remaining']==[row]
    after=policy.inspect(case,moved)
    assert digest(after)==change['expected']
    review=_findings(policy,case,after,[])
    with pytest.raises(ValueError,match='PERIOD_SCOPE_AUDIT_REQUIRED'):
        policy.check_audit(case,after,review)
    location=change['paths']['remaining.0']
    with pytest.raises(ValueError,match='DISPUTED'):
        roles.check(after,review,change,{location:'DESCRIPTION_ONLY'})
    assert roles.check(after,review,change,{location:'SCIENTIFIC_RESTRICTION'})


def test_period_label_alone_cannot_prove_no_carryover():
    from demo.tests.test_network_premises import example
    s,a,v=example('single_period_response','ADOPTED','Monthly report','PERIOD_LABEL_ONLY')
    result=network_premises.check(s,a,v,current=True)
    assert result['findings'][0]['verdict']=='READING_ERROR'


def test_exact_conditional_event_risks_need_a_separate_review_and_design(tmp_path):
    case,draft,table,wire=fixture(tmp_path)
    wire['study']['value']['outcome_kind']='binary'
    wire['information'][0]['value']['operator']='BINARY_RISK_BY_ASSIGNMENT'
    s=reader.inspect(case,wire)
    a=source_audit(case,s)
    assert any(f['verdict']=='READING_ERROR' for f in reader.check_audit_current(case,s,a)['findings'])
    a['information_scopes'][0]['statistic']='BINARY_RISK_ALL_ASSIGNMENTS'
    audit=reader.check_audit_current(case,s,a)
    assert all(f['verdict']=='MATCH' for f in audit['findings'])
    base=dict(draft=draft,draft_sha256=digest(draft),input_sha256=digest(case),network_manifest=table.manifest())
    plan=local.plan(case,flow.base(base,case,s,audit))
    result=local.complete(case,plan,approved(plan))
    assert flow.replay(case,draft,result)
    assert all(not p['information_basis']['joint_outcome_vector'] for p in result['joint_entry']['parts'])
    risk=s['information'][0]
    target=s['targets'][0]['value']
    assert facts.assignment_risk_basis(s,risk,target)['operator']=='NODE_FULL_LAW'
    for value in (None,False):
        risk['value']['same_scope']=value
        assert facts.assignment_risk_basis(s,risk,target) is None
    risk['value']['same_scope']=True
    s['design']['value']=None
    assert facts.assignment_risk_basis(s,risk,target) is None


def test_ask_for_source_scope_only_when_no_other_source_covers_this_outcome():
    t=dict(weights={'a':'1','b':'0'},outcome={'outcome':'repair time'})
    parts=[dict(state='READY',target=t)]
    row=dict(value=dict(operator='NODE_FULL_LAW',outcome_nodes=['a'],same_scope=None,
                        availability='SYMBOLIC_POPULATION_OPERATOR',target_indices=[0]))
    s=dict(information=[row])
    def fields():return set(local._source_scope_gaps(s,parts))
    assert fields()=={'information.0.same_scope'}
    other=deepcopy(row)
    other['value']['same_scope']=True
    s['information'].append(other)
    assert not fields()
    other['value']['target_indices']=[1]
    assert fields()=={'information.0.same_scope'}
    row['value'].update(same_scope=True,target_indices=None)
    assert fields()=={'information.0.target_indices'}
    row['value']['same_scope']=False
    assert not fields()
    row['value']['same_scope']=None
    parts[0]['state']='UNSUPPORTED'
    assert not fields()


def dag_table(masses=('1/8','0.25','1/2','0.125'),single=True):
    from demo.tests.test_joint_natural_entry import fixture as graph_fixture
    from demo.tests.joint_fixtures import aligned_scope
    from cfm_id_llm import joint_reading as graph
    case,s=graph_fixture('DAG_JOINT')
    text='工作表 CSV（第一列为原文件行号）\n1,Y,probability,X\n'
    text+=''.join(f'{i+2},{i//2},{m},{i%2}\n' for i,m in enumerate(masses))
    case['sources'].append(dict(source_id='tab',kind='OTHER',text=text,label='example.csv'))
    ev=[dict(source_id='s',quote=case['sources'][0]['text'])]
    ev.extend(dict(source_id=k,quote=v) for k,v in graph.sources(case).items()
              if k.startswith('tab#L') and k!='tab#L1')
    s['dag_information'].update(value=dict(kind='FULL_JOINT_POPULATION_LAW',variables=['X','Y'],
                                           matches_target=True),evidence=ev)
    s['dag_target']['value'].update(treatments=['X'],joint=False,intervention_values={'X':'1'})
    s['graph']['value'].update(nodes=['X','Y'],directed=[['X','Y']],
        variable_definitions={x:dict(description=x,values=['0','1']) for x in ['X','Y']})
    if single:
        s['conditions'].append(dict(code='no_between_unit_interference',status='ADOPTED',
            statement='Different units do not affect each other.',evidence=s['family']['evidence']))
    next(c for c in s['conditions'] if c['code']=='strict_positivity').update(
        status='UNKNOWN',statement='No separate declaration.',evidence=[])
    s=graph.inspect(case,s)
    a=dict(binding=graph.binding(case,s),scientific_approval=False,**aligned_scope(s),
           findings=[dict(field=k,verdict='MATCH',reason='test',question=None,
                          evidence=v.get('evidence',[])) for k,v in graph.fields(s).items()])
    report=flow.current_protocol(dict(draft={},draft_sha256=digest({}),checks=[]))
    return case,flow.base(report,case,s,graph.check_audit(case,s,a))


@pytest.mark.parametrize('single',[True,False])
def test_population_table_checks_are_bound_on_both_graph_routes(single):
    case,r=dag_table(single=single)
    out=flow.plan(case,r)
    e=out['joint_entry']
    assert e['derived_conditions'][0]['cells']==4
    assert not out['backend_called'] and e['state']=='REVIEW_REQUIRED'
    assert e['reading']['conditions'][3]['status']=='UNKNOWN'
    sheet=out['condition_review']
    assert not any(item.get('requires_choice') for item in sheet['items'])
    confirmed=flow.complete(case,out,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:'ADOPTED' for x in sheet['items']}))
    assert confirmed['independent_replay'] and flow.replay(case,confirmed['draft'],confirmed)
    confirmed['joint_entry']['derived_conditions'][0]['cells']=5
    assert not flow.replay(case,confirmed['draft'],confirmed)


@pytest.mark.parametrize('masses,reason',[(['0','.1','.2','.7'],'ZERO'),
                                      (['.1','.2','.3','.3'],'INVALID'),(['.5','.2','.3'],'INVALID')])
def test_joint_table_cannot_justify_positivity_with_empty_or_unbalanced_cells(masses,reason):
    case,r=dag_table(masses)
    out=flow.plan(case,r)
    assert out['joint_entry']['reason_code']=='DAG_JOINT_TABLE_'+reason
    assert not out['backend_called'] and 'condition_review' not in out


def test_graph_table_requires_explicit_population_and_independent_citation():
    from cfm_id import dag_source_checks as checks
    from cfm_id_llm.joint_reading import binding
    case,r=dag_table()
    a=r['joint_entry']['audit']
    s=r['joint_entry']['reading']
    assert checks.check(case,s,a)
    f=next(f for f in a['findings'] if f['field']=='dag_information')
    evidence=f['evidence']
    f['evidence']=evidence[:-1]
    assert not checks.check(case,s,a)
    f['evidence']=evidence
    for update in [dict(kind='FINITE_SAMPLE'),dict(matches_target=False),dict(matches_target=None)]:
        candidate=deepcopy(s)
        candidate['dag_information']['value'].update(update)
        assert not checks.check(case,candidate,dict(a,binding=binding(case,candidate)))
    assert not checks.unresolved_settings(s)
    s['requested_probability']=dict(value=dict(intervention={'X':'enabled'}))
    assert checks.unresolved_settings(s)==['X']
    s['requested_probability']['value']['intervention']['X']='1'
    assert not checks.unresolved_settings(s)
