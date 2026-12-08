"""Direction is an input/support distinction, not a missing scientific premise."""
import pytest


@pytest.mark.parametrize('route',['local','policy','joint_means'])
@pytest.mark.parametrize('direction',[True,False,None])
def test_known_direction_is_not_reasked_or_erased(tmp_path,route,direction):
    if route=='local':
        from demo.tests.test_local_bundle_entry import fixture,planned
        case,draft,table,reading=fixture(tmp_path)
        reading['network']['value']['undirected']=direction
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
