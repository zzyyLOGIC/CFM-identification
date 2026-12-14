"""Direction is an input/support distinction, not a missing scientific premise."""
import pytest


@pytest.mark.parametrize('route',['local','policy','joint_means'])
@pytest.mark.parametrize('direction',[True,False,None])
def test_known_direction_is_not_reasked_or_erased(tmp_path,route,direction):
    if route=='local':
        from demo.tests.test_local_bundle_entry import fixture,planned
        case,draft,table,reading=fixture(tmp_path)
        reading['network']['value']['undirected']=direction
        if direction is False:
            # This fixture uploads an explicitly undirected file. Conflicting
            # readings must fail before considering the supported local methods.
            with pytest.raises(ValueError,match='UNDIRECTED_UPLOAD_WAS_CHANGED_TO_DIRECTED'):
                planned(case,draft,reading,table)
            return
        report=planned(case,draft,reading,table)
    elif route=='policy':
        from demo.tests.test_network_existing_entry import fixture,prepared
        case,reading=fixture()
        reading['network']['value']['undirected']=direction
        report=prepared(case,reading)
    else:
        from demo.tests.test_joint_natural_entry import fixture,prepared
        case,reading=fixture()
        reading['network']['value']['undirected']=direction
        report=prepared(case,reading)
    entry=report['joint_entry']
    assert entry['reading']['network']['value']['undirected'] is direction
    assert not report['backend_called']
    assert not report['estimation_handoff_allowed']
    if direction is False:
        assert entry['state']=='UNSUPPORTED'
        assert entry['reason_code']=='DIRECTED_NETWORK_NOT_CONNECTED'
        assert not report['clarification_questions']
        assert entry['input_diagnostics'][0]['cause']=='INFORMATION_NOT_SUPPORTED'
    elif direction is None:
        assert entry['state']=='NEEDS_INPUT'
        assert report['clarification_questions']
    else:
        assert entry['state']=='REVIEW_REQUIRED'


def test_directed_file_only_asks_about_unresolved_reference_role(tmp_path):
    from cfm_id_llm.network_files import load_network
    from demo.tests.test_local_bundle_entry import fixture,planned
    case,draft,_,reading=fixture(tmp_path)
    table=load_network(tmp_path/'stations.csv',tmp_path/'ties.csv',
                       dict(kind='DIRECTED',description='Links from source to receiver before assignment',
                            completeness='COMPLETE'))
    case['sources']=[s for s in case['sources'] if s['source_id'] not in ('graph','uploaded_network')]
    case['sources'].append(table.source())
    reading['network']['evidence']=[{'source_id':'uploaded_network','quote':table.source()['text']}]
    net=reading['network']['value']
    net.update(undirected=False,edges=[list(pair) for pair in table.edges],
               edge_orientation='SOURCE_TO_RECEIVER',exposure_reference_direction='UNKNOWN')
    r=planned(case,draft,reading,table)
    assert r['joint_entry']['reason_code']=='DIRECTED_REFERENCE_ROLE_REQUIRED'
    assert len(r['clarification_questions'])==1
    assert r['joint_entry']['reading']['network']['value']['edge_orientation']=='SOURCE_TO_RECEIVER'
    assert not r['backend_called'] and not r['estimation_handoff_allowed']
