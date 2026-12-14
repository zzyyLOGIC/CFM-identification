"""The same confirmation boundary applies to each type of bounded follow-up."""
from copy import deepcopy
import json

import pytest

from cfm_id import direct_verification, joint_natural_entry, project
from cfm_id_llm import source_revision
from cfm_id_llm.compact_study import digest
from cfm_id_llm.network_source_route import continuation
from demo.tests import test_coding_clarification as codes
from demo.tests import test_network_clarification as networks


@pytest.fixture(params=['iv', 'dag', 'design', 'information', 'both'])
def followup(request, tmp_path, monkeypatch):
    kind = request.param
    if kind in ('dag', 'iv'):
        monkeypatch.setenv('CFM_ID_TRIAL_OUTCOME_CODING', '1')
        provider = codes.Provider('1')
        case, old, handoff = codes.start(kind, provider)
        report = project.direct_then_verify(case, provider, population_ate=True, clarification_handoff=handoff)
        assert provider.stages == ['joint_code_read', 'joint_code_audit']
    else:
        gaps = ('design', 'information') if kind == 'both' else (kind,)
        data = networks.scenario(tmp_path, monkeypatch, gaps)
        _, old, case, _, handoff, _ = data
        stages = []
        report = networks.run(data, stages)
        assert stages == ['joint_network_update_read', 'joint_network_update_audit']
    sheet = report['condition_review']
    review = dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                  decisions={item['code']:'ADOPTED' for item in sheet['items']})
    return kind, case, old, handoff, report, review


def test_revision_matches_the_exact_original_and_revised_study(followup):
    kind, case, old, handoff, report, review = followup
    rev = report['study_revision']
    assert rev['previous_reading_binding'] == handoff['previous_reading_binding']
    assert rev['reply_source_ids'] == handoff['reply_source_ids']
    assert rev['previous_case_sha256'] == old['joint_entry']['case_sha256']
    assert rev['reading_binding'] == report['condition_review']['reading_binding']
    assert digest(rev) == report['condition_review']['study_revision_sha256']
    changes = {tuple(item['path']) for item in rev['changes']}
    assert not any(p[0] in ('conditions','targets','network','exposure','constraints') for p in changes)
    if kind == 'iv':
        assert ('study','value','binary_coding','outcome') in changes
    elif kind == 'dag':
        assert ('requested_probability','value','event','Y') in changes
    else:
        for field in ('design', 'information'):
            assert ((field,) in changes) == (kind in ('both', field))
    assert not report.get('review_record') and not report['scientific_approval']
    out = joint_natural_entry.complete(case, report, review)
    assert direct_verification.replay(case, out['draft'], json.loads(json.dumps(out)))
    assert out['study_revision'] == rev
    for fault in ('receipt', 'previous', 'patch', 'reply', 'rev', 'strip', 'rewrite'):
        bad = deepcopy(out)
        delta = bad['study_revision']
        if fault == 'receipt':
            bad.pop(rev['receipt'])
        if fault == 'previous':
            bad[rev['receipt']]['previous_reading_binding'] = 'a' * 64
        if fault == 'patch':
            delta['changes'][0]['before'] = 'changed'
        if fault == 'reply':
            delta['reply_source_ids'] = ['user_reply_other']
        if fault in ('rev', 'strip'):
            bad.pop('study_revision')
        if fault == 'strip':
            bad.pop(rev['receipt'])
            bad['condition_review'].pop('study_revision_sha256')
            bad['condition_review'].pop('network_update_sha256', None)
        if fault == 'rewrite':
            delta['changes'][0]['before'] = 'revised history'
            bad['condition_review']['study_revision_sha256'] = digest(delta)
        assert not direct_verification.replay(case, out['draft'], bad), fault
        with pytest.raises(ValueError):
            joint_natural_entry.complete(case, bad, review)


def test_revision_does_not_authorize_a_decision_or_an_edited_source(followup):
    _, case, old, handoff, report, review = followup
    original = dict(case, sources=case['sources'][:-len(handoff['reply_source_ids'])])
    for flag in ('independent_replay','production_admission','scientific_approval','estimation_handoff_allowed'):
        context = continuation(case, original, dict(old, **{flag:True}), guarded_updates=True)
        assert not (set(context or {}) & {'local_update_seed','coding_seed'})
    edited = deepcopy(case)
    edited['business_question'] += ' Only consider the first district.'
    for source, ctx in [(edited, handoff), (case, dict(handoff, scientific_approval=True)),
                        (case, dict(handoff, coding_seed={}, local_update_seed={}))]:
        assert source_revision.resume(source,ctx,None,network=None,enabled=True) == (None,None)
    with pytest.raises(ValueError):
        joint_natural_entry.complete(case, report, dict(review, binding=handoff['previous_reading_binding']))


def test_revision_rejects_changed_population_and_preserves_missing_versus_null():
    old = {'target':{'value':{'population':'all'}}}
    new = deepcopy(old)
    new['target']['value']['event'] = None
    event = ('target','value','event')
    assert source_revision.check_revision(old, new, {event}) == [{'path':list(event)}]
    assert source_revision.check_revision(new, old, {event}) == [{'path':list(event), 'before':None}]
    for field in ('population','weight','direction'):
        with pytest.raises(ValueError, match='PROTECTED'):
            source_revision.check_revision(old, new, {event, ('target', 'value', field)})


@pytest.mark.parametrize('matches,code,extra', [
    (None, 'coding unknown', True), (None, '0', False), (False, 'coding unknown', False)])
def test_source_scope_and_unresolved_event_share_one_gap_review(matches, code, extra):
    case, reading, _ = codes.pending_event_without_note(code)
    reading['dag_information']['value']['matches_target'] = matches
    plan = codes.dag.prepared(case, reading)
    gaps = joint_natural_entry.proposed_gaps(plan)
    if matches is False:
        assert not gaps and not plan['clarification_questions']
        assert plan['joint_entry']['state'] == 'UNSUPPORTED'
        assert plan['joint_entry']['reason_code'] == 'TARGET_DATA_SCOPE_MISMATCH'
    else:
        assert set(gaps) == ({'dag_information','requested_probability'} if extra else {'dag_information'})
    if extra:
        assert gaps['requested_probability']['reason_code'] == 'DAG_EVENT_CODING_REQUIRED'
        assert gaps['requested_probability']['proposed_questions'] != gaps['dag_information']['proposed_questions']
    assert not plan.get('condition_review') and not plan.get('proof')


@pytest.mark.parametrize('fault', ['none', 'outer', 'nested', 'seed', 'legacy_missing', 'legacy'])
def test_a_single_model_binding_still_checks_both_source_identities(tmp_path, monkeypatch, fault):
    data = networks.scenario(tmp_path, monkeypatch)
    _, _, case, _, ctx, raw = data
    seed = ctx['local_update_seed']
    assert seed['scope_binding'] == networks.route.binding(case)
    if fault.startswith('legacy'):
        seed.pop('scope_binding')
        seed['binding'] = digest({k:v for k,v in seed.items() if k != 'binding'})
        raw['binding'] = seed['binding']
    request = networks.change._read_request(case,ctx,seed,['design'])
    body = json.loads(request['user_prompt'])
    schema = body['output_schema']['$defs']['Scope']
    assert ('binding' in schema['properties']) == fault.startswith('legacy')
    assert ('binding' in schema['required']) == fault.startswith('legacy')
    assert ('scope_binding' in body) == fault.startswith('legacy')
    if fault not in ('legacy', 'nested'):
        raw['scope'].pop('binding')
    if fault=='outer':
        raw['binding'] = raw['binding'][:-1]
    if fault=='nested':
        raw['scope']['binding'] = raw['scope']['binding'][:-2]
    if fault=='seed':
        seed['scope_binding'] = 'x'*64
        seed['binding'] = digest({k:v for k,v in seed.items() if k != 'binding'})
        raw['binding'] = seed['binding']
    calls = []
    if fault in ('none', 'legacy'):
        out = networks.run(data, calls)
        assert calls == ['joint_network_update_read','joint_network_update_audit']
        assert out['reader_selection']['source_scope']['binding'] == networks.route.binding(case)
        assert out['joint_entry']['state'] == 'REVIEW_REQUIRED'
    else:
        with pytest.raises(networks.Restart):
            networks.run(data, calls)
        assert calls[-1] == 'direct_draft' and 'joint_network_update_audit' not in calls
