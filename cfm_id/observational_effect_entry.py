"""Reuse the maintained observational planner and native builder on the homepage.

The candidate target is independently audited against original text. No A0 or
human reading receipt is invented. Scientific approval is bound to the actual
native worksheets and supplied explicitly after source review.
"""
from copy import deepcopy
from types import SimpleNamespace
from cfm_id_llm import observational_effect_source as reader
from cfm_id_llm.compact_study import digest
from . import joint_natural_entry as workflow,network_extended_dispatch as existing
from .native_evidence import payload
from . import source_condition_choices as choices

def reader_selection(draft):
    """Choose a source contract, never a mathematical conclusion.

    A policy-mean hint can contradict the draft's explicit comparison shape.
    The observational effects reader must recover its averaging and both ends
    from the original sources; no draft coordinates or formula are transferred.
    Mixed/multiple questions are not collapsed into one effect here.
    """
    hints=workflow.route_hints(draft)
    if reader.FAMILY in hints:
        return dict(reader=reader.FAMILY,reason='EXPLICIT_READER_HINT',scientific_approval=False)
    answers=draft.get('answers',[]) if isinstance(draft,dict) else []
    if 'NETWORK_OBSERVATIONAL_POLICY' in hints and isinstance(answers,list) and len(answers)==1:
        answer=answers[0]
        if isinstance(answer,dict):
            target=answer.get('target')
            quantity=(target.get('quantity') if isinstance(target,dict) else None) or answer.get('quantity')
            if quantity=='difference':
                return dict(reader=reader.FAMILY,reason='OBSERVATIONAL_COMPARISON_REQUIRES_EFFECT_READING',
                    original_hints=sorted(hints),quantity=quantity,scientific_approval=False)
    return None


def proposed(case,draft):return reader_selection(draft) is not None
def prepare(case,report,call):
    report.setdefault('joint_entry',{})[choices.FLAG]=choices.VERSION
    return workflow.prepare(case,report,call,reader_module=reader,planner=plan,gap_resolver=gaps)

def legacy_entry(case,s):
    # UNAPPROVED metadata is only carried by the old *preparation* result.
    # It cannot be passed to its execution function as an approval record.
    return dict(reader_id=existing.reading.OBS,reference_format='short_refs',bundle=reader.bundle(case),
        fact_binding_sha256=digest(case),query_id='source-audited-question',remaining_query_ids=[],
        query_review=dict(authority='UNAPPROVED',scientific_approval=False),request_sha256=digest(s['wire']),
        selected_query=dict(target=dict(kind=s['facts']['target']['kind'])))


def legacy_plan(case,s):
    return existing.inspect_methods(legacy_entry(case,s),s['wire'])

def gaps(r):
    e=r['joint_entry'];s=e['reading'];reason=e.get('reason_code') or ''
    if reason=='INDEPENDENT_READING_NOTE_REVIEW_REQUIRED':
        return {'facts.unresolved':dict(candidate=s['facts']['unresolved'],reason_code=reason,
            related_assumptions=s['facts']['assumptions'],
            instruction='核对是否为真实未解缺项/冲突。已在条件字段表达的未知状态、不能从定义推出的说明，不应重复成新的研究缺项；错误重复由后台完整重读，不自动删除。')}
    # A source audit can wrongly accept a pending/duplicate declaration as an
    # unsupported extra constraint or an explicit refusal. Check that stop
    # against the original source before showing it to the user. This review
    # can only preserve the stop, ask a source question or request a full reread.
    if reason=='ADDITIONAL_RESTRICTIONS_REQUIRE_ADAPTER' or reason.startswith('DECLARED_MODEL_EXCLUDES:'):
        key='additional_restrictions' if reason=='ADDITIONAL_RESTRICTIONS_REQUIRE_ADAPTER' else 'assumptions'
        return {'facts.'+key:dict(candidate=s['facts'][key],reason_code=reason,
            declaration_stop=True,related_assumptions=s['facts']['assumptions'],
            related_restrictions=s['facts']['additional_restrictions'])}
    if not r.get('clarification_questions'):return {}
    questions=r['clarification_questions'];located={};handled=set()
    fields=dict((e.get('existing_plan') or {}).get('source_gap_questions',{}))
    fields.update(e.get('source_question_fields',{}))
    for path,items in fields.items():
        relevant=[q for q in items if q in questions]
        if not relevant:continue
        value=s['facts']
        for part in path.split('.'):
            value=value[int(part)] if isinstance(value,list) else value.get(part) if isinstance(value,dict) else None
        located['facts.'+path]=dict(candidate=value,proposed_questions=relevant,reason_code=reason)
        handled.update(relevant)
    remaining=[q for q in questions if q not in handled]
    if remaining:located['facts']=dict(candidate=s['facts'],proposed_questions=remaining,reason_code=reason)
    return located

def plan(case,r):
    e=r['joint_entry'];s=e['reading']
    semantic=e.get('condition_evidence')
    if semantic is not None:
        from cfm_id_llm.condition_scope_inventory import refused_target_scope
        receipt,findings=reader.check_semantics(case,s,semantic,historical=True)
        if all(x['verdict']=='MATCH' for x in e['audit']['findings']) and all(x['verdict']=='MATCH' for x in findings):
            denied=refused_target_scope(s['facts'],receipt)
            if denied:
                e.update(operation=reader.FAMILY,existing_plan=None,declared_scope_exclusions=denied)
                return workflow.stop(r,'UNSUPPORTED','DECLARED_SCOPE_EXCLUDES_TARGET',
                    '原评价名单包含'+ '、'.join(denied)+'，但材料明确不对这些对象采用“本人和同伴状态相同则潜在结果相同”的条件。当前方法不能按原目标继续核验；已保留原名单和采用决定，不需要再次回答这项条件。')
    p=legacy_plan(case,s)
    e.update(operation=reader.FAMILY,existing_plan=p,candidate_findings=p.get('exclusions',[]))
    if 'WEIGHTED_OBSERVATIONAL_INFORMATION_NOT_CONNECTED' in p.get('unsupported_reasons',[]):
        return workflow.stop(r,'UNSUPPORTED','WEIGHTED_OBSERVATIONAL_INFORMATION_NOT_CONNECTED',
            '已保留原评价权重。当前加权观察性入口支持共同样本、固定处理前背景及按实际采用规律平均的符号公式；本题的资料或平均方式尚未接入这条加权路线。没有改为等权，也没有判定原目标不可识别。')
    from research_partial.adopted_mean_entry import plan as adopted_mean_plan
    adopted=adopted_mean_plan(case,r,p)
    if adopted is not None:return adopted
    from research_partial.direct_observed_bounds import plan as bounds_plan
    bounded=bounds_plan(case,r,p)
    if bounded is not None:return bounded
    from . import observational_sample_contract as sample_contract
    if sample_contract.compatible_information(s['facts'],p):
        f,p,pending_choices=choices.observational_input(e,s['facts'],p)
        locations={}
        questions,rejected=sample_contract.questions(f,p,locations=locations)
        e['source_question_fields']=locations
        if rejected:return workflow.stop(r,'UNSUPPORTED',rejected,'本题未采用所需总体正支持条件；没有用样本频率替代。')
        if choices.enabled(e):
            # Ask missing definitions first. Scientific choices follow on the
            # bound worksheet, once their target scope is known.
            science={q for path,qs in locations.items() for q in qs if
                path=='sample_arm_support' or path in {'assumptions.'+code for code in choices.OBS}}
            facts=[q for q in questions if q not in science]
            if facts:questions=facts
        if questions:return workflow.stop(r,'NEEDS_INPUT','OBSERVATIONAL_SAMPLE_INFORMATION_REQUIRED',
            '样本可用于本题的符号识别；以下目标或条件还需明确。',questions)
        # A source note does not make sample information incompatible. Keep
        # that note for the independent gap review, without admitting it or
        # falling back to the legacy numeric-law requirement.
        if f['unresolved']:
            return workflow.stop(r,'REVIEW_REQUIRED','INDEPENDENT_READING_NOTE_REVIEW_REQUIRED',
                '样本记录已保留，后台还需核对材料中未明确或有分歧的内容。')
        if len(f['study']['nodes'])>12:return workflow.stop(r,'UNSUPPORTED','OBSERVATIONAL_SAMPLE_EVENT_ENUMERATION_LIMIT_12',
            '当前符号事件核验最多覆盖12个对象；没有删减评价名单。')
        sample_contract.certificate(f,p)  # Checks that each declared target event is structurally possible.
        e['problem']=dict(version=sample_contract.VERSION,facts_sha256=digest(f))
        codes=existing.SCIENCE[existing.P]
        items=[dict(code='target',label='本次比较和平均方式',quote=
            '、'.join(f['target']['population'])+'；本人'+str(f['target']['first']['own'])+'、同伴'+str(f['target']['first']['exposure'])+
            '，减去本人'+str(f['target']['second']['own'])+'、同伴'+str(f['target']['second']['exposure'])+'。其余安排按固定背景下实际采用规律平均。'+
            ('评价权重：'+'、'.join(n+'='+str(w) for n,w in sample_contract.evaluation_weights(f['target']).items())+'；权重在处理前确定。'
             if f['target']['aggregation']=='WEIGHTED_MEAN' else '各评价对象等权。')),
            dict(code='sample_scope',label='共同记录与符号公式',quote='保留完整采用名单、结果和处理前背景的共同记录。总体分布仍为未知符号，不使用样本比例替代。'),
            dict(code='sample_arm_support',label='比较状态在总体中均有正概率',quote='对本题每个评价对象，两种比较状态在给定背景下都有正概率。')]
        for code in codes:
            items.append(dict(code=code,label=existing.SCIENCE_NAMES[code],quote=existing.SCIENCE_NAMES[code],
                **({'derived_basis':p['derived_conditions'][code]} if code in p.get('derived_conditions',{}) else {})))
        sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
            plan_sha256=digest(p),draft_sha256=r['draft_sha256'])
        choices.worksheet(sheet,pending_choices,e)
        if e.get('condition_evidence') is not None:sheet['condition_evidence_binding']=digest(e['condition_evidence'])
        sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
        return workflow.stop(r,'REVIEW_REQUIRED',None,'研究内容已核对，请确认本次条件；将输出保留总体分布符号的识别公式。')
    if p.get('reason_code')=='INVALID_EXTENDED_NETWORK_READING':
        # The native planner detects cross-field contradictions that the
        # JSON schema and even a source audit can miss. Return its diagnostic
        # to the existing bounded reread, never repair coordinates ourselves.
        raise ValueError('OBSERVATIONAL_READING_CONTRACT: '+p.get('diagnostic','INVALID_EXTENDED_NETWORK_READING'))
    # A note review may return REVIEW_REQUIRED without any selected method.
    # It is not a science-confirmation sheet and must not index methods[0].
    if p['state']!='REVIEW_REQUIRED' or not p.get('methods'):
        questions=p.get('clarification_questions',[])
        reason=p.get('reason_code') or ''
        message='原有观察性方法尚未核准本次目标，以下保留实际检查结果。'
        if reason.startswith('DECLARED_MODEL_EXCLUDES:'):
            names=[existing.SCIENCE_NAMES.get(k,k) for k in reason.split(':',1)[1].split(',')]
            message='材料明确不采用此方法需要的条件：'+'；'.join(names)+'。未替你采用，也未改用另一种平均方式。'
        elif reason=='EXCHANGEABILITY_CONDITIONING_NOT_CONNECTED':
            message='材料采用的可比性需要另一个调整范围，不能直接用于当前固定背景下的公式。已保留原条件，没有换成较强前提。'
        elif reason=='ADDITIONAL_RESTRICTIONS_REQUIRE_ADAPTER':
            restrictions=s['facts']['additional_restrictions']
            e['unhandled_declarations']=deepcopy(restrictions)
            message='读取结果中以下声明尚未接入本方法：'+'；'.join(x['text'] for x in restrictions[:3])+'。已保留原声明，未忽略它们继续计算；可在读取记录中核对是否与原文含义一致。'
        elif questions:
            message='以下研究内容尚未明确，补充后再核对；已说明的内容不需重新填写。'
        if p['state']=='NEEDS_INPUT' and s['facts']['information'] and all(v['availability']=='FINITE_SAMPLE' for v in s['facts']['information']):
            e['input_diagnostics']=[dict(field='information',cause='INFORMATION_NOT_SUPPORTED',reason='已经明确只有有限样本，当前观察性总体信息合同不接收样本代替总体律。',question=None)]
            e['input_limitations']=[dict(code='FINITE_SAMPLE_CONTRACT_NOT_CONNECTED',
                message='当前观察性求解合同还要求总体安排规律；仅有这些样本尚不能执行该合同。')]
            actual_questions=[q for q in questions if q not in p.get('information_questions',[])]
            if actual_questions:
                return workflow.stop(r,'NEEDS_INPUT','OBSERVATIONAL_TARGET_OR_PREMISES_REQUIRED',
                    '原问还有需要明确的目标或研究前提，已保留；同时记录了样本资料的接口限制，没有将两者混为一谈。',actual_questions)
            return workflow.stop(r,'UNSUPPORTED','FINITE_SAMPLE_CONTRACT_NOT_CONNECTED','已读到有限样本；当前入口不能按此资料规格核验，不需重复填写。')
        return workflow.stop(r,'UNSUPPORTED' if p['state']=='ADAPTER_NOT_CONNECTED' else p['state'],p.get('reason_code'),
            message,questions)
    row=p['methods'][0]
    # The science worksheet also contains every extra adopted declaration.
    codes=row['science_worksheet']['decisions']
    t=s['facts']['target'];v=p['proposed_target']
    description='、'.join(t['population'])+'；'+v['outcome']+'；先比较本人'+str(t['first']['own'])+'、同伴'+str(t['first']['exposure'])+'，减去本人'+str(t['second']['own'])+'、同伴'+str(t['second']['exposure'])+'。'
    description+= {'OBSERVED_ALLOCATION_CONDITIONAL':'其余安排按同一背景下实际使用规律平均。','SHARED_PRETREATMENT_STRATUM':'先按共同处理前分组比较，再按总体分组占比平均。','OWN_AND_NEIGHBOR_BINARY_FEATURE':'按本人和邻居的处理前特征调整后，按其总体分布平均。'}[t['averaging']]
    items=[dict(code='target',label='确认本次比较和平均方式',quote=description)]
    for code in codes:
        item=s['facts']['assumptions'].get(code)
        source_quotes=[]
        if code in p.get('derived_conditions',{}):
            items.append(dict(code=code,label='由结果定义可确定的条件',
                quote='原文限定了各安排下结果的有限范围，因此本题所需条件均值有限。',
                derived_basis=deepcopy(p['derived_conditions'][code])))
            continue
        if item:
            locations={v['source_id']:v for v in reader.refs(case)['aliases'].values()}
            source_quotes=[locations[k]['text'] for k in item['source_ids']]
        items.append(dict(code=code,label=existing.SCIENCE_NAMES.get(code,'确认总体信息及本次平均范围'),quote='；'.join(source_quotes) or '按本次已核对的资料覆盖和评价对象。'))
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),
        plan_sha256=digest(p),draft_sha256=r['draft_sha256'])
    if e.get('condition_evidence') is not None:
        sheet['condition_evidence_binding']=digest(e['condition_evidence'])
    sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
    return workflow.stop(r,'REVIEW_REQUIRED',None,'观察性目标、资料和条件已按原文核对，请确认本次采用的科学前提。')

def complete(case,report,review):
    support=(((report.get('joint_entry') or {}).get('existing_plan') or {}).get('bounds_extension') or {}).get('target_support') or {}
    if support.get('version')=='partial-assignment-adjusted-support/1' and 'shared_probability_support' not in support:
        from research_partial.partial_assignment_support import historical_marginal_support
        with historical_marginal_support():
            return _complete(case,report,review)
    if (support.get('shared_probability_support') or {}).get('version')=='shared-assignment-support/1':
        from research_partial.partial_assignment_support import historical_shared_support
        with historical_shared_support():
            return _complete(case,report,review)
    return _complete(case,report,review)


def _complete(case,report,review):
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('OBSERVATIONAL_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading']);a=reader.check_audit(case,s,e['audit'])
    if any(x['verdict']!='MATCH' for x in a['findings']):raise ValueError('OBSERVATIONAL_SOURCE_NOT_REVIEWED')
    r=workflow.base(report,case,s,a)
    if e.get('condition_evidence') is not None:
        receipt,findings=reader.check_semantics(case,s,e['condition_evidence'],historical=True)
        if any(x['verdict']!='MATCH' for x in findings):raise ValueError('OBSERVATIONAL_CONDITION_EVIDENCE_NOT_MATCHED')
        r['joint_entry']['condition_evidence']=receipt
    r=plan(case,r);ne=r['joint_entry']
    if r.get('condition_review')!=report.get('condition_review'):raise ValueError('OBSERVATIONAL_PLAN_CHANGED')
    if workflow.record_review_decisions(r,review):return r
    from . import observational_sample_contract as sample_contract
    if ne.get('problem',{}).get('version')==sample_contract.VERSION:
        f,p,pending=choices.observational_input(ne,s['facts'],ne['existing_plan'])
        decision_receipt=choices.receipt(s['facts'],f,pending,review)
        if decision_receipt:ne['research_choice_receipt']=decision_receipt
        cert=sample_contract.certificate(f,p)
        sample_contract.verify(cert,f,p)
        ne.update(completed=True,state='POINT',reason_code=None,
            native_result=dict(state='POINT',certificate=cert,independent_replay=True),
            message='已核验采用条件下的观察性识别公式。实际采用规律仍为总体符号，没有把样本当总体。')
        for key in ('attempts','audit_repairs','reading_repairs','gap_reviews','semantic_repairs'):ne[key]=deepcopy(e.get(key,[]))
        r.update(review_record=deepcopy(review),backend_called=True,independent_replay=True,decision='CONDITIONAL_RESULT')
        r['proof']=dict(method=sample_contract.KIND,binder=workflow.VERSION,certificate=cert,source_binding=reader.binding(case,s),review_binding=review['binding'])
        return r
    if ne['existing_plan'].get('adopted_mean_extension'):
        from research_partial.adopted_mean_entry import complete_approved
        result=complete_approved(case,r,review)
        for key in ('attempts','audit_repairs','reading_repairs','gap_reviews','semantic_repairs'):
            result['joint_entry'][key]=deepcopy(e.get(key,[]))
        return result
    if ne['existing_plan'].get('bounds_extension'):
        from research_partial.direct_observed_bounds import complete_approved
        result=complete_approved(case,r,review)
        for key in ('attempts','audit_repairs','reading_repairs','gap_reviews','semantic_repairs'):
            result['joint_entry'][key]=deepcopy(e.get(key,[]))
        return result
    p=ne['existing_plan'];row=p['methods'][0]
    evidence=SimpleNamespace(evidence='Explicit confirmation after original-source audit',binding_sha256=review['binding'],
        reviewer='homepage synthetic researcher' if review['authority']=='SYNTHETIC_TEST' else 'homepage research reviewer',authority=review['authority'])
    inquiry=existing._native_inputs(p,row,dict(science_review=evidence))
    from . import observational_methods,native_outcome_execution
    binding=observational_methods.resolve(row['method'],observational_methods.DIFFERENCE)
    fingerprint=lambda q:digest(payload(q))
    answer,before=native_outcome_execution.identify(binding,inquiry,fingerprint=fingerprint)
    verified=answer.status=='POINT'
    if verified:
        native_outcome_execution.replay_outcome(binding,answer,inquiry=inquiry,input_digest=before,fingerprint=fingerprint)
        for key in ('study','source','assumptions','signature','requests','license'):
            if hasattr(inquiry,key) and getattr(answer.result,key)!=getattr(inquiry,key):raise ValueError('OBSERVATIONAL_INPUT_MISMATCH:'+key)
        if len(answer.result.proofs)!=1:raise ValueError('EXACT_OBSERVATIONAL_EFFECT_REQUIRED')
    if verified:
        from .observational_contrast_orientation import certificate as bind_certificate
        certificate=bind_certificate(row['method'],p['proposed_target'],inquiry,answer)
    else:
        certificate=dict(kind='EXISTING_OBSERVATIONAL_EFFECT',operation=row['method'],target=p['proposed_target'],
            native_inputs=payload(inquiry),native_outcome=payload(answer),identified_functional=None)
    ne.update(completed=True,state=answer.status,reason_code=answer.reason_code,candidate_findings=[answer.summary()],
        native_result=dict(state=answer.status,certificate=certificate,summary=answer.summary(),independent_replay=verified),
        message='识别库已按本题的观察性平均方式计算并核验证书。' if verified else '原有观察性方法未核准本题，保留实际停止原因。')
    for key in ('attempts','audit_repairs','reading_repairs','gap_reviews','semantic_repairs'):ne[key]=deepcopy(e.get(key,[]))
    r.update(review_record=deepcopy(review),backend_called=True,independent_replay=verified,decision='CONDITIONAL_RESULT' if verified else 'WITHHELD')
    if verified:r['proof']=dict(method=row['method'],binder=workflow.VERSION,certificate=certificate,source_binding=reader.binding(case,s),review_binding=review['binding'])
    return r
