"""Conditional bounds, fixed targets, and finite-data/identified-set separation."""
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product

import pytest

from cfm_id import symbolic_mean_joint as route
from cfm_id_bridge.scientific_binding import sha
from research_partial import network_mean_sensitivity as pilot


def target():
    return dict(unit='network_diffusion_process', weighting='EQUAL_TRIALS',
                operation='FIRST_MINUS_SECOND', first=1, second=0,
                units='fraction of human participants registered',
                population='Fixed study networks', trial_ids=[1, 2, 3, 4, 5, 6])


def prepared(share='1/2'):
    return pilot.prepare(target(), {'test': 'Explicit mathematical model fixture; no real study approval.'},
                         first_share=share, separated_networks=True)


@pytest.mark.parametrize('share', ['1/2', '1/3'])
def test_symbolic_joint_certificate_matches_bounded_mean_algebra(share):
    package = pilot.certify(prepared(share))
    p = Q(share)
    assert route.replay(package['certificate'], package['problem'])
    # Covers both signs, clipping, endpoints, and point/partial limits. Replay
    # proves symbolic regions; this grid independently checks the causal reduction.
    for m1, m0, delta in product(map(Q, ('0', '2/5', '1')), repeat=3):
        value = route.evaluate(package['certificate'], package['problem'],
                               dict(m1=str(m1), m0=str(m0), delta=str(delta)))
        offset = p*m1 - (1-p)*m0
        lower = offset + (1-p)*max(0, m1-delta) - p*min(1, m0+delta)
        upper = offset + (1-p)*min(1, m1+delta) - p*max(0, m0-delta)
        assert Q(value['lower']) == lower and Q(value['upper']) == upper
        if delta == 0:
            assert lower == upper == m1-m0
        if delta == 1:
            assert lower == offset-p and upper == offset+1-p


def test_published_sample_values_are_not_population_or_confidence_bounds():
    package = pilot.certify(prepared())
    common = dict(target=target(), m1='32263/60000', m0='11477/30000', source_binding='table-fixture')
    point = pilot.evaluate_sample(package, **common, delta='0')
    weak = pilot.evaluate_sample(package, **common, delta='1')
    assert point['lower'] == point['upper'] == '3103/20000'
    assert (weak['lower'], weak['upper']) == ('-16897/40000', '23103/40000')
    assert point['target_sha256'] == weak['target_sha256']
    assert weak['state'] == 'SAMPLE_PLUGIN_ONLY'
    for k in ('confidence_interval', 'population_endpoints_known', 'scientific_approval',
              'production_admission', 'delta_from_paper', 'pfn_executed'):
        assert weak[k] is False
    assert package['public_review']['state'] == 'REVIEW_REQUIRED'
    assert package['public_review']['backend_called'] is False


@pytest.mark.parametrize('separated', [False, None])
def test_removing_network_isolation_stops_instead_of_reusing_manski(separated):
    result = pilot.prepare(target(), {}, separated_networks=separated)
    assert result['reason'] == 'BETWEEN_NETWORK_INTERFERENCE_NOT_EXPRESSED'
    assert result['problem'] is None
    with pytest.raises(ValueError, match='SCENARIO_NOT_PREPARED'):
        pilot.certify(result)


def test_adopted_extra_condition_cannot_be_dropped():
    result = pilot.prepare(target(), {}, separated_networks=True,
                           adopted_extra_restrictions=['individual monotone response'])
    assert result['reason'] == 'ADDITIONAL_RESTRICTIONS_NOT_EXPRESSED'
    assert result['problem'] is None


def test_target_and_weight_changes_cannot_reuse_comparison():
    changed = target(); changed['weighting'] = 'PARTICIPANT_COUNT'
    assert pilot.prepare(changed, {}, separated_networks=True)['state'] == 'UNSUPPORTED'
    package = pilot.certify(prepared())
    with pytest.raises(ValueError, match='TARGET_CHANGED'):
        pilot.evaluate_sample(package, target=changed, m1='1/2', m0='1/3', delta='0', source_binding='test')
    before = prepared(); before['target']['trial_ids'].pop()
    with pytest.raises(ValueError, match='TARGET_CHANGED'):
        pilot.certify(before)


def test_sample_and_pending_conditions_do_not_bypass_existing_review():
    source = prepared()['problem']
    sample = deepcopy(source); sample['information'] = 'FINITE_SAMPLE'
    assert route.prepare(sample)['reason_code'] == 'SAMPLE_IS_NOT_POPULATION_INFORMATION'
    pending = deepcopy(source); pending['constraints'][0]['adoption'] = 'UNDECIDED'
    assert route.prepare(pending)['reason_code'] == 'SCIENTIFIC_DECISION_UNRESOLVED'
    assert route.submit(source, None)['state'] == 'REVIEW_REQUIRED'


def test_tampered_certificate_is_rejected_even_after_rehash():
    package = pilot.certify(prepared())
    cert = package['certificate']
    cert['lower'][0]['value'][0] = '99'
    cert['certificate_sha256'] = sha({k:v for k,v in cert.items() if k != 'certificate_sha256'})
    package['binding'] = sha({k:v for k,v in package.items() if k != 'binding'})
    with pytest.raises(ValueError, match='SYMBOLIC_CERTIFICATE_INVALID'):
        pilot.evaluate_sample(package, target=target(), m1='1/2', m0='1/3', delta='1', source_binding='test')


@pytest.mark.parametrize('delta', ['-1/10', '11/10'])
def test_sensitivity_parameter_outside_mean_scale_is_rejected(delta):
    with pytest.raises(ValueError, match='OUTSIDE_DECLARED_DOMAIN'):
        pilot.evaluate_sample(pilot.certify(prepared()), target=target(), m1='1/2', m0='1/3',
                              delta=delta, source_binding='test')


def test_sample_source_is_required():
    with pytest.raises(ValueError, match='SAMPLE_SOURCE_BINDING_REQUIRED'):
        pilot.evaluate_sample(pilot.certify(prepared()), target=target(), m1='1/2', m0='1/3',
                              delta='0', source_binding='')
