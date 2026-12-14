from copy import deepcopy
from fractions import Fraction
import pytest
from examples.store_policy_mixture import materials, run_synthetic
from cfm_id import joint_natural_entry as entry
from cfm_id.network_joint_projection import project, replay_projection
from cfm_id_llm import joint_reading as reader


@pytest.mark.parametrize('first,second,known,lower,upper', [
    ('1/2',None,False,'1/2','1/2'), ('3/4',None,False,'1/4','3/4'),
    ('3/4','1/2',False,'-1/4','1/4'), ('3/4','1/2',True,'1/4','1/4'),
    ('1/2','3/4',True,'-1/4','-1/4')])
def test_source_to_joint_certificate(first, second, known, lower, upper):
    case, reading = materials(first, second, known_x=known)
    result = run_synthetic(case, reading)['result']
    cert = result['joint_entry']['native_result']['certificate']
    assert (Fraction(cert['lower']), Fraction(cert['upper'])) == (Fraction(lower), Fraction(upper))
    assert result['joint_entry']['state'] == ('POINT' if lower == upper else 'PARTIAL')


@pytest.mark.parametrize('conflict', [False, True])
def test_reordered_identical_laws_still_check_feasibility(conflict):
    case, reading = materials('1/2','1/2', conflict=conflict)
    reading['network_target']['value']['second'].reverse()
    result = run_synthetic(case, reading)['result']
    assert result['joint_entry']['state'] == ('INCOMPATIBLE' if conflict else 'POINT')
    if not conflict:
        assert Fraction(result['joint_entry']['native_result']['certificate']['lower']) == 0


@pytest.mark.parametrize('bad', ['-1/2','2/3','NaN','1/0'])
def test_invalid_probabilities_are_not_normalized(bad):
    case, reading = materials()
    reading['network_target']['value']['first'][0]['probability'] = bad
    with pytest.raises(ValueError):
        project(reading, reader.sources(case))


def test_full_assignment_required_even_on_zero_mass():
    case, reading = materials('1')
    del reading['network_target']['value']['first'][1]['assignment']['B']
    with pytest.raises(ValueError, match='COMPLETE_BINARY'):
        project(reading, reader.sources(case))


def test_changed_probability_invalidates_projection_and_review():
    case, reading = materials()
    p, receipt = project(reading, reader.sources(case))
    result = run_synthetic(case, reading)['result']
    changed = deepcopy(reading)
    changed['network_target']['value']['first'][0]['probability'] = '3/4'
    changed['network_target']['value']['first'][1]['probability'] = '1/4'
    assert not replay_projection(changed, reader.sources(case), p, receipt)
    result['joint_entry']['reading'] = reader.inspect(case, changed)
    assert not entry.replay(case, result['draft'], result)


def test_fixed_assignment_matches_degenerate_mixture():
    case, reading = materials('1')
    mixture, _ = project(reading, reader.sources(case))
    reading['network_target']['value']['first'] = {'A':1,'B':1}
    fixed, receipt = project(reading, reader.sources(case))
    assert fixed == mixture
    assert replay_projection(reading, reader.sources(case), fixed, receipt)


def test_independent_replay_rejects_wrong_target_even_if_builder_agrees(monkeypatch):
    from cfm_id import network_joint_projection as projection
    from cfm_id_bridge.scientific_binding import sha

    case, reading = materials('3/4', '1/2')
    catalog = reader.sources(case)
    problem, receipt = project(reading, catalog)
    cell = next(k for k, v in problem['target'].items() if Fraction(v))
    problem['target'][cell] = str(Fraction(problem['target'][cell]) + 1)
    receipt['problem_sha256'] = sha(problem)
    # Simulate a faulty builder that reproduces its own incorrect coefficient.
    monkeypatch.setattr(projection, 'project', lambda *args: (problem, receipt))
    assert not replay_projection(reading, catalog, problem, receipt)


def test_missing_mean_sufficiency_never_executes():
    from demo.tests.joint_fixtures import prepared
    case, reading = materials()
    next(c for c in reading['conditions'] if c['code']=='mean_sufficiency')['status'] = 'UNDECIDED'
    result = prepared(case, reading)
    # This premise is already proposed and cited: confirm it once, without
    # treating the existing material as missing or executing before adoption.
    assert result['joint_entry']['state'] == 'REVIEW_REQUIRED'
    assert result['condition_review'] and not result.get('independent_replay')
    assert not result['backend_called']


def test_duplicate_lists_share_coordinates_and_exact_mass():
    case, reading = materials()
    original, _ = project(reading, reader.sources(case))
    rows = reading['network_target']['value']['first']
    rows[0]['probability'] = '1/3'
    rows.append(dict(assignment={'A':1,'B':1}, probability='1/6'))
    split, receipt = project(reading, reader.sources(case))
    assert split == original
    assert replay_projection(reading, reader.sources(case), split, receipt)


@pytest.mark.parametrize('value', [True, '1', 0.5])
def test_assignment_encoding_is_not_coerced(value):
    case, reading = materials()
    reading['network_target']['value']['first'][0]['assignment']['A'] = value
    with pytest.raises(ValueError):
        reader.inspect(case, reading)


@pytest.mark.parametrize('first,second,expected', [
    ('1/2', None, ('1/2','1/2')),
    ('3/4', '1/2', ('-1/4','1/4')),
])
def test_homepage_routes_mixtures_to_the_joint_model(first, second, expected):
    from cfm_id import project as homepage
    from cfm_id_llm import network_source_route as route
    from demo.tests.joint_fixtures import audit_fields
    from demo.tests.joint_fixtures import prepared

    case, reading = materials(first, second)
    evidence = reading['family']['evidence']
    def claim(value):
        return dict(value=value, evidence=evidence)
    scope = dict(binding=route.binding(case), scientific_approval=False, single_question=claim(True),
                 assignment=claim('RANDOMIZED'), mean_constraints=claim('DECLARED'),
                 target=claim('FINITE_POLICY_MIXTURE_CONTRAST' if second else 'FINITE_POLICY_MIXTURE_MEAN'),
                 policy_information=claim('BOUNDED_MEAN_MODEL'))
    audit = prepared(case, reading)['joint_entry']['audit']
    from demo.tests.joint_fixtures import aligned_scope
    audit.update(aligned_scope(reading))
    audit.update(audit_fields(reading))
    from demo.tests.joint_fixtures import complete_network_audit
    audit.update(complete_network_audit(evidence, evidence[0]['quote']))
    replies = dict(direct_draft=dict(verification_route='NETWORK_FINITE_POLICY'),
                   network_source_route=scope, joint_source_read=reading, joint_source_audit=audit)
    result = homepage.direct_then_verify(case, lambda request, stage: replies[stage], population_ate=True)
    assert result['reader_selection']['reader'] == 'NETWORK_JOINT_MEANS'
    assert result['joint_entry']['state'] == 'REVIEW_REQUIRED'
    sheet = result['condition_review']
    result = entry.complete(case, result, dict(binding=sheet['binding'], authority='SYNTHETIC_TEST',
                            decisions={row['code']:'ADOPTED' for row in sheet['items']}))
    certificate = result['joint_entry']['native_result']['certificate']
    assert (certificate['lower'], certificate['upper']) == expected
    assert entry.replay(case, result['draft'], result)


@pytest.mark.parametrize('constraints,information,expected', [
    ('NOT_STATED','FULL_ASSIGNMENT_INFORMATION','NETWORK_FINITE_POLICY'),
    ('NOT_STATED','SIGNATURE_MEANS','NETWORK_FINITE_POLICY'),
    ('NOT_STATED','BOUNDED_MEAN_MODEL','NETWORK_JOINT_MEANS'),
    ('DECLARED','FULL_ASSIGNMENT_INFORMATION','NETWORK_JOINT_MEANS'),
])
def test_mixture_routing_uses_declared_model(constraints, information, expected):
    from cfm_id_llm.network_source_route import select
    scope = {k:{'value':v} for k,v in dict(single_question=True, target='FINITE_POLICY_MIXTURE_MEAN',
             assignment='RANDOMIZED', mean_constraints=constraints, policy_information=information).items()}
    assert select(scope) == expected
