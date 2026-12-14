"""Source adapter for overall policy shares when selection may depend on outcomes.

For a fixed full plan z and unit i, use one common selection event S=z.
Partition the given mean m into p E[Y_i(z)|S=z] + (1-p) E[Y_i(z)|S!=z].
The second mean is bounded by the outcome domain. This is a linear projection
to the existing joint mean solver, not a model of how S and outcomes co-vary.
The LP certificate is exact for that projection only.
"""
from copy import deepcopy
from fractions import Fraction as F

from cfm_id_bridge.scientific_binding import sha
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources
from . import finite_mean_joint as native
from .dag_backdoor_contract import Unavailable
from .network_policy_population import validate as validate_population
from .observational_policy_bounds import outcome_ranges
from .randomized_policy_bounds import assignment_law

VERSION = 'responsive-policy-outer/1'
OPERATION = 'NETWORK_RESPONSIVE_BOUNDS'
KIND = 'RESPONSIVE_POLICY_OUTER_BOUND'


def arms(target):
    return [p for p in ('', 'reference_')
            if (target.get(p+'draw_rule') or {}).get('value') == 'RESPONSIVE']


def supported_source(s):
    """Eligibility only. Every premise, value, support and target is checked later."""
    info = s['information']['value']
    return (s['family']['value'] == 'NETWORK_FINITE_POLICY'
            and s['study']['value']['outcome_kind'] in ('binary', 'continuous', 'count')
            and info['availability'] == 'SYMBOLIC_POPULATION_OPERATOR'
            and info['operator'] == 'ASSIGNMENT_NODE_MEANS'
            and not (s.get('averaging') or {}).get('value')
            and bool((s.get('exact_means') or {}).get('value')))


def review_item(case, projection):
    en = case.get('response_language') == 'en'
    shares = ', '.join(projection['shares'])
    return dict(code='bound_scope',
        label='What the range covers' if en else '这次范围的含义',
        quote=(f'The plan shares ({shares}) apply to the policy as a whole. One plan applies to all units '
               'at a time. Selection may depend on current conditions. The range may be wider than '
               'the tightest possible range.' if en else
               f'每次为所有对象选用同一套方案。各方案的总体占比为 {shares}，具体选择可以随当时情况变化。'
               '这里给出保守范围，实际范围可能更窄。'))


def _validate_menu(target, nodes):
    options = arms(target)
    if len(options) != 1:
        raise ValueError('ONE_RESPONSIVE_ARM_REQUIRED')
    prefix = options[0]
    if target['quantity'] not in ('MEAN', 'DIFFERENCE') or (
        target['quantity']=='MEAN' and (prefix or target.get('reference_components'))):
        raise ValueError('RESPONSIVE_TARGET_MISMATCH')
    if target.get('distribution_complete') is not True:
        raise ValueError('RESPONSIVE_MENU_INCOMPLETE')
    if (target.get('responsive_shares') or {}).get('value') != 'POLICY_MARGINALS':
        raise ValueError('TARGET_POLICY_SHARES_REQUIRED')
    weights = {n:F(w) for n,w in target['weights'].items()}
    if set(weights)!=set(nodes) or min(weights.values())<0 or sum(weights.values())!=1:
        raise ValueError('COMPLETE_NORMALIZED_TARGET_WEIGHTS_REQUIRED')
    menus = {}
    for arm in (('', 'reference_') if target['quantity']=='DIFFERENCE' else ('',)):
        rows = target.get(arm+'components') or []
        rule = (target.get(arm+'draw_rule') or {}).get('value')
        if not rows or (arm==prefix and len(rows)<2):
            raise ValueError('COMPLETE_POLICY_MENU_REQUIRED')
        if arm!=prefix and rule != ('PRESPECIFIED_RANDOM' if len(rows)>1 else None):
            raise ValueError('REFERENCE_SELECTION_RULE_REQUIRED')
        menu = {}
        for row in rows:
            if row.get('probability_bounds') is not None:
                raise ValueError('FIXED_MARGINAL_SHARES_REQUIRED')
            z = row['assignment']
            if set(z)!=set(nodes) or any(type(x) is not int or x not in (0,1) for x in z.values()):
                raise ValueError('COMPLETE_BINARY_POLICY_REQUIRED')
            key = tuple(z[n] for n in nodes)
            if key in menu:
                raise ValueError('DUPLICATE_COMPLETE_POLICY')
            p = row['probability']
            if p is None and len(rows)>1:
                raise ValueError('TARGET_POLICY_SHARES_REQUIRED')
            menu[key] = F(1) if p is None else F(p)
        if min(menu.values())<=0 or sum(menu.values())!=1:
            raise ValueError('FINITE_POLICY_PROBABILITIES_NOT_NORMALIZED')
        menus[arm]=menu
    return prefix, menus, weights


def project(case, s):
    if not supported_source(s):
        raise ValueError('RESPONSIVE_INFORMATION_NOT_SUPPORTED')
    validate_population(s)
    target=s['target']['value']
    nodes=s['network']['value']['nodes']
    prefix,menus,weights=_validate_menu(target,nodes)
    catalog=sources(case)
    domain=outcome_ranges(s,catalog)
    info=s['information']['value']
    if (info['complete'] is not True or info['same_scope'] is not True
            or info.get('observation') or info.get('signature_cells')):
        raise ValueError('RESPONSIVE_MEAN_SCOPE_REQUIRED')
    if any(c['status']!='NOT_ADOPTED' for c in s['remaining']):
        raise ValueError('ADDITIONAL_RESTRICTIONS_NOT_EXPRESSED')
    if any(c['code']=='mean_sufficiency' and c['status']=='ADOPTED' for c in s['conditions']):
        raise ValueError('RESPONSIVE_SUFFICIENCY_NOT_PROJECTED')

    law,net=assignment_law(s)
    def key(z):
        return tuple(z[n] for n in nodes)
    cells={key(z) for z in info['assignment_cells']}
    if len(cells)!=len(info['assignment_cells']) or len(set(info['outcome_nodes']))!=len(info['outcome_nodes']):
        raise ValueError('DUPLICATE_RESPONSIVE_MEAN_COVERAGE')
    means={};support={}
    for row in s['exact_means']['value']:
        n,z=row['node'],key(row['assignment'])
        if z not in support:
            p=law.full_assignment_probability(net,row['assignment'])
            if p<=0:
                raise ValueError('EXACT_MEAN_CONDITION_HAS_ZERO_SUPPORT')
            support[z]=str(p)
        means[n,z]=F(row['value'])
    declared={(n,z) for n in info['outcome_nodes'] for z in cells}
    if set(means)!=declared:
        raise ValueError('EXACT_MEAN_VALUES_MUST_MATCH_DECLARED_COVERAGE')
    if not all((n,z) in means for n,w in weights.items() if w for menu in menus.values() for z in menu):
        raise ValueError('RESPONSIVE_TARGET_MEANS_INCOMPLETE')

    # Known means for unused cells stay bound to the source and domain checks.
    # No counterfactual mean is filled in from a different assignment.
    active=menus[prefix]
    sign=-1 if prefix else 1
    offset=-sign*sum(p*w*means[n,z] for arm,menu in menus.items() if arm!=prefix
                     for z,p in menu.items() for n,w in weights.items() if w)
    coordinates=[];constraints=[];terms={};mapping=[]
    ids=list(catalog)
    if len(active)*sum(w>0 for w in weights.values())>128:
        raise ValueError('RESPONSIVE_PROJECTION_SIZE_LIMIT')
    for j,(z,p) in enumerate(active.items()):
        for i,n in enumerate(nodes):
            if not weights[n]:
                continue
            lo,hi=domain[n]
            m=means[n,z]
            name=f'selected_{j}_{i}'
            coordinates.append(dict(id=name,description=f'Mean for unit {n} under plan {j+1} when selected',
                lower=str(lo),upper=str(hi),known=None,source_ids=ids))
            terms[name]=str(sign*weights[n]*p)
            # The complement contributes between (1-p)L and (1-p)U.
            # Both rows use the same validated plan probability for every unit.
            for rel,end in (('GE',hi),('LE',lo)):
                constraints.append(dict(id=name+'_'+rel,coefficients={name:str(p)},
                    relation=rel,rhs=str(m-(1-p)*end),adoption='ADOPTED',source_ids=ids))
            mapping.append(dict(id=name,unit=n,plan_index=j,mean=str(m)))
    study=s['study']['value']
    problem=dict(version=native.VERSION,model='FINITE_MEANS_WITH_DECLARED_LINEAR_CONSTRAINTS',
        outcome_domain='BINARY' if study['outcome_kind']=='binary' else 'REAL',
        context=study['fixed_background'],target_description=target['description'],
        target=terms,target_offset=str(offset),coordinates=coordinates,constraints=constraints,
        sources=catalog,information='POPULATION_MEANS',model_complete=True,unresolved=[],
        additional_restrictions=[])
    projection=dict(version=VERSION,node_order=nodes,arm='reference' if prefix else 'first',
        target=deepcopy(target),coordinate_map=mapping,shares=list(map(str,active.values())),
        complete_plans=[list(z) for z in active],reading_sha256=digest(s),
        support=[dict(assignment=list(z),probability=q) for z,q in support.items()],
        scope='OUTER_BOUND_FOR_RETAINED_CAUSAL_MODEL',sharp_for_original_model=False)
    native.validate(problem)
    return problem,projection


def attach(case, record):
    try:
        problem,projection=project(case,record['reading'])
    except (ValueError,TypeError,KeyError,ArithmeticError,Unavailable) as exc:
        code=str(exc)
        return code if code.isidentifier() and code.isupper() else 'RESPONSIVE_PROJECTION_NOT_AVAILABLE'
    record.update(operation=OPERATION,problem=problem,projection=projection)
    return None


def complete(case, r, review):
    from . import joint_natural_entry as flow
    from cfm_id_llm import network_existing_reading as reader
    e=r['joint_entry']
    problem,projection=project(case,e['reading'])
    if problem!=e['problem'] or projection!=e['projection']:
        raise ValueError('RESPONSIVE_PROJECTION_CHANGED')
    result=native.submit(problem,dict(version=native.VERSION,problem_sha256=sha(native.validate(problem)),
        reviewer='homepage researcher',authority=review['authority'],
        evidence='Reviewed assignment means, overall policy shares, bounded outcomes and outer scope. '
                 'Completeness refers only to the projected linear program. '+review['binding'],
        decisions={k:'ACCEPTED' for k in native.DECISIONS}))
    verified=result.get('independent_replay',False)
    en=case.get('response_language')=='en'
    message=('The range could not be verified.' if en else '未能核验范围。')
    if verified:
        proof=result['certificate']
        cert=dict(version=VERSION,kind=KIND,status=proof['status'],sharp=False,
            bound_scope=projection['scope'],lower=proof.get('lower'),upper=proof.get('upper'),
            target=deepcopy(projection['target']),reading_sha256=digest(e['reading']),
            projection_sha256=digest(projection),problem_sha256=digest(problem),
            outcome_kind=e['reading']['study']['value']['outcome_kind'],native_certificate=deepcopy(proof))
        cert['certificate_sha256']=digest(cert)
        result=dict(result,certificate=cert)
        message=('The range allows the choice of plan to depend on current conditions.'
                 if en else '计算允许方案选择随当时情况变化。')
        if proof['status']=='INCOMPATIBLE':
            message=('These inputs cannot hold together.' if en else '这些信息无法同时成立。')
        r['proof']=dict(method=OPERATION,binder=flow.VERSION,certificate=cert,
            projection=projection,source_binding=reader.binding(case,e['reading']),review_binding=review['binding'])
    e.update(completed=True,state=result['state'],reason_code=result.get('reason_code'),
             native_result=result,message=message)
    r.update(review_record=deepcopy(review),backend_called=result['backend_called'],independent_replay=verified,
             decision='CONDITIONAL_RESULT' if verified else 'WITHHELD')
    return r
