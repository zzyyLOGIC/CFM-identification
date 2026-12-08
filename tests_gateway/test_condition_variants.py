"""Same-target comparisons, scopes and contradictory conditions; synthetic models."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from research_partial.condition_variants import compare, describe, digest
from cfm_id.mean_order_contract import MeanOrderProblem
from cfm_id.mean_order_solver import solve
from examples.mean_order_fixture import make_problem


def original():
    root = Path(__file__).resolve().parents[1]
    examples = json.loads((root/'demo/examples.json').read_text('utf-8-sig'))
    r = next(x for x in examples if x['id'] == 'partial_mean_order')['saved_runs'][0]['result']
    return r['answers'][0]['native_evidence']['problem'], r['answers'][0]['certificate']


def order_change(p, c, axis='PEERS', adopted=False):
    option = next(o for o in describe(p, c)['options'] if o.get('axis') == axis and o['adopted'] != adopted)
    return {'id': option['id'], 'adopted': adopted}


def test_original_four_stores_and_same_target_preserved():
    p, c = original(); before = digest([p, c])
    r = compare(p, c, [order_change(p, c)])
    assert r['baseline_interval'] == ['1/5', '1']
    assert r['comparison_interval'] == ['-1/5', '1'] and r['independent_replay']
    assert r['relation'] == 'WEAKENED' and r['unchanged_target_and_information']
    assert not r['scientific_approval'] and not r['estimation_handoff_allowed']
    assert digest([p, c]) == before
    assert {k for k in p if p[k] != r['comparison_problem'][k]} == {'node_orders'}


def test_reverse_policy_comparison_is_not_a_hard_coded_answer():
    p, _ = original(); p = deepcopy(p); p['first'], p['second'] = p['second'], p['first']
    c = solve(MeanOrderProblem.model_validate(p))
    r = compare(p, c, [order_change(p, c)])
    assert r['baseline_interval'] == ['-1', '-1/5']
    assert r['comparison_interval'] == ['-1', '1/5']


def test_different_network_population_weights_and_scoped_premise():
    nodes = ['west', 'east', 'north', 'south', 'center']
    p = make_problem(nodes=nodes, edges=[['center', n] for n in nodes[:-1]], quota=2,
        mode={n: 'BOTH' if n == 'center' else 'OWN' for n in nodes}, weights=['0','0','1/3','0','2/3'])
    raw=p.model_dump(mode='json');c=solve(p)
    change=order_change(raw,c)
    r=compare(raw,c,[change])
    assert r['independent_replay'] and r['changes'][0]['scope'] == ['center']
    assert all(x['mode'] == 'OWN' for x in r['comparison_problem']['node_orders'])
    assert r['target']['population'] == nodes and r['target']['weights'] == raw['weights']


@pytest.mark.parametrize('bad', [dict(id='randomization', adopted=False), dict(id='order-1', adopted=False, first=[0,0,0,0]),
                                dict(id='order-1', adopted='false')])
def test_unknown_or_untyped_changes_cannot_change_problem(bad):
    p,c=original()
    with pytest.raises(ValueError):compare(p,c,[bad])


def test_certificate_tampering_and_noop_are_rejected():
    p,c=original();bad=deepcopy(c);bad['lower']='0'
    with pytest.raises(ValueError):describe(p,bad)
    change=order_change(p,c);change['adopted']=True
    with pytest.raises(ValueError,match='没有变化'):compare(p,c,[change])
    with pytest.raises(ValueError):compare(p,c,[order_change(p,c)]*2)


def joint_model():
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    p=dict(version='finite-mean-joint-1',model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',
        outcome_domain='BINARY',context='Explicit hypothetical study',target_description='policy a minus policy b',
        target={'a':'1','b':'-1'},target_offset='0',coordinates=[
            dict(id='a',description='policy a mean',lower='0',upper='1',known=None,source_ids=['s']),
            dict(id='b',description='policy b mean',lower='0',upper='1',known='1/5',source_ids=['s'])],
        constraints=[dict(id='a_lower',coefficients={'a':'1'},relation='GE',rhs='1/2',adoption='ADOPTED',source_ids=['s'])],
        sources={'s':'Synthetic population information and explicitly declared bounds and restriction.'},
        information='POPULATION_MEANS',model_complete=True,unresolved=[],additional_restrictions=[])
    return p,joint_solve(validate(p))


def test_general_linear_restriction_and_range_share_existing_solver():
    p,c=joint_model();assert [c['lower'],c['upper']]==['3/10','4/5']
    # A native row has no evidence of whether it is assumed or known.
    assert describe(p,c)['options']==[]
    with pytest.raises(ValueError):compare(p,c,[dict(id='constraint-0',adopted=False,relation='GE',rhs='1/2')])


def test_conflicting_conditions_are_not_an_effect_interval():
    p,c=original();p=deepcopy(p);p['bounds_kind']='CONDITIONAL_MEAN';p['outcome_kind']='continuous'
    c=solve(MeanOrderProblem.model_validate(p))
    r=compare(p,c,[dict(id='range-0',lower='0',upper='1/10')])
    assert r['state']=='INCOMPATIBLE' and r['comparison_interval'] is None
    assert r['independent_replay'] and r['baseline_interval']==['1/5','1']


def sourced_model(*, data_equality=False):
    from cfm_id.network_joint_projection import project
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    sources={'study/user_input_conditions':'本次假设两处全启用后的平均收益至少为2。',
             'data':'登记的总体均值。', 'bounds':'全部状态下，各处平均收益在-2到8之间。'}
    ev=lambda s:[dict(source_id=s,quote=sources[s])]
    s=dict(network=dict(value=dict(nodes=['甲','乙'],edges=[['甲','乙']],complete=True,undirected=True)),
        exposure=dict(value=dict(grouping='any_treated_neighbor',core_collaborators=None)),
        design=dict(value=dict(kind='complete_randomization_binary_v1',m=1)),
        network_target=dict(value=dict(description='两处全启用的平均收益',context='同一考核月',period='一个月',
            first={'甲':1,'乙':1},second=None,weights={'甲':'1/2','乙':'1/2'})),
        bounds=dict(value=dict(outcome_domain='REAL',kind='CONDITIONAL_MEAN',by_node={'甲':['-2','8'],'乙':['-2','8']},all_assignments=True),evidence=ev('bounds')),
        mean_information=dict(value=dict(values=[dict(node=n,own=a,exposure=e,value=v) for n in ['甲','乙'] for a,e,v in [(1,0,'3'),(0,1,'1')]])),
        mean_orders=[],constraints=[dict(description='全启用时两处平均收益至少为2',terms=[dict(node=n,own=1,exposure=1,coefficient='1/2') for n in ['甲','乙']],
            relation='GE',rhs='2',status='ADOPTED',origin_kind='ASSUMPTION',evidence=ev('study/user_input_conditions'))])
    if data_equality:
        s['constraints'][0].update(relation='EQ',origin_kind='POPULATION_INFORMATION',evidence=ev('data'))
    p,projection=project(s,sources)
    return p,joint_solve(validate(p)),dict(reading=s,projection=projection,audit={'findings':[{'verdict':'MATCH'}]})


def test_sourced_assumption_and_mean_ranges_preserve_known_information():
    p,c,entry=sourced_model()
    view=describe(p,c,entry)
    assert [c['lower'],c['upper']]==['2','8']
    o=next(o for o in view['options'] if o['kind']=='constraint_group')
    assert o['sources'][0]['quote']==entry['reading']['constraints'][0]['evidence'][0]['quote']
    r=compare(p,c,[dict(id=o['id'],adopted=False)],entry)
    assert r['comparison_interval']==['-2','8']
    o=next(o for o in view['options'] if o['kind']=='range_group')
    r=compare(p,c,[dict(id=o['id'],lower='-2',upper='12')],entry)
    assert r['comparison_interval']==['2','10']
    assert [x['known'] for x in p['coordinates']]==[x['known'] for x in r['comparison_problem']['coordinates']]


def test_given_equality_cannot_be_removed_and_sources_cannot_be_forged():
    p,c,entry=sourced_model(data_equality=True)
    assert not any(o['kind']=='constraint_group' for o in describe(p,c,entry)['options'])
    with pytest.raises(ValueError):compare(p,c,[dict(id='linear-declaration-0',adopted=False)],entry)
    bad=deepcopy(entry);bad['reading']['constraints'][0]['evidence'][0]['quote']='伪造来源'
    with pytest.raises(ValueError):describe(p,c,bad)


def test_one_source_order_changes_every_expanded_row_and_binary_domain_is_locked():
    from cfm_id.network_joint_projection import project
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    p,c,entry=sourced_model();s=entry['reading']
    s['constraints']=[]
    s['mean_orders']=[dict(description='本人不减少收益',nodes=['甲','乙'],axis='OWN',direction='NONDECREASING',all_other_states=True,status='ADOPTED',evidence=[dict(source_id='bounds',quote=p['sources']['bounds'])])]
    p,entry['projection']=project(s,p['sources']);c=joint_solve(validate(p))
    o=next(o for o in describe(p,c,entry)['options'] if o['kind']=='constraint_group')
    assert len(o['indices'])==4
    r=compare(p,c,[dict(id=o['id'],adopted=False)],entry)
    assert all(row['adoption']=='NOT_ADOPTED' for row in r['comparison_problem']['constraints'])


def test_binary_outcome_range_is_not_a_free_mean_bound_switch():
    p,c=original();p=deepcopy(p);p['bounds_kind']='CONDITIONAL_MEAN'
    c=solve(MeanOrderProblem.model_validate(p))
    assert all(o['kind']=='order' for o in describe(p,c)['options'])
    with pytest.raises(ValueError):compare(p,c,[dict(id='range-0',lower='-1',upper='2')])


def test_single_mean_equality_is_not_unlocked_by_the_assumptions_input_box():
    from cfm_id.network_joint_projection import project
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    p,c,entry=sourced_model();s=entry['reading']
    s['constraints'][0]['terms']=s['constraints'][0]['terms'][:1]
    s['constraints'][0]['terms'][0]['coefficient']='1'
    s['constraints'][0]['relation']='EQ'
    p,entry['projection']=project(s,p['sources']);c=joint_solve(validate(p))
    assert not any(o['kind']=='constraint_group' for o in describe(p,c,entry)['options'])


def test_origin_role_does_not_change_math_and_missing_role_is_readonly():
    from cfm_id.network_joint_projection import project
    p,c,entry=sourced_model();s=entry['reading']
    s['constraints'][0].pop('origin_kind')
    without,entry['projection']=project(s,p['sources'])
    assert without==p
    assert not any(o['kind']=='constraint_group' for o in describe(p,c,entry)['options'])
    # Even inside the assumptions input box, exact information stays locked.
    s['constraints'][0]['origin_kind']='POPULATION_INFORMATION'
    without,entry['projection']=project(s,p['sources'])
    assert without==p
    assert not any(o['kind']=='constraint_group' for o in describe(p,c,entry)['options'])


def test_known_means_extra_constraints_and_pending_decisions_are_preserved():
    p,c=joint_model()
    for field,value in [('unresolved',['unresolved scientific condition']),('additional_restrictions',['untranslated constraint'])]:
        bad=deepcopy(p);bad[field]=value
        with pytest.raises(ValueError):describe(bad,c)
    bad=deepcopy(p);bad['coordinates'][1]['known']='1/2'
    with pytest.raises(ValueError):describe(bad,c)


def test_native_deviation_and_multiple_conditions_use_same_original():
    p,c=original();before=deepcopy(p)
    opts=describe(p,c)['options'];peer=next(o for o in opts if o.get('axis')=='PEERS' and o['adopted'])
    own=next(o for o in opts if o.get('axis')=='OWN' and o['adopted'])
    r=compare(p,c,[dict(id=peer['id'],adopted=True,tolerance='0.05')])
    assert r['comparison_interval']==['1/10','1'] and r['independent_replay']
    assert r['relaxation']['native_conversion']['zero_deviation_matches_original']
    assert r['relation']=='WEAKENED' and p==before
    r2=compare(p,c,[dict(id=peer['id'],adopted=True,tolerance='1/10')])
    assert r2['comparison_interval']==['0','1']
    r3=compare(p,c,[dict(id=peer['id'],adopted=False),dict(id=own['id'],adopted=False)])
    assert r3['comparison_interval']==['-1','1']
    assert r3['baseline_interval']==r['baseline_interval']==['1/5','1']


def test_native_deviation_respects_local_scope_on_a_different_network():
    nodes=['west','east','north','south','center']
    typed=make_problem(nodes=nodes,edges=[['center',n] for n in nodes[:-1]],quota=2,
        mode={n:'BOTH' if n=='center' else 'OWN' for n in nodes},weights=['0','0','1/3','0','2/3'])
    p=typed.model_dump(mode='json');c=solve(typed)
    peer=next(o for o in describe(p,c)['options'] if o.get('axis')=='PEERS' and o['adopted'])
    r=compare(p,c,[dict(id=peer['id'],adopted=True,tolerance='1/7')])
    assert r['changes'][0]['scope']==['center'] and r['independent_replay']
    projection=r['relaxation']['native_conversion']['comparison_projection']
    owners={row['id']:row['cell'][0] for row in projection['cells']}
    for row in r['relaxation']['declarations'][0]['generated_rows']:
        assert all(owners[k]=='center' for k in row['coefficients'])
    assert r['target']['weights']==p['weights']


@pytest.mark.parametrize('delta',['-0.1','NaN','Infinity',True,1])
def test_invalid_deviation_never_changes_conditions(delta):
    p,c=original();o=next(o for o in describe(p,c)['options'] if o.get('axis')=='PEERS' and o['adopted'])
    with pytest.raises(ValueError):compare(p,c,[dict(id=o['id'],adopted=True,tolerance=delta)])


def test_linear_deviation_and_range_are_not_known_data_edits():
    p,c,e=sourced_model();opts=describe(p,c,e)['options'];o=next(o for o in opts if o['kind']=='constraint_group')
    r=compare(p,c,[dict(id=o['id'],adopted=True,tolerance='1/2')],e)
    assert r['comparison_interval']==['3/2','8']
    bound=next(o for o in opts if o['kind']=='range_group')
    r=compare(p,c,[dict(id=o['id'],adopted=True,tolerance='1/2'),dict(id=bound['id'],lower='-2',upper='12')],e)
    assert r['comparison_interval']==['3/2','10']
    assert [x['known'] for x in p['coordinates']]==[x['known'] for x in r['comparison_problem']['coordinates']]
    for change in [dict(id=bound['id'],adopted=True,tolerance='1'),dict(id=o['id'],adopted=False,tolerance='1')]:
        with pytest.raises(ValueError):compare(p,c,[change],e)
    p,c,e=sourced_model(data_equality=True)
    with pytest.raises(ValueError):compare(p,c,[dict(id='linear-declaration-0',adopted=True,tolerance='1')],e)


def test_assumed_joint_equality_relaxes_both_sides_but_does_not_edit_source():
    from cfm_id.network_joint_projection import project
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    p,c,e=sourced_model();e['reading']['constraints'][0]['relation']='EQ'
    p,e['projection']=project(e['reading'],p['sources']);c=joint_solve(validate(p))
    o=next(o for o in describe(p,c,e)['options'] if o['kind']=='constraint_group')
    r=compare(p,c,[dict(id=o['id'],adopted=True,tolerance='1/2')],e)
    assert r['comparison_interval']==['3/2','5/2']
    assert len(r['relaxation']['declarations'][0]['generated_rows'])==2
    assert all(r['comparison_problem']['sources'][k]==v for k,v in p['sources'].items())


@pytest.mark.parametrize('direction,expected',[('NONDECREASING',['5/2','8']),('NONINCREASING',['-2','7/2'])])
def test_multiple_exposure_levels_do_not_accumulate_deviation(direction,expected):
    from cfm_id.network_joint_projection import project
    from cfm_id.finite_mean_joint_contract import validate
    from cfm_id.finite_mean_joint_solver import solve as joint_solve
    p,c,e=sourced_model();s=e['reading'];nodes=['甲','乙','丙']
    s['network']['value'].update(nodes=nodes,edges=[['甲','乙'],['乙','丙'],['甲','丙']])
    s['exposure']['value']['grouping']='exact_treated_neighbor_count'
    s['network_target']['value'].update(first={n:1 for n in nodes},weights={n:'1/3' for n in nodes})
    s['bounds']['value']['by_node']={n:['-2','8'] for n in nodes}
    s['mean_information']['value']['values']=[dict(node=n,own=a,exposure=b,value=v) for n in nodes for a,b,v in [(1,0,'3'),(0,1,'1')]]
    s['constraints']=[];s['mean_orders']=[dict(description='同伴状态的均值顺序',nodes=nodes,axis='PEER',direction=direction,
        all_other_states=True,status='ADOPTED',evidence=[dict(source_id='bounds',quote=p['sources']['bounds'])])]
    p,e['projection']=project(s,p['sources']);c=joint_solve(validate(p))
    o=next(o for o in describe(p,c,e)['options'] if o.get('axis')=='PEERS')
    r=compare(p,c,[dict(id=o['id'],adopted=True,tolerance='1/2')],e)
    assert r['comparison_interval']==expected
    assert len(r['relaxation']['declarations'][0]['generated_rows'])==18
    assert r['relaxation']['declarations'][0]['order_scope']=='ALL_ORDERED_PAIRS'
