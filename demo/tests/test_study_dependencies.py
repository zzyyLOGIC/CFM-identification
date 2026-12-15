"""Contract tests on existing fixtures and field-level mutations. No model calls."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow, local_bundle_entry as local
from cfm_id import network_existing_entry as policy, policy_requirements
from cfm_id_llm import design_scope_audit as draw, intervention_alignment as actions
from cfm_id_llm import local_bundle_reading as reader, local_mean_scope as means
from cfm_id_llm import network_existing_reading as network, network_reply_dependencies as deps
from cfm_id_llm import record_scope, whole_assignment_audit as roles
from demo.tests.test_local_bundle_entry import fixture
from demo.tests.test_observed_mean_binding import source, audited_policy, decide


@pytest.mark.parametrize('context,predicate,valid', [
    ('', 'Coins were independent of each other.', False),
    ('One coin for every unit decided whether to assign treatment.',
     'The coins were independent, both of one another and of how outcomes would vary.', True),
    ('One coin for every unit decided whether to assign treatment.',
     'The coins were independent of demand.', False),
    ('', 'The assignments were independent of one another and of what demand would be.', True),
    ('', 'The draws were independent of one another only within blocks.', False),
    ('', 'The draws would be independent of each other.', False),
    ('', 'The draws were independent, both of demand and of workloads.', False),
])
def test_distinguish_draws_from_outcome_independence(context, predicate, valid):
    assert draw._english_draw_anchor(context+' '+predicate) is valid


@pytest.mark.parametrize('field,desc,record,ok', [
    ('Tested', 'the samples were tested', 'sample test', True),
    ('Tested', 'the tubes were tested', 'sample test', False),
    ('Tested', 'the samples were tested', 'tube test', False),
    ('Tested', 'the samples were tested', 'sample booking', False),
    ('Booked', 'the samples were tested', 'sample test', False),
])
def test_action_needs_object_in_question_target_and_material(field, desc, record, ok):
    review=actions.Review(version=actions.VERSION, requested='get the samples tested',
        recorded='Tested', record_ref='f#L1', proposed='tested', relation='SAME_ACTION',link_ref=None)
    study=dict(treatment=field, binary_coding_complete=dict(treatment=True),
               binary_coding=dict(treatment='0: samples not tested; 1: samples tested.'))
    catalog={'f#L1':'Case,Tested,Result','f#L2':record}
    evidence=[dict(source_id=k,quote=v) for k,v in catalog.items()]
    assert actions._passive_match(review,review.requested,desc,study,evidence,catalog) is ok
    assert not actions._passive_match(review,'did not '+review.requested,desc,study,evidence,catalog)


def test_incompatible_source_stops_only_its_own_question(tmp_path):
    case,_,_,s=fixture(tmp_path)
    a=s['information'][0]
    b=deepcopy(a)
    s['information'].append(b)
    a['value'].update(same_scope=False,target_indices=[0])
    b['value'].update(same_scope=True,target_indices=[1])
    assert local._scope_conflict(case,s,0) and not local._scope_conflict(case,s,1)
    b['value'].update(same_scope=None,target_indices=[0,1])
    assert not local._scope_conflict(case,s,0)


def test_support_only_expands_an_explicit_coverage_claim(tmp_path):
    case,_,_,prior=fixture(tmp_path)
    claim=prior['information'][0]
    value=claim['value']
    value['operator']='NODE_ARM_MEANS'
    ref='info#L1'
    claim['evidence'][0]['source_id']=ref
    design=prior['design']
    prior['design']=dict(value=None,evidence=[])
    prior=reader.inspect(case,prior)
    s=deepcopy(prior)
    s['design']=design
    assert not reader.inspect(case,s)['information'][0]['value']['arm_cells']
    with pytest.raises(ValueError,match='ORIGINAL_CITATION'):
        deps.select_references(prior,s,{'information.0':'reply#L1'})
    deps.select_references(prior,s,{'information.0':ref})
    fixed=deepcopy(s)
    fixed['design']['value']=dict(kind='complete_randomization_binary_v1',m=1)
    fixed=reader.inspect(case,fixed)
    cells=fixed['information'][0]['value']['arm_cells']
    assert cells and not any(c['own'] and c['exposure'] for c in cells)
    s=reader.inspect(case,s)
    assert reader.inspect(case,s)==s
    assert len(s['information'][0]['value']['arm_cells'])==4*len(value['outcome_nodes'])
    body=json.loads(reader.audit_request(case,s)['user_prompt'])
    assert body['fields']['information.0']['value']['arm_cells']==[]
    assert body['computed_support_by_field']['information.0']==s['information'][0]['value']['arm_cells']
    raw=body['fields']['coverage']['candidate']
    assert raw['information'][0]['value']['arm_cells']==[]
    assert reader.inspect(case,raw)==s
    assert body['input_binding']==reader.binding(case,s)
    direct,delta=deps.changes(prior,s,['design'],['reply'],'RECORDED')
    assert direct['information']==prior['information'] and deps.review_fields(delta)==['information.0']
    changed=deepcopy(s)
    changed['information'][0]['value']['arm_cells'].pop()
    with pytest.raises(ValueError,match='MEAN_SOURCE'):
        deps.changes(prior,changed,['design'],['reply'],'RECORDED')
    with pytest.raises(ValueError,match='CELLS_CHANGED'):
        reader.inspect(case,changed)
    row=dict(field='information.0',evidence=claim['evidence'])
    scope=dict(row,nature='POPULATION',statistic='MEANS',treatments='OWN_AND_EXPOSURE',
               outcome_nodes=value['outcome_nodes'])
    audit=dict(findings=[dict(row,verdict='MATCH')],information_scopes=[scope])
    with pytest.raises(ValueError,match='AUDIT_REQUIRED'):
        means.check(s,audit,None)
    with pytest.raises(ValueError,match='COVERAGE_UNVERIFIED'):
        means.check(s,audit,{'information.0':'LIMITED'})
    review={'information.0':'ALL_ATTAINABLE'}
    deps.verify(['information.0'],s,means.check(s,audit,review))
    scope['nature']='FINITE_SAMPLE'
    with pytest.raises(ValueError,match='COVERAGE_UNVERIFIED'):
        means.check(s,audit,review)
    s['information'][0]['value']['availability']='FINITE_SAMPLE'
    with pytest.raises(ValueError,match='SOURCE_REQUIRED'):
        means.expand(s)


def test_measurement_reply_updates_evidence_not_adoption():
    ev=dict(source_id='original#L1',quote='record')
    ref='reply#L1'
    facts=dict(stance='AS_WRITTEN',subject='NO_RESULT_LINK',actual='UNSPECIFIED',
               link_ref=ev['source_id'],outcome_ref=ev['source_id'])
    c=dict(code='consistency',status='UNKNOWN',record_scope=facts,evidence=[ev])
    obs=dict(complete_assignment_recorded=True,treatment_matches_definition=True,
             complete_outcome_recording=True,outcomes_with_assignment=None)
    info=dict(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',same_scope=True,
              outcome_nodes=['A','B'],observation=obs)
    prior=dict(conditions=[c],targets=[{}],network=dict(value=dict(nodes=['A','B'])),
               information=[dict(value=info,evidence=[ev])])
    new=deepcopy(prior)
    claim=new['information'][0]
    claim['value']['observation']['outcomes_with_assignment']=True
    reply=dict(source_id=ref,quote='same round')
    claim['evidence'].append(reply)
    for timing in ('UNSPECIFIED','PLANNED'):
        assert deps.project(prior,deepcopy(new),['reply'],timing)['conditions']==prior['conditions']
    rejected=deepcopy(prior)
    rejected['conditions'][0]['status']='NOT_ADOPTED'
    assert not deps._paired_record(rejected,new,['reply'],'RECORDED')
    updated=deps.project(prior,new,['reply'],'RECORDED')
    row=updated['conditions'][0]
    assert row['record_scope']['subject']=='PAIRED_RECORDS' and row['status']=='UNKNOWN'
    assert record_scope.assess('consistency',row['record_scope'],row['evidence'])[1]=='UNKNOWN'
    changes=['information.0.observation.outcomes_with_assignment']
    direct,delta=deps.changes(prior,updated,changes,['reply'],'RECORDED')
    assert direct['conditions']==[c]
    path=deps.review_fields(delta)
    check=dict(findings=[dict(field=path[0],verdict='MATCH',evidence=[ev])],
               network_premises={path[0]:row['record_scope']})
    with pytest.raises(ValueError,match='REPLY_LINK_REVIEW_REQUIRED'):
        deps.verify(path,updated,check)
    check['findings'][0]['evidence'].append(reply)
    deps.verify(path,updated,check)
    row['status']='ADOPTED'
    with pytest.raises(ValueError,match='CONSISTENCY_SCOPE'):
        deps.changes(prior,updated,changes,['reply'],'RECORDED')


def observed_inputs():
    case,s=source()
    r=audited_policy(case,s)
    entry=r['joint_entry']
    a=deepcopy(entry['audit'])
    s=deepcopy(entry['reading'])
    ev=s['family']['evidence']
    s['design']=dict(value=None,evidence=ev)
    item=next(c for c in s['conditions'] if c['code']=='fixed_network')
    item.update(status='UNKNOWN',evidence=[])
    s=network.inspect(case,s)
    a['binding']=network.binding(case,s)
    path='conditions.'+str(s['conditions'].index(item))
    a['network_premises'][path]='NOT_STATED'
    a['design_scope_version']=draw.VERSION
    a['design_scope']=dict(basis='NONRANDOM_ALLOCATION',evidence=ev)
    a['findings'].append(dict(field='design',verdict='MATCH',reason='test fixture',
                              question=None,evidence=ev))
    return case,s,a,flow.current_protocol(r)


def test_observed_whole_plan_requires_role_evidence_and_decision():
    case,s,a,r=observed_inputs()
    assert roles.KEY in json.loads(network.audit_request(case,s)['user_prompt'])['output_schema']['required']
    out=policy.plan(case,flow.base(r,case,s,network.check_audit_current(case,s,a)))
    assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED'
    a[roles.KEY]={k:v[0] for k,v in roles.OBSERVED_ROLES.items()}
    audit=network.check_audit_current(case,s,a)
    p=policy.plan(case,flow.base(r,case,s,audit))
    codes={item['code'] for item in p['condition_review']['items']}
    assert 'fixed_network' not in codes and 'whole_assignment_scope' in codes
    no=decide(case,deepcopy(p),whole_assignment_scope='DECLINED')
    assert no['joint_entry']['state']=='UNSUPPORTED' and not no.get('proof')
    yes=decide(case,p)
    assert yes['joint_entry']['state']=='PARTIAL' and flow.replay(case,yes['draft'],yes)
    altered=deepcopy(yes)
    altered['joint_entry']['audit'][roles.KEY]['outcomes']='USES_LINKS'
    assert not flow.replay(case,yes['draft'],altered)


@pytest.mark.parametrize('role',roles.OBSERVED_ROLES)
@pytest.mark.parametrize('objection',['UNCLEAR','USES_LINKS'])
def test_all_four_scope_checks_must_agree(role,objection):
    case,s,a,r=observed_inputs()
    a[roles.KEY]={k:v[0] for k,v in roles.OBSERVED_ROLES.items()}
    a[roles.KEY][role]=objection
    audit=network.check_audit_current(case,s,a)
    p=flow.base(r,case,s,audit)
    assert policy_requirements.resolve(case,p['joint_entry']).uses_links
    stopped=policy.plan(case,p)
    assert not stopped.get('condition_review') and not stopped.get('proof')


@pytest.mark.parametrize('declared_before_reply',[False,True])
def test_design_reply_recomputes_coverage_in_signed_revision(tmp_path,monkeypatch,declared_before_reply):
    # Reuse the two-target adapter fixture. Only the information contract
    # changes, not the questions, graph, weights, permission or reply.
    from demo.tests import test_network_clarification as reply
    from demo.tests.test_local_bundle_entry import approved
    old_audit=reply.audit
    def with_index(path):
        case,draft,table,s=fixture(path)
        doc=next(x for x in case['sources'] if x['source_id']=='info')
        doc['text']='Population means for each attainable own and exposure combination, for all units.'
        claim=s['information'][0]
        claim['evidence']=[dict(source_id='info#L1',quote=doc['text'])]
        claim['value']['operator']='NODE_ARM_MEANS'
        if declared_before_reply:
            claim['value'][means.KEY]='info#L1'
        return case,draft,table,s
    def verify_index(case,s):
        # Reconstruct the verified study for the mock auditor's binding.
        # The source fields alone no longer contain the calculated indices.
        s=reader.inspect(case,s)
        a=old_audit(case,s)
        a['information_scopes'][0].update(statistic='MEANS',treatments='OWN_AND_EXPOSURE')
        if means.references(s):
            a[means.REVIEW]={'information.0':'ALL_ATTAINABLE'}
        return a
    monkeypatch.setattr(reply,'fixture',with_index)
    monkeypatch.setattr(reply,'audit',verify_index)
    data=reply.scenario(tmp_path,monkeypatch)
    case,old,now,_,_,raw=data
    if not declared_before_reply:
        raw['attainable_sources']={'information.0':'info#L1'}
    stages=[]
    result=reply.run(data,stages)
    assert stages==['joint_network_update_read','joint_network_update_audit']
    assert result['network_update']['dependent_fields']==['information.0']
    assert result['joint_entry']['reading']['targets']==old['joint_entry']['reading']['targets']
    assert result['joint_entry']['state']=='REVIEW_REQUIRED' and not result.get('proof')
    final=local.complete(now,result,approved(result))
    assert final['joint_entry']['state']=='BUNDLE_COMPLETE' and flow.replay(now,final['draft'],final)
    final['network_update']['dependent_fields']=[]
    assert not flow.replay(now,final['draft'],final)


def test_pairing_opens_a_decision_without_reasking_about_data(tmp_path,monkeypatch):
    from demo.tests import test_decision_flow as steps
    from demo.tests.test_network_clarification import scenario, audit
    from cfm_id_llm import network_clarification, network_source_route
    case,base,current,table,_,template=scenario(tmp_path,monkeypatch,('information',))
    s=deepcopy(base['joint_entry']['reading'])
    s['targets']=s['targets'][:1]
    s['information']=deepcopy(template['information'])
    info=s['information'][0]
    doc=dict(source_id='log',kind='OTHER',label='log',text='Actual status and outcome logs for all sites.')
    case['sources'].append(doc)
    ev=[dict(source_id='log',quote=doc['text'])]
    info['evidence']=ev
    info['value']['observation']['outcomes_with_assignment']=None
    index=next(i for i,c in enumerate(s['conditions']) if c['code']=='consistency')
    code='conditions.'+str(index)
    s['conditions'][index].update(covered_nodes=[],all_assignments=None,status='UNKNOWN',
        statement=doc['text'],evidence=ev,record_scope=dict(stance='AS_WRITTEN',
        subject='NO_RESULT_LINK',actual='UNSPECIFIED',link_ref='log',outcome_ref='log'))
    scope=base['reader_selection']['source_scope']
    scope['binding']=network_source_route.binding(case)
    scope['single_question']['value']=template['scope']['single_question']['value']=True
    def checked(study,candidate):
        a=audit(study,candidate)
        a['network_premises'][code]=candidate['conditions'][index]['record_scope']
        return a
    monkeypatch.setattr(steps,'audit',checked)
    def provider(request,stage):
        body=json.loads(request['user_prompt'])
        if stage=='joint_source_read':
            return deepcopy(s)
        if stage=='joint_source_audit':
            return checked(case,body['fields']['coverage']['candidate'])
        assert stage=='joint_gap_review'
        return steps.remaining_review(body)
    inputs={k:base[k] for k in ('draft','draft_sha256','version','network_manifest','reader_selection')}
    first=local.prepare(case,inputs,provider)
    assert first['joint_entry']['state']=='NEEDS_INPUT'
    new,result,calls=steps.supplement(case,first,table,current['sources'][-1],template,['outcomes_with_assignment'])
    assert calls==['joint_network_update_read','joint_network_update_audit']
    assert result and result['joint_entry']['state']=='REVIEW_REQUIRED'
    assert result['network_update']['dependent_fields']==[code]
    network_clarification.validate(new,result)
    assert not result.get('proof') and not result.get('clarification_questions')
    pending=[q for q in result['condition_review']['items'] if q.get('requires_choice')]
    assert len(pending)==1 and pending[0]['code']=='consistency'
    assert pending[0]['required_scopes'][0]['assignment_scope']=='OBSERVED_CONSISTENCY'


def test_paired_log_and_a_separate_mean_source_have_distinct_roles():
    ev=dict(source_id='log#L2',quote='same round')
    scope=dict(stance='AS_WRITTEN',subject='NO_RESULT_LINK',actual='COMPLETE_ASSIGNMENT',
               link_ref=ev['source_id'],outcome_ref=ev['source_id'])
    obs=dict(complete_assignment_recorded=True,treatment_matches_definition=True,
             complete_outcome_recording=True,outcomes_with_assignment=True)
    sample=dict(value=dict(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE',
        observation=obs,outcome_nodes=['A','B'],same_scope=True),evidence=[ev])
    prior=dict(conditions=[dict(code='consistency',status='UNKNOWN',covered_nodes=['B','A'],
        record_scope=scope,evidence=[ev])],targets=[{}],network=dict(value=dict(nodes=['A','B'])),
        information=[dict(value=dict(operator='NODE_ARM_MEANS')),sample])
    after=deps.project(prior,deepcopy(prior),['reply'],'NOT_UPDATED')
    c=after['conditions'][0]
    assert c['status']=='UNKNOWN' and c['record_scope']['subject']=='PAIRED_RECORDS'
    assert c['evidence']==[ev] and scope['subject']=='NO_RESULT_LINK'
    after['conditions'][0]['status']='ADOPTED'
    with pytest.raises(ValueError,match='CONSISTENCY_SCOPE'):
        deps.changes(prior,after,[],['reply'],'NOT_UPDATED')
    for path,wrong in [('covered_nodes',['B']),('status','NOT_ADOPTED')]:
        partial=deepcopy(prior)
        partial['conditions'][0][path]=wrong
        assert deps.project(partial,deepcopy(partial),['reply'],'NOT_UPDATED')==partial
    for key in obs:
        partial=deepcopy(prior)
        partial['information'][1]['value']['observation'][key]=None
        assert deps.project(partial,deepcopy(partial),['reply'],'NOT_UPDATED')==partial
    ambiguous=deepcopy(prior)
    ambiguous['information'].append(deepcopy(sample))
    assert deps.project(ambiguous,deepcopy(ambiguous),['reply'],'NOT_UPDATED')==ambiguous
    sample['evidence']=[dict(source_id='log#L3',quote='same round')]
    assert deps.project(prior,deepcopy(prior),['reply'],'NOT_UPDATED')==prior
