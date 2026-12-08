"""Local aggregate-only audit of the ICPSR school-network release.

No student rows are exported, no graph is symmetrized, and no analysis sample,
randomization probabilities or missing outcomes are inferred. Optional pyreadr
is needed only by the command-line reader, not by the library or tests.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

import pandas as pd


def numeric_codes(series: pd.Series) -> pd.Series:
    """Decode explicit ICPSR '(01) Label' codes; never use category indices."""
    text = series.astype('string').str.strip()
    text = text.str.replace(r'^\((-?\d+)\).*$', r'\1', regex=True)
    return pd.to_numeric(text, errors='coerce')


def positive_id(value):
    if pd.isna(value) or not math.isfinite(float(value)):
        return None
    if value <= 0 or float(value) != int(value):
        return None
    return int(value)


def summarize_frame(frame: pd.DataFrame) -> dict:
    required = ['SCHID', 'UID', 'ID', 'SCHTREAT', 'SCHRB', 'TREAT',
                'OUTOFBLOCK', 'WRISTW2', 'WRISTOW2', 'SURTYPW2']
    required += [f'ST{i}' for i in range(1, 11)]
    missing = set(required) - set(frame.columns)
    if missing:
        raise ValueError(f'Missing source columns: {sorted(missing)}')
    data = {c: numeric_codes(frame[c]) for c in required}
    # UID is the release's record key. It is not substituted for the local
    # nomination ID; that mapping must be unique before it can be used.
    roster = defaultdict(list)
    for row, (school, student) in enumerate(zip(data['SCHID'], data['ID'])):
        s, i = positive_id(school), positive_id(student)
        if s is not None and i is not None:
            roster[s, i].append(row)
    matching = Counter()
    directed = set()
    repeated_slots = 0
    for row, school in enumerate(data['SCHID']):
        s = positive_id(school)
        seen = set()
        for slot in range(1, 11):
            raw = data[f'ST{slot}'].iloc[row]
            if pd.isna(raw):
                matching['missing_nomination_slot'] += 1
                continue
            target = positive_id(raw)
            if target is None or s is None:
                matching['invalid_school_or_nomination_code'] += 1
                continue
            if target in seen:
                repeated_slots += 1
            seen.add(target)
            candidates = roster.get((s, target), [])
            if not candidates:
                matching['target_not_in_release_roster'] += 1
            elif len(candidates) > 1:
                matching['target_matches_multiple_records'] += 1
            elif candidates[0] == row:
                matching['self_nomination'] += 1
            else:
                matching['unique_nonself_target'] += 1
                directed.add((row, candidates[0]))
    # These are diagnostics of unambiguous raw links, not a cleaned study graph.
    reciprocal = sum((b, a) in directed for a, b in directed)
    randomized = data['OUTOFBLOCK'].eq(0)
    school_rows = []
    for school in sorted(data['SCHID'][randomized].dropna().unique()):
        m = randomized & data['SCHID'].eq(school)
        arms = sorted(data['SCHTREAT'][m].dropna().unique().tolist())
        blocks = sorted(data['SCHRB'][m].dropna().unique().tolist())
        school_rows.append(dict(school_id=int(school), records=int(m.sum()),
                                arms=arms, blocks=blocks))
    block_schools = Counter()
    block_treated = Counter()
    for r in school_rows:
        if len(r['blocks']) == 1:
            b = str(int(r['blocks'][0]))
            block_schools[b] += 1
            block_treated[b] += int(r['arms'] == [1.0])
    invites = randomized & data['SCHTREAT'].eq(1) & data['TREAT'].eq(1)
    duplicate_groups = [rows for rows in roster.values() if len(rows) > 1]
    out = dict(
        source_records=len(frame), source_columns=len(frame.columns),
        source_schools=int(data['SCHID'].nunique()),
        missing_uid_records=int(data['UID'].isna().sum()),
        duplicated_uid_records=int(data['UID'].duplicated(keep=False).sum()),
        invalid_local_id_records=sum(positive_id(v) is None for v in data['ID']),
        ambiguous_school_local_id_groups=len(duplicate_groups),
        records_in_ambiguous_id_groups=sum(map(len, duplicate_groups)),
        randomized_school_records=int(randomized.sum()),
        randomized_schools=len(school_rows),
        school_record_count_min=min((r['records'] for r in school_rows), default=0),
        school_record_count_max=max((r['records'] for r in school_rows), default=0),
        school_assignment_inconsistent=any(len(r['arms']) != 1 for r in school_rows),
        school_block_inconsistent=any(len(r['blocks']) != 1 for r in school_rows),
        schools_per_block=dict(sorted(block_schools.items())),
        treated_schools_per_block=dict(sorted(block_treated.items())),
        invited_in_treated_schools=int(invites.sum()),
        nomination_slots=dict(sorted(matching.items())),
        repeated_target_slots_within_record=repeated_slots,
        unambiguous_unique_directed_links=len(directed),
        unambiguous_links_with_reverse_link=reciprocal,
        unambiguous_links_without_reverse_link=len(directed)-reciprocal,
        missing_wristband_survey_response=int(data['WRISTW2'].isna().sum()),
        missing_wave2_survey_type=int(data['SURTYPW2'].isna().sum()),
        missing_orange_derived_code=int(data['WRISTOW2'].isna().sum()),
        orange_zero_with_missing_wristband_response=int(
            (data['WRISTOW2'].eq(0) & data['WRISTW2'].isna()).sum()),
        scientific_approval=False, causal_conclusion=None,
        estimation_handoff='NOT_READY', study_rows_removed=0,
        graph_symmetrized=False, exposure_probabilities_imputed=False,
        note='Raw release inventory only; not the paper analysis population or cleaned network.',
    )
    if sum(matching.values()) != len(frame)*10:
        raise AssertionError('Nomination inventory lost source slots')
    return out


def probe_existing_boundaries() -> dict:
    """Two boundary calls, not an attempted identification of the study."""
    from cfm_id_llm.network_files import load_network, NetworkFileError
    from pfn_pipeline._internal.identification.schemas import NetworkExposureSpec
    from pfn_pipeline._internal.identification.randomized_arm_family import (
        GroupedExposureSpec, SupportEngine,
    )
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder/'nodes.csv').write_text('node_id\na\nb\n')
        (folder/'edges.csv').write_text('source,target\na,b\n')
        try:
            load_network(folder/'nodes.csv', folder/'edges.csv', dict(
                kind='DIRECTED', completeness='UNKNOWN', description='Directed baseline nomination'))
        except NetworkFileError as exc:
            directed_result = str(exc)
        else:
            raise AssertionError('Directed input support changed; reassess the fit report')
    # Deliberately synthetic 9-node boundary fixture, not extracted study nodes.
    graph = NetworkExposureSpec(network_id='synthetic-limit-probe',
        node_ids=[str(i) for i in range(9)], undirected_edges=[])
    try:
        SupportEngine.joint_support(network=graph, assignment=None,
            exposure=GroupedExposureSpec({'group_a': ['1']}), node_id='0')
    except ValueError as exc:
        grouped_result = str(exc)
    else:
        raise AssertionError('Grouped support capacity changed; reassess the fit report')
    if 'NETWORK_KIND_UNSUPPORTED' not in directed_result or 'N<=8' not in grouped_result:
        raise AssertionError('Unexpected failure; not evidence for the documented support boundary')
    return dict(directed_file_entry=directed_result,
                grouped_exposure_nine_node_probe=grouped_result,
                real_study_identification_attempted=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import pyreadr
    frames = pyreadr.read_r(str(args.data))
    if len(frames) != 1:
        raise ValueError('Expected a single explicitly identified R dataframe')
    summary = summarize_frame(next(iter(frames.values())))
    summary['source_sha256'] = hashlib.sha256(args.data.read_bytes()).hexdigest()
    summary['source_object_name'] = next(iter(frames))
    summary['existing_code_probes'] = probe_existing_boundaries()
    # Do not overwrite a previous audit or copy restricted source data into repo.
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
