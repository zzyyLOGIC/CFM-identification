"""Local author-code audit of network standard errors, not inference approval.

Supply the original R release and pinned author files; no source data is shipped.
Numerically compares every bandwidth in arXiv v4 Table I with the author's code.
"""
import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import numpy as np
import pyreadr
from scipy.sparse import csr_matrix

from .run_leung_network_reproduction import (DATA_SHA, prepare, author_reference,
    align_author_inputs, load_author_module, zero_reference_probability)
from .network_hac_reference import kernel_reference


def run(data_path, author_folder):
    if hashlib.sha256(data_path.read_bytes()).hexdigest() != DATA_SHA:
        raise ValueError('SOURCE_DATA_REVISION_CHANGED')
    frame = next(iter(pyreadr.read_r(str(data_path)).values()))
    source, data, refs, designs, unknown = prepare(frame)
    nodes = data.UID.astype(int).astype(str).tolist()
    y = data.WRISTOW2.to_numpy(dtype=float)
    invited = data.TREAT.eq(1).to_numpy()
    eligible = data.STRB.gt(0).to_numpy()
    by_id = dict(zip(nodes, range(len(nodes))))
    p0 = np.array([float(zero_reference_probability(designs[int(school)], n, refs[n]))
                   for n, school in zip(nodes, data.SCHID)])
    author = author_reference(source, author_folder)
    align_author_inputs(nodes, y, np.where(invited, 1, np.where(eligible, 0, -1)), refs, p0, author)
    ay, ad, graph, ap0, ids, _ = author
    author_nodes = ids[:, 0].astype(int).astype(str).tolist()
    inference = load_author_module(author_folder, 'inference_module')
    # Compatibility alias preserves the pinned author's old sparse matrix type.
    inference.nx = SimpleNamespace(**vars(nx))
    inference.nx.to_scipy_sparse_matrix = lambda *a, **kw: csr_matrix(nx.to_scipy_sparse_array(*a, **kw))
    table_printed = {'invitation': [.0443, .0460, .0394, .0470],
                     'peer': [.0167, .0184, .0205, .0170]}
    results = {}
    for kind in ('invitation', 'peer'):
        mask = eligible if kind == 'invitation' else np.array([
            any(eligible[by_id[j]] for j in refs[n]) for n in nodes])
        events = invited if kind == 'invitation' else np.array([
            any(invited[by_id[j]] for j in refs[n]) for n in nodes])
        p1 = np.full(len(nodes), .5) if kind == 'invitation' else 1-p0
        members = [n for n, keep in zip(nodes, mask) if keep]
        contributions = np.column_stack([y[mask]*events[mask]/p1[mask],
                                         y[mask]*(~events[mask])/(1-p1[mask])])
        result = kernel_reference(nodes, refs, members, contributions, [0, 1, 2, 3])
        order = np.array([by_id[n] for n in author_nodes])
        a_mask, a_events, a_p1 = mask[order], events[order], p1[order]
        z = inference.make_Zs(ay, a_events, ~a_events, a_p1, 1-a_p1, a_mask)
        author_rows = []
        for b, row in enumerate(result['rows']):
            se, _, actual_b, fallback = inference.network_SE(
                z, graph.to_undirected(), a_mask, 1, True, True, b)
            if any(fallback) or actual_b != b:
                raise ValueError('AUTHOR_SUBSTITUTED_VARIANCE_METHOD')
            if not np.isclose(se, row['standard_error'], atol=1e-12, rtol=0):
                raise AssertionError('AUTHOR_STANDARD_ERROR_MISMATCH')
            if round(float(se), 4) != table_printed[kind][b]:
                raise AssertionError('PUBLISHED_TABLE_ROUNDING_MISMATCH')
            author_rows.append(dict(bandwidth=b, standard_error=float(se)))
        result['author_rows'] = author_rows
        results[kind] = result
    return dict(records=len(nodes), directed_links=sum(map(len, refs.values())),
        unmatched_nominations_preserved=unknown, source_sha256=DATA_SHA,
        author_commit='2d6ca3c6e3b562b366c995a28e2fb2c7be3265c0',
        targets=results, all_eight_standard_errors_match=True,
        confidence_interval=False, coverage_verified=False, project_llm_calls=0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--author-source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.data.resolve(), args.author_source.resolve())
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: [(r['bandwidth'], r['standard_error']) for r in t['rows']]
                      for k, t in result['targets'].items()}))
