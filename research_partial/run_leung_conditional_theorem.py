"""Fresh real-data conditional-theorem acceptance; not researcher approval."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from cfm_id.directed_event_binding import digest
from cfm_id.directed_event_contract import DirectedEventProblem, REQUIRED
from cfm_id.directed_event_solver import derive
from cfm_id.directed_event_verify import replay
from cfm_id.directed_event_exchange import execute_local
from .run_leung_network_reproduction import DATA_SHA, prepare, run as reproduce
from .run_leung_handoff import make_study


def declared_problem(study):
    explanations = {
        'full_vector_randomization': 'Full-source assignment is randomized independently of the potential-outcome schedule, conditional on W.',
        'consistency': 'Y_obs equals the outcome at the realized complete source-experiment assignment.',
        'fixed_pretreatment_references': 'The directed nomination event and evaluation populations are fixed before assignment.',
        'finite_conditional_first_moments': 'The declared wristband outcome is binary under every assignment; its absolute first moment is finite.',
        'declared_event_assignment_marginals': 'Within each recorded school, uniform fixed quotas in the four eligible strata give the stated event marginals; no coupling across schools is added.',
    }
    # Explicit hypothetical inputs for a theorem instance. These are not
    # inferred scientific approvals or edits to the empirical study materials.
    return DirectedEventProblem(study=deepcopy(study), premises={k: dict(
        state='ASSUMED_FOR_THEOREM', scope='FULL_SOURCE_EXPERIMENT',
        explanation=explanations[k],
        source='Conditional theorem declaration; Leung arXiv:1911.07085v4 Section 2 and Section 5.1; not empirical verification')
        for k in REQUIRED}, information=dict(role='SYMBOLIC_EXPERIMENTAL_POPULATION_LAW',
            nodes=sorted(set().union(*(set(t['members']) for t in study['targets']))),
            outcome='Y_obs', context='W', coverage='POSITIVE_OWN_AND_NOMINATED_EVENT_CELLS',
            finite_sample_is_population=False), assignment_law='ACTUAL_SOURCE_DESIGN_Q',
        outside_recorded_contexts='NO_INDEPENDENCE_OR_NO_INTERFERENCE_ADDED',
        proof_scope='IF_DECLARED_PREMISES_HOLD')


def changed(certificate):
    certificate['binding'] = digest({k: v for k, v in certificate.items() if k != 'binding'})
    return certificate


def negative_checks(certificate, problem, records):
    results = {}
    for name, modify in (
        ('formula_uses_wrong_own_state', lambda c: c['identified_formula'][0]['terms'][0].update(own=1-c['identified_formula'][0]['terms'][0]['own'])),
        ('wrong_formula_sign', lambda c: c['identified_formula'][0]['terms'][0].update(coefficient='-999')),
        ('proof_omits_randomization', lambda c: c['proof_steps'].pop(0)),
        ('claims_scientific_approval', lambda c: c.update(scientific_approval=True)),
        ('claims_unconditional_point', lambda c: c.update(status='POINT')),
    ):
        candidate = deepcopy(certificate)
        modify(candidate)
        try:
            replay(changed(candidate), problem)
        except ValueError as exc:
            results[name] = str(exc)
        else:
            raise AssertionError('Altered theorem accepted: ' + name)
    for state, expected in (('UNRESOLVED', 'NEEDS_PREMISE_DECLARATION'), ('REJECTED', 'METHOD_PREMISE_REJECTED')):
        payload = problem.model_dump(mode='python')
        payload['premises']['consistency']['state'] = state
        p = DirectedEventProblem.model_validate(payload)
        answer = derive(p)
        if answer['status'] != expected or answer['certificate'] is not None:
            raise AssertionError('Premise gate failed')
        results['consistency_' + state.lower()] = expected
    payload = problem.model_dump(mode='python')
    payload['information']['nodes'].pop()
    try:
        derive(DirectedEventProblem.model_validate(payload))
    except ValueError as exc:
        if str(exc) != 'SYMBOLIC_INFORMATION_DOES_NOT_COVER_TARGET':
            raise
        results['incomplete_population_operator'] = str(exc)
    else:
        raise AssertionError('Information coverage silently expanded')
    altered = deepcopy(records)
    altered[next(iter(altered))]['outcome'] += 1
    try:
        execute_local(certificate, problem, altered, expected_records_sha256=digest(records))
    except ValueError as exc:
        if str(exc) != 'SOURCE_RECORDS_CHANGED':
            raise
        results['changed_estimation_records'] = str(exc)
    else:
        raise AssertionError('Modified sample accepted')
    return results


def run(data_path, author_source):
    audit = reproduce(data_path, author_source)
    import pyreadr
    frame = next(iter(pyreadr.read_r(str(data_path)).values()))
    if hashlib.sha256(data_path.read_bytes()).hexdigest() != DATA_SHA:
        raise ValueError('SOURCE_CHANGED_DURING_RUN')
    _, data, refs, designs, _ = prepare(frame)
    study, records = make_study(data, refs, designs, audit)
    problem = declared_problem(study)
    result = derive(problem)
    certificate = json.loads(json.dumps(result['certificate']))
    restored = DirectedEventProblem.model_validate_json(problem.model_dump_json())
    checked = replay(certificate, restored)
    numerical = execute_local(certificate, restored, records, expected_records_sha256=digest(records))
    estimates = numerical['numerical_receipt']['estimates']
    if any(abs(estimates[k]['ht']-audit['estimates'][k]['author_ht']) > 1e-12 for k in estimates):
        raise AssertionError('Conditional theorem handoff changed the target')
    return dict(source_sha256=DATA_SHA, records=audit['records'], directed_links=audit['directed_links'],
        conditional_theorem=checked, conditional_certificate_sha256=certificate['binding'],
        estimates=estimates, negative_checks=negative_checks(certificate, problem, records),
        declared_premises={k: v.model_dump(mode='json') for k, v in problem.premises.items()},
        scientific_approval=False, public_pipeline_handoff=False, pfn_executed=False,
        old_undirected_core_changed=False, default_web_route_changed=False,
        source_conditions_inferred_or_auto_approved=False, full_causal_release_complete=False,
        participant_rows_exported=False, project_llm_calls=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--author-source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.data.resolve(), args.author_source.resolve())
    text = json.dumps(result, ensure_ascii=False, indent=2)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'summary.json').write_text(text, encoding='utf-8')
    print(json.dumps(dict(theorem=result['conditional_theorem'], estimates=result['estimates'],
        rejected_cases=len(result['negative_checks']), full_causal_release_complete=False), indent=2))


if __name__ == '__main__':
    main()
