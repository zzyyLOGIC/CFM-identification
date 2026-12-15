"""Bind explicit research choices without rewriting the audited source.

Prepared inputs are conditional, not source assertions or approvals. Execution
must first pass the ordinary bound review. Archived entries without VERSION
retain their original interpretation and worksheet bindings.
"""
from copy import deepcopy
from cfm_id_llm.compact_study import digest
from . import condition_decisions as decisions

FLAG = 'source_condition_choices_version'
VERSION = 'source-condition-choices/1'
IV_POINT_VERSION = 'source-condition-choices/iv-point-2'
IV = {
    'instrument_independence': ('邀请分配可用于比较', '邀请或资格的分配与各对象的潜在参加情况和结果无关。'),
    'exclusion_restriction': ('邀请只通过参加影响结果', '邀请或资格本身没有其他影响结果的途径。'),
    'consistency_and_binary_outcome': ('记录对应实际参加情况', '结果按已说明的二元编码记录，实际结果对应实际接受的处理。'),
    'no_interference': ('对象之间不互相影响', '一个对象的结果不受其他对象的邀请和参加情况影响。'),
    'positive_instrument_support': ('两种邀请状态都有机会出现', '在本题总体中，收到和未收到邀请的概率都大于零。'),
    'monotonicity_direction': ('邀请不会使人反而不参加', '没有人会在未获邀请时参加、获邀请后反而不参加。'),
    'complete_model': ('本次采用的条件已列全', '本次分析使用已经列出的全部条件；如果还有其他限制，应先补充材料。'),
    'positive_first_stage': ('邀请确实提高总体参加率', '在本题总体中，邀请提高参加的概率，从而保证依从者人群存在。不能仅用样本中的参加率差确认。'),
}
OBS = {
    'consistency': decisions.EXPLANATIONS['consistency'],
    'fixed_pretreatment_network': decisions.EXPLANATIONS['fixed_network'],
    'finite_conditional_first_moments': decisions.EXPLANATIONS['finite_means'],
    'full_vector_conditional_exchangeability': decisions.EXPLANATIONS['full_vector_exchangeability'],
    'sample_arm_support': ('两种比较状态都有机会出现', '给定本题的处理前背景，每个评价对象的两种比较状态在总体中都有正概率。样本中出现过这些状态不能证明这项条件。'),
}


def enabled(entry):
    return entry.get(FLAG) in (VERSION, IV_POINT_VERSION)


def iv_requirements(entry, reading):
    """Separate the native point question from an exhaustive model inventory.

    Only a silent inventory slot may be omitted. Never synthesize acceptance.
    Raw cells, other restrictions, and review of the selected model still
    travel through the normal source and native IV checks.
    """
    required = set(IV) - {'positive_first_stage', 'monotonicity_direction'}
    if reading['target']['value']['kind'] != 'LATE':
        return required
    required.add('monotonicity_direction')
    info = reading['information']['value']
    if info['kind'] == 'FINITE_SAMPLE':
        required.add('positive_first_stage')
    if entry.get(FLAG) != IV_POINT_VERSION:
        return required
    inventory = [c for c in reading['conditions'] if c['code'] == 'complete_model']
    study = reading['study']['value']
    audit = entry.get('audit') or {}
    if (info['kind'] != 'EXACT_POPULATION_CONDITIONAL_LAW'
            or info['complete'] is not True or info['same_scope'] is not True
            or len(info['cells']) != 8 or not reading['information']['evidence']
            or len(inventory) != 1 or not decisions.unasserted(inventory[0])
            or study.get('outcome_event_code') not in (0, 1)
            or not all((study.get('binary_coding_complete') or {}).get(k) is True
                       for k in ('instrument', 'treatment', 'outcome'))
            or any(c['status'] != 'NOT_ADOPTED' for c in reading['remaining'])
            or not audit.get('findings')
            or any(f['verdict'] != 'MATCH' for f in audit['findings'])):
        return required
    required.remove('complete_model')
    return required


def choice(code, description, scope, status):
    title, explanation = description
    return dict(code=code, label=title, quote='', requires_choice=True,
        decision_origin='EXPLICIT_USER_CHOICE', explanation=explanation,
        source_status=[status], required_scope=deepcopy(scope))


def iv_input(entry, reading, *, english=False):
    s = deepcopy(reading); pending = {}
    if not enabled(entry):return s, pending
    st=s['study']['value']; target=s['target']['value']
    scope=dict(nodes=[], population=st['population'], period=st['period'],
        outcome=st['outcome'], context=st['context'], assignment_scope='DECLARED_BINARY_IV_MODEL')
    required=iv_requirements(entry, reading)
    cs={c['code']:c for c in s['conditions']}
    model_status=cs.get('complete_model',{}).get('status')
    for code in sorted(required):
        # Only the optional first-stage record can be absent in the schema.
        if code not in cs and code!='positive_first_stage':continue
        c=cs.get(code,dict(code=code,status='UNKNOWN',statement='',evidence=[]))
        if c['status'] not in ('UNKNOWN','UNDECIDED'):continue
        description=IV[code]
        if code=='consistency_and_binary_outcome' and c.get('record_scope'):
            description=(
                ('What does the recorded result represent?',
                 'For each person, can we treat the recorded result as the outcome under '
                 'the invitation status and participation that actually occurred?')
                if english else
                ('记录中的结果对应哪种安排？',
                 '能否把每个人的结果理解为在其实际收到或未收到邀请、实际参加或未参加的情况下得到的结果？'))
        pending[code]=choice(code,description,scope,c['status'])
        if code not in cs:s['conditions'].append(c)
        c['status']='ADOPTED'
        # This is explicitly a review-origin premise, never fabricated prose.
        c['decision_origin']='EXPLICIT_USER_CHOICE_REQUIRED'
    # ATE has a native model allowing both directions of participation.
    # Propose that scope on the existing model review, never infer a source
    # decision or silently choose it for a cited/undecided direction.
    mono=cs.get('monotonicity_direction')
    if (decisions.uses_current_scope(entry) and target['kind']=='ATE'
            and decisions.unasserted(mono)
            and model_status in ('ADOPTED','UNKNOWN','UNDECIDED')):
        description=(
            ('Use only the listed conditions',
             'An invitation may encourage some people to participate and discourage others. '
             'Use this model only if all other restrictions are listed here.')
            if english else
            ('只采用本次列出的条件',
             '允许邀请让一些人更愿意参加，也让另一些人不愿参加。请核对其他限制是否已经列全。'))
        selection=choice('complete_model',description,dict(scope,
            target='ATE',monotonicity_direction='NOT_IMPOSED'),model_status)
        selection['source_status'].append(mono['status'])
        selection['source_fields']=['complete_model','monotonicity_direction']
        pending['complete_model']=selection
        # Only this provisional copy is passed to the existing IV contract.
        # The worksheet is unselected. receipt() requires explicit acceptance
        # before the contract can be executed or replayed.
        mono.update(status='NOT_ADOPTED',decision_origin='EXPLICIT_MODEL_SCOPE_REQUIRED')
    return s,pending


def observational_input(entry, facts, plan):
    f=deepcopy(facts); p=deepcopy(plan); pending={}
    if not enabled(entry):return f,p,pending
    if f['target']['averaging']!='OBSERVED_ALLOCATION_CONDITIONAL':return f,p,pending
    nodes=f['target']['population'] or []
    scope=dict(nodes=nodes, period=f['study']['context'], outcome=f['study']['outcome'],
        context=f['conditioning']['definition'], assignment_scope='ALL_COMPLETE_ASSIGNMENTS')
    for code in OBS:
        if code=='sample_arm_support':continue
        c=f['assumptions'][code]
        if c['value'] is not None or code in p.get('derived_conditions',{}):continue
        if c.get('scope') not in (None,'UNKNOWN','ALL_BINARY_ASSIGNMENTS'):continue
        if c.get('covered_nodes') and not set(nodes)<=set(c['covered_nodes']):continue
        if code=='full_vector_conditional_exchangeability' and c.get('conditioning_description') and c.get('conditioning_matches_fixed_context') is not True:continue
        path='assumptions.'+code
        qs=p.get('source_gap_questions',{}).get(path,[])
        if not qs:continue
        pending[code]=choice(code,OBS[code],scope,'UNKNOWN')
        c.update(value=True,source_ids=['research-choice:'+digest([code,scope])])
        if 'scope' in c:c['scope']='ALL_BINARY_ASSIGNMENTS'
        if 'covered_nodes' in c:c['covered_nodes']=nodes
        p['clarification_questions']=[q for q in p.get('clarification_questions',[]) if q not in qs]
        p['source_gap_questions'].pop(path,None)
    support=f.get('sample_arm_support') or {}
    if (support.get('value') is None and support.get('covers_both_requested_arms') is not False
        and (not support.get('covered_nodes') or set(nodes)<=set(support['covered_nodes']))):
        pending['sample_arm_support']=choice('sample_arm_support',OBS['sample_arm_support'],scope,'UNKNOWN')
        f['sample_arm_support']=dict(value=True,covered_nodes=nodes,covers_both_requested_arms=True,
            source_ids=['research-choice:'+digest(['sample_arm_support',scope])])
    return f,p,pending


def worksheet(sheet, pending, entry):
    if not enabled(entry):return
    sheet['decision_format']=decisions.VERSION
    sheet['items']=decisions.replace_items(sheet['items'],pending)


def receipt(reading, prepared, pending, review):
    if not pending:return None
    if any(review['decisions'].get(k)!='ADOPTED' for k in pending):
        raise ValueError('EXPLICIT_RESEARCH_CHOICES_REQUIRED')
    return dict(version=VERSION,source_sha256=digest(reading),prepared_sha256=digest(prepared),
        review_binding=review['binding'],choices=deepcopy(pending),origin='EXPLICIT_USER_REVIEW')
