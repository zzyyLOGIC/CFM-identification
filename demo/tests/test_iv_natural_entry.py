from copy import deepcopy
import pytest
from cfm_id import iv_natural_entry as entry,joint_natural_entry as workflow,joint_query_exchange as exchange
from cfm_id_llm import iv_source_reading as reader
from cfm_id_llm.compact_study import digest

def action_audit():
    return dict(version='intervention-review/1',requested='参加',recorded='参加',
                record_ref='s#L1',proposed='参加',relation='SAME_ACTION',link_ref=None)

def fixture(kind='LATE'):
    text='适配器单元样例：总体、时期、实际参加培训、三项二元编码、八格总体表和全部采用条件。'
    case=dict(case_id='iv-source-test',business_question='培训参加的效果',sources=[dict(source_id='s',kind='OTHER',text=text)])
    ev=[dict(source_id='s',quote=text)];claim=lambda v:dict(value=v,evidence=ev)
    rows=[('1','0','0','0'),('3/4','0','1/8','1/8')]
    s=dict(family=claim('BINARY_IV'),study=claim(dict(population='本次参加研究的居民',period='半年后',context='同一批试点居民',instrument='收到培训邀请',treatment='实际参加培训',outcome='半年后是否就业',binary_coding={k:'1为是，0为否' for k in ('instrument','treatment','outcome')})),
        target=claim(dict(description='参加减未参加的就业概率差',kind=kind,treated=1,reference=0)),
        information=claim(dict(kind='EXACT_POPULATION_CONDITIONAL_LAW',cells=[dict(z=z,d=d,y=y,probability=rows[z][2*d+y]) for z in range(2) for d in range(2) for y in range(2)],complete=True,same_scope=True)),
        conditions=[dict(code=k,statement=k,status='ADOPTED',evidence=ev) for k in entry.LABELS],remaining=[],material_notes=[])
    return case,s

def prepared(case,s):
    s=reader.inspect(case,s);a=dict(binding=reader.binding(case,s),scientific_approval=False,
        findings=[dict(field=k,verdict='MATCH',reason='unit test fixture',question=None,evidence=v.get('evidence',[])) for k,v in reader.fields(s).items()])
    reader.check_audit(case,s,a)
    return entry.plan(case,workflow.base(dict(draft={},draft_sha256=digest({}),checks=[]),case,s,a))

def finish(case,s):
    r=prepared(case,s);sheet=r['condition_review']
    return entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={i['code']:'ADOPTED' for i in sheet['items']}))

@pytest.mark.parametrize('kind,state,value',[('LATE','POINT','1/2'),('ATE','PARTIAL',['1/8','7/8'])])
def test_reuse_original_iv_solver_and_replay(kind,state,value):
    case,s=fixture(kind);out=finish(case,s)
    assert out['joint_entry']['state']==state and out['independent_replay']
    assert out['joint_entry']['native_result']['certificate']['answer']['value']==value
    assert workflow.replay(case,out['draft'],out)
    packet=exchange.packet(case,out);receipt=exchange.check_packet(case['case_id'],packet)
    assert receipt['mode']=='REGISTER_CERTIFIED_FUNCTIONAL' and receipt['query_count']==0
    changed=deepcopy(out);changed['joint_entry']['reading']['information']['value']['cells'][0]['probability']='1/2'
    assert not workflow.replay(case,out['draft'],changed)

@pytest.mark.parametrize('kind,positive,complement', [
    ('LATE','1/2','-1/2'), ('ATE',['1/8','7/8'],['-7/8','-1/8'])])
def test_event_direction_is_separate_from_treatment_and_the_original_table(kind, positive, complement):
    case,s=fixture(kind)
    study=s['study']['value']
    study['binary_coding_complete']=dict(instrument=True,treatment=True,outcome=True)
    original=deepcopy(s['information'])
    for code,expected in ((1,positive),(0,complement)):
        study['binary_coding']['outcome']=f'{code}为是，{1-code}为否'
        study['outcome_event_code']=code
        current=reader.inspect_current(case,s)
        result=finish(case,current)
        assert result['joint_entry']['reading']['information']==original==s['information']
        certificate=result['proof']['certificate']
        assert certificate['outcome_indicator']==dict(file_value_for_event=code,event_value=1)
        assert certificate['answer']['value']==expected
        assert workflow.replay(case,result['draft'],result)
        bad=deepcopy(result)
        bad['joint_entry']['reading']['study']['value']['outcome_event_code']=1-code
        assert not workflow.replay(case,bad['draft'],bad)


def test_missing_code_and_unclassified_information_do_not_hide_one_another():
    case,s=fixture()
    case['response_language']='en'
    study=s['study']['value']
    study.update(binary_coding_complete=dict(instrument=True,treatment=True,outcome=False),
                 outcome_event_code=None)
    study['binary_coding']['outcome']='Meaning unknown'
    s['information']['value'].update(kind='OTHER',cells=[],complete=None)
    report=prepared(case,reader.inspect_current(case,s))
    assert set(entry.gaps(report))=={'study','information'}
    assert report['joint_entry']['state']=='NEEDS_INPUT' and not report['backend_called']
    study['outcome_event_code']=0
    with pytest.raises(ValueError,match='CODING_CONFLICT'):
        reader.inspect_current(case,s)
    study['outcome_event_code']=None
    next(c for c in s['conditions'] if c['code']=='exclusion_restriction')['status']='NOT_ADOPTED'
    stopped=prepared(case,s)
    assert stopped['joint_entry']['reason_code']=='IV_PREMISE_NOT_ADOPTED'
    assert not stopped.get('clarification_questions') and not stopped.get('proof')


def test_reverse_difference_keeps_requested_orientation():
    case,s=fixture('ATE');s['target']['value'].update(treated=0,reference=1)
    assert finish(case,s)['joint_entry']['native_result']['certificate']['answer']['value']==['-7/8','-1/8']


@pytest.mark.parametrize('kind',['ATE','LATE'])
@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED','NOT_ADOPTED'])
def test_inactive_first_stage_slot_is_not_an_extra_restriction(kind,status):
    case,s=fixture(kind);baseline=finish(case,s)
    s['conditions'].append(dict(code='positive_first_stage',statement='Positive population first stage',
        status=status,evidence=s['family']['evidence']))
    original=deepcopy(s);out=finish(case,s)
    assert s==original
    assert not out['clarification_questions']
    actual=deepcopy(out['joint_entry']['native_result'])
    expected=deepcopy(baseline['joint_entry']['native_result'])
    # The audit digest must change when a source declaration is added; all
    # mathematical evidence and the answer must remain identical.
    assert actual['certificate']['native'].pop('review_sha256')!=expected['certificate']['native'].pop('review_sha256')
    assert actual==expected
    assert workflow.replay(case,out['draft'],out)


def test_exact_late_positive_first_stage_is_checked_by_existing_solver():
    case,s=fixture()
    s['conditions'].append(dict(code='positive_first_stage',statement='Positive population first stage',
        status='ADOPTED',evidence=s['family']['evidence']))
    assert finish(case,s)['joint_entry']['state']=='POINT'
    for cell in s['information']['value']['cells']:
        cell['probability']='1' if (cell['d'],cell['y'])==(0,0) else '0'
    out=finish(case,s)
    assert out['joint_entry']['state']=='UNSUPPORTED'
    assert out['joint_entry']['reason_code']=='NO_POSITIVE_COMPLIER_MASS_LATE_UNDEFINED'
    assert not out['independent_replay']


@pytest.mark.parametrize('status',['UNKNOWN','UNDECIDED','NOT_ADOPTED'])
def test_sample_late_still_requires_population_relevance(status):
    case,s=fixture();s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],same_scope=True,jointly_observed=True)
    s['conditions'].append(dict(code='positive_first_stage',statement='Positive population first stage',
        status=status,evidence=s['family']['evidence']))
    out=prepared(case,s)
    if status=='NOT_ADOPTED':
        assert out['joint_entry']['reason_code']=='IV_POSITIVE_FIRST_STAGE_NOT_ADOPTED'
    else:
        assert out['joint_entry']['missing_fields']==['first_stage']
    assert not out['backend_called']


@pytest.mark.parametrize('kind,status',[('ATE','ADOPTED'),('ATE','CONTRADICTED'),('LATE','CONTRADICTED')])
def test_active_or_conflicting_first_stage_not_silently_dropped(kind,status):
    case,s=fixture(kind)
    s['conditions'].append(dict(code='positive_first_stage',statement='First-stage restriction',
        status=status,evidence=s['family']['evidence']))
    out=prepared(case,s)
    assert out['joint_entry']['reason_code']=='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED'
    assert not out['backend_called']

@pytest.mark.parametrize('code',['exclusion_restriction','instrument_independence','monotonicity_direction','no_interference'])
def test_declined_required_condition_stops_without_adoption(code):
    case,s=fixture();next(c for c in s['conditions'] if c['code']==code)['status']='NOT_ADOPTED'
    out=prepared(case,s)
    assert out['joint_entry']['state']=='UNSUPPORTED' and not out['clarification_questions'] and not out['backend_called']

def test_unknown_condition_asks_but_extra_condition_blocks():
    case,s=fixture();s['conditions'][1]['status']='UNKNOWN'
    out=prepared(case,s);assert out['joint_entry']['state']=='NEEDS_INPUT' and out['clarification_questions']
    s['conditions'][1]['status']='ADOPTED';s['remaining']=[dict(code='response_monotone',statement='培训对每个人都不降低就业结果',status='ADOPTED',evidence=s['family']['evidence'])]
    out=prepared(case,s);assert out['joint_entry']['reason_code']=='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED' and not out['backend_called']

def test_sample_is_not_converted_to_population_and_missing_cell_not_zero_filled():
    case,s=fixture();s['information']['value']['kind']='FINITE_SAMPLE'
    with pytest.raises(ValueError,match='SAMPLE_MUST_NOT_CONTAIN_POPULATION_CELLS'):prepared(case,s)
    s['information']['value']['kind']='EXACT_POPULATION_CONDITIONAL_LAW';s['information']['value']['cells'].pop()
    out=prepared(case,s);assert out['joint_entry']['state']=='NEEDS_INPUT' and not out['backend_called']

def test_pending_or_declined_current_review_never_executes():
    case,s=fixture();r=prepared(case,s);sheet=r['condition_review']
    decisions={i['code']:'ADOPTED' for i in sheet['items']};decisions['exclusion_restriction']='UNSURE'
    out=entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions=decisions))
    assert not out['backend_called'] and not out['independent_replay']


def test_sample_limitation_preserves_genuine_condition_question_and_decline():
    case,s=fixture();s['information']['value'].update(kind='FINITE_SAMPLE',cells=[],complete=None,same_scope=None)
    mono=next(c for c in s['conditions'] if c['code']=='monotonicity_direction')
    mono['status']='UNKNOWN'
    out=prepared(case,s)
    assert out['joint_entry']['state']=='NEEDS_INPUT'
    assert set(out['joint_entry']['missing_fields'])=={'information','conditions','first_stage'}
    assert 'input_limitations' not in out['joint_entry']
    assert not out['backend_called']
    mono['status']='NOT_ADOPTED';out=prepared(case,s)
    assert out['joint_entry']['reason_code']=='IV_PREMISE_NOT_ADOPTED'
    assert not out['clarification_questions'] and not out['backend_called']


def test_sample_limitation_does_not_hide_extra_adopted_restriction():
    case,s=fixture();s['information']['value'].update(kind='FINITE_SAMPLE',cells=[])
    s['remaining']=[dict(code='extra',statement='An additional outcome restriction',status='ADOPTED',evidence=s['family']['evidence'])]
    out=prepared(case,s)
    assert out['joint_entry']['reason_code']=='IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED'
    assert not out['backend_called']

def test_default_route_uses_source_reader_and_retains_original_answer(monkeypatch):
    from cfm_id import project
    case,s=fixture();draft=dict(verification_route='BINARY_IV',answer='model answer kept')
    monkeypatch.setattr('cfm_id.direct_verification.verify',lambda *a,**k:dict(draft=draft,decision='RETAINED'))
    monkeypatch.setattr(entry,'prepare',lambda original,r,call:dict(r,joint_entry={'operation':entry.OPERATION},fresh_source=original))
    out=project.direct_then_verify(case,lambda *a:draft,population_ate=True)
    assert out['draft']==draft and out['fresh_source']==case and out['joint_entry']['operation']==entry.OPERATION
