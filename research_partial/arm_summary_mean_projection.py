"""Keep arm-level means while projecting a declared complete assignment law.

Factorized/mixture input identifies assignment probabilities, not each diagonal
outcome mean. Those diagonals remain unknown coordinates constrained by the
original arm mean. This converts information; it adds no exposure sufficiency.
"""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
import json

from cfm_id.dag_backdoor_contract import fail, Unavailable
from cfm_id.observational_policy_bounds import affine
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources
from .mean_restriction_edits import compile_deviation, replay_compilation, tolerance
from . import separable_mean_bounds as composition

OPERATORS = frozenset(('FACTORIZED_ARM_LAW', 'MIXTURE_ARM_LAW'))
MAX_ASSIGNMENTS = 128  # conversion guard; original per-connected-block limits also apply


def assignment_law(information, nodes):
    """Exact mixture first, then condition; never average node marginals."""
    from pfn_pipeline.identification_observational_mixture_a4 import _canonical_components
    if information['operator'] not in OPERATORS:
        raise ValueError('ARM_SUMMARY_INFORMATION_REQUIRED')
    rows = ([dict(weight='1', probabilities=information['probabilities'])]
            if information['operator'] == 'FACTORIZED_ARM_LAW' else information['mixture_components'])
    if any(set(row['probabilities']) != set(nodes) for row in rows):
        raise ValueError('ASSIGNMENT_LAW_NODE_SCOPE_CHANGED')
    components = _canonical_components([(row['weight'], tuple(row['probabilities'][n] for n in nodes)) for row in rows])
    law = {}
    for weight, raw in components:
        probabilities = tuple(map(F, raw))
        variable = sum(0 < p < 1 for p in probabilities)
        if variable > MAX_ASSIGNMENTS.bit_length() - 1:
            fail('RESOURCE_LIMIT', 'ASSIGNMENT_LAW_EXPANSION_LIMIT')
        choices = [(0,) if p == 0 else (1,) if p == 1 else (0, 1) for p in probabilities]
        for z in product(*choices):
            mass = F(weight)
            for a, p in zip(z, probabilities):
                mass *= p if a else 1 - p
            law[z] = law.get(z, F(0)) + mass
            if len(law) > MAX_ASSIGNMENTS:
                fail('RESOURCE_LIMIT', 'ASSIGNMENT_LAW_EXPANSION_LIMIT')
    if sum(law.values(), F(0)) != 1 or any(p <= 0 for p in law.values()):
        raise ValueError('EXACT_ASSIGNMENT_LAW_NOT_NORMALIZED')
    law = dict(sorted(law.items()))
    return law, dict(version='observational-arm-law-expansion/1', operator=information['operator'],
        information_sha256=digest(information), node_order=list(nodes), canonical_components=components,
        assignment_masses=[dict(assignment=list(z), probability=str(p)) for z, p in law.items()],
        outcome_mean_resolution='ORIGINAL_NODE_ARM_ONLY', complete_assignment_means_known=False,
        mixture_is_adjustment_variable=False)


def project(case, facts, inquiry, native_certificate, source_index, *, range_binding=None, mean_tolerance=None, target_receipt=None, _coalesce=False):
    from pfn_pipeline.identification_observational_r3 import _validated_exposure_signature
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import neighbor_set
    info = facts['information'][source_index]
    if info['availability'] != 'SYMBOLIC_POPULATION_OPERATOR':
        raise ValueError('POPULATION_ARM_MEANS_REQUIRED')
    nodes = facts['study']['nodes']; positions = {n: i for i, n in enumerate(nodes)}
    law, law_receipt = assignment_law(info, nodes)
    # A verified POINT baseline is optional. Direct bounds use an independently
    # constructed target/support receipt, containing no exchangeability license.
    if (native_certificate is None) == (target_receipt is None):
        raise ValueError('EXACTLY_ONE_TARGET_SUPPORT_OR_POINT_CERTIFICATE_REQUIRED')
    from cfm_id.observational_contrast_orientation import ordered_proof
    proofs = [target_receipt] if target_receipt is not None else [ordered_proof(native_certificate)]
    if len(proofs) != 1:
        raise ValueError('SINGLE_OBSERVED_AVERAGE_TARGET_REQUIRED')
    proof = proofs[0]
    if len(proof['terms']) != len(proof['arm_support']):
        raise ValueError('ORIGINAL_ARM_SUPPORT_CHANGED')
    exposure = _validated_exposure_signature(inquiry.study, inquiry.signature, set(facts['target']['population']))
    covered = {(c['node'], c['own'], c['exposure']) for c in info['covered_cells']}
    lower, upper = ('0', '1') if range_binding is None else (
        range_binding['declaration'][k] for k in ('lower', 'upper'))
    width = F(upper) - F(lower)
    delta = None if mean_tolerance is None else tolerance(mean_tolerance, maximum=str(width))
    catalog = sources(case)

    def hypothetical(sid, text):
        if sid in catalog:
            raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
        catalog[sid] = text

    if range_binding is not None:
        hypothetical('hypothesis/confirmed_outcome_definition',
            'User-confirmed original outcome definition, not machine-approved semantics: ' +
            json.dumps(range_binding, ensure_ascii=False, sort_keys=True))
    if delta is not None:
        hypothetical('hypothesis/full_assignment_selection_mean_deviation',
            'Hypothetical abs(E[Y_i(z)|A!=z,W]-E[Y_i^obs|A=z,W]) <= ' + delta +
            ' for original target units and complete assignments; diagonal means remain unknown. No new scientific approval.')
    source_ids = list(catalog)
    parameters, coordinates, constraints, queries, cells, relations = [], [], [], [], [], []
    target = {}

    def coordinate(prefix, description):
        cid = prefix + '_' + str(len(coordinates) + 1)
        coordinates.append(dict(id=cid, description=description, lower=affine(lower), upper=affine(upper),
                                known=None, source_ids=source_ids))
        return cid

    for term, certified_support in zip(proof['terms'], proof['arm_support']):
        node, own, state = term['node_id'], term['own_treatment'], term['exposure_state']
        if node not in facts['target']['population'] or node not in info['outcome_nodes'] or (node, own, state) not in covered:
            raise ValueError('ORIGINAL_ARM_MEAN_NOT_COVERED')
        refs = exposure.reference_nodes(inquiry.study.network(), node)
        if refs is None:
            refs = neighbor_set(inquiry.study.network(), node)
        selected = [(z, p) for z, p in law.items() if z[positions[node]] == own and
            exposure.classify(sum(z[positions[n]] for n in refs), len(refs)) == state]
        mass = sum((p for _, p in selected), F(0))
        if not mass > 0 or mass != F(certified_support):
            raise ValueError('INDEPENDENT_ORIGINAL_ARM_SUPPORT_MISMATCH')
        pid = 'm_' + str(len(parameters) + 1)
        label = node + '，本人状态=' + str(own) + '、同伴状态=' + str(state)
        parameters.append(dict(id=pid, description=label + '时的观测条件总体均值',
                               lower=lower, upper=upper, source_ids=source_ids))
        equality, members = {}, []
        groups={}
        for z,p in selected:
            groups.setdefault(p if _coalesce else z,[]).append((z,p))
        group_receipts=[]
        for rows in groups.values():
            z,p=rows[0]
            # Identical probability means identical objective/equality ratios,
            # box bounds and (optional) deviation rows. Weighted averages of
            # each (d,u) pair preserve all rows; assigning the average pair to
            # each member lifts every reduced feasible point. This is exact LP
            # projection, NOT an assumption that actual member outcomes agree.
            q = sum((pr/mass for _,pr in rows),F(0))
            description=str(z) if len(rows)==1 else str(len(rows))+'份等概率完整安排的加权汇总'
            diagonal = coordinate('d', node + '在完整安排' + description + '下的未知观测均值细项')
            equality[diagonal] = str(q)
            target[diagonal] = str(F(term['coefficient']) * q * p)
            residual = None
            if p < 1:
                residual = coordinate('u', node + '在未采用完整安排' + description + '者中的该安排潜在均值')
                target[residual] = str(F(term['coefficient']) * q * (1-p))
                if delta is not None and F(delta) < width:
                    relations.append(dict(coefficients={residual:'1', diagonal:'-1'}, relation='EQ', rhs=affine()))
            members.extend(dict(assignment=list(z), probability=str(pr), conditional_weight=str(pr/mass),
                                diagonal_coordinate=diagonal, residual_coordinate=residual) for z,pr in rows)
            group_receipts.append(dict(assignments=[list(z) for z,_ in rows],probability=str(p),
                total_conditional_weight=str(q),diagonal_coordinate=diagonal,residual_coordinate=residual))
        # This is original observed information, never a withdrawable assumption.
        constraints.append(dict(id='original_arm_mean_'+str(len(queries)+1), coefficients=equality,
            relation='EQ', rhs=affine(coefficients={pid:'1'}), adoption='ADOPTED', source_ids=source_ids))
        queries.append(dict(id=pid, node=node, own=own, exposure=state, event_probability=str(mass)))
        cell=dict(term=deepcopy(term), event_probability=str(mass), parameter=pid, assignments=members)
        if _coalesce:cell['equal_probability_groups']=group_receipts
        cells.append(cell)
    deviation = None
    if delta is not None:
        compiled = compile_deviation(relations, delta)
        if not replay_compilation(relations, delta, compiled):
            raise ValueError('ASSIGNMENT_MEAN_DEVIATION_COMPILATION_FAILED')
        constraints.extend(dict(id='assignment_deviation_'+str(i+1), **r, adoption='ADOPTED', source_ids=source_ids)
                           for i, r in enumerate(compiled['generated_rows']))
        deviation = dict(tolerance=delta, compilation=compiled, definition='abs(u_iz-d_iz)<=delta',
            original_exchangeability_retained=False, zero_recovers_mean_formula_only=True,
            vacuous_under_declared_range=F(delta)==width)
    problem = dict(version='symbolic-mean-joint-1', model='FINITE_MEANS_AFFINE_PARAMETERS',
        outcome_domain='REAL' if range_binding is not None else 'BINARY',
        context=facts['study']['context']+'；'+facts['conditioning']['definition'],
        target_description='原局部效应、同一评价人群及实际分配律平均；保留原汇总均值资料',
        parameters=parameters, coordinates=coordinates, constraints=constraints, target=target, target_offset=affine(),
        sources=catalog, information='POPULATION_MEANS', model_complete=True, unresolved=[], additional_restrictions=[])
    try:certificate = composition.solve(problem)
    except Unavailable as exc:
        if exc.state!='RESOURCE_LIMIT' or _coalesce:raise
        # Accepted historical small problems keep their original certificates.
        # Only a computation-limit failure enables the exact reduction.
        return project(case,facts,inquiry,native_certificate,source_index,
            range_binding=range_binding,mean_tolerance=mean_tolerance,
            target_receipt=target_receipt,_coalesce=True)
    if not composition.replay(certificate, problem):
        raise ValueError('ARM_SUMMARY_OUTER_REPLAY_FAILED')
    receipt = dict(version='observed-arm-summary-projection/1', information_sha256=digest(info),
        target=deepcopy(facts['target']), target_fingerprint=proof['target_fingerprint'],
        support_proof_sha256=digest(proof), assignment_law=law_receipt, parameter_queries=queries, cells=cells,
        identity='sum_z q(z|arm)*(p(z)*d_iz+(1-p(z))*u_iz), with sum_z q(z|arm)*d_iz=m_i(arm)',
        mean_deviation=deviation, outcome_range=deepcopy(range_binding),
        complete_assignment_means_known=False, exposure_sufficiency_added=False,
        problem_sha256=digest(problem), sharp_for_original_model=False)
    if _coalesce:
        receipt.update(version='observed-arm-summary-projection/2',
            exact_probability_group_projection=True,
            projection_lift='Each original member can take its group average pair; all original boxes, mean equation and uniform deviation rows are then preserved.',
            member_outcome_equality_assumed=False)
    return dict(problem=problem, certificate=certificate, projection=receipt), None, None
