"""Compare reused kernels with literal legal assignments, including self references."""
from fractions import Fraction as F
from itertools import combinations,product
import pytest
from cfm_id.directed_assignment_adapter import encode,decode
from cfm_id.directed_event_binding import proposed_joint,verified_joint


@pytest.mark.parametrize('groups,quotas',[
    ([list('abcdef')],[0]),([list('abcdef')],[3]),([list('abcdef')],[6]),
    ([list('abc'),list('def')],[2,1]),([list('abc'),list('def')],[0,2]),
    ([list('abc'),list('def')],[3,0]),
    ([list('ab'),list('cd'),list('ef')],[1,1,1]),
])
def test_all_joint_cells_match_literal_design_without_padding(groups,quotas):
    payload=encode(groups,quotas);design=decode(payload)
    assert len(design.groups)==len(groups)
    assignments=[set().union(*map(set,parts)) for parts in product(*(list(combinations(g,q)) for g,q in zip(groups,quotas)))]
    for node in 'abcdef':
        for refs in ([],[node],list('abc'),list('abcdef')):
            expected={f'{a}:{s}':F(0) for a in (0,1) for s in (0,1)}
            for treated in assignments:
                key=f'{int(node in treated)}:{int(bool(set(refs)&treated))}'
                expected[key]+=F(1,len(assignments))
            assert proposed_joint(design,node,refs)==expected
            assert verified_joint(design,node,refs)==expected


@pytest.mark.parametrize('change',[
    {'groups':[['a','a']]}, {'treated_quotas':[True]}, {'treated_quotas':[3]},
    {'groups':[['a'],['b']]}, {'unexpected':'must not disappear'},
])
def test_complete_roster_envelope_is_strict(change):
    payload=encode([list('ab')],[1]);payload.update(change)
    with pytest.raises(ValueError):decode(payload)


@pytest.mark.parametrize('payload',[None,[],False])
def test_invalid_context_shape_is_a_validation_failure(payload):
    with pytest.raises(ValueError,match='OBJECT_REQUIRED'):decode(payload)
