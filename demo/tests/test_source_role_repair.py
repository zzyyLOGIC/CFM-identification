"""Contract tests. All audit replies here are synthetic, never model scores."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow
from cfm_id_llm import joint_reading as graph, source_field_repair as fields, source_role_repair as roles
from cfm_id_llm.compact_study import digest
from demo.tests.test_joint_natural_entry import fixture


@pytest.mark.parametrize('status', ['ADOPTED','NOT_ADOPTED','UNDECIDED'])
def test_graph_note_can_only_be_restored_to_a_vacant_premise_with_independent_review(status):
    case,raw=fixture('DAG_JOINT')
    words={'ADOPTED':'We adopt', 'NOT_ADOPTED':'We reject','UNDECIDED':'We are undecided about'}
    text=words[status]+' the assumption that outcomes correspond to the actual pair of treatments.'
    case['sources'].append(dict(source_id='rule',kind='OTHER',text=text))
    raw['material_notes']=[dict(kind='STUDY_CONTEXT',statement=text,evidence=[dict(source_id='rule#L1')])]
    original=deepcopy(raw)
    s=graph.inspect(case,raw)
    a=graph.check_audit(case,s,_findings(graph,case,s,{'material_notes.0','coverage'}))
    plan=roles.prepare(case,graph,raw,s,a)
    def move(code,role='NAMED_CONDITION'):
        return roles.apply(plan,dict(binding=plan['binding'],updates={
            'material_notes.0':dict(role=role,code=code,status=status)}))
    with pytest.raises(ValueError,match='INVALID_NAMED_CONDITION'):
        move('graph_complete')
    with pytest.raises(ValueError,match='RESTRICTION_REQUIRED'):
        move('consistency','EXTRA_CONDITION')
    updated,change=move('consistency')
    checked=graph.inspect(case,updated)
    row=checked['conditions'][-1]
    assert raw==original and not checked['material_notes']
    assert row['evidence']==s['material_notes'][0]['evidence'] and row['statement']==text
    assert row['status']==status and row['code']=='consistency'
    key=change['paths']['material_notes.0']
    review=_findings(graph,case,checked,[])
    with pytest.raises(ValueError,match='MISSING_INDEPENDENT_CHECK'):
        roles.check(checked,review,change,{})
    with pytest.raises(ValueError,match='DISPUTED'):
        roles.check(checked,review,change,{key:'DESCRIPTION_ONLY'})
    assert roles.check(checked,review,change,{key:'SCIENTIFIC_RESTRICTION'})


def _insert(case, wire, mistaken='remaining'):
    text = ('The sheet was exported on Friday.' if mistaken=='remaining'
            else 'For every assignment the mean outcome must be at least one half.')
    case['sources'].append(dict(source_id='appendix',kind='OTHER',text=text))
    item = dict(statement=text,evidence=[{'source_id':'appendix#L1'}])
    if mistaken=='remaining':
        item.update(code='export_time',status='ADOPTED')
    else:
        item.update(kind='STUDY_CONTEXT')
    wire.setdefault(mistaken,[]).append(item)


def _findings(reader, case, reading, disputed):
    from demo.tests.joint_fixtures import aligned_scope
    return dict(binding=reader.binding(case,reading),scientific_approval=False,**aligned_scope(reading),findings=[
        dict(field=k, verdict='READING_ERROR' if k in disputed else 'MATCH',
             evidence=deepcopy(v.get('evidence',[])),reason='Check the cited statement in context.',question=None)
        for k,v in reader.fields(reading).items()])


@pytest.mark.parametrize('question', ['Which response counts as a success?', '抽签是怎样安排的？'])
def test_disputed_question_is_never_moved_into_scientific_assumptions(question):
    case,raw=fixture('DAG_JOINT')
    _insert(case,raw,'material_notes')
    raw['material_notes'][0]['statement']=question
    s=graph.inspect(case,raw)
    a=graph.check_audit(case,s,_findings(graph,case,s,{'material_notes.0'}))
    before=deepcopy(s)
    assert roles.prepare(case,graph,raw,s,a) is None
    assert s==before and a['scientific_approval'] is False
    assert 'proposed follow-up question' in graph.request(case)['system_prompt']


@pytest.mark.parametrize('route',['DAG_JOINT','NETWORK_JOINT_MEANS','local','policy','observation','IV'])
@pytest.mark.parametrize('source',['remaining','material_notes'])
def test_statement_movement_keeps_all_content_and_other_claims(tmp_path,route,source):
    if route=='local':
        from cfm_id_llm import local_bundle_reading as reader
        from demo.tests.test_local_bundle_entry import fixture as local
        case,_,_,raw=local(tmp_path)
    elif route in ('policy','observation'):
        from cfm_id_llm import network_existing_reading as reader
        from demo.tests.test_network_existing_entry import fixture as policy
        case,raw=policy(route=='observation')
    elif route=='IV':
        from cfm_id_llm import iv_source_reading as reader
        from demo.tests.test_iv_natural_entry import fixture as iv
        case,raw=iv()
    else:
        reader=graph
        case,raw=fixture(route)
    _insert(case,raw,source)
    original=deepcopy(raw)
    s=reader.inspect(case,raw)
    path=source+'.0'
    a=reader.check_audit(case,s,_findings(reader,case,s,{path,'coverage'}))
    plan=roles.prepare(case,reader,raw,s,a)
    assert 'JSON' in plan['request']['system_prompt']
    role=(dict(role='DATA_DESCRIPTION') if source=='remaining'
          else dict(role='EXTRA_CONDITION',code='floor',status='ADOPTED'))
    output=dict(binding=plan['binding'],updates={path:role})
    proposal,change=roles.apply(plan,output)
    revised=reader.inspect(case,proposal)
    dest=change['paths'][path]
    moved=reader.fields(revised)[dest]
    assert moved['statement']==s[source][0]['statement']
    assert moved['evidence']==s[source][0]['evidence']
    assert digest({k:v for k,v in revised.items() if k not in ('remaining','material_notes')})==digest(
        {k:v for k,v in s.items() if k not in ('remaining','material_notes')})
    q=roles.audit_request(reader.audit_request(case,revised),revised,change)
    body=json.loads(q['user_prompt'])
    assert set(body['fields'])==set(reader.fields(revised))
    assert body['output_schema']['properties']['statement_roles']['required']==[dest]
    assert 'disputed_items_not_evidence' not in body
    assert raw==original
    revised['conditions'][0]['status']='UNKNOWN'
    with pytest.raises(ValueError,match='OTHER_FIELDS'):
        roles.audit_request(q,revised,change)


@pytest.mark.parametrize('fault',['missing_vote','adverse_vote','wrong_quote','incomplete','unresolved',
                                   'keep','extra_field','stale','adverse_finding','correct'])
def test_full_review_is_mandatory_even_after_role_correction(fault):
    case,wire=fixture('DAG_JOINT')
    _insert(case,wire)
    calls=[]
    def call(req,stage):
        body=json.loads(req['user_prompt']);calls.append(stage)
        if stage=='joint_source_read':return wire
        if stage=='joint_source_audit':
            return _findings(graph,case,graph.inspect(case,wire),{'remaining.0','coverage'})
        if stage=='joint_source_read_retry1':
            assert list(body['output_schema']['properties']['updates']['properties'])==['remaining.0']
            updates={'remaining.0':{'role':'KEEP' if fault=='keep' else 'DATA_DESCRIPTION'}}
            if fault=='extra_field':updates['conditions']=[]
            return dict(binding='wrong' if fault=='stale' else body['repair_binding'],updates=updates)
        assert stage in ('joint_source_audit_retry1','joint_audit_format_retry_retry1')
        s=body['fields']['coverage']['candidate']
        path='material_notes.0'
        assert not s['remaining'] and s['material_notes'][0]['statement']==wire['remaining'][0]['statement']
        assert set(body['fields'])==set(graph.fields(s))
        a=_findings(graph,case,s,{path} if fault=='adverse_finding' else set())
        if fault!='missing_vote':
            vote={'adverse_vote':'SCIENTIFIC_RESTRICTION','unresolved':'UNRESOLVED'}
            a['statement_roles']={path:vote.get(fault,'DESCRIPTION_ONLY')}
        if fault=='wrong_quote':
            next(f for f in a['findings'] if f['field']==path)['evidence']=s['family']['evidence']
        if fault=='incomplete':a['findings'].pop()
        return a
    report=dict(version='test',draft={},draft_sha256=digest({}),checks=[])
    r=flow.prepare(case,report,call)
    e=r['joint_entry']
    assert not r['backend_called'] and not r['estimation_handoff_allowed']
    assert calls.count('joint_source_read_retry1')==1
    assert 'joint_source_format_retry' not in calls
    if fault=='correct':
        assert e['state']=='REVIEW_REQUIRED' and len(calls)==4
        assert e['attempts'][-1]['field_repair']['classification']['moved']=={'remaining.0':'material_notes.0'}
    else:
        assert e['state']=='READING_RECHECK_REQUIRED' and not r.get('condition_review')
        if fault in ('keep','extra_field','stale'):assert len(calls)==3
        if fault in ('wrong_quote','missing_vote','adverse_vote','unresolved','adverse_finding'):
            assert len(calls)==4 and e['attempts'][-1]['disputed_review']['findings']


@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED','NOT_ADOPTED','CONTRADICTED'])
def test_do_not_downgrade_refusal_or_uncertainty(status):
    case,wire=fixture('DAG_JOINT');_insert(case,wire)
    wire['remaining'][0]['status']=status
    s=graph.inspect(case,wire)
    a=_findings(graph,case,s,{'remaining.0','coverage'})
    assert roles.prepare(case,graph,wire,s,a) is None


@pytest.mark.parametrize('fault',['unrelated','different_evidence','known_code','mixed','stale'])
def test_no_claim_movement_on_unlocated_or_wider_error(fault):
    case,wire=fixture('DAG_JOINT');_insert(case,wire)
    if fault=='known_code':wire['remaining'][0]['code']='recursive_scm'
    s=graph.inspect(case,wire)
    a=_findings(graph,case,s,{'remaining.0','coverage'})
    if fault=='unrelated':a['findings']=[f for f in a['findings'] if f['field']!='coverage']
    if fault=='different_evidence':
        next(f for f in a['findings'] if f['field']=='remaining.0')['evidence']=s['family']['evidence']
    if fault=='mixed':next(f for f in a['findings'] if f['field']=='graph')['verdict']='READING_ERROR'
    if fault=='stale':a['binding']='unbound'
    assert roles.prepare(case,graph,wire,s,a) is None


def test_reachable_schema_keeps_recursive_dependencies_and_legacy_patch_is_type_strict():
    definitions={'one':{'anyOf':[{'$ref':'#/$defs/two'}]},'two':{'$ref':'#/$defs/one'},'unused':{}}
    assert set(fields._reachable_definitions({'a':{'$ref':'#/$defs/one'}}, definitions))=={'one','two'}
    assert fields._reachable_definitions({'a':{'$ref':'other'}},definitions)==definitions
    p=dict(candidate=dict(number=1,field='old'),paths=['field'])
    with pytest.raises(ValueError,match='UNREVIEWED_CHANGE'):
        fields.apply(p,dict(number=True,field='corrected'))


@pytest.mark.parametrize('history,contract', [
    ('RANDOMIZED','NETWORK_FINITE_POLICY'),('UNKNOWN','NETWORK_FINITE_POLICY'),
    ('SELF_SELECTED','NETWORK_OBSERVATIONAL_POLICY'),('OTHER',None)])
@pytest.mark.parametrize('arm',['draw_rule','reference_draw_rule'])
def test_conditional_plan_selection_is_separate_from_historical_assignment(history,contract,arm):
    from cfm_id_llm import network_existing_reading as policy, network_source_route as route
    from demo.tests.test_network_existing_entry import fixture as policy_fixture
    case,wire=policy_fixture(history=='SELF_SELECTED')
    ev=wire['target']['evidence']
    raw=dict(binding=route.binding(case),scientific_approval=False,**{
        k:dict(value=v,evidence=ev) for k,v in dict(single_question=True,
        target='RESPONSIVE_POLICY', assignment=history, mean_constraints='DECLARED',
        policy_information='FULL_ASSIGNMENT_INFORMATION').items()})
    scope=route.check(case,raw)
    assert route.select(scope)==contract
    if not contract:return
    t=wire['target']['value']
    if arm=='reference_draw_rule':
        t.update(quantity='DIFFERENCE',reference_components=deepcopy(t['components']))
    for misplaced in (None,'PRESPECIFIED_RANDOM','UNRESOLVED'):
        t[arm]=dict(value=misplaced,evidence=ev) if misplaced else None
        request=policy.audit_request(case,policy.inspect(case,wire))
        with pytest.raises(ValueError,match='RESPONSIVE_POLICY_SCOPE_MISMATCH'):
            route.scoped_audit(request,scope,None)
    t[arm]=dict(value='RESPONSIVE',evidence=ev)
    request=policy.audit_request(case,policy.inspect(case,wire))
    body=json.loads(route.scoped_audit(request,scope,None)['user_prompt'])
    assert body['reader_scope_to_verify']['target']==scope['target']
    assert 'target.value.'+arm in body['fields']
    scope['single_question']['value']=False
    assert route.select(scope) is None


@pytest.mark.parametrize('arm',['draw_rule','reference_draw_rule'])
@pytest.mark.parametrize('fault',[None,'design','rule','target','refusal','missing_citation',
                                  'unresolved','lottery','only_one','different_arm'])
def test_explain_a_method_limit_only_with_independent_support(arm,fault):
    from cfm_id import network_existing_entry as entry
    from cfm_id_llm import network_existing_reading as policy
    from demo.tests.test_network_existing_entry import fixture as policy_fixture
    case,wire=policy_fixture()
    _insert(case,wire)
    target=wire['target']['value']
    if arm=='reference_draw_rule':
        target.update(quantity='DIFFERENCE',reference_components=deepcopy(target['components']))
    text='The allocation changes with current demand.'
    case['sources'].append(dict(source_id='rule',kind='OTHER',text=text))
    target[arm]=dict(value={'unresolved':'UNRESOLVED','lottery':'PRESPECIFIED_RANDOM'}.get(fault,'RESPONSIVE'),
                     evidence=[dict(source_id='rule',quote=text)])
    if fault=='only_one':
        target[arm.replace('draw_rule','components')].pop()
    if fault=='different_arm':
        target['reference_draw_rule']=target.pop(arm)
        target['quantity']='MEAN'
        arm='reference_draw_rule'
    s=policy.inspect(case,wire)
    errors={'remaining.0','coverage'}
    if fault in ('design','rule','target','refusal'):
        errors.add({'rule':'target.value.'+arm,'refusal':'conditions.0'}.get(fault,fault))
    a=_findings(policy,case,s,errors)
    if fault=='missing_citation':
        next(f for f in a['findings'] if f['field']=='target.value.'+arm)['evidence']=s['family']['evidence']
    a=policy.check_audit(case,s,a)
    boundary=entry._policy_boundary(case,s,a) if roles.only_statement_errors(a) else None
    if fault is None:
        assert boundary[0]=='RESPONSIVE_POLICY_NOT_CONNECTED'
    else:
        assert not boundary
