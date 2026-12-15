"""Source-reviewed homepage adapter for the existing binary-IV research API."""
from copy import deepcopy
import re
from cfm_id_llm import iv_source_reading as reader, intervention_alignment
from cfm_id_llm.compact_study import digest
from . import joint_natural_entry as workflow,iv_research,iv_route_contract as native
from . import iv_sample_contract as sample_contract
from . import source_condition_choices as choices
from . import recorded_treatment

OPERATION='BINARY_IV_SOURCE'
LABELS={'instrument_independence':'工具分配与潜在处理和结果独立',
 'exclusion_restriction':'工具只通过实际处理影响结果',
 'consistency_and_binary_outcome':'实际记录与实际处理一致，结果为二元',
 'no_interference':'不同对象之间没有相互影响',
 'positive_instrument_support':'两种工具状态在总体中都有正概率',
 'monotonicity_direction':'没有因得到工具机会反而不接受处理的人',
 'complete_model':'已完整列出本次采用的条件'}

def proposed(case,draft):
    if 'BINARY_IV' in workflow.route_hints(draft):return True
    text='\n'.join(reader.shared.sources(case).values())
    # LATE is a technical acronym; ordinary "late delivery/arrival" is not
    # evidence for an IV target. Full terminology remains case insensitive.
    return bool(re.search(r'工具变量|instrumental[- ]variables?|local average treatment effects?|依从者|\bcompliers?\b',text,re.I)
                or re.search(r'(?i:estimate|identify|identification of|估计|识别)\s+(?i:the\s+)?LATE\b',
                    case.get('business_question','')))

def prepare(case,report,call,*,audited_prior=None):
    report.setdefault('joint_entry',{})[choices.FLAG]=choices.IV_POINT_VERSION
    result=workflow.prepare(case,report,call,reader_module=reader,planner=plan,gap_resolver=gaps,
                            audited_prior=audited_prior,
                            exclusion=audited_exclusion,diagnose_stop=_action_stop)
    entry=result['joint_entry']
    if entry.get('reason_code')=='SOURCE_AUDIT_FAILED':
        detail=intervention_alignment.discrepancy_notice(case,entry.get('attempts',[]))
        if detail:
            entry['message']=detail['reason']
            entry.setdefault('failure_details',[]).insert(0,detail)
    return result


def _measurement(case, check):
    # The proposed calculation may name an action that has no column at all.
    field=check.get('recorded')
    if case.get('response_language')=='en':
        return f'The file records “{field}”. ' if field else ''
    return f'表中记录的是“{field}”。' if field else ''


def _mismatch(case,check,audit):
    issue=recorded_treatment.reviewed_difference(case,audit,check)
    return issue['cause'],issue['reason'],dict(operation=OPERATION,intervention_alignment=check,
                                              input_diagnostics=[issue])


def _action_stop(case,r):
    """Resolve the estimand before asking about assumptions or creating a problem."""
    e=r['joint_entry']
    s=e['reading']
    if s['family']['value']!='BINARY_IV' or s['target']['value']['kind'] not in ('ATE','LATE'):
        return None
    check=intervention_alignment.compare(case,s,e['audit'])
    if not check:
        return None  # Already bound legacy reviews.
    e.update(operation=OPERATION,intervention_alignment=check)
    if check['status']=='ALIGNED':
        return None
    english=case.get('response_language')=='en'
    if check['status']=='DIFFERENT':
        reason,message,diagnostic=_mismatch(case,check,e['audit'])
        e.update(diagnostic)
        return workflow.stop(r,'UNSUPPORTED',reason,message)
    if check['status']=='UNVERIFIED_FIELD':
        return workflow.stop(r,'READING_RECHECK_REQUIRED','SOURCE_AUDIT_FAILED',
            'The reviewed action could not be matched to the treatment column and its coding.'
            if english else '复核时未能把所读到的行为与表中的字段和编码对应起来。')
    if any(c['code'] in necessary_codes(s['target']['value']['kind']) and
           c['status'] in ('NOT_ADOPTED','CONTRADICTED') for c in s['conditions']):
        return None  # A rejected requirement still blocks this route.
    message=('Which action do you want to compare?' if english else '请确认想比较的行为。')
    question=_measurement(case,check)+('Do you mean the action recorded there, or a different '
              'step? If it is a different step, where is it recorded?' if english else
              '你想比较记录的行为，还是另一环节？如果是另一环节，哪一列记录了它？')
    e['input_diagnostics']=[dict(field='target',cause='MISSING_IN_SOURCE',reason=message,
                                 question=question,evidence=s['study']['evidence'])]
    return workflow.stop(r,'NEEDS_INPUT','SOURCE_AMBIGUITY',message,[question])


def necessary_codes(kind):
    return [k for k in LABELS if k!='monotonicity_direction' or kind=='LATE']


def rejection_message(case, codes):
    if case.get('response_language')!='en':
        return '本研究未采用或不满足本方法需要的前提：'+'、'.join(LABELS[k] for k in codes)+'。该工具变量方法不能用于本题，其他方法需另行判断。'
    names = {'instrument_independence':'independence of the instrument from potential treatment and outcomes',
             'exclusion_restriction':'no effect of the instrument except through treatment',
             'no_interference':'no effects between participants',
             'consistency_and_binary_outcome':'binary outcomes that correspond to the treatment received',
             'positive_instrument_support':'a positive chance of each instrument value',
             'complete_model':'a complete list of restrictions',
             'monotonicity_direction':'no participants who respond in the opposite direction'}
    return ('This instrumental variable method requires '+', '.join(names[k] for k in codes)
            +'. The study rejects or contradicts that requirement. Other methods have not been ruled out.')


def audited_exclusion(case, s, audit):
    """A cited refusal can exclude this route even if a separate note is disputed."""
    from cfm_id_llm.source_role_repair import cites
    t=s['target']['value']
    findings={f['field']:f for f in audit['findings']}
    if (s['family']['value']!='BINARY_IV' or t['kind'] not in ('ATE','LATE')
            or any(findings.get(k,{}).get('verdict')!='MATCH'
                   for k in ('family','study','target','target_scope_crosscheck'))):
        return None
    if intervention_alignment.unavailable_measurement(case, s, audit):
        check=intervention_alignment.compare(case,s,audit)
        if check and check['status']=='DIFFERENT':
            return _mismatch(case, check, audit)
    # Never adjudicate an open choice or a conflict with another premise.
    if any(f['verdict']!='MATCH' and (f['verdict']!='READING_ERROR' or
            not (k=='coverage' or k.startswith(('material_notes.', 'remaining.', 'information'))))
            for k,f in findings.items()):
        return None
    required=necessary_codes(t['kind'])
    if any(sum(c['code']==k for c in s['conditions'])!=1 for k in required):
        return None
    rejected=[]
    for i,c in enumerate(s['conditions']):
        f=findings.get(f'conditions.{i}',{})
        if (c['code'] in required and c['status'] in ('NOT_ADOPTED','CONTRADICTED')
                and f.get('verdict')=='MATCH' and cites(c,f)):
            rejected.append(c)
    if rejected:
        codes=[c['code'] for c in rejected]
        return ('IV_PREMISE_NOT_ADOPTED', rejection_message(case,codes),
                dict(operation=OPERATION,rejected_conditions=codes,
                     audited_stopping_conditions=deepcopy(rejected)))
    if intervention_alignment.context_only_objection(s,audit):
        check=intervention_alignment.compare(case,s,audit)
        if check['status']=='DIFFERENT':
            return _mismatch(case,check,audit)

def gaps(r):
    e=r['joint_entry']
    if e.get('unhandled_declarations'):
        from cfm_id_llm.source_gap_review import declaration_gaps
        return declaration_gaps(e['reading'],e['unhandled_declarations'],e.get('reason_code'))
    if not r.get('clarification_questions'):return {}
    located={}
    for key in e.get('missing_fields',[]):
        # first_stage names a diagnostic, not a source field. A bounded repair
        # updates the actual inventory and still requires a full source audit.
        path='conditions' if key=='first_stage' else key
        item=located.setdefault(path,dict(candidate=e['reading'].get(path),
            reason_code=e.get('reason_code'),proposed_questions=[]))
        question=e.get('missing_questions',{}).get(key)
        item['proposed_questions'].extend([question] if question else r['clarification_questions'])
    for item in located.values():item['proposed_questions']=list(dict.fromkeys(item['proposed_questions']))
    return located

def _event_cells(info, study):
    """Convert the audited file code to the binary event used by the IV library.

    Legacy records use Y=1. Source cells and all their citations remain unchanged.
    The probability, instrument and treatment coordinates are never permuted.
    """
    code=study.get('outcome_event_code',1)
    if type(code) is not int or code not in (0,1):
        raise ValueError('IV_OUTCOME_EVENT_UNRESOLVED')
    if 'outcome_event_code' in study and (study.get('binary_coding_complete') or {}).get('outcome') is not True:
        raise ValueError('IV_OUTCOME_EVENT_UNRESOLVED')
    return [dict(cell,y=int(cell['y']==code)) for cell in info['cells']]


def _event_note(study,english):
    if 'outcome_event_code' not in study:return ''
    code=study['outcome_event_code']
    return (f' In the formula Y = 1 means the file records {code} for the outcome.'
            if english else f' 公式中 Y=1 表示原表结果编码为 {code}。')


def _empty_target_before_review(entry, problem):
    """Only rule out a target. Never approve a premise or run a solver here.

    Identical complete conditional laws are compatible with no response to the
    invitation. Under a declared nondecreasing response the share of people
    who would participate only when invited is then zero. Additional
    restrictions cannot create that group while keeping these facts true.
    Unequal laws (including equal uptake but differing outcomes) still need
    the ordinary model compatibility check.
    """
    if problem.target != 'LATE' or not problem.monotonicity:
        return None
    reading=entry['reading']
    if (reading['information']['value']['kind']!='EXACT_POPULATION_CONDITIONAL_LAW'
            or reading['remaining'] or not reading['information']['evidence']):
        return None
    audit=entry.get('audit') or {}
    findings={f['field']:f for f in audit.get('findings',[])}
    if not findings or any(f['verdict']!='MATCH' for f in findings.values()):
        return None
    required=set(native.science_decisions(problem))
    for i,c in enumerate(reading['conditions']):
        if c['code']==sample_contract.RELEVANCE and c['status'] not in ('UNKNOWN','UNDECIDED'):
            return None
        if c['code'] in required:
            if (c['status']!='ADOPTED' or not c['evidence']
                    or not findings.get(f'conditions.{i}',{}).get('evidence')):
                return None
            required.remove(c['code'])
    if required or not findings.get('information',{}).get('evidence'):
        return None
    law=problem.observed()
    if any(law[0,d,y]!=law[1,d,y] for d in (0,1) for y in (0,1)):
        return None
    return str(law[0,1,0]+law[0,1,1])


def plan(case,r):
    e=r['joint_entry'];e['operation']=OPERATION
    s,pending_choices=choices.iv_input(e,e['reading'],english=case.get('response_language')=='en')
    st=s['study']['value'];t=s['target']['value'];info=s['information']['value']
    if s['family']['value']!='BINARY_IV' or t['kind'] not in ('ATE','LATE'):
        return workflow.stop(r,'UNSUPPORTED','IV_TARGET_NOT_CONNECTED','本题不是当前二元工具变量方法支持的总体ATE或依从者LATE，未改写目标。')
    cs={c['code']:c for c in s['conditions']};missing={}
    if set(LABELS)-set(cs):raise ValueError('IV_SOURCE_CONDITIONS_OMITTED:'+','.join(sorted(set(LABELS)-set(cs))))
    # A refused premise already rules out this particular IV method. Report
    # it before requesting a population table that cannot cure that refusal.
    necessary=necessary_codes(t['kind'])
    rejected=[k for k in necessary if cs[k]['status'] in ('NOT_ADOPTED','CONTRADICTED')]
    if rejected:
        e['rejected_conditions']=rejected
        return workflow.stop(r,'UNSUPPORTED','IV_PREMISE_NOT_ADOPTED',rejection_message(case,rejected))
    stopped=_action_stop(case,r)
    if stopped is not None:return stopped
    if not all(st.get(k,'').strip() for k in ('population','period','context','instrument','treatment','outcome')) or set(st['binary_coding'])!={'instrument','treatment','outcome'} or not all(v.strip() for v in st['binary_coding'].values()):
        missing['study']='请说明研究人群、评价时期，以及邀请或资格、实际接受服务、结果这三个变量各自0和1的含义。'
    english=case.get('response_language')=='en'
    coding=st.get('binary_coding_complete')
    if coding is not None:
        absent=[name for role,name in (('instrument',st['instrument']),('treatment',st['treatment']),('outcome',st['outcome'])) if coding.get(role) is not True]
        if absent:
            missing['study']=('What do 0 and 1 mean for '+', '.join(absent)+'?' if english
                              else '请说明'+ '、'.join(absent)+'中，0和1分别表示什么。')
    if 'outcome_event_code' in st and st['outcome_event_code'] is None:
        missing.setdefault('study','Which file value represents the outcome you asked about, 0 or 1?'
                           if english else '你要比较的结果在原表里记作 0 还是 1？')
    if t['treated'] is None or t['reference'] is None:missing['target']='本题是实际接受服务减去未接受，还是相反方向？'
    elif {t['treated'],t['reference']}!={0,1}:return workflow.stop(r,'UNSUPPORTED','BINARY_IV_DIRECTION_REQUIRED','现有方法支持二元实际处理的两端比较，未改写其他对比。')
    sample=info['kind']=='FINITE_SAMPLE'
    if sample:
        if info['cells']:raise ValueError('IV_SAMPLE_MUST_NOT_CONTAIN_POPULATION_CELLS')
        if info['same_scope'] is not True or info.get('jointly_observed') is not True:
            missing['information']='工具或邀请、实际接受处理和结果是否来自同一批对象的共同记录，且对应本题人群和时期？'
    if info['kind'] not in ('EXACT_POPULATION_CONDITIONAL_LAW','FINITE_SAMPLE','UNKNOWN'):
        if not missing:
            return workflow.stop(r,'UNSUPPORTED','IV_INFORMATION_NOT_CONNECTED',
                'This method needs the joint treatment and outcome probabilities within each instrument group, or individual records containing all three variables.'
                if english else '当前方法需要分组给出的处理和结果联合概率，或同时记录三个变量的样本。')
        # Do not let a table classification swallow an independent factual
        # question. A source gap review must distinguish an omission from
        # genuinely unsupported information. Neither permits calculation.
        missing['information']=('What does the table represent, exact probabilities within each group or observed sample records?'
                                if english else '表格给出的是各组的确切概率，还是样本记录？')
    elif not sample and (info['kind']=='UNKNOWN' or info['complete'] is not True or info['same_scope'] is not True or len(info['cells'])!=8):
        missing['information']='请提供同一研究下，按工具两种状态分别列出的实际处理与结果的八格总体条件概率，并说明表格是否完整。'
    # Use the same scope for the provisional choices, the worksheet and
    # its reconstruction after confirmation. Keep the audited reading intact.
    requirements=choices.iv_requirements(e,e['reading'])
    required=[k for k in LABELS if k in requirements and k!='monotonicity_direction']
    mono=cs['monotonicity_direction']['status']
    if t['kind']=='LATE' or mono=='ADOPTED':required.append('monotonicity_direction')
    elif mono in ('UNKNOWN','UNDECIDED'):missing['conditions']='本题是否采用无违背者条件：得到机会不会使原本愿意参加的人反而不参加？也可以明确不采用。'
    elif mono=='CONTRADICTED':return workflow.stop(r,'UNSUPPORTED','IV_MONOTONICITY_CONFLICT','单调性声明存在冲突，未替你选择采用状态。')
    for k in required:
        if cs[k]['status'] in ('NOT_ADOPTED','CONTRADICTED'):
            return workflow.stop(r,'UNSUPPORTED','IV_PREMISE_NOT_ADOPTED','本题未采用所需前提：'+LABELS[k]+'，未替你补上。')
        if cs[k]['status']!='ADOPTED':missing['conditions']='本次是否采用：'+'；'.join(LABELS[j] for j in required if cs[j]['status']!='ADOPTED')+'？'
    if sample and t['kind']=='LATE':
        relevance=cs.get(sample_contract.RELEVANCE)
        if relevance and relevance['status'] in ('NOT_ADOPTED','CONTRADICTED'):
            return workflow.stop(r,'UNSUPPORTED','IV_POSITIVE_FIRST_STAGE_NOT_ADOPTED',
                '本题未采用总体第一阶段为正的条件，不能保证依从者人群存在；没有用样本中参加率的差替代这一条件。')
        if not relevance or relevance['status']!='ADOPTED':
            missing['first_stage']='本次是否采用：邀请或资格在总体上确实提高接受处理的概率？这保证所问的依从者人群存在；仅凭当前样本的参加率差不能确定。不清楚或不采用都可说明。'
        else:required.append(sample_contract.RELEVANCE)
    known=set(LABELS)|({sample_contract.RELEVANCE} if sample and t['kind']=='LATE' else set())
    # This named slot is required for sample LATE, where sample frequencies
    # cannot establish positive population complier mass. An unadopted slot
    # is not an additional restriction on the other routes. For exact-law
    # LATE the original solver checks compatibility and positive complier
    # mass itself, including when the source explicitly asserts relevance.
    # Keep the source record intact; never infer relevance from sample data
    # or discard a contradictory/active restriction on a different target.
    relevance=cs.get(sample_contract.RELEVANCE)
    if relevance and (relevance['status'] in ('UNKNOWN','UNDECIDED','NOT_ADOPTED') or
            (info['kind']=='EXACT_POPULATION_CONDITIONAL_LAW' and t['kind']=='LATE' and relevance['status']=='ADOPTED')):
        known.add(sample_contract.RELEVANCE)
    extras=[c for c in s['conditions'] if c['code'] not in known]+s['remaining']
    blocked=[c for c in extras if c['status'] in ('ADOPTED','CONTRADICTED')]
    if blocked:
        e['unhandled_declarations']=blocked
        return workflow.stop(r,'UNSUPPORTED','IV_ADDITIONAL_RESTRICTION_NOT_CONNECTED','以下额外条件尚未纳入当前工具变量模型：'+'；'.join(c['statement'] for c in blocked)+'。未忽略它们求界。')
    pending=[c for c in extras if c['status'] in ('UNKNOWN','UNDECIDED')]
    if pending:missing['remaining']='本次对以下条件如何决定：'+'；'.join(c['statement'] for c in pending)+'？'
    if missing:
        e['missing_fields']=list(missing)
        e['missing_questions']=deepcopy(missing)
        return workflow.stop(r,'NEEDS_INPUT','IV_INFORMATION_REQUIRED','本题有具体信息需要补充。',list(missing.values()))
    event_note=_event_note(st,english)
    if e.get('intervention_alignment'):
        field=st['treatment']
        coding=st['binary_coding']['treatment']
        event_note=(f' This comparison uses “{field}” ({coding}).' if english else
                    f' 此次比较使用“{field}”（{coding}）。')+event_note
    if sample:
        sample_contract.validate(s)
        e['problem']=dict(version=sample_contract.VERSION,reading_sha256=digest(s),output='SYMBOLIC_POPULATION_FUNCTIONAL')
        items=[dict(code='target',label='本次比较的人群和方向',quote=t['description']+event_note),
            dict(code='information',label='共同样本与公式用途',quote='使用共同记录定义总体公式；不将样本比例视为已知总体，不声称已经完成总体数值相容性检查。')]
        items += [dict(code=k,label=LABELS.get(k,sample_contract.RELEVANCE_LABEL),quote=cs[k]['statement']) for k in required]
        sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),draft_sha256=r['draft_sha256'])
        sheet['reading_binding']=reader.binding(case,e['reading'])
        choices.worksheet(sheet,pending_choices,e)
        sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
        return workflow.stop(r,'REVIEW_REQUIRED',None,'原问题和共同样本已核对，请确认本次采用的条件；之后给出总体公式，不代入样本比例。')
    codes=list(native.SCIENCE_DECISIONS if mono=='ADOPTED' else [k for k in native.SCIENCE_DECISIONS if k!='monotonicity_direction'])
    source_ids=list(dict.fromkeys(['question',*[v['source_id'] for v in case['sources']]]))
    if len(source_ids)>30:return workflow.stop(r,'UNSUPPORTED','IV_SOURCE_COUNT_LIMIT','当前工具变量研究合同最多登记30份来源，原材料未截断。')
    p=native.IVProblem(version=native.VERSION,target=t['kind'],cells=_event_cells(info,st),monotonicity=mono=='ADOPTED',
        instrument=st['instrument'],treatment=st['treatment'],outcome=st['outcome'],population=st['population'],
        context=st['context']+'；时期：'+st['period'],source_ids=source_ids,
        source_sha256=digest(case),assumptions=codes)
    native.validate(p);e['problem']=p.model_dump(mode='json')
    if choices.enabled(e) and set(pending_choices)<={'complete_model'}:
        rate=_empty_target_before_review(e,p)
        if rate is not None:
            e['target_check']=dict(kind='EMPTY_COMPLIER_GROUP',takeup_by_instrument=[rate,rate],
                source='EXACT_POPULATION_CONDITIONAL_LAW',difference='0')
            message=(f'Participation is {rate} in both groups. Under the stated random assignment '
                     'and no discouragement, nobody participates only because of the invitation. '
                     'The requested group is empty, so its average effect is undefined.' if english else
                     f'两组的总体参加率均为 {rate}。按题中随机分配、邀请不会劝退的设定，'
                     '没有人只因为收到邀请才参加。这个人群的平均效果没有定义。')
            return workflow.stop(r,'UNSUPPORTED','NO_POSITIVE_COMPLIER_MASS_LATE_UNDEFINED',message)
    items=[dict(code='target',label='本次比较的人群和方向',quote=t['description']+event_note),
        dict(code='information',label='总体概率及变量编码',quote='；'.join(info_row['quote'] for info_row in s['information']['evidence']))]
    if 'complete_model' not in requirements:
        items[1]['quote'] += (' This effect uses the stated conditions. The study does not say whether other restrictions exist.'
                              if english else ' 本次按已列条件计算该人群的效果。材料未说明是否还有其他限制。')
    items += [dict(code=k,label=LABELS[k],quote=cs[k]['statement']) for k in required]
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),draft_sha256=r['draft_sha256'])
    sheet['reading_binding']=reader.binding(case,e['reading'])
    choices.worksheet(sheet,pending_choices,e)
    sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
    return workflow.stop(r,'REVIEW_REQUIRED',None,'原问题与概率表已核对，请确认本次采用的科学前提。')

def complete(case,report,review):
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('IV_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading']);a=reader.check_audit(case,s,e['audit'])
    if any(f['verdict']!='MATCH' for f in a['findings']):raise ValueError('IV_SOURCE_NOT_REVIEWED')
    r=plan(case,workflow.base(report,case,s,a));current=r['joint_entry']
    if current.get('intervention_alignment')!=e.get('intervention_alignment'):
        raise ValueError('IV_INTERVENTION_CHANGED')
    if r.get('condition_review')!=report.get('condition_review') or current.get('problem')!=e.get('problem'):raise ValueError('IV_REVIEW_CHANGED')
    if workflow.record_review_decisions(r,review):return r
    prepared,pending=choices.iv_input(current,s,english=case.get('response_language')=='en')
    decision_receipt=choices.receipt(s,prepared,pending,review)
    if decision_receipt:current['research_choice_receipt']=decision_receipt
    if current['problem'].get('version')==sample_contract.VERSION:
        cert=sample_contract.certificate(prepared)
        sample_contract.verify(cert,prepared)
        current.update(completed=True,state=cert['status'],reason_code=None,
            native_result=dict(state=cert['status'],certificate=cert,independent_replay=True),
            message='已核验所采用 IV 模型下的符号公式。尚未代入总体概率或运行样本估计。')
        for k in ('attempts','audit_repairs','gap_reviews'):current[k]=deepcopy(e.get(k,[]))
        r.update(review_record=deepcopy(review),backend_called=True,independent_replay=True,decision='CONDITIONAL_RESULT')
        r['proof']=dict(method=OPERATION,binder=workflow.VERSION,certificate=cert,source_binding=reader.binding(case,s),review_binding=review['binding'])
        return r
    p=native.IVProblem.model_validate(current['problem']);ph=native.digest(p)
    def subreview(codes):return dict(authority=review['authority'],reviewer='homepage researcher',
        evidence='Audited original materials plus explicit current scientific confirmation: '+review['binding'],
        problem_sha256=ph,decisions={k:'ACCEPTED' for k in codes})
    nr=iv_research.submit(p,review=native.IVReview(version=p.version,problem_sha256=ph,
        reading_review=native.IVReadingReview(**subreview(native.READING_DECISIONS)),
        science_review=native.IVScienceReview(**subreview(native.science_decisions(p)))),research_protocol_selected=True)
    verified=nr.get('certificate_replayed',False);state=nr['state'];certificate=None
    if verified:
        # The existing presentation adapter retains the requested subtraction
        # direction; its exact verifier also checks the original IV result.
        from .direct_iv_evidence import conditional_answer
        st=s['study']['value'];t=s['target']['value']
        doc=dict(roles=dict(instrument='Z',treatment='D',outcome='Y'),target=dict(type=t['kind'],treated=t['treated'],reference=t['reference']),
            assumptions=dict(monotonicity='nondecreasing' if p.monotonicity else 'not_imposed'),
            population=st['population'],period=st['period'],outcome_label=st['outcome'])
        answer,ev=conditional_answer(doc,p.observed())
        if answer['status']!=state:raise ValueError('IV_NATIVE_DISPLAY_STATE_MISMATCH')
        certificate=dict(kind=OPERATION,target=t,study=st,answer=answer,native=nr,conditional_evidence=ev)
        if 'outcome_event_code' in st:
            certificate['outcome_indicator']=dict(file_value_for_event=st['outcome_event_code'],event_value=1)
    current.update(completed=True,state=state,reason_code=nr.get('reason_code'),
        native_result=dict(state=state,certificate=certificate,independent_replay=verified),
        message='识别库已核验本次工具变量结果和证书。' if verified else '识别库已返回本题的具体停止原因，未生成可交付结果。')
    for k in ('attempts','audit_repairs','gap_reviews'):current[k]=deepcopy(e.get(k,[]))
    r.update(review_record=deepcopy(review),backend_called=nr['backend_called'],independent_replay=verified,decision='CONDITIONAL_RESULT' if verified else 'WITHHELD')
    if verified:r['proof']=dict(method=OPERATION,binder=workflow.VERSION,certificate=certificate,source_binding=reader.binding(case,s),review_binding=review['binding'])
    return r
