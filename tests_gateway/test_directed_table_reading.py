"""Generic table intake and reading boundaries; no empirical decisions or LLM calls."""
import base64
from copy import deepcopy
import json
import pytest
from cfm_id.directed_event_contract import REQUIRED
from cfm_id_llm.directed_table_files import load
from cfm_id_llm.directed_table_reading import CHECKS, compile_reading, read


def inputs():
    text='合成研究：六个网点分为三层，每层两个，分别等概率抽一个；比较各自受邀与未受邀，以及记录同伴至少一人受邀与无人受邀。均在全部六点等权平均，其余安排按原设计。source引用target，记录关系在安排前固定。采用全安排随机化、一致性、有限均值和原分配概率，无额外限制。'
    files=[('data.csv','table_data','node,block,quota,z,y\n001,x,1,1,1\n002,x,1,0,0\n003,y,1,1,0\n004,y,1,0,1\n005,z,1,1,1\n006,z,1,0,0\n'),
           ('edges.csv','network_edges','source,target\n001,002\n002,003\n003,004\n004,005\n005,006\n006,001\n'),('notes.md','document',text)]
    material=load(dict(question=text,synthetic=True,files=[dict(name=n,role=r,content=base64.b64encode(s.encode()).decode()) for n,r,s in files],
        network=dict(kind='DIRECTED',description='source引用target，按记录定义事件。',completeness='RECORDED_EVENT'),
        table_mapping=dict(id_column='node',treatment_column='z',outcome_column='y',treated_value='1',untreated_value='0',outcome='合成二元结果',outcome_kind='BINARY')))
    ev=[dict(source_id='att_01',quote=text)]
    candidate=dict(version='directed-table-reading/1',state='READY',answer=dict(text='合成结果',formula=''),
        design=dict(context_column=None,strata_columns=['block'],quota_column='quota',quota_rules=[],allocation='UNIFORM_FIXED_QUOTA',evidence=ev),
        references=dict(orientation='SOURCE_TO_TARGET',recorded_event_explicit=True,evidence=ev),
        targets=[dict(id=k,label=k,kind=kind,population={'mode':'ALL'},averaging='ORIGINAL_DESIGN',weighting='EQUAL_PERSON',first=1,second=0,evidence=ev) for k,kind in [('own','OWN_INVITATION'),('peer','ANY_NOMINATED_INVITED')]],
        premises={k:dict(state='ASSUMED_FOR_THEOREM',scope='FULL_SOURCE_EXPERIMENT',explanation='Explicit synthetic premise',evidence=ev) for k in REQUIRED},
        additional_constraints=[],questions=[],unsupported_reason='')
    return material,candidate


def audit(verdict='PASS',**changes):
    return dict(verdict=verdict,checks={k:'CORRECT' for k in CHECKS},issues=[],questions=[],**changes)


def test_file_identifiers_direction_and_native_outputs():
    m,c=inputs();spec=compile_reading(m,c)
    assert spec['study']['node_order']==['001','002','003','004','005','006']
    assert spec['study']['references']['001']==['002']
    from cfm_id.directed_event_contract import DirectedEventProblem
    from cfm_id.directed_event_solver import derive
    from cfm_id.directed_event_verify import replay
    p=DirectedEventProblem.model_validate(spec);result=derive(p)
    assert result['status']=='CONDITIONAL_POINT'
    replay(result['certificate'],p)
    c['references']['orientation']='TARGET_TO_SOURCE'
    assert compile_reading(m,c)['study']['references']['001']==['006']


@pytest.mark.parametrize('change,message',[
    ('quota','实际处理'),('extra','EXTRA_CONSTRAINT'),('scope','范围'),('unresolved','追问'),('unknown_field','未登记'),('made_up_quote','不存在')])
def test_malformed_or_unhandled_information_never_executes(change,message):
    m,c=inputs()
    if change=='quota':
        for row in m['data'].values():row['quota']='2'
    if change=='extra':c['additional_constraints']=[dict(text='额外等式',state='ADOPTED',evidence=c['design']['evidence'])]
    if change=='scope':c['premises'][REQUIRED[0]]['scope']='PARTIAL_OR_UNKNOWN'
    if change=='unresolved':c['premises'][REQUIRED[0]]['state']='UNRESOLVED'
    if change=='unknown_field':c['targets'][0]['subgroup_override']='would be silently lost'
    if change=='made_up_quote':c['design']['evidence']=[dict(source_id='att_01',quote='原文没有这个句子。')]
    with pytest.raises(ValueError,match=message):compile_reading(m,c)


def test_explicit_refusal_is_preserved_for_existing_native_block():
    m,c=inputs();c['premises'][REQUIRED[0]]['state']='REJECTED'
    assert compile_reading(m,c)['premises'][REQUIRED[0]]['state']=='REJECTED'


def test_true_missing_information_is_one_question_not_automatic_repair():
    m,c=inputs();c.update(state='NEEDS_INPUT',questions=['抽签怎样选人？'])
    a=audit('MISSING');a['questions']=c['questions']
    calls=[];answers=iter([c,a])
    def generate(**kwargs):calls.append(kwargs);return next(answers)
    result=read(m,generate)
    assert result['state']=='NEEDS_INPUT' and len(calls)==2
    assert not any(key in json.loads(calls[0]['user_prompt'])['material'] for key in ('data','records','pairs'))


def test_model_misread_gets_one_bounded_repair_not_a_user_question():
    m,c=inputs();bad=deepcopy(c);bad['references']['orientation']='UNKNOWN'
    a=audit('MISREAD');a['checks']['direction_and_recorded_scope']='INCORRECT';a['issues']=['原文明确source引用target。']
    answers=iter([bad,a,c,audit()]);calls=[]
    def generate(**kwargs):calls.append(kwargs);return next(answers)
    result=read(m,generate)
    assert result['state']=='READY' and len(calls)==4
    assert 'scientific_approval' not in result


def test_no_success_after_repeated_misread():
    m,c=inputs();c['references']['orientation']='UNKNOWN'
    a=audit('MISREAD');a['checks']['direction_and_recorded_scope']='INCORRECT'
    answers=iter([c,a,c,a]);result=read(m,lambda **kw:next(answers))
    assert result['state']=='READING_ERROR' and 'questions' not in result


def test_combined_own_and_reference_filters_preserve_native_explicit_members():
    m,c=inputs()
    atom=lambda column,op,value:dict(column=column,op=op,value=value)
    c['targets'][0]['population']=dict(mode='FILTER',filter={'all':[
        atom('block','IN',['x','y']),{'not':atom('node','EQ','002')}]})
    c['targets'][1]['population']=dict(mode='HAS_REFERENCE',
        member_filter={'any':[atom('block','EQ','x'),atom('block','EQ','z')]},
        filter=atom('node','GE','003'))
    spec=compile_reading(m,c)
    assert spec['study']['targets'][0]['members']==['001','003','004']
    assert spec['study']['targets'][1]['members']==['002','005']
    from cfm_id.directed_event_contract import DirectedEventProblem
    from cfm_id.directed_event_solver import derive
    from cfm_id.directed_event_verify import replay
    problem=DirectedEventProblem.model_validate(spec)
    replay(derive(problem)['certificate'],problem)


@pytest.mark.parametrize('predicate',[
    {'any':[{'column':'block','op':'EQ','value':'x'},{'column':'missing','op':'EQ','value':'x'}]},
    {'column':'z','op':'EQ','value':'1'},
    {'column':'y','op':'GT','value':'0'},
    {'not':{'column':'block','op':'EQ','value':'x'},'ignored':True},
    {'all':[]},
])
def test_filters_never_ignore_unknown_or_posttreatment_conditions(predicate):
    m,c=inputs();c['targets'][0]['population']=dict(mode='FILTER',filter=predicate)
    with pytest.raises(ValueError):compile_reading(m,c)
