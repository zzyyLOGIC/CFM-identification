"""Scoped condition variants over existing mean solvers; no new mathematical rule.

Original evidence is immutable. A user's explicit variation is a hypothetical
condition declaration, not a proof of empirical assumptions or an estimation
authorization. No natural-language rereading or automatic scientific approval.
"""
from copy import deepcopy
from fractions import Fraction as Q
from hashlib import sha256
import json
from .mean_restriction_edits import tolerance


SUPPORTED = ('mean-order-d2-e1-1', 'finite-mean-joint-1')


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _backend(raw):
    if raw.get('version') == SUPPORTED[0]:
        from cfm_id.mean_order_contract import MeanOrderProblem, validate
        from cfm_id.mean_order_solver import solve
        from cfm_id.mean_order_verify import replay
        return validate(MeanOrderProblem.model_validate(raw)), solve, lambda c, p: replay(c, problem=p)
    if raw.get('version') == SUPPORTED[1]:
        from cfm_id.finite_mean_joint_contract import validate
        from cfm_id.finite_mean_joint_solver import solve
        from cfm_id.finite_mean_joint_verify import replay
        return validate(raw), solve, replay
    raise ValueError('当前条件对照只支持已列明的有限均值模型。')


def _number(value):
    from cfm_id.finite_mean_joint_contract import rational
    try:
        return str(rational(value.strip() if isinstance(value, str) else value))
    except (ValueError, TypeError, ZeroDivisionError, OverflowError):
        raise ValueError('请填写有限数值或分数，例如 0.2 或 1/5。') from None


def _axes(mode):
    return set(('OWN', 'PEERS')) if mode == 'BOTH' else set() if mode == 'NONE' else {mode}


def _mode(axes):
    return 'BOTH' if len(axes) == 2 else next(iter(axes)) if axes else 'NONE'


def _frozen(raw):
    value = deepcopy(raw)
    if value['version'] == SUPPORTED[0]:
        value.pop('node_orders')
        for row in value['bounds']:
            row.pop('lower'); row.pop('upper')
    else:
        for row in value['coordinates']:
            row.pop('lower'); row.pop('upper')
        for row in value['constraints']:
            for key in ('adoption', 'relation', 'rhs'):
                row.pop(key)
    return value


def describe(raw, certificate, source_entry=None):
    p, _, replay = _backend(raw)
    if certificate.get('status') not in ('POINT', 'PARTIAL') or not replay(certificate, p):
        raise ValueError('原分析的证书未通过核验，不能建立条件对照。')
    raw = p.model_dump(mode='json')
    options = []
    if raw['version'] == SUPPORTED[0]:
        # Split scopes by their original adoption. Never expand a local premise
        # to nodes outside the explicitly selected option.
        for axis, label in (('OWN', '本人增加使用，自己的平均结果不降低'),
                            ('PEERS', '同伴增加使用，本人的平均结果不降低')):
            for adopted in (True, False):
                nodes = [r['node'] for r in raw['node_orders'] if (axis in _axes(r['mode'])) == adopted]
                if nodes:
                    options.append(dict(id='order-' + str(len(options)), kind='order', label=label,
                        scope=nodes, axis=axis, adopted=adopted))
        if raw['bounds_kind'] == 'CONDITIONAL_MEAN':
            for i, row in enumerate(raw['bounds']):
                options.append(dict(id='range-' + str(i), kind='range', label=row['node'] + '的平均结果范围',
                    scope=[row['node']], lower=row['lower'], upper=row['upper'], index=i))
        context = dict(description='第一项政策减去第二项政策，在原名单中按原权重平均。',
            population=raw['node_order'], first=raw['first'], second=raw['second'], weights=raw['weights'],
            outcome=raw['outcome_definition'], context=raw['context'], information='题目给定的总体均值',
            scale='percentage_points' if raw['outcome_kind'] == 'binary' else 'outcome_unit')
    else:
        for i, row in enumerate(raw['constraints']):
            options.append(dict(id='constraint-' + str(i), kind='linear', label=row['id'],
                description='；'.join(raw['sources'][s] for s in row['source_ids']),
                coefficients=row['coefficients'], relation=row['relation'], rhs=row['rhs'],
                adopted=row['adoption'] == 'ADOPTED', index=i))
        for i, row in enumerate(raw['coordinates']):
            options.append(dict(id='range-' + str(i), kind='range', label=row['description'],
                scope=[row['id']], lower=row['lower'], upper=row['upper'], index=i))
        context = dict(description=raw['target_description'], outcome=raw['outcome_domain'],
            context=raw['context'], information='题目给定的总体均值', scale='outcome_unit',
            target=raw['target'], target_offset=raw['target_offset'])
    from .condition_provenance import permissions
    options, fixed_information = permissions(raw, options, source_entry)
    return dict(problem=raw, options=options, fixed_information=fixed_information, target=context,
        frozen_sha256=digest(_frozen(raw)), interval=[certificate['lower'], certificate['upper']],
        state=certificate['status'])


def prepare_variant(raw, certificate, changes, source_entry=None):
    base = describe(raw, certificate, source_entry)
    if not isinstance(changes, list) or not 1 <= len(changes) <= len(base['options']):
        raise ValueError('请选择至少一项要改变的条件。')
    options = {o['id']: o for o in base['options']}
    changed = deepcopy(base['problem']); seen = set(); records = []
    for change in changes:
        if not isinstance(change, dict) or change.get('id') not in options or change['id'] in seen:
            raise ValueError('条件不存在或重复提交，请重新打开当前结果。')
        seen.add(change['id']); option = options[change['id']]
        kind = option['kind']
        permitted = {'id', 'adopted'} if kind in ('order', 'constraint_group') else (
            {'id', 'lower', 'upper'} if kind in ('range', 'range_group') else {'id', 'adopted', 'relation', 'rhs'})
        if 'tolerance' in change:
            if not option.get('can_relax') or change.get('adopted') is not True:
                raise ValueError('只有原分析已采用且明确可修改的均值条件，才能设置允许偏离。')
            permitted = {'id', 'adopted', 'tolerance'}
        if set(change) != permitted:
            raise ValueError('只能修改列出的条件；不能在这里改目标、数据、名单或其他前提。')
        before = {k: option[k] for k in permitted - {'id', 'tolerance'}}
        if 'tolerance' in change:
            before['tolerance'] = '0'
        after = deepcopy(before)
        if kind in ('order', 'linear', 'constraint_group'):
            if type(change['adopted']) is not bool:
                raise ValueError('请明确选择采用或不采用该条件。')
            after['adopted'] = change['adopted']
        if 'tolerance' in change:
            after['tolerance'] = tolerance(change['tolerance'])
        if kind == 'order':
            for row in changed['node_orders']:
                if row['node'] in option['scope']:
                    axes = _axes(row['mode'])
                    axes.add(option['axis']) if change['adopted'] else axes.discard(option['axis'])
                    row['mode'] = _mode(axes)
        elif kind == 'constraint_group':
            for i in option['indices']:
                changed['constraints'][i]['adoption'] = 'ADOPTED' if after['adopted'] else 'NOT_ADOPTED'
        elif kind in ('range', 'range_group'):
            after.update(lower=_number(change['lower']), upper=_number(change['upper']))
            if Q(after['lower']) > Q(after['upper']):
                raise ValueError('范围下限不能大于上限。')
            key = 'bounds' if changed['version'] == SUPPORTED[0] else 'coordinates'
            for i in option.get('indices', [option.get('index')]):
                changed[key][i].update(after)
        else:
            if change['relation'] not in ('EQ', 'LE', 'GE'):
                raise ValueError('只支持等于、不大于或不小于的线性条件。')
            after.update(relation=change['relation'], rhs=_number(change['rhs']))
            changed['constraints'][option['index']].update(
                adoption='ADOPTED' if after['adopted'] else 'NOT_ADOPTED',
                relation=after['relation'], rhs=after['rhs'])
        if before == after:
            raise ValueError('所选条件没有变化，请修改后再计算。')
        records.append(dict(id=option['id'], kind=kind, label=option['label'],
            scope=option.get('scope'), before=before, after=after,
            tolerance_unit=option.get('tolerance_unit'), tolerance_scope=option.get('tolerance_scope'),
            role=option['role'], sources=option['sources'], source_status=option['source_status']))
    if _frozen(changed) != _frozen(base['problem']):
        raise ValueError('对照改变了目标或固定信息，已停止计算。')
    return base, changed, records


def compare(raw, certificate, changes, source_entry=None):
    base, changed, records = prepare_variant(raw, certificate, changes, source_entry)
    relaxation = None
    if any('tolerance' in r['after'] for r in records):
        from .condition_relaxation import relax
        changed, relaxation = relax(base, changed, {o['id']: o for o in base['options']},
            [dict(id=r['id'], **r['after']) for r in records], source_entry)
    p, solve, replay = _backend(changed)
    cert = solve(p)
    if not replay(cert, p):
        raise ValueError('对照证书未通过独立核验。')
    old_interval = base['interval']
    new_interval = None if cert['status'] == 'INCOMPATIBLE' else [cert['lower'], cert['upper']]
    # Declaration-wise inclusion is sufficient; do not claim a complete test
    # of logical implication between arbitrary linear systems.
    strengthening = weakening = True
    for row in records:
        a, b = row['before'], row['after']
        if 'tolerance' in b:
            strengthening &= Q(b['tolerance']) <= Q(a['tolerance'])
            weakening &= Q(b['tolerance']) >= Q(a['tolerance'])
        elif row['kind'] in ('range', 'range_group'):
            strengthening &= Q(b['lower']) >= Q(a['lower']) and Q(b['upper']) <= Q(a['upper'])
            weakening &= Q(b['lower']) <= Q(a['lower']) and Q(b['upper']) >= Q(a['upper'])
        elif row['kind'] in ('order', 'constraint_group'):
            strengthening &= b['adopted']; weakening &= not b['adopted']
        else:
            if a['adopted'] != b['adopted']:
                strengthening &= b['adopted']; weakening &= not b['adopted']
            elif not b['adopted']:
                pass
            elif a['relation'] == b['relation'] and a['relation'] in ('LE', 'GE'):
                d = (Q(b['rhs']) - Q(a['rhs'])) * (1 if a['relation'] == 'LE' else -1)
                strengthening &= d <= 0; weakening &= d >= 0
            else:
                strengthening = weakening = False
    relation = 'STRENGTHENED' if strengthening and not weakening else 'WEAKENED' if weakening and not strengthening else 'CHANGED'
    if new_interval is not None:
        lo, hi, nlo, nhi = map(Q, (*old_interval, *new_interval))
        if relation == 'WEAKENED' and not nlo <= lo <= hi <= nhi:
            raise ValueError('放宽条件后的区间包含检查未通过。')
        if relation == 'STRENGTHENED' and not lo <= nlo <= nhi <= hi:
            raise ValueError('加强条件后的区间包含检查未通过。')
    return dict(version='condition-variant/1', state=cert['status'], relation=relation,
        target=base['target'], baseline_state=base['state'], baseline_interval=old_interval,
        comparison_interval=new_interval, changes=records, unchanged_target_and_information=True,
        baseline_problem_sha256=digest(base['problem']), comparison_problem_sha256=digest(changed),
        frozen_sha256=base['frozen_sha256'], baseline_certificate=deepcopy(certificate),
        relaxation=relaxation,
        comparison_certificate=cert, baseline_problem=base['problem'], comparison_problem=changed,
        independent_replay=True, scientific_approval=False, estimation_handoff_allowed=False,
        declaration_scope='USER_SELECTED_HYPOTHETICAL_CONDITIONS',
        source_interpretation='Original source texts remain unchanged. Explicit variation records replace only the listed condition declarations for this comparison.')
