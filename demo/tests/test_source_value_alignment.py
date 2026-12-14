"""The model describes source facts. Code preserves labels and combines scope axes."""
from copy import deepcopy
import json
from itertools import product

import pytest
from cfm_id_llm import joint_reading, local_bundle_reading, network_existing_reading, target_data_scope
from demo.tests.policy_fixtures import fixture as policy
from demo.tests.test_local_bundle_entry import fixture as local
from demo.tests.test_joint_natural_entry import fixture as joint


@pytest.mark.parametrize('route',['local','observed','randomized'])
@pytest.mark.parametrize('codes',[
    [],[('0','enabled'),('1','disabled')],[('yes','used')],[('0','未开通'),('1','开通')]])
def test_codes_are_verbatim_and_change_no_other_field(tmp_path,route,codes):
    if route=='local':
        case,_,_,s=local(tmp_path)
        reader=local_bundle_reading
    else:
        case,s=policy(route=='observed')
        reader=network_existing_reading
    body=json.loads(reader.request(case)['user_prompt'])
    definitions=body['output_schema']['$defs']
    assert set(definitions['RecordedAction']['required'])=={'action','codes'}
    assert definitions['Study']['properties']['treatment']['$ref'].endswith('/RecordedAction')
    previous=reader.inspect(case,s)
    s['study']['value']['treatment']=dict(action='Activation',codes=[dict(code=c,meaning=m) for c,m in codes])
    original=deepcopy(s)
    obtained=reader.inspect(case,s)
    assert original==s and reader.inspect(case,obtained)==obtained
    previous['study']['value']['treatment']='Activation'+(' ('+', '.join(c+' = '+m for c,m in codes)+')' if codes else '')
    assert obtained==previous
    audit=json.loads(reader.audit_request(case,obtained)['user_prompt'])
    assert 'reversals' in audit['reading_contract']


@pytest.mark.parametrize('rows',[[('0','on'),('0','off')],[('1','')],[(' ','opened')]])
def test_do_not_choose_or_fill_a_label(rows):
    case,s=policy()
    s['study']['value']['treatment']=dict(action='A',codes=[dict(code=c,meaning=m) for c,m in rows])
    with pytest.raises(ValueError):
        network_existing_reading.inspect(case,s)


@pytest.mark.parametrize('family,key',[('DAG_JOINT','dag_information'),('NETWORK_JOINT_MEANS','mean_information')])
def test_reader_and_auditor_share_reduction_without_sharing_decisions(family,key):
    case,s=joint(family)
    schema=json.loads(joint_reading.request(case)['user_prompt'])['output_schema']
    axes=schema['$defs']['Dimensions']['properties']
    assert set(axes)=={'population','outcome','period','setting'}
    for sequence in product(*(d['enum'] for d in axes.values())):
        annotated=dict(zip(axes,sequence))
        s[key]['value']['matches_target']=annotated
        result,trace=target_data_scope.project(s)
        answer=result[key]['value']['matches_target']
        expected=None if 'CONFLICT' in sequence else False if 'DIFFERENT' in sequence else None if 'UNKNOWN' in sequence else True
        assert answer is expected and answer is target_data_scope.decision(annotated)
        assert trace[0]['dimensions']==annotated and trace[0]['canonical'] is expected
        assert s[key]['value']['matches_target']==annotated
        assert joint_reading.inspect(case,s)==joint_reading.inspect(case,result)
        assert joint_reading.wire_normalizations(result)==[]
    s[key]['value']['matches_target']={'population':'SAME_GROUP'}
    with pytest.raises(ValueError):
        joint_reading.inspect(case,s)
