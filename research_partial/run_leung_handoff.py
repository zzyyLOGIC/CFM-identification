"""Fresh-source acceptance for the local directed-event binding; no public release."""
import argparse
from copy import deepcopy
from fractions import Fraction as F
import json
from pathlib import Path

from pydantic import ValidationError
from pfn_pipeline._internal.identification.schemas import NetworkExposureSpec
from . import directed_event_handoff as bridge
from .run_leung_network_reproduction import DATA_SHA, prepare, run as reproduce


def make_study(data, references, designs, audit):
    nodes = data.UID.astype(int).astype(str).tolist()
    eligible = dict(zip(nodes, data.STRB.gt(0)))
    targets = []
    for name, kind, members in (
        ('invitation', 'OWN_INVITATION', [n for n in nodes if eligible[n]]),
        ('peer', 'ANY_NOMINATED_INVITED', [n for n in nodes if any(eligible[r] for r in references[n])]),
    ):
        targets.append(dict(id=name, kind=kind, members=members, weighting='EQUAL_PERSON', first=1, second=0))
    conditions = [
        dict(id='invitation_assignment', scope='MARGINAL_EVENT_PROBABILITY',
             basis='AUTHOR_SECTION_5_1_AND_CODE', statement='Within each school, four strata of 16 eligible students, eight invited per stratum.'),
        dict(id='consistency', scope='CAUSAL_IDENTIFICATION_PREMISE',
             basis='THEOREM_PREMISE_NOT_EMPIRICAL_VERIFICATION', statement='Recorded outcome corresponds to the realized full assignment.'),
        dict(id='measurement', scope='RELEASED_OUTCOME_AND_MEASURED_EXPOSURE',
             basis='AUTHOR_CODE_REPRODUCTION_ONLY', statement='Use released WRISTOW2 and matched directed ST nominations; missingness is not resolved.'),
        dict(id='ani', scope='ASYMPTOTIC_INFERENCE_NOT_EXECUTED',
             basis='PAPER_REQUIREMENT_NOT_VERIFIED', statement='ANI and topology conditions are not checked by this numerical bridge.'),
        dict(id='cross_school_design', scope='FULL_DESIGN_TARGET_BINDING',
             basis='NO_NEW_JOINT_LAW_DECLARED', statement='Per-school marginal event probabilities do not assert cross-school independence or no interference.'),
    ]
    study = dict(version=bridge.VERSION, node_order=nodes,
        designs={str(k): d.model_dump(mode='json') for k, d in designs.items()},
        references={n: sorted(references[n]) for n in nodes}, targets=targets,
        outcome_definition='Released ICPSR WRISTOW2 orange-wristband indicator; retain source missing-response coding.',
        source_manifest=dict(data_sha256=DATA_SHA, author_commit=audit['author_code_commit'],
            publication='Leung 2022, author arXiv v4 Section 5.1/Table I',
            unmatched_nomination_slots=audit['unmatched_nonnegative_nomination_slots'],
            self_nominations=audit['source_self_nominations'],
            raw_response_missing={k: v['missing_raw_wristband_response'] for k, v in audit['estimates'].items()}),
        conditions=conditions, additional_constraints=[], data_role='FINITE_SAMPLE',
        direction='NOMINATOR_TO_NOMINEE', target_semantics=bridge.SEMANTICS)
    records = {n: dict(invited=int(r.TREAT == 1), outcome=float(r.WRISTOW2))
               for n, r in zip(nodes, data.itertuples())}
    return study, records


def refresh_binding(package):
    package['study_sha256'] = bridge.digest(package['study'])
    package['binding'] = bridge.digest({k: v for k, v in package.items() if k != 'binding'})


def negative_checks(package, study, records):
    outcomes = {}
    def reject(name, candidate, expected_code):
        refresh_binding(candidate)  # A new self-hash must not legitimise altered input.
        try:
            bridge.verify_package(candidate, study, bridge.digest(records))
        except ValueError as exc:
            if str(exc) != expected_code:
                raise AssertionError((name, str(exc), expected_code)) from exc
            outcomes[name] = expected_code
        else:
            raise AssertionError('Accepted changed package: ' + name)
    candidate = deepcopy(package)
    source, target = next((n, r) for n, refs in study['references'].items() for r in refs
                          if n != r and n not in study['references'][r])
    candidate['study']['references'][source].remove(target)
    candidate['study']['references'][target].append(source)
    reject('reverse_direction_and_rehash', candidate, 'SOURCE_TARGET_BINDING_CHANGED')
    candidate = deepcopy(package)
    people = candidate['study']['targets'][0]['members']
    people[0] = next(n for n in study['node_order'] if n not in people)
    reject('same_size_different_population', candidate, 'SOURCE_TARGET_BINDING_CHANGED')
    candidate = deepcopy(package)
    candidate['study']['targets'][1]['kind'] = 'OWN_INVITATION'
    reject('replace_peer_target_with_own_target', candidate, 'SOURCE_TARGET_BINDING_CHANGED')
    candidate = deepcopy(package)
    candidate['study']['conditions'][0]['statement'] = 'Every student receives an independent coin flip.'
    reject('replace_randomization_description', candidate, 'SOURCE_TARGET_BINDING_CHANGED')
    candidate = deepcopy(package)
    row = next(iter(candidate['joint_support'].values()))
    high = max(row, key=lambda k: F(row[k])); low = min(row, key=lambda k: F(row[k]))
    row[high] = str(F(row[high])-F(1, 100)); row[low] = str(F(row[low])+F(1, 100))
    reject('change_probability_preserving_sum', candidate, 'INDEPENDENT_SUPPORT_REPLAY_FAILED')
    candidate = deepcopy(package)
    term = candidate['target_terms']['peer'][0]
    term['coefficient'] = str(F(term['coefficient'])+F(1, 100))
    reject('change_marginalization_weight', candidate, 'MEAN_OPERATOR_REPLAY_FAILED')
    candidate = deepcopy(package)
    candidate['target_terms']['peer'].pop()
    reject('drop_required_mean_term', candidate, 'POSITIVE_SUPPORT_MEAN_TERM_MISSING')
    candidate = deepcopy(package)
    candidate['scientific_approval'] = True
    reject('upgrade_to_scientific_approval', candidate, 'RESEARCH_AUDIT_CANNOT_APPROVE_CAUSAL_RELEASE')
    changed = deepcopy(records)
    changed[next(iter(changed))]['outcome'] += 1
    try:
        bridge.execute_reference(package, study, changed)
    except ValueError as exc:
        if str(exc) != 'SOURCE_RECORDS_CHANGED':
            raise
        outcomes['change_outcome_after_binding'] = str(exc)
    else:
        raise AssertionError('Changed record accepted')
    extra = deepcopy(study)
    extra['additional_constraints'] = ['An extra outcome restriction was adopted.']
    try:
        bridge.make_package(extra, bridge.digest(records))
    except ValueError as exc:
        if str(exc) != 'TARGET_OR_EXTRA_CONSTRAINT_NOT_SUPPORTED':
            raise
        outcomes['extra_constraint_not_ignored'] = str(exc)
    else:
        raise AssertionError('Extra constraint ignored')
    return outcomes


def run(data_path, author_source):
    # Fresh real input and author reference, not a saved successful reading/result.
    audit = reproduce(data_path, author_source)
    import pyreadr
    frame = next(iter(pyreadr.read_r(str(data_path)).values()))
    _, data, references, designs, _ = prepare(frame)
    study, records = make_study(data, references, designs, audit)
    package = bridge.make_package(study, bridge.digest(records))
    package = json.loads(json.dumps(package))
    numerical = bridge.execute_reference(package, study, records)
    for name, result in numerical['estimates'].items():
        if abs(result['ht']-audit['estimates'][name]['author_ht']) > 1e-12:
            raise AssertionError('Bound target changed the author estimate')
    # Probe the actual original schema. Do not replace directed edges with [] or
    # issue a certificate for a different (undirected) graph.
    try:
        NetworkExposureSpec.model_validate(dict(network_id='source-directed-nominations',
            node_ids=study['node_order'], directed_edges=[(n, r) for n, refs in references.items() for r in refs]))
    except ValidationError as exc:
        schema_errors = [{'field': list(e['loc']), 'type': e['type']} for e in exc.errors()]
        if not any(e['field'] == ['directed_edges'] and e['type'] == 'extra_forbidden' for e in schema_errors):
            raise AssertionError('Unexpected native direction schema result')
    else:
        raise AssertionError('Native direction support changed; reassess this adapter')
    return dict(reproduction=audit, binding_check=numerical,
        negative_checks=negative_checks(package, study, records),
        native_schema_probe=dict(state='UNSUPPORTED_DIRECTED_RELATION_CONTRACT', errors=schema_errors),
        native_identification_certificate=False, public_pipeline_handoff=False,
        scientific_approval=False, pfn_executed=False,
        scope='Directed-source binding, native support replay, exact mean decomposition, retained HT; not a native causal certificate.',
        participant_rows_exported=False, llm_api_calls=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--author-source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = run(args.data.resolve(), args.author_source.resolve())
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'summary.json').write_text(rendered, encoding='utf-8')
    print(json.dumps(dict(replay=result['binding_check']['replay'],
        estimates=result['binding_check']['estimates'], rejected_negative_cases=len(result['negative_checks']),
        native_identification_certificate=False, native_gate=result['native_schema_probe']['state']), indent=2))


if __name__ == '__main__':
    main()
