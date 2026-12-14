"""Network evidence is scoped by target and checked again from the original material."""
from copy import deepcopy
from fractions import Fraction
import json

import pytest

from cfm_id_llm import (combined_network, joint_reading, local_bundle_reading as local,
                        network_existing_reading, network_evidence as rules,
                        network_file_binding as files, network_source_route as routes)
from cfm_id_llm.network_files import NetworkFileError
from demo.tests.test_combined_network_reads import _wire


def _claim(population='INVARIANT_DRAW_FRAME', weights='EQUAL'):
    return dict(value=dict(population=['red','blue'], weights={'blue':'1/2','red':'1/2'},
                           fixed_before_assignment=dict(population=population,weights=weights)),
                evidence=[dict(source_id='design#L2')])


@pytest.mark.parametrize(('selection','weight','expected'), [
    ('PRESET','EQUAL',True), ('INVARIANT_DRAW_FRAME','EQUAL',True),
    ('UNKNOWN','EQUAL',None), ('PRESET','UNKNOWN',None),
    ('DEPENDS_ON_REALIZATION','UNKNOWN',False), ('UNKNOWN','DEPENDS_ON_REALIZATION',False)])
def test_timing_is_conjunction_of_two_rules(selection,weight,expected):
    a = _claim(selection,weight)
    source = dict(targets=[a], network=dict(value=dict(nodes=['red','blue'])))
    raw = deepcopy(source)
    result, trace = local.normalize_wire(raw)
    assert result['targets'][0]['value']['fixed_before_assignment'] is expected
    assert trace[0]['original'] == a['value']['fixed_before_assignment']
    assert trace[0]['canonical'] is expected and raw == source
    assert local.normalize_wire(result) == (result, [])


def test_timing_cannot_be_borrowed_from_file_or_another_scope():
    a = _claim()
    nodes = ['blue','red']
    a['evidence'] = [dict(source_id='uploaded_network#L1')]
    assert rules.resolve_timing(a,nodes) is None
    with pytest.raises(ValueError,match='FRAME_NOT_FULL'):
        rules.resolve_timing(_claim(), nodes+['orange'])
    a = _claim('PRESET')
    a['value']['weights'] = dict(red='9/10',blue='1/10')
    with pytest.raises(ValueError,match='EQUAL_WEIGHT_MISMATCH'):
        rules.resolve_timing(a,nodes)
    a['value']['fixed_before_assignment']['weights'] = 'PRESET'
    assert rules.resolve_timing(a,nodes+['orange']) is True
    a['value']['fixed_before_assignment']['other'] = True
    with pytest.raises(ValueError,match='TIMING_FACTS_INVALID'):
        rules.resolve_timing(a,nodes)


def test_compact_targets_expand_before_source_audit(tmp_path,monkeypatch):
    case, _, table, packet = _wire(tmp_path,monkeypatch)
    target = packet['reading']['targets'][0]['value']
    target.update(population=rules.ALL_NODES, weights=rules.EQUAL,
                  fixed_before_assignment=dict(population='UNKNOWN',weights='EQUAL'))
    _, raw = combined_network.read_scope_and_local(case, table, None, lambda *_: packet)
    reading = local.inspect(case, raw)
    first = reading['targets'][0]['value']
    assert first['population'] == list(table.nodes)
    assert first['weights'] == dict.fromkeys(table.nodes, '1/4')
    assert first['fixed_before_assignment'] is None
    assert reading['conditions'] == packet['reading']['conditions']
    assert rules.ALL_NODES not in json.dumps(local.audit_request(case,reading))
    assert packet['reading']['targets'][0]['value']['weights'] == rules.EQUAL


@pytest.mark.parametrize('bad', ['silent','file_only','outside','duplicate','stale','graph','raw_basis'])
def test_operators_are_not_defaults_or_permissions(tmp_path,monkeypatch,bad):
    case, _, table, packet = _wire(tmp_path,monkeypatch)
    wire = packet['reading']
    _, bound = files.prepare_claim_request(local.request(case),table)
    claim = wire['targets'][0]
    target = claim['value']
    target.update(weights=rules.EQUAL)
    if bad == 'silent':
        target.update(weights=None,population=None)
        assert files.expand_claim_answer(wire,bound)['targets'] == wire['targets']
        return
    if bad == 'file_only':
        claim['evidence'] = wire['network']['evidence']
    elif bad == 'outside':
        target['population'] = ['elsewhere']
    elif bad == 'duplicate':
        target['population'] = [table.nodes[0]]*2
    elif bad == 'stale':
        wire['network']['value']['nodes'] = dict(from_network='old')
    elif bad == 'graph':
        wire['network']['value']['edges'] = []
    else:
        target['weight_basis'] = 'PROPORTIONAL_AVERAGE'
    with pytest.raises(NetworkFileError):
        files.expand_claim_answer(wire,bound)


@pytest.mark.parametrize('module,key', [(local,'targets'),(network_existing_reading,'target'),
                                       (joint_reading,'network_target')])
def test_only_network_schemas_offer_exact_equal_averages(tmp_path,monkeypatch,module,key):
    case, _, table, packet = _wire(tmp_path,monkeypatch)
    base = dict(user_prompt=json.dumps(dict(output_schema=module.Reading.model_json_schema(),
                source_catalog={table.source()['source_id']:table.source()['text']})))
    req, bound = files.prepare_claim_request(base,table,scope_binding=routes.binding(case))
    assert set(bound['target_operators']) == {key}
    assert rules.EQUAL in req['user_prompt'] and rules.EQUAL not in base['user_prompt']
    target = dict(weights=rules.EQUAL)
    if key == 'targets':
        target['population'] = list(table.nodes)[:3]
    claim = dict(value=target,evidence=[dict(source_id='question#L1')])
    raw = dict(network=packet['reading']['network'])
    raw[key] = [claim] if key=='targets' else claim
    out = files.expand_claim_answer(raw,bound)
    weights = (out[key][0] if key=='targets' else out[key])['value']['weights']
    assert set(weights) == set(target.get('population',table.nodes))
    assert all(Fraction(w)==Fraction(1,len(weights)) for w in weights.values())
    assert 'fixed_before_assignment' not in target


def test_declared_repetitions_expand_only_stated_cells(tmp_path,monkeypatch):
    case, _, table, packet = _wire(tmp_path,monkeypatch)
    wire = packet['reading']
    _, bound = files.prepare_claim_request(local.request(case),table)
    wire['design']['value'] = dict(kind='heterogeneous_bernoulli_binary_v1',propensities='3/11')
    source = [dict(source_id='law#L2')]
    pairs = [dict(own=0,exposure=2),dict(own=1,exposure=0)]
    info = dict(operator='NODE_ARM_MEANS', availability='SYMBOLIC_POPULATION_OPERATOR',
                outcome_nodes=list(table.nodes)[1:3], arm_cells=dict(each_outcome_node=pairs))
    wire['information'] = [dict(value=info,evidence=source)]
    out = files.expand_claim_answer(wire,bound)
    assert out['design']['value']['propensities'] == dict.fromkeys(table.nodes,'3/11')
    cells = out['information'][0]['value']['arm_cells']
    assert cells == [dict(node=n,**pair) for n in table.nodes[1:3] for pair in pairs]
    assert wire['information'][0]['value']['arm_cells'] == dict(each_outcome_node=pairs)
    info['outcome_nodes'] = rules.ALL_NODES
    assert len(files.expand_claim_answer(wire,bound)['information'][0]['value']['arm_cells']) == 8
    info['availability'] = 'FINITE_SAMPLE'
    with pytest.raises(NetworkFileError,match='CELL_COVERAGE'):
        files.expand_claim_answer(wire,bound)


@pytest.mark.parametrize('bad', [
    [], [dict(own=0,exposure=0)]*2, [dict(own=True,exposure=2)],
    [dict(own=1,exposure=-1)], [dict(own=0,exposure=0,mean=3)]])
def test_repetition_never_discards_values_or_invalid_keys(bad):
    info = dict(operator='NODE_ARM_MEANS',availability='SYMBOLIC_POPULATION_OPERATOR',
                outcome_nodes=['a','b'],arm_cells=dict(each_outcome_node=bad))
    with pytest.raises(ValueError,match='COMMON_CELL'):
        rules.expand_repeated('information',dict(value=info,evidence=[dict(source_id='survey')]),
                              ['a','b'],())


@pytest.mark.parametrize('text,valid', [
    ('The assignments were independent and had nothing to do with how applicants would respond.',True),
    ('Each person got an independent draw, unrelated to what they would spend.',True),
    ('The draws would be independent if the region were larger.',False),
    ('The draws were independent of what households would buy.',False),
    ('The draws were not independent and had nothing to do with how clients would respond.',False),
    ('The draws were independent and had nothing to do with what clients would do unless a quota applied.',False),
    ('The draws were independent of scores but not of other draws.',False)])
def test_independence_still_requires_an_unconditional_assignment_statement(text,valid):
    from cfm_id_llm.design_scope_audit import explicit_independence
    assert explicit_independence([dict(quote=text)]) is valid


@pytest.mark.parametrize('rule,missing', [
    ('INDEPENDENT_UNITS','UNIT_PROBABILITIES'), ('FIXED_TOTAL','TOTAL_QUOTA')])
def test_missing_number_cannot_release_an_incomplete_design(tmp_path,monkeypatch,rule,missing):
    from cfm_id_llm import design_scope_audit as checks
    c,_,_,packet = _wire(tmp_path,monkeypatch)
    raw = packet['reading']
    quote = 'Each unit is assigned independently.' if rule=='INDEPENDENT_UNITS' else 'Every run uses a fixed quota.'
    c['sources'].append(dict(source_id='rule',label='Assignment',text=quote))
    cited = [dict(source_id='rule',quote=quote)]
    scope = dict(basis='EXPLICIT_JOINT_RULE',rule=rule,missing_parameter=missing,evidence=cited)
    raw['design'] = dict(value=None,evidence=cited)
    def result(verdict='MATCH'):
        audit = dict(findings=[dict(field='design',verdict=verdict,evidence=cited)])
        return checks.check(c,raw,audit,checks.VERSION,scope,current=True)['findings'][0]
    assert result()['verdict']=='NEEDS_CLARIFICATION'
    assert result('READING_ERROR')['verdict']=='READING_ERROR'
    assert raw['design']['value'] is None
    scope.pop('missing_parameter')
    assert result()['verdict']=='READING_ERROR'
    scope['missing_parameter']=missing
    raw['design']['value']=dict(kind='complete_randomization_binary_v1',m=1)
    with pytest.raises(ValueError,match='GAP_CONFLICT'):
        result()


def test_reply_reference_reuses_only_actual_design_citations(tmp_path,monkeypatch):
    from demo.tests.test_network_clarification import scenario, run, Restart
    data = scenario(tmp_path,monkeypatch,('design',),'3/7')
    raw = data[-1]
    raw['scope']['assignment']['evidence'] = 'USE_DESIGN_EVIDENCE'
    raw['design']['value']['propensities'] = '3/7'
    stages = []
    r = run(data,stages)
    assert stages == ['joint_network_update_read','joint_network_update_audit']
    assert r['joint_entry']['state'] == 'REVIEW_REQUIRED'
    raw['design']['evidence'] = [dict(source_id='question#L1')]
    with pytest.raises(Restart):
        run(data,[])


@pytest.mark.parametrize('fault', [
    None, 'selected_only', 'conflict', 'missing', 'uncertain', 'different_quote',
    'target', 'condition', 'duplicates', 'other_premise', 'assignment_subset'])
def test_source_dispute_can_only_explain_a_matched_global_refusal(fault):
    from cfm_id.joint_natural_entry import _network_refusal as diagnose
    cites = [dict(source_id='protocol',quote='We decline this condition.')]
    row = dict(code='consistency',status='NOT_ADOPTED',evidence=cites)
    reading = dict(family=dict(value='NETWORK_FINITE_POLICY'),conditions=[row])
    fields = ['family','study','network','target_scope_crosscheck','target','conditions.0']
    matched = {k:dict(field=k,verdict='MATCH',evidence=deepcopy(cites)) for k in fields}
    audit = dict(findings=[*matched.values(),dict(field='information',verdict='READING_ERROR')])
    if fault == 'selected_only':
        row['covered_nodes'] = ['red']
    elif fault == 'assignment_subset':
        row['all_assignments'] = False
    elif fault == 'conflict':
        row['status'] = 'CONTRADICTED'
    elif fault == 'missing':
        row['status'] = 'UNKNOWN'
    elif fault == 'uncertain':
        row['status'] = 'UNDECIDED'
    elif fault == 'different_quote':
        matched['conditions.0']['evidence'][0]['quote'] = 'We held the trial.'
    elif fault == 'target':
        matched['target']['verdict'] = 'READING_ERROR'
    elif fault == 'condition':
        matched['conditions.0']['verdict'] = 'NEEDS_CLARIFICATION'
    elif fault == 'duplicates':
        reading['conditions'].append(deepcopy(row))
    elif fault == 'other_premise':
        row['code'] = 'mean_sufficiency'
    result = diagnose(dict(response_language='en'),reading,audit)
    if fault is None:
        assert result[0]==row and 'unresolved' in result[1]
    else:
        assert result is None
