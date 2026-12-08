"""Presentation and edit permissions from retained evidence, not question titles.

Unknown constraint roles stay read-only. Native contracts are not extended;
source-bound network projections are replayed before their declarations can
be grouped for comparison. No keyword classifier or new model request.
"""
def references(evidence, catalog):
    out = []
    for e in evidence:
        sid, quote = e.get('source_id'), e.get('quote')
        if not isinstance(quote, str) or not quote.strip() or quote not in catalog.get(sid, ''):
            raise ValueError('条件原文与保存的材料不一致，已停止对照。')
        row = dict(source_id=sid, quote=quote)
        if row not in out:
            out.append(row)
    return out


def annotate(option, *, role, refs=None, note=None):
    return dict(option, role=role, sources=refs or [],
                source_status='QUOTED' if refs else 'RECORD_ONLY', source_note=note or (
                    '以下是原分析引用的材料原文。' if refs else
                    '原分析保存了条件及采用范围，但未保留这条条件与原文的逐项对应。'))


def permissions(problem, options, source_entry=None):
    """Return editable declarations and fixed facts; never infer roles from prose."""
    if problem['version'] == 'mean-order-d2-e1-1':
        editable = [annotate(o, role='均值顺序假设' if o['kind'] == 'order' else '均值范围限制')
                    for o in options if o['kind'] != 'range' or problem['outcome_kind'] != 'binary']
        connected = {n for edge in problem['undirected_edges'] for n in edge}
        for o in editable:
            if o['kind'] == 'order':
                o.update(direction='NONDECREASING', can_relax=o['adopted'] and (
                    o['axis'] == 'OWN' or bool(connected.intersection(o['scope']))),
                    tolerance_unit='结果平均值的原单位；二元结果中 0.05 表示 5 个百分点' if problem['outcome_kind'] == 'binary' else problem['outcome_unit'],
                    tolerance_scope='上述对象，每一对可比较状态的平均结果最多允许降低这个数值。')
        fixed = [dict(label='已知总体均值', description=f"{r['node']}：本人状态 {r['own']}，同伴状态 {r['exposure']}，均值 {r['value']}") for r in problem['values']]
        if problem['bounds_kind'] == 'ALMOST_SURE_OUTCOME' or problem['outcome_kind'] == 'binary':
            fixed.append(dict(label='结果的取值范围', description='这是原题对结果本身的定义或限制，不作为均值假设开关。'))
        return editable, fixed

    # A native linear row alone does not distinguish empirical information,
    # a substantive assumption, or an algebraically generated restriction.
    fixed = [dict(label=c['description'], description='已知总体均值：'+c['known'])
             for c in problem['coordinates'] if c['known'] is not None]
    entry = source_entry or {}
    reading, projection, audit = (entry.get(k) for k in ('reading', 'projection', 'audit'))
    if not reading or not projection or not audit:
        fixed.extend(dict(label=o['label'], description='原记录未区分研究假设与已知信息，暂不提供修改。',
                          sources=[dict(source_id=s, quote=problem['sources'][s]) for s in problem['constraints'][o['index']]['source_ids']]
                          if o['kind'] == 'linear' else []) for o in options)
        return [], fixed

    from cfm_id.network_joint_projection import replay_projection
    if (not audit.get('findings') or any(x['verdict'] != 'MATCH' for x in audit['findings'])
            or not replay_projection(reading, problem['sources'], problem, projection)):
        raise ValueError('条件来源与数学规格的对应未通过核对。')
    catalog = problem['sources']
    cells = {c['id']: c['cell'] for c in projection['cells']}
    fixed = [dict(label=cells[c['id']][0]+'：本人'+('启用' if cells[c['id']][1] else '未启用')+
                       '，同伴状态 '+str(cells[c['id']][2]), description='已知总体均值：'+c['known'])
             for c in problem['coordinates'] if c['known'] is not None]
    editable, covered = [], set()
    for i, order in enumerate(reading.get('mean_orders', [])):
        indices = [j for j, row in enumerate(problem['constraints']) if row['id'].startswith(f'order{i+1}_')]
        if not indices:
            continue
        refs = references(order['evidence'], catalog)
        if not refs:
            raise ValueError('均值顺序缺少原文引用。')
        covered.update(indices)
        editable.append(annotate(dict(id=f'order-group-{i}', kind='constraint_group',
            label=order['description'], scope=order['nodes'], adopted=order['status'] == 'ADOPTED',
            indices=indices, axis='PEERS' if order['axis']=='PEER' else 'OWN',
            direction=order['direction'], can_relax=order['status'] == 'ADOPTED',
            tolerance_unit='结果平均值的原单位；二元结果中 0.05 表示 5 个百分点' if problem['outcome_domain'] == 'BINARY' else '结果平均值的原单位',
            tolerance_scope='对上述对象的任意两个有序状态限制最大偏离，不按相邻档位累加。',
            scope_note='适用于上述对象、原研究背景，以及另一项状态的全部情况。'),
            role='均值顺序假设', refs=refs))

    # Only an explicitly retained and source-audited role can open a switch.
    # Placement in an assumptions field is not evidence of that role.
    for i, row in enumerate(reading['constraints']):
        refs = references(row['evidence'], catalog)
        original = problem['constraints'][i]
        # A single-variable equality may itself be exact population information.
        # Do not turn that into an optional assumption solely from its location.
        is_value = row['relation'] == 'EQ' and len([v for v in original['coefficients'].values() if v != '0']) <= 1
        if refs and row.get('origin_kind') == 'ASSUMPTION' and not is_value:
            covered.add(i)
            editable.append(annotate(dict(id=f'linear-declaration-{i}', kind='constraint_group',
                label=row['description'], scope=list(dict.fromkeys(t['node'] for t in row['terms'])),
                adopted=row['status'] == 'ADOPTED', indices=[i],
                can_relax=row['status'] == 'ADOPTED', tolerance_unit='原关系左侧表达式的单位，原系数保持不变',
                tolerance_scope='不等式允许向不满足的一侧偏离；等式允许向两侧偏离相同数值。',
                scope_note='只改变原文这一条关系的采用方式。若设置允许偏离，保留原系数和原数值，再计算本次放宽后的限制。'),
                role='原文提出并经来源复核的研究假设', refs=refs))

    bounds = reading['bounds']['value']
    bound_refs = references(reading['bounds']['evidence'], catalog)
    if bounds['kind'] == 'CONDITIONAL_MEAN' and bounds['outcome_domain'] == 'REAL' and bound_refs:
        for node in reading['network']['value']['nodes']:
            ids = {c['id'] for c in projection['cells'] if c['cell'][0] == node}
            indices = [i for i, c in enumerate(problem['coordinates']) if c['id'] in ids]
            lo, hi = bounds['by_node'][node]
            editable.append(annotate(dict(id='mean-range-'+str(len(editable)), kind='range_group',
                label=node+'的平均结果范围', scope=[node], indices=indices, lower=lo, upper=hi,
                scope_note='覆盖这个对象的全部本人和同伴状态；已知总体均值仍保持不变。'),
                role='对总体均值给定的范围限制', refs=bound_refs))
    else:
        fixed.append(dict(label='结果取值与范围', description='二元结果的 0—1 范围、或对每个结果的范围限制保持不变。', sources=bound_refs))
    for i, row in enumerate(problem['constraints']):
        if i not in covered:
            original = reading['constraints'][i] if i < len(reading['constraints']) else None
            fixed.append(dict(label=original['description'] if original else row['id'],
                description='这条关系没有明确的可修改假设来源，保持原样，不作为采用或不采用的选项。',
                sources=references(original['evidence'], catalog) if original else
                    [dict(source_id=s, quote=catalog[s]) for s in row['source_ids']]))
    return editable, fixed
