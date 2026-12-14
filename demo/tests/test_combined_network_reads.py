"""Exercise the opt-in network transport with uploaded files and scoped targets."""
from copy import deepcopy
import json

import pytest

from cfm_id import project
from cfm_id_llm import combined_network as combined, network_source_route as routes
from cfm_id_llm import local_bundle_reading as local
from demo.tests.test_network_clarification import scenario, audit


def _wire(tmp_path, monkeypatch, missing=()):
    case, old, _, table, _, _ = scenario(tmp_path, monkeypatch, gaps=missing or ('design',))
    if not missing:
        from demo.tests.test_local_bundle_entry import fixture
        case, draft, table, reading = fixture(tmp_path)
        reading = local.inspect(case, reading)
        scope = old['reader_selection']['source_scope']
        scope.update(binding=routes.binding(case),
                     assignment=dict(value='RANDOMIZED', evidence=reading['design']['evidence']))
    else:
        draft = old['draft']
        reading = old['joint_entry']['reading']
        scope = old['reader_selection']['source_scope']
    wire = deepcopy(reading)
    wire['network']['evidence'] = [dict(source_id=table.source()['source_id']+'#L1')]
    for key in ('edges', 'nodes'):
        wire['network']['value'][key] = dict(from_network=table.token)
    return case, draft, table, dict(scope=scope, reading=wire)


def _references(schema):
    def walk(node):
        if isinstance(node, dict):
            if '$ref' in node:
                assert node['$ref'].startswith('#/$defs/')
                assert node['$ref'][8:] in schema['$defs']
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(schema)


def test_scope_with_files_has_same_independent_audit(tmp_path, monkeypatch):
    c, draft, table, packet = _wire(tmp_path, monkeypatch)
    calls = []

    def call(q, stage):
        calls.append(stage)
        if stage == 'direct_draft':
            return draft
        body = json.loads(q['user_prompt'])
        if stage == 'joint_source_read':
            _references(body['output_schema'])
            assert body['network_file_binding']['reference'] == table.token
            assert 'draft' not in body and 'answer' not in body
            return deepcopy(packet)
        assert stage == 'joint_source_audit'
        _, raw = combined.read_scope_and_local(c, table, None, lambda *_: packet)
        s = local.inspect(c, raw)
        expected = routes.scoped_audit(local.audit_request(c, s), routes.check(c, packet['scope']), None)
        assert q == expected
        return audit(c, s)

    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'read')
    result = project.direct_then_verify(c, call, network=table, population_ate=True)
    assert calls == ['direct_draft', 'joint_source_read', 'joint_source_audit']
    assert result['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert len(result['joint_entry']['reading']['targets']) == 2
    assert not result.get('independent_replay')
    assert not result.get('estimation_handoff_allowed')


def test_source_id_requires_the_exact_bound_study_and_file(tmp_path, monkeypatch):
    from cfm_id_llm import network_file_binding as files
    from cfm_id_llm.network_files import NetworkFileError
    case, _, table, packet = _wire(tmp_path, monkeypatch)
    sid = table.source()['source_id']
    pointer = {'from_study_file':sid}
    reading = packet['reading']
    reading['network']['value'].update(nodes=pointer, edges=pointer)
    original = deepcopy(packet)

    def send(request, stage):
        body = json.loads(request['user_prompt'])
        assert body['network_file_binding']['file_reference'] == pointer
        assert body['binding'] == routes.binding(case)
        assert table.token in body['source_catalog'][sid]
        return packet

    _, expanded = combined.read_scope_and_local(case, table, None, send)
    assert expanded['network']['value']['nodes'] == list(table.nodes)
    assert expanded['network']['value']['edges'] == [list(pair) for pair in table.edges]
    assert packet == original
    _, plain = files.prepare_claim_request(local.request(case), table)
    with pytest.raises(NetworkFileError, match='STALE_OR_WRONG'):
        files.expand_claim_answer(reading, plain)
    _, scoped = files.prepare_claim_request(local.request(case), table, scope_binding=routes.binding(case))
    for wrong in (None, 'another-study'):
        with pytest.raises(NetworkFileError, match='NOT_VERIFIED'):
            files.expand_claim_answer(reading, scoped, verified_scope_binding=wrong)
    packet['scope']['binding'] = 'another-study'
    with pytest.raises(ValueError, match='ROUTE_STALE'):
        combined.read_scope_and_local(case, table, None, send)
    packet['scope']['binding'] = routes.binding(case)
    reading['network']['value']['edges'] = {'from_study_file':'unrelated'}
    with pytest.raises(combined.InvalidLocalFile, match='STALE_OR_WRONG'):
        combined.read_scope_and_local(case, table, None, send)
    reading['network']['value']['edges'] = pointer
    reading['network']['evidence'] = [dict(source_id='question#L1')]
    with pytest.raises(combined.InvalidLocalFile, match='CITATION_REQUIRED'):
        combined.read_scope_and_local(case, table, None, send)


@pytest.mark.parametrize('fault', ['scope', 'evidence', 'approval', 'token', 'citation', 'envelope'])
def test_untrusted_combined_fields(tmp_path, monkeypatch, fault):
    c, _, table, packet = _wire(tmp_path, monkeypatch)
    if fault == 'scope':
        packet['scope']['binding'] = 'wrong study'
    elif fault == 'evidence':
        packet['scope']['assignment']['evidence'] = []
    elif fault == 'approval':
        packet['scope']['scientific_approval'] = True
    elif fault == 'token':
        packet['reading']['network']['value']['edges']['from_network'] = 'wrong file'
    elif fault == 'citation':
        packet['reading']['network']['evidence'] = []
    else:
        packet['draft'] = {}
    with pytest.raises(ValueError):
        combined.read_scope_and_local(c, table, None, lambda *_: packet)


@pytest.mark.parametrize('target,assignment', [
    ('FIXED_POLICY_LEVEL', 'RANDOMIZED'), ('LOCAL_CONTRAST', 'SELF_SELECTED'),
    ('FINITE_POLICY_MIXTURE_MEAN', 'RANDOMIZED')])
def test_no_local_read_for_another_contract(tmp_path, monkeypatch, target, assignment):
    c, _, table, packet = _wire(tmp_path, monkeypatch)
    packet['scope']['target']['value'] = target
    packet['scope']['assignment']['value'] = assignment
    scope, pre_read = combined.read_scope_and_local(c, table, None, lambda *_: packet)
    assert scope == routes.check(c, packet['scope'])
    assert routes.select(scope) != local.FAMILY
    assert pre_read is None


def _gap_packet(request):
    task = json.loads(request['user_prompt'])['gap_task']
    return dict(binding=task['binding'], scientific_approval=False, findings=[
        dict(field=key, cause='MISSING_IN_SOURCE', question='Which records are available?',
             evidence=[], reason='The original study does not say.')
        for key in task['gaps']])


def _review_flow(tmp_path, monkeypatch, response, stages, *, separate=False):
    from cfm_id import local_bundle_entry as entry
    from cfm_id_llm import source_gap_review as gap
    case, draft, table, packet = _wire(tmp_path, monkeypatch, ('information',))
    _, raw = combined.read_scope_and_local(case, table, None, lambda *_: packet)
    reading = local.inspect(case, raw)
    proposed = entry.preview_input_gaps(reading)
    assert list(proposed) == ['information']

    def call(q, stage):
        stages.append(stage)
        if stage == 'direct_draft':
            return draft
        if stage == 'joint_source_read':
            return deepcopy(packet)
        if stage == 'joint_source_audit':
            body = json.loads(q['user_prompt'])
            assert body['fields']['coverage']['candidate'] == reading
            assert body['reader_scope_to_verify'] == routes.audit_attributes(routes.check(case, packet['scope']))
            if separate:
                assert 'gap_task' not in body
                assert 'gap_review' not in body['output_schema']['properties']
                return audit(case, reading)
            assert body['gap_task']['binding'] == gap.binding(case, reading, proposed)
            _references(body['output_schema'])
            original = audit(case, reading)
            return response(original, _gap_packet(q))
        if stage in ('joint_gap_review', 'joint_audit_question_review'):
            v = json.loads(q['user_prompt'])
            return dict(binding=v['binding'], scientific_approval=False, findings=[
                dict(field=k, cause='MISSING_IN_SOURCE', reason='Unknown at this point.',
                     evidence=[], question='What information will be available?')
                for k in v['gaps']])
        raise AssertionError(stage)

    if separate:
        monkeypatch.delenv('CFM_ID_TRIAL_SOURCE_COMBINE', raising=False)
    else:
        monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'both')
    return project.direct_then_verify(case, call, network=table, population_ate=True)


def test_verified_factual_gap_uses_existing_validator_once(tmp_path, monkeypatch):
    calls = []
    r = _review_flow(tmp_path, monkeypatch, lambda a, g: dict(a, gap_review=g), calls)
    assert calls == ['direct_draft', 'joint_source_read', 'joint_source_audit']
    assert r['joint_entry']['state'] == 'NEEDS_INPUT'
    assert r['clarification_questions'] == ['Which records are available?']
    assert len(r['joint_entry']['gap_reviews']) == 1
    assert not r.get('estimation_handoff_allowed')


@pytest.mark.parametrize('fault', ['stale', 'missing', 'approval', 'coverage', 'evidence', 'contradiction'])
def test_invalid_gap_does_not_cancel_separate_check(tmp_path, monkeypatch, fault):
    def response(a, g):
        if fault == 'missing':
            return a
        if fault == 'stale':
            g['binding'] = 'old case'
        elif fault == 'approval':
            g['scientific_approval'] = True
        elif fault == 'coverage':
            g['findings'] = []
        elif fault == 'evidence':
            g['findings'][0]['evidence'] = [dict(source_id='other-study#L2')]
        elif fault == 'contradiction':
            g['findings'][0].update(cause='READING_OMISSION', evidence=[dict(source_id='science#L1')])
        return dict(a, gap_review=g)

    calls = []
    r = _review_flow(tmp_path, monkeypatch, response, calls)
    assert calls[-1] == 'joint_gap_review'
    assert r['clarification_questions'] == ['What information will be available?']
    assert not r.get('independent_replay')


@pytest.mark.parametrize('change', ['candidate', 'question', 'intervening_call', 'auditor', 'contract'])
def test_gap_is_single_use_and_strictly_bound(tmp_path, monkeypatch, change):
    from cfm_id import local_bundle_entry as entry
    from cfm_id_llm import source_gap_review
    case, _, table, packet = _wire(tmp_path, monkeypatch, ('information',))
    _, raw = combined.read_scope_and_local(case, table, None, lambda *_: packet)
    reading = local.inspect(case, raw)
    calls = []
    def call(q, stage):
        calls.append(stage)
        if stage == 'joint_source_audit':
            return dict(audit(case, reading), gap_review=_gap_packet(q))
        return 'fresh'

    send = combined.with_gap_review(case, call, entry.preview_input_gaps)
    q = local.audit_request(case, reading)
    plain = send(q, 'joint_source_audit')
    assert 'gap_review' not in plain
    gaps = entry.preview_input_gaps(reading)
    contract = json.loads(q['user_prompt'])['reading_contract']
    if change == 'candidate':
        reading['targets'][0]['value']['question'] += ' Another scope.'
    elif change == 'question':
        gaps['information']['proposed_questions'].append('Another question')
    elif change == 'intervening_call':
        send({}, 'joint_audit_format_retry')
    elif change == 'contract':
        contract += ' amended'
    task = source_gap_review.request(case, reading, gaps, reading_contract=contract)
    stage = 'joint_audit_question_review' if change == 'auditor' else 'joint_gap_review'
    assert send(task, stage) == 'fresh'
    assert calls[-1] == stage
    assert send(task, 'joint_gap_review') == 'fresh'


def test_default_combines_reading_only_then_checks_missing_information_separately(tmp_path, monkeypatch):
    calls = []
    r = _review_flow(tmp_path, monkeypatch, None, calls, separate=True)
    assert calls == ['direct_draft', 'joint_source_read', 'joint_source_audit', 'joint_gap_review']
    assert r['joint_entry']['state'] == 'NEEDS_INPUT'
    assert r['clarification_questions'] == ['What information will be available?']
    assert not r.get('independent_replay')
    assert not r.get('estimation_handoff_allowed')


@pytest.mark.parametrize('hints,offer', [
    (set(),True), ({'OTHER'},True), ({'NETWORK_LOCAL_BUNDLE','NETWORK_FINITE_POLICY'},True),
    ({'NETWORK_OBSERVATIONAL_EFFECTS'},False), ({'NETWORK_FINITE_POLICY'},False),
    ({'NETWORK_OBSERVATIONAL_POLICY','NETWORK_JOINT_MEANS'},False)])
def test_only_omit_speculative_schema_for_unambiguous_nonlocal_hints(hints,offer):
    assert combined.offer_local_reading(hints) is offer


@pytest.mark.parametrize('mode', ['other', 'off', 'read'])
def test_separate_reader_fallback(tmp_path, monkeypatch, mode):
    c, draft, table, packet = _wire(tmp_path, monkeypatch)
    if mode == 'read':
        # A wrong policy hint must not overrule the independent local selection.
        draft['answers'][0]['verification_route'] = 'NETWORK_FINITE_POLICY'
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', mode)
    calls = []
    def call(q, stage):
        calls.append(stage)
        if stage == 'direct_draft':
            return draft
        if stage == 'network_source_route':
            return packet['scope']
        if stage == 'joint_source_read':
            assert 'scope' not in json.loads(q['user_prompt'])['output_schema']['properties']
            return deepcopy(packet['reading'])
        assert stage == 'joint_source_audit'
        return audit(c, json.loads(q['user_prompt'])['fields']['coverage']['candidate'])
    result = project.direct_then_verify(c, call, network=table, population_ate=True)
    assert calls == ['direct_draft', 'network_source_route', 'joint_source_read', 'joint_source_audit']
    assert result['joint_entry']['state'] == 'REVIEW_REQUIRED'


def test_recheck_bad_reference_does_not_reuse_the_bad_reading(tmp_path, monkeypatch):
    c, draft, table, packet = _wire(tmp_path, monkeypatch)
    monkeypatch.setenv('CFM_ID_TRIAL_SOURCE_COMBINE', 'both')
    calls = []
    def call(q, stage):
        calls.append(stage)
        if stage == 'direct_draft':
            return draft
        if stage == 'joint_source_read':
            if 'scope' in json.loads(q['user_prompt'])['output_schema']['properties']:
                bad = deepcopy(packet)
                bad['reading']['network']['value']['nodes']['from_network'] = 'different'
                bad['reading']['targets'] = []
                return bad
            return deepcopy(packet['reading'])
        assert stage == 'joint_source_audit'
        return audit(c, json.loads(q['user_prompt'])['fields']['coverage']['candidate'])
    r = project.direct_then_verify(c, call, network=table, population_ate=True)
    assert calls == ['direct_draft', 'joint_source_read', 'joint_source_read', 'joint_source_audit']
    assert 'discarded_local_reading' in r['reader_selection']['attempts'][0]
    assert r['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert len(r['joint_entry']['reading']['targets']) == 2


@pytest.mark.parametrize('missing', [('design',), ('design', 'information')])
def test_unsettled_assignment_waits_for_independent_design_scope(tmp_path, monkeypatch, missing):
    from cfm_id import local_bundle_entry as entry
    c, _, table, packet = _wire(tmp_path, monkeypatch, missing)
    _, raw = combined.read_scope_and_local(c, table, None, lambda *_: packet)
    reading = local.inspect(c, raw)
    assert not entry.preview_input_gaps(reading)


def test_gap_objection_cannot_approve_or_ask_the_user(tmp_path, monkeypatch):
    from cfm_id import local_bundle_entry as entry
    from cfm_id_llm import source_gap_review
    c, _, table, packet = _wire(tmp_path, monkeypatch, ('information',))
    _, raw = combined.read_scope_and_local(c, table, None, lambda *_: packet)
    s = local.inspect(c, raw)
    def call(q, stage):
        assert stage == 'joint_source_audit'
        gap = _gap_packet(q)
        gap['findings'][0].update(cause='READING_OMISSION', question=None,
                                  evidence=[dict(source_id='science#L1')])
        return dict(audit(c, s), gap_review=gap)
    send = combined.with_gap_review(c, call, entry.preview_input_gaps)
    q = local.audit_request(c, s)
    local.check_audit_current(c, s, send(q, 'joint_source_audit'))
    proposed = entry.preview_input_gaps(s)
    req = source_gap_review.request(c, s, proposed,
                                   reading_contract=json.loads(q['user_prompt'])['reading_contract'])
    checked = source_gap_review.check(c, s, proposed, send(req, 'joint_gap_review'))
    assert checked['scientific_approval'] is False
    assert checked['findings'][0]['cause'] == 'READING_OMISSION'
    assert checked['findings'][0]['question'] is None
