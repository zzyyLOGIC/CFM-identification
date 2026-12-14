"""Keep the representation of evidence distinct from the selected mathematical method."""
from copy import deepcopy
import json

import pytest

from cfm_id import joint_natural_entry as flow
from cfm_id_llm import design_scope_audit, network_existing_reading as policy
from cfm_id_llm import network_source_route as route
from demo.tests import test_network_existing_entry as fixtures


@pytest.mark.parametrize('target', ['FIXED_POLICY_LEVEL','FIXED_POLICY_CONTRAST',
                                    'FINITE_POLICY_MIXTURE_MEAN','FINITE_POLICY_MIXTURE_CONTRAST'])
@pytest.mark.parametrize('assignment',['SELF_SELECTED','NONRANDOM_ALLOCATION','RANDOMIZED','UNKNOWN'])
def test_separate_policy_sources_still_require_review(target,assignment):
    ev=[dict(source_id='survey#L4', quote='One source describes more than one property.')]
    values=dict(single_question=True,target=target,assignment=assignment,
                policy_information='BOUNDED_MEAN_MODEL',policy_mean_index='FULL_ASSIGNMENT',
                mean_constraints='NOT_STATED')
    scope={k:dict(value=v,evidence=ev) for k,v in values.items()}
    initial=deepcopy(scope)
    req=dict(system_prompt='',user_prompt=json.dumps(dict(fields={'coverage':{'candidate':'immutable'}})))
    audited=json.loads(route.scoped_audit(req,scope,None)['user_prompt'])
    routing=audited['reader_scope_to_verify']
    coverage=audited['fields']['coverage']
    assert coverage['candidate']=='immutable' and scope==initial
    assert coverage['reader_scope_to_verify']==routing
    if assignment in route.OBSERVATIONAL_ASSIGNMENTS:
        assert route.select(scope)=='NETWORK_OBSERVATIONAL_POLICY'
        assert set(routing)=={'single_question','target','assignment'}
        preserved=coverage['policy_sources_to_check']
        assert preserved['evidence']==ev and {**routing,**preserved['claims']}==scope
        scope['mean_constraints']['value']='DECLARED'
        assert route.select(scope)=='NETWORK_OBSERVATIONAL_POLICY'
        changed=json.loads(route.scoped_audit(req,scope,None)['user_prompt'])
        assert changed['fields']['coverage']['policy_sources_to_check']['claims']['mean_constraints']['value']=='DECLARED'
    else:
        assert route.select(scope)=='NETWORK_FINITE_POLICY'
        assert all(k in routing for k in ('mean_constraints','policy_information','policy_mean_index'))
        scope['mean_constraints']['value']='DECLARED'
        assert route.select(scope)=='NETWORK_JOINT_MEANS'


def test_single_claim_policy_keeps_protocol_and_sample_evidence_distinct():
    from cfm_id_llm.information_semantics import SINGLE_POLICY_SOURCE
    case, source = fixtures.fixture(False)
    text='We kept a log. A separate file supplies the model means.'
    case['sources'].append(dict(source_id='record',kind='OTHER',label='Protocol',text=text))
    source['material_notes']=[dict(kind='DATA_DESCRIPTION',statement=text,
                                   evidence=[dict(source_id='record#L1')])]
    reading=policy.inspect(case,source)
    assert SINGLE_POLICY_SOURCE in policy.request(case)['system_prompt']
    body=json.loads(policy.audit_request(case,reading)['user_prompt'])
    assert SINGLE_POLICY_SOURCE in body['reading_contract']
    assert body['fields']['material_notes.0']['evidence'][0]['quote']==text
    assert body['fields']['information']==reading['information']
    assert 'unrepresented sources' in body['fields']['coverage']['check']


@pytest.mark.parametrize('observational', [False, True])
@pytest.mark.parametrize('raw,shares', [
    (['1.5', '3'], ['1/3', '2/3']),
    (['0', '7/8'], ['0', '1']),
])
def test_proportional_average_retains_source_and_allocation(observational, raw, shares):
    case, source = fixtures.fixture(observational)
    case['business_question'] = 'Average in proportion to the stated sizes.'
    target = source['target']['value']
    target.update(weight_basis='PROPORTIONAL_AVERAGE', weights=dict(zip('AB', raw)))
    before = deepcopy(source)
    checked = policy.inspect(case, source)
    assert source == before and policy.inspect(case, checked) == checked
    assert checked['target']['value']['relative_weights'] == target['weights']
    assert checked['target']['value']['weights'] == dict(zip('AB', shares))
    assert checked['target']['value']['components'] == target['components']
    assert checked['design'] == source['design']
    audit_target = policy.fields(checked)['target_scope_crosscheck']['target']['value']
    assert audit_target['relative_weights'] == target['weights']
    result = fixtures.finish(case, source)
    assert result['independent_replay'] and flow.replay(case, result['draft'], result)
    signed = result['joint_entry']['reading']['target']['value']
    signed['relative_weights']['A'] = '9'
    assert not flow.replay(case, result['draft'], result)


@pytest.mark.parametrize('basis,weights', [
    ('NORMALIZED', {'A': '3/10', 'B': '1/5'}),
    (None, {'A': '7', 'B': '3'}),
    ('PROPORTIONAL_AVERAGE', {'A': '2'}),
    ('PROPORTIONAL_AVERAGE', {'A': '2', 'B': '-1'}),
    ('PROPORTIONAL_AVERAGE', {'A': '0', 'B': '0'}),
    ('PROPORTIONAL_AVERAGE', {'A': '2', 'B': '3', 'C': '1'}),
])
def test_invalid_shares_and_incomplete_rosters_do_not_get_repaired(basis, weights):
    case, raw = fixtures.fixture()
    target = raw['target']['value']
    target['weights'] = weights
    if basis:
        target['weight_basis'] = basis
    with pytest.raises(ValueError):
        fixtures.prepared(case, raw)


@pytest.mark.parametrize('target', ['FIXED_POLICY_LEVEL', 'FIXED_POLICY_CONTRAST',
                                    'FINITE_POLICY_MIXTURE_MEAN', 'FINITE_POLICY_MIXTURE_CONTRAST'])
def test_scope_carries_mean_index_across_bounds_and_audit(target):
    case, _ = fixtures.fixture()
    evidence = [dict(source_id='s', quote=case['sources'][0]['text'])]
    wire = dict(binding=route.binding(case), scientific_approval=False,
                **{k:dict(value=v,evidence=evidence) for k,v in dict(
                    single_question=True, target=target, assignment='RANDOMIZED',
                    mean_constraints='NOT_STATED', policy_information='BOUNDED_MEAN_MODEL',
                    policy_mean_index='FULL_ASSIGNMENT').items()})
    original = route.check(case, wire)
    assert route.select(original) == 'NETWORK_FINITE_POLICY'
    assert route.audit_attributes(original)['policy_mean_index'] == original['policy_mean_index']
    assert 'policy_mean_index' in json.loads(route.request(case)['user_prompt'])['output_schema']['required']
    for index in ('OWN_AND_PEER', 'UNKNOWN', 'MIXED'):
        assert route.select(dict(original,policy_mean_index=dict(value=index))) == 'NETWORK_JOINT_MEANS'
    assert route.select(dict(original,mean_constraints=dict(value='DECLARED'))) == 'NETWORK_JOINT_MEANS'
    assert route.select(dict(original,assignment=dict(value='SELF_SELECTED'))) == 'NETWORK_OBSERVATIONAL_POLICY'
    wire['policy_mean_index']['evidence'] = []
    with pytest.raises(ValueError, match='policy_mean_index'):
        route.check(case,wire)
    del wire['policy_mean_index']
    old = route.check(case,wire)
    assert 'policy_mean_index' not in old and route.select(old) == 'NETWORK_JOINT_MEANS'


@pytest.mark.parametrize('statement,valid', [
    ('Our assignments were independent and every branch had an equal probability, '
     'unrelated to what sales would be.', True),
    ('The draws were independent of demand and each site had the same chance.', False),
    ('The draws might be independent and each site had the same chance, '
     'unrelated to what sales would be.', False),
    ('The draws were independent and each site had the same chance, '
     'unrelated to what sales would be unless a quota applied.', False),
])
def test_draw_independence_has_to_be_stated_in_its_own_right(statement, valid):
    assert design_scope_audit.explicit_independence([dict(quote=statement)]) is valid


def test_scope_shorthand_is_source_bound_and_preserves_stance():
    from cfm_id_llm import network_evidence as evidence
    nodes = ['North','South','West']
    limited = dict(status='ADOPTED', code='consistency', covered_nodes=nodes[:1])
    row = dict(code='consistency', status='NOT_ADOPTED', covered_nodes=evidence.ALL_NODES,
               all_assignments=None, local_scope='OBSERVED_CONSISTENCY',
               evidence=[dict(source_id='uploaded_network#L1')])
    assert list(evidence.repeated_fields({'conditions':[limited,row]}, ['condition_scope'])) == [
        ('condition_scope', row)]
    with pytest.raises(ValueError,match='REPEATED_FIELD_SOURCE_REQUIRED'):
        evidence.expand_repeated('condition_scope',row,nodes,['uploaded_network'])
    row['evidence'].append(dict(source_id='study#L4'))
    original = deepcopy(row)
    evidence.expand_repeated('condition_scope',row,nodes,['uploaded_network'])
    assert row == dict(original,covered_nodes=nodes)
    assert limited['covered_nodes'] == ['North']


def test_local_averages_do_not_require_the_joint_outcome_vector(tmp_path):
    from demo.tests import test_local_bundle_entry as local
    from cfm_id import local_bundle_entry as entry
    case, draft, table, raw = local.fixture(tmp_path)
    formulas = []
    for operator in ('NODE_FULL_LAW','FULL_JOINT_LAW'):
        s = deepcopy(raw)
        s['information'][0]['value']['operator'] = operator
        plan = local.planned(case,draft,s,table)
        verified = entry.complete(case,plan,local.approved(plan))
        assert flow.replay(case,draft,verified)
        assert verified['joint_entry']['reading']['information'][0]['value']['operator'] == operator
        formulas.append([part['summary']['constituent_arms'] for part in verified['joint_entry']['parts']])
    assert formulas[0] == formulas[1]
    # A probability law for the roster alone is insufficient.
    raw['information'][0]['value']['operator']='UNKNOWN'
    p = local.planned(case,draft,raw,table)
    if p.get('condition_review'):
        p = entry.complete(case,p,local.approved(p))
    assert not p.get('independent_replay') and not p.get('estimation_handoff_allowed')


@pytest.mark.parametrize('operator,results', [
    ('NODE_FULL_LAW','SEPARATE_OUTCOMES'), ('FULL_JOINT_LAW','JOINT_OUTCOMES')])
def test_outcome_link_audit_still_requires_exact_scope(operator, results):
    from cfm_id_llm.information_semantics import source_differences
    value = dict(operator=operator, availability='SYMBOLIC_POPULATION_OPERATOR',
                 outcome_nodes=['East', 'West'])
    scope = dict(nature='POPULATION', statistic='DISTRIBUTION', results=results,
                 treatments='FULL_ASSIGNMENT', outcome_nodes=['West', 'East'])
    assert source_differences(value,scope) == []
    for other in {'SEPARATE_OUTCOMES', 'JOINT_OUTCOMES', 'UNSPECIFIED'} - {results}:
        assert 'results' in source_differences(value,dict(scope,results=other))
    for changes in (dict(treatments='UNKNOWN'), dict(treatments='OWN_AND_EXPOSURE'),
                    dict(nature='FINITE_SAMPLE'), dict(statistic='MEANS'),
                    dict(outcome_nodes=['East'])):
        assert source_differences(value,dict(scope,**changes))


def test_local_source_is_described_before_verdict_without_dropping_checks(tmp_path):
    from demo.tests import test_local_bundle_entry as local
    from cfm_id_llm import local_bundle_reading
    case, _, _, raw = local.fixture(tmp_path)
    reading = local_bundle_reading.inspect(case, raw)
    request = local_bundle_reading.audit_request(case, reading)
    payload = json.loads(request['user_prompt'])
    schema = payload['output_schema']
    for fields in (list(schema['properties']),schema['required']):
        assert fields.index('information_scopes') < fields.index('findings')
    assert set(local_bundle_reading.fields(reading)) == set(payload['fields'])
    assert schema['properties']['information_scopes']['minItems'] == len(reading['information'])


def test_source_omission_repair_can_only_append_and_requires_a_new_audit(tmp_path):
    from cfm_id_llm import local_bundle_reading as reader, source_field_repair as repair
    from demo.tests.test_information_scope_audit import source_audit
    from demo.tests.test_local_bundle_entry import fixture
    case, _, _, raw = fixture(tmp_path)
    reading = reader.inspect(case, raw)
    audit = source_audit(case, reading)
    audit['missing_source_only'] = True
    with pytest.raises(ValueError,match='SOURCE_ADDITION_REQUIRES_CITED_COVERAGE_ERROR'):
        reader.check_audit_current(case,reading,audit)
    finding = next(f for f in audit['findings'] if f['field']=='coverage')
    finding.update(verdict='READING_ERROR', evidence=reading['information'][0]['evidence'],
                   reason='A further collection of unit observations is described.')
    checked = reader.check_audit_current(case, reading, audit)
    errors = [f for f in checked['findings'] if f['verdict']=='READING_ERROR']
    plan = repair.request(case,reader,raw,errors,reading=reading,audit=checked)
    assert plan['append_only']
    assert repair.request(case,reader,raw,errors,reading=reading,
                          audit=dict(checked,binding='wrong')) is None
    empty = dict(binding=plan['binding'], additions=[])
    assert repair.apply(plan, empty) == raw
    for bad in (dict(empty,binding='wrong'), dict(empty,updates={}), dict(empty,additions=[{}]),
                dict(empty,additions=raw['information']), raw):
        with pytest.raises(ValueError):
            repair.apply(plan,bad)
    extra = deepcopy(raw['information'][0])
    extra['value'].update(operator='FINITE_SAMPLE', availability='FINITE_SAMPLE')
    updated = repair.apply(plan,dict(empty,additions=[extra]))
    assert updated == dict(raw,information=raw['information']+[extra])
    changed = reader.inspect(case,updated)
    assert changed['information'][0]==reading['information'][0]
    with pytest.raises(ValueError):
        reader.check_audit_current(case, changed, audit)


@pytest.mark.parametrize('mode', ['append', 'no_source', 'bad_scope'])
def test_coverage_addition_gets_full_audit_and_preserves_the_first_source(tmp_path, mode):
    from cfm_id import local_bundle_entry as entry
    from cfm_id_llm import local_bundle_reading as reader
    from cfm_id_llm.compact_study import digest
    from demo.tests.test_information_scope_audit import source_audit
    from demo.tests.test_local_bundle_entry import fixture
    case,draft,_,raw = fixture(tmp_path)
    text = 'We also have a log of observed outcomes for this week.'
    case['sources'].append(dict(source_id='log',text=text))
    citation = [dict(source_id='log',quote=text)]
    extra = deepcopy(raw['information'][0])
    extra['value'].update(operator='FINITE_SAMPLE',availability='FINITE_SAMPLE')
    extra['evidence'] = citation
    calls = []

    def call(request,stage):
        calls.append(stage)
        body = json.loads(request['user_prompt'])
        if stage=='joint_source_read':
            return deepcopy(raw)
        if stage=='joint_source_read_retry1':
            return dict(binding=body['repair_binding'], additions=[] if mode=='no_source' else [extra])
        current = body['fields']['coverage']['candidate']
        response = source_audit(case, current, body['fields'])
        if stage=='joint_source_audit':
            response['missing_source_only'] = True
            coverage = next(f for f in response['findings'] if f['field']=='coverage')
            coverage.update(verdict='READING_ERROR',evidence=citation,reason='Missing log.')
        else:
            assert stage=='joint_source_audit_retry1'
            assert current['information'][0] == reader.inspect(case,raw)['information'][0]
            assert len(current['information'])==2
            response['information_scopes'].append(dict(
                field='information.1',nature='POPULATION' if mode=='bad_scope' else 'FINITE_SAMPLE',
                statistic='RECORDS',results='UNSPECIFIED',treatments='UNKNOWN',
                outcome_nodes=extra['value']['outcome_nodes'],evidence=citation))
        return response

    result = entry.prepare(case,dict(draft=draft,draft_sha256=digest(draft),checks=[]),call)
    assert calls[:3]==['joint_source_read','joint_source_audit','joint_source_read_retry1']
    assert calls[3:]==([] if mode=='no_source' else ['joint_source_audit_retry1'])
    assert not result.get('independent_replay') and not result.get('estimation_handoff_allowed')
    if mode=='append':
        assert result['joint_entry']['state']=='REVIEW_REQUIRED'
    else:
        assert result['joint_entry']['state']=='READING_RECHECK_REQUIRED'
