"""Withdraw audited mean assumptions; preserve the baseline and source facts."""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id import joint_natural_entry as workflow
from cfm_id_llm.compact_study import digest
from . import adjusted_local_bounds as adjusted, separable_mean_bounds as bounds
from .adjusted_mean_relations import bind
from .direct_observed_bounds import route
from .mean_restriction_edits import compile_deviation,replay_compilation,tolerance
from . import shared_probability_bounds as joint_probability


def _deviation_limit(rows,facts):
    domain=facts.get('outcome_definition_range') or dict(lower='0',upper='1')
    lo,hi=F(domain['lower']),F(domain['upper']);needed=[]
    for row in rows:
        lower=sum((min(F(v)*lo,F(v)*hi) for v in row['coefficients'].values()),F(0))
        upper=sum((max(F(v)*lo,F(v)*hi) for v in row['coefficients'].values()),F(0))
        rhs=row['rhs']
        if not isinstance(rhs,dict) or rhs['coefficients']:
            raise ValueError('MEAN_RELATION_NUMERIC_ORIGINAL_THRESHOLD_REQUIRED')
        b=F(rhs['constant'])
        needed.append(max(F(0),upper-b) if row['relation']=='LE' else
            max(F(0),b-lower) if row['relation']=='GE' else max(abs(lower-b),abs(upper-b)))
    return str(max(needed,default=F(0)))


def view(projected):
    p=projected['problem'];c=projected['certificate']
    if projected.get('identified_mean_constraints') or (projected.get('projection') or {}).get('identified_mean_identity'):
        from .adopted_mean_entry import view as adopted_view
        v=adopted_view(projected)
        return dict(state=v['state'],interval=None,formula=v['formula'],formula_latex=True,parameter_conditions=v['parameter_conditions'],
            parameters=[dict(id=x['id'],symbol='m_'+str(i+1),description=x['description'],lower=x['lower'],upper=x['upper']) for i,x in enumerate(p.get('parameters',[]))])
    incompatible=any(x['certificate'].get('status')=='INCOMPATIBLE' for x in c['parts'])
    endpoints=None if incompatible else joint_probability.formula(projected,separate=True)
    state='INCOMPATIBLE' if incompatible else 'POINT' if endpoints[0]==endpoints[1] else 'PARTIAL'
    return dict(state=state,interval=None,formula=None if incompatible else joint_probability.formula(projected),formula_latex=True,
        parameters=[dict(id=x['id'],symbol='m_'+str(i+1),description=x['description'],lower=x['lower'],upper=x['upper']) for i,x in enumerate(p.get('parameters',[]))])


def describe(case,report):
    e=report.get('joint_entry') or {};cert=(report.get('proof') or {}).get('certificate') or {}
    if (e.get('operation')!='NETWORK_OBSERVATIONAL_EFFECTS' or not e.get('completed') or
        cert.get('kind') not in ('ADJUSTED_LOCAL_OUTER_BOUNDS','ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS') or not workflow.replay(case,report.get('draft'),report)):
        raise ValueError('原分析的目标、条件和证书未通过重新核验。')
    f=e['reading']['facts'];items=bind(case,f,unit=(f.get('outcome_definition_range') or {}).get('unit'))
    options=[];fixed=[]
    original_rows={x['declaration']['id']:x['rows'] for x in cert['projection'].get('mean_relations',{}).get('relations',[])}
    for item in items:
        r=item['declaration'];option=dict(id=r['id'],kind='route_condition',label=r['description'],adopted=True,
            can_relax=True,role='原分析采用的均值假设',scope=deepcopy(r['scope']['nodes']),scope_definition=deepcopy(r['scope']),sources=deepcopy(item['evidence']),source_status='SOURCE_BOUND',
            scope_note=({'EQUAL_MEAN':'所列对象等权平均；','EACH':'所列对象分别满足；'}[r['scope']['node_aggregation']]+
                {'POPULATION_MEAN':'按原总体分层占比平均后满足。','EACH':'每个原分层分别满足。','SPECIFIC':'只在原文指定的分层满足。'}[r['scope']['stratum_aggregation']]+
                '只改变本条关系，其他条件和资料保持不变。'))
        maximum=_deviation_limit(original_rows[r['id']],f)
        unit='比例单位，0.01表示1个百分点' if f['study']['outcome_kind']=='BINARY' else '原式单位：'+r['unit']
        explanation={'EQ':'原等式两边允许相差不超过所填数值。',
            'LE':'原上限增加所填数值。','GE':'原下限降低所填数值。',
            'ABS_LE':'原绝对差上限增加所填数值。'}[r['relation']]
        option.update(can_relax=F(maximum)>0,tolerance_max=maximum,
            tolerance_unit=unit,tolerance_scope=explanation+'原系数、对象与分层范围不变；填0保留原关系。'+
                '达到'+maximum+'时，这条关系在原结果范围内不再增加限制。',replacement_kind='ORIGINAL_MEAN_RELATION_DEVIATION')
        if r['role']=='RESEARCH_ASSUMPTION':options.append(option)
        else:fixed.append(dict(id=r['id'],label=r['description'],description='已知总体资料，不能作为假设撤去',sources=deepcopy(item['evidence'])))
    if cert['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS':
        from cfm_id_llm import observational_effect_source as reader
        from cfm_id.network_extended_dispatch import SCIENCE_NAMES
        code=cert['retained_conditions'][0];declaration=f['assumptions'][code]
        domain=f.get('outcome_definition_range') or dict(lower='0',upper='1')
        maximum=str(F(domain['upper'])-F(domain['lower']))
        options.append(dict(id='assumption/'+code,kind='route_condition',label=SCIENCE_NAMES[code],adopted=True,
            can_relax=True,tolerance_max=maximum,
            tolerance_unit=('比例单位，0.01表示1个百分点' if f['study']['outcome_kind']=='BINARY' else '结果单位：'+domain['unit']),
            tolerance_scope='在原对象、原状态和原分层内，处于与不处于该状态的对象，在该状态下的潜在均值允许相差这么多。填0恢复原均值公式；达到'+maximum+'时等同撤去这项可比性。额外均值限制仍保留。',
            replacement_kind='LOCAL_SELECTION_MEAN_DEVIATION',role='原分析明确采用的可比性',scope=deepcopy(f['target']['population']),
            scope_definition=deepcopy(declaration),sources=reader.fields(case,e['reading'])['facts.assumptions.'+code]['evidence'],
            source_status='SOURCE_BOUND',scope_note='只撤去这项可比性；额外均值关系、原对象、分层占比和总体资料仍保留。'))
    elif cert['projection'].get('partial_probability_cells'):
        cells=cert['projection']['partial_probability_cells']
        env=cert['projection'].get('shared_probability_bounds') or {}
        if (env.get('support',{}).get('status')=='READY' and
                all(c['observed_mean_available'] and F(c['probability_upper'])>0 for c in cells)):
            from cfm_id_llm import observational_effect_source as reader
            code=route(f)['condition'];domain=f.get('outcome_definition_range') or dict(lower='0',upper='1')
            maximum=str(F(domain['upper'])-F(domain['lower']))
            options.append(dict(id='assumption/'+code,kind='route_condition',label='状态内外的潜在均值差距',adopted=False,
                can_relax=True,hypothetical_addition=True,tolerance_action_label='在对照中限定均值差距',tolerance_max=maximum,
                tolerance_unit='比例单位，0.01表示1个百分点' if f['study']['outcome_kind']=='BINARY' else '结果单位：'+domain['unit'],
                tolerance_scope='原对象、状态和分层不变。处于与不处于该状态的对象，在该状态下的潜在均值相差不超过所填数值；未知概率仍未知，多个状态共用同一概率。填0要求均值相等；填'+maximum+'不再增加限制。',
                replacement_kind='LOCAL_SELECTION_MEAN_DEVIATION',role='只在本次对照中增加的均值限制',scope=deepcopy(f['target']['population']),
                scope_definition=deepcopy(f['assumptions'][code]),sources=reader.fields(case,e['reading'])['facts.assumptions.'+code]['evidence'],
                source_status='SOURCE_BOUND',scope_note='原研究未采用可比性。这里可以另算一个有界均值差距的假设情境，不会修改原采用决定，也不表示原材料已给出该界限。'))
    result=view(dict(problem=cert['problem'],certificate=cert['bounds_certificate'],projection=cert['projection']))
    return dict(result,problem=deepcopy(e['reading']),frozen_sha256=digest(e['reading']),options=options,fixed_information=fixed,
        target=dict(description='原两端的潜在平均结果之差',definition=deepcopy(f['target']),population=deepcopy(f['target']['population']),
            weights=[dict(zip(cert['target']['node_order'],cert['target']['unit_weights']))[n] for n in f['target']['population']],
            outcome=f['study']['outcome'],context=f['study']['context'],information=deepcopy(f['information']),scale='outcome_unit'))


def compare(case,report,changes):
    b=describe(case,report);allowed={o['id']:o for o in b['options']};seen=set();records=[]
    if not isinstance(changes,list) or not changes:raise ValueError('请选择原分析采用的均值假设。')
    if (any(isinstance(c,dict) and 'tolerance' in c for c in changes) or
            any(isinstance(c,dict) and allowed.get(c.get('id'),{}).get('hypothetical_addition') for c in changes)):
        return _relaxed(case,report,b,changes)
    for change in changes:
        if (not isinstance(change,dict) or set(change)!={'id','adopted'} or change['adopted'] is not False or
            change['id'] not in allowed or change['id'] in seen):
            raise ValueError('只可撤去列出的研究假设，不能改写已知资料、范围或其他字段。')
        seen.add(change['id']);o=allowed[change['id']]
        records.append(dict(id=o['id'],label=o['label'],scope=deepcopy(o['scope_definition']),sources=deepcopy(o['sources']),
            before=dict(adopted=True),after=dict(adopted=False)))
    f=deepcopy(b['problem']['facts'])
    assumption=next((k.split('/',1)[1] for k in seen if k.startswith('assumption/')),None)
    if assumption:f['assumptions'][assumption]['value']=False
    for r in f['mean_relations']:
        if r['id'] in seen:r['adoption']='NOT_ADOPTED'
    restored=deepcopy(f)
    if assumption:restored['assumptions'][assumption]['value']=True
    for r in restored['mean_relations']:
        if r['id'] in seen:r['adoption']='ADOPTED'
    if restored!=b['problem']['facts']:raise ValueError('MEAN_WITHDRAWAL_CHANGED_OTHER_FIELDS')
    e=report['joint_entry'];selected=route(f);certificate=report['proof']['certificate']
    if certificate['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS':
        from .adopted_mean_entry import project
        p=e['existing_plan']['adopted_mean_extension']
        if assumption:
            projected,state,reason=adjusted.project(case,f,p['method'],certificate['native_point_subproblem'],p['source_index'],
                audited_range=p['range_binding'] is not None)
        else:
            projected=project(case,f,p['method'],certificate['native_point_subproblem'],p['source_index']);state=reason=None
    else:
        p=e['existing_plan']['bounds_extension']
        projected,state,reason=adjusted.project(case,f,selected['method'],None,p['source_index'],
            target_receipt=p['target_support'],audited_range=p['outcome_range'] is not None)
    out=dict(version='adjusted-mean-condition-variant/1',target=b['target'],baseline_state=b['state'],baseline_interval=None,
        baseline_formula=b['formula'],baseline_parameters=b['parameters'],comparison_interval=None,comparison_formula=None,
        parameters=[],changes=records,relation='WEAKENED',unchanged_target_and_information=True,
        baseline_problem_sha256=digest(b['problem']['facts']),comparison_problem_sha256=digest(f),original_source_sha256=digest(case),
        comparison_reading=f,reading_overlay_only=True,comparison_certificate=None,independent_replay=False,
        scientific_approval=False,estimation_handoff_allowed=False,declaration_scope='USER_SELECTED_HYPOTHETICAL_WITHDRAWAL')
    adopted=certificate['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'
    if adopted:out['baseline_parameter_conditions']=b.get('parameter_conditions',[])
    if state:return dict(out,state=state,diagnostics=[reason])
    v=view(projected)
    return dict(out,state=v['state'],comparison_formula=v['formula'],formula_latex=True,parameters=v['parameters'],
        **(dict(parameter_conditions=v.get('parameter_conditions',[])) if adopted else {}),
        comparison_certificate=projected,independent_replay=joint_probability.replay(projected),
        sharp_for_original_model=False,diagnostics=(['只撤去所选假设；原分析、对象、分层占比和总体资料均保留。',
            ('可比性仍保留，识别公式不变；总体均值还须满足下列剩余限制。' if v['state']=='POINT' and not assumption else
             '代入总体均值时还需核对资料与剩余条件是否相容。若给出区间，它是条件性外界，不是置信区间。')] if adopted else
            ['只撤去所选均值假设；原分析、对象、分层占比和总体资料均保留。',
             '区间是条件性外界；代入总体均值时还需核对资料与剩余条件是否相容。这不是置信区间。']))


def _relaxed(case,report,b,changes):
    """Overlay exact RHS slack on source-replayed rows; never edit source text."""
    allowed={o['id']:o for o in b['options']};selected={};records=[]
    for change in changes:
        if not isinstance(change,dict) or change.get('id') not in allowed or change['id'] in selected:
            raise ValueError('请选择原分析中的研究假设，每项只修改一次。')
        o=allowed[change['id']]
        if set(change)=={'id','adopted'} and change['adopted'] is False:
            value=None;after=dict(adopted=False)
        elif (set(change)=={'id','adopted','tolerance'} and change['adopted'] is True and o['can_relax']):
            value=tolerance(change['tolerance'],maximum=o['tolerance_max']);after=dict(adopted=True,tolerance=value)
        else:raise ValueError('只能撤去所选关系或填写允许偏差，不能改系数、方向、范围或已知资料。')
        selected[change['id']]=value
        records.append(dict(id=o['id'],label=o['label'],scope=deepcopy(o['scope_definition']),sources=deepcopy(o['sources']),
            before=dict(adopted=o['adopted']),after=after,tolerance_unit=o['tolerance_unit'],tolerance_scope=o['tolerance_scope']))
    baseline=report['proof']['certificate'];projection=baseline['projection'].get('mean_relations',dict(relations=[]))
    assumption=next((key for key in selected if key.startswith('assumption/')),None)
    seed=None;facts=b['problem']['facts']
    if assumption:
        overlay=deepcopy(facts);overlay['assumptions'][assumption.split('/',1)[1]]['value']=False
        if baseline['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS':
            plan=report['joint_entry']['existing_plan']['adopted_mean_extension']
            seed,state,reason=adjusted.project(case,overlay,plan['method'],baseline['native_point_subproblem'],plan['source_index'],
                audited_range=plan['range_binding'] is not None,mean_tolerance=selected[assumption])
        else:
            plan=report['joint_entry']['existing_plan']['bounds_extension']
            seed,state,reason=adjusted.project(case,overlay,route(facts)['method'],None,plan['source_index'],
                target_receipt=plan['target_support'],audited_range=plan['outcome_range'] is not None,mean_tolerance=selected[assumption])
        if state:raise ValueError(reason)
        projection=seed['projection'].get('mean_relations',dict(relations=[]))
    # A conflicting baseline may use a wider, numeric box as its witness.
    # A comparison must return to the ORIGINAL data-dependent problem.
    problem=deepcopy(projection.get('data_problem',seed['problem'] if seed else baseline['problem']))
    selection_ids={key for cell in projection.get('selection_mean_deviation',{}).get('cells',[]) for key in cell['constraint_ids']}
    problem['constraints']=[row for row in problem['constraints'] if row['id'] in selection_ids]
    compilations=[]
    for item in projection['relations']:
        declaration=item['declaration'];key=declaration['id']
        if key in selected and selected[key] is None:continue
        delta=selected.get(key,'0');rows=item['rows'];compiled=compile_deviation(rows,delta)
        if not replay_compilation(rows,delta,compiled):raise ValueError('MEAN_DEVIATION_COMPILATION_FAILED')
        ids=list(dict.fromkeys(e['source_id'] for e in item['evidence']))
        if key in selected:
            sid='hypothesis/mean_relation_deviation/'+digest(dict(id=key,tolerance=delta))[:16]
            if sid in problem['sources']:raise ValueError('HYPOTHETICAL_SOURCE_ID_COLLISION')
            problem['sources'][sid]='User-selected hypothetical RHS deviation '+delta+' in the original relation units; original row, coefficients and scope retained. Not original evidence or scientific approval.'
            ids=[sid,*ids]
        problem['constraints'] += [dict(id=key+'_'+str(j+1),**row,adoption='ADOPTED',source_ids=ids) for j,row in enumerate(compiled['generated_rows'])]
        compilations.append(dict(id=key,source_role=declaration['role'],tolerance=delta,compilation=compiled))
    domain=facts.get('outcome_definition_range') or dict(lower='0',upper='1')
    box=deepcopy(problem);box['parameters']=[]
    box['constraints']=[row for row in box['constraints'] if row['id'] not in selection_ids]
    for c in box['coordinates']:
        c.update(lower=dict(constant=domain['lower'],coefficients={}),upper=dict(constant=domain['upper'],coefficients={}))
    data_problem=None
    if seed and problem==seed['problem']:
        cert=seed['certificate']
    elif seed and problem==projection.get('data_problem'):
        data_problem=problem;problem=seed['problem'];cert=seed['certificate']
    else:
        wider=bounds.solve(box)
        if not bounds.replay(wider,box):raise ValueError('MEAN_DEVIATION_FEASIBILITY_FAILED')
        if bounds.evaluate(wider,box,{})['status']=='INCOMPATIBLE':
            data_problem=problem;problem=box;cert=wider
        else:cert=bounds.solve(problem)
    if not bounds.replay(cert,problem):raise ValueError('MEAN_DEVIATION_REPLAY_FAILED')
    projected=dict(problem=problem,certificate=cert,
        original_projection_sha256=digest(baseline['projection']),compilations=compilations)
    if ((baseline['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS' and not assumption) or
            (assumption and selected[assumption]=='0')):
        projected['identified_mean_constraints']=True
    if seed:
        projected['comparability_projection']=seed['projection']
        projected['comparability_deviation']=dict(id=assumption,tolerance=selected[assumption],original_reading_sha256=digest(b['problem']))
    if data_problem is not None:projected['data_problem']=data_problem
    envelope=(seed or baseline).get('projection',{}).get('shared_probability_bounds')
    if envelope:
        projected['shared_probability_bounds']=joint_probability.refresh_constraints(data_problem or problem,envelope)
    if not joint_probability.replay(projected):raise ValueError('SHARED_PROBABILITY_COMPARISON_REPLAY_FAILED')
    v=view(projected)
    result=dict(version='adjusted-mean-condition-variant/2',target=b['target'],baseline_state=b['state'],baseline_interval=None,
        baseline_formula=b['formula'],baseline_parameters=b['parameters'],comparison_interval=None,
        state=v['state'],comparison_formula=v['formula'],formula_latex=True,parameters=v['parameters'],changes=records,
        **(dict(baseline_parameter_conditions=b.get('parameter_conditions',[]),parameter_conditions=v.get('parameter_conditions',[]))
            if baseline['kind']=='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS' or assumption else {}),
        relation='WEAKENED',unchanged_target_and_information=True,original_source_sha256=digest(case),
        baseline_problem_sha256=digest(facts),comparison_problem_sha256=digest(problem),
        original_reading_sha256=digest(b['problem']),condition_overlay_only=True,
        comparison_certificate=projected,independent_replay=True,scientific_approval=False,estimation_handoff_allowed=False,
        declaration_scope='USER_SELECTED_HYPOTHETICAL_MEAN_DEVIATION',sharp_for_original_model=False,
        diagnostics=['只放宽所选均值关系；原系数、对象、分层占比、已知资料与原分析均保持不变。',
            '允许偏差由你指定，不是数据估计值。公式以总体资料与所列条件相容为前提，界限不是置信区间。'])
    if assumption:
        result.update(version='adjusted-mean-condition-variant/3',
            declaration_scope='USER_SELECTED_HYPOTHETICAL_SELECTION_AND_MEAN_DEVIATION',
            diagnostics=['只改变所选可比性和均值假设；原对象、比较、分层占比、分配概率与已知资料均保留。',
                '可比性偏差约束各原状态内外的潜在均值差；额外均值偏差按原式单位单独处理，没有相加或替换。',
                '零偏差恢复原均值公式，不证明更强的独立性。界限以资料与条件相容为前提，不是置信区间。'])
        if baseline['kind']!='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS':
            result.update(version='adjusted-mean-condition-variant/4',
                relation='STRENGTHENED' if selected[assumption] is not None and len(changes)==1 else 'MIXED',
                diagnostics=['原分析未采用可比性；本版本只在对照中加入选定的均值差距限制，不修改研究决定。',
                    '未知概率没有填值；同一来源概率在不同状态间共用。额外均值条件仍保留，只按本组选择修改。',
                    '保留原对象、比较、分层及混合占比。结果是条件性外界，不是置信区间，不自动替换估计或Policy。'])
    return result


def replay(case,baseline,variant):
    try:return digest(compare(case,baseline,[dict(id=c['id'],**c['after']) for c in variant['changes']]))==digest(variant)
    except (ValueError,KeyError,TypeError,IndexError):return False
