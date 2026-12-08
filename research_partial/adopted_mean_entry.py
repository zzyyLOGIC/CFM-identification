"""Compose an existing POINT proof with every audited linear mean restriction.

The native POINT subproblem deliberately omits mean-relation rows, but it is
never the delivered result. The original reading, adoption decisions and all
relations stay in the full report. Its identified means are then constrained
and replayed by the existing finite/symbolic mean solvers.
"""
from copy import deepcopy
from fractions import Fraction as F
from types import SimpleNamespace
from cfm_id import observational_effect_entry as entry, joint_natural_entry as workflow
from cfm_id import network_extended_dispatch as existing, observational_methods as methods
from cfm_id import native_outcome_execution
from cfm_id.native_evidence import payload
from cfm_id_llm import observational_effect_source as reader
from cfm_id_llm.compact_study import digest
from cfm_id_llm.joint_reading import sources
from . import adjusted_local_bounds as adjusted, adjusted_mean_relations as relations
from . import separable_mean_bounds as bounds, shared_probability_bounds as shared
from .bounded_outcome_condition import bind_reading
from .direct_observed_bounds import route, METHOD
from . import mean_bound_expressions as expressions
from cfm_id.symbolic_mean_contract import vector

KIND='ADJUSTED_IDENTIFIED_MEAN_CONSTRAINTS'
VERSION='adopted-comparability-mean-constraints/1'


def view(projected):
    p=projected['problem'];cert=projected['certificate']
    if not shared.replay(projected):raise ValueError('ADOPTED_MEAN_DISPLAY_NOT_VERIFIED')
    if any(x['certificate'].get('status')=='INCOMPATIBLE' for x in cert['parts']):
        return dict(state='INCOMPATIBLE',formula=None,endpoint_formulas=None,parameter_conditions=[])
    names=[v['id'] for v in p.get('parameters',[])];co={x['id']:x for x in p['coordinates']}
    if any(c['lower']!=c['upper'] for c in co.values()):raise ValueError('IDENTIFIED_MEAN_EQUALITY_LOST')
    value=vector(p['target_offset'],names)
    for cid,k in p['target'].items():value=[a+F(k)*b for a,b in zip(value,vector(co[cid]['lower'],names))]
    result=expressions.render(expressions.affine(value));conditions=[]
    for row in p['constraints']:
        lhs=[F(0)]*(len(names)+1)
        for cid,k in row['coefficients'].items():lhs=[a+F(k)*b for a,b in zip(lhs,vector(co[cid]['lower'],names))]
        rhs=vector(row['rhs'],names)
        conditions.append(dict(id=row['id'],relation=row['relation'],source_ids=row['source_ids'],
            latex=expressions.render(expressions.affine(lhs))+{'LE':r'\le','GE':r'\ge','EQ':'='}[row['relation']]+expressions.render(expressions.affine(rhs))))
    return dict(state='POINT',formula=r'\tau='+result,endpoint_formulas=[result,result],parameter_conditions=conditions)


def point_subproblem(case,reading):
    wire=deepcopy(reading['wire']);wire.pop('mean_relations',None)
    subset=reader.inspect(case,wire)
    original=deepcopy(reading['facts']);original.pop('mean_relations',None)
    if subset['facts']!=original:raise ValueError('POINT_SUBPROBLEM_CHANGED_OTHER_FACTS')
    return entry.legacy_plan(case,subset)


def plan(case,report,original_plan):
    e=report['joint_entry'];s=e['reading'];f=s['facts'];selected=route(f)
    if (selected is None or selected['method']==METHOD
            or f['assumptions'][selected['condition']]['value'] is False
            or not any(r['adoption']!='NOT_ADOPTED' for r in f.get('mean_relations',[]))):return None
    sub=point_subproblem(case,s)
    e['existing_plan']=deepcopy(original_plan)
    e['existing_plan']['mean_constraints_subproblem']=sub
    if sub.get('reason_code')=='INVALID_EXTENDED_NETWORK_READING':
        raise ValueError('OBSERVATIONAL_READING_CONTRACT: '+sub.get('diagnostic','INVALID_EXTENDED_NETWORK_READING'))
    if sub['state']!='REVIEW_REQUIRED' or not sub.get('methods'):
        return workflow.stop(report,'UNSUPPORTED' if sub['state']=='ADAPTER_NOT_CONNECTED' else sub['state'],
            sub.get('reason_code'),'额外均值限制已保留；还需先核对原识别方法的条件和资料。',sub.get('clarification_questions',[]))
    range_binding=None
    if f['study']['outcome_kind']=='CONTINUOUS' or f.get('outcome_definition_range') is not None:
        try:range_binding=bind_reading(case,f)
        except (ValueError,TypeError,KeyError,ArithmeticError):
            return workflow.stop(report,'NEEDS_INPUT','ADOPTED_MEAN_RANGE_REQUIRED',
                '原点识别方法已匹配。联合核对这组均值限制还需要结果定义的范围；没有用样本极值代替。',
                ['结果按定义有最低值和最高值吗？如果有，请说明范围和单位，并说明是否适用于原评价对象的所有使用安排；没有这一范围也请直接说明。'])
    if f['study']['outcome_kind'] not in ('BINARY','CONTINUOUS'):return None
    if f['study']['outcome_kind']=='BINARY' and range_binding and (
            range_binding['declaration']['lower'],range_binding['declaration']['upper'])!=('0','1'):
        return workflow.stop(report,'UNSUPPORTED','BINARY_OUTCOME_ADDITIONAL_RANGE','二元结果的额外范围尚未接入联合核验，未忽略该限制。')
    try:binding=relations.bind(case,f,unit=(f.get('outcome_definition_range') or {}).get('unit'))
    except ValueError as ex:
        questions={
            'MEAN_RELATION_ADOPTION_UNDECIDED':'这条均值关系，本次采用、暂不采用，还是尚未决定？',
            'MEAN_RELATION_ROLE_UNCLEAR':'这条均值关系是已有总体资料，还是本次拟采用的研究假设？',
            'MEAN_RELATION_SCOPE_UNCLEAR':'这条关系是各对象、各组分别满足，还是按原占比平均后满足？请说明适用对象和范围。',
            'MEAN_RELATION_VALUE_MISSING':'这条均值关系的限值或差值是多少？',
            'MEAN_RELATION_UNIT_UNCLEAR':'这条均值关系使用什么单位？比例与百分点请区分说明。'}
        return workflow.stop(report,'NEEDS_INPUT' if str(ex) in questions else 'UNSUPPORTED',str(ex),
            '均值限制尚未完整对应到原目标，未跳过它交付点识别结论。',[questions[str(ex)]] if str(ex) in questions else [])
    extension=dict(version=VERSION,point_subproblem=sub,original_plan_sha256=digest(original_plan),
        original_mean_relations=deepcopy(f['mean_relations']),range_binding=range_binding,
        source_index=sub['methods'][0]['source_index'],method=selected['method'],condition=selected['condition'])
    e['existing_plan']['adopted_mean_extension']=extension
    locations={v['source_id']:v['text'] for v in reader.refs(case)['aliases'].values()}
    quotes=lambda x:'；'.join(locations[k] for k in x['source_ids'])
    items=[dict(code='target',label='本次比较及原评价范围',quote=quotes(f['target']))]
    for code in sub['methods'][0]['science_worksheet']['decisions']:
        item=f['assumptions'].get(code)
        items.append(dict(code=code,label=existing.SCIENCE_NAMES.get(code,'所用总体资料与平均范围'),
            quote=quotes(item) if item else quotes(f['information'][extension['source_index']])))
    if range_binding:items.append(dict(code='outcome_definition_range',label='结果定义范围',quote=quotes(f['outcome_definition_range'])))
    items += [dict(code='mean_relation_'+v['declaration']['id'],label=v['declaration']['description'],quote=quotes(v['declaration'])) for v in binding]
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
        plan_sha256=digest(e['existing_plan']),draft_sha256=report['draft_sha256'])
    if e.get('condition_evidence') is not None:sheet['condition_evidence_binding']=digest(e['condition_evidence'])
    sheet['binding']=digest([sheet.copy(),e['audit']]);report['condition_review']=sheet
    return workflow.stop(report,'REVIEW_REQUIRED',None,'原识别条件和额外均值限制将一并核对，请确认本次采用的前提。')


def project(case,facts,method,native_certificate,index):
    # This function is reached after source/native replay, including when a
    # hypothetical comparison changes only the separately bound mean rows.
    lo,hi='0','1';range_binding=None
    if facts['study']['outcome_kind']=='CONTINUOUS' or facts.get('outcome_definition_range'):
        range_binding=bind_reading(case,facts)
        lo,hi=(range_binding['declaration'][k] for k in ('lower','upper'))
    from cfm_id.observational_contrast_orientation import ordered_proof
    proof=ordered_proof(native_certificate)
    cells=adjusted._cells(facts,method,proof,facts['information'][index])
    parameters=[];queries=[];catalog=sources(case)
    for cell in cells:
        t=cell['term'];pid='m_'+str(len(parameters)+1)
        description=t['node_id']+'，'+str(cell['stratum'])+'，本人'+str(t['own_treatment'])+'、同伴'+str(t['exposure_state'])+'时的观测条件总体均值'
        parameters.append(dict(id=pid,description=description,lower=lo,upper=hi,source_ids=list(catalog)))
        queries.append(dict(id=pid,node=t['node_id'],own=t['own_treatment'],exposure=t['exposure_state'],
            stratum=deepcopy(cell['stratum']),population_mass=cell['mass'],event_probability=cell['probability'],target_coefficient=t['coefficient']))
    seed=dict(version='symbolic-mean-joint-1',model='FINITE_MEANS_AFFINE_PARAMETERS',outcome_domain='REAL',
        context=facts['study']['context']+'；'+facts['conditioning']['definition'],
        target_description='原评价对象和原两端比较；保留已采用可比性与全部均值关系',
        target={},target_offset=dict(constant='0',coefficients={}),parameters=parameters,coordinates=[],constraints=[],
        sources=catalog,information='POPULATION_MEANS',model_complete=True,unresolved=[],additional_restrictions=[])
    projected=relations.project(case,facts,cells,seed,queries,lower=lo,upper=hi,identified_means=True)
    p=projected['problem'];box=projected['feasibility_box'];wide=bounds.solve(box)
    if not bounds.replay(wide,box):raise ValueError('ADOPTED_MEAN_FEASIBILITY_FAILED')
    if bounds.evaluate(wide,box,{})['status']=='INCOMPATIBLE':
        projected['receipt']['data_problem']=deepcopy(p)
        projected['receipt']['incompatibility_from_declared_conditions_alone']=True
        p=box;cert=wide
    else:cert=bounds.solve(p)
    if not bounds.replay(cert,p):raise ValueError('ADOPTED_MEAN_CERTIFICATE_FAILED')
    receipt=dict(version=VERSION,mean_relations=projected['receipt'],parameter_queries=queries,
        retained_exchangeability=adjusted.EXCHANGEABILITY[method],identified_mean_identity='mu_i(h,c)=m_i(h,c)',
        native_point_certificate_sha256=digest(native_certificate),original_target=deepcopy(facts['target']),
        original_information_sha256=digest(facts['information']),problem_sha256=digest(p),
        parameter_compatibility_required=True,scientific_approval=False)
    if range_binding:receipt['outcome_range']=range_binding
    return dict(problem=p,certificate=cert,projection=receipt)


def complete_approved(case,report,review):
    e=report['joint_entry'];ext=e['existing_plan']['adopted_mean_extension'];p=ext['point_subproblem'];row=p['methods'][0]
    evidence=SimpleNamespace(evidence='Explicit confirmation of original conditions AND mean relations after source audit',
        binding_sha256=review['binding'],reviewer='homepage research reviewer',authority=review['authority'])
    inquiry=existing._native_inputs(p,row,dict(science_review=evidence))
    binding=methods.resolve(row['method'],methods.DIFFERENCE);fingerprint=lambda v:digest(payload(v))
    answer,before=native_outcome_execution.identify(binding,inquiry,fingerprint=fingerprint)
    if answer.status!='POINT':return workflow.stop(report,answer.status,answer.reason_code,'原方法尚不能给出这些潜在均值，未忽略额外条件继续计算。')
    native_outcome_execution.replay_outcome(binding,answer,inquiry=inquiry,input_digest=before,fingerprint=fingerprint)
    for key in ('study','source','assumptions','signature','requests','license'):
        if hasattr(inquiry,key) and getattr(answer.result,key)!=getattr(inquiry,key):raise ValueError('ADOPTED_MEAN_NATIVE_INPUT_CHANGED:'+key)
    if len(answer.result.proofs)!=1:raise ValueError('SINGLE_ORIGINAL_ADJUSTED_TARGET_REQUIRED')
    from cfm_id.observational_contrast_orientation import certificate as bind_certificate
    native=bind_certificate(row['method'],p['proposed_target'],inquiry,answer)
    try:projected=project(case,e['reading']['facts'],row['method'],native,row['source_index'])
    except ValueError as ex:
        from cfm_id.dag_backdoor_contract import Unavailable
        if isinstance(ex,Unavailable):return workflow.stop(report,ex.state,ex.reason,'联合核验达到现有求解器的支持或规模限制；全部均值关系和原目标均已保留。')
        if str(ex).startswith('MEAN_RELATION_'):return workflow.stop(report,'UNSUPPORTED',str(ex),'这条关系的范围尚未接入，未省略条件交付点识别结论。')
        raise
    if not shared.replay(projected):raise ValueError('ADOPTED_MEAN_REPLAY_FAILED')
    cert=projected['certificate'];v=view(projected);state=v['state'];bad=state=='INCOMPATIBLE'
    ends=v['endpoint_formulas'];formula=v['formula']
    certificate=dict(kind=KIND,version=VERSION,method=row['method']+'.declared_mean_constraints',
        target=p['proposed_target'],native_point_subproblem=native,problem=projected['problem'],bounds_certificate=cert,
        projection=projected['projection'],formula=formula,endpoint_formulas=ends,retained_conditions=[ext['condition']],
        parameter_compatibility_required=True,parameter_conditions=v['parameter_conditions'],sharp_for_original_model=False)
    e.update(completed=True,state=state,reason_code=None,problem=projected['problem'],projection=projected['projection'],
        native_result=dict(state=state,certificate=certificate,independent_replay=True,identified_functional=formula,
            mathematical_claim=dict(kind=state,target=p['proposed_target'],representation='VERIFIED_INCOMPATIBLE_MEAN_CONDITIONS' if bad else 'IDENTIFIED_MEANS_WITH_VERIFIED_LINEAR_CONDITIONS',expression=formula,sharp=False)),
        message='已采用的均值限制互相冲突，不能同时成立。没有交付效果值。' if bad else
            '保留已采用的可比性，并一并核对额外均值限制。公式以总体均值与这些限制相容为前提；代入均值时仍须核对，冲突不能算作零效果。')
    report.update(backend_called=True,independent_replay=True,review_record=deepcopy(review),decision='CONDITIONAL_RESULT',
        estimation_handoff_allowed=False,proof=dict(method=certificate['method'],binder=workflow.VERSION,
            certificate=certificate,source_binding=reader.binding(case,e['reading']),review_binding=review['binding']))
    return report
