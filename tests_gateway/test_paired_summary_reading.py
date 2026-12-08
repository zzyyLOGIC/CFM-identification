"""Boundary checks; live natural-language acceptance is recorded separately."""
import base64
from copy import deepcopy
import pytest
from cfm_id_llm.paired_summary_reading import load,compile_reading,read,CHECKS,PREMISES


@pytest.fixture
def payload():
    return dict(question='比较全表两组网络，方案一减方案二，每对等权。',synthetic=True,
        table_mapping=dict(layout='PAIRED_SUMMARIES',pair_column='pair',first_outcome_column='a',second_outcome_column='b',first_policy='方案一',second_policy='方案二',outcome='网络参与比例，取值0到1'),
        study_fields=dict(design='各对内按原方案随机分配参与者；配对等权，按原分配平均。',data='比例结果按定义在0到1，不是总体已知均值。',conditions='本次全范围采用均值可比性、一致性和不同网络之间互不影响。'),
        files=[dict(name='records.csv',role='table_data',content=base64.b64encode(b'pair,a,b\np,0.6,0.2\nq,0.4,0.3\n').decode())])


def candidate(m):
    def e(key):return [dict(source_id=key,quote=next(s['text'] for s in m['sources'] if s['source_id']==key))]
    return dict(state='READY',answer={'text':'条件下比较均值','formula':'m_1-m_0'},
        target=dict(unit='NETWORK_PROCESS',population='ALL_TABLE_PAIRS',weighting='EQUAL_PAIRS',direction='FIRST_MINUS_SECOND',evidence=e('question')),
        design=dict(description='原分配平均',evidence=e('form_design')),bounded_proportion=dict(lower=0,upper=1,evidence=e('form_data')),
        premises={k:dict(state='ASSUMED_FOR_THEOREM',scope='FULL_STUDY',explanation=k,evidence=e('form_conditions')) for k in PREMISES},additional_constraints=[],questions=[],unsupported_reason='')


def test_pairs_are_local_finite_sample_not_people(payload):
    m=load(payload); c=candidate(m); assert compile_reading(m,c)
    assert len(m['records'])==2 and m['records'][0]['first']=='3/5'
    assert m['metadata']['data_role']=='FINITE_SAMPLE'
    assert m['metadata']['networks']==4


@pytest.mark.parametrize('field,value',[('weighting','PEOPLE_WEIGHTED'),('direction','SECOND_MINUS_FIRST'),('population','SELECTED_PAIRS')])
def test_outside_target_never_silently_coerced(payload,field,value):
    m=load(payload);c=candidate(m);c['target'][field]=value
    with pytest.raises(ValueError):compile_reading(m,c)


@pytest.mark.parametrize('key',PREMISES)
def test_scope_cannot_expand(payload,key):
    m=load(payload);c=candidate(m);c['premises'][key]['scope']='PARTIAL_OR_UNKNOWN'
    with pytest.raises(ValueError,match='范围|覆盖'):compile_reading(m,c)


def test_extra_constraint_cannot_disappear(payload):
    m=load(payload);c=candidate(m);c['additional_constraints']=[dict(text='限制',state='ADOPTED',evidence=c['target']['evidence'])]
    with pytest.raises(ValueError,match='额外条件'):compile_reading(m,c)


def test_refusal_retained_only_comparability_has_bound_route(payload):
    m=load(payload);c=candidate(m);c['premises']['mean_comparability']['state']='REJECTED'
    assert compile_reading(m,c)['premises']['mean_comparability']['state']=='REJECTED'
    c['premises']['separate_networks']['state']='REJECTED'
    with pytest.raises(ValueError,match='拒绝'):compile_reading(m,c)


@pytest.mark.parametrize('raw',[b'pair,a,b\np,.2,.3\np,.3,.1\n',b'pair,a,b\np,.2,\nq,.3,.2\n',b'pair,a,b\np,60,20\nq,40,30\n'])
def test_duplicate_missing_or_percent_not_repaired(payload,raw):
    payload['files'][0]['content']=base64.b64encode(raw).decode()
    with pytest.raises(ValueError):load(payload)


def test_unuploaded_quote_rejected(payload):
    m=load(payload);c=candidate(m);c['premises']['consistency']['evidence'][0]['quote']='模型自己添加的科学条件'
    with pytest.raises(ValueError,match='不存在'):compile_reading(m,c)


def test_reading_repair_not_approval(payload):
    m=load(payload);good=candidate(m);bad=deepcopy(good);bad['target']['direction']='SECOND_MINUS_FIRST'
    fail=dict(verdict='MISREAD',checks={k:'INCORRECT' for k in CHECKS},issues=['方向读反'],questions=[])
    passed=dict(verdict='PASS',checks={k:'CORRECT' for k in CHECKS},issues=[],questions=[])
    replies=iter([bad,fail,good,passed]);result=read(m,lambda **_:next(replies))
    assert result['state']=='READY' and len(result['attempts'])==2
    assert 'scientific_approval' not in result


def long_payload(payload,raw=b'pair,arm,value\np,C,.6\nq,R,.3\np,R,.2\nq,C,.4\n'):
    p=deepcopy(payload);m=p['table_mapping']
    del m['first_outcome_column'],m['second_outcome_column']
    m.update(layout='PAIRED_SUMMARIES_LONG',arm_column='arm',outcome_column='value',first_value='C',second_value='R')
    p['files'][0]['content']=base64.b64encode(raw).decode()
    return p


def test_long_form_and_wide_form_preserve_the_same_pairs(payload):
    wide=load(payload);long=load(long_payload(payload))
    assert wide['records']==long['records']
    assert long['metadata']['file_rows']==4 and long['metadata']['pairs']==2
    assert compile_reading(long,candidate(long))


@pytest.mark.parametrize('raw',[
    b'pair,arm,value\np,C,.6\np,R,.2\nq,C,.4\n',
    b'pair,arm,value\np,C,.6\np,C,.2\nq,R,.4\n',
    b'pair,arm,value\np,C,.6\np,R,.2\nq,other,.4\n',
    b'pair,arm,value\np,C,.6\np,R,\nq,C,.4\nq,R,.3\n',
])
def test_long_form_missing_duplicate_extra_arm_not_coerced(payload,raw):
    with pytest.raises(ValueError):load(long_payload(payload,raw))
