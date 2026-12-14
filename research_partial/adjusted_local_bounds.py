"""Conditional consistency bounds for the original adjusted network target.

Called after source binding and native baseline replay. Native support tables
provide P(H=h | C,W); population stratum masses, NOT propensities, average
the target. Exposure sufficiency is retained so Y_i(h) remains well-defined.
The finite mean box is an outer relaxation of the retained causal model.
See ADJUSTED_LOCAL_BOUNDS_ZH.md for the identity and literature boundary.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id import observational_methods as methods, network_extended_dispatch as entry
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources
from . import separable_mean_bounds as composition
from .mean_restriction_edits import compile_deviation, replay_compilation, tolerance

SUFFICIENCY = 'potential_outcome_exposure_sufficiency'
EXCHANGEABILITY = {
    methods.STRATIFIED_EFFECT: 'exposure_level_conditional_exchangeability',
    methods.NODEWISE_EFFECT: 'local_covariate_exposure_mean_exchangeability',
}


def _cells(facts, method, proof, information, *, allow_zero=False):
    """Convert independently replayed support proofs; never infer new masses."""
    if 'partial_probability_cells' in proof:
        if not allow_zero:raise ValueError('PARTIAL_PROBABILITY_REQUIRES_DIRECT_BOUNDS')
        cells=deepcopy(proof['partial_probability_cells'])
        for c in cells:
            lo,hi=F(c['probability_lower']),F(c['probability_upper'])
            if not 0<=lo<=hi<=1 or not 0<F(c['mass'])<=1:
                raise ValueError('INVALID_PARTIAL_PROBABILITY_SUPPORT')
            if c['probability'] != (str(lo) if lo==hi else None):
                raise ValueError('UNCERTAIN_PROBABILITY_CHANGED_TO_POINT')
            if hi==0 and c['observed_mean_available']:
                raise ValueError('CONDITIONAL_MEAN_DECLARED_ON_ZERO_SUPPORT')
            if c['term']['node_id'] not in facts['target']['population']:
                raise ValueError('ADJUSTED_TARGET_SCOPE_CHANGED')
        return cells
    terms = proof['terms']
    cells = []
    if method == methods.STRATIFIED_EFFECT:
        masses = {r['label']: F(r['mass']) for r in information['strata']}
        support = dict(proof['support_by_stratum'])
        if set(masses) != set(support) or sum(masses.values(), F(0)) != 1:
            raise ValueError('ADJUSTED_STRATUM_SCOPE_CHANGED')
        for label, probabilities in proof['support_by_stratum']:
            if len(probabilities) != len(terms):
                raise ValueError('ADJUSTED_SUPPORT_TERMS_CHANGED')
            for term, probability in zip(terms, probabilities):
                cells.append(dict(term=deepcopy(term), stratum=dict(label=label),
                    mass=str(masses[label]), probability=probability))
    else:
        supports = {(n, a, e): rows for n, a, e, rows in proof['support_by_term']}
        if len(supports) != len(terms):
            raise ValueError('ADJUSTED_SUPPORT_TERMS_CHANGED')
        for term in terms:
            key = (term['node_id'], term['own_treatment'], term['exposure_state'])
            rows = supports[key]
            if sum((F(row[2]) for row in rows), F(0)) != 1:
                raise ValueError('ADJUSTED_LOCAL_MASSES_CHANGED')
            for own, neighbors, mass, probability in rows:
                cells.append(dict(term=deepcopy(term),
                    stratum=dict(own_feature=own, neighbor_feature_count=neighbors),
                    mass=mass, probability=probability))
    unavailable={(x['node'],x['own'],x['exposure'],digest(x['stratum']))
        for x in proof.get('unavailable_positive_mean_cells',[])}
    for cell in cells:
        if (not 0 < F(cell['mass']) <= 1 or not 0 <= F(cell['probability']) <= 1
                or (F(cell['probability'])==0 and not allow_zero)):
            raise ValueError('ADJUSTED_POSITIVE_POPULATION_SUPPORT_REQUIRED')
        if cell['term']['node_id'] not in facts['target']['population']:
            raise ValueError('ADJUSTED_TARGET_SCOPE_CHANGED')
        t=cell['term']
        if (t['node_id'],t['own_treatment'],t['exposure_state'],digest(cell['stratum'])) in unavailable:
            cell['observed_mean_available']=False
    return cells


def known_mean_weight(cell):
    """Lower event probability supplies a valid outer bound, not a point law."""
    if cell.get('observed_mean_available') is False:return F(0)
    return F(cell['probability_lower'] if 'probability_lower' in cell else cell['probability'])


def requirements(facts, method, source_index, *, outcome_range=None):
    """Shared input boundary for advance notice and actual projection.

    Passing this check does not predict a result or replace certificate replay.
    """
    if method not in EXCHANGEABILITY:
        raise ValueError('ADJUSTED_METHOD_REQUIRED')
    assumptions = facts['assumptions']
    if assumptions[SUFFICIENCY]['value'] is not True:
        return 'UNSUPPORTED', '撤去暴露充分性后，同一个人和同伴状态不再保证对应唯一潜在结果；不能沿用原状态目标求界。'
    kind = facts['study']['outcome_kind']
    if kind not in ('BINARY', 'CONTINUOUS'):
        return 'UNSUPPORTED', '当前转换只接受二元结果或有明确取值范围的连续结果。'
    from .bounded_outcome_condition import missing_basic_conditions
    if missing_basic_conditions(facts,entry.BASIC):
        return 'UNSUPPORTED', '一致性、固定网络或有限均值条件未保留，当前分解不能使用。'
    allowed = set(entry.BASIC) | {SUFFICIENCY}
    if (any(c['value'] is True for k, c in assumptions.items() if k not in allowed)
            or facts['additional_restrictions'] or facts['unresolved']):
        return 'UNSUPPORTED', '还有已采用条件或资料限制未纳入这条求界转换，不能忽略它们继续给结论。'
    if assumptions[EXCHANGEABILITY[method]]['value'] is not False:
        raise ValueError('EXPLICIT_EXCHANGEABILITY_WITHDRAWAL_REQUIRED')
    info = facts['information'][source_index]
    operators = {methods.STRATIFIED_EFFECT: {'STRATIFIED_ARM_LAW'},
                 methods.NODEWISE_EFFECT: {'NODEWISE_ARM_LAW', 'NODEWISE_MIXTURE_ARM_LAW'}}
    if info['operator'] not in operators[method]:
        return 'UNSUPPORTED', '原资料形式不支持这条同目标的分层转换。'
    if kind == 'CONTINUOUS' and outcome_range is None:
        return 'NEEDS_INPUT', '请依据原文确认结果定义的上下限和单位；样本最小值、最大值不能代替潜在结果范围。'
    return None, None


def project(case, facts, method, native_certificate, source_index, *, mean_tolerance=None, outcome_range=None,
            target_receipt=None, audited_range=False):
    """Project a source-replayed baseline; use its probability facts only.

    Point identification is not reused after withdrawing its premise.
    """
    range_binding = None
    lower, upper = '0', '1'
    if audited_range:
        from .bounded_outcome_condition import bind_reading
        range_binding = bind_reading(case, facts)
        lower, upper = (range_binding['declaration'][k] for k in ('lower', 'upper'))
    elif outcome_range is not None:
        from .bounded_outcome_condition import bind
        range_binding = bind(case, facts, outcome_range)
        lower, upper = (range_binding['declaration'][k] for k in ('lower', 'upper'))
    state, reason = requirements(facts, method, source_index, outcome_range=range_binding)
    if state:
        return None, state, reason
    width = F(upper) - F(lower)
    delta = None if mean_tolerance is None else tolerance(mean_tolerance, maximum=str(width))
    info = facts['information'][source_index]
    if target_receipt is not None:
        if native_certificate is not None:raise ValueError('ONE_ADJUSTED_SUPPORT_SOURCE_REQUIRED')
        from .adjusted_local_support import target_support
        from contextlib import nullcontext
        from .partial_assignment_support import historical_marginal_support, historical_shared_support
        historical=(target_receipt.get('version')=='partial-assignment-adjusted-support/1'
            and 'shared_probability_support' not in target_receipt)
        old_shared=(target_receipt.get('shared_probability_support') or {}).get('version')=='shared-assignment-support/1'
        context=historical_marginal_support() if historical else historical_shared_support() if old_shared else nullcontext()
        with context:
            proof=target_support(facts,source_index,method)
        if proof!=target_receipt:raise ValueError('DIRECT_ADJUSTED_TARGET_CHANGED')
    else:
        from cfm_id.observational_contrast_orientation import ordered_proof
        proof = ordered_proof(native_certificate)
    cells = _cells(facts, method, proof, info, allow_zero=target_receipt is not None)
    unobserved = [c for c in cells if c['probability']=='0']
    unavailable=[c for c in cells if c.get('observed_mean_available') is False]
    uncertain=[c for c in cells if c['probability'] is None]
    partial_deviation = bool(uncertain and delta is not None and
        (proof.get('shared_probability_support') or {}).get('status')=='READY')
    if (unobserved or unavailable or (uncertain and not partial_deviation)) and delta is not None:
        raise ValueError('MEAN_DEVIATION_REQUIRES_OBSERVED_REFERENCE_MEAN')
    catalog = sources(case)
    source_ids = list(catalog)
    if range_binding is not None and not audited_range:
        sid = 'hypothesis/confirmed_outcome_definition'
        if sid in catalog:
            raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
        import json
        catalog[sid] = 'User-confirmed interpretation of the original outcome definition, not automatic scientific approval: ' + json.dumps(range_binding, ensure_ascii=False, sort_keys=True)
        source_ids.append(sid)
    affine = lambda value='0', coefficients=None: dict(constant=value, coefficients=coefficients or {})
    parameters, coordinates, queries, residuals = [], [], [], []
    restrictions = []
    offset, target = {}, {}
    shared_ready = (proof.get('shared_probability_support') or {}).get('status') == 'READY'
    for cell in cells:
        term = cell['term']
        coefficient = F(term['coefficient']) * F(cell['mass'])
        if not coefficient:
            continue
        known_weight=known_mean_weight(cell)
        needs_mean = bool(known_weight) or (shared_ready and cell.get('observed_mean_available') is True
            and F(cell['probability_upper']) > 0)
        pid = 'm_' + str(len(parameters) + 1) if needs_mean else None
        stratum = cell['stratum']
        label = (stratum['label'] if 'label' in stratum else
                 '本人特征=' + str(stratum['own_feature']) + '，全部邻居中该特征人数=' + str(stratum['neighbor_feature_count']))
        description = (term['node_id'] + '，' + label + '，本人状态=' + str(term['own_treatment'])
                       + '、同伴状态=' + str(term['exposure_state']) + '时的观测条件总体均值')
        if needs_mean:
            parameters.append(dict(id=pid, description=description, lower=lower, upper=upper, source_ids=source_ids))
            if known_weight:offset[pid] = str(coefficient * known_weight)
        binding = dict(node=term['node_id'], own=term['own_treatment'], exposure=term['exposure_state'],
            stratum=deepcopy(stratum), population_mass=cell['mass'], event_probability=cell['probability'],
            target_coefficient=term['coefficient'])
        if 'probability_lower' in cell:
            binding.update(event_probability_lower=cell['probability_lower'],event_probability_upper=cell['probability_upper'],
                consistency_bound_weight=str(known_weight),observed_mean_available=cell['observed_mean_available'])
        if needs_mean:queries.append(dict(id=pid, **binding))
        if known_weight < 1:
            cid = 'u_' + str(len(coordinates) + 1)
            residual_description=(description + '对应的未处于该状态者的潜在均值' if known_weight else
                term['node_id']+'，'+label+'，本人状态='+str(term['own_treatment'])+'、同伴状态='+str(term['exposure_state'])+'下的潜在均值；实际出现概率为零，只使用原结果范围')
            if cell.get('observed_mean_available') is False:
                residual_description=term['node_id']+'，'+label+'，本人状态='+str(term['own_treatment'])+'、同伴状态='+str(term['exposure_state'])+'下的潜在均值；该状态概率已知，但结果均值未提供，只使用原结果范围'
                binding['observed_mean_available']=False
            if 'probability_lower' in cell:
                residual_description=term['node_id']+'，'+label+'，保留原结果范围的求外界辅助均值；未知分配概率未填补'
            coordinates.append(dict(id=cid, description=residual_description,
                lower=affine(lower), upper=affine(upper), known=None, source_ids=source_ids))
            target[cid] = str(coefficient * (1 - known_weight))
            residuals.append(dict(id=cid, **binding))
            if delta is not None and F(delta) < width and not partial_deviation:
                restrictions.append(dict(coefficients={cid: '1'}, relation='EQ',
                    rhs=affine(coefficients={pid: '1'})))
    constraints = []
    deviation = None
    if delta is not None:
        sid = 'hypothesis/local_selection_mean_deviation'
        if sid in catalog:
            raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
        catalog[sid] = ('User-selected hypothetical comparison: within each ORIGINAL node, state and covariate stratum, '
            'the potential outcome mean among those outside this state differs from the observed-state mean by at most '
            + delta + '. This is not original source text, a fitted value or scientific approval.')
        compiled = compile_deviation(restrictions, delta)
        if not replay_compilation(restrictions, delta, compiled):
            raise ValueError('LOCAL_MEAN_DEVIATION_COMPILATION_FAILED')
        constraints = [dict(id='selection_deviation_'+str(j+1), **row, adoption='ADOPTED', source_ids=[sid, *source_ids])
                       for j, row in enumerate(compiled['generated_rows'])]
        deviation = dict(version='local-selection-mean-deviation/1', tolerance=delta,
            definition='abs(E[Y_i(h)|H_i!=h,C_i=c,W]-E[Y_i(h)|H_i=h,C_i=c,W])<=delta',
            scope='original target nodes, both original states, original positive-mass covariate strata',
            compilation=compiled, source_id=sid, original_exchangeability_retained=False,
            zero_recovers_mean_formula_only=True, vacuous_under_binary_range=F(delta)==1)
        if range_binding is not None:
            deviation.pop('vacuous_under_binary_range')
            deviation.update(unit=range_binding['declaration']['unit'],
                vacuous_under_declared_range=F(delta)==width)
    if not coordinates:
        coordinates = [dict(id='zero', description='常数目标的辅助零坐标',
            lower=affine(), upper=affine(), known=affine(), source_ids=source_ids)]
        target = {'zero': '0'}
    problem = dict(version='symbolic-mean-joint-1', model='FINITE_MEANS_AFFINE_PARAMETERS', outcome_domain='REAL' if range_binding else 'BINARY',
        context=facts['study']['context'] + '；' + facts['conditioning']['definition'],
        target_description='原评价人群、原两端比较，按原处理前特征的总体分布平均',
        target=target, target_offset=affine(coefficients=offset), parameters=parameters,
        coordinates=coordinates, constraints=constraints, sources=catalog, information='POPULATION_MEANS',
        model_complete=True, unresolved=[], additional_restrictions=[])
    relation_projection=None
    if partial_deviation or any(r['adoption']!='NOT_ADOPTED' for r in facts.get('mean_relations',[])):
        from .adjusted_mean_relations import project as project_relations
        relation_projection=project_relations(case,facts,cells,problem,queries,lower=lower,upper=upper,mean_tolerance=delta)
        problem=relation_projection['problem']
        feasibility=composition.solve(relation_projection['feasibility_box'])
        if not composition.replay(feasibility,relation_projection['feasibility_box']):
            raise ValueError('MEAN_RELATION_FEASIBILITY_REPLAY_FAILED')
        if composition.evaluate(feasibility,relation_projection['feasibility_box'],{})['status']=='INCOMPATIBLE':
            relation_projection['receipt']['data_problem']=deepcopy(problem)
            relation_projection['receipt']['incompatibility_from_declared_conditions_alone']=True
            problem=relation_projection['feasibility_box']
            certificate=feasibility
        else:certificate=composition.solve(problem)
    else:certificate = composition.solve(problem)
    if not composition.replay(certificate, problem):
        raise ValueError('ADJUSTED_BOUND_REPLAY_FAILED')
    projection = dict(version='adjusted-local-consistency-projection/1', method=method,
        target_fingerprint=proof['target_fingerprint'], target=deepcopy(facts['target']),
        information_sha256=digest(info), support_proof_sha256=digest(proof),
        parameter_queries=queries, residual_means=residuals,
        identity='E[Y_i(h)|C_i=c,W]=p_i(h|c,W)*E[Y_i^obs|H_i=h,C_i=c,W]+(1-p_i(h|c,W))*u_i(h,c)',
        retained_definition=SUFFICIENCY, averaging='original population stratum masses',
        problem_sha256=digest(problem), sharp_for_original_model=False)
    if deviation is not None:
        projection['mean_deviation'] = deviation
    if unobserved and 'unobserved_target_cells' in proof:
        projection['unobserved_target_cells']=deepcopy(proof['unobserved_target_cells'])
        projection['identity']='For p>0: E[Y_i(h)|C_i=c,W]=p*m+(1-p)*u. For p=0: E[Y_i(h)|C_i=c,W]=u in [L,U]; no observed conditional mean is defined or queried.'
    if unavailable and 'unavailable_positive_mean_cells' in proof:
        projection['unavailable_positive_mean_cells']=deepcopy(proof['unavailable_positive_mean_cells'])
        projection['identity']='For supplied means: mu=p*m+(1-p)*u. Where the positive-probability mean is not supplied, mu remains in [L,U]; no m parameter or query is invented. The original positive event probability is preserved in the support receipt.'
    if range_binding is not None:
        projection['outcome_range'] = range_binding
    if relation_projection is not None:
        projection['mean_relations']=relation_projection['receipt']
        if delta=='0':projection['identified_mean_identity']='mu_i(h,c)=m_i(h,c) from zero selection-mean deviation; full exchangeability is not asserted'
        projection['identity']=('mu_i(h,c)=p*m+(1-p)*u; u in [L,U]. Declared mean relations constrain mu, with original population masses and explicit scope.' if not unavailable else
            'Known means give mu in [p*m+(1-p)*L,p*m+(1-p)*U]; unavailable means give mu in [L,U]. Declared mean relations constrain those same mu, preserving original population masses and scope.')
    if 'partial_probability_cells' in proof:
        projection['partial_probability_information']=deepcopy(proof['probability_information'])
        projection['partial_probability_cells']=deepcopy(cells)
        projection['identity']='For a supplied mean m and certified event lower bound l: mu is in [l*m+(1-l)*L,l*m+(1-l)*U]. Unknown p is not replaced by l. Missing means retain [L,U]. Original mean relations and population weights are retained; only an outer bound is claimed.'
        shared = proof.get('shared_probability_support')
        if shared_ready:
            from .shared_probability_bounds import build
            data_problem = (relation_projection or {}).get('receipt', {}).get('data_problem', problem)
            projection['shared_probability_bounds'] = build(data_problem, proof, queries, lower=lower, upper=upper,
                mean_mapping=(relation_projection or {}).get('receipt',{}).get('potential_means'),mean_tolerance=delta)
        elif shared:
            projection['shared_probability_diagnostic'] = deepcopy(shared)
    return dict(problem=problem, certificate=certificate, projection=projection), None, None
