from copy import deepcopy
import pytest
from cfm_id.finite_mean_joint_solver import solve
from cfm_id_bridge.scientific_binding import sha
from research_partial.joint_condition_comparison import compare
from research_partial.joint_pilot_example import variants, synthetic_review
from research_partial.lean_joint_export import render


def compared(a,b):
    return compare(a,b,before_review=synthetic_review(a),after_review=synthetic_review(b))


def test_reviewed_condition_ladder_replays_original_certificates():
    v=variants()
    for a,b,expected in [('baseline','order',['0','1']),('order','bounded_gap',['0','1/4']),
                         ('bounded_gap','point',['0','0'])]:
        result=compared(v[a],v[b])
        assert result['state']=='COMPARED' and result['relation']=='STRENGTHENING'
        assert result['after_interval']==expected
        assert result['before']['independent_replay'] and result['after']['independent_replay']
        assert not result['scientific_approval'] and not result['estimation_handoff_allowed']
    assert compared(v['order'],v['baseline'])['relation']=='WEAKENING'
    assert compared(v['order'],v['incompatible'])['state']=='CONDITIONS_INCOMPATIBLE'


def test_changed_question_does_not_become_sensitivity():
    a=variants()['baseline'];b=a.model_copy(update={'target':{'a':'1'},'target_description':'Policy A mean'})
    result=compared(a,b)
    assert result['state']=='NOT_COMPARED' and not result['backend_called']


@pytest.mark.parametrize('change,expected',[
    ({'information':'FINITE_SAMPLE'},'SAMPLE_IS_NOT_POPULATION_INFORMATION'),
    ({'additional_restrictions':['unrepresented individual monotonicity']},'ADDITIONAL_RESTRICTIONS_NOT_EXPRESSED'),
    ({'unresolved':['not yet adopted']},'SCIENTIFIC_DECISION_UNRESOLVED')])
def test_unknown_or_unsupported_conditions_are_not_dropped(change,expected):
    a=variants()['baseline'];b=a.model_copy(update=change)
    result=compare(a,b)
    assert result['reason_code']==expected and not result['backend_called']


def test_each_version_keeps_its_own_review_binding():
    a,b=variants()['baseline'],variants()['order']
    result=compare(a,b,before_review=synthetic_review(a),after_review=synthetic_review(a))
    assert result['state']=='REVIEW_OR_SOLVE_INCOMPLETE'
    assert result['after']['reason_code']=='STALE_JOINT_MEAN_REVIEW'
    r=synthetic_review(b);r['decisions']['adopted_constraints_and_sources']='REJECTED'
    assert compare(a,b,before_review=synthetic_review(a),after_review=r)['after']['state']=='CHECK_BLOCKED'


def test_lean_adapter_binds_original_problem_without_calling_solver(monkeypatch):
    a=variants()['bounded_gap'];c=solve(a)
    import cfm_id.finite_mean_joint_solver as solver
    monkeypatch.setattr(solver,'solve',lambda *_:pytest.fail('must not re-solve'))
    source=render(a,c)
    assert 'theorem lowerOptimal' in source and 'theorem upperOptimal' in source
    assert 'sorry' not in source and 'native_decide' not in source
    assert c['problem_sha256'] in source
    with pytest.raises(ValueError,match='ANOTHER_PROBLEM'):
        render(a.model_copy(update={'target_offset':'1'}),c)


def test_not_adopted_order_does_not_narrow_bounds():
    v=variants();b=v['order'].model_dump();b['constraints'][-1]['adoption']='NOT_ADOPTED'
    from cfm_id.finite_mean_joint_contract import JointMeanProblem
    b=JointMeanProblem.model_validate(b)
    out=compared(v['baseline'],b)
    assert out['state']=='COMPARED' and out['after_interval']==['-1','1']
    assert out['relation']=='SAME_DECLARED_RESTRICTIONS'
