"""Same-target IV monotonicity withdrawal through the existing exact IV kernels.

Does not mint a Review, alter the original eight-cell law, substitute an ATE for
a LATE, or claim scientific approval. Native certificates remain unmodified.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from cfm_id import joint_natural_entry as workflow,iv_route_contract,iv_research
from cfm_id.iv_ate_verify import verify_ate_result
from .condition_withdrawal import withdraw

OPERATION='BINARY_IV_SOURCE'
STATES=('POINT','PARTIAL','INCOMPATIBLE')
CODE='monotonicity_direction'


def _withdrawal_support(target):
    late=target['kind']=='LATE'
    return dict(state='UNSUPPORTED' if late else 'CHECK_ON_RUN',scope='SINGLE_CHANGE',reason=(
        '仍然保留原题的依从者人群和LATE目标。当前库没有撤去单调性后的LATE识别或求界方法。' if late else
        '对原总体ATE和原概率表重新求界；可能仍可点识别、只能确定界限，或仍与其余条件不相容。'))


def _baseline(case,report):
    e=report.get('joint_entry') or {}
    if (e.get('operation')!=OPERATION or e.get('state') not in STATES or not e.get('completed')
            or not workflow.replay(case,report.get('draft'),report)):
        raise ValueError('原IV分析的来源、目标、条件和证书未通过重新核验。')
    return deepcopy(e['reading'])


def _tex(value):
    q=F(value)
    return str(q.numerator) if q.denominator==1 else rf'\frac{{{q.numerator}}}{{{q.denominator}}}'


def _display(state,interval,kind):
    if state=='INCOMPATIBLE':return dict(formula='原概率表与所列条件不相容。',formula_latex=False)
    label=r'\tau_C' if kind=='LATE' else r'\tau'
    formula=label+'='+_tex(interval[0]) if interval[0]==interval[1] else label+r'\in\left['+_tex(interval[0])+','+_tex(interval[1])+r'\right]'
    return dict(formula=formula,formula_latex=True)


def describe(case,report):
    s=_baseline(case,report);t=s['target']['value'];st=s['study']['value']
    state=report['joint_entry']['state'];cert=report['joint_entry']['native_result']['certificate']
    value=cert['answer']['value']
    interval=None if state=='INCOMPATIBLE' else deepcopy(value) if isinstance(value,list) else [value,value]
    options=[]
    c=next(c for c in s['conditions'] if c['code']==CODE)
    if c['status']=='ADOPTED':
        options=[dict(id=CODE,kind='route_condition',label=f"{st['instrument']}由0变1，不会使{st['treatment']}由1变0（单调性）",
            adopted=True,can_relax=False,role='原分析采用的研究条件',scope=None,
            scope_note='仅改变原研究人群的单调性；工具与处理的0/1编码、结果和比较方向不变。',
            sources=deepcopy(c['evidence']),source_status='SOURCE_BOUND',source_note='原文保留，本次只撤去这项采用决定。',
            action_support={'WITHDRAW':_withdrawal_support(t)})]
    target=dict(description=st['population']+'；'+t['description'],population=None,weights=None,
        outcome=st['outcome'],context=st['context']+'；'+st['period'],scale='outcome_unit',
        information='原八格总体条件概率，未更换或重估',definition=deepcopy(t),study=deepcopy(st))
    return dict(problem=s,target=target,options=options,fixed_information=[],frozen_sha256=digest(s),
        state=state,interval=interval,parameters=[],**_display(state,interval,t['kind']))


def compare(case,report,changes):
    base=describe(case,report);s,records,_=withdraw(base['problem'],base['options'],changes)
    target=s['target']['value']
    out=dict(version='iv-condition-variant/1',target=base['target'],baseline_state=base['state'],baseline_interval=base['interval'],
        baseline_formula=base['formula'],baseline_parameters=[],comparison_interval=None,comparison_formula=None,
        changes=records,relation='WEAKENED',unchanged_target_and_information=True,
        baseline_problem_sha256=digest(base['problem']),comparison_problem_sha256=digest(s),original_source_sha256=digest(case),
        comparison_reading=s,baseline_certificate=deepcopy(report['joint_entry']['native_result']['certificate']),
        comparison_certificate=None,independent_replay=False,scientific_approval=False,estimation_handoff_allowed=False,
        declaration_scope='USER_SELECTED_HYPOTHETICAL_WITHDRAWAL',parameters=[],methods=[])
    support=_withdrawal_support(target)
    if support['state']=='UNSUPPORTED':
        return dict(out,state='UNSUPPORTED',reason_codes=['LATE_WITHOUT_MONOTONICITY_NOT_IMPLEMENTED'],
            diagnostics=[support['reason'],
                '没有改算总体ATE，没有继续套用原Wald公式，也没有证明这个目标不可识别。'])
    original=report['joint_entry']['problem'];changed=deepcopy(original)
    if original['target']!='ATE' or original['monotonicity'] is not True:
        raise ValueError('IV_BASELINE_TARGET_OR_MONOTONICITY_CHANGED')
    changed['monotonicity']=False
    changed['assumptions']=[c for c in changed['assumptions'] if c!=CODE]
    restored=deepcopy(changed);restored['monotonicity']=True;restored['assumptions']=deepcopy(original['assumptions'])
    if restored!=original:raise ValueError('IV_WITHDRAWAL_CHANGED_TARGET_OR_LAW')
    p=iv_route_contract.IVProblem.model_validate(changed)
    # All retained premises were source-reviewed in the original record.
    # A hypothetical withdrawal needs no fabricated new ACCEPTED review.
    native=iv_research.solve(p)
    if native['status'] not in ('SHARP_BOUNDS','INCOMPATIBLE'):
        return dict(out,state='CHECK_BLOCKED',reason_codes=[native.get('reason_code','IV_CALCULATION_NOT_COMPLETED')],
            diagnostics=['现有IV求界器未完成本组对照；没有沿用原结论。'])
    verification=verify_ate_result(p.observed(),native,monotonicity=False)
    if verification.get('valid') is not True:raise ValueError('IV_COMPARISON_INDEPENDENT_REPLAY_FAILED')
    interval=None;state='INCOMPATIBLE'
    if native['status']=='SHARP_BOUNDS':
        lower,upper=map(F,native['exact']['bounds'])
        if target['treated']==0:lower,upper=-upper,-lower
        interval=[str(lower),str(upper)];state='POINT' if lower==upper else 'PARTIAL'
        if base['interval'] is not None:
            oldlo,oldhi=map(F,base['interval'])
            if lower>oldlo or upper<oldhi:raise ValueError('WITHDRAWAL_SHRANK_IV_IDENTIFIED_SET')
    display=_display(state,interval,'ATE')
    certificate=dict(kind='IV_CONDITION_WITHDRAWAL',problem=changed,native=native,verification=verification,
        requested_target=deepcopy(target),interval=interval,source_sha256=digest(case))
    if state=='INCOMPATIBLE':
        diagnostic='撤去单调性后，原概率表仍与其余IV条件不相容；新的矛盾证据已独立核验。'
    elif base['state']=='INCOMPATIBLE':
        diagnostic='原概率表没有改变。撤去单调性后，剩余IV条件与它相容，已对原总体ATE重新求界。'
    elif interval==base['interval']:
        diagnostic='撤去单调性后已重新求界，本题范围没有变化；没有复用原结果。'
    else:diagnostic='撤去单调性后，对同一人群、同一ATE和同一概率表重新求界。'
    return dict(out,state=state,comparison_interval=interval,comparison_formula=display['formula'],formula_latex=display['formula_latex'],
        comparison_certificate=certificate,independent_replay=True,methods=['iv.binary.ate.type_bounds'],
        bound_scope='CONTRADICTION_FOR_RETAINED_BINARY_IV_MODEL' if state=='INCOMPATIBLE' else 'SHARP_FOR_RETAINED_BINARY_IV_MODEL',sharp_for_original_model=False,
        diagnostics=[diagnostic,'本次结论只针对撤去单调性后的二元IV模型；其余已采用条件保持不变。'])


def replay(case,baseline,variant):
    try:
        changes=[dict(id=c['id'],adopted=c['after']['adopted']) for c in variant['changes']]
        return compare(case,baseline,changes)==variant
    except (ValueError,KeyError,TypeError,IndexError):return False
