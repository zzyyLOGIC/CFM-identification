"""Reproduce Leung (2022) Table I point estimates on the public ICPSR release.

Local research only: directed nomination events -> existing exact quota-count
function -> existing HT/Hajek estimator. This is NOT a native identification
certificate, public estimation handoff, ANI variance proof, or PFN invocation.
No respondent rows are exported. The source R file and author scripts are supplied
locally and checked against pinned fingerprints before use.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from fractions import Fraction
import hashlib
import importlib.util
import inspect
import json
from math import comb, prod
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd

from research_partial.audit_school_network_inputs import numeric_codes
from pfn_pipeline._internal.identification.schemas import MultiGroupFixedQuotaDesignV25
from pfn_pipeline._internal.identification.randomized_arm_family.assignment import (
    multi_group_conditional_count_law,
)

DATA_SHA = '3d7f9de82d7df739db68a63cc4fd931fe3cbce021d159036a1a0a33960e9834b'
AUTHOR_SHA = {
    'data_module': '401ca097fc941d54f68640faef1d75bb7c2f25305c00a675a42267b654d5d101',
    'inference_module': '3c74bd030e6f825ddc048f4e98457e50d7c681397af18c719f3d320d4200a4b8',
}
SCHOOLS = (24, 22, 60, 56, 58)  # Author's five-school analysis, not our selection.


def zero_reference_probability(design, focal, references):
    """Marginalize the existing own-state conditional count law exactly.

    References may be directed and may include the focal unit. A self nomination
    contributes its own state explicitly, instead of being silently dropped or
    passed to a neighbor-count routine which excludes self. No graph is fabricated.
    """
    nodes = {n for g in design.groups for n in g}
    refs = set(references)
    if focal not in nodes or not refs <= nodes:
        raise ValueError('Unknown focal/reference unit')
    others = refs - {focal}
    result = Fraction(0)
    for own in (0, 1):
        law = multi_group_conditional_count_law(design, focal, own, others)
        if own == 1 and focal in refs:
            continue
        result += law.own_probability * law.conditional_count_mass[0]
    return result


def independent_zero_probability(design, references):
    """Separate direct count: all selected members must lie outside references."""
    refs = set(references)
    nodes = {n for g in design.groups for n in g}
    if not refs <= nodes:
        raise ValueError('Unknown reference unit')
    factors = []
    for members, quota in zip(design.groups, design.treated_quotas):
        eligible_choices = len(set(members) - refs)
        factors.append(Fraction(comb(eligible_choices, quota), comb(len(members), quota))
                       if eligible_choices >= quota else Fraction(0))
    return prod(factors)


def prepare(frame):
    cols = ['UID', 'ID', 'SCHID', 'STRB', 'WRISTOW2', 'WRISTW2', 'SURTYPW2',
            'TREAT', 'SCHTREAT'] + [f'ST{i}' for i in range(1, 11)]
    data = pd.DataFrame({c: numeric_codes(frame[c]) for c in cols}).reset_index(drop=True)
    # The author's reader fills missing selected inputs with -99 before screening.
    # WRISTOW2 is retained exactly as released, not imputed from WRISTW2 here.
    source = data.fillna(-99)
    selected = source[(source.SCHTREAT == 1) & (source.STRB >= 0) &
        (source.ID >= 0) & (source.SCHID >= 0) & (source.WRISTOW2 >= 0) &
        source.SCHID.isin(SCHOOLS)].copy().sort_values('SCHID').reset_index(drop=True)
    if selected.duplicated(['SCHID', 'ID']).any() or selected.UID.duplicated().any():
        raise ValueError('Ambiguous source identity; do not pick a matching record')
    if not (selected.UID == selected.SCHID*100000 + selected.ID).all():
        raise ValueError('Source identity correction needs separate verification')
    if not selected.WRISTOW2.isin([0, 1]).all():
        raise ValueError('Published outcome coding changed')
    roster = {(int(r.SCHID), int(r.ID)): str(int(r.UID)) for r in selected.itertuples()}
    references, unknown = {}, 0
    for r in selected.itertuples():
        refs = set()
        for slot in range(1, 11):
            code = getattr(r, f'ST{slot}')
            target = roster.get((int(r.SCHID), int(code)))
            if target is not None:
                refs.add(target)
            elif code >= 0:
                unknown += 1
        references[str(int(r.UID))] = refs
    # This is the published *measured exposure definition*, not proof that omitted
    # contacts cannot affect outcomes. Unknown nominations remain counted in audit.
    designs = {}
    for school, school_rows in selected.groupby('SCHID'):
        groups, quotas = [], []
        if set(school_rows.STRB) != {0, 1, 2, 3, 4}:
            raise ValueError('Source school does not contain the stated eligibility strata')
        for block, rows in school_rows.groupby('STRB'):
            members = tuple(rows.UID.astype(int).astype(str))
            if block > 0 and (len(members) != 16 or int(rows.TREAT.eq(1).sum()) != 8):
                raise ValueError('The stated 16/8 source design no longer matches the release')
            if block == 0 and not rows.TREAT.eq(0).all():
                raise ValueError('Source ineligible group contains an invitation')
            groups.append(members)
            quotas.append(0 if block == 0 else 8)
        # Only a marginal exposure probability within each school is computed.
        # Do not assert a new joint assignment law or no interference across schools.
        designs[int(school)] = MultiGroupFixedQuotaDesignV25(
            groups=tuple(groups), treated_quotas=tuple(quotas))
    return source, selected, references, designs, unknown


@contextmanager
def working_directory(folder):
    previous = Path.cwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(previous)


def load_author_module(folder, name):
    path = folder/f'ani_{name}.py'
    if hashlib.sha256(path.read_bytes()).hexdigest() != AUTHOR_SHA[name]:
        raise ValueError('Unreviewed author code revision')
    spec = importlib.util.spec_from_file_location(f'author_ani_{name}', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def author_reference(source, folder):
    module = load_author_module(folder, 'data_module')
    # Pandas 3 exposes .values as a read-only view. The pinned author function
    # recodes this array in place. Give exactly that local array its own storage;
    # preserve its values, all filtering rules and the source file itself.
    function_source = inspect.getsource(module.assemble_data)
    old_assignment = 'D = data.TREAT.values'
    if function_source.count(old_assignment) != 1:
        raise ValueError('Author treatment array compatibility point changed')
    exec(compile(function_source.replace(old_assignment, old_assignment+'.copy()', 1),
                 '<pinned-author-with-local-array-copy>', 'exec'), module.__dict__)
    import networkx as nx
    from scipy.sparse import csr_matrix
    # NetworkX 3 removed this name. Keep its old matrix return semantics locally;
    # no source file/global package/function used by our pipeline is modified.
    module.nx = SimpleNamespace(**vars(nx))
    module.nx.to_scipy_sparse_matrix = lambda *a, **kw: csr_matrix(nx.to_scipy_sparse_array(*a, **kw))
    with tempfile.TemporaryDirectory() as temp:
        source.to_csv(Path(temp)/'37070-0001-Data.tsv', sep='\t', index=False)
        with working_directory(temp):
            y, d, graph, normalized, p0, ids = module.assemble_data()
    inference = load_author_module(folder, 'inference_module')
    invited = d == 1
    eligible = d >= 0
    exposed = np.asarray(normalized.dot(invited[:, None])).ravel() > 0
    population = np.asarray(normalized.dot(eligible[:, None])).ravel() > 0
    estimates = {}
    for name, mask, indicator, probability in (
        ('invitation', eligible, invited, np.full(len(y), .5)),
        ('peer', population, exposed, 1-p0),
    ):
        z = inference.make_Zs(y, indicator, ~indicator, probability, 1-probability, mask)
        estimates[name] = float(z[mask].mean())
    return y, d, graph, p0, ids, estimates


def align_author_inputs(nodes, y, assignment, references, p0, author):
    """Compare identities and directed edges, never infer identity from row order."""
    ay, ad, graph, ap0, ids, _ = author
    author_nodes = ids[:, 0].astype(int).astype(str).tolist()
    if len(set(author_nodes)) != len(author_nodes) or set(author_nodes) != set(nodes):
        raise AssertionError('Author and local analysis populations differ')
    author_index = {node: i for i, node in enumerate(author_nodes)}
    order = [author_index[node] for node in nodes]
    if not np.array_equal(ay[order], y) or not np.array_equal(ad[order], assignment):
        raise AssertionError('Author and local aligned outcome/invitation semantics differ')
    expected_edges = {(node, neighbor) for node in nodes for neighbor in references[node]}
    author_edges = {(author_nodes[i], author_nodes[j]) for i, j in graph.edges}
    if author_edges != expected_edges or not np.allclose(ap0[order], p0, atol=1e-14, rtol=0):
        raise AssertionError('Author and native exact exposure inputs differ')
    return author_nodes != nodes


def run(data_path, author_folder):
    try:
        from pfn_pipeline._internal.estimation.baselines.auxiliary_adjustment.estimators import estimate_ht_hajek
    except ModuleNotFoundError as exc:
        raise ValueError('EXTERNAL_ESTIMATOR_REQUIRED') from exc
    start = time.monotonic()
    if hashlib.sha256(data_path.read_bytes()).hexdigest() != DATA_SHA:
        raise ValueError('Source release changed; audit before reusing the published screen')
    import pyreadr
    frame = next(iter(pyreadr.read_r(str(data_path)).values()))
    source, data, refs, designs, unknown = prepare(frame)
    nodes = data.UID.astype(int).astype(str).tolist()
    node_school = dict(zip(nodes, data.SCHID.astype(int)))
    invited = dict(zip(nodes, data.TREAT.eq(1)))
    eligible = dict(zip(nodes, data.STRB.gt(0)))
    p0_exact = [zero_reference_probability(designs[node_school[node]], node, refs[node]) for node in nodes]
    if p0_exact != [independent_zero_probability(designs[node_school[node]], refs[node]) for node in nodes]:
        raise AssertionError('Independent exact counting disagrees')
    p0 = np.array([float(v) for v in p0_exact])
    exposed = np.array([any(invited[n] for n in refs[node]) for node in nodes])
    peer_population = np.array([any(eligible[n] for n in refs[node]) for node in nodes])
    y = data.WRISTOW2.to_numpy(dtype=float)
    author = author_reference(source, author_folder)
    row_order_differs = align_author_inputs(nodes, y,
        np.where(data.TREAT.eq(1), 1, np.where(data.STRB.gt(0), 0, -1)), refs, p0, author)
    author_estimates = author[-1]
    estimates = {}
    for name, mask, indicator, probability in (
        ('invitation', np.array(list(eligible.values())), np.array(list(invited.values())), np.full(len(y), .5)),
        ('peer', peer_population, exposed, 1-p0),
    ):
        if not (np.all((probability[mask] > 0) & (probability[mask] < 1)) and np.isfinite(y[mask]).all()):
            raise ValueError('Target support/outcome check failed')
        result = estimate_ht_hajek(outcomes=y[mask], indicator_a=indicator[mask],
            indicator_b=~indicator[mask], propensity_a=probability[mask], propensity_b=1-probability[mask])
        if not result['HT'].supported or abs(result['HT'].estimate-author_estimates[name]) > 1e-12:
            raise AssertionError('Retained HT estimator differs from author formula')
        estimates[name] = dict(population_size=int(mask.sum()), ht=result['HT'].estimate,
            hajek=result['Haj'].estimate, author_ht=author_estimates[name],
            ht_mean_1=float(np.mean(y[mask]*indicator[mask]/probability[mask])),
            ht_mean_0=float(np.mean(y[mask]*(~indicator[mask])/(1-probability[mask]))),
            missing_raw_wristband_response=int(data.loc[mask, 'WRISTW2'].lt(0).sum()))
    if round(estimates['invitation']['ht'], 4) != .1500 or round(estimates['peer']['ht'], 4) != .0407:
        raise AssertionError('Does not reproduce the cited Table I precision')
    return dict(source_sha256=DATA_SHA, analysis='Leung 2022 / arXiv v4 Table I point estimates',
        author_code_commit='2d6ca3c6e3b562b366c995a28e2fb2c7be3265c0',
        records=len(data), schools=int(data.SCHID.nunique()), directed_links=sum(map(len, refs.values())),
        source_self_nominations=sum(n in refs[n] for n in nodes),
        source_self_nominations_with_invitation_eligibility=int(sum(n in refs[n] and eligible[n] for n in nodes)),
        unmatched_nonnegative_nomination_slots=unknown,
        published_measurement_coding_retained=True,
        exact_probability_checks=len(p0_exact), author_graph_and_probability_agree=True,
        alignment='UID, including all directed endpoints', source_row_order_differs=row_order_differs,
        native_count_function_used=True, retained_ht_estimator_used=True, estimates=estimates,
        scientific_approval=False, native_identification_certificate=False,
        public_pipeline_handoff=False, pfn_executed=False, confidence_interval=None,
        scope='Source-code numerical reproduction with actual directed records; not a full causal release.',
        seconds=round(time.monotonic()-start, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--author-source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.data = args.data.resolve()
    args.author_source = args.author_source.resolve()
    result = run(args.data, args.author_source)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'summary.json').write_text(rendered, encoding='utf-8')
    print(rendered)


if __name__ == '__main__':
    main()
