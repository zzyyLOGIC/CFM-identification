"""An independent route may use source evidence, never a generated answer as evidence."""
from copy import deepcopy
from threading import Barrier
from types import SimpleNamespace

import pytest

from cfm_id import project
from cfm_id_llm import combined_network, local_bundle_reading, network_source_plan as plan
from demo.backend.engine import Engine
from demo.tests.test_combined_network_reads import _wire
from demo.tests.test_network_clarification import audit


@pytest.mark.parametrize('assignment', ['SELF_SELECTED','NONRANDOM_ALLOCATION'])
@pytest.mark.parametrize('target,expected', [
    ('LOCAL_CONTRAST','NETWORK_OBSERVATIONAL_EFFECTS'),
    ('FIXED_POLICY_LEVEL','NETWORK_OBSERVATIONAL_POLICY'),
    ('FIXED_POLICY_CONTRAST','NETWORK_OBSERVATIONAL_POLICY'),
    ('FINITE_POLICY_MIXTURE_MEAN','NETWORK_OBSERVATIONAL_POLICY'),
    ('FINITE_POLICY_MIXTURE_CONTRAST','NETWORK_OBSERVATIONAL_POLICY'),
    ('RESPONSIVE_POLICY','NETWORK_OBSERVATIONAL_POLICY'),
    ('LOCAL_MEAN',None),
])
def test_documented_nonrandom_assignment_is_observational(assignment,target,expected):
    from cfm_id_llm import network_source_route as route
    case=dict(business_question='Allocation was determined by a nonrandom process.',sources=[])
    ev=[dict(source_id='question#L1')]
    raw=dict(binding=route.binding(case),scientific_approval=False,
             single_question=dict(value=True,evidence=ev),target=dict(value=target,evidence=ev),
             assignment=dict(value=assignment,evidence=ev),
             mean_constraints=dict(value='NOT_STATED',evidence=[]))
    scope=route.check(case,raw)
    assert route.select(scope)==expected
    assert route.audit_attributes(scope)['assignment']['value']==assignment
    assert not scope['scientific_approval']
    changed=deepcopy(scope)
    changed['assignment']['value']='OTHER'
    assert route.select(changed) is None
    raw['assignment']['evidence']=[]
    with pytest.raises(ValueError,match='ROUTE_EVIDENCE:assignment'):
        route.check(case,raw)


@pytest.mark.parametrize('target,info,expected', [
    ('LOCAL_CONTRAST', 'UNKNOWN', 'NETWORK_LOCAL_BUNDLE'),
    ('LOCAL_MEAN', 'UNKNOWN', 'NETWORK_LOCAL_BUNDLE'),
    ('FIXED_POLICY_LEVEL', 'BOUNDED_MEAN_MODEL', 'NETWORK_JOINT_MEANS'),
    ('FINITE_POLICY_MIXTURE_MEAN', 'BOUNDED_MEAN_MODEL', 'NETWORK_JOINT_MEANS'),
    ('FINITE_POLICY_MIXTURE_MEAN', 'FULL_ASSIGNMENT_INFORMATION', 'NETWORK_FINITE_POLICY'),
])
def test_file_route_vocabulary_and_source_selection(target, info, expected):
    from cfm_id_llm import direct_answer, network_source_route
    case = dict(business_question='How would the average outcome change?',
                sources=[dict(source_id='uploaded_network', label='network.csv',
                              text='Connections supplied separately.', kind='OTHER')])
    prompt = direct_answer.network_request(case, network_focus=True)['system_prompt']
    scope = {k: dict(value=v) for k, v in dict(single_question=True, target=target,
             assignment='RANDOMIZED', local_scope='STANDARD',
             mean_constraints='NOT_STATED', policy_information=info).items()}
    assert network_source_route.select(scope) == expected
    assert expected in prompt
    assert '普通单问全体等权目标用OTHER' not in prompt
    assert '随机化网络的局部事件效应或其他目标为OTHER' not in prompt
    plain = direct_answer.network_request(dict(case, sources=[]), network_focus=True)
    assert '普通单问全体等权目标用OTHER' in plain['system_prompt']


@pytest.mark.parametrize('flow', ['source_first', 'source_parallel'])
def test_no_draft_content_can_reach_reader_or_auditor(tmp_path, monkeypatch, flow):
    case, original, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    _, raw = combined_network.read_scope_and_local(case, table, None, lambda *_: packet)
    checked = local_bundle_reading.inspect(case, raw)
    expected = {}
    for hint in ('OTHER', 'DAG_GENERAL', 'NETWORK_FINITE_POLICY', 'NETWORK_JOINT_MEANS'):
        draft = deepcopy(original)
        for answer in draft['answers']:
            answer.update(verification_route=hint, status='PARTIAL', value=['-1', '1'],
                          functional='[-1, 1]', reason='An intentionally incorrect proposed answer.')
        calls = {}

        def invoke(request, stage):
            assert stage not in calls
            calls[stage] = deepcopy(request)
            if stage == 'direct_draft':
                return deepcopy(draft)
            if stage == 'joint_source_read':
                return deepcopy(packet)
            assert stage == 'joint_source_audit'
            return audit(case, checked)

        report = project.direct_then_verify(case, invoke, network=table, population_ate=True,
                                            network_flow=flow)
        assert set(calls) == {'direct_draft', 'joint_source_read', 'joint_source_audit'}
        if expected:
            assert calls == expected
        expected = calls
        assert report['draft'] == draft
        route = report['reader_selection']
        assert route['initial_reader'] == route['reader'] == 'NETWORK_LOCAL_BUNDLE'
        assert route['scientific_approval'] is False
        assert report['joint_entry']['state'] == 'REVIEW_REQUIRED'
        assert not report.get('independent_replay')
        assert not report.get('estimation_handoff_allowed')


def test_unverified_scope_cannot_fall_back_to_the_draft(tmp_path, monkeypatch):
    case, draft, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    packet['scope']['binding'] = 'wrong-study'
    stages = []

    def invoke(request, stage):
        stages.append(stage)
        return deepcopy({'direct_draft': draft, 'joint_source_read': packet,
                         'network_source_route_retry1': packet['scope']}[stage])

    report = project.direct_then_verify(case, invoke, network=table, population_ate=True,
                                        network_flow='source_first')
    assert stages == ['joint_source_read', 'network_source_route_retry1', 'direct_draft']
    assert report['reader_selection']['reader'] is None
    assert report['joint_entry']['reason_code'] == 'SOURCE_READER_SCOPE_UNRESOLVED'
    assert not report.get('independent_replay')
    assert not report.get('estimation_handoff_allowed')


def test_prefetch_is_only_a_scheduling_choice():
    assert plan.offer_local({'sources': [dict(source_id='uploaded_network', label='data.csv')]})
    assert not plan.offer_local({'sources': [dict(source_id='doc', label='notes.XLSX')]})
    assert plan.offer_local({'sources': [dict(source_id='doc', label='policy.md')]})


@pytest.mark.parametrize('failed_stage', ['direct_draft', 'network_source_route'])
def test_parallel_error_never_approves_other_branch(monkeypatch, failed_stage):
    sync = Barrier(2, timeout=5)
    monkeypatch.setattr(plan.network_source_route, 'request', lambda *_: {})
    monkeypatch.setattr(plan.network_source_route, 'check', lambda *_: None)
    monkeypatch.setattr(plan, 'offer_local', lambda *_: False)

    def call(request, stage):
        sync.wait()
        if stage == failed_stage:
            raise RuntimeError(stage)
        return {}

    with pytest.raises(RuntimeError, match=failed_stage):
        plan.independent({}, None, None, call, {}, parallel=True)


def test_a_resume_does_not_cross_flow_boundaries():
    run = SimpleNamespace(case={}, reading_mode='direct_verify', model_settings={}, network=None)
    legacy = Engine._resume_binding(run)
    assert Engine.network_flow == 'draft_first'
    run.network_flow = 'draft_first'
    assert Engine._resume_binding(run) == legacy
    run.network_flow = 'source_parallel'
    assert Engine._resume_binding(run) != legacy
    previous = Engine._resume_binding(run)
    run.network_flow = 'joint_checked'
    assert Engine._resume_binding(run) not in {legacy, previous}


def test_web_default_only_for_standard_undirected_reading(tmp_path, monkeypatch):
    from dataclasses import asdict
    from cfm_id_llm.network_files import DirectedNetworkTable
    from demo.backend.engine import Run
    from demo.backend.server import integrated_engine

    _, _, table, _ = _wire(tmp_path, monkeypatch)
    web = integrated_engine(tmp_path / 'web')
    run = Run('test', reading_mode='direct_verify', network=table)
    assert web._network_flow_for(run) == 'source_parallel'
    assert integrated_engine(tmp_path / 'legacy', engine_class=Engine)._network_flow_for(run) == 'draft_first'
    for other in (None, DirectedNetworkTable(**asdict(table))):
        run.network = other
        assert web._network_flow_for(run) == 'draft_first'
    run.network = table
    for mode in ('network_direct_verify', 'network_local_review', 'classic', 'compact'):
        run.reading_mode = mode
        assert web._network_flow_for(run) == 'draft_first'


def test_web_default_keeps_misdirected_draft_but_reads_source(tmp_path, monkeypatch):
    from demo.backend.engine import Run
    from demo.backend.server import integrated_engine

    case, draft, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    _, raw = combined_network.read_scope_and_local(case, table, None, lambda *_: packet)
    checked = local_bundle_reading.inspect(case, raw)
    for answer in draft['answers']:
        answer['verification_route'] = 'DAG_GENERAL'
    web = integrated_engine(tmp_path / 'web')
    run = Run('test', reading_mode='direct_verify', case=case, network=table)
    responses = dict(direct_draft=draft, joint_source_read=packet,
                     joint_source_audit=audit(case, checked))
    sent = []
    def answer_call(run, request, stage):
        sent.append(stage)
        return deepcopy(responses[stage])
    monkeypatch.setattr(web, '_call_direct', answer_call)
    web._direct_verify(run)
    assert sorted(sent) == sorted(responses)
    assert run.network_flow == 'source_parallel'
    assert run.result['draft'] == draft
    assert run.result['reader_selection']['reader'] == 'NETWORK_LOCAL_BUNDLE'
    assert run.result['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert not run.result.get('estimation_handoff_allowed')


def test_joint_proposal_is_not_evidence(tmp_path, monkeypatch):
    case, draft, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    _, raw = combined_network.read_scope_and_local(case, table, None, lambda *_: packet)
    checked = local_bundle_reading.inspect(case, raw)
    correct = deepcopy(packet['scope'])
    expected = {}
    for assignment in ('RANDOMIZED', 'UNKNOWN'):
        proposal = deepcopy(correct)
        proposal['assignment']['value'] = assignment
        wrong = deepcopy(draft)
        for a in wrong['answers']:
            a.update(verification_route='DAG_GENERAL', reason='draft_only_marker')
        calls = {}

        def invoke(request, stage):
            assert stage not in calls
            calls[stage] = deepcopy(request)
            if stage == 'direct_draft':
                return dict(wrong, scope=proposal)
            assert 'draft_only_marker' not in request['user_prompt']
            if stage == 'joint_source_read':
                return deepcopy(packet)
            assert stage == 'joint_source_audit'
            return audit(case, checked)

        report = project.direct_then_verify(case, invoke, network=table, population_ate=True,
                                            network_flow='joint_checked')
        assert list(calls) == ['direct_draft', 'joint_source_read', 'joint_source_audit']
        if expected:
            assert calls == expected
        expected = calls
        assert report['draft'] == wrong
        sel = report['reader_selection']
        assert sel['reader'] == 'NETWORK_LOCAL_BUNDLE'
        assert sel['source_scope']['assignment']['value'] == 'RANDOMIZED'
        assert sel['proposal_check']['changed_attributes'] == (
            ['assignment'] if assignment == 'UNKNOWN' else [])
        assert sel['proposal_check']['scientific_approval'] is False
        assert report['joint_entry']['state'] == 'REVIEW_REQUIRED'
        assert not report.get('independent_replay')
        assert not report.get('estimation_handoff_allowed')


@pytest.mark.parametrize('fault', ['wrong_family', 'stale', 'absent', 'approval'])
def test_invalid_provisional_scope_or_incompatible_candidate(tmp_path, monkeypatch, fault):
    from cfm_id_llm import joint_network_plan as joint

    case, draft, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    initial = deepcopy(packet['scope'])
    if fault == 'stale':
        initial['binding'] = 'stale'
    elif fault == 'approval':
        initial['scientific_approval'] = True
    elif fault == 'wrong_family':
        initial['target']['value'] = 'FIXED_POLICY_LEVEL'
        initial['single_question']['value'] = True
    calls = []

    def invoke(request, stage):
        calls.append(stage)
        if stage == 'direct_draft':
            return draft if fault == 'absent' else dict(draft, scope=initial)
        if stage == 'joint_source_read':
            return dict(scope=packet['scope'], reading={'never_use': True})
        assert stage == 'network_source_route'
        return packet['scope']

    from cfm_id_llm.direct_answer import network_request
    checked, answer = joint.collect(case, table, invoke, network_request(case, network_focus=True))
    assert answer == draft
    assert checked.reader == 'NETWORK_LOCAL_BUNDLE'
    assert checked.reading is None
    if fault == 'wrong_family':
        assert checked.attempts[0]['provisional_reader'] != checked.reader
        assert 'target' in checked.attempts[0]['changed_attributes']
        assert calls == ['direct_draft', 'joint_source_read']
    else:
        assert checked.attempts[0]['proposal_error'] == 'INVALID_OR_UNBOUND_SCOPE'
        assert calls == ['direct_draft', 'network_source_route']
