"""Same-target withdrawal across existing policy kernels, outside math Core.

Only a source-reviewed baseline is accepted. A withdrawal is a separate
hypothetical overlay, never a replacement source quote or scientific approval.
The binary consistency projection yields outer bounds here: its complete LP
is NOT silently adopted as the complete causal model of the original study.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from cfm_id import joint_natural_entry as workflow
from cfm_id import network_existing_entry as network
from cfm_id.method_compat import canonical_id
from .condition_withdrawal import withdraw
from .mean_restriction_edits import tolerance as mean_tolerance

OPERATIONS=('NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY')
LABELS={'mean_sufficiency':'均值只由本人状态和同伴汇总状态决定',
        'full_vector_exchangeability':'完整安排的无混杂／均值可比性'}


def _baseline(case,report):
    e=report.get('joint_entry') or {}
    if (e.get('operation') not in OPERATIONS or e.get('state')!='POINT'
            or not e.get('completed') or not workflow.replay(case,report['draft'],report)):
        raise ValueError('原政策目标、来源、条件或证书未通过重新核验。')
    return deepcopy(e['reading'])


def _target(s):
    t=s['target']['value'];st=s['study']['value']
    return dict(description=t['description'],population=s['network']['value']['nodes'],
        weights=[t['weights'][n] for n in s['network']['value']['nodes']],
        outcome=st['outcome'],context=st['fixed_background']+'；'+st['period'],
        information='原分析的总体信息；未增加数据',scale='outcome_unit',definition=deepcopy(t))


def _formula(report):
    return report['joint_entry']['native_result']['certificate']['identified_functional']


def _point_display(certificate):
    """Format checked native expression terms, without parsing prose/LLM math."""
    terms={}
    def add(key,weight,description):
        old=terms.get(key,(F(0),description));terms[key]=(old[0]+weight,description)
    def native(answer,coefficient):
        r=answer['result'];route=answer['route']
        if r.get('components'):
            for part,prob in zip(r['components'],r['policy_probabilities']):
                native(dict(route='R1B_FULL_ASSIGNMENT',result=part),coefficient*F(prob))
        elif route in ('R1B_FULL_ASSIGNMENT','R3_FULL_ASSIGNMENT'):
            t=r['target'];z=tuple(t['policy_assignment'])
            for node,w in zip(r['study']['node_order'],t['unit_weights']):
                add(('full',node,z),coefficient*F(w),node+'在完整安排('+','.join(map(str,z))+')下的观测条件总体均值，背景与原分析相同')
        elif route=='R2_MEAN_SIGNATURE':
            for (node,own,exposure),w in zip(r['policy_node_classes'],r['node_weights']):
                add(('signature',node,own,exposure),coefficient*F(w),node+f'在本人状态{own}、同伴状态{exposure}下的观测条件总体均值，背景与原分析相同')
        else:raise ValueError('POINT_DISPLAY_ROUTE_NOT_SUPPORTED')
    def walk(c,coefficient=F(1)):
        if c['kind']=='EXISTING_NETWORK_POLICY_COMPOSITION':
            for sub,w in zip(c['components'],c['coefficients']):walk(sub,coefficient*F(w))
        elif c['kind']=='SAME_TARGET_POLICY_COMPOSITION':
            for sub in c['components']:native(sub['result'],coefficient*F(sub['coefficient']))
        else:native(c['native_outcome'],coefficient)
    try:walk(certificate)
    except (ValueError,KeyError,TypeError):
        return dict(formula=certificate['identified_functional'],formula_latex=False,parameters=[])
    expression=[];parameters=[]
    for weight,description in terms.values():
        if not weight:continue
        i=len(parameters)+1;parameters.append(dict(id='h_'+str(i),symbol='h_'+str(i),description=description))
        expression.append(('-' if weight<0 else '+' if expression else '')+
            ('' if abs(weight)==1 else _tex(abs(weight)))+'h_{'+str(i)+'}')
    return dict(formula=r'\tau='+(''.join(expression) or '0'),formula_latex=True,parameters=parameters)


def describe(case,report):
    s=_baseline(case,report);options=[]
    for c in s['conditions']:
        if c['code'] not in LABELS or c['status']!='ADOPTED':continue
        if c['code']=='full_vector_exchangeability' and s['family']['value']!='NETWORK_OBSERVATIONAL_POLICY':continue
        scope=(s.get('mean_sufficiency_scope') or {}).get('value') or {}
        can_relax=(c['code']=='mean_sufficiency' and bool(scope) and
            s['family']['value']=='NETWORK_OBSERVATIONAL_POLICY' and
            s['study']['value']['outcome_kind'] in ('binary','continuous') and
            s['information']['value']['operator']=='OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS')
        options.append(dict(id=c['code'],kind='route_condition',label=LABELS[c['code']],
            adopted=True,can_relax=can_relax,role='原分析采用的研究条件',
            scope=scope.get('covered_nodes',s['network']['value']['nodes']) if c['code']=='mean_sufficiency' else s['network']['value']['nodes'],
            sources=deepcopy(c['evidence']),source_status='SOURCE_BOUND',
            source_note='原文保留；修改只用于本次假设对照。',
            tolerance_unit='结果为0或1，偏差以结果均值的比例计，填写0到1',
            tolerance_scope='只比较原范围内同一对象、本人状态与同伴状态相同的完整安排；其中任意两个均值的差距都不能超过此值。',
            action_support=_single_change_support(s,c['code'],can_relax),
            scope_note=('偏差为0恢复原均值相等条件。只放宽它时，若原完整安排可比性仍能识别，结论可能保持不变。'
                if can_relax else '本路线目前只支持撤去；没有把未知资料或另一类假设转换成均值偏差。')))
        if s['study']['value']['outcome_kind']=='continuous' and (can_relax or c['code']=='full_vector_exchangeability'):
            from cfm_id_llm.joint_reading import sources,source_descriptions
            labels=source_descriptions(case)
            options[-1].update(outcome_range_required=True,
                outcome_range_actions=['RELAX'] if can_relax else ['WITHDRAW'],
                outcome_definition=s['study']['value']['outcome'],
                tolerance_unit='按原结果单位填写，最大为结果上限减下限',
                range_sources=[dict(source_id=k,quote=v,label=labels.get(k) or '原业务问题')
                    for k,v in sources(case).items() if k=='question' or k in labels])
    return dict(problem=s,options=options,fixed_information=[],target=_target(s),
        frozen_sha256=digest(s),state='POINT',interval=None,
        **_point_display(report['joint_entry']['native_result']['certificate']))


def _policies(s):
    """Coalesce identical full policies with exact signed mixture weights."""
    t=s['target']['value'];nodes=s['network']['value']['nodes'];terms={}
    for sign,side in ((1,t['components']),(-1,t.get('reference_components') or [])):
        for c in side:
            z=tuple(c['assignment'][n] for n in nodes)
            terms[z]=terms.get(z,F(0))+sign*F(c['probability'] or '1')
    return [(str(w),dict(zip(nodes,z))) for z,w in terms.items() if w]


def _point(s,review):
    records=[];attempts=[];failed=[]
    for coef,z in _policies(s):
        child=deepcopy(s)
        child['target']['value'].update(quantity='MEAN',components=[dict(assignment=z,probability=None)],reference_components=None)
        answer,inputs,trace=network._execute(child,review)
        attempts.extend(trace)
        if answer.status!='POINT':failed.append(answer.reason_code);continue
        # _execute checks native replay and the exact target, source and premises.
        records.append(dict(coefficient=coef,policy=z,native_inputs=inputs,
            result=network.payload(answer),method=canonical_id(answer.route),
            formula=answer.result.identified_functional))
    if failed:return None,attempts,failed
    formula=' + '.join('('+r['coefficient']+') * ('+r['formula']+')' for r in records) or '0'
    return dict(kind='SAME_TARGET_POLICY_COMPOSITION',target=deepcopy(s['target']['value']),
        components=records,identified_functional=formula),attempts,[]


def _tex(q):
    q=F(q)
    return str(q.numerator) if q.denominator==1 else rf'\frac{{{q.numerator}}}{{{q.denominator}}}'


def _bounds_formula(cert):
    def affine(values):
        terms=[]
        for i,value in enumerate(values):
            q=F(value)
            if not q:continue
            symbol='' if i==0 else 'm_{'+str(i)+'}'
            term=('' if symbol and abs(q)==1 else _tex(abs(q)))+symbol
            terms.append(('-' if q<0 else '+' if terms else '')+term)
        return ''.join(terms) or '0'
    if cert['version']=='finite-mean-joint-1':return rf'[{_tex(cert["lower"])}, {_tex(cert["upper"])}]'
    def envelope(side,operator):
        terms=list(dict.fromkeys(affine(c['value']) for c in cert[side]))
        return terms[0] if len(terms)==1 else operator+r'\left\{'+r',\;'.join(terms)+r'\right\}'
    return r'\tau\in\left['+envelope('lower',r'\max')+r',\;'+envelope('upper',r'\min')+r'\right]'


def _outer_requirements(s,range_binding=None):
    """The same boundary is used by the catalog and actual calculation."""
    if s['study']['value']['outcome_kind'] not in ('binary','continuous'):
        return '当前转换需要二元结果或有明确取值范围的连续结果。'
    if s['information']['value']['operator']!='OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS':
        return '现有求界入口需要完整安排概率及对应的总体条件均值。'
    # The original plan/replay already rejects unexpressed adopted restrictions.
    allowed={'consistency','fixed_network','finite_means','full_vector_exchangeability','mean_sufficiency'}
    if any(c['status']=='ADOPTED' and c['code'] not in allowed for c in s['conditions']) or any(c['status']!='NOT_ADOPTED' for c in s['remaining']):
        return '还有本转换未表达的限制，不能忽略它们。'
    if s['study']['value']['outcome_kind']=='continuous' and range_binding is None:
        return '请依据原文确认结果定义的上下限和单位；样本极值不能代替潜在结果范围。'
    return None


def _single_change_support(s,code,can_relax):
    state='CHECK_ON_RUN'
    if code=='full_vector_exchangeability':
        reason=_outer_requirements(s)
        if reason:state='NEEDS_INPUT' if _range_missing(s) and _outer_requirements(s,True) is None else 'UNSUPPORTED'
        else:reason='按原资料和仍保留的均值限制尝试求界；不会同时撤去其他条件。'
    elif s['information']['value']['operator']=='NODE_SIGNATURE_MEANS' and _policies(s):
        state='NEEDS_INPUT';reason='原资料只有状态汇总均值；单独撤去均值充分性后，完整安排方法缺少对应总体信息。'
    else:reason='重新检查目标完整安排的支持与资料；条件足够时仍可能得到原公式。'
    result={'WITHDRAW':dict(state=state,reason=reason,scope='SINGLE_CHANGE',
        combination_note='这里只说明单项变化；一起改变多项条件时，后台按整组重新检查。')}
    if can_relax:result['RELAX']=dict(state='CHECK_ON_RUN',scope='SINGLE_CHANGE',reason=
        '偏差为0恢复原均值关系。其余前提仍足够时可能保持点识别；同时撤去可比性时，重新检查能否求界。')
    return result


def _range_missing(s):
    return s['study']['value']['outcome_kind']=='continuous'


def _outer(s,case,mean_tolerance=None,range_binding=None):
    """Reuse the existing consistency identity, without inventing completeness."""
    reason=_outer_requirements(s,range_binding)
    if reason:
        missing=_range_missing(s) and range_binding is None and _outer_requirements(s,True) is None
        return (dict(stopped=True,state='NEEDS_INPUT') if missing else None),reason
    conditions={c['code']:c for c in s['conditions']}
    retained=conditions.get('mean_sufficiency',{}).get('status')=='ADOPTED' or mean_tolerance is not None
    from .network_mean_projection import build
    from . import separable_mean_bounds as composition
    from cfm_id_llm.joint_reading import sources
    try:
        problem,projection=build(s,sources(case),retain_mean_sufficiency=retained,mean_tolerance=mean_tolerance,range_binding=range_binding)
        cert=composition.solve(problem)
        if not composition.replay(cert,problem):raise ValueError('BOUND_REPLAY_FAILED')
        rebuilt,receipt=build(deepcopy(s),sources(case),retain_mean_sufficiency=retained,mean_tolerance=mean_tolerance,range_binding=range_binding)
        if rebuilt!=problem or receipt!=projection:raise ValueError('BOUND_PROJECTION_CHANGED')
    except ValueError as exc:
        if getattr(exc,'state',None)=='RESOURCE_LIMIT':
            return dict(stopped=True,state='RESOURCE_LIMIT'), '保留的均值关系形成的关联块超出当前求界器规模；没有删条件或拆开相互关联的均值。'
        return None,'现有求界入口未完成：'+str(exc)
    numeric=composition.evaluate(cert,problem,{}) if not problem.get('parameters') else None
    return dict(problem=problem,projection=projection,certificate=cert,
        formula=composition.formula(cert,problem),formula_latex=True,
        state=numeric['status'] if numeric else 'PARTIAL',interval=[numeric['lower'],numeric['upper']] if numeric else None,
        retained_mean_sufficiency=retained and (mean_tolerance is None or F(mean_tolerance)==0),
        mean_tolerance=mean_tolerance,
        parameters=[dict(id=p['id'],symbol='m_'+str(i+1),description=p['description'],
            **(dict(lower=p['lower'],upper=p['upper'],unit=range_binding['declaration']['unit']) if range_binding else {}))
            for i,p in enumerate(problem.get('parameters',[]))],
        bound_scope='OUTER_BOUND_FOR_RETAINED_CAUSAL_MODEL',sharp_for_original_model=False,
        model_completeness_adopted=False),None


def _changes(base,changes,case):
    """Keep the original reading, plus a separately declared bounded replacement.

    Positive deviation removes the exact equality from native point methods;
    only the bounds adapter may add the declared weaker relation. No source
    quote or scientific approval is synthesized for the comparison.
    """
    opts={o['id']:o for o in base['options']}
    if not isinstance(changes,list) or not 1<=len(changes)<=len(opts):
        raise ValueError('请选择原分析已采用的条件。')
    seen=set();plain=[];relaxed=[];declared_range=None;range_ids=[];clean=[]
    # A shared range can appear on several selected conditions. Check all of
    # them before interpreting tolerances; input order must not change meaning.
    for original in changes:
        c=deepcopy(original)
        if not isinstance(c,dict):raise ValueError('条件请求必须是记录。')
        if 'outcome_range' in c:
            if not opts.get(c.get('id'),{}).get('outcome_range_required'):
                raise ValueError('这项条件不接受新的取值范围。')
            from .bounded_outcome_condition import declaration
            from .full_assignment_mean_projection import policy_range_facts
            value=declaration(case,policy_range_facts(base['problem']),c.pop('outcome_range'))
            if declared_range is not None and declared_range!=value:raise ValueError('同组对照的结果范围或来源不一致。')
            declared_range=value;range_ids.append(c['id'])
        clean.append(c)
    for c in clean:
        if not isinstance(c,dict) or not isinstance(c.get('id'),str) or c['id'] not in opts or c['id'] in seen:
            raise ValueError('条件标识未知或重复。')
        seen.add(c['id'])
        if 'tolerance' not in c:plain.append(c);continue
        if set(c)!={'id','adopted','tolerance'} or c['adopted'] is not True or not opts[c['id']].get('can_relax'):
            raise ValueError('本路线不能放宽这条条件，或请求改变了额外字段。')
        maximum='1'
        if opts[c['id']].get('outcome_range_required'):
            if declared_range is None:raise ValueError('请先依据原文确认结果定义的上下限和单位。')
            maximum=str(F(declared_range['upper'])-F(declared_range['lower']))
        relaxed.append((c['id'],mean_tolerance(c['tolerance'],maximum=maximum)))
    s,records,_=withdraw(base['problem'],base['options'],plain) if plain else (deepcopy(base['problem']),[],set())
    tolerance=None
    for name,tolerance in relaxed:
        option=opts[name];condition=next(c for c in s['conditions'] if c['code']==name)
        if condition['status']!='ADOPTED':raise ValueError('原分析未采用这条均值关系。')
        condition['status']='NOT_ADOPTED' if F(tolerance)>0 else 'ADOPTED'
        records.append(dict(id=name,label=option['label'],kind=option['kind'],scope=option['scope'],
            sources=deepcopy(option['sources']),source_status=option['source_status'],
            before=dict(adopted=True,tolerance='0'),after=dict(adopted=True,tolerance=tolerance),
            replacement='PAIRWISE_MARGINAL_MEAN_DEVIATION',tolerance_unit=option['tolerance_unit'],tolerance_scope=option['tolerance_scope']))
    # Assert that not a single unrelated reading field was changed.
    restored=deepcopy(s)
    for c in restored['conditions']:
        if c['code'] in seen:c['status']='ADOPTED'
    if restored!=base['problem']:raise ValueError('对照改变了目标、资料或未指定条件。')
    records.sort(key=lambda r:next(i for i,c in enumerate(changes) if c['id']==r['id']))
    for record in records:
        if record['id'] in range_ids:record['after']['outcome_range']=declared_range
    return s,records,seen,tolerance,declared_range


def compare(case,report,changes):
    base=describe(case,report)
    s,records,seen,tolerance,declared_range=_changes(base,changes,case)
    output=dict(version='route-condition-variant/1',target=base['target'],baseline_state='POINT',baseline_interval=None,
        baseline_formula=base['formula'],baseline_parameters=base['parameters'],comparison_interval=None,comparison_formula=None,changes=records,
        relation='EQUIVALENT' if len(records)==1 and tolerance=='0' else 'WEAKENED',
        unchanged_target_and_information=True,baseline_problem_sha256=digest(base['problem']),comparison_problem_sha256=digest(s),
        original_source_sha256=digest(case),comparison_reading=s,baseline_certificate=deepcopy(report['joint_entry']['native_result']['certificate']),
        comparison_certificate=None,independent_replay=False,scientific_approval=False,estimation_handoff_allowed=False,
        declaration_scope='USER_SELECTED_HYPOTHETICAL_REPLACEMENT' if tolerance is not None else 'USER_SELECTED_HYPOTHETICAL_WITHDRAWAL',diagnostics=[],parameters=[])
    range_binding=None
    if declared_range is not None:
        from .bounded_outcome_condition import bind
        from .full_assignment_mean_projection import policy_range_facts
        range_binding=bind(case,policy_range_facts(s),declared_range)
        output.update(relation='CONDITIONAL_ON_CONFIRMED_RANGE',outcome_range=range_binding)
    if 'full_vector_exchangeability' not in seen:
        point,attempts,failed=_point(s,report['review_record'])
        output['candidate_findings']=attempts
        if point is not None:
            display=_point_display(point)
            return dict(output,state='POINT',independent_replay=True,comparison_certificate=point,
                comparison_formula=display['formula'],formula_latex=display['formula_latex'],parameters=display['parameters'],
                methods=sorted({r['method'] for r in point['components']}),
                diagnostics=['已按本组保留条件重新执行原生识别和证书核验。'+
                    ('完整安排方法不依赖均值相等条件，因此本次允许偏差后仍可点识别。' if tolerance is not None and F(tolerance)>0 else '没有直接复用原结论。')])
        missing=s['information']['value']['operator']=='NODE_SIGNATURE_MEANS'
        return dict(output,state='NEEDS_INPUT' if missing else 'UNSUPPORTED',methods=[],
            diagnostics=[('现有资料只有状态汇总均值；撤去均值充分性后，完整安排方法缺少对应总体信息。' if missing else
                '目标完整安排缺少正支持，或现有完整安排方法不适用。'),
                '已有网络均值求界方法也需要这条条件，不能在撤去后直接替代。',
                '这是现有方法的停止原因，不是已证明数学上不可识别。'],reason_codes=failed)
    bounded,reason=_outer(s,case,tolerance,range_binding)
    if bounded is None:return dict(output,state='UNSUPPORTED',methods=[],diagnostics=[reason,'未签发不可识别证明。'])
    if bounded.get('stopped'):return dict(output,state=bounded['state'],methods=[],diagnostics=[reason,'未签发不可识别证明。'])
    cert=bounded['certificate']
    return dict(output,state=bounded['state'],comparison_interval=bounded['interval'],
        comparison_formula=bounded['formula'],formula_latex=True,independent_replay=True,
        bound_scope=bounded['bound_scope'],sharp_for_original_model=False,
        comparison_certificate=cert,bounds=bounded,parameters=bounded['parameters'],
        methods=['network.observational.consistency_bounds'],
        diagnostics=['已按本组条件重新求界。'+
            ('原范围内、本人及同伴状态相同的任意两个均值，最多相差'+tolerance+'。' if tolerance is not None and F(tolerance)>0 else
             '仍保留原范围内同一状态的均值相等条件。' if bounded['retained_mean_sufficiency'] else '不再要求同一状态的均值相等。'),
            '这是所列条件下的保守范围，尚未证明是最窄范围。',
            '代入总体均值时，还需检查各项条件能否同时成立。'])


def replay(case,baseline,variant):
    """Rebuild the same withdrawal and independently recheck its native proofs."""
    try:
        changes=[dict(id=c['id'],**c['after']) for c in variant['changes']]
        rebuilt=compare(case,baseline,changes)
        return rebuilt==variant
    except (ValueError,KeyError,TypeError,IndexError):
        return False
