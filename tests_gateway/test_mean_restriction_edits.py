"""Cross-form semantics, source gates and immutable information; no LLM fixture."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product

import pytest

from research_partial.mean_restriction_edits import (
    all_pair_equalities, compile_deviation, difference, replay_compilation, tolerance,
)
from research_partial.condition_variants import compare, describe
from cfm_id.network_joint_projection import project
from cfm_id.finite_mean_joint_contract import validate
from cfm_id.finite_mean_joint_solver import solve
from cfm_id.finite_mean_joint_verify import replay
from tests_gateway.test_condition_variants import sourced_model


def evaluate_rhs(rhs, parameters):
    if isinstance(rhs, str):
        return F(rhs)
    return F(rhs['constant']) + sum(F(v)*parameters[k] for k,v in rhs['coefficients'].items())


@pytest.mark.parametrize('relation', ['EQ', 'LE', 'GE'])
@pytest.mark.parametrize('symbolic', [False, True])
@pytest.mark.parametrize('le_only', [False, True])
def test_compilation_matches_original_deviation_for_all_signs_and_rhs(relation, symbolic, le_only):
    rhs = dict(constant='-1/3', coefficients={'p':'-2'}) if symbolic else '-1/3'
    original = [dict(coefficients={'x':'2', 'y':'-3', 'fixed':'-1'}, relation=relation, rhs=rhs)]
    before = deepcopy(original)
    record = compile_deviation(original, '1/5', known={'fixed':'2/7'}, le_only=le_only)
    assert replay_compilation(original, '1/5', record, known={'fixed':'2/7'}, le_only=le_only)
    for x,y,p in product(map(F, ('-1','0','1/3','1')), repeat=3):
        values = dict(x=x, y=y)
        error = 2*x-3*y-F(2,7)-evaluate_rhs(rhs, {'p':p})
        expected = abs(error)<=F(1,5) if relation=='EQ' else error<=F(1,5) if relation=='LE' else error>=-F(1,5)
        def satisfies(row):
            error = sum(F(v)*values[k] for k,v in row['coefficients'].items()) - evaluate_rhs(row['rhs'], {'p':p})
            return error<=0 if row['relation']=='LE' else error>=0
        assert all(satisfies(row) for row in record['generated_rows']) == expected
    assert original == before
    assert all('fixed' not in row['coefficients'] for row in record['generated_rows'])


def test_units_are_not_silently_normalized_and_known_contradiction_is_retained():
    row = dict(coefficients={'x':'2','y':'-2'}, relation='EQ', rhs='0')
    record = compile_deviation([row], '1/5')
    assert record['generated_rows'][0] == dict(row, relation='LE', rhs='1/5')
    # The allowable x-y gap is 1/10, not 1/5: original coefficients retain units.
    empty = compile_deviation([dict(row, rhs='1')], '1/10', known={'x':'0','y':'0'})
    assert empty['generated_rows'][1] == dict(coefficients={}, relation='GE', rhs='9/10')


def test_symbolic_slack_matches_numeric_substitution_without_changing_parameters():
    rows=[dict(coefficients={'mu':'1'},relation='EQ',rhs=dict(constant='0',coefficients={'m':'1'}))]
    slack=dict(constant='1',coefficients={'d':'-1'})
    domains={'d':['0','1']}
    compiled=compile_deviation(rows,slack,le_only=True,parameter_domains=domains)
    assert replay_compilation(rows,slack,compiled,le_only=True,parameter_domains=domains)
    for d in map(F,('0','1/4','1')):
        numeric=compile_deviation(rows,str(1-d),le_only=True)
        for sym,num in zip(compiled['generated_rows'],numeric['generated_rows']):
            assert sym['coefficients']==num['coefficients'] and sym['relation']==num['relation']
            for m in (F(0),F(1,3),F(1)):
                assert evaluate_rhs(sym['rhs'],dict(d=d,m=m))==evaluate_rhs(num['rhs'],dict(m=m))
    for bad in (None, {}, {'d':['0','2']}, {'d':['1','0']}):
        with pytest.raises(ValueError):compile_deviation(rows,slack,parameter_domains=bad)


def test_all_pairs_and_receipt_tampering():
    rows = all_pair_equalities(['north', 'south', 'center'])
    assert len(rows)==3 and difference('north','center') in rows
    record = compile_deviation(rows,'1/20')
    assert len(record['generated_rows'])==6
    for path in ('tolerance','original_rows','generated_rows','known_means','row_mapping'):
        changed = deepcopy(record)
        changed[path] = 'tampered'
        assert not replay_compilation(rows,'1/20',changed)
    assert difference('same','same')['coefficients']=={}
    with pytest.raises(ValueError):all_pair_equalities(['north','north'])


@pytest.mark.parametrize('bad', [True, .1, '-1/5', 'NaN', '1/0', '9'*101])
def test_exact_input_limits_shared_across_routes(bad):
    with pytest.raises(ValueError):compile_deviation([difference('a','b')],bad)
    with pytest.raises(ValueError):tolerance(bad, maximum='1')


def test_unrelated_fields_and_undeclared_rhs_form_are_rejected():
    row=difference('a','b')
    for bad in (dict(row,target={'a':'1'}), dict(row,relation='APPROX'),
                dict(row,rhs={'constant':'0','coefficients':{},'extra':'ignored'})):
        with pytest.raises(ValueError):compile_deviation([bad],'1/10')


def test_joint_restrictions_and_range_change_keep_population_values_and_target():
    p,_,entry=sourced_model()
    reading=entry['reading']
    first=reading['constraints'][0]
    first.update(relation='EQ',rhs='2')
    other=deepcopy(first)
    other.update(description='第二项原有均值限制',relation='LE',rhs='4')
    other['terms']=[dict(node='甲',own=1,exposure=1,coefficient='1'),
                    dict(node='乙',own=1,exposure=1,coefficient='-1')]
    reading['constraints'].append(other)
    p,entry['projection']=project(reading,p['sources'])
    cert=solve(validate(p));before=deepcopy((p,cert,entry))
    opts=describe(p,cert,entry)['options']
    changes=[dict(id=o['id'],adopted=True,tolerance='1/2') for o in opts if o['kind']=='constraint_group']
    bound=next(o for o in opts if o['kind']=='range_group')
    changes.append(dict(id=bound['id'],lower='-3',upper='12'))
    result=compare(p,cert,changes,entry)
    assert result['comparison_interval']==['3/2','5/2']
    assert result['unchanged_target_and_information'] and result['independent_replay']
    q=result['comparison_problem']
    assert q['target']==p['target'] and q['target_offset']==p['target_offset']
    assert [c['known'] for c in q['coordinates']]==[c['known'] for c in p['coordinates']]
    assert all(q['sources'][k]==v for k,v in p['sources'].items())
    assert all(d['compilation']['version']=='mean-restriction-compilation/1' for d in result['relaxation']['declarations'])
    assert replay(result['comparison_certificate'],validate(q))
    assert (p,cert,entry)==before


def test_unknown_unadopted_or_data_condition_is_not_opened_by_shared_compiler():
    for kind in ('POPULATION_INFORMATION', None):
        p,_,entry=sourced_model()
        entry['reading']['constraints'][0]['origin_kind']=kind
        if kind is None:entry['reading']['constraints'][0].pop('origin_kind')
        p,entry['projection']=project(entry['reading'],p['sources'])
        cert=solve(validate(p))
        assert not any(o.get('can_relax') for o in describe(p,cert,entry)['options'])
        with pytest.raises(ValueError):compare(p,cert,[dict(id='linear-declaration-0',adopted=True,tolerance='1/10')],entry)
    p,_,entry=sourced_model()
    entry['reading']['constraints'][0]['status']='NOT_ADOPTED'
    p,entry['projection']=project(entry['reading'],p['sources']);cert=solve(validate(p))
    option=next(o for o in describe(p,cert,entry)['options'] if o['kind']=='constraint_group')
    assert not option['can_relax']
    with pytest.raises(ValueError):compare(p,cert,[dict(id=option['id'],adopted=True,tolerance='1/10')],entry)
