from copy import deepcopy
import time
from types import SimpleNamespace

import pytest
from cfm_id.run_feedback import summarize, binding, error_kind
from demo.backend.engine import Engine, Run
from cfm_id_llm.providers.base import ProviderError


@pytest.mark.parametrize('status,category', [
    ('NOT_ADOPTED','declined'), ('CONTRADICTED','conflict'), ('UNKNOWN','coverage')])
def test_iv_stop_preserves_reason_and_does_not_verify_draft(status, category):
    entry = dict(state='UNSUPPORTED', reason_code='IV_PREMISE_NOT_ADOPTED',
                 rejected_conditions=['exclusion_restriction'],
                 reading=dict(conditions=[dict(code='exclusion_restriction', status=status),
                                          dict(code='monotonicity_direction', status='CONTRADICTED')]))
    v = dict(stage='STOPPED', result=dict(joint_entry=entry, draft=dict(status='PARTIAL')))
    s = summarize(v, language='en')
    assert s['category'] == category and s['scientific_approval'] is False


@pytest.mark.parametrize('state,verified,kind',[
    ('POINT',True,'point'),('PARTIAL',True,'partial'),('NONIDENTIFIABLE',True,'nonid'),
    ('INCOMPATIBLE',True,'incompatible'),('POINT',False,'unverified'),
    ('NONIDENTIFIABLE',False,'unverified'),('UNSUPPORTED',False,'coverage'),
    ('READING_RECHECK_REQUIRED',False,'reading'),('NEEDS_INPUT',False,'missing'),
])
def test_outcomes_are_not_inferred_from_model_or_workflow_success(state,verified,kind):
    v=dict(stage='RESULT',result=dict(state=state,independent_replay=verified))
    before=deepcopy(v);s=summarize(v)
    assert s['category']==kind and v==before and s['scientific_approval'] is False


@pytest.mark.parametrize('error,kind',[
    ({'code':'HTTP_ERROR','http_status':401},'auth'),({'code':'HTTP_ERROR','http_status':429},'rate'),
    ({'code':'HTTP_ERROR','http_status':503},'service'),({'code':'TIMEOUT'},'timeout'),
    ({'code':'EXTERNAL_OUTCOME_UNKNOWN','provider_code':'TRANSPORT_ERROR'},'connection_lost'),
    ({'code':'AUTOMATIC_READING_LIMIT'},'budget'),
    ({'code':'INCOMPLETE_COMPLETION'},'truncated'),({'code':'ValueError','message':'LOCAL_API_CALL_LIMIT'},'budget'),
    ({'code':'BACKEND_VERSION_CHANGED'},'stale'),({'code':'ValueError','message':'secret/raw/provider/body'},'system'),
])
def test_typed_errors_never_become_missing_conditions(error,kind):
    s=summarize(dict(error=error,user_question={'items':['Do not show stale question']},result={'state':'NEEDS_INPUT'}))
    assert s['category']==kind and 'secret/raw' not in str(s)


def test_verified_result_survives_delivery_failure():
    s=summarize(dict(result=dict(state='POINT',independent_replay=True),estimate_receipt={'state':'DELIVERY_FAILED'}))
    assert s['outcome']['verified'] and s['category']=='handoff'


def test_downstream_failure_does_not_replace_the_id_conclusion():
    s=summarize(dict(stage='ESTIMATION',error={'code':'TIMEOUT'},
                     result=dict(state='POINT',independent_replay=True)))
    assert s['category']=='point' and s['progress']['downstream']
    s=summarize(dict(stage='IDENTIFICATION',failure_phase='joint_source_audit_timeout_retry',
                     error={'code':'TIMEOUT'}))
    assert s['progress']['label']=='复核读取结果' and s['category']=='timeout'


def test_declined_is_not_pending_and_reading_is_not_user_gap():
    for state,reason,kind in [('UNSUPPORTED','REVIEW_PREMISE_DECLINED','declined'),
                              ('READING_RECHECK_REQUIRED','SOURCE_REVIEW_DISAGREEMENT','reading')]:
        s=summarize(dict(result=dict(joint_entry=dict(state=state,reason_code=reason),clarification_questions=['old'])) )
        assert s['category']==kind


def test_actions_require_host_permission_and_busy_has_none():
    v=dict(busy=False,result={'state':'NEEDS_INPUT'})
    a=[dict(id='clarify',kind='focus'),dict(id='grant_scientific_approval',kind='server')]
    assert [x['id'] for x in summarize(v,actions=a)['actions']]==['clarify']
    assert not summarize(dict(v,busy=True),actions=a)['actions']
    assert 'More information' in summarize(v,language='en')['title']


def test_token_changes_with_materials_or_current_request():
    a={'id':'x','case':{'sources':[]},'events':[]}
    assert binding(a)!=binding(dict(a,case={'sources':[{'text':'new'}]}))
    assert binding(a)!=binding(dict(a,events=[{'message':'new phase'}]))


def wait(run):
    deadline=time.time()+5
    while run.busy and time.time()<deadline:time.sleep(.01)
    assert not run.busy


def test_direct_retry_reuses_completed_requests_and_reaudits_failed_step(tmp_path,monkeypatch):
    import demo.backend.engine as module
    calls=[]
    def generate(client,request,**kw):
        calls.append(request['user_prompt'])
        if request['user_prompt']=='audit' and calls.count('audit')<=2:
            raise ProviderError('timeout',code='TIMEOUT')
        return {'answer':request['user_prompt']}
    monkeypatch.setattr(module,'generate',generate)
    e=Engine(tmp_path,provider_factory=lambda **kw:SimpleNamespace(last_diagnostics={},api_key='test'))
    e.credential('u','openai','not-a-secret',settings={'model':'gpt-6.1-terra'})
    r=Run(owner='u',provider='openai',automatic_review=True,reading_mode='direct_verify',case={'business_question':'original','sources':[]})
    r.model_settings=deepcopy(e.connection_settings['u']);e.runs[r.id]=r
    def pipeline(case,call,**kw):
        draft=call(dict(system_prompt='same',user_prompt='draft'),'direct_draft')
        audit=call(dict(system_prompt='same',user_prompt='audit'),'joint_source_audit')
        return dict(draft=draft,audit=audit)
    monkeypatch.setattr(module.project,'direct_then_verify',pipeline)
    monkeypatch.setattr(e,'_finish_direct_verification',lambda run,value:setattr(run,'result',value))
    e.launch(r,e._direct_verify);wait(r)
    view=e.view('u',r.id)
    assert r.error['code']=='TIMEOUT' and view['can_retry_reading'] and calls==['draft','audit','audit']
    token=view['feedback']['binding']
    e.action('u',r.id,'retry_reading',{'feedback_binding':token});wait(r)
    assert calls==['draft','audit','audit','audit'] and not r.error and r.result['audit']['answer']=='audit'
    assert e.calls==4 and r.reviews=={}
    with pytest.raises(ValueError,match='STALE_RUN_ACTION'):
        e.action('u',r.id,'retry_reading',{'feedback_binding':token})


@pytest.mark.parametrize('failure',['TIMEOUT','INCOMPLETE_COMPLETION'])
def test_resume_reuses_successful_retry_without_redrafting(tmp_path,monkeypatch,failure):
    import demo.backend.engine as module
    calls=[]
    def generate(client,request,**kw):
        name=request['user_prompt'];calls.append(name)
        if name=='draft' and calls.count(name)==1:
            raise ProviderError('interrupted',code=failure,
                diagnostics={'finish_reason':'length'} if failure=='INCOMPLETE_COMPLETION' else {})
        if name=='audit' and calls.count(name)<=2:
            raise ProviderError('service unavailable',code='HTTP_ERROR',diagnostics={'http_status':503})
        return {'answer':name,'adoption':'NOT_ADOPTED'}
    monkeypatch.setattr(module,'generate',generate)
    e=Engine(tmp_path,provider_factory=lambda **kw:SimpleNamespace(last_diagnostics={},api_key='test'))
    e.credential('u','openai','not-a-secret',settings={'model':'gpt-6.1-terra'})
    r=Run(owner='u',provider='openai',automatic_review=True,reading_mode='direct_verify',case={'business_question':'original','sources':[]})
    r.model_settings=deepcopy(e.connection_settings['u']);e.runs[r.id]=r
    def pipeline(case,call,**kw):
        draft=call(dict(system_prompt='same',user_prompt='draft'),'direct_draft')
        audit=call(dict(system_prompt='same',user_prompt='audit'),'joint_source_audit')
        return dict(draft=draft,audit=audit)
    monkeypatch.setattr(module.project,'direct_then_verify',pipeline)
    monkeypatch.setattr(e,'_finish_direct_verification',lambda run,value:setattr(run,'result',value))
    e.launch(r,e._direct_verify);wait(r)
    for _ in range(2):
        if not r.error:break
        e.action('u',r.id,'retry_reading',{'feedback_binding':e.view('u',r.id)['feedback']['binding']});wait(r)
    assert calls==['draft','draft','audit','audit','audit']
    assert r.result['draft']=={'answer':'draft','adoption':'NOT_ADOPTED'}
    assert r.result['audit']['answer']=='audit' and r.reviews=={}
    request=dict(system_prompt='same',user_prompt='draft')
    original=e._request_cache_key(r,request,'direct_draft')
    assert original in r.model_response_cache
    assert e._request_cache_key(r,dict(request,user_prompt='changed'),'direct_draft')!=original
    assert e._request_cache_key(r,request,'joint_source_audit')!=original
    r.case['sources'].append({'text':'new source'})
    assert e._request_cache_key(r,request,'direct_draft')!=original


def test_retry_requires_real_checkpoint_and_unchanged_materials(tmp_path):
    e=Engine(tmp_path);r=Run(owner='u',automatic_review=True,review_kind='query',error={'code':'TIMEOUT'},case={'sources':[]})
    e.runs[r.id]=r
    assert not e.view('u',r.id)['can_retry_reading']
    r.failure_phase='direct_draft';r.direct_resume_binding=e._resume_binding(r);r.reading_checkpoint_active=True
    assert e.view('u',r.id)['can_retry_reading']
    r.case['sources'].append({'text':'changed'})
    assert not e.view('u',r.id)['can_retry_reading']
    with pytest.raises(ValueError,match='NO_RETRYABLE_READING'):e.action('u',r.id,'retry_reading',{})


def test_finished_reading_cannot_be_retried_for_a_later_execution_error(tmp_path):
    e=Engine(tmp_path);r=Run(owner='u',automatic_review=True,error={'code':'TIMEOUT'},case={'sources':[]})
    r.direct_resume_binding=e._resume_binding(r);r.failure_phase='joint_source_audit'
    assert not e._can_retry_reading(r)
    r.reading_checkpoint_active=True;r.error={'code':'RESULT_CERTIFICATE_MISMATCH'}
    assert not e._can_retry_reading(r)


def test_single_part_and_mixed_results_preserve_per_question_verification():
    parts=[{'state':'POINT','independent_replay':True}]
    single=summarize({'result':{'state':'BUNDLE_COMPLETE','independent_replay':True,'parts':parts}})
    assert single['category']=='point'
    mixed=summarize({'result':{'parts':parts+[{'state':'NEEDS_INPUT','independent_replay':False}]}})
    assert mixed['category']=='mixed' and mixed['outcome']['verified_parts']==1
