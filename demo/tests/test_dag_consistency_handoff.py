from copy import deepcopy
import pytest
from test_dag_single_source_entry import fixture
from test_joint_natural_entry import prepared, finish
from cfm_id import joint_natural_entry as workflow

def with_consistency(status='ADOPTED'):
    case, reading = fixture()
    reading['conditions'].append(dict(code='consistency', status=status,
        statement='Observed outcomes equal outcomes under the intervention actually received.',
        evidence=reading['family']['evidence']))
    return case, reading

def test_explicit_consistency_keeps_native_formula_and_bound_review():
    case, old = fixture(); original = finish(case, old)
    case, reading = with_consistency(); before = deepcopy(reading)
    pending = prepared(case, reading)
    assert 'consistency' in [i['code'] for i in pending['condition_review']['items']]
    out = finish(case, reading)
    assert reading == before and out['independent_replay']
    assert workflow.replay(case, out['draft'], out)
    native = lambda r: r['joint_entry']['native_result']['certificate']['native']['certificate']
    assert native(out) == native(original)

@pytest.mark.parametrize('state', ['NOT_ADOPTED','CONTRADICTED'])
def test_rejected_consistency_never_disappears(state):
    case, reading = with_consistency(state); out = prepared(case, reading)
    assert out['joint_entry']['reason_code']=='REQUIRED_PREMISE_NOT_ADOPTED'
    assert not out['backend_called']
    from cfm_id.run_feedback import summarize
    assert summarize({'result':out})['category']=='declined'

def test_stronger_restriction_still_blocks():
    case, reading = with_consistency()
    reading['remaining']=[dict(code='equal_responses',status='ADOPTED',
        statement='Every visitor has the same potential outcome under every advertisement.',
        evidence=reading['family']['evidence'])]
    out=prepared(case,reading)
    assert out['joint_entry']['reason_code']=='UNEXPRESSED_ADDITIONAL_RESTRICTION'
    assert not out['backend_called']

def test_unspecified_consistency_does_not_add_a_new_question():
    case, reading=fixture()
    out=prepared(case,reading)
    assert 'consistency' not in [i['code'] for i in out['condition_review']['items']]
