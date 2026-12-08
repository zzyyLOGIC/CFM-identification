from copy import deepcopy
import json
import pytest
from cfm_id_llm import network_completeness_audit as audit


def fixture():
    text='连接在试验前固定。表中仅记录已收集到的关系。'
    case=dict(case_id='coverage',business_question='比较处理效果',sources=[dict(source_id='s',kind='OTHER',text=text)])
    s=dict(network=dict(value=dict(nodes=['A','B'],edges=[['A','B']],complete=True,undirected=True)))
    a=dict(findings=[dict(field='network',verdict='MATCH',reason='read rows',question=None,evidence=[])])
    scope=dict(basis='ROWS_ONLY',coverage_statement=None,evidence=[dict(source_id='s',quote=text)])
    return case,s,a,scope


def test_reading_all_rows_does_not_prove_network_complete():
    case,s,a,scope=fixture()
    checked=audit.check(case,s,deepcopy(a),audit.VERSION,scope,current=True)
    assert checked['findings'][0]['verdict']=='READING_ERROR'
    assert checked['findings'][0]['question'] is None
    s['network']['value']['complete']=None
    assert audit.check(case,s,a,audit.VERSION,scope,current=True)['findings'][0]['verdict']=='MATCH'


def test_declared_complete_scope_requires_an_actual_source_quote():
    case,s,a,scope=fixture()
    scope.update(basis='COMPLETE_DECLARED',coverage_statement='This network is complete')
    with pytest.raises(ValueError,match='MUST_QUOTE_SOURCE'):audit.check(case,s,a,audit.VERSION,scope,current=True)
    text='所有用于本题的关系都已列在此表中。';case['sources'][0]['text']=text
    scope.update(coverage_statement=text,evidence=[dict(source_id='s',quote=text)])
    assert audit.check(case,s,a,audit.VERSION,scope,current=True)['findings'][0]['verdict']=='MATCH'


def test_new_requests_require_the_decomposition_and_old_receipts_still_replay():
    case,s,a,scope=fixture()
    assert audit.check(case,s,a,None,None)==a
    with pytest.raises(ValueError,match='REQUIRED'):audit.check(case,s,a,None,None,current=True)
    req=dict(system_prompt='',user_prompt=json.dumps(dict(output_schema=dict(properties={},required=[]))))
    out=audit.augment(req,s);body=json.loads(out['user_prompt'])
    assert 'network_completeness' in body['output_schema']['required']
    assert audit.GUIDANCE in out['system_prompt']
