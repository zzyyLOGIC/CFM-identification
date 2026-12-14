"""Routing and target facts must survive language and weighting changes."""
from copy import deepcopy
from fractions import Fraction as F
import pytest

from cfm_id import iv_natural_entry, project, observational_effect_entry
from cfm_id import observational_sample_contract as sample
from cfm_id import joint_natural_entry as flow
from cfm_id_llm.evaluation_weights import selected
from test_observational_reader_selection import source_scope
from test_symbolic_sample_contracts import obs_sample, obs_finish, obs_prepare


@pytest.mark.parametrize('text',[
    'The outcome is 1 for an on-time arrival and 0 for late.',
    'Records distinguish early and late visits.',
    'A late shipment affects connected stores.',
    'The delivery status is either EARLY or LATE.',
])
def test_ordinary_late_does_not_override_network_route(text):
    case=dict(case_id='route',business_question=text,sources=[])
    assert not iv_natural_entry.proposed(case,dict(verification_route='NETWORK_RANDOMIZED_ARM'))


@pytest.mark.parametrize('text',['Estimate LATE.','local average treatment effect',
    'Instrumental Variables study','识别依从者的效应'])
def test_explicit_iv_terms_still_select_iv(text):
    assert iv_natural_entry.proposed(dict(case_id='iv',business_question=text,sources=[]),{})


def test_unambiguous_iv_hint_does_not_require_repeating_technical_vocabulary():
    assert iv_natural_entry.proposed(dict(case_id='iv',business_question='What is the effect for those induced to attend?',sources=[]),
        dict(verification_route='BINARY_IV'))


def test_resolved_route_objection_does_not_restart_an_unrelated_failed_audit(monkeypatch):
    case = dict(case_id='route', business_question='Compare the same two local states.', sources=[])
    draft = dict(verification_route='NETWORK_OBSERVATIONAL_EFFECTS')
    monkeypatch.setattr('cfm_id.direct_verification.verify', lambda *a, **k: dict(draft=draft, checks=[]))
    def audit(**verdicts):
        return dict(audit=dict(findings=[dict(field=k, verdict=v) for k, v in verdicts.items()]))
    first = audit(coverage='READING_ERROR')
    second = audit(coverage='MATCH', information='READING_ERROR')
    blocked = dict(state='READING_RECHECK_REQUIRED', reason_code='SOURCE_AUDIT_FAILED',
                   attempts=[first, second])
    monkeypatch.setattr(observational_effect_entry, 'prepare',
                        lambda case, report, call: dict(report, joint_entry=deepcopy(blocked)))
    calls = []
    def call(req, stage):
        calls.append(stage)
        if stage == 'direct_draft':
            return draft
        assert stage == 'network_source_route'
        return source_scope(case)
    report = project.direct_then_verify(case, call, population_ate=True)
    assert calls == ['direct_draft', 'network_source_route']
    assert report['joint_entry'] == blocked
    assert not report.get('independent_replay') and not report.get('estimation_handoff_allowed')
    for incomplete in (dict(error='invalid response'), audit(information='MATCH'),
                       audit(coverage='NEEDS_CLARIFICATION')):
        assert project._route_disputes([first, incomplete]) == first['audit']['findings']
    assert project._route_disputes([first, second, first]) == first['audit']['findings']


def test_unused_scope_hint_does_not_restart_the_source_reader(monkeypatch):
    case=dict(case_id='route',business_question='Original weighted local contrast.',sources=[])
    draft=dict(verification_route='NETWORK_OBSERVATIONAL_EFFECTS');calls=[];prepared=[]
    monkeypatch.setattr('cfm_id.direct_verification.verify',lambda *a,**k:dict(draft=draft,checks=[]))
    rejected=dict(state='READING_RECHECK_REQUIRED',attempts=[dict(audit=dict(findings=[dict(
        field='coverage',verdict='READING_ERROR',reason='A target detail needs review.')]))])
    def prepare(original,report,call):
        prepared.append(original)
        return dict(report,joint_entry=deepcopy(rejected))
    monkeypatch.setattr(observational_effect_entry,'prepare',prepare)
    def call(req,stage):
        calls.append(stage)
        if stage=='direct_draft':return draft
        scope=source_scope(case)
        if stage=='network_source_route_recovery':
            scope['mean_constraints']=dict(value='DECLARED',evidence=scope['target']['evidence'])
        return scope
    out=project.direct_then_verify(case,call,population_ate=True)
    assert len(prepared)==1 and calls.count('network_source_route_recovery')==1
    assert out['joint_entry']['state']=='READING_RECHECK_REQUIRED'
    assert out['reader_selection']['recovery']['rechecked_scope']['mean_constraints']['value']=='DECLARED'
    assert not out.get('backend_called')  # No audit bypass or identification.


def weighted():
    case,s=obs_sample();nodes=s['study']['nodes'][:2]
    s['target'].update(population=nodes,aggregation='WEIGHTED_MEAN',
        aggregation_weights={nodes[0]:'1/3',nodes[1]:'2/3'},
        weights_fixed_before_treatment=deepcopy(s['target']['population_fixed_before_treatment']))
    s['sample_arm_support']['covered_nodes']=nodes
    return case,s


@pytest.mark.parametrize('reverse',[False,True])
def test_weighted_sample_reuses_existing_linear_compiler_and_replays(reverse):
    case,s=weighted()
    if reverse:s['target']['first'],s['target']['second']=s['target']['second'],s['target']['first']
    done=obs_finish(case,s);e=done['joint_entry'];c=e['native_result']['certificate']
    assert flow.replay(case,done['draft'],done)
    expected={}
    for name,sign in [('first',1),('second',-1)]:
        for n,w in s['target']['aggregation_weights'].items():
            expected[n,s['target'][name]['own'],s['target'][name]['exposure']]=sign*F(w)
    assert {(t['node_id'],t['own_treatment'],t['exposure_state']):F(t['coefficient']) for t in c['terms']}==expected
    assert not c['sample_used_as_population'] and not c['numerical_support_checked']
    tampered=deepcopy(c);tampered['terms'][0]['coefficient']='1/2'
    tampered['certificate_sha256']=sample.digest({k:v for k,v in tampered.items() if k!='certificate_sha256'})
    with pytest.raises(ValueError,match='DIRECTION_OR_WEIGHT_CHANGED'):
        sample.verify(tampered,e['reading']['facts'],e['existing_plan'])


@pytest.mark.parametrize('state',[None,False])
def test_weight_timing_is_not_inferred_from_the_roster(state):
    case,s=weighted();s['target']['weights_fixed_before_treatment']['value']=state
    out=obs_prepare(case,s)
    assert not out.get('backend_called') and not out.get('independent_replay')
    assert 'condition_review' not in out


@pytest.mark.parametrize('weights',[{'a':'1/4','b':'1/4'},{'a':'-1/4','b':'5/4'},{'a':'1'}])
def test_weights_are_not_normalized_filled_or_moved_to_another_population(weights):
    with pytest.raises(ValueError):selected(dict(population=['a','b'],aggregation='WEIGHTED_MEAN',aggregation_weights=weights))


def test_new_optional_fields_do_not_change_historical_sample_payloads():
    from cfm_id_llm import observational_effect_source as reader
    case,s=obs_sample();reading=reader.inspect(case,s)
    assert 'aggregation_weights' not in reading['facts']['target']
    assert 'weights_fixed_before_treatment' not in reading['facts']['target']
    done=obs_finish(case,s)
    assert flow.replay(case,done['draft'],done)


def test_genuine_extra_restriction_survives_weight_support():
    case,s=weighted()
    s['additional_restrictions']=[dict(source_ids=s['study']['source_ids'],text='Additional individual monotonicity')]
    out=obs_prepare(case,s)
    assert not out.get('backend_called') and not out.get('independent_replay')


def test_verifier_rechecks_weight_timing_even_if_forged_hashes_are_consistent():
    case,s=weighted();done=obs_finish(case,s);e=done['joint_entry']
    f=deepcopy(e['reading']['facts']);c=deepcopy(e['native_result']['certificate'])
    f['target']['weights_fixed_before_treatment']['value']=False
    c['target']=deepcopy(f['target']);c['source_facts_sha256']=sample.digest(f)
    c['certificate_sha256']=sample.digest({k:v for k,v in c.items() if k!='certificate_sha256'})
    with pytest.raises(ValueError,match='PRETREATMENT_WEIGHTS_REQUIRED'):
        sample.verify(c,f,e['existing_plan'])


def test_missing_weights_are_requested_without_substituting_equal_weights():
    case,s=weighted();s['target']['aggregation_weights']=None
    out=obs_prepare(case,s)
    assert not out.get('backend_called')
    assert out['joint_entry']['state']=='NEEDS_INPUT'
    assert 'target.aggregation_weights' in out['joint_entry']['source_question_fields']


def test_unconnected_weighted_information_is_a_boundary_not_another_question():
    from test_observational_effect_entry import fixture
    case,s=fixture('observed');nodes=s['study']['nodes'][:2]
    s['target'].update(population=nodes,aggregation='WEIGHTED_MEAN',
        aggregation_weights={nodes[0]:'1/3',nodes[1]:'2/3'},
        weights_fixed_before_treatment=deepcopy(s['target']['population_fixed_before_treatment']))
    out=obs_prepare(case,s)
    assert out['joint_entry']['state']=='UNSUPPORTED'
    assert out['joint_entry']['reason_code']=='WEIGHTED_OBSERVATIONAL_INFORMATION_NOT_CONNECTED'
    assert not out.get('clarification_questions') and not out.get('backend_called')


def test_repeated_equal_mean_rows_keep_source_binding_and_same_problem():
    from test_joint_natural_entry import fixture
    from cfm_id_llm import joint_reading as reader
    from cfm_id.network_joint_projection import project as project_means, replay_projection
    case,s=fixture();original=deepcopy(s);catalog=reader.sources(case)
    expected,_=project_means(s,catalog)
    duplicate=deepcopy(s['mean_information']['value']['values'][0]);duplicate['value']='2/10'
    s['mean_information']['value']['values'].append(duplicate)
    problem,receipt=project_means(s,catalog)
    assert problem==expected and len(s['mean_information']['value']['values'])==5
    assert replay_projection(s,catalog,problem,receipt)
    assert not replay_projection(original,catalog,problem,receipt)
    s['mean_information']['value']['values'][-1]['value']='3/10'
    with pytest.raises(ValueError,match='CONFLICTING_KNOWN_MEAN'):project_means(s,catalog)
