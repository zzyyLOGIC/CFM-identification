"""Preliminary checks must not certify a result or substitute missing facts."""
from copy import deepcopy

import pytest

from cfm_id import network_requirement_checks as checks
from cfm_id_llm import joint_reading, local_bundle_reading, network_existing_reading
from demo.tests.test_network_existing_entry import fixture as policies
from demo.tests.test_local_bundle_entry import fixture as local


def pending(case, s, reader=network_existing_reading):
    missing = reader is local_bundle_reading
    audit = dict(binding=joint_reading.binding(case, s), scientific_approval=False,
                 findings=[dict(field=k, verdict='NEEDS_CLARIFICATION'
                                if missing and k == 'design' else 'MATCH') for k in reader.fields(s)])
    e = dict(reading=s, audit=audit)
    if missing:
        audit['design_scope'] = dict(basis='EXPLICIT_JOINT_RULE', rule='INDEPENDENT_UNITS',
                                     missing_parameter='UNIT_PROBABILITIES')
        e.update(state='NEEDS_INPUT', reason_code='SOURCE_AMBIGUITY',
                 gap_reviews=[dict(findings=[dict(field='design', cause='MISSING_IN_SOURCE')])])
    else:
        e.update(state='UNSUPPORTED', reason_code='REQUIRED_PREMISE_NOT_ADOPTED',
                 audited_stopping_conditions=[c for c in s['conditions'] if c['status']=='NOT_ADOPTED'])
    return dict(joint_entry=e, backend_called=False, independent_replay=False,
                estimation_handoff_allowed=False, scientific_approval=False)


def contrast():
    case, s = policies()
    t = s['target']['value']
    t.update(quantity='DIFFERENCE', reference_components=[t['components'].pop()])
    for item in t['components'] + t['reference_components']:
        item['probability'] = None
    s['conditions'][1]['status'] = 'NOT_ADOPTED'
    return case, s


def test_draw_probability_and_source_coverage_are_separate():
    case, s = contrast()
    s['design']['value']['propensities']['A'] = '1/3'
    s['information']['value']['assignment_cells'].pop(0)
    r = pending(case, s)
    before = deepcopy(r)
    note = checks.annotate(case, r)['joint_entry'].pop('network_checks')
    assert r == before
    assert note['diagnostic_only'] and note['outcome_count'] == 2
    assert [(p['arm'], p['draw_probability'], p['in_source']) for p in note['plans']] == [
        ('first', '1/6', True), ('reference', '1/3', False)]


@pytest.mark.parametrize('change', ['missing_audit','duplicate','stale','other_premise',
                                     'wrong_scope','exposure','restriction','no_design'])
def test_uncertain_or_different_study_cannot_reuse_the_note(change):
    case, s = contrast()
    if change == 'other_premise':
        s['conditions'][0]['status'] = 'NOT_ADOPTED'
    elif change == 'wrong_scope':
        s['information']['value']['same_scope'] = False
    elif change == 'exposure':
        s['information']['value']['operator'] = 'NODE_SIGNATURE_MEANS'
    elif change == 'restriction':
        s['remaining'].append(dict(status='ADOPTED', statement='one outcome restriction', evidence=[]))
    elif change == 'no_design':
        s['design']['value'] = None
    r = pending(case, s)
    e = r['joint_entry']
    e['network_checks'] = {'diagnostic_only': True}
    findings = e['audit']['findings']
    if change == 'missing_audit':
        findings.clear()
    elif change == 'duplicate':
        findings[-1] = findings[0]
    elif change == 'stale':
        case['business_question'] += ' changed'
    checks.annotate(case, r)
    assert 'network_checks' not in e


def test_peer_states_do_not_imply_a_chance_of_selection(tmp_path):
    case, _, _, raw = local(tmp_path)
    raw['targets'] = raw['targets'][:1]
    raw['design']['value'] = None
    raw['exposure']['value']['grouping'] = 'exact_treated_neighbor_count'
    for count in (1, 4):
        raw['targets'][0]['value']['first']['exposure'] = count
        s = local_bundle_reading.inspect(case, deepcopy(raw))
        r = pending(case, s, local_bundle_reading)
        before = deepcopy(r)
        note = checks.annotate(case, r)['joint_entry'].pop('network_checks')
        assert r == before
        assert len(note['unreachable']) == (0 if count == 1 else 2)
        assert note['missing_parameter'] == 'UNIT_PROBABILITIES'
        assert note['diagnostic_only'] and 'plans' not in note
        r['joint_entry']['gap_reviews'][0]['findings'][0]['cause'] = 'READER_ERROR'
        assert 'network_checks' not in checks.annotate(case, r)['joint_entry']
