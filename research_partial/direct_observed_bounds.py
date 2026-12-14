"""Direct outer bounds for audited observed-allocation local comparisons.

This is an input/projection adapter. It never admits a rejected exchangeability
condition, calls a POINT solver, or changes the original target. The unchanged
finite/symbolic mean solvers produce and replay the projected outer bounds.
"""
from copy import deepcopy
from fractions import Fraction as F
from types import SimpleNamespace

from cfm_id_llm.compact_study import digest
from cfm_id_llm import observational_effect_source as reader
from cfm_id import joint_natural_entry as workflow, network_extended_dispatch as existing
from cfm_id import research_spec_observational_adapters as attributes
from cfm_id.native_evidence import payload
from .arm_summary_mean_projection import assignment_law, OPERATORS
from .bounded_outcome_condition import bind_reading
from . import separable_mean_bounds as bounds
from . import adjusted_local_bounds as adjusted
from cfm_id import observational_methods as methods

CONDITION='full_vector_conditional_exchangeability'
METHOD='observed_allocation_consistency_bounds'
VERSION='direct-observed-local-bounds/1'
ADJUSTED_ROUTES={
    'SHARED_PRETREATMENT_STRATUM':(methods.STRATIFIED_EFFECT,{'STRATIFIED_ARM_LAW'}),
    'OWN_AND_NEIGHBOR_BINARY_FEATURE':(methods.NODEWISE_EFFECT,{'NODEWISE_ARM_LAW','NODEWISE_MIXTURE_ARM_LAW'}),
}


def route(facts):
    averaging=facts['target']['averaging']
    if averaging=='OBSERVED_ALLOCATION_CONDITIONAL':
        return dict(condition=CONDITION,method=METHOD,operators={'FINITE_ASSIGNMENT_LAW'}|OPERATORS,
            retained=existing.BASIC,averaging_note='其余安排仍按原实际使用规律平均。')
    if averaging in ADJUSTED_ROUTES:
        method,operators=ADJUSTED_ROUTES[averaging]
        return dict(condition=adjusted.EXCHANGEABILITY[method],method=method,operators=operators,
            retained=(*existing.BASIC,adjusted.SUFFICIENCY),
            averaging_note='仍按原处理前分层的总体占比平均，不改用实际接受处理者的占比。')
    return None


def support_for_route(facts,index,selected):
    if selected['method']==METHOD:return target_support(facts,index)
    from .adjusted_local_support import target_support as support
    return None,support(facts,index,selected['method'])


def target_support(facts,source_index):
    """Reuse typed target and exposure algebra, with no identification license."""
    from cfm_id_llm.network_extended_reading import ObservationalEffectsReading
    from cfm_id.network_design_adapter import exposure_payload
    from pfn_pipeline.identification_policy_r2 import declare_policy_signature
    from pfn_pipeline.identification_observational_effects import _canonical_terms
    from pfn_pipeline.identification_observational_r3 import _validated_exposure_signature
    from pfn_pipeline._internal.identification.randomized_arm_family.assignment import neighbor_set
    c=ObservationalEffectsReading.model_validate(facts);info=c.information[source_index]
    q=attributes.from_effect_reading(c,info)
    st=attributes.effect_native_study(q,network_id='source_network_'+digest(c.study.model_dump()),
        edges=c.study.edges,protocol_provenance='Original audited source: '+','.join(c.regime.source_ids),
        network_provenance='Original audited source: '+','.join(c.study.source_ids),
        graph_timing_claim='DECLARED_PRETREATMENT_FIXED')
    signature=declare_policy_signature(st,**exposure_payload(c.exposure))
    terms=attributes.ordered_effect_terms(q,st)
    exposure=_validated_exposure_signature(st,signature,set(c.target.population))
    nodes=list(c.study.nodes);pos={n:i for i,n in enumerate(nodes)}
    if info.operator in OPERATORS:law,law_receipt=assignment_law(info.model_dump(),nodes)
    else:
        law={tuple(row.assignment[n] for n in nodes):F(row.probability) for row in info.assignment_masses}
        law_receipt=dict(operator=info.operator,information_sha256=digest(info.model_dump()))
    support=[];covered={(a.node,a.own,a.exposure) for a in getattr(info,'covered_cells',())}
    for term in terms:
        refs=exposure.reference_nodes(st.network(),term.node_id)
        if refs is None:refs=neighbor_set(st.network(),term.node_id)
        mass=sum((p for z,p in law.items() if z[pos[term.node_id]]==term.own_treatment and
            exposure.classify(sum(z[pos[n]] for n in refs),len(refs))==term.exposure_state),F(0))
        if mass<=0:raise ValueError('ORIGINAL_LOCAL_EVENT_HAS_NO_SUPPORT')
        support.append(str(mass))
    # Define every original conditional allocation target before checking its
    # observed mean. A null conditioning event is not a request for more data.
    if info.operator in OPERATORS and any(t.coordinates not in covered for t in terms):
        raise ValueError('ORIGINAL_ARM_MEAN_NOT_COVERED')
    target=attributes.effect_coordinates(q,exposure_kind=c.exposure.kind)
    receipt=dict(version='observed-local-target-support/1',terms=[t.json_payload() for t in terms],arm_support=support,
        target_fingerprint=digest(dict(target=target,law=law_receipt,signature=payload(signature))),
        target=target,assignment_law=law_receipt,exchangeability_used=False,point_identification_claimed=False)
    return SimpleNamespace(study=st,signature=signature),receipt


def plan(case,report,point_plan):
    """Only a sole, explicit comparability refusal can open this existing route."""
    e=report['joint_entry'];s=e['reading'];f=s['facts']
    selected=route(f)
    if selected is None or f['assumptions'][selected['condition']]['value'] is not False:return None
    from cfm_id_llm.observational_mean_coverage import partial_means_have_complete_law
    from cfm_id_llm.partial_assignment_information import declared as partial_assignment
    if selected['method']!=METHOD and any(partial_means_have_complete_law(i) or partial_assignment(i) for i in f['information']):
        # Recheck the SAME source reading with a bounds-only information rule.
        # Complete laws and explicit partial laws have separate validation.
        # No native POINT license or complete-mean declaration is fabricated.
        from cfm_id.observational_effect_entry import legacy_entry
        point_plan=existing.inspect_methods(legacy_entry(case,s),s['wire'],allow_partial_outcome_means=True)
    condition=selected['condition']
    allowed='DECLARED_MODEL_EXCLUDES:'+condition
    allowed_reasons={allowed}
    if selected['method']!=METHOD:allowed_reasons.add('DECLARED_MEAN_RELATIONS_REQUIRE_ADAPTER')
    if not set(point_plan.get('unsupported_reasons',[]))<=allowed_reasons or allowed not in point_plan.get('unsupported_reasons',[]):return None
    # The POINT planner has validated the same target, laws, scope and sources.
    # Its early refusal precedes note handling: never drop those notes here.
    if f['additional_restrictions']:return None
    if any(d['value'] is True for k,d in f['assumptions'].items() if k not in selected['retained']):return None
    relation_bindings=[]
    if f.get('mean_relations'):
        from .adjusted_mean_relations import bind
        try:relation_bindings=bind(case,f,unit=(f.get('outcome_definition_range') or {}).get('unit'))
        except ValueError as exc:
            questions={
                'MEAN_RELATION_ADOPTION_UNDECIDED':'本次是否采用材料中尚未决定的均值关系？也可以明确不采用。',
                'MEAN_RELATION_ROLE_UNCLEAR':'这条均值关系是已有总体资料给出的结论，还是本次研究拟采用的假设？',
                'MEAN_RELATION_SCOPE_UNCLEAR':'这条均值关系适用于哪些对象？是每个对象、每层分别满足，还是先按原占比平均后满足？',
                'MEAN_RELATION_VALUE_MISSING':'这条均值关系中的差值或限值是多少？',
                'MEAN_RELATION_UNIT_UNCLEAR':'这条均值关系使用什么单位？若结果是比例，请说明差值表示比例还是百分点。',
            }
            missing=str(exc) in questions
            return workflow.stop(report,'NEEDS_INPUT' if missing else 'UNSUPPORTED',str(exc),
                '额外均值条件尚未完整对应到原目标，未忽略条件继续求界。',
                [questions[str(exc)]] if missing else [])
    if f['unresolved']:
        # The POINT planner stops at the refused premise before reaching its
        # ordinary note checks. Reuse that same check for the bounds candidate;
        # a remark is neither silently removed nor treated as a science review.
        from cfm_id.observational_effect_entry import legacy_entry
        from cfm_id.reading_note_review import inspect_notes
        from cfm_id_llm.fact_reading_contracts import contract_for_entry
        entry=legacy_entry(case,s);contract=contract_for_entry(entry)
        notes=inspect_notes(entry,s['wire'],f['unresolved'],contract.documents(entry['bundle']))
        e['existing_plan']=dict(point_plan,note_review_worksheet=notes['worksheet'],
            note_review_receipt=notes['receipt'],reading_notes=deepcopy(f['unresolved']),
            reading_recheck_notes=notes['reading_recheck_notes'])
        return workflow.stop(report,notes['state'],notes['reason_code'],
            '后台需先核对读取备注是否表示真正缺项，原采用决定和目标保持不变。',notes['clarification_questions'])
    missing=point_plan.get('clarification_questions',[])
    if missing:
        questions=list(missing)
        # A rejected POINT premise must not hide missing facts needed by the
        # bounds method. Unknown outcome type is not silently made continuous.
        if f['study']['outcome_kind']=='UNKNOWN':
            old='请明确处理编码、结果和时期背景及其来源。'
            question='请说明处理编码、结果的记录方式及评价时期。结果是0/1、次数，还是允许小数的数值？若有定义上的最低和最高值，请同时说明单位，以及该范围是否适用于原评价对象的全部使用安排；样本极值不能代替。'
            questions=[question if q==old else q for q in questions]
        return workflow.stop(report,'NEEDS_INPUT','DIRECT_BOUNDS_FACTS_INCOMPLETE',
            '保留“不采用可比性”的决定。还需明确以下信息，才能检查本题的效果范围。',questions)
    available=[i for i,v in enumerate(f['information']) if v['operator'] in selected['operators']
        and v['availability']=='SYMBOLIC_POPULATION_OPERATOR' and set(f['target']['population'])<=set(v['outcome_nodes'])]
    if len(available)!=1:return None
    source_index=available[0];range_binding=None
    if f['study']['outcome_kind'] not in ('BINARY','CONTINUOUS'):return None
    raw_range=f.get('outcome_definition_range')
    if f['study']['outcome_kind']=='CONTINUOUS' or raw_range is not None:
        try:range_binding=bind_reading(case,f)
        except (ValueError,TypeError,KeyError,ArithmeticError):
            return workflow.stop(report,'NEEDS_INPUT','OUTCOME_DEFINITION_RANGE_REQUIRED',
                '未采用可比性，可以继续检查效果范围；还需要结果本身的取值范围。',
                ['结果按定义最低和最高能取多少，单位是什么？这个范围是否适用于原评价对象的全部使用安排？样本中出现过的最小、最大值不能代替这一定义；若确实没有范围，请直接说明。'])
        if f['study']['outcome_kind']=='BINARY' and (range_binding['declaration']['lower'],range_binding['declaration']['upper'])!=('0','1'):
            return workflow.stop(report,'UNSUPPORTED','BINARY_OUTCOME_ADDITIONAL_RANGE',
                '二元结果另有更窄的范围限制，当前转换尚不能核验，未忽略该限制。')
    try:_,support=support_for_route(f,source_index,selected)
    except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
        message={
            'ORIGINAL_TARGET_EXPOSURE_STRUCTURALLY_IMPOSSIBLE':'按给出的关系表和同伴状态定义，目标中的状态不可能出现。当前不能用一个未定义的状态计算效果范围；原问题已保留。',
            'ORIGINAL_LOCAL_EVENT_HAS_NO_SUPPORT':'目标要求按实际安排在该状态下平均，但这项状态的出现概率为零，条件平均没有定义。不能自动改成另一种因果目标求界。',
            'CONDITIONAL_MEAN_DECLARED_ON_ZERO_SUPPORT':'材料同时声明某项状态出现概率为零、并提供该状态下的观测条件均值，两者不一致。尚未交付识别结论。',
        }.get(str(exc),'当前求界转换未覆盖本题的目标支持或资料范围，未改写原题。')
        return workflow.stop(report,'UNSUPPORTED',str(exc),message)
    p=deepcopy(point_plan)
    p['bounds_extension']=dict(version=VERSION,source_index=source_index,target_support=support,outcome_range=range_binding,
        rejected_condition=condition,point_plan_preserved=True)
    e['existing_plan']=p
    locations={v['source_id']:v['text'] for v in reader.refs(case)['aliases'].values()}
    quotes=lambda x:'；'.join(locations[k] for k in x['source_ids'])
    t=f['target']
    items=[dict(code='target',label='本次求界的比较',quote=quotes(t)+'；'+selected['averaging_note'])]
    for k in selected['retained']:
        derived=p.get('derived_conditions',{}).get(k)
        if derived:
            items.append(dict(code=k,label='由结果定义确认均值有限',
                quote='原文定义的结果有有限取值范围，因此所需平均结果有限。',derived_basis=deepcopy(derived)))
        else:
            items.append(dict(code=k,label=existing.SCIENCE_NAMES[k],quote=quotes(f['assumptions'][k])))
    items.append(dict(code='a4_population_operator',label='所用总体资料及其覆盖范围',quote=quotes(f['information'][source_index])))
    if range_binding is not None:
        items.append(dict(code='outcome_definition_range',label='结果定义的取值范围',quote=quotes(raw_range)))
    items += [dict(code='mean_relation_'+v['declaration']['id'],label=v['declaration']['description'],
        quote=quotes(v['declaration'])) for v in relation_bindings]
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
        plan_sha256=digest(p),draft_sha256=report['draft_sha256'])
    if e.get('condition_evidence') is not None:sheet['condition_evidence_binding']=digest(e['condition_evidence'])
    sheet['binding']=digest([sheet.copy(),e['audit']]);report['condition_review']=sheet
    return workflow.stop(report,'REVIEW_REQUIRED',None,
        '保留“不采用可比性”的决定，按原目标检查效果范围。请确认仍使用的前提和资料；不要求改为采用可比性。')


def complete_approved(case,report,review):
    """Called only after the original audit and bound scientific review pass."""
    from .local_condition_variants import _outer
    e=report['joint_entry'];f=e['reading']['facts'];p=e['existing_plan']['bounds_extension'];index=p['source_index']
    selected=route(f)
    inquiry,support=support_for_route(f,index,selected)
    if support!=p['target_support']:raise ValueError('DIRECT_BOUNDS_TARGET_CHANGED')
    try:
        if selected['method']==METHOD:
            projected,state,reason=_outer(case,f,inquiry,index,target_receipt=support,
                audited_range=p['outcome_range'] is not None)
        else:
            projected,state,reason=adjusted.project(case,f,selected['method'],None,index,
                target_receipt=support,audited_range=p['outcome_range'] is not None)
    except ValueError as exc:
        from cfm_id.dag_backdoor_contract import Unavailable
        if not isinstance(exc,Unavailable):
            if str(exc).startswith('MEAN_RELATION_'):
                return workflow.stop(report,'UNSUPPORTED',str(exc),'已保留这条均值条件及其原范围，当前转换尚不能完整核验；未删去条件或改换目标。')
            raise
        return workflow.stop(report,'UNSUPPORTED',exc.reason,
            '当前精确求界达到计算规模上限，未丢弃约束或改变研究条件。原目标和读取记录已保留。')
    if state:return workflow.stop(report,state,'DIRECT_BOUNDS_REQUIREMENT',reason)
    problem=projected['problem'];cert=projected['certificate']
    from . import shared_probability_bounds as joint_probability
    if not joint_probability.replay(projected):raise ValueError('DIRECT_BOUNDS_CERTIFICATE_FAILED')
    incompatible=any(part['certificate'].get('status')=='INCOMPATIBLE' for part in cert['parts'])
    endpoints=None if incompatible else joint_probability.formula(projected,separate=True)
    formula=None if incompatible else r'\tau\in\left['+r',\;'.join(endpoints)+r'\right]'
    method=METHOD if selected['method']==METHOD else selected['method']+'.consistency_bounds'
    kind='OBSERVED_LOCAL_OUTER_BOUNDS' if selected['method']==METHOD else 'ADJUSTED_LOCAL_OUTER_BOUNDS'
    certificate=dict(kind=kind,version=VERSION,method=method,
        target=support['target'],target_support=support,projection=projected['projection'],
        problem=problem,bounds_certificate=cert,formula=formula,endpoint_formulas=endpoints,
        rejected_conditions=[selected['condition']],sharp_for_original_model=False)
    state='INCOMPATIBLE' if incompatible else 'POINT' if endpoints[0]==endpoints[1] else 'PARTIAL'
    e.update(completed=True,state=state,reason_code=None,problem=problem,projection=projected['projection'],
        native_result=dict(state=state,certificate=certificate,independent_replay=True,
            identified_functional=formula,mathematical_claim=dict(kind=state,target=support['target'],
                representation='VERIFIED_INCOMPATIBLE_MEAN_CONDITIONS' if incompatible else 'VERIFIED_OUTER_BOUNDS',expression=formula,sharp=False)),
        message=('已采用的均值条件互相冲突，不能同时成立。未交付效果区间。' if incompatible else
            '已在不采用可比性的前提下给出外界，并核验求界证书；不宣称这是最紧的可达界限。'))
    if support.get('unavailable_positive_mean_cells') and not incompatible:
        e['message']+=' 部分正概率状态的结果均值未提供，已保留为未知量并使用原结果范围；没有补造均值。'
    if projected['projection'].get('shared_probability_bounds') and not incompatible:
        joint_extension=projected['projection']['shared_probability_bounds'].get('joint_mean_constraints') or {}
        e['message']+=(' 已把共用未知概率与采用的均值限制一起用于求界，并核验对应证明。'
            if joint_extension.get('status')=='READY' else ' 已保留不同状态共用同一未知概率的关系，并与原均值限制给出的范围取交集。')
        if joint_extension.get('status')=='NOT_COMPUTED':
            e['message']+=' 本次未取得进一步收紧的证明，保留原有效外界。'
    elif projected['projection'].get('shared_probability_diagnostic') and not incompatible:
        e['message']+=' 共用未知概率的组合数超过当前计算上限，仍给出分别求界的保守范围。'
    report.update(backend_called=True,independent_replay=True,decision='CONDITIONAL_RESULT',
        review_record=deepcopy(review),estimation_handoff_allowed=False)
    report['proof']=dict(method=method,binder=workflow.VERSION,certificate=certificate,
        source_binding=reader.binding(case,e['reading']),review_binding=review['binding'])
    return report
