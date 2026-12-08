from types import SimpleNamespace
import pytest
from cfm_id_llm.record_files import read_records


def data(tmp_path):
    path=tmp_path/'measurements.csv';path.write_text('id,t,y\nA,1,0.4\nB,0,0.7\n','utf8')
    mapping=dict(id_column='id',treatment_column='t',outcome_column='y',feature_columns=[],
        treated_value='1',untreated_value='0',treatment='工具使用',outcome='结果比例',context='本次试验',
        outcome_kind='CONTINUOUS',observation_scheme='本期两位对象的记录')
    return path,mapping


def test_table_without_covariates_or_relations_does_not_invent_either(tmp_path):
    path,m=data(tmp_path);tables=[];r=read_records(path,m,None,shared_tables=tables)
    assert r['schema']['feature_names']==[] and r['inventory']['feature_count']==0
    assert r['schema']['node_ids']==['A','B'] and r['manifest']['network_reference'] is None
    assert r['inventory']['relation_information']=='NOT_SUPPLIED'
    assert [x[2] for x in r['rows']]==[[],[]]
    assert r['manifest']['scientific_approval'] is False and len(tables)==1


def test_supplied_network_still_controls_order_and_coverage(tmp_path):
    path,m=data(tmp_path);net=SimpleNamespace(nodes=('B','A'),token='original-network')
    r=read_records(path,m,net)
    assert r['manifest']['node_order']==['B','A']
    assert r['manifest']['network_reference']=='original-network'
    assert [x[3] for x in r['rows']]==[.7,.4]
    assert 'relation_information' not in r['inventory']
    with pytest.raises(ValueError,match='编号集合'):read_records(path,m,SimpleNamespace(nodes=('A','C'),token='other'))


@pytest.mark.parametrize('bad',['duplicate_id','duplicate_column','unknown_treatment','nonfinite'])
def test_optional_inputs_do_not_relax_record_validation(tmp_path,bad):
    path,m=data(tmp_path)
    if bad=='duplicate_id':path.write_text('id,t,y\nA,1,0.4\nA,0,0.7\n','utf8')
    elif bad=='duplicate_column':m['feature_columns']=['y']
    elif bad=='unknown_treatment':path.write_text('id,t,y\nA,2,0.4\nB,0,0.7\n','utf8')
    else:path.write_text('id,t,y\nA,1,nan\nB,0,0.7\n','utf8')
    with pytest.raises(ValueError):read_records(path,m,None)
