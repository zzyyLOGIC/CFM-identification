"""Explicit, source-bound decisions for standard method premises.

Missing facts are never supplied here. A proposed premise is a question to the
researcher, not a source claim, and cannot execute without the bound review.
Versioned separately so archived reviews keep their original replay contract.
"""
from copy import deepcopy

VERSION = 'condition-decisions/1'
LOCAL_SCOPE_VERSION = 'local-target-review/2'
UNIT_CHOICE_FLAG = 'unit_condition_choice_version'
UNIT_CHOICE_VERSION = 'unit-condition-choice/1'
SCOPE_FLAG = 'premise_applicability_version'
SCOPE_VERSION = 'premise-applicability/1'
EXPLANATIONS = {
    'no_between_unit_interference': ('研究对象之间不互相影响（No interference）',
        '本次分析中，一个对象的结果不受其他对象的处理安排影响。'),
    'recursive_scm': ('按所列关系解释变量的影响（Causal model）',
        '采用无反馈环的因果模型；除图中已列的未观测共同原因外，各变量没有其他共同的外部原因。'),
    'perfect_intervention': ('只改变指定变量（Intervention）',
        '按问题设定处理变量，其他变量的产生机制保持不变。'),
    'strict_positivity': ('各组合在总体中都有机会出现（Positivity）',
        '当前图方法要求所有所列观测变量的联合取值都有正的总体概率。这是采用的前提，不能由一份样本自动证明。'),
    'randomization': ('抽签与可能出现的结果无关（Randomization）',
        '本次按抽签规则产生完整名单；哪份名单被抽中，与各对象在不同安排下可能出现的结果无关。'),
    'consistency': ('记录的结果对应实际安排（Consistency）',
        '实际记录的结果，就是各对象在当时实际执行的完整安排下的结果。'),
    'fixed_network': ('关系网在处理前固定（Pretreatment network）',
        '本次使用的关系网在实施处理前已经确定，且不随处理安排改变。'),
    'finite_means': ('平均结果有定义（Finite means）',
        '本题公式中需要的平均结果存在，且不是无穷大。'),
    'finite_first_moments': ('平均结果有定义（Finite means）',
        '本题公式中需要的平均结果存在，且不是无穷大。'),
    'mean_sufficiency': ('用本人和同伴状态概括平均结果（Mean sufficiency）',
        '对同一个对象，如果两份完整安排中的本人状态和同伴状态相同，它们对应的平均结果也相同。'),
    'first_stage_exclusion': ('名额方案没有额外影响（Exclusion restriction）',
        '最终处理名单相同时，第一阶段抽到哪份名额方案不会另外改变结果。'),
    'full_vector_exchangeability': ('同一背景下各份安排可比较（Exchangeability）',
        '在本次固定的背景下，实际采用哪份完整名单，与各对象在不同名单下可能出现的结果无关。'),
    'finite_mean_model_complete': ('按已列信息确定本次模型',
        '本次求界使用已列出的总体均值、结果范围和全部已采用限制。若还有未提供的限制，请先补充材料。'),
}


def enabled(entry):
    return entry.get('condition_confirmation_version') == VERSION


def uses_current_scope(entry):
    """Archived review sheets retain the scope on which they were approved."""
    return (entry or {}).get(SCOPE_FLAG) == SCOPE_VERSION


def unasserted(record):
    """For a known optional slot only. Never apply to arbitrary restrictions."""
    return bool(record and record.get('status') == 'UNKNOWN' and not record.get('evidence'))


def covers_assignment_scope(record, code, target_index=None):
    """The same scope test for an adopted premise and a proposed decision.

    Local consistency or event means do not assert full-vector randomization.
    A target-specific declaration covers only the explicitly listed target.
    """
    if record.get('all_assignments') is True:return True
    scope=record.get('local_scope')
    if code=='consistency' and scope=='OBSERVED_CONSISTENCY':return True
    if code=='fixed_network' and scope=='FIXED_PRETREATMENT_NETWORK':return True
    return (code=='finite_means' and scope=='TARGET_EVENT_MEANS'
            and target_index is not None and target_index in (record.get('target_indices') or []))


def proposal(entry, code, records, scope):
    """No refusal, no asserted narrower scope, no extraction of new facts."""
    if not enabled(entry) or code not in EXPLANATIONS or not records:
        return None
    if code=='no_between_unit_interference' and entry.get(UNIT_CHOICE_FLAG)!=UNIT_CHOICE_VERSION:
        return None  # Archived sheets keep their original choice/binding shape.
    if not all(c['status'] in ('UNKNOWN', 'UNDECIDED') for c in records):
        return None
    need=set(scope['nodes'])
    scoped=[c for c in records if 'covered_nodes' in c]
    # An explicitly narrower declaration is not a blank choice for a broader
    # premise. Let the existing scope diagnostic handle it.
    if scoped:
        declared=set().union(*(set(c['covered_nodes']) for c in scoped))
        if declared and not need <= declared:return None
        local=any(c.get('local_scope') or c.get('target_indices') for c in scoped)
        if local:
            # Old review records keep their original decision contract. Only
            # the current local adapter offers an explicitly scoped choice.
            indices=scope.get('target_indices') or []
            if entry.get('condition_scope_version')!=LOCAL_SCOPE_VERSION or not indices:return None
            if not all(covers_assignment_scope(c,code,i) for c in scoped for i in indices):return None
            scope=deepcopy(scope)
            scope['assignment_scope']={'consistency':'OBSERVED_CONSISTENCY',
                'fixed_network':'FIXED_PRETREATMENT_NETWORK',
                'finite_means':'TARGET_EVENT_MEANS'}.get(code,'ALL_COMPLETE_ASSIGNMENTS')
        elif any(c.get('all_assignments') is False for c in scoped):return None
        elif (code=='consistency' and entry.get('condition_scope_version')==LOCAL_SCOPE_VERSION
              and scope.get('target_indices') and all(
                  (c.get('record_scope') or {}).get('subject')=='PAIRED_RECORDS'
                  and c['record_scope'].get('actual')=='COMPLETE_ASSIGNMENT' for c in scoped)):
            # A measurement join documents the actual round only. This is
            # still a choice, not a declaration for every hypothetical plan.
            scope=dict(scope,assignment_scope='OBSERVED_CONSISTENCY')
    title,explanation=EXPLANATIONS[code]
    return dict(code=code,label=title,quote='；'.join(c['statement'] for c in records if c.get('statement')),
        requires_choice=True,decision_origin='EXPLICIT_USER_CHOICE',
        explanation=explanation,source_status=[c['status'] for c in records],
        required_scope=deepcopy(scope))


def study_scope(s, *, nodes=None, target_indices=None):
    """Only already read identifiers/definitions; this does not adopt a scope."""
    if (s.get('family') or {}).get('value')=='DAG_JOINT':
        target=s['dag_target']['value']
        scope=dict(nodes=list(s['graph']['value']['nodes']),period=target['period'],
            outcome=list(target['outcome']),context=target['context'],
            interventions=list(target['treatments']),intervention_values=deepcopy(target['intervention_values']),
            assignment_scope='DECLARED_VARIABLE_CAUSAL_MODEL')
        if target.get('query_kind')=='CONTRAST':
            scope.update(reference_intervention_values=deepcopy(target.get('reference_intervention_values')),
                outcome_event=deepcopy(target.get('outcome_event')))
        return scope
    st=(s.get('study') or {}).get('value') or {}
    target=(s.get('network_target') or {}).get('value') or (s.get('target') or {}).get('value') or {}
    result=dict(nodes=list(nodes if nodes is not None else s['network']['value']['nodes']),
        period=st.get('period',target.get('period')),
        outcome=st.get('outcome',target.get('outcome')),
        context=st.get('fixed_background',target.get('context')),
        assignment_scope='ALL_COMPLETE_ASSIGNMENTS')
    if target_indices is not None:result['target_indices']=list(target_indices)
    return result


def replace_items(items, pending):
    """Add choices only for pending items; never relabel a fact as a premise."""
    return [deepcopy(pending.get(x['code'],x)) for x in items]
