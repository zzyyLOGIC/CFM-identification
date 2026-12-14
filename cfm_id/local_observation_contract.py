"""Bind recorded variables to a symbolic observed-law functional.

This never substitutes empirical values for population means. Measurement
coverage and the nature of the source remain separately audited claims.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.network_evidence import canonical_target  # also used by policy readings


def target_study(reading,target):
    """An outcome-specific copy, never an in-place alteration of source facts."""
    outcome=target.get('outcome')
    if outcome is None:return reading
    result=deepcopy(reading)
    for key in ('outcome','outcome_kind','outcome_unit'):
        result['study']['value'][key]=outcome[key]
    result['outcome_bounds']=(dict(value=deepcopy(outcome['bounds']),evidence=[])
        if outcome.get('bounds') else None)
    return result


def observed_operator(info):
    if info['availability']!='FINITE_SAMPLE' or info['operator']!='FINITE_SAMPLE':return None
    obs=info.get('observation') or {}
    if 'treatment_matches_definition' in obs and obs['treatment_matches_definition'] is not True:return None
    if info['same_scope'] is True and all(obs.get(k) is True for k in (
            'complete_assignment_recorded','outcomes_with_assignment','complete_outcome_recording')):
        return 'NODE_FULL_LAW'
    return None


def information_basis(info):
    return dict(kind='OBSERVED_LAW_FUNCTIONAL',source_nature='FINITE_SAMPLE',
        numeric_population_known=False,empirical_values_substituted=False,
        observation=deepcopy(info['observation']),outcome_nodes=deepcopy(info['outcome_nodes']),
        operator=observed_operator(info))


def assignment_risk_basis(reading, claim, target):
    """Factor one binary outcome with a known design. Never join different outcomes.

    The source declares the entire function r_i(t), not observed frequencies.
    For t in the draw's support, the two masses are q(t) r_i(t) and
    q(t) (1-r_i(t)). A missing q remains a design gap. Only the symbolic
    operator is built here, with no zero-probability conditioning.
    """
    info=claim['value']
    study=target_study(reading,target)['study']['value']
    design=reading.get('design') or {}
    if (info.get('operator')!='BINARY_RISK_BY_ASSIGNMENT'
            or info.get('availability')!='SYMBOLIC_POPULATION_OPERATOR'
            or info.get('same_scope') is not True or info.get('observation')
            or info.get('arm_cells') or not claim.get('evidence')
            or study.get('outcome_kind')!='binary' or study.get('regime')!='EXPERIMENTAL'
            or not design.get('value') or not design.get('evidence')):
        return None
    nodes=info.get('outcome_nodes') or []
    if (not nodes or len(set(nodes))!=len(nodes)
            or not set(nodes)<=set(reading['network']['value']['nodes'])
            or not {n for n,w in target['weights'].items() if F(w)}<=set(nodes)):
        return None
    return dict(kind='BINARY_CONDITIONAL_RISK_WITH_DESIGN',operator='NODE_FULL_LAW',
        outcome_nodes=list(nodes), source=deepcopy(claim),design=deepcopy(design),
        event=study['outcome'],period=study['period'],
        mass_rule='P(Y_i=y,T=t)=q(t)*(r_i(t) if y=1 else 1-r_i(t)) on the support of q',
        empirical_values_substituted=False,joint_outcome_vector=False)


def exact_policy_mean_basis(s, needed):
    """Finite numeric population means for the requested full plans suffice.

    Require full coverage of the *original* draw as well as the target plans.
    Checking masses of supplied coordinates avoids enumerating missing plans.
    """
    from pfn_pipeline.network_inquiry_shadow import _make_design
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import AssignmentSpec
    from .network_policy_population import native_network
    from cfm_id_llm.compact_study import digest
    means=s.get('exact_means') or {}
    info=s['information']['value']
    design=s.get('design') or {}
    target=s['target']['value']
    plans=(target.get('components') or []) + (target.get('reference_components') or [])
    if (s['family']['value']!='NETWORK_FINITE_POLICY' or not needed or not plans
            or any(not c.get('assignment') for c in plans)
            or not design.get('value') or not design.get('evidence') or not means.get('value')
            or not means.get('evidence') or (s.get('averaging') or {}).get('value')
            or info.get('operator')!='ASSIGNMENT_NODE_MEANS' or info.get('same_scope') is not True
            or info.get('availability')!='SYMBOLIC_POPULATION_OPERATOR'
            or not needed<=set(info.get('outcome_nodes') or [])):
        return None
    try:
        law=AssignmentSpec(_make_design(design['value']))
        net=native_network(s)
        def key(z):
            if set(z)!=set(net.node_ids) or any(type(a) is not int or a not in (0,1) for a in z.values()):
                raise ValueError('INVALID_ASSIGNMENT')
            return tuple(z[n] for n in net.node_ids)
        coverage={}
        for row in means['value']:
            if row.get('context') is not None or row['node'] not in net.node_ids:
                return None
            F(row['value'])
            group=coverage.setdefault(key(row['assignment']),set())
            if row['node'] in group:
                return None
            group.add(row['node'])
        available={k for k,nodes in coverage.items() if needed<=nodes}
        if not {key(c['assignment']) for c in plans}<=available:
            return None
        if not available<={key(z) for z in info['assignment_cells']}:
            return None
        masses=[law.full_assignment_probability(net,dict(zip(net.node_ids,k))) for k in available]
        if any(p<=0 for p in masses) or sum(masses)!=1:
            return None
    except (ValueError,TypeError,ArithmeticError,KeyError):
        return None
    return dict(rule='EXACT_MEANS_COVER_DESIGN_AND_TARGET',nodes=sorted(needed),
                cells=len(available),source_sha256=digest(means),design_sha256=digest(design))


def bounded_mean_basis(reading,nodes,*,count_support=False):
    """A defined bounded outcome implies finite means; sample extrema do not."""
    from .point_outcome_domain import validate
    limits=validate(reading)
    kind=reading['study']['value']['outcome_kind']
    binary=kind=='binary'
    # Counts have a nonnegative domain by definition. An upper bound must
    # still be a validated support bound, never a maximum seen in a sample.
    count=count_support and kind=='count'
    if not nodes or not (binary or all(n in limits and limits[n][1] is not None
            and (limits[n][0] is not None or count) for n in nodes)):
        return None
    basis=dict(rule='BOUNDED_OUTCOME_IMPLIES_FINITE_EVENT_MEAN',nodes=sorted(nodes),
        source=deepcopy(reading['study'] if binary else reading['outcome_bounds']))
    if count and any(limits[n][0] is None for n in nodes):
        basis.update(lower_basis='NONNEGATIVE_COUNT',outcome_definition=deepcopy(reading['study']))
    return basis


def policy_mean_scope(reading,entry):
    """Only evaluated outcomes need moments. Assignments still use the full roster."""
    from . import condition_decisions as decisions
    nodes=reading['network']['value']['nodes']
    if not decisions.uses_current_scope(entry):
        return nodes
    weights=reading['target']['value'].get('weights')
    if not weights or set(weights)!=set(nodes) or len(nodes)!=len(set(nodes)):
        return nodes
    values={n:F(w) for n,w in weights.items()}
    if any(w<0 for w in values.values()) or sum(values.values())!=1:
        return nodes
    return [n for n in nodes if values[n]>0]


def observational_bounded_mean_basis(facts):
    """Translate the audited observational domain to the existing moment check.

    The source declaration stays unchanged. Only all-target outcome definitions
    (or the declared binary outcome type) supply a bound; never sample extrema.
    """
    st=facts['study'];nodes=facts['target']['population'];raw=facts.get('outcome_definition_range')
    if not nodes or facts['assumptions']['finite_conditional_first_moments']['value'] is not None:return None
    binary=st['outcome_kind']=='BINARY'
    if not binary and (not raw or raw.get('basis')!='OUTCOME_DEFINITION'
            or raw.get('scope')!='ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES' or not raw.get('source_ids')):return None
    rows=[]
    if raw and raw.get('basis')=='OUTCOME_DEFINITION' and raw.get('scope')=='ALL_ORIGINAL_TARGET_POTENTIAL_OUTCOMES':
        rows=[dict(node=n,lower=raw['lower'],upper=raw['upper'],range_basis='DECLARED_SUPPORT',
            assignment_scope='ALL_ASSIGNMENTS',unit=raw.get('unit')) for n in nodes]
    translated=dict(study=dict(value=dict(outcome_kind='binary' if binary else 'continuous',
        period=st['context'],outcome_unit=(raw or {}).get('unit'))),network=dict(value=dict(nodes=st['nodes'])),
        outcome_bounds=dict(value=dict(ranges=rows)))
    result=bounded_mean_basis(translated,set(nodes))
    if result:result['source']=deepcopy(st if binary else raw)
    return result
