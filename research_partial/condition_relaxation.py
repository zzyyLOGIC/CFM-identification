"""Explicit bounded deviations, compiled into the existing finite-mean solver.

No relaxed causal assumption is inferred. Only retained, editable mean
restrictions can be relaxed; data equalities and the target are invariant.
For an ordered exposure we bound every ordered pair, not only adjacent pairs.
"""
from copy import deepcopy
from fractions import Fraction as Q
from itertools import combinations
from .mean_restriction_edits import compile_deviation, difference, replay_compilation


def native_joint(raw):
    """Translate a verified native order model through the existing projection."""
    from cfm_id.network_joint_projection import project, replay_projection
    sources = {'original': raw['scientific_provenance'], 'bounds': raw['bounds_provenance'],
               'information': raw['a4_provenance']}
    ev = lambda k: [dict(source_id=k, quote=sources[k])]
    orders, groups = [], {}
    for row in raw['node_orders']:
        for axis in ('OWN', 'PEERS'):
            if row['mode'] not in ('BOTH', axis):
                continue
            groups[axis, row['node']] = len(orders) + 1
            orders.append(dict(description=axis + ' mean order for ' + row['node'], nodes=[row['node']],
                axis='PEER' if axis == 'PEERS' else 'OWN', direction='NONDECREASING',
                all_other_states=True, status='ADOPTED', evidence=ev('original')))
    reading = dict(network=dict(value=dict(nodes=raw['node_order'], edges=raw['undirected_edges'])),
        exposure=dict(value=dict(grouping='strict_majority_ties_low', core_collaborators=None)),
        design=dict(value=dict(kind='complete_randomization_binary_v1', m=raw['quota'])),
        network_target=dict(value=dict(description='Original first-minus-second mean target',
            context=raw['context'], period=raw['outcome_period'],
            first=dict(zip(raw['node_order'], raw['first'])), second=dict(zip(raw['node_order'], raw['second'])),
            weights=dict(zip(raw['node_order'], raw['weights'])))),
        bounds=dict(value=dict(outcome_domain='BINARY' if raw['outcome_kind'] == 'binary' else 'REAL',
            kind=raw['bounds_kind'], by_node={r['node']: [r['lower'], r['upper']] for r in raw['bounds']},
            all_assignments=True), evidence=ev('bounds')),
        mean_information=dict(value=dict(values=raw['values'])), mean_orders=orders, constraints=[])
    problem, projection = project(reading, sources)
    if not replay_projection(reading, sources, problem, projection):
        raise ValueError('原均值模型的转换核验未通过。')
    return problem, projection, groups


def relax(base, changed, options, changes, source_entry=None):
    """Return numeric program and retained derivation for explicit deviations."""
    from cfm_id.finite_mean_joint_solver import solve
    from cfm_id.finite_mean_joint_verify import replay
    from cfm_id.finite_mean_joint_contract import validate
    native = base['problem']['version'] == 'mean-order-d2-e1-1'
    conversion = None
    if native:
        original, original_projection, _ = native_joint(base['problem'])
        cert = solve(validate(original))
        if not replay(cert, validate(original)) or [cert['lower'], cert['upper']] != base['interval']:
            raise ValueError('转换前后的原结论不一致，已停止对照。')
        program, projection, groups = native_joint(changed)
        conversion = dict(original_problem=original, original_certificate=cert,
                          original_projection=original_projection, comparison_projection=projection,
                          zero_deviation_matches_original=True)
    else:
        program = deepcopy(changed)
        projection = source_entry['projection']
    fixed = deepcopy({k: v for k, v in program.items() if k not in ('constraints', 'sources')})
    old_rows = deepcopy(program['constraints']); old_sources = deepcopy(program['sources'])
    known = {c['id']: c['known'] for c in program['coordinates'] if c['known'] is not None}
    cells = {tuple(c['cell']): c['id'] for c in projection['cells']}
    touched, derivation = set(), []
    for change in changes:
        if 'tolerance' not in change:
            continue
        option = options[change['id']]; delta = Q(change['tolerance'])
        if native:
            prefixes = [f'order{groups[option["axis"], n]}_' for n in option['scope']
                        if (option['axis'], n) in groups]
            indices = [i for i, r in enumerate(program['constraints']) if any(r['id'].startswith(p) for p in prefixes)]
        else:
            indices = option['indices']
        if not indices or touched.intersection(indices):
            raise ValueError('条件范围为空或重复，不能计算偏离。')
        touched.update(indices)
        sid = 'comparison/user/' + option['id']
        if sid in program['sources']:
            raise ValueError('对照来源标识冲突。')
        program['sources'][sid] = ('User-selected hypothetical maximum deviation ' + str(delta) +
            ' for ' + option['label'] + '. This replaces only the listed mean restriction in this comparison; '
            'it is not a statement from the original research or an estimated parameter.')
        rows = []
        if option.get('axis'):
            # All ordered pairs are necessary: adjacent relaxations alone would
            # permit a k-step drop of k*delta, which is not the selected condition.
            for node in option['scope']:
                states = sorted(e for n, a, e in cells if n == node and a == 0)
                pairs = [((node, 0, e), (node, 1, e)) for e in states] if option['axis'] == 'OWN' else [
                    ((node, a, lo), (node, a, hi)) for a in (0, 1) for lo, hi in combinations(states, 2)]
                for low, high in pairs:
                    if option.get('direction') == 'NONINCREASING':
                        low, high = high, low
                    rows.append(difference(cells[low], cells[high], relation='LE'))
        else:
            for i in indices:
                rows.append({k: deepcopy(old_rows[i][k]) for k in ('coefficients', 'relation', 'rhs')})
        compilation = compile_deviation(rows, str(delta), known=known, le_only=True)
        if not replay_compilation(rows, str(delta), compilation, known=known, le_only=True):
            raise ValueError('均值条件的转换记录未通过核对。')
        for i in indices:
            program['constraints'][i]['adoption'] = 'NOT_ADOPTED'
        generated = []
        for j, restriction in enumerate(compilation['generated_rows']):
            rid = 'comparison/' + option['id'] + '/' + str(j)
            if any(r['id'] == rid for r in program['constraints']):
                raise ValueError('对照限制标识冲突。')
            row = dict(id=rid, **restriction, adoption='ADOPTED', source_ids=[sid])
            program['constraints'].append(row); generated.append(row)
        derivation.append(dict(condition_id=option['id'], tolerance=str(delta),
            replaced_indices=indices, replaced_rows=[old_rows[i] for i in indices], generated_rows=generated,
            order_scope='ALL_ORDERED_PAIRS' if option.get('axis') else None,
            compilation=compilation))
    if fixed != {k: v for k, v in program.items() if k not in ('constraints', 'sources')}:
        raise ValueError('偏离转换改变了目标或总体信息。')
    for i, row in enumerate(old_rows):
        expected = dict(row, adoption='NOT_ADOPTED') if i in touched else row
        if program['constraints'][i] != expected:
            raise ValueError('偏离转换改变了未指定条件。')
    if any(program['sources'][k] != v for k, v in old_sources.items()):
        raise ValueError('原文来源发生变化。')
    validate(program)
    return program, dict(native_conversion=conversion, declarations=derivation,
                         fixed_target_and_information=True)
