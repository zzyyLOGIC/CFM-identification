from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import pytest
from cfm_id import directed_local_contract as directed,local_bundle_entry as entry,joint_natural_entry as flow,joint_query_exchange as exchange
from test_local_bundle_entry import fixture,planned,approved


def directed_fixture(tmp_path):
    case,draft,table,s=fixture(tmp_path);nodes=s['network']['value']['nodes']
    edges=[[nodes[i],nodes[(i+1)%len(nodes)]] for i in range(len(nodes))]
    s['network']['value'].update(edges=edges,undirected=False,edge_orientation='SOURCE_TO_RECEIVER',exposure_reference_direction='INCOMING')
    s['design']['value']['propensities']={n:str(F(i+1,len(nodes)+1)) for i,n in enumerate(nodes)}
    return case,draft,s


def test_directed_source_and_conditional_targets_keep_weights_and_replay(tmp_path):
    case,draft,s=directed_fixture(tmp_path);p=planned(case,draft,s);review=approved(p)
    r=entry.complete(case,p,review)
    assert r['joint_entry']['state']=='BUNDLE_COMPLETE' and flow.replay(case,draft,r)
    packet=exchange.packet(case,r)
    assert exchange.check_packet(case['case_id'],packet)['target_count']==2
    for part in r['joint_entry']['parts']:
        cert=part['native_evidence']['directed_certificate']
        assert directed.verify(cert,r['joint_entry']['reading'],part['target'],review)
        assert cert['reference_nodes'][s['network']['value']['nodes'][0]]==[s['network']['value']['nodes'][-1]]


@pytest.mark.parametrize('direction',['INCOMING','OUTGOING'])
@pytest.mark.parametrize('group',['any_treated_neighbor','exact_treated_neighbor_count','strict_majority_ties_low','three_level_treated_neighbor_fraction'])
def test_existing_support_kernels_match_directed_enumeration(tmp_path,direction,group):
    _,_,s=directed_fixture(tmp_path);net=s['network']['value'];nodes=net['nodes']
    net['edges'].append([nodes[0],nodes[2]])
    net['exposure_reference_direction']=direction;s['exposure']['value']['grouping']=group
    t=s['targets'][0]['value']
    if group=='three_level_treated_neighbor_fraction':
        t['first']['exposure']=2;t['second']['exposure']=2
    refs,terms,support=directed.geometry(s,t)
    probabilities=s['design']['value']['propensities']
    from pfn_pipeline.identification_observational_r3 import _manual_exposure_classify_v26
    for term,claimed in zip(terms,support):
        answer=F(0)
        for z in product((0,1),repeat=len(nodes)):
            row=dict(zip(nodes,z));n=term['node_id']
            if row[n]!=term['own_treatment']:continue
            if _manual_exposure_classify_v26(sum(row[v] for v in refs[n]),len(refs[n]),group)!=term['exposure_state']:continue
            mass=F(1)
            for v in nodes:mass*=F(probabilities[v]) if row[v] else 1-F(probabilities[v])
            answer+=mass
        assert F(claimed)==answer


def test_unknown_direction_and_declined_conditions_do_not_execute(tmp_path):
    case,draft,s=directed_fixture(tmp_path);s['network']['value']['edge_orientation']='UNKNOWN'
    p=planned(case,draft,s);assert p['joint_entry']['state']=='NEEDS_INPUT' and not p['backend_called']
    s['network']['value']['edge_orientation']='SOURCE_TO_RECEIVER'
    s['conditions'][0]['status']='NOT_ADOPTED'
    p=planned(case,draft,s);assert p['joint_entry']['state']=='UNSUPPORTED' and not p['backend_called']


def test_zero_event_and_direction_mutation_are_not_repaired(tmp_path):
    case,draft,s=directed_fixture(tmp_path);net=s['network']['value'];node=s['targets'][0]['value']['population'][0]
    net['edges']=[e for e in net['edges'] if e[1]!=node]
    with pytest.raises(ValueError,match='ZERO_TARGET_SUPPORT'):directed.geometry(s,s['targets'][0]['value'])
    case,draft,s=directed_fixture(tmp_path);p=planned(case,draft,s);review=approved(p);r=entry.complete(case,p,review)
    part=r['joint_entry']['parts'][0];c=deepcopy(part['native_evidence']['directed_certificate'])
    c['reference_nodes'][node]=[];c['binding']=directed.digest({k:v for k,v in c.items() if k!='binding'})
    with pytest.raises(ValueError):directed.verify(c,r['joint_entry']['reading'],part['target'],review)


def test_directed_file_preserves_reciprocal_arrows_and_binds_source(tmp_path):
    from cfm_id_llm.network_files import load_network
    from cfm_id.direct_verification import bound_network,verify
    nodes=tmp_path/'nodes.csv';edges=tmp_path/'edges.csv'
    nodes.write_text('node_id\na\nb\nc\n',encoding='utf8')
    edges.write_text('source,target\na,b\nb,a\nb,c\n',encoding='utf8')
    table=load_network(nodes,edges,dict(kind='DIRECTED',completeness='COMPLETE',description='处理前上游至下游'))
    assert table.kind=='DIRECTED' and len(table.edges)==3
    case=dict(case_id='directed-files',business_question='有向关系上的比较',sources=[table.source()])
    assert bound_network(case,table.manifest()).token==table.token
    r=verify(case,{},network=table)
    assert not r['independent_replay'] and r['proof'] is None
    assert r['checks'][-1]['code']=='DIRECTED_SOURCE_REVIEW_REQUIRED'
    altered=deepcopy(table.manifest());altered['edges']=[list(e) for e in table.edges];altered['edges'][0].reverse()
    with pytest.raises(ValueError,match='NETWORK_MANIFEST_MISMATCH'):bound_network(case,altered)


def test_bound_directed_upload_cannot_be_reversed_or_made_undirected(tmp_path):
    from cfm_id_llm.network_files import load_network
    case,draft,s=directed_fixture(tmp_path);net=s['network']['value']
    nodes=tmp_path/'nodes.csv';edges=tmp_path/'edges.csv'
    nodes.write_text('node_id\n'+'\n'.join(net['nodes'])+'\n',encoding='utf8')
    edges.write_text('source,target\n'+'\n'.join(','.join(e) for e in net['edges'])+'\n',encoding='utf8')
    table=load_network(nodes,edges,dict(kind='DIRECTED',completeness='COMPLETE',description='处理前上游至下游'))
    case['sources']=[x for x in case['sources'] if x['source_id']!='uploaded_network']+[table.source()]
    assert planned(case,draft,s,table)['joint_entry']['state']=='REVIEW_REQUIRED'
    receiver_first=deepcopy(s);receiver_first['network']['value']['edge_orientation']='RECEIVER_TO_SOURCE'
    assert planned(case,draft,receiver_first,table)['joint_entry']['state']=='REVIEW_REQUIRED'
    assert directed.references(receiver_first['network']['value'])!=directed.references(net)
    for change in ('reverse','undirected'):
        bad=deepcopy(s)
        if change=='reverse':bad['network']['value']['edges'][0].reverse()
        else:bad['network']['value']['undirected']=True
        with pytest.raises(ValueError,match='DIRECTED_UPLOAD'):planned(case,draft,bad,table)
