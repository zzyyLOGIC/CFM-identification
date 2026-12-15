"""Whole-plan randomization with interference, without a fixed graph.

Only a roster, a joint law and full-plan outcome information enter the
calculation. A separate source audit must establish that realized links do
not define the target, population, draw, or conditioning set. The original
network declaration (including a refusal) stays in the bound source record.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction as F

from cfm_id_llm import joint_reading, whole_assignment_audit as scope
from cfm_id_llm.compact_study import digest
from cfm_id_llm.design_scope_audit import KINDS
from pfn_pipeline._internal.identification.randomized_arm_family import AssignmentSpec
from pfn_pipeline.network_inquiry_shadow import _make_design

OPERATION = 'RANDOMIZED_WHOLE_ASSIGNMENT'
VERSION = 'randomized-whole-assignment/1'
FORMULA = 'sum_z (p_first(z) - p_reference(z)) sum_i w_i E[Y_i^obs | A=z, W]'
ONE_MEAN = 'sum_z p_first(z) sum_i w_i E[Y_i^obs | A=z, W]'


@dataclass(frozen=True)
class _Roster:
    """Only the two design interfaces, deliberately no graph or graph timing."""
    node_order: tuple
    specification: dict

    @property
    def node_ids(self):
        return self.node_order

    def design(self):
        return _make_design(self.specification)


def candidate(case, s, audit):
    """Match on audited source properties. The model answer is not an input."""
    if not scope.matches(case, s, audit):
        return False
    design = (s.get('design') or {}).get('value') or {}
    rule = (audit.get('design_scope') or {})
    t = s['target']['value']
    info = s['information']['value']
    scopes = audit.get('information_scopes') or []
    if (not audit.get('network_premises') or rule.get('basis') != 'EXPLICIT_JOINT_RULE'
            or rule.get('missing_parameter') or design.get('kind') not in KINDS
            or rule.get('rule') != KINDS[design['kind']] or rule['rule'] == 'TWO_STAGE'
            or len(scopes) != 1 or scopes[0]['nature'] != 'POPULATION'
            or scopes[0]['treatments'] != 'FULL_ASSIGNMENT'
            or info['availability'] != 'SYMBOLIC_POPULATION_OPERATOR'
            or (s.get('averaging') or {}).get('value') or t.get('responsive_shares')
            or t['quantity'] not in ('MEAN', 'DIFFERENCE')
            or any(c['code'] == 'mean_sufficiency' and c['status'] in ('ADOPTED', 'CONTRADICTED')
                   for c in s['conditions'])):
        return False
    for prefix in ('', 'reference_'):
        rows = t.get(prefix + 'components') or []
        choice = (t.get(prefix + 'draw_rule') or {}).get('value')
        if choice != ('PRESPECIFIED_RANDOM' if len(rows) > 1 else None):
            return False
        if any(z.get('probability_bounds') is not None for z in rows):
            return False
    return True


def link_limit(case, s, audit):
    """Explain a verified scope limit, never approve a disputed classification."""
    roles = audit.get(scope.KEY) or {}
    if (s['family']['value'] != 'OTHER' or 'USES_LINKS' not in roles.values()
            or not scope.requested(s) or not audit.get('findings')
            or audit.get('binding') != joint_reading.binding(case, s)
            or audit.get('scientific_approval') is not False):
        return None
    fields = {f['field']: f for f in audit['findings']}
    if not all(fields.get(k, {}).get('evidence') for k in ('family','target','target_scope_crosscheck')):
        return None
    disputes = {k for k,f in fields.items() if f['verdict'] != 'MATCH'}
    if disputes:
        # Whether the reader calls this a policy or OTHER cannot remove
        # the post-draw selection. Require two matched checks of the target
        # and preserve every objection. Target errors still require repair.
        if (disputes not in ({'family'}, {'family', 'coverage'})
                or any(fields[k]['verdict'] != 'READING_ERROR' or not fields[k]['evidence']
                       for k in disputes)
                or roles.get('population') != 'USES_LINKS'
                or not any(c['code'] == 'fixed_network' and c['status'] == 'NOT_ADOPTED'
                           and c['evidence'] and fields.get(f'conditions.{i}', {}).get('evidence')
                           for i,c in enumerate(s['conditions']))):
            return None
    en = case.get('response_language') == 'en'
    if roles.get('population') == 'USES_LINKS':
        message = ('The group is defined by observed links. This method needs a group fixed before the draw. Comparing everyone would answer a different question.'
                   if en else '所问人群由实际关系确定。当前方法需要事前确定的名单，改成比较所有人会改变原问题。')
    else:
        message = ('This comparison depends on the observed links. The full-plan method cannot leave them out.'
                   if en else '这项比较用到了实际形成的关系。仅凭完整安排无法核验这个问题。')
    if disputes:
        message += (' The review also disagreed on the method category. No formula was issued.'
                    if en else '复核对方法归类仍有分歧，本次未出具公式。')
    return 'WHOLE_PLAN_LINK_DEPENDENT_SCOPE', message


def link_boundary(case, r):
    from .joint_natural_entry import stop
    entry = r['joint_entry']
    limit = link_limit(case, entry['reading'], entry['audit'])
    return stop(r, 'UNSUPPORTED', *limit) if limit else None


def _vector(names, z):
    if set(z) != set(names) or any(type(x) is not int or x not in (0, 1) for x in z.values()):
        raise ValueError('COMPLETE_BINARY_POLICY_REQUIRED')
    return tuple(z[n] for n in names)


def _arms(target):
    yield 'first', 1, target['components']
    if target['quantity'] == 'DIFFERENCE':
        yield 'reference', -1, target['reference_components']


def _draws(problem, *, independent=False):
    roster = _Roster(tuple(problem['nodes']), problem['design'])
    if independent:
        # The second existing implementation works with design() and
        # node_order only. Do not create a fictitious pretreatment network.
        from pfn_pipeline.identification_policy_r1b import _independent_q
        return lambda z: _independent_q(roster, z)
    law = AssignmentSpec(roster.design())
    return lambda z: law.full_assignment_probability(roster, dict(zip(roster.node_order, z)))


def prepare(case, e):
    """Apply after the shared validation of weights, periods, sources and restrictions."""
    from cfm_id_llm import network_existing_reading as reader
    s, a = e['reading'], e['audit']
    if not candidate(case, s, a) or reader.check_audit_current(case, s, a) != a:
        raise ValueError('WHOLE_PLAN_SOURCE_NOT_CHECKED')
    info, t = s['information']['value'], s['target']['value']
    names = list(s['network']['value']['nodes'])
    if (not names or len(set(names)) != len(names) or info['complete'] is not True
            or info['same_scope'] is not True or info.get('observation')
            or info.get('signature_cells') or len(set(info['outcome_nodes'])) != len(info['outcome_nodes'])
            or not set(info['outcome_nodes']) <= set(names)
            or not {n for n in names if F(t['weights'][n])} <= set(info['outcome_nodes'])
            or info['operator'] == 'FULL_JOINT_LAW' and set(info['outcome_nodes']) != set(names)):
        raise ValueError('WHOLE_PLAN_OUTCOME_SCOPE')
    problem = dict(version=VERSION, nodes=names, design=deepcopy(s['design']['value']),
                   study=deepcopy(s['study']['value']), target=deepcopy(t),
                   information=deepcopy(info), source_binding=reader.binding(case, s),
                   audit_sha256=digest(a), role_version=scope.VERSION, roles=deepcopy(a[scope.KEY]))
    mass = _draws(problem)
    cells = [_vector(names, z) for z in info['assignment_cells']]
    if (bool(cells) != (info['operator'] == 'ASSIGNMENT_NODE_MEANS')
            or len(set(cells)) != len(cells) or any(mass(z) <= 0 for z in cells)):
        raise ValueError('WHOLE_PLAN_SOURCE_CELLS')
    for row in (s.get('exact_means') or {}).get('value') or []:
        if mass(_vector(names, row['assignment'])) <= 0:
            raise ValueError('WHOLE_PLAN_SOURCE_CELLS')
    for _, _, items in _arms(t):
        if not items:
            raise ValueError('WHOLE_PLAN_NO_TARGET')
        for row in items:
            z = _vector(names, row['assignment'])
            if mass(z) <= 0:
                raise ValueError('WHOLE_PLAN_NO_SUPPORT')
            if cells and z not in cells:
                raise ValueError('WHOLE_PLAN_MEAN_UNAVAILABLE')
    return problem


def review_item(english, *, observational=False):
    if observational:
        return dict(code='whole_assignment_scope',
            label='What changes' if english else '比较范围',
            quote=('Compare complete plans for the same units and weights. Use the overall shares '
                   'and averages for those plans. Later links do not define the groups or outcomes.'
                   if english else '名单和权重不变，比较完整方案。使用各方案的总体占比和平均结果，不按事后关系分组或定义结果。'))
    return dict(code='whole_assignment_scope',
        label='What changes' if english else '比较范围',
        quote=('Compare complete assignments for the same units and weights. Interactions can change after the draw. '
               'No one is selected or grouped by those later links.' if english else
               '按相同名单和权重比较完整安排。抽签后各对象之间可以相互影响，不按事后关系筛选或分组。'))


def _net(target, names):
    result = defaultdict(F)
    for _, sign, items in _arms(target):
        for row in items:
            result[_vector(names, row['assignment'])] += sign * F(row['probability'] or '1')
    return {z: c for z, c in result.items() if c}


def solve(problem, review_binding):
    t, names = problem['target'], problem['nodes']
    mass = _draws(problem)
    plans = [dict(assignment=list(z), coefficient=str(c), draw_probability=str(mass(z)))
             for z, c in _net(t, names).items()]
    return dict(kind=OPERATION, version=VERSION, problem_sha256=digest(problem),
                review_binding=review_binding, target=deepcopy(t), study=deepcopy(problem['study']),
                node_order=list(names), plans=plans,
                identified_functional=FORMULA if t['quantity']=='DIFFERENCE' else ONE_MEAN)


def verify(problem, binding, cert):
    """Re-evaluate every full plan using a separate design probability algorithm."""
    t, names, info = problem['target'], problem['nodes'], problem['information']
    if (problem['version'] != VERSION or cert['kind'] != OPERATION or cert['version'] != VERSION
            or cert['problem_sha256'] != digest(problem) or cert['review_binding'] != binding
            or cert['target'] != t or cert['study'] != problem['study'] or cert['node_order'] != names
            or cert['identified_functional'] != (FORMULA if t['quantity']=='DIFFERENCE' else ONE_MEAN)):
        return False
    q = _draws(problem, independent=True)
    covered = {_vector(names, z) for z in info['assignment_cells']}
    if any(q(z) <= 0 for z in covered):
        return False
    expected = defaultdict(F)
    for side in ('components', 'reference_components'):
        rows = t.get(side) or []
        if not rows:
            if side == 'components' or t['quantity'] == 'DIFFERENCE':
                return False
            continue
        total = F(0)
        for item in rows:
            z = _vector(names, item['assignment'])
            p = F(item['probability'] if item['probability'] is not None else '1')
            if p <= 0 or q(z) <= 0 or (covered and z not in covered):
                return False
            total += p
            expected[z] += p if side == 'components' else -p
        if total != 1:
            return False
    actual = {}
    for row in cert['plans']:
        z = tuple(row['assignment'])
        if (len(z) != len(names) or any(type(i) is not int or i not in (0,1) for i in z)
                or z in actual or row['draw_probability'] != str(q(z))):
            return False
        actual[z] = F(row['coefficient'])
    return actual == {z: c for z, c in expected.items() if c}


def complete(r, review, binder):
    from .network_policy_population import evaluate_report
    e = r['joint_entry']
    cert = solve(e['problem'], review['binding'])
    if not verify(e['problem'], review['binding'], cert):
        raise ValueError('WHOLE_PLAN_REPLAY_MISMATCH')
    e.update(completed=True, state='POINT', reason_code=None,
             native_result=dict(state='POINT', certificate=cert, independent_replay=True),
             message='已核对完整安排的抽签概率和结果资料。比较保留安排后自然发生的相互影响。')
    r.update(backend_called=True, independent_replay=True, decision='CONDITIONAL_RESULT',
             proof=dict(method=OPERATION, binder=binder, certificate=cert,
                        source_binding=e['problem']['source_binding'], review_binding=review['binding']))
    evaluated = evaluate_report(r)
    if evaluated is not None:
        e['native_result']['population_evaluation'] = evaluated
    return r
