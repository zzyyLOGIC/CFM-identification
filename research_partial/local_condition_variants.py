"""Same-average observational contrasts; never substitute another estimand."""
from copy import deepcopy
from fractions import Fraction as F
from types import SimpleNamespace
from cfm_id_llm import observational_effect_source as reader
from cfm_id_llm.compact_study import digest
from cfm_id import joint_natural_entry as workflow,observational_effect_entry as entry
from cfm_id import observational_methods,native_outcome_execution
from cfm_id.native_evidence import payload
from .condition_withdrawal import withdraw
from .route_condition_variants import _bounds_formula
from .mean_restriction_edits import tolerance as mean_tolerance
from .arm_summary_mean_projection import OPERATORS as ARM_SUMMARY_OPERATORS

OPERATION='NETWORK_OBSERVATIONAL_EFFECTS'
CODES=('full_vector_conditional_exchangeability','potential_outcome_exposure_sufficiency',
       'exposure_level_conditional_exchangeability','local_covariate_exposure_mean_exchangeability')


def _baseline(case,report):
    e=report.get('joint_entry') or {}
    if (e.get('operation')!=OPERATION or e.get('state')!='POINT' or not e.get('completed')
            or not workflow.replay(case,report.get('draft'),report)):
        raise ValueError('原局部效应的来源、平均方式、条件或证书未通过重新核验。')
    return deepcopy(e['reading'])


def describe(case,report):
    s=_baseline(case,report);f=s['facts'];t=f['target'];opts=[]
    fields=reader.fields(case,s)
    from .adjusted_local_bounds import EXCHANGEABILITY
    method=report['joint_entry']['existing_plan']['methods'][0]['method']
    for code in CODES:
        c=f['assumptions'][code]
        if c['value'] is not True:continue
        continuous=f['study']['outcome_kind']=='CONTINUOUS'
        observed=method==observational_methods.OBSERVED_EFFECT
        finite=observed and f['information'][report['joint_entry']['existing_plan']['methods'][0]['source_index']]['operator'] in ({'FINITE_ASSIGNMENT_LAW'} | ARM_SUMMARY_OPERATORS)
        bounded=(EXCHANGEABILITY.get(method)==code or finite and code=='full_vector_conditional_exchangeability') and f['study']['outcome_kind'] in ('BINARY','CONTINUOUS')
        support={'WITHDRAW':_single_withdrawal_support(f,report,code)}
        if bounded:
            support['RELAX']={**support['WITHDRAW']}
            support['RELAX']['combination_note']='这里只说明这一项的偏差；同时改变其他条件时，后台会按整组重新检查。'
            if support['RELAX']['state']=='CHECK_ON_RUN':
                support['RELAX']['reason']='保留原人群和特征分层，改用你设定的均值差距。零偏差恢复原均值公式，不代表证明更强的独立性假设。'
        option=dict(id=code,kind='route_condition',label=entry.existing.SCIENCE_NAMES[code],adopted=True,can_relax=bounded,
            role='原分析明确采用的研究条件',scope=c.get('covered_nodes',f['study']['nodes']),
            scope_note=('可撤去这项条件，或改为限定均值差距；原来的两端、人群、特征分层及资料保持不变。' if bounded else
                        '只撤去这项采用决定；原来的两端、评价人群、平均方式及资料保持不变。'),
            sources=deepcopy(fields['facts.assumptions.'+code]['evidence']),source_status='SOURCE_BOUND',
            action_support=support)
        if bounded:option.update(
            tolerance_unit=('按原结果单位填写，最大为结果上限减下限' if continuous else
                '结果为0或1，填写0到1；0.05表示平均发生比例最多相差5个百分点'),
            tolerance_scope='相同背景与特征下，实际处于所选状态者和未处于该状态者，假如都处于该状态，平均结果最多相差此值。原每个对象、状态和分层都使用这一上限；不假定偏差方向或实际大小相同。',
            replacement_kind='LOCAL_SELECTION_MEAN_DEVIATION')
        if bounded and observed:
            option.update(replacement_kind='FULL_ASSIGNMENT_SELECTION_MEAN_DEVIATION',
                tolerance_scope='对原目标涉及的每个对象和完整安排，实际采用该安排与未采用该安排的情形下，若都实行该安排，潜在平均结果最多相差此值。保留原实际分配律的平均权重，不假定同伴汇总状态能决定结果。')
            if support['RELAX']['state']=='CHECK_ON_RUN':
                support['RELAX']['reason']='保留原完整安排及其平均权重，限定采用与未采用该安排时的潜在均值差距；零偏差恢复原均值公式。'
        if bounded and continuous:
            from cfm_id_llm.joint_reading import sources, source_descriptions
            labels=source_descriptions(case)
            option['outcome_range_required']=True
            option['outcome_definition']=f['study']['outcome']
            option['range_sources']=[dict(source_id=k,quote=v,label=labels.get(k) or '原业务问题')
                for k,v in sources(case).items() if k=='question' or k in labels]
        opts.append(option)
    cert=report['joint_entry']['native_result']['certificate']
    return dict(problem=s,frozen_sha256=digest(s),options=opts,fixed_information=[],state='POINT',interval=None,
        formula=cert['identified_functional'],formula_latex=False,formula_view=deepcopy(cert),parameters=[],
        target=dict(description=cert['identified_functional'],definition=deepcopy(t),
            population=deepcopy(t['population']),weights=[str(F(1,len(t['population'])))]*len(t['population']),
            outcome=f['study']['outcome'],context=f['study']['context']+'；'+f['conditioning']['definition'],
            information=deepcopy(f['information']),scale='outcome_unit'))


def _inquiry(report):
    p=report['joint_entry']['existing_plan'];row=p['methods'][0];r=report['review_record']
    evidence=SimpleNamespace(evidence='Original explicitly confirmed source-reviewed baseline; no new scientific approval',
        binding_sha256=r['binding'],reviewer='original research reviewer',authority=r['authority'])
    return entry.existing._native_inputs(p,row,dict(science_review=evidence)),row['method']


def _outer_requirements(f,source_index,*,outcome_range=None):
    from .bounded_outcome_condition import missing_basic_conditions
    st=f['study'];info=f['information'][source_index]
    if st['outcome_kind'] not in ('BINARY','CONTINUOUS'):return 'UNSUPPORTED','当前转换只接受二元结果或有明确取值范围的连续结果。'
    if missing_basic_conditions(f,entry.existing.BASIC):
        return 'UNSUPPORTED','一致性、处理前固定网络或有限均值条件未保留。'
    if info['operator'] not in ({'FINITE_ASSIGNMENT_LAW'} | ARM_SUMMARY_OPERATORS):return 'UNSUPPORTED','当前同目标转换支持完整安排表，以及原合同中的因子化或有限混合联合律和状态均值；不能把其他资料直接视为这些信息。'
    if any(c['value'] is True for k,c in f['assumptions'].items() if k not in entry.existing.BASIC):
        return 'UNSUPPORTED','还保留了当前求界转换不能表达的条件，不能忽略它们；只会撤去你明确选中的项。'
    if f['additional_restrictions'] or f['unresolved']:return 'UNSUPPORTED','原资料仍有未表达的限制或缺项。'
    if st['outcome_kind']=='CONTINUOUS' and outcome_range is None:
        return 'NEEDS_INPUT','请依据原文确认结果定义的上下限和单位；样本极值不能代替潜在结果范围。'
    return None,None


def _single_withdrawal_support(f,report,code):
    """Describe only this withdrawal, using execution's own input boundaries."""
    row=report['joint_entry']['existing_plan']['methods'][0];method=row['method']
    state=None;reason='原方法不依赖这项额外条件；提交后仍会重新计算并核验证书。'
    if code in entry.existing.SCIENCE[method]:
        changed=deepcopy(f);changed['assumptions'][code]['value']=False
        if method==observational_methods.OBSERVED_EFFECT:
            state,reason=_outer_requirements(changed,row['source_index'])
        else:
            from .adjusted_local_bounds import requirements
            state,reason=requirements(changed,method,row['source_index'])
        reason=reason or '可按原人群和原平均方式尝试求界；是否得到结论，以计算和证书核验为准。'
    return dict(state=state or 'CHECK_ON_RUN',reason=reason,scope='SINGLE_CHANGE',
        combination_note='这里只说明单独撤去这一项；若同时改变其他条件，后台会按整组重新检查。')


def _outer(case,f,inquiry,source_index,*,mean_tolerance=None,outcome_range=None,native_certificate=None,target_receipt=None,audited_range=False):
    """Express the original observed-law average as nodewise finite mixtures.

    Reuse the existing consistency projection for each node; combine its
    coordinates before solving, keeping repeated signed terms coalesced.
    The complete LP describes an OUTER relaxation, not an adopted causal model.
    """
    from .full_assignment_mean_projection import project
    from cfm_id_llm.joint_reading import sources
    from cfm_id import symbolic_mean_joint,finite_mean_joint
    from pfn_pipeline.identification_observational_r3 import _validated_exposure_signature
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import neighbor_set
    t=f['target'];st=f['study'];info=f['information'][source_index]
    range_binding=None
    if outcome_range is not None:
        from .bounded_outcome_condition import bind
        range_binding=bind(case,f,outcome_range)
    if audited_range:
        if outcome_range is not None:raise ValueError('DUPLICATE_OUTCOME_RANGE')
        from .bounded_outcome_condition import bind_reading
        range_binding=bind_reading(case,f)
    state,reason=_outer_requirements(f,source_index,outcome_range=range_binding)
    if state:return None,state,reason
    if info['operator'] in ARM_SUMMARY_OPERATORS:
        from .arm_summary_mean_projection import project as project_summary
        return project_summary(case,f,inquiry,native_certificate,source_index,
            range_binding=range_binding,mean_tolerance=mean_tolerance,target_receipt=target_receipt)
    nodes=st['nodes'];positions={n:i for i,n in enumerate(nodes)}
    exposure=_validated_exposure_signature(inquiry.study,inquiry.signature,set(t['population']))
    law=[(tuple(row['assignment'][n] for n in nodes),F(row['probability'])) for row in info['assignment_masses']]
    catalog=sources(case);ev=[dict(source_id=k,quote=v) for k,v in catalog.items()];claim=lambda v:dict(value=v,evidence=ev)
    pieces=[];receipts=[]
    for node in t['population']:
        refs=exposure.reference_nodes(inquiry.study.network(),node)
        if refs is None:refs=neighbor_set(inquiry.study.network(),node)
        sides=[];support=[]
        for arm in (t['first'],t['second']):
            selected=[(z,p) for z,p in law if z[positions[node]]==arm['own'] and
                exposure.classify(sum(z[positions[n]] for n in refs),len(refs))==arm['exposure']]
            mass=sum((p for _,p in selected),F(0))
            if mass<=0:raise ValueError('ORIGINAL_LOCAL_EVENT_HAS_NO_SUPPORT')
            support.append(str(mass))
            sides.append([dict(assignment=dict(zip(nodes,z)),probability=str(p/mass)) for z,p in selected])
        bridge=dict(study=claim(dict(fixed_background=f['conditioning']['definition'],period=st['context'])),
            network=claim(dict(nodes=nodes)),
            target=claim(dict(description='原局部效应的同一实际分配律平均',components=sides[0],reference_components=sides[1],
                weights={n:str(F(1,len(t['population']))) if n==node else '0' for n in nodes})),
            information=claim(dict(assignment_masses=info['assignment_masses'],outcome_nodes=info['outcome_nodes'])))
        p,projection=project(bridge,catalog,range_binding=range_binding,mean_tolerance=mean_tolerance);pieces.append(p)
        receipts.append(dict(node=node,event_probability=support,conditional_policy=sides,consistency_projection=projection))
    p=deepcopy(pieces[0]);p.update(target={},target_offset={'constant':'0','coefficients':{}},parameters=[],coordinates=[],constraints=[])
    for part in pieces:
        if part['version']!='symbolic-mean-joint-1':raise ValueError('LOCAL_OUTER_CONSTANT_PROJECTION_NOT_CONNECTED')
        pm={v['id']:'m_'+str(len(p['parameters'])+j+1) for j,v in enumerate(part['parameters'])}
        cm={v['id']:'u_'+str(len(p['coordinates'])+j+1) for j,v in enumerate(part['coordinates'])}
        for v in part['parameters']:p['parameters'].append({**v,'id':pm[v['id']]})
        for v in part['coordinates']:
            c=deepcopy(v);c['id']=cm[v['id']]
            for key in ('lower','upper','known'):
                if c[key]:c[key]['coefficients']={pm[k]:value for k,value in c[key]['coefficients'].items()}
            p['coordinates'].append(c)
        for constraint in part['constraints']:
            c=deepcopy(constraint);c['id']='combined_'+str(len(p['constraints'])+1)
            c['coefficients']={cm[k]:v for k,v in c['coefficients'].items()}
            c['rhs']['coefficients']={pm[k]:v for k,v in c['rhs']['coefficients'].items()}
            p['constraints'].append(c)
        p['sources'].update(part['sources'])
        p['target'].update({cm[k]:v for k,v in part['target'].items()})
        p['target_offset']['constant']=str(F(p['target_offset']['constant'])+F(part['target_offset']['constant']))
        p['target_offset']['coefficients'].update({pm[k]:v for k,v in part['target_offset']['coefficients'].items()})
    p['target_description']='原局部效应、同一评价人群及实际分配律平均'
    from . import separable_mean_bounds as composition
    cert=composition.solve(p)
    if not composition.replay(cert,p):raise ValueError('LOCAL_OUTER_REPLAY_FAILED')
    return dict(problem=p,certificate=cert,projection=receipts),None,None


def _changes(b,changes,case):
    opts={o['id']:o for o in b['options']}
    if not isinstance(changes,list) or not 1<=len(changes)<=len(opts):
        raise ValueError('请选择原分析已采用的条件。')
    seen=set();plain=[];relaxed=[];declared_range=None;range_id=None
    for c in changes:
        if not isinstance(c,dict) or not isinstance(c.get('id'),str) or c['id'] not in opts or c['id'] in seen:
            raise ValueError('条件标识未知或重复。')
        seen.add(c['id'])
        if 'outcome_range' in c:
            if not opts[c['id']].get('outcome_range_required') or declared_range is not None:
                raise ValueError('这项条件不接受新的取值范围，或本组重复填写了范围。')
            from .bounded_outcome_condition import declaration
            declared_range=declaration(case,b['problem']['facts'],c['outcome_range'])
            range_id=c['id']
            c={k:v for k,v in c.items() if k!='outcome_range'}
        if 'tolerance' not in c:plain.append(c);continue
        if set(c)!={'id','adopted','tolerance'} or c['adopted'] is not True or not opts[c['id']].get('can_relax'):
            raise ValueError('本路线不能放宽这条条件，或请求改变了额外字段。')
        maximum='1'
        if opts[c['id']].get('outcome_range_required'):
            if declared_range is None:
                raise ValueError('请先依据原文确认结果定义的上下限和单位；不能使用样本极值。')
            maximum=str(F(declared_range['upper'])-F(declared_range['lower']))
        relaxed.append((c['id'],mean_tolerance(c['tolerance'],maximum=maximum)))
    overlay=dict(conditions=[dict(code=o['id'],status='ADOPTED') for o in b['options']])
    _,records,_=withdraw(overlay,b['options'],plain) if plain else (overlay,[],set())
    delta=None
    for name,delta in relaxed:
        o=opts[name]
        records.append(dict(id=name,label=o['label'],kind=o['kind'],scope=o['scope'],sources=deepcopy(o['sources']),
            source_status=o['source_status'],before=dict(adopted=True),after=dict(adopted=True,tolerance=delta),
            replacement=o['replacement_kind'],tolerance_unit=o['tolerance_unit'],tolerance_scope=o['tolerance_scope']))
    # Even at zero, mean equality replaces rather than certifies distributional
    # exchangeability. The unchanged solver, not the old point proof, handles it.
    s=deepcopy(b['problem']);f=s['facts']
    for k in seen:f['assumptions'][k]['value']=False
    restored=deepcopy(s)
    for k in seen:restored['facts']['assumptions'][k]['value']=True
    if restored!=b['problem']:raise ValueError('LOCAL_WITHDRAWAL_CHANGED_OTHER_FIELDS')
    records.sort(key=lambda r:next(i for i,c in enumerate(changes) if c['id']==r['id']))
    if declared_range is not None:
        next(r for r in records if r['id']==range_id)['after']['outcome_range']=declared_range
    return s,records,seen,delta,declared_range


def compare(case,report,changes):
    b=describe(case,report);s,records,seen,delta,declared_range=_changes(b,changes,case);f=s['facts']
    out=dict(version='local-condition-variant/1',target=b['target'],baseline_state='POINT',baseline_interval=None,
        baseline_formula=b['formula'],baseline_formula_view=b['formula_view'],baseline_parameters=[],
        comparison_interval=None,comparison_formula=None,comparison_formula_view=None,parameters=[],
        changes=records,relation='WEAKENED',unchanged_target_and_information=True,
        baseline_problem_sha256=digest(b['problem']),comparison_problem_sha256=digest(s),original_source_sha256=digest(case),
        comparison_reading=s,reading_overlay_only=True,baseline_certificate=deepcopy(report['joint_entry']['native_result']['certificate']),
        comparison_certificate=None,independent_replay=False,scientific_approval=False,estimation_handoff_allowed=False,
        declaration_scope='USER_SELECTED_HYPOTHETICAL_WITHDRAWAL' if delta is None else 'USER_SELECTED_HYPOTHETICAL_REPLACEMENT')
    if declared_range is not None:
        from .bounded_outcome_condition import bind
        out.update(relation='CONDITIONAL_ON_CONFIRMED_RANGE',
            outcome_range=bind(case,f,declared_range),
            range_note='取值范围由你依据原文确认；本次对照以这个范围适用于原评价对象的所有相关安排为前提。')
    method=report['joint_entry']['existing_plan']['methods'][0]['method'];required=set(entry.existing.SCIENCE[method])
    inquiry,_=_inquiry(report)
    if not seen.intersection(required):
        binding=observational_methods.resolve(method,observational_methods.DIFFERENCE)
        fingerprint=lambda q:digest(payload(q))
        answer,before=native_outcome_execution.identify(binding,inquiry,fingerprint=fingerprint)
        if answer.status!='POINT':return dict(out,state='UNSUPPORTED',diagnostics=['同一平均方式下的原方法未能重新完成识别。'])
        native_outcome_execution.replay_outcome(binding,answer,inquiry=inquiry,input_digest=before,fingerprint=fingerprint)
        from cfm_id.observational_contrast_orientation import certificate as bind_certificate
        cert=bind_certificate(method,b['formula_view']['target'],inquiry,answer)
        return dict(out,state='POINT',comparison_formula=cert['identified_functional'],formula_latex=False,
            comparison_formula_view=cert,comparison_certificate=cert,independent_replay=True,methods=[method],
            diagnostics=['原公式不依赖本次撤去的额外条件。已按原平均方式重新执行和核验证书，没有切换问题或平均方式。'])
    if method in (observational_methods.OBSERVED_EFFECT,observational_methods.STRATIFIED_EFFECT,observational_methods.NODEWISE_EFFECT):
        try:
            source_index=report['joint_entry']['existing_plan']['methods'][0]['source_index']
            if method==observational_methods.OBSERVED_EFFECT:
                bound,state,reason=_outer(case,f,inquiry,source_index,mean_tolerance=delta,outcome_range=declared_range,native_certificate=b['formula_view'])
            else:
                from .adjusted_local_bounds import project
                bound,state,reason=project(case,f,method,b['formula_view'],source_index,
                    mean_tolerance=delta,outcome_range=declared_range)
        except ValueError as e:
            if getattr(e,'state',None)=='RESOURCE_LIMIT' or str(e)=='BOUNDS_SYMBOLIC_PROJECTION_LIMIT':
                bound,state,reason=None,'RESOURCE_LIMIT','本次转换超出已有求界器的计算规模。'
            else:bound,state,reason=None,'UNSUPPORTED','现有求界转换未完成：'+str(e)
        if bound:
            p=bound['problem'];c=bound['certificate']
            from .separable_mean_bounds import formula
            observed=method==observational_methods.OBSERVED_EFFECT
            result=dict(out,state='POINT' if delta=='0' else 'PARTIAL',comparison_formula=formula(c,p),formula_latex=True,
                comparison_certificate=bound,independent_replay=True,
                methods=['network.observational.consistency_bounds' if observed else 'network.observational.adjusted_consistency_bounds'],
                parameters=[dict(id=v['id'],symbol='m_'+str(i+1),description=v['description']) for i,v in enumerate(p['parameters'])],
                bound_scope='OUTER_BOUND_FOR_RETAINED_CAUSAL_MODEL',sharp_for_original_model=False,
                diagnostics=['保留原实际分配律的平均方式，把两端写成同一人群的有限政策混合，复用已有一致性分解与求界器。' if observed else
                    '保留同一状态对应同一潜在结果的前提，只撤去分层后的可比性。原人群、两端和分层占比不变，复用一致性分解与已有求界器。',
                    '这是保守外界，不声称已得到原因果模型的最窄范围；没有增加完整因果模型声明或数值数据。'])
            if delta is not None:
                result.update(mean_tolerance=delta,methods=['network.observational.assignment_selection_mean_bounds' if observed else 'network.observational.adjusted_selection_mean_bounds'])
                result['diagnostics']=[
                    ('保留原人群、比较两端和实际分配律平均；限定各完整安排的潜在均值差距最多' if observed else '保留原人群、特征分层、比较两端和暴露定义；把精确可比性替换为潜在均值差距最多')+delta+'，再用已有求界器核验。',
                    '零偏差恢复原均值公式，但不证明更强的独立性假设；偏差为1时不再增加二元范围以外的限制。',
                    '这是原目标的条件性均值外界，不是置信区间，也不声称完整网络模型的锐性。']
            if declared_range is not None:
                unit=declared_range['unit'];width=str(F(declared_range['upper'])-F(declared_range['lower']))
                result['parameters']=[dict(id=v['id'],symbol='m_'+str(i+1),description=v['description'],
                    lower=v['lower'],upper=v['upper'],unit=unit) for i,v in enumerate(p['parameters'])]
                result['diagnostics']=[
                    '沿用原人群、比较两端、平均方式和总体信息；结果范围为['+declared_range['lower']+'，'+declared_range['upper']+'] '+unit+'。'+out['range_note'],
                    ('均值差距上限为 '+delta+' '+unit+'；0 恢复原均值公式，'+width+' '+unit+' 时等同撤去可比性，仅保留已确认范围。' if delta is not None else
                     '撤去所选可比性，保留已确认的结果范围及其余条件。'),
                    '这是原单位下的保守外界，不是置信区间；没有把样本均值当作总体值，也没有批准新的实际研究条件。']
            return result
        return dict(out,state=state,diagnostics=[reason,'没有替换成另一种平均方式，也没有签发不可识别证明。'])
    return dict(out,state='UNSUPPORTED',reason_codes=['LOCAL_AVERAGING_WITHDRAWAL_NOT_CONNECTED'],
        diagnostics=['已保留原共同分层或局部特征的平均目标。当前库没有接入撤去这项必要条件后的同目标方法。',
            '暴露充分性撤去后，不能默认每个汇总状态仍对应唯一潜在结果；也不能换成按实际安排平均来代答。'])


def replay(case,baseline,variant):
    try:return digest(compare(case,baseline,[dict(id=c['id'],**c['after']) for c in variant['changes']]))==digest(variant)
    except (ValueError,KeyError,TypeError,IndexError):return False
