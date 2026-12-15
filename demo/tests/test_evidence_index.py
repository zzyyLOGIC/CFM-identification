"""Lossless study evidence transport, independent of the shape of a business case."""
from copy import deepcopy
import json
import re
from types import SimpleNamespace

import pytest
from cfm_id_llm import evidence_index as files, joint_reading, source_packet
from cfm_id_llm.shared_materials import table_source


def material(n=70):
    ids = [f'P{i:04d}' for i in range(n)]
    edges = [(x, ids[(i + 2) % n]) for i, x in enumerate(ids)]
    tables = [table_source('shared_roster', 'list', ['id'], [[x] for x in ids]),
              table_source('shared_edges', 'links', ['from','to'], edges),
              table_source('shared_observations', 'data', ['id','arm','obs','extra'],
                           [(x,i%2,i/1000,'keep') for i,x in enumerate(ids)])]
    idx = files.EvidenceIndex.build(tables, SimpleNamespace(nodes=ids, edges=edges))
    case = dict(sources=tables, business_question='A user question')
    catalog = joint_reading.sources(case)
    candidate = dict(network=dict(value=dict(nodes=ids,edges=list(map(list,edges)))),
                     sample=dict(value=ids[::-1], evidence=[dict(
                         source_id='shared_observations#L3',quote=catalog['shared_observations#L3'])]))
    support = [dict(node=x,own=1,exposure=e) for x in ids for e in (0,1,2,4,7,8)]
    defs = dict(Citation=dict(properties=dict(source_id=dict(type='string',enum=sorted(
        k for k in catalog if '#L' in k)))), Restricted=dict(properties=dict(
            source_id=dict(type='string',enum=['shared_roster#L1']))))
    body = dict(source_catalog=catalog,output_schema={'$defs':defs},
                fields=dict(coverage=dict(candidate=candidate),network=deepcopy(candidate['network'])),
                computed_support_by_field=dict(values=support), input_binding='original')
    return idx, case, body


def encode(idx, body, stage='joint_source_audit'):
    raw = dict(user_prompt=json.dumps(body,ensure_ascii=False),system_prompt='Read all evidence.')
    before = deepcopy(raw)
    packed = source_packet.compact_request(raw,stage,file_index=idx)
    assert raw == before
    wire = json.loads(packed['user_prompt'])
    assert source_packet._restore(wire) == body
    return wire, packed


def test_tables_addressable_original_positions_and_sparse_support():
    idx, case, body = material()
    wire, packed = encode(idx,body)
    assert files.INDEX in wire
    assert wire['computed_support_by_field']['values'][files.SUPPORT][:3] == [
        ['P0000',1,0,2],['P0000',1,4,4],['P0000',1,7,8]]
    assert 'shared_observations#L3' in wire['source_catalog']
    assert 'shared_observations#L4' not in wire['source_catalog']
    assert wire['source_catalog']['shared_observations'].splitlines()[3].endswith('0.002,keep')
    assert wire['fields']['coverage']['candidate']['network']['value']['edges']=={files.EDGES:'shared_edges'}
    assert wire['fields']['coverage']['candidate']['sample']['value'][0] == 'P0069'
    assert 'original' == wire['input_binding']
    assert len(packed['user_prompt']) < len(json.dumps(body))*.55
    defs = wire['output_schema']['$defs']
    assert defs['Restricted'] == body['output_schema']['$defs']['Restricted']
    alternatives = defs['Citation']['properties']['source_id']['anyOf']
    ids = body['output_schema']['$defs']['Citation']['properties']['source_id']['enum']
    for key in ids+['shared_edges#L0','shared_edges#L8\n','shared_edges#L72','shared_roster#L02',
                    'shared_observations#L3x','shared_edges','xshared_edges#L3','question#L3']:
        assert any(key in x['enum'] if 'enum' in x else re.search(x['pattern'],key) is not None
                   for x in alternatives) == (key in ids)
    alternatives.append({'pattern':'.*'})
    with pytest.raises(ValueError,match='FILE_LINE_SCHEMA_CHANGED'):
        source_packet._restore(wire)


@pytest.mark.parametrize('n',[1,9,10,11,25,99,100,101,234,1000,1999,10000])
def test_id_range_is_exact(n):
    rx=re.compile(files._range_pattern(n))
    assert all(bool(rx.fullmatch(str(i))) == (1<=i<=n) for i in range(n+5))
    assert not rx.fullmatch('01') and not rx.fullmatch('-1')


def test_evidence_index_is_not_global_or_a_source_of_new_rows():
    idx, case, body = material()
    original = joint_reading.sources(case)
    with files.use(idx):
        assert joint_reading.sources(case) == original
        changed = deepcopy(case)
        changed['sources'][0]['text'] = 'replacement\nnew'
        assert joint_reading.sources(changed)['shared_roster#L2']=='new'
        changed['sources'].append(dict(source_id='shared_edges#L2', text='duplicate'))
        with pytest.raises(ValueError,match='COLLISION'):
            joint_reading.sources(changed)
        with files.use(None):
            assert not files.current_tables(joint_reading.original_sources(case))
        assert len(files.current_tables(joint_reading.original_sources(case)))==3
    assert not files.current_tables(joint_reading.original_sources(case))
    assert not files.EvidenceIndex.build([]).tables
    body['source_catalog'].pop('shared_observations#L4')
    wire,_ = encode(idx,body)
    assert 'shared_observations' not in wire[files.INDEX]
    assert 'shared_observations#L4' not in wire['source_catalog']


def test_never_borrow_nodes_or_links_or_change_the_draft():
    idx,_,body=material()
    candidate=body['fields']['coverage']['candidate']['network']['value']
    candidate['nodes'].reverse()
    candidate['edges'][0].reverse()
    wire,_=encode(idx,body)
    assert wire['fields']['coverage']['candidate']['network']['value']==candidate
    wire,_=encode(idx,body,'direct_draft')
    assert wire==body
    body['source_catalog']['question']=files.NODES
    wire,_=encode(idx,body)
    assert wire==body


def test_smaller_packet_wins_and_quoted_cells_keep_verbatim_sources():
    idx,_,body=material(3)
    _,plain=encode(None,body)
    _,packed=encode(idx,body)
    assert sum(map(len,packed.values()))<=sum(map(len,plain.values()))
    document=table_source('shared_observations','text',['name'],[['A\nB'],['C']])
    assert files.EvidenceIndex.build([document]).tables==()


def test_short_candidate_does_not_inflate_an_already_indexed_request():
    idx,_,body=material()
    rows=[dict(node='N',own=0,exposure=e) for e in (0,1,3,5,7,9,11,13)]
    body['candidate']=dict(operator='NODE_ARM_MEANS',arm_cells=rows)
    wire,request=encode(idx,body,'joint_gap_review')
    assert files.INDEX in wire and wire['candidate']==body['candidate']
    assert files.ARM_GUIDE not in request['system_prompt']


@pytest.mark.parametrize('stage,key', [
    ('joint_gap_review','candidate'), ('joint_audit_question_review_retry1','gaps'),
    ('joint_network_update_read','prior_context_not_evidence'),
    ('joint_source_read_retry1','previous_candidate_not_evidence')])
@pytest.mark.parametrize('indexed',[True,False])
def test_candidate_cells_keep_claim_role_order_holes_and_duplicates(stage,key,indexed):
    idx,_,body=material(30)
    cells=[dict(exposure=n,own=a,node=node) for node in ['first','second','third']
           for a in [1,0] for n in [4,5,5,8,9,10,12,0,1,2,3,4,5,6]]
    v=dict(operator='NODE_ARM_MEANS',arm_cells=cells)
    body[key]=dict(previous_information=[dict(value=v)])
    wire,packet=encode(idx if indexed else None,body,stage)
    packed=wire[key]['previous_information'][0]['value']['arm_cells']
    assert packed[files.ARM_CELLS][:5]==[['first',1,4,5],['first',1,5,5],
        ['first',1,8,10],['first',1,12,12],['first',1,0,6]]
    assert files.ARM_GUIDE in packet['system_prompt']
    assert files.SUPPORT not in packed
    assert files.ARM_CELLS not in json.dumps(wire['output_schema'])


@pytest.mark.parametrize('fault',['value','bool','other_operator','marker','order'])
def test_candidate_encoding_never_abstracts_values_or_invents_states(fault):
    idx,_,body=material()
    rows=deepcopy(body['computed_support_by_field']['values'])
    claim=dict(operator='NODE_ARM_MEANS',arm_cells=rows)
    if fault=='value':rows[0]['mean']='1/3'
    if fault=='bool':rows[0]['own']=True
    if fault=='other_operator':claim['operator']='FINITE_SAMPLE'
    if fault=='marker':body['source_catalog']['question']=files.ARM_CELLS
    if fault=='order':rows.sort(key=lambda r:r['exposure'])
    body['candidate']=dict(information=[dict(value=claim)])
    wire,_=encode(idx,body,'joint_gap_review')
    assert wire['candidate']==body['candidate']
    assert encode(idx,body,'direct_draft')[0]==body
