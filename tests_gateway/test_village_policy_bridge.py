"""Target integrity and scientific boundary of the local real-study probe."""
import json

import pytest

from research_partial.village_policy_bridge import (digest, prepare, reference_estimate,
                                                   release_status, verify_package)


def example():
    records = [dict(source_row=i+1, policy=i//2, outcome=float(v), published_village_id=None)
               for i, v in enumerate([1, 3, 4, 6, 7, 9])]
    target = dict(unit='village', weighting='equal_village', population_rows=list(range(1, 7)),
                  outcome='CallsReceived', operation='FIRST_MINUS_SECOND', first=1, second=0,
                  policy_codes=[0, 1, 2], assignment_marginals={'0':'1/3', '1':'1/3', '2':'1/3'},
                  information_role='FINITE_SAMPLE')
    conditions = [dict(id='no_between_village_interference', source_status='NOT_ESTABLISHED')]
    return records, target, prepare(records, target, {'role':'SYNTHETIC_TEST_ONLY'}, conditions)


def test_json_round_trip_and_native_expression_execution():
    pytest.importorskip("pfn_pipeline._internal.estimation", reason="Optional full-team estimator; mathematical ID/replay is tested independently")
    records, _, p = example()
    p = json.loads(json.dumps(p))
    got = reference_estimate(p, records)
    assert got['native_expression_evaluated'] and got['difference'] == pytest.approx(3)
    assert got['known_design_ht'] == pytest.approx(3)
    assert release_status(p)['state'] == 'NEEDS_SCIENTIFIC_REVIEW'
    assert not got['causal_release_allowed'] and not got['pfn_executed']


@pytest.mark.parametrize('kind', ['reversed_contrast', 'outcome', 'population', 'weights'])
def test_changed_target_cannot_reuse_old_certificate_even_if_outer_digest_is_recomputed(kind):
    records, _, p = example()
    if kind == 'reversed_contrast':
        p['target']['first'], p['target']['second'] = 0, 1
    elif kind == 'outcome':
        p['target']['outcome'] = 'different_measure'
    elif kind == 'population':
        p['target']['population_rows'] = list(range(2, 8))
    else:
        p['target']['weighting'] = 'household_population'
    p['binding'] = digest({k:v for k,v in p.items() if k != 'binding'})
    with pytest.raises(ValueError):
        verify_package(p, records)


def test_changed_record_is_not_silently_reused():
    records, _, p = example()
    records[0]['outcome'] += 1
    with pytest.raises(ValueError, match='DATA_CHANGED'):
        reference_estimate(p, records)


def test_tampered_formula_rejected_by_native_replay():
    from cfm_id_bridge.scientific_binding import sha
    records, _, p = example()
    p['certificate']['functional'] = {'operation':'MARGINAL', 'keep':['Y'], 'of':{'operation':'OBSERVED_JOINT'}}
    p['certificate']['certificate_sha256'] = sha({k:v for k,v in p['certificate'].items() if k != 'certificate_sha256'})
    p['binding'] = digest({k:v for k,v in p.items() if k != 'binding'})
    with pytest.raises(ValueError, match='CERTIFICATE_REPLAY_FAILED'):
        reference_estimate(p, records)


def test_sample_cannot_be_promoted_to_population_information():
    records, target, _ = example()
    target['information_role'] = 'KNOWN_POPULATION_LAW'
    with pytest.raises(ValueError, match='SAMPLE_IS_NOT_POPULATION_LAW'):
        prepare(records, target, {}, [])


def test_missing_arm_cannot_be_assigned_zero_mean():
    records, target, _ = example()
    records = records[:4]
    target['population_rows'] = [r['source_row'] for r in records]
    with pytest.raises(ValueError, match='POLICY_SAMPLE_MISSING'):
        prepare(records, target, {}, [])


def test_scientific_conditions_are_not_auto_approved_even_when_claimed_supported():
    records, target, _ = example()
    p = prepare(records, target, {}, [dict(id='condition', source_status='EXPLICIT_DESIGN')])
    assert release_status(p)['needs_explicit_research_adoption']
    assert release_status(p)['causal_estimate'] is None
