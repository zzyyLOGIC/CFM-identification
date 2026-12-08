"""Reproduce the published network-topology comparison with existing ID and estimation.

The inputs are six pairs of published network summaries, not 1,528 independent
rows. This is conditional literature reproduction, never public PFN admission.
"""
import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import time

import pandas as pd

from cfm_id.dag_id_contract import as_problem, DagIdProblem
from cfm_id.dag_id_solver import identify
from cfm_id.dag_id_verify import evaluate, replay

from .native_mean_program import execute
from .village_policy_bridge import digest

MATERIALS = Path(__file__).parent/'materials'
TABLE = MATERIALS/'centola2010_table_s1.csv'
SOURCES = MATERIALS/'centola2010_sources.json'


def validate_rows(rows):
    if not rows or len({r['trial'] for r in rows}) < 2:
        raise ValueError('MULTIPLE_TRIALS_REQUIRED')
    for trial in sorted({r['trial'] for r in rows}):
        pair = [r for r in rows if r['trial'] == trial]
        if len(pair) != 2 or {r['Topology'] for r in pair} != {0, 1}:
            raise ValueError('MATCHED_PAIR_INCOMPLETE')
        if len({(r['network_nodes'], r['degree']) for r in pair}) != 1:
            raise ValueError('MATCHED_NETWORK_DESIGN_CHANGED')
        for r in pair:
            if (r['network_nodes'] <= 1 or not 0 < r['degree'] < r['network_nodes']
                    or r['human_participants'] != r['network_nodes']-1
                    or not math.isfinite(r['Adoption']) or not 0 <= r['Adoption'] <= 1):
                raise ValueError('INVALID_NETWORK_SUMMARY')


def prepare(rows, sources, csv_sha256):
    validate_rows(rows)
    required = {'randomized_participant_allocation_to_topology', 'separate_diffusion_processes',
                'consistent_protocol_and_outcome', 'finite_mean', 'equal_trial_target'}
    evidence = sources.get('condition_evidence', [])
    if {c['condition'] for c in evidence} != required or any(
            c['status'] not in ('EXPLICIT_PROTOCOL', 'DEFINITION_BASED', 'EXPLICIT_ANALYSIS')
            or not c.get('location') or not c.get('interpretation') for c in evidence):
        raise ValueError('SOURCE_PROTOCOL_INCOMPLETE')
    target = dict(unit='network_diffusion_process',
                  trial_ids=sorted({r['trial'] for r in rows}),
                  population='The six experimental trial designs in Table S1; no population-wide extrapolation',
                  weighting='EQUAL_TRIALS', treatment='Topology',
                  policies={'1':'clustered lattice', '0':'random rewired network'},
                  first=1, second=0, operation='FIRST_MINUS_SECOND',
                  outcome='Adoption', units='fraction of human participants registered',
                  randomization='Participants allocated within each matched trial, then to positions; seed node chosen randomly',
                  averaging='Original within-trial allocation and seed selection',
                  information_role='PUBLISHED_FINITE_SAMPLE_NETWORK_SUMMARIES',
                  subject_level_rows_created=0, source_decimal_places=4)
    p = as_problem(['Topology', 'Adoption'], [['Topology', 'Adoption']], [], 'Topology', ['Adoption'],
                   'Literature protocol reproduction; target=' + digest(target))
    c = identify(p)
    checked = replay(c, p)
    if not checked['passed']:
        raise ValueError('NATIVE_CERTIFICATE_REPLAY_FAILED')
    package = dict(version='network-trial-policy-reproduction-1', target=target,
                   sources=deepcopy(sources), input_csv_sha256=csv_sha256,
                   records_sha256=digest(rows), problem=p.model_dump(), certificate=c,
                   replay=checked, research_scope='CONDITIONAL_LITERATURE_PROTOCOL_REPLICATION',
                   scientific_approval=False, production_admission=False)
    package['binding'] = digest(package)
    return package


def estimate(package, rows):
    if digest({k:v for k,v in package.items() if k != 'binding'}) != package['binding']:
        raise ValueError('PACKAGE_CHANGED')
    if digest(rows) != package['records_sha256']:
        raise ValueError('RECORDS_CHANGED')
    validate_rows(rows)
    target = package['target']
    expected = as_problem(['Topology', 'Adoption'], [['Topology', 'Adoption']], [], 'Topology', ['Adoption'],
                          'Literature protocol reproduction; target=' + digest(target))
    if package['problem'] != expected.model_dump() or target['weighting'] != 'EQUAL_TRIALS':
        raise ValueError('TARGET_CHANGED')
    p = DagIdProblem.model_validate(package['problem'])
    data = pd.DataFrame(rows)
    request, numerical = execute(p, package['certificate'], first=target['first'], second=target['second'],
                                 data=data, provenance=dict(binding=package['binding'], source='Table S1',
                                     weighting='equal trials', data_role='published finite sample summaries'))
    # Independent use of the native formula interpreter on the empirical law.
    joint = Counter(tuple(sorted((('Topology', r['Topology']), ('Adoption', r['Adoption'])))) for r in rows)
    joint = {k:count/len(rows) for k,count in joint.items()}
    means = {}
    for a in (target['first'], target['second']):
        variables, mass = evaluate(package['certificate']['functional'], p.nodes, joint, env={'Topology':a})
        if set(variables) != {'Adoption'} or not math.isclose(sum(mass.values()), 1, abs_tol=1e-12):
            raise ValueError('INVALID_FORMULA_EVALUATION')
        means[a] = sum(dict(k)['Adoption']*v for k,v in mass.items())
    value = means[target['first']] - means[target['second']]
    # Preserve pairing for the target and validate the equal-trial contrast.
    paired = []
    for trial in target['trial_ids']:
        pair = {r['Topology']:Fraction(str(r['Adoption'])) for r in rows if r['trial'] == trial}
        paired.append(pair[target['first']] - pair[target['second']])
    if not math.isclose(value, float(sum(paired)/len(paired)), abs_tol=1e-12) or not math.isclose(value, numerical.estimate, abs_tol=1e-12):
        raise ValueError('ESTIMAND_ESTIMATOR_MISMATCH')
    return dict(state='CONDITIONAL_LITERATURE_REPRODUCTION_ESTIMATED', package_binding=package['binding'],
                target=target, mathematical_replay_passed=True, existing_estimator_executed=True,
                estimator='pfn_pipeline._internal.estimation.functional.ProgramExecutorEstimator',
                native_formula_value=value, estimate=numerical.estimate,
                percentage_point_difference=100*numerical.estimate,
                random_network_mean=means[0], clustered_network_mean=means[1],
                equal_trial_differences=[float(x) for x in paired],
                table_rounding_note='Published proportions have four decimals; no individual data or exact adoption counts were reconstructed',
                estimation_request=request.model_dump(mode='json'),
                uncertainty=dict(released=False, reason='The retained two-group Wald interval is not the paper test or a paired-design interval'),
                scientific_approval=False, public_pipeline_executed=False, pfn_executed=False,
                network_edges_fabricated=False, individual_records_fabricated=False)


def run(supplement, output):
    started = time.monotonic()
    sources = json.loads(SOURCES.read_text(encoding='utf-8'))
    if hashlib.sha256(supplement.read_bytes()).hexdigest() != sources['supplement_sha256']:
        raise ValueError('SUPPLEMENT_VERSION_CHANGED_REAUDIT_REQUIRED')
    csv_sha256 = hashlib.sha256(TABLE.read_bytes()).hexdigest()
    if csv_sha256 != sources['transcription_sha256']:
        raise ValueError('TRANSCRIPTION_CHANGED_REAUDIT_REQUIRED')
    table = pd.read_csv(TABLE)
    rows = []
    for r in table.itertuples(index=False):
        for a, value in ((0, r.random_adoption_fraction), (1, r.clustered_adoption_fraction)):
            rows.append(dict(trial=int(r.trial), Topology=a, Adoption=float(value),
                             network_nodes=int(r.network_nodes), degree=int(r.degree), human_participants=int(r.network_nodes)-1))
    package = prepare(rows, sources, csv_sha256)
    result = estimate(package, rows)
    # Check the displayed author means, allowing half a last-place digit.
    if not math.isclose(result['random_network_mean'], .3826, abs_tol=5e-5) or not math.isclose(result['clustered_network_mean'], .5377, abs_tol=5e-5):
        raise ValueError('AUTHOR_TABLE_MEANS_NOT_REPRODUCED')
    summary = dict(state=result['state'], trial_pairs=len(table), network_summaries=len(rows),
                   participants_from_source=sum(r['human_participants'] for r in rows),
                   estimate=result['estimate'], percentage_point_difference=result['percentage_point_difference'],
                   author_means_reproduced=True, mathematical_replay_passed=True, existing_estimator_executed=True,
                   source_microdata_available=False, pfn_executed=False, public_pipeline_executed=False,
                   scientific_approval=False, project_llm_calls=0, seconds=round(time.monotonic()-started, 3))
    output.mkdir(parents=True, exist_ok=False)
    for name, value in [('records',rows), ('mathematical_package',package), ('estimate',result), ('summary',summary)]:
        (output/(name+'.json')).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.supplement, args.output), ensure_ascii=False, indent=2))
