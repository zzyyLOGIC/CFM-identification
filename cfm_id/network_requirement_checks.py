"""Facts that can be checked before a network solver is available.

Only consume the independently audited reading, never an LLM answer.
These diagnostics are not mathematical results, approvals or query packets.
"""
from fractions import Fraction

from cfm_id_llm import joint_reading
from .network_policy_population import native_network


def _weighted(population, weights):
    if not weights or len(set(population)) != len(population) or set(weights) != set(population):
        raise ValueError('INCOMPLETE_WEIGHT_SCOPE')
    values = {n: Fraction(w) for n, w in weights.items()}
    if any(w < 0 for w in values.values()) or sum(values.values()) != 1:
        raise ValueError('INVALID_WEIGHTS')
    return {n for n, w in values.items() if w}


def _plans(entry, s):
    """Check original draw support and declared coverage, not causal equality."""
    from .network_policy_population import validate
    from .randomized_policy_bounds import assignment_law
    target, info = s['target']['value'], s['information']['value']
    rejected = entry.get('audited_stopping_conditions', [])
    if (len(rejected) != 1 or rejected[0]['code'] != 'fixed_network'
            or rejected[0]['status'] != 'NOT_ADOPTED' or rejected[0] not in s['conditions']
            or target['quantity'] not in ('MEAN', 'DIFFERENCE')
            or not (s.get('design') or {}).get('value')
            or s['study']['value']['regime'] != 'EXPERIMENTAL'
            or (s.get('averaging') or {}).get('value')
            or (s.get('exposure') or {}).get('value')
            or (s.get('mean_sufficiency_scope') or {}).get('value')
            or any(c['status'] != 'NOT_ADOPTED' for c in s['remaining'])
            or any(c['code']=='mean_sufficiency' and c['status'] != 'UNKNOWN'
                   and c['status'] != 'NOT_ADOPTED' for c in s['conditions'])
            or info['availability'] != 'SYMBOLIC_POPULATION_OPERATOR'
            or info['operator'] not in ('ASSIGNMENT_NODE_MEANS', 'FULL_JOINT_LAW', 'NODE_FULL_LAW')
            or info['same_scope'] is not True or info['complete'] is not True):
        return
    # Keep policy probabilities separate from historical design probabilities.
    # Only fixed plans and explicitly pre-specified lotteries are covered here.
    if bool(target.get('reference_components')) != (target['quantity']=='DIFFERENCE'):
        return
    validate(s)
    law, net = assignment_law(s)
    names = net.node_ids
    weighted = _weighted(names, target['weights'])
    if not weighted <= set(info['outcome_nodes']) <= set(names):
        return
    if info['operator'] == 'FULL_JOINT_LAW' and set(info['outcome_nodes']) != set(names):
        return
    cells = set()
    for z in info['assignment_cells']:
        # Use the same design law even for additional declared mean cells.
        if law.full_assignment_probability(net, z) <= 0:
            return
        cells.add(tuple(z[n] for n in names))
    if len(cells) != len(info['assignment_cells']) or bool(cells) != (info['operator']=='ASSIGNMENT_NODE_MEANS'):
        return
    rows = []
    for side in ('', 'reference_') if target['quantity']=='DIFFERENCE' else ('',):
        plans = target[side+'components']
        rule = (target.get(side+'draw_rule') or {}).get('value')
        if not plans or (len(plans)==1 and rule is not None):
            return
        if len(plans)>1 and (rule!='PRESPECIFIED_RANDOM' or target['distribution_complete'] is not True):
            return
        weights = []
        for item in plans:
            if item.get('probability_bounds') is not None:
                return
            p = item['probability']
            weights.append(Fraction(1) if p is None and len(plans)==1 else Fraction(p))
            z = item['assignment']
            mass = law.full_assignment_probability(net, z)
            rows.append(dict(arm='reference' if side else 'first',
                             assigned=[n for n in names if z[n]],
                             draw_probability=str(mass),
                             in_source=bool(mass and (not cells or tuple(z[n] for n in names) in cells))))
        if min(weights)<=0 or sum(weights)!=1:
            return
    return dict(kind='FULL_PLAN_DESIGN', outcome_count=len(weighted), plans=rows)


def _local(entry, s):
    """Structural reachability only. No assignment probability is imputed."""
    from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec
    scope = entry['audit'].get('design_scope') or {}
    gaps = entry.get('gap_reviews') or []
    if (scope.get('basis') != 'EXPLICIT_JOINT_RULE' or scope.get('rule') != 'INDEPENDENT_UNITS'
            or scope.get('missing_parameter') != 'UNIT_PROBABILITIES' or s['design']['value'] is not None
            or not gaps or [(f['field'],f['cause']) for f in gaps[-1]['findings']] != [('design','MISSING_IN_SOURCE')]
            or len(s['targets']) != 1 or s['study']['value']['regime'] != 'EXPERIMENTAL'
            or s['network']['value']['complete'] is not True
            or any(c['status'] != 'NOT_ADOPTED' for c in s['remaining'])):
        return
    target = s['targets'][0]['value']
    if (not target.get('first') or target['kind'] not in ('MEAN','CONTRAST')
            or target['fixed_before_assignment'] is not True
            or target['remaining_assignment'] != 'ORIGINAL_DESIGN_CONDITIONAL'
            or target['same_outcome_and_context'] is not True
            or bool(target['second']) != (target['kind']=='CONTRAST')):
        return
    net = native_network(s)
    pop = _weighted(target['population'], target['weights'])
    from .local_bundle_entry import condition_scope
    fixed = [c for c in s['conditions'] if c['code']=='fixed_network']
    if not pop <= set(net.node_ids) or condition_scope(
            fixed, set(net.node_ids), code='fixed_network', target_index=0)[0] != 'READY':
        return
    exposure = ExposureSpec(**s['exposure']['value'])
    arms = [target['first']] + ([target['second']] if target['second'] else [])
    degrees = dict.fromkeys(net.node_ids, 0)
    for i,j in net.undirected_edges:
        degrees[i] += 1
        degrees[j] += 1
    if exposure.core_collaborators is not None:
        # reference_nodes validates the entire map, including all memberships.
        exposure.reference_nodes(net, net.node_ids[0])
        degrees = {n: len(refs) for n, refs in exposure.core_collaborators.items()}
    available = {}
    unreachable = []
    for n in sorted(pop):
        degree = degrees[n]
        if degree not in available:
            available[degree] = {exposure.classify(k,degree) for k in range(degree+1)}
        if any(a['exposure'] not in available[degree] for a in arms):
            unreachable.append(n)
    return dict(kind='LOCAL_STRUCTURE', outcome_count=len(pop), unreachable=unreachable,
                event_count=len(arms), missing_parameter='UNIT_PROBABILITIES')


def impossible_local_event(case, s, audit, target, index):
    """Stop on an exact zero, never grant identification on a positive value.

    This is an assignment calculation, independent of potential outcomes.
    Use the existing analytic support engine only, with no enumeration fallback.
    """
    return _zero_under_draw(case, s, audit, target, index, diagnostic=False)


def historical_limit(case, s, audit, target, index):
    """Check the *historical* draw without deciding an unresolved target rule.

    Both descriptions must agree on the two events. A zero can inform the
    question, never authorize a method, approve the target or change its law.
    """
    from cfm_id_llm.local_target_event_audit import VERSION, needs_rule
    field = f'targets.{index}'
    events = [x for x in audit.get('local_target_events', []) if x['field'] == field]
    if (audit.get('local_target_event_version') != VERSION or len(events) != 1
            or target['remaining_assignment'] != 'UNKNOWN' or not needs_rule(s, target)
            or target['kind'] != 'CONTRAST'
            or events[0].get('remaining_basis') != 'UNRESOLVED'
            or not events[0].get('remaining_evidence') or not events[0].get('evidence')
            or events[0].get('peer_basis') not in ('THIS_QUESTION', 'EXPLICIT_SHARED')
            or any(target[arm][k] is None or target[arm][k] != events[0].get(arm+'_'+k)
                   for arm in ('first','second') for k in ('own','exposure'))
            or any(f['verdict'] != 'MATCH' and not (
                f['field'] == field and f['verdict'] == 'NEEDS_CLARIFICATION')
                   for f in audit['findings'])):
        return None
    return _zero_under_draw(case, s, audit, target, index, diagnostic=True)


def _analytic_draw(s):
    from pfn_pipeline.network_inquiry_shadow import _make_design
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import AssignmentSpec
    from pfn_pipeline._internal.identification.randomized_arm_family.exposure import ExposureSpec
    from pfn_pipeline._internal.identification.randomized_arm_family.support import SupportEngine
    net = native_network(s)
    law = AssignmentSpec(_make_design(s['design']['value']))
    if not law.has_analytic_count_law:
        raise ValueError('LOCAL_ANALYTIC_SUPPORT_UNAVAILABLE')
    exp = ExposureSpec(**s['exposure']['value'])
    def support(node):
        return SupportEngine.joint_support(network=net, assignment=law, exposure=exp, node_id=node)
    return net, exp, support


def attainable_cells(s, nodes):
    """Positive-probability indices only. This says nothing about data availability."""
    graph=s['network']['value']
    if (s['family']['value']!='NETWORK_LOCAL_BUNDLE' or graph['complete'] is not True
            or graph['undirected'] is not True or s['study']['value']['regime']!='EXPERIMENTAL'
            or not nodes or len(set(nodes))!=len(nodes) or not set(nodes)<=set(graph['nodes'])):
        raise ValueError('LOCAL_SUPPORT_SCOPE_UNVERIFIED')
    net, _, support = _analytic_draw(s)
    cells=[]
    wanted=set(nodes)
    for node in net.node_ids:
        if node not in wanted:
            continue
        law=support(node)
        if not law or any(p<0 for p in law.values()) or sum(law.values())!=1:
            raise ValueError('INVALID_LOCAL_SUPPORT_LAW')
        cells.extend(dict(node=node,own=a,exposure=b)
                     for (a,b),p in sorted(law.items()) if p>0)
    return cells


def _zero_under_draw(case, s, audit, target, index, *, diagnostic):
    scope = audit.get('design_scope') or {}
    design = s['design']['value']
    g = s['network']['value']
    if (s['family']['value'] != 'NETWORK_LOCAL_BUNDLE' or not design
            or s['study']['value']['regime'] != 'EXPERIMENTAL'
            or g['undirected'] is not True or g['complete'] is not True
            or scope.get('basis') != 'EXPLICIT_JOINT_RULE' or not scope.get('evidence')
            or not audit.get('local_target_event_version')
            or audit.get('binding') != joint_reading.binding(case, s)
            or (not diagnostic and target['remaining_assignment'] != 'ORIGINAL_DESIGN_CONDITIONAL')
            or target['fixed_before_assignment'] is not True
            or target['same_outcome_and_context'] is not True
            or target['kind'] not in ('MEAN','CONTRAST')
            or bool(target['second']) != (target['kind']=='CONTRAST')):
        return None
    findings = {f['field']: f for f in audit['findings']}
    field = f'targets.{index}'
    allowed = ('MATCH','NEEDS_CLARIFICATION') if diagnostic else ('MATCH',)
    if (findings.get(field, {}).get('verdict') not in allowed
            or any(findings.get(k, {}).get('verdict')!='MATCH' for k in (
                'family','study','network','design','exposure','target_scope_crosscheck'))):
        return None
    if any(f['verdict']!='MATCH' and k!=field and not k.startswith('conditions.') for k,f in findings.items()):
        return None
    try:
        net, exp, probabilities = _analytic_draw(s)
        active = _weighted(target['population'], target['weights'])
        if not active <= set(net.node_ids):
            return None
        # Missing entries in the complete analytic table have exact mass 0.
        for node in sorted(active):
            support = probabilities(node)
            for arm in ('first','second'):
                a = target[arm]
                if a and not support.get((a['own'],a['exposure']),0):
                    return dict(target_index=index, node=node, arm=arm, own=a['own'],
                                exposure=a['exposure'], grouping=exp.grouping, probability='0',
                                design=design['kind'], binding=audit['binding'])
    except (ValueError, KeyError, ArithmeticError, TypeError):
        # Invalid or unimplemented inputs must still face the normal checks.
        return None


def impossible_message(case, s, event):
    en = case.get('response_language') == 'en'
    design = s['design']['value']
    n = event['node']
    own, peer = event['own'], event['exposure']
    if event['grouping']=='strict_majority_ties_low' and peer in (0,1):
        degree=sum(n in edge for edge in s['network']['value']['edges'])
        minimum=degree//2+1
        if en:
            condition=('selected' if own else 'not selected') + (
                f' with at least {minimum} of {degree} partners selected' if peer else
                f' with at most {degree//2} of {degree} partners selected')
        else:
            condition=('自己入选' if own else '自己未入选') + (
                f'且 {degree} 名同伴中至少 {minimum} 名入选' if peer else
                f'且 {degree} 名同伴中至多 {degree//2} 名入选')
    elif event['grouping']=='any_treated_neighbor':
        if en:
            condition = ('selected' if own else 'not selected') + (
                ' with at least one neighbor selected' if peer else ' with no neighbor selected')
        else:
            condition = ('自己入选' if own else '自己未入选') + (
                '且有邻居入选' if peer else '且没有邻居入选')
    else:
        condition = (f'own status {own} and peer status {peer}' if en else
                     f'自身状态为 {own} 且同伴状态为 {peer}')
    rule = ''
    if design['kind']=='complete_randomization_binary_v1':
        m=design['m']
        rule = (f"The draw selects exactly {m} of {len(s['network']['value']['nodes'])}. "
                if en else f"每轮在 {len(s['network']['value']['nodes'])} 个对象中恰好抽取 {m} 个。")
    if event.get('historical_only'):
        return rule + (f'For {n}, the original draw cannot produce this combination: {condition}. '
                       'Did you intend a different allocation rule? If so, how should it work?'
                       if en else f'原来的抽签无法让 {n} 同时满足“{condition}”。'
                       '你想研究另一种分配办法吗？如果是，请说明怎样分配。')
    return rule + (f'For {n}, this event has zero probability under the stated draw ({condition}). '
        'The requested conditional average is undefined. No units were dropped.' if en else
        f'按该规则，{n} 不可能出现“{condition}”的情况。对应的条件平均值没有定义。已保留原评价名单。')


def annotate(case, report):
    """Attach optional, source-bound notes to a stopped or pending result."""
    e = report['joint_entry']
    e.pop('network_checks', None)
    s, audit = e.get('reading'), e.get('audit')
    if not s or not audit or report.get('independent_replay') or report.get('backend_called'):
        return report
    family = s['family']['value']
    key = (family, e.get('state'), e.get('reason_code'))
    if key == ('NETWORK_FINITE_POLICY','UNSUPPORTED','REQUIRED_PREMISE_NOT_ADOPTED'):
        from cfm_id_llm import network_existing_reading as reader
        check = _plans
    elif key == ('NETWORK_LOCAL_BUNDLE','NEEDS_INPUT','SOURCE_AMBIGUITY'):
        from cfm_id_llm import local_bundle_reading as reader
        check = _local
    else:
        return report
    try:
        fields = set(reader.fields(s))
        findings = audit['findings']
        if (s['network']['value']['undirected'] is not True
                or audit['binding'] != joint_reading.binding(case,s)
                or not fields or len(findings) != len(fields)
                or {f['field'] for f in findings} != fields
                or any(f['verdict'] != ('NEEDS_CLARIFICATION' if check is _local and f['field']=='design'
                                        else 'MATCH') for f in findings)):
            return report
        facts = check(e, s)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        # An incomplete candidate must never trigger a model retry for a note.
        return report
    if facts:
        e['network_checks'] = dict(version='network-input-checks/1', diagnostic_only=True,
                                   source_binding=audit['binding'], **facts)
    return report
