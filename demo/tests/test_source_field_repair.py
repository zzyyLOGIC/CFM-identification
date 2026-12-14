from copy import deepcopy
import json
import pytest
from cfm_id_llm import joint_reading as reader,source_field_repair as repair,network_source_route
from demo.tests.test_joint_natural_entry import fixture


def test_field_repair_preserves_target_and_all_other_conditions():
    case,wire=fixture()
    findings=[dict(field='conditions.0',verdict='READING_ERROR',reason='引用未声明采用',question=None),
              dict(field='coverage',verdict='READING_ERROR',reason='同一采用状态错误',question=None)]
    plan=repair.request(case,reader,wire,findings)
    body=json.loads(plan['request']['user_prompt'])
    assert set(body['output_schema']['properties']['updates']['properties'])=={'conditions.0'}
    changed=deepcopy(wire['conditions'][0]);changed['status']='UNKNOWN'
    result=repair.apply(plan,dict(binding=plan['binding'],updates={'conditions.0':changed}))
    expected=deepcopy(wire);expected['conditions'][0]=changed
    assert result==expected and result is not wire
    assert reader.inspect(case,result)['conditions'][0]['status']=='UNKNOWN'
    assert wire['conditions'][0]['status']=='ADOPTED'


@pytest.mark.parametrize('change',['binding','extra_path','missing_path','full_target_change'])
def test_field_repair_rejects_unbound_or_unrequested_change(change):
    case,wire=fixture();plan=repair.request(case,reader,wire,[dict(field='conditions.0',verdict='READING_ERROR')])
    response=dict(binding=plan['binding'],updates={'conditions.0':deepcopy(wire['conditions'][0])})
    if change=='binding':response['binding']='stale'
    elif change=='extra_path':response['updates']['network_target']=deepcopy(wire['network_target'])
    elif change=='missing_path':response['updates']={}
    else:
        response=deepcopy(wire);response['network_target']['value']['first']['甲']=0
    with pytest.raises(ValueError):repair.apply(plan,response)


def test_unlocated_coverage_error_does_not_guess_a_patch():
    case,wire=fixture()
    assert repair.request(case,reader,wire,[dict(field='coverage',verdict='READING_ERROR')]) is None


def test_repeated_scope_conflict_only_locates_fields_without_coercion():
    from cfm_id.point_outcome_domain import validate
    wire=dict(study={'value':dict(period='next year',outcome_kind='continuous',outcome_unit='hours')},
        network={'value':{'nodes':['A','B']}},outcome_bounds={'value':{'ranges':[
            dict(node=None,lower='0',upper='10',period='last year',unit='hours',
                 range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]}},
        conditions=[{'code':'consistency','status':'UNKNOWN'}])
    before=deepcopy(wire)
    findings=repair.contract_findings('POINT_OUTCOME_DOMAIN_PERIOD_MISMATCH',wire)
    assert {f['field'] for f in findings}=={'study','outcome_bounds'}
    assert wire==before
    with pytest.raises(ValueError,match='PERIOD_MISMATCH'):validate(wire)
    assert repair.contract_findings('unrelated',wire) is None


def test_route_citations_use_exact_fragments():
    case,_=fixture();schema=json.loads(network_source_route.request(case)['user_prompt'])['output_schema']
    citation=schema['$defs']['Citation']
    assert set(citation['properties'])=={'source_id'}
    assert all('#L' in x for x in citation['properties']['source_id']['enum'])


@pytest.mark.parametrize('changed',[True,False])
def test_field_patch_still_needs_full_independent_audit(changed):
    from cfm_id import joint_natural_entry as flow
    from cfm_id_llm.compact_study import digest
    case,s=fixture('DAG_JOINT');calls=[]
    revised=deepcopy(s)
    if changed:revised['dag_target']['value']['period']='下个月'
    def call(request,stage):
        calls.append(stage)
        body=json.loads(request['user_prompt'])
        if stage=='joint_source_read':return s
        if stage=='joint_source_read_retry1':
            # A syntactically correct patch that has not corrected the error.
            assert list(body['output_schema']['properties']['updates']['properties'])==['dag_target']
            return dict(binding=body['repair_binding'],updates={'dag_target':deepcopy(revised['dag_target'])})
        checked=reader.inspect(case,revised if stage.endswith('retry1') else s)
        assert set(body['fields'])==set(reader.fields(checked))
        from demo.tests.joint_fixtures import aligned_scope
        return dict(binding=reader.binding(case,checked),scientific_approval=False,**aligned_scope(checked),findings=[
            dict(field=k,verdict='READING_ERROR' if k=='dag_target' else 'MATCH',
                 evidence=v.get('evidence',[]),reason='目标仍有误，不能通过',question=None)
            for k,v in reader.fields(checked).items()])
    report=dict(version='direct-verification/25',draft={},draft_sha256=digest({}),checks=[])
    out=flow.prepare(case,report,call)
    if not changed:
        assert calls==['joint_source_read','joint_source_audit','joint_source_read_retry1']
        assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED' and not out['backend_called']
        assert out['joint_entry']['attempts'][0]['unchanged_reread']['paths']==['dag_target']
        assert out['joint_entry']['failure_details'][0]['field']=='dag_target'
        assert not out.get('condition_review') and not out.get('estimation_handoff_allowed')
        return
    assert calls==['joint_source_read','joint_source_audit','joint_source_read_retry1','joint_source_audit_retry1']
    assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED' and not out['backend_called']
    assert out['joint_entry']['attempts'][1]['field_repair']['independent_full_audit']


def test_decoded_observational_field_repairs_only_its_original_wire_field():
    from cfm_id_llm import observational_effect_source as obs
    from demo.tests.test_observational_effect_entry import fixture as obs_fixture
    case,wire=obs_fixture('observed')
    before=deepcopy(wire)
    findings=[dict(field='facts.target',verdict='READING_ERROR'),
              dict(field='target_scope_crosscheck',verdict='READING_ERROR')]
    plan=repair.request(case,obs,wire,findings)
    assert plan['paths']==['target']
    changed=deepcopy(wire['target'])
    changed['population_fixed_before_treatment']['value']=None
    out=repair.apply(plan,dict(binding=plan['binding'],updates={'target':changed}))
    expected=deepcopy(wire);expected['target']=changed
    assert out==expected and wire==before
    altered=deepcopy(out)
    altered['assumptions']['full_vector_conditional_exchangeability']['source_ids']=[]
    with pytest.raises(ValueError,match='FIELD_REPAIR_UNREVIEWED_CHANGE'):
        repair.apply(plan,altered)
    assert repair.request(case,obs,wire,[dict(field='facts.unknown',verdict='READING_ERROR')]) is None


@pytest.mark.parametrize('changed',[False,True])
def test_observational_wire_needs_a_new_full_audit_only_if_changed(changed):
    from cfm_id import joint_natural_entry as flow
    from cfm_id_llm import observational_effect_source as obs
    from cfm_id_llm.compact_study import digest
    from demo.tests.test_observational_effect_entry import fixture as obs_fixture
    case,wire=obs_fixture('observed');calls=[]
    revised=deepcopy(wire)
    if changed:
        target=revised['target']
        target['first'],target['second']=target['second'],target['first']
    def call(request,stage):
        calls.append(stage);body=json.loads(request['user_prompt'])
        if stage=='joint_source_read':return wire
        if stage=='joint_source_read_retry1':
            assert list(body['output_schema']['properties']['updates']['properties'])==['target']
            return dict(binding=body['repair_binding'],updates={'target':deepcopy(revised['target'])})
        checked=obs.inspect(case,revised if stage.endswith('retry1') else wire)
        catalog=obs.fields(case,checked)
        assert set(body['fields'])==set(catalog)
        return dict(binding=obs.binding(case,checked),scientific_approval=False,findings=[
            dict(field=k,verdict='READING_ERROR' if k=='facts.target' else 'MATCH',
                 evidence=v.get('evidence',[]),reason='目标仍有误，不能通过',question=None)
            for k,v in catalog.items()])
    report=dict(version='direct-verification/25',draft={},draft_sha256=digest({}),checks=[])
    out=flow.prepare(case,report,call,reader_module=obs)
    expected=['joint_source_read','joint_source_audit','joint_source_read_retry1']
    if changed:expected.append('joint_source_audit_retry1')
    assert calls==expected
    assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED' and not out['backend_called']
    if changed:
        assert out['joint_entry']['attempts'][1]['field_repair']['paths']==['target']
        assert out['joint_entry']['attempts'][1]['field_repair']['independent_full_audit']
    else:
        assert out['joint_entry']['attempts'][0]['unchanged_reread']['paths']==['target']
    assert out['joint_entry']['failure_details'][0]['field']=='facts.target'
    assert not out.get('condition_review') and not out.get('estimation_handoff_allowed')


@pytest.mark.parametrize('corrected',[True,False])
def test_period_contract_recovery_rechecks_source_and_keeps_real_conflicts(tmp_path,corrected):
    from cfm_id import joint_natural_entry as flow,local_bundle_entry as entry
    from cfm_id_llm import local_bundle_reading as local
    from cfm_id_llm.compact_study import digest
    from demo.tests.test_local_bundle_entry import fixture as local_fixture
    case,draft,table,wire=local_fixture(tmp_path)
    wire['study']['value']['period']='上周'
    wire['study']['value']['outcome_unit']='次'
    wire['outcome_bounds']=dict(value=dict(ranges=[dict(node=None,lower='0',upper='10',
        unit='次',period='本周',range_basis='DECLARED_SUPPORT',assignment_scope='ALL_ASSIGNMENTS')]),
        evidence=deepcopy(wire['study']['evidence']))
    current=deepcopy(wire);calls=[]
    def call(request,stage):
        nonlocal current
        calls.append(stage);body=json.loads(request['user_prompt'])
        if stage=='joint_source_read':return deepcopy(wire)
        if stage=='joint_source_read_retry1':
            assert set(body['output_schema']['properties']['updates']['properties'])=={'study','outcome_bounds'}
            if corrected:current['study']['value']['period']='本周'
            return dict(binding=body['repair_binding'],
                updates={k:deepcopy(current[k]) for k in ('study','outcome_bounds')})
        checked=local.inspect(case,current);catalog=local.fields(checked)
        assert set(body['fields'])==set(catalog)
        from demo.tests.test_information_scope_audit import source_audit
        return source_audit(case,checked,catalog)
    report=dict(version='direct-verification/25',draft=draft,draft_sha256=digest(draft),checks=[],
                network_manifest=table.manifest())
    out=flow.prepare(case,report,call,reader_module=local,planner=entry.plan,gap_resolver=entry.gaps)
    assert calls==['joint_source_read','joint_source_audit','joint_source_read_retry1','joint_source_audit_retry1']
    assert not out['backend_called']
    assert out['joint_entry']['state']==('REVIEW_REQUIRED' if corrected else 'READING_RECHECK_REQUIRED')
    assert wire['study']['value']['period']=='上周'
    if corrected:
        assert out['joint_entry']['reading']['targets']==local.inspect(case,wire)['targets']
        assert out['joint_entry']['attempts'][-1]['field_repair']['independent_full_audit']
