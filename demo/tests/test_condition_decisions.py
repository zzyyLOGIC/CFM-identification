"""Explicit choices do not change source claims or bypass factual gaps."""
from copy import deepcopy
import pytest
from cfm_id import condition_decisions as choices, joint_natural_entry as flow
from cfm_id import local_bundle_entry as local, network_existing_entry as policy
from demo.tests.test_local_bundle_entry import fixture as local_fixture,planned,approved
from demo.tests.test_joint_natural_entry import fixture as joint_fixture,prepared
from demo.tests.test_network_existing_entry import fixture as policy_fixture,prepared as policy_prepared


def modern(case,report,planner):
    report=deepcopy(report)
    report['joint_entry']['condition_confirmation_version']=choices.VERSION
    e=report['joint_entry']
    return planner(case,flow.base(report,case,e['reading'],e['audit']))


def decision(report,value='ADOPTED'):
    sheet=report['condition_review']
    return dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',
        decisions={x['code']:value for x in sheet['items']})


def pending(s,codes):
    for c in s['conditions']:
        if c['code'] in codes:
            c.update(status='UNKNOWN',statement='材料尚未明确采用',evidence=[])
            if 'covered_nodes' in c:c.update(covered_nodes=[],all_assignments=None)


@pytest.mark.parametrize('route',['local','joint','policy'])
def test_pending_science_can_be_chosen_without_rewriting_sources(tmp_path,route):
    if route=='local':
        case,d,table,s=local_fixture(tmp_path);planner=local.plan;old=planned(case,d,s)
        build=lambda:planned(case,d,s)
    elif route=='joint':
        case,s=joint_fixture();planner=flow.plan;old=prepared(case,s);build=lambda:prepared(case,s)
    else:
        case,s=policy_fixture();planner=policy.plan;old=policy_prepared(case,s);build=lambda:policy_prepared(case,s)
    expected=flow.complete(case,old,decision(old))
    pending(s,['randomization','consistency'])
    r=modern(case,build(),planner)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not r['backend_called'] and not r['estimation_handoff_allowed']
    assert not r['clarification_questions']
    items={x['code']:x for x in r['condition_review']['items']}
    assert items['consistency']['requires_choice'] is True
    assert items['randomization']['source_status']==['UNKNOWN']
    # A missing or undecided answer cannot be silently defaulted to approval.
    review=decision(r);review['decisions'].pop('consistency')
    with pytest.raises(ValueError):flow.complete(case,r,review)
    unsure=decision(r);unsure['decisions']['consistency']='UNSURE'
    paused=flow.complete(case,r,unsure)
    assert paused['joint_entry']['state']=='REVIEW_REQUIRED'
    assert not paused['backend_called'] and not paused['estimation_handoff_allowed']
    assert paused['review_record']['decisions']['consistency']=='UNSURE'
    declined=decision(r);declined['decisions']['consistency']='DECLINED'
    stopped=flow.complete(case,r,declined)
    assert stopped['joint_entry']['completed'] and stopped['joint_entry']['reason_code']=='REVIEW_PREMISE_DECLINED'
    assert not stopped['backend_called'] and not stopped['estimation_handoff_allowed']
    done=flow.complete(case,paused,decision(paused))
    assert done['independent_replay'] and flow.replay(case,done['draft'],done)
    assert done['joint_entry']['reading']==r['joint_entry']['reading']
    assert done['joint_entry']['reading']['conditions']!=expected['joint_entry']['reading']['conditions']
    if route=='local':
        for before,after in zip(expected['joint_entry']['parts'],done['joint_entry']['parts']):
            assert before['summary']['identified_functional']==after['summary']['identified_functional']
    elif route=='joint':
        assert [(expected['joint_entry']['native_result']['certificate'][k]) for k in ('lower','upper')]==[
            done['joint_entry']['native_result']['certificate'][k] for k in ('lower','upper')]
    else:assert done['joint_entry']['state']==expected['joint_entry']['state']=='POINT'
    stale=deepcopy(case);stale['business_question']+=' altered target'
    assert not flow.replay(stale,done['draft'],done)
    altered=deepcopy(done)
    next(x for x in altered['condition_review']['items'] if x['code']=='consistency')['source_status']=['ADOPTED']
    assert not flow.replay(case,done['draft'],altered)


@pytest.mark.parametrize('status',['NOT_ADOPTED','CONTRADICTED'])
def test_explicit_rejection_is_never_a_proposal(tmp_path,status):
    c,d,table,s=local_fixture(tmp_path);pending(s,['consistency'])
    row=next(x for x in s['conditions'] if x['code']=='consistency')
    row.update(status=status,evidence=s['family']['evidence'])
    r=modern(c,planned(c,d,s),local.plan)
    assert not r.get('condition_review') and not r['backend_called']


@pytest.mark.parametrize('gap',['design','coding','target'])
def test_fact_gap_keeps_the_question_and_cannot_be_confirmed_away(tmp_path,gap):
    c,d,table,s=local_fixture(tmp_path);pending(s,['consistency'])
    if gap=='design':s['design']['value']=None
    elif gap=='target':s['targets'][0]['value']['first']=None
    else:
        from demo.tests.test_natural_input_handoffs import sampled
        sampled(s)
        s['information'][0]['value']['observation']['treatment_matches_definition']=None
    r=modern(c,planned(c,d,s),local.plan)
    assert r['joint_entry']['state']=='NEEDS_INPUT'
    assert r['clarification_questions'] and not r.get('condition_review')


@pytest.mark.parametrize('change',['adopted_subset','pending_subset','limited_arrangements'])
def test_no_expansion_of_declared_condition_scope(tmp_path,change):
    c,d,table,s=local_fixture(tmp_path)
    row=next(x for x in s['conditions'] if x['code']=='consistency')
    if change!='adopted_subset':row['status']='UNDECIDED'
    if change=='limited_arrangements':row['all_assignments']=False
    else:row['covered_nodes']=s['network']['value']['nodes'][:1]
    r=modern(c,planned(c,d,s),local.plan)
    assert not r.get('condition_review') and not r['backend_called']


def test_legacy_reviews_still_replay_with_unchanged_binding(tmp_path):
    c,d,table,s=local_fixture(tmp_path)
    r=planned(c,d,s);binding=r['condition_review']['binding']
    result=local.complete(c,r,approved(r))
    assert 'decision_format' not in result['condition_review']
    assert result['condition_review']['binding']==binding and flow.replay(c,d,result)


def test_audit_objection_cannot_be_overruled_by_an_adoption(tmp_path):
    c,d,table,s=local_fixture(tmp_path);pending(s,['consistency'])
    r=modern(c,planned(c,d,s),local.plan)
    r['joint_entry']['audit']['findings'][0].update(verdict='NEEDS_CLARIFICATION',question='材料有冲突，需要核对')
    with pytest.raises(ValueError):local.complete(c,r,decision(r))


def test_extra_constraints_are_retained_not_converted_to_standard_choices():
    c,s=joint_fixture();pending(s,['consistency'])
    s['remaining']=[dict(code='individual',status='ADOPTED',statement='每个对象的效果均非负',evidence=s['family']['evidence'])]
    r=modern(c,prepared(c,s),flow.plan)
    assert r['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    assert not r.get('condition_review') and not r['backend_called']


@pytest.mark.parametrize('sample',[False,True])
def test_dag_pending_decisions_preserve_source_and_require_explicit_choice(sample):
    c,s=joint_fixture('DAG_JOINT')
    if sample:s['dag_information']['value'].update(kind='FINITE_SAMPLE',sample_size=90,jointly_observed=True)
    old=prepared(c,s)
    expected=flow.complete(c,old,decision(old))
    pending(s,['recursive_scm','perfect_intervention','strict_positivity'])
    r=modern(c,prepared(c,s),flow.plan)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED' and not r['clarification_questions']
    assert sum(bool(x.get('requires_choice')) for x in r['condition_review']['items'])==3
    assert not r['backend_called'] and not r['independent_replay']
    unsure=decision(r);unsure['decisions']['strict_positivity']='UNSURE'
    paused=flow.complete(c,r,unsure)
    assert paused['joint_entry']['state']=='REVIEW_REQUIRED' and not paused['backend_called']
    refused=decision(r);refused['decisions']['perfect_intervention']='DECLINED'
    stopped=flow.complete(c,r,refused)
    assert stopped['joint_entry']['reason_code']=='REVIEW_PREMISE_DECLINED' and not stopped['backend_called']
    done=flow.complete(c,r,decision(r))
    assert done['independent_replay'] and flow.replay(c,done['draft'],done)
    assert done['joint_entry']['reading']==r['joint_entry']['reading']
    assert done['joint_entry']['native_result']['state']==expected['joint_entry']['native_result']['state']


def test_dag_unknown_graph_completeness_still_requires_facts():
    c,s=joint_fixture('DAG_JOINT');pending(s,['graph_complete','strict_positivity'])
    r=modern(c,prepared(c,s),flow.plan)
    assert r['joint_entry']['state']=='NEEDS_INPUT'
    assert not r.get('condition_review') and not r['backend_called']
