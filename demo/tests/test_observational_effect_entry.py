"""Reuse the same source wire, applicability checks and native methods."""
from copy import deepcopy
import json
import pytest
from examples import network_extended_reference as ref
from cfm_id import observational_effect_entry as entry,joint_natural_entry as flow
from cfm_id_llm import observational_effect_source as reader
from cfm_id_llm.compact_study import digest


def fixture(name):
    old,wire=ref.fixture(name);b=old['bundle']
    case=dict(case_id=b['case_id'],business_question=b['question'],sources=[dict(source_id=k,kind='OTHER',text=v) for k,v in b['documents'].items()],response_language='zh')
    wire['reference_context']=reader.refs(case)['context']
    return case,wire


def prepared(case,wire):
    s=reader.inspect(case,wire);fs=reader.fields(case,s)
    a=dict(binding=reader.binding(case,s),scientific_approval=False,findings=[dict(field=k,verdict='MATCH',evidence=v.get('evidence',[]),reason='offline source fixture',question=None) for k,v in fs.items()])
    a=reader.check_audit(case,s,a)
    return entry.plan(case,flow.base(dict(draft={},draft_sha256=digest({}),checks=[]),case,s,a))


def test_program_resolved_audit_quotes_use_catalog_line_endings():
    from cfm_id_llm import joint_reading
    case,wire=fixture('observed')
    for source in case['sources']:
        source['text']=source['text'].replace('\r\n','\n').replace('\n','\r\n')
    wire['reference_context']=reader.refs(case)['context']
    s=reader.inspect(case,wire);before=deepcopy(s)
    catalog=joint_reading.sources(case)
    for field in reader.fields(case,s).values():
        for citation in field.get('evidence',[]):
            assert '\r' not in citation['quote']
            joint_reading.check_citations([citation],catalog)
    assert s==before  # Only the audit's presentation convention changes.


@pytest.mark.parametrize('name',['observed','stratum','nodewise'])
def test_native_binding_replay_and_stale_source(name):
    case,wire=fixture(name);r=prepared(case,wire)
    assert r['joint_entry']['state']=='REVIEW_REQUIRED',r
    sheet=r['condition_review'];review=dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={x['code']:'ADOPTED' for x in sheet['items']})
    out=entry.complete(case,r,review)
    assert out['independent_replay'],out
    assert not out['estimation_handoff_allowed']
    assert flow.replay(case,out['draft'],json.loads(json.dumps(out)))
    changed=deepcopy(out);changed['joint_entry']['reading']['wire']['target']['first']['own']=1-wire['target']['first']['own']
    assert not flow.replay(case,out['draft'],changed)


@pytest.mark.parametrize('name,condition',[('observed','full_vector_conditional_exchangeability'),('stratum','potential_outcome_exposure_sufficiency'),('nodewise','local_covariate_exposure_mean_exchangeability')])
def test_original_scientific_gate_still_required(name,condition):
    case,wire=fixture(name);wire['assumptions'][condition]['value']=None
    r=prepared(case,wire)
    assert r['joint_entry']['state']=='NEEDS_INPUT' and not r['backend_called']


def test_source_wrong_averaging_does_not_select_easier_method():
    case,wire=fixture('stratum');wire['target']['averaging']='OBSERVED_ALLOCATION_CONDITIONAL'
    r=prepared(case,wire)
    assert r['joint_entry']['state']=='UNSUPPORTED' and not r['backend_called']


def test_no_old_approval_is_fabricated_during_preparation():
    case,wire=fixture('observed');r=prepared(case,wire)
    p=r['joint_entry']['existing_plan']
    assert p['query_review']['authority']=='UNAPPROVED' and p['query_review']['scientific_approval'] is False
    assert not r['backend_called']


@pytest.mark.parametrize('missing',['none','consistency','averaging'])
def test_sample_scope_support_and_genuine_research_questions_are_separate(missing):
    case,wire=fixture('observed')
    info=wire['information'][0]
    wire['information']=[dict(source_ids=info['source_ids'],availability='FINITE_SAMPLE',
        operator='FINITE_SAMPLE',outcome_nodes=info['outcome_nodes'],description='Finite observed records only.')]
    if missing=='consistency':wire['assumptions']['consistency']['value']=None
    if missing=='averaging':wire['target']['averaging']='UNKNOWN'
    r=prepared(case,wire)
    assert not r['backend_called'] and not r.get('proof')
    assert 'input_limitations' not in r['joint_entry']
    assert r['joint_entry']['state']=='NEEDS_INPUT' and r['clarification_questions']
    assert not any(q in r['clarification_questions'] for q in r['joint_entry']['existing_plan']['information_questions'])
    assert any('总体' in q for q in r['clarification_questions'])


@pytest.mark.parametrize('matches',[True,False,None])
def test_conditioning_role_is_preserved_and_not_replaced_by_fixed_background(matches):
    case,wire=fixture('observed')
    declaration=wire['assumptions']['full_vector_conditional_exchangeability']
    declaration.update(conditioning_description='Baseline variables for every unit',conditioning_matches_fixed_context=matches)
    r=prepared(case,wire)
    assert r['joint_entry']['reading']['facts']['assumptions']['full_vector_conditional_exchangeability']['conditioning_description']==declaration['conditioning_description']
    if matches is True:assert r['joint_entry']['state']=='REVIEW_REQUIRED'
    elif matches is False:assert r['joint_entry']['reason_code']=='EXCHANGEABILITY_CONDITIONING_NOT_CONNECTED'
    else:assert r['joint_entry']['state']=='NEEDS_INPUT' and r['clarification_questions']
    assert not r['backend_called']


@pytest.mark.parametrize('scope,nodes',[('OTHER',None),('ALL_BINARY_ASSIGNMENTS',[])])
def test_structural_scope_restrictions_still_block(scope,nodes):
    case,wire=fixture('observed');d=wire['assumptions']['fixed_pretreatment_network'];d['scope']=scope
    if nodes is not None:d['covered_nodes']=nodes
    with pytest.raises(ValueError):prepared(case,wire)


@pytest.mark.parametrize('basis,scope,known',[('OUTCOME_DEFINITION','ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES',True),('SAMPLE_EXTREMA','OBSERVED_ONLY',False),('OUTCOME_DEFINITION','OBSERVED_ONLY',False)])
def test_finite_moment_uses_only_audited_all_target_domain(basis,scope,known):
    case,wire=fixture('observed');wire['assumptions']['finite_conditional_first_moments']['value']=None
    wire['outcome_definition_range']=dict(source_ids=wire['study']['source_ids'],lower='-5',upper='30',unit='score',basis=basis,scope=scope)
    r=prepared(case,wire)
    assert r['joint_entry']['reading']['facts']['assumptions']['finite_conditional_first_moments']['value'] is None
    assert bool(r['joint_entry']['existing_plan'].get('derived_conditions'))==known
    if not known:
        assert r['joint_entry']['state']=='NEEDS_INPUT'
        return
    assert r['joint_entry']['state']=='REVIEW_REQUIRED'
    sheet=r['condition_review'];out=entry.complete(case,r,dict(binding=sheet['binding'],authority='SYNTHETIC_TEST',decisions={x['code']:'ADOPTED' for x in sheet['items']}))
    assert out['independent_replay'] and flow.replay(case,out['draft'],out)


def test_declined_finiteness_is_not_overridden_by_range():
    case,wire=fixture('observed');wire['assumptions']['finite_conditional_first_moments']['value']=False
    wire['outcome_definition_range']=dict(source_ids=wire['study']['source_ids'],lower='0',upper='1',unit='score',basis='OUTCOME_DEFINITION',scope='ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES')
    r=prepared(case,wire)
    assert r['joint_entry']['state']=='UNSUPPORTED' and not r['backend_called']


@pytest.mark.parametrize('operator',['FINITE_ASSIGNMENT_LAW','MIXTURE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'])
def test_remaining_existing_information_operators_keep_native_replay(operator):
    from itertools import product
    case,wire=fixture('nodewise' if operator.startswith('NODEWISE') else 'observed')
    info=wire['information'][0];ids=info['source_ids'];nodes=wire['study']['nodes'];info['operator']=operator
    components=[dict(source_ids=ids,weight='1/2',probabilities={n:p for n in nodes}) for p in ('1/4','3/4')]
    if operator=='FINITE_ASSIGNMENT_LAW':
        info.pop('covered_cells');info.pop('probabilities')
        info['assignment_masses']=[dict(source_ids=ids,assignment=dict(zip(nodes,z)),probability='1/8') for z in product((0,1),repeat=3)]
    elif operator=='MIXTURE_ARM_LAW':
        info.pop('probabilities');info['mixture_components']=components
    else:
        for profile in info['profiles']:
            profile.pop('probabilities');profile['mixture_components']=components
    r=prepared(case,wire);s=r['condition_review']
    out=entry.complete(case,r,dict(binding=s['binding'],authority='SYNTHETIC_TEST',decisions={x['code']:'ADOPTED' for x in s['items']}))
    assert out['independent_replay'] and flow.replay(case,out['draft'],json.loads(json.dumps(out)))
    assert out['joint_entry']['reading']['wire']['information'][0]['operator']==operator
