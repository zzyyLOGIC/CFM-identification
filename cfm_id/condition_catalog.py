"""Describe existing comparison permissions; never infer a new causal premise.

Inputs are retained, checked mathematical records. This catalog does not pick a
solver, grant review, or create equations. Execution still uses each route's
source/target binding and independent certificate checks.
"""
from copy import deepcopy
from fractions import Fraction
from .condition_comparison_adapter import digest as _digest

VERSION = 'condition-comparison-catalog/1'
DECISIONS = {'ACCEPTED':'采用', 'REJECTED':'不采用', 'PENDING':'尚未决定'}


def _catalog(kind, summary, options, unavailable, retained, anchor, **extra):
    options=deepcopy(options)
    for option in options:
        support=option.setdefault('action_support',{})
        for action in option['actions']:
            support.setdefault(action,dict(state='CHECK_ON_RUN',scope='REQUESTED_SCENARIO',
                reason='按本次选择的范围重新计算并核验；说明可提交的操作，不预先保证结果。'))
    value = dict(version=VERSION, kind=kind, summary=summary,
        options=options, unavailable=deepcopy(unavailable), retained=retained,
        original_anchor_sha256=_digest(anchor), hypothetical_only=True,
        scientific_approval=False, original_analysis_changed=False, **extra)
    value['catalog_sha256'] = _digest(value)
    return value


def finite_catalog(view):
    options=[]
    for o in view['options']:
        if o['kind'] in ('range','range_group'):
            actions=['CHANGE_MEAN_RANGE']; baseline=f"[{o['lower']}, {o['upper']}]"
            meaning='改变原来对均值设定的范围；已知总体数值和结果定义保持不变。'
        else:
            actions=['WITHDRAW'] if o['adopted'] else ['ADOPT_IN_SCENARIO']
            if o.get('can_relax'): actions.append('RELAX')
            baseline='采用' if o['adopted'] else '不采用'
            meaning='撤去表示不再要求该条件成立，不表示相反条件成立。'
            if o.get('can_relax'):meaning+='允许偏差只替换列明的均值限制；偏差由你指定，不是从数据估出的数值。'
            if o.get('replacement_kind')=='LOCAL_SELECTION_MEAN_DEVIATION':
                meaning+='这里比较同一状态的潜在结果在实际处于该状态者和其他人之间的均值差；零偏差恢复均值公式，不等同于完整的独立性假设。'
            if o.get('hypothetical_addition'):
                meaning='原研究未采用可比性。这里只在对照中限定状态内外的潜在均值差距，原研究决定和未知概率均保持不变；不是从材料中推断出新假设。'
            if o.get('outcome_range_required'):
                meaning+='连续结果需先依据原文确认所有相关潜在结果的取值范围及原单位；本次结论以这一确认范围为前提，不能使用样本极值。'
            if o['kind']=='constraint_group':meaning+='原关系及其系数保持不变；允许偏差不等于任意改写等式或不等式。'
        if o['kind']=='dag_absence':meaning='原完整图没有这对变量的双向边。撤去仅表示在对照图中允许该未测共同原因，不推断现实中存在。'
        support={a:deepcopy(o.get('action_support',{}).get(a,dict(state='CHECK_ON_RUN',
            reason='提交后按本组条件重新计算，并检查是否相容；这里不预先保证能得到结论。',scope='SINGLE_CHANGE'))) for a in actions}
        options.append(dict(id=o['id'],label=o['label'],basis='ORIGINAL_GRAPH_RESTRICTION' if o['kind']=='dag_absence' else 'ORIGINAL_DECLARATION',
            baseline=baseline,actions=actions,meaning=meaning,scope=o.get('scope'),
            sources=o['sources'],source_status=o['source_status'],action_support=support))
    return _catalog('ORIGINAL_RESTRICTIONS',
        '选项来自原分析保留的条件与适用范围；每次只改所选条件。', options,
        [dict(id='other_conditions',label='未列出的其他条件',
              reason='当前记录没有可安全修改的对应关系；不能借用另一项条件的开关。')],
        ['原目标、评价名单、权重与数据','已知总体信息、结果定义及其余条件'],
        dict(problem=view['problem'],frozen=view['frozen_sha256']))


def route_catalog(view):
    value = finite_catalog(view)
    value.update(kind='EXISTING_ROUTE_WITHDRAWAL', summary=
        '撤去或放宽列出的原条件，重新检查已有识别方法；偏差只对提供该选项的均值关系开放。资料不足或方法不支持时说明原因。')
    value.pop('catalog_sha256')
    value['catalog_sha256'] = _digest(value)
    return value


def directed_catalog(result):
    replay=result.get('replay')
    if (result.get('state')!='POINT' or not isinstance(replay,dict)
            or replay.get('passed') is not True or replay.get('source_target_bound') is not True
            or (result.get('native_handoff') or {}).get('kind')!='DIRECTED_EVENT_HT_V1'):
        raise ValueError('请先完成原研究的条件确认、识别和证书核验。')
    premises=result['adopted_conditions']
    labels={'full_vector_randomization':'随机分配', 'consistency':'一致性',
        'fixed_pretreatment_references':'处理前的关系与名单',
        'finite_conditional_first_moments':'所需均值有定义',
        'declared_event_assignment_marginals':'原分配概率'}
    # These are supporting conditions of the original proof, NOT retained
    # theorem assumptions in a simultaneously relaxed mean-bridge model.
    basis=[dict(id=k,label=labels.get(k,k),source=v.get('source',''),
                explanation=v.get('explanation','')) for k,v in premises.items()]
    option=dict(id='aggregate_mean_link',label='原公式中的总体均值对应关系',
        basis='DERIVED_MEAN_RELATION',baseline='两个状态各自精确对应：μ₁=r₁，μ₀=r₀',
        actions=['RELAX_DERIVED_LINK','REMOVE_LINK_WITHIN_DECLARED_RANGE'],
        meaning='另设均值层面的情境：|μ₁−r₁|≤δ，|μ₀−r₀|≤δ。δ由你指定，不从样本估计。',
        scope=[dict(id=t['id'],population=len(t['members'])) for t in result['target']],
        supporting_original_premises=basis)
    unavailable=[dict(id=k,label=labels.get(k,k),reason=
        '当前入口没有为这项前提单独建立偏离模型；拒绝或未确定时，原方法仍停止。') for k in premises]
    unavailable.append(dict(id='cross_network_effect',label='跨校或跨网络影响大小',
        reason='δ不是跨校传播比例，也不是干扰范围；不能用它代替这类问题。'))
    return _catalog('DERIVED_MEAN_LINK_SCENARIO',
        '这里另设“均值对应允许偏差”的情境，不是直接撤去某一项已确认的研究前提。',
        [option],unavailable,
        ['原目标、评价名单、权重、关系方向和数据','原抽签规则仍用于定义同一个设计平均目标'],
        result, original_premises_inherited=False,
        boundary='原研究前提用于原分析。对照改用列明的均值偏差条件，不同时声称那些足以推出精确对应的前提仍全部成立。',
        full_network_sharpness_proved=False)


def paired_catalog(specification, result):
    if result.get('state') not in ('POINT','PARTIAL') or result.get('replay') is not True:
        raise ValueError('请先完成原研究的条件确认、识别和证书核验。')
    state=result['decisions']['mean_comparability']
    if state not in ('ACCEPTED','REJECTED'):
        raise ValueError('原分析的均值可比性尚未决定。')
    p=specification['premises']['mean_comparability']
    option=dict(id='mean_comparability',label='均值可比性',basis='ORIGINAL_ASSUMPTION',
        baseline=DECISIONS[state],original_decision=state,scope=p['scope'],
        sources=deepcopy(p['evidence']),meaning=p['explanation'],
        actions=['WITHDRAW','RELAX'] if state=='ACCEPTED' else ['ADOPT_IN_SCENARIO','ADD_BOUNDED_RESTRICTION'])
    unavailable=[dict(id=k,label=label,reason=reason) for k,label,reason in (
        ('consistency','一致性','当前对照继续采用；没有可复用的单独放宽模型。'),
        ('separate_networks','不同网络之间没有相互影响','当前模型继续采用；撤去后须重新表达跨网络影响，不能沿用本次界限。'),
        ('outcome_range','结果的0–1取值范围','来自结果定义，不能当成可随意取消的研究假设。'))]
    return _catalog('ORIGINAL_MEAN_COMPARABILITY',
        '只改变均值可比性；问题、人群、配对和其他列明条件不变。',
        [option],unavailable,['原目标、全部配对、等权方式与数据','一致性、不同网络之间没有相互影响、结果的0–1范围'],
        dict(target=result['target'],specification=specification,decisions=result['decisions']),
        boundary='未采用不表示反向关系成立。若原分析不采用，δ=0是在对照中新增这项假设，不是恢复原分析。')


def paired_changes(catalog, deltas):
    adopted=catalog['options'][0]['original_decision']=='ACCEPTED'
    def change(d):
        q=Fraction(d)
        if q==0: action,label=('RETAIN','保留均值可比性') if adopted else ('ADOPT_IN_SCENARIO','对照中新增均值可比性')
        elif q==1: action,label=('WITHDRAW','撤去均值可比性') if adopted else ('RETAIN_ABSENCE','仍不采用均值可比性')
        else: action,label=('RELAX','放宽原均值可比性') if adopted else ('ADD_BOUNDED_RESTRICTION','对照中新增均值差距限制')
        return dict(delta=str(q),condition_id='mean_comparability',action=action,label=label)
    return [change(d) for d in deltas]


def directed_changes(deltas, domain):
    width=Fraction(domain['upper'])-Fraction(domain['lower'])
    return [dict(delta=d,condition_id='aggregate_mean_link',
        action='EXACT_MEAN_LINK' if Fraction(d)==0 else 'REMOVE_DERIVED_LINK' if Fraction(d)==width else 'RELAX_DERIVED_LINK',
        label='均值精确对应' if Fraction(d)==0 else '均值之间不再加连接限制，只保留取值范围' if Fraction(d)==width else '允许各均值偏离不超过 δ') for d in deltas]
