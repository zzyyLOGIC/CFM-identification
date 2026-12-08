"""Author data -> explicit village policy target -> conditional ID -> reference estimate.

Run from identification: python -m research_partial.run_gossip_policy_chain
    --archive PATH/TO/GossipFinalData.zip --output NEW_LOCAL_DIRECTORY
No API calls, no scientific approval, no changes to Core or the PFN pipeline.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import time
import zipfile

import numpy as np
import pandas as pd

from .village_policy_bridge import prepare, reference_estimate, release_status

PAPER = 'https://web.stanford.edu/~arungc/BCDJ_gossip.pdf'
DATA = 'https://web.stanford.edu/~jacksonm/GossipFinalData.zip'
ARCHIVE_SHA = 'bcc040fdd287b7cbce677854e84a8cabe19a4ddcc1919cf4c16839f16bf6f1ed'
MEMBER = 'Final_Data/data/karnataka_cell_rct.dta'
DO_FILE = 'Final_Data/do/analysis_cell_RCT.do'


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def author_replication(d, z, include_flyer):
    selected = d if include_flyer else d.loc[d.flierVillage == 0]
    names = ['gossip', 'elder', 'num_seeds', 'gossip_miss', 'gossip_ct', 'both_miss', 'elder_miss', 'elder_ct']
    values = selected[['CallsReceived', *names]].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('AUTHOR_REPLICATION_MISSING_DATA')
    x = np.column_stack([np.ones(len(selected)), values[:, 1:]])
    y = values[:, 0]
    coef, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank != x.shape[1]:
        raise ValueError('AUTHOR_DESIGN_RANK_DEFICIENT')
    resid = y - x @ coef
    bread = np.linalg.inv(x.T @ x)
    cov = bread @ (x.T @ (resid[:, None] ** 2 * x)) @ bread * len(y) / (len(y) - x.shape[1])
    se = np.sqrt(np.diag(cov))
    table_path = 'Final_Data/tables/' + ('Table_RCT_A_flyer_v2.tex' if include_flyer else 'Table_RCT_A_2_1_v2.tex')
    table = z.read(table_path).decode()
    # Values and SEs from the actual author output, never expected answers
    # supplied to a model or to the identification solver.
    match = re.search(r'Gossip Treatment & ([\d.\-]+).*?\n & \(([\d.]+)\)', table)
    if match is None:
        raise ValueError('AUTHOR_TABLE_FORMAT_CHANGED')
    expected, expected_se = map(float, match.groups())
    agrees = abs(coef[1] - expected) < .0005 and abs(se[1] - expected_se) < .0005
    if not agrees:
        raise ValueError('AUTHOR_OUTPUT_NOT_REPRODUCED')
    return dict(role='AUTHOR_OLS_REPLICATION_NOT_NATIVE_CERTIFIED_ESTIMATOR',
                rows=len(selected), filter='ALL_213' if include_flyer else 'flierVillage == 0',
                controls=names[2:], coefficient=float(coef[1]), hc1_se=float(se[1]),
                published_coefficient=expected, published_hc1_se=expected_se,
                author_output=table_path, matches_author_rounding=bool(agrees))


def run(archive, output):
    start = time.monotonic()
    raw = archive.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ARCHIVE_SHA:
        raise ValueError('AUTHOR_ARCHIVE_VERSION_CHANGED_REAUDIT_REQUIRED')
    with zipfile.ZipFile(io.BytesIO(raw)) as outer:
        nested = outer.read('Supplementary/Final_Data.zip')
    with zipfile.ZipFile(io.BytesIO(nested)) as z:
        original = z.read(MEMBER)
        d = pd.read_stata(io.BytesIO(original), convert_categoricals=False)
        if len(d) != 213 or not np.isfinite(d[['gossip', 'elder', 'random', 'CallsReceived']]).all().all():
            raise ValueError('SOURCE_TABLE_CHANGED')
        arms = d[['random', 'gossip', 'elder']].to_numpy()
        if not np.isin(arms, [0, 1]).all() or not (arms.sum(axis=1) == 1).all() or not (arms.sum(axis=0) == 71).all():
            raise ValueError('RANDOMIZED_ARM_CODING_CHANGED')
        records = [dict(source_row=i+1, policy=int(arms[i].argmax()),
                        outcome=float(row.CallsReceived),
                        published_village_id=None if pd.isna(row.villageid) else float(row.villageid))
                   for i, row in d.iterrows()]
        target = dict(study='Banerjee et al. 2019, Karnataka cell-phone RCT',
                      unit='village', population_rows=list(range(1, 214)),
                      population_description='All 213 originally randomized villages; row handles are not village IDs',
                      weighting='equal_village', outcome='CallsReceived', outcome_unit='unique calling households per village',
                      first=1, second=0, operation='FIRST_MINUS_SECOND',
                      policy_codes=[0, 1, 2],
                      policy_labels={'0':'random household seeds', '1':'seeds from gossip nominees', '2':'seeds from elder nominees'},
                      assignment_marginals={'0':'1/3', '1':'1/3', '2':'1/3'},
                      seed_count='retain original randomized 3/5-seed protocol; no fixed-k or individual exposure estimand',
                      information_role='FINITE_SAMPLE',
                      intervention_scope='Village policy comparison; not a claim about switching every village simultaneously under cross-village interference')
        manifest = dict(paper=PAPER, paper_doi='10.1093/restud/rdz008', paper_sections=['2.1', 'equation 2.1', 'Online Appendix E'],
                        archive_url=DATA, archive_sha256=ARCHIVE_SHA, member=MEMBER,
                        member_sha256=hashlib.sha256(original).hexdigest(), source_code=DO_FILE,
                        source_code_sha256=hashlib.sha256(z.read(DO_FILE)).hexdigest(),
                        missing_published_village_ids=int(d.villageid.isna().sum()),
                        network_join_performed=False, records_dropped=0,
                        outside_trial_generalization=False)
        conditions = [
            dict(id='randomized_village_policy', source_status='EXPLICIT_DESIGN', source='paper section 2.1, printed page 8',
                 explanation='Three policy groups of 71 villages were assigned randomly; this is not individual Bernoulli assignment.'),
            dict(id='well_defined_assignment_policy_and_outcome', source_status='EXPLICIT_PROTOCOL', source='paper section 2.1, printed pages 7-9',
                 explanation='Compare assigned seeding procedures, not whether a gossip was actually reached; use the same recorded household-call outcome.'),
            dict(id='finite_mean', source_status='DEFINITION_BASED', source='paper section 2.1, printed page 9',
                 explanation='Unique calling households in each fixed finite village are counts; observed sample maximum is not used as a population bound.'),
            dict(id='no_between_village_interference', source_status='NOT_ESTABLISHED', source='paper section 2.1 and public replication package',
                 explanation='Within-village diffusion is intended. The inspected materials do not explicitly establish absence of cross-village influence; none is added.'),
            dict(id='causal_working_model_adoption', source_status='NOT_ESTABLISHED', source='local mathematical probe only',
                 explanation='The two-variable A->Y graph is a proposed village-level working model, not an author-supplied graph or a researcher-approved fact.'),
        ]
        package = prepare(records, target, manifest, conditions)
        estimated = reference_estimate(package, records)
        reference = dict(all_213=author_replication(d, z, True), original_main_212=author_replication(d, z, False))
    output.mkdir(parents=True, exist_ok=False)
    write(output/'records.json', records)
    write(output/'target_and_sources.json', dict(target=target, sources=manifest, conditions=conditions))
    write(output/'conditional_mathematical_package.json', package)
    write(output/'reference_estimate.json', estimated)
    write(output/'author_replication.json', reference)
    status = release_status(package)
    summary = dict(study=target['study'], records=213, policy_counts={'random':71, 'gossip':71, 'elder':71},
                   mathematical_probe='POINT_CONDITIONAL_ON_PROPOSED_MODEL',
                   certificate_replay_passed=package['mathematical_replay']['passed'],
                   reference_estimator_executed=True, difference=estimated['difference'],
                   author_all_213_ols=reference['all_213']['coefficient'],
                   author_original_main_212_ols=reference['original_main_212']['coefficient'],
                   causal_release=status, complete_approved_real_study_chain=False,
                   public_pipeline_estimate_executed=False, pfn_executed=False,
                   project_llm_calls=0, seconds=round(time.monotonic()-start, 3))
    write(output/'summary.json', summary)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.archive, args.output), ensure_ascii=False, indent=2))
