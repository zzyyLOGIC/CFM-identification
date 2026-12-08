"""Shared source roles and choices, with independent native scope guards."""
from copy import deepcopy
import json
import pytest
from cfm_id import condition_decisions as choices, local_bundle_entry as local
from cfm_id import joint_natural_entry as flow, network_existing_entry as policy
from cfm_id.network_reading import network_case, object_network_case
from cfm_id_llm import network_source_route as route, source_field_repair as repair
from cfm_id_llm import network_existing_reading as policy_reader, local_bundle_reading as local_reader
from demo.tests.test_local_bundle_entry import fixture, planned, approved, scoped_local_conditions
from demo.tests.test_network_existing_entry import fixture as policy_fixture, prepared as policy_plan


def modern(case,draft,reading):
    r=planned(case,draft,reading)
    e=r['joint_entry']
    e.update(condition_scope_version=local.CONDITION_SCOPE_VERSION,
             condition_confirmation_version=choices.VERSION)
    return local.plan(case,flow.base(r,case,e['reading'],e['audit']))


def test_scoped_proposals_confirm_once_without_changing_sources_or_formulas(tmp_path):
    c,d,t,s=fixture(tmp_path)
    old=planned(c,d,s)
    expected=local.complete(c,old,approved(old))
    scoped_local_conditions(s)
    for row in s['conditions']:
        if row['code'] in ('randomization','consistency','finite_means'):
            row['status']='UNDECIDED'
    r=modern(c,d,s)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED' and not r['clarification_questions']
    assert not r['backend_called']
    item=next(x for x in r['condition_review']['items'] if x['code']=='finite_means')
    assert [x['target_indices'] for x in item['required_scopes']]==[[0],[1]]
    assert {x['assignment_scope'] for x in item['required_scopes']}=={'TARGET_EVENT_MEANS'}
    before=deepcopy(r['joint_entry']['reading'])
    done=local.complete(c,r,approved(r))
    assert done['independent_replay'] and flow.replay(c,d,done)
    assert done['joint_entry']['reading']==before
    for a,b in zip(expected['joint_entry']['parts'],done['joint_entry']['parts']):
        assert a['target']==b['target']
        assert a['summary']['identified_functional']==b['summary']['identified_functional']


@pytest.mark.parametrize('bad',['narrow_nodes','different_target','randomization_local','declined','conflict'])
def test_scoped_choice_never_extends_a_source_scope(tmp_path,bad):
    c,d,t,s=fixture(tmp_path);scoped_local_conditions(s)
    row=next(x for x in s['conditions'] if x['code']=='finite_means')
    row['status']='UNDECIDED'
    if bad=='narrow_nodes':row['covered_nodes']=row['covered_nodes'][:1]
    elif bad=='different_target':row['target_indices']=[1]
    elif bad=='randomization_local':
        row=next(x for x in s['conditions'] if x['code']=='randomization')
        row.update(status='UNDECIDED',all_assignments=False)
    elif bad=='declined':row['status']='NOT_ADOPTED'
    else:row['status']='CONTRADICTED'
    r=modern(c,d,s)
    assert not r['backend_called']
    assert r['joint_entry']['parts'][0]['state']!='READY'


@pytest.mark.parametrize('decision,state',[('UNSURE','REVIEW_REQUIRED'),('DECLINED','UNSUPPORTED')])
def test_scoped_decisions_keep_user_refusal_and_uncertainty(tmp_path,decision,state):
    c,d,t,s=fixture(tmp_path);scoped_local_conditions(s)
    for row in s['conditions']:
        if row['code']=='finite_means':row['status']='UNDECIDED'
    r=modern(c,d,s);review=approved(r);review['decisions']['finite_means']=decision
    done=local.complete(c,r,review)
    assert done['joint_entry']['state']==state
    assert not done['backend_called'] and not done['independent_replay']


def test_existing_scoped_version_keeps_its_review_binding(tmp_path):
    c,d,t,s=fixture(tmp_path);scoped_local_conditions(s)
    r=planned(c,d,s);e=r['joint_entry']
    e.update(condition_scope_version='local-target-review/1',condition_confirmation_version=choices.VERSION)
    r=local.plan(c,flow.base(r,c,e['reading'],e['audit']))
    done=local.complete(c,r,approved(r))
    assert flow.replay(c,d,done)
    assert done['condition_review']==r['condition_review']


@pytest.mark.parametrize('text',[
    'We compare students with at least one invited friend against those with none.',
    'A peer can influence a household. All peers were recorded before the trial.',
    'The contact network was recorded first.',
    '比较同伴被邀请与未被邀请时的结果。'])
def test_object_network_proposal_is_not_language_specific(text):
    assert network_case(dict(business_question=text,sources=[]))


def test_unrelated_variable_graph_does_not_get_an_object_network_cue():
    assert not network_case(dict(business_question='A neural network predicts Y from X. This is a DAG of variables.',sources=[]))


@pytest.mark.parametrize('text',['采用一致性和无干扰，求培训的ATE。','Assume no interference for the treatment ATE.'])
def test_ordinary_no_interference_premise_does_not_force_network_routing(text):
    assert not object_network_case(dict(business_question=text,sources=[]))


@pytest.mark.parametrize('target,info,expected',[
    ('FIXED_POLICY_LEVEL','FULL_ASSIGNMENT_INFORMATION','NETWORK_FINITE_POLICY'),
    ('FIXED_POLICY_CONTRAST','BOUNDED_MEAN_MODEL','NETWORK_JOINT_MEANS'),
    ('FINITE_POLICY_MIXTURE_CONTRAST','FULL_ASSIGNMENT_INFORMATION','NETWORK_FINITE_POLICY')])
def test_unknown_route_attribute_can_be_resolved_by_full_reading(target,info,expected):
    s={k:dict(value=v,evidence=[]) for k,v in dict(single_question=True,target=target,
        assignment='UNKNOWN',policy_information=info,mean_constraints='NOT_STATED').items()}
    assert route.select(s)==expected
    assert 'assignment' not in route.audit_attributes(s)
    assert s['assignment']['value']=='UNKNOWN'
    s['assignment']['value']='SELF_SELECTED'
    assert route.select(s)=='NETWORK_OBSERVATIONAL_POLICY'
    assert route.audit_attributes(s)['assignment']['value']=='SELF_SELECTED'


@pytest.mark.parametrize('kind',['local','policy'])
@pytest.mark.parametrize('field',['conditions','remaining'])
def test_extra_declaration_repair_addresses_actual_field_and_still_stops(tmp_path,kind,field):
    if kind=='local':
        c,d,t,s=fixture(tmp_path);planner=lambda:planned(c,d,s);entry=local;reader=local_reader
    else:
        c,s=policy_fixture();planner=lambda:policy_plan(c,s);entry=policy;reader=policy_reader
    extra=dict(code='additional_restriction',statement='每个对象的处理效果均不小于零',
        status='ADOPTED',evidence=deepcopy(s['family']['evidence']))
    if kind=='local' and field=='conditions':
        extra.update(covered_nodes=s['network']['value']['nodes'],all_assignments=True)
    s[field].append(extra)
    stopped=planner()
    assert not stopped['backend_called'] and not stopped.get('condition_review')
    gaps=entry.gaps(stopped)
    assert set(gaps)=={field}
    assert gaps[field]['unhandled_declarations']==stopped['joint_entry']['unhandled_declarations']
    # A gap reviewer can only request a source-bound repair, not approve it.
    f=dict(field=field,cause='READING_OMISSION',evidence=extra['evidence'],reason='test disagreement')
    plan=repair.gap_request(c,reader,s,[f])
    assert plan['paths']==[field]
    unchanged=repair.apply(plan,dict(binding=plan['binding'],updates={field:deepcopy(s[field])}))
    assert unchanged==s
    assert not planner()['backend_called']


@pytest.mark.parametrize('reader',[local_reader,policy_reader])
def test_fresh_schema_separates_premises_from_extra_constraints(tmp_path,reader):
    c,d,t,s=fixture(tmp_path)
    schema=json.loads(reader.request(c)['user_prompt'])['output_schema']
    codes=schema['properties']['conditions']['items']['allOf'][1]['properties']['code']['enum']
    assert 'fixed_before_assignment' not in codes and 'randomization' in codes
    assert 'enum' not in schema['$defs']['Condition']['properties']['code']
