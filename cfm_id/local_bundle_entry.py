"""Audited per-question scopes -> unchanged native local linear composition.

No extraction result is a permission. Shared facts are bound once; each target
keeps its roster, coefficients, source coverage and independently replayed proof.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm import local_bundle_reading as reader
from cfm_id_llm.network_evidence import PERIOD_CODE
from cfm_id_llm.compact_study import digest
from . import joint_natural_entry as flow
from .native_evidence import payload
from .local_observation_contract import canonical_target, target_study, observed_operator, information_basis, bounded_mean_basis
from . import condition_decisions
from . import network_requirement_checks as checks
from .local_observation_contract import assignment_risk_basis

FAMILY = reader.FAMILY
CONDITION_SCOPE_VERSION = condition_decisions.LOCAL_SCOPE_VERSION
SCOPED_REVIEW_VERSIONS = ('local-target-review/1', CONDITION_SCOPE_VERSION)
NAMES = dict(randomization='完整抽签安排与潜在结果独立', consistency='实际结果对应实际完整安排',
    fixed_network='关系在处理前固定', finite_means='所需平均结果存在且有限',
    first_stage_exclusion='第一阶段名额方案不另外影响结果')
_PREMISE_LABELS = {**NAMES, PERIOD_CODE:'其他时期的安排不影响本期结果'}


def condition_scope(records,needed,*,code=None,target_index=None):
    """Use only explicitly adopted complete scopes, without extending them."""
    relevant=[c for c in records if (not c['covered_nodes'] or needed.intersection(c['covered_nodes']))
        and not (c.get('local_scope')=='TARGET_EVENT_MEANS' and c.get('target_indices')
                 and target_index not in c['target_indices'])]
    if any(c['status'] in ('NOT_ADOPTED','CONTRADICTED') for c in relevant):
        return 'UNSUPPORTED','本次不采用或存在冲突，未用另一条采用记录覆盖这一选择。'
    if records and not relevant:
        return 'UNSUPPORTED','已声明范围未覆盖本问对象，未扩大假设。'
    if not records or any(c['status'] in ('UNKNOWN','UNDECIDED') for c in relevant):
        return 'NEEDS_INPUT','请说明本问所需对象是否采用此项前提。可回答采用、不采用或尚未决定。'
    adopted=set().union(*(set(c['covered_nodes']) for c in relevant
        if c['status']=='ADOPTED' and condition_decisions.covers_assignment_scope(c,code,target_index)))
    if needed<=adopted:return 'READY',None
    if any(not c['covered_nodes'] or c['all_assignments'] is None for c in relevant):
        return 'NEEDS_INPUT','请说明这项前提适用于哪些对象和安排。'
    return 'UNSUPPORTED','已声明范围未覆盖本问所需对象和完整安排，未扩大假设。'


def check_weight_table(case,claim):
    """Check cited tabular numbers independently; prose meaning stays audited."""
    from .network_target_scope import weight_sources,table_rows
    cited={x['source_id'].split('#L')[0] for x in claim['evidence']}
    tables=[x for x in weight_sources(case) if x['source_id'] in cited]
    if not tables:return
    if len(tables)!=1:raise ValueError('LOCAL_MULTIPLE_WEIGHT_TABLES_FOR_ONE_TARGET')
    rows=table_rows(tables[0]['text']);header=rows.pop(0)
    ni=header.index('node_id' if 'node_id' in header else '对象编号');wi=1-ni
    if len(header)!=2 or any(len(r)!=2 for r in rows):raise ValueError('LOCAL_WEIGHT_TABLE_SHAPE')
    expected={}
    for row in rows:
        n=row[ni].strip()
        if n in expected:raise ValueError('LOCAL_DUPLICATE_WEIGHT_ROW')
        expected[n]=F(row[wi].strip())
    t=claim['value']
    if t['weights'] is None:return  # The source gap review, not auto-fill, resolves omissions.
    actual={n:F(w) for n,w in t['weights'].items()}
    if ({n:w for n,w in expected.items() if w}!={n:w for n,w in actual.items() if w}
            or any(n not in expected for n in actual)):
        raise ValueError('LOCAL_WEIGHTS_DIFFER_FROM_CITED_TABLE')


from . import comparison_review


def prepare(case, report, call):
    report=deepcopy(report)
    report.pop('local_targets',None)
    report.setdefault('joint_entry',{})['condition_scope_version']=CONDITION_SCOPE_VERSION
    result=flow.prepare(case, report, call, reader_module=reader, planner=plan, gap_resolver=gaps,
                        diagnose_stop=diagnose_sample_stop)
    return comparison_review.attach_choices(case,result) if result else None


def diagnose_sample_stop(case, report):
    e=report['joint_entry']; infos=e['reading']['information']
    # An unresolved choice of intervention need not hide a zero under the
    # verified original draw. This note cannot execute either comparison.
    s=e['reading']
    if (s['family']['value']==FAMILY and len(s['targets'])==1 and not s['remaining']
            and all(c['status'] not in ('NOT_ADOPTED','CONTRADICTED') for c in s['conditions'])):
        claim=s['targets'][0]
        if claim['value']['kind']=='CONTRAST' and claim['value']['remaining_assignment']=='UNKNOWN':
            check_weight_table(case,claim)
            target,_=canonical_target(claim['value'])
            zero=checks.historical_limit(case,s,e['audit'],target,0)
            if zero:
                zero.update(historical_only=True)
                question=checks.impossible_message(case,s,zero)
                e.update(operation=FAMILY, support_check=zero, missing_fields=['targets.0'])
                return flow.stop(report,'NEEDS_INPUT','HISTORICAL_EVENT_IMPOSSIBLE',question,[question])
    if (len(e['reading']['targets'])==1 and any(
            f['verdict']=='NEEDS_CLARIFICATION' for f in e['audit']['findings'])):
        # A request about potential outcomes cannot make an impossible arm possible.
        diagnostic=plan(case,deepcopy(report))
        if diagnostic['joint_entry'].get('reason_code')=='LOCAL_EVENT_IMPOSSIBLE':
            return diagnostic
    if not infos or not all(x['value']['availability']=='FINITE_SAMPLE' for x in infos):return None
    # Never bypass an unresolved information/coverage finding. An unrelated
    # question about design cannot turn this sample into a population source.
    if any(f['verdict']!='MATCH' and (f['field'].startswith('information') or f['field']=='coverage')
           for f in e['audit']['findings']):return None
    r=plan(case,report)
    return r if r['joint_entry'].get('reason_code')=='LOCAL_SAMPLE_ONLY_INFORMATION' else None


def gaps(r):
    e = r['joint_entry']
    if e.get('reason_code')=='LOCAL_ADDITIONAL_RESTRICTIONS':
        from cfm_id_llm.source_gap_review import declaration_gaps
        return declaration_gaps(e['reading'],e['unhandled_declarations'],e['reason_code'])
    out={};reading=e['reading'];questions=r.get('clarification_questions', [])
    for index,key in enumerate(e.get('missing_fields', [])):
        item=dict(candidate=reading, reason_code=e.get('reason_code'),
            proposed_questions=questions[index:index+1])
        if '.conditions.' in key:
            code=key.rsplit('.',1)[-1]
            item['scope_diagnosis']=dict(code=code,
                candidate_conditions=[dict(field=f'conditions.{i}',**c)
                    for i,c in enumerate(reading['conditions']) if c['code']==code],
                instruction='分别核对采用状态、covered_nodes和安排范围all_assignments/local_scope。'
                'ADOPTED不等于范围完整；候选已采用但范围字段漏读时，明确指出具体字段及原文依据。'
                '原文只声明部分对象或局部安排时，不能为通过而扩为全体。')
        if key.startswith('targets.') and key.count('.') == 1 and e.get('parts'):
            part = e['parts'][int(key.split('.')[-1])]
            rule = part.get('comparison')
            if rule and rule['basis'] in comparison_review.AMBIGUOUS:
                item['comparison_gap'] = dict(
                    evidence=rule['evidence'], choices=rule['choices'],
                    instruction='Check which distribution of the other assignments is intended. '
                    'The historical quota and a general request to keep the usual lottery do not '
                    'settle this. Look for an explicit target instruction or later decision.')
        out[key]=item
    return out


def _study_questions(s):
    missing = {}
    net, st = s['network']['value'], s['study']['value']
    d, ex = s['design']['value'], s['exposure']['value']
    nodes = net['nodes']
    if not nodes or net['complete'] is not True or net['undirected'] is None:
        missing['network']='请说明完整研究名单和关系表是否齐全、关系是否为双方关系。'
    if st['regime'] == 'UNKNOWN' or d is None:
        missing['design']='当时怎样决定哪些对象使用？请说明抽签方式及概率或名额。'
    if not all(st[k] for k in ('treatment','outcome','period','fixed_background')) or st['outcome_kind']=='unknown':
        missing['study']='请明确处理含义、结果指标、时期及本次共同背景。'
    if ex['grouping'] in ('UNKNOWN','OTHER'):
        missing['exposure']='同伴状态按哪些关系计算、怎样分组？请说明。'
    return missing


def _sample_only(infos):
    return (bool(infos) and all(x['availability'] == 'FINITE_SAMPLE' for x in infos)
            and not any(observed_operator(x) for x in infos))


def _record_questions(reading, infos, sample_only):
    from cfm_id_llm.observed_records import measurement_question, coverage_question
    missing = {}
    if not infos:missing['information']='本次能使用哪些总体资料，覆盖哪些对象和状态？只有样本也请直接说明。'
    if not sample_only:
        from cfm_id_llm.network_reply_dependencies import open_pairing
        missing.update(open_pairing(reading))
    elif any(x.get('observation') is not None for x in infos):
        for i,info in enumerate(infos):
            obs=info.get('observation') or {}
            if 'treatment_matches_definition' in obs and obs['treatment_matches_definition'] is not True:
                missing[f'information.{i}.observation.treatment_matches_definition']=measurement_question(obs)
            # The wording participates in saved follow-up bindings. Older
            # questions must still reconstruct byte-for-byte on resume.
            coverage=coverage_question(obs)
            if coverage and 'treatment_record' not in obs:
                coverage='请说明记录中是否有完整处理名单，以及所列对象的结果是否都与这轮安排一起记录；有缺测或只记录部分对象也请说明。'
            if coverage:
                missing[f'information.{i}.observation']=coverage
    return missing


def _sources_for(s, i):
    """Keep unknown scope distinct from an explicitly incompatible source."""
    for j,c in enumerate(s['information']):
        indices=c['value'].get('target_indices')
        if indices is None or i in indices:
            yield j,c


def _scope_conflict(case, s, i):
    claims=list(_sources_for(s,i))
    if not claims or not all(c['value']['same_scope'] is False for _,c in claims):
        return None
    return ('None of the supplied sources covers this question’s population, outcome and setting. '
            'The comparison cannot use those records.' if case.get('response_language')=='en'
            else '这问涉及的资料与所问对象、结果或研究背景不符，无法直接用来回答这问。')


def _source_scope_gaps(s, parts):
    """Ask only if a needed target has no other source with a known matching scope."""
    gaps={}
    for i,p in enumerate(parts):
        if p['state']=='UNSUPPORTED':
            continue
        t=p['target']
        candidates=[]
        for j,c in _sources_for(s,i):
            value=c['value']
            if value['operator'] in ('UNKNOWN','OTHER') or value['same_scope'] is False:
                continue
            if (t.get('weights') and not {n for n,w in t['weights'].items() if F(w)}
                    <=set(value['outcome_nodes'])):
                continue
            candidates.append((j,value))
        if not candidates or any(v['same_scope'] is True and (
                not t.get('outcome') or v.get('target_indices') is not None) for _,v in candidates):
            continue
        j,value=candidates[0]
        field='same_scope' if value['same_scope'] is None else 'target_indices'
        gaps[f'information.{j}.{field}']=(
            '请核对资料和问题中的结果指标、对象及统计时段。只追问原文无法确定的那一项。')
    return gaps


def preview_input_gaps(s):
    """Propose only factual gaps visible before audit. Never run a planner here."""
    if (s['family']['value'] != FAMILY or s['study']['value']['regime'] == 'OBSERVATIONAL'
            or s['network']['value']['undirected'] is False
            or any(c['status'] != 'NOT_ADOPTED' for c in s['remaining'])):
        return {}
    proposed = factual_gaps(s)
    # A missing design always requires the separate design-scope ruling.
    # Its resulting question needs evidence that does not exist yet.
    if 'design' in proposed:
        return {}
    return proposed


def factual_gaps(s):
    """Reproduce the source fields a reply may fill, without approving a design."""
    missing = _study_questions(s)
    infos = [x['value'] for x in s['information']]
    missing.update(_record_questions(s, infos, _sample_only(infos)))
    return gaps(dict(joint_entry=dict(reading=s, reason_code='LOCAL_INPUT_REQUIRED',
                                      missing_fields=list(missing)),
                     clarification_questions=list(missing.values())))


def plan(case, r):
    # Older deterministic projections are not authoritative for this audited
    # input contract. Preserve the original draft, not their inferred scopes.
    r.pop('local_targets', None)
    e = r['joint_entry']; s = e['reading']; e['operation'] = FAMILY
    if s['family']['value'] != FAMILY:
        return flow.stop(r, 'UNSUPPORTED', 'LOCAL_BUNDLE_SCOPE', '原问题不属于本入口的同一研究局部均值或比较，未改写问题。')
    st=s['study']['value']; net=s['network']['value']; nodes=net['nodes']
    d=s['design']['value']; ex=s['exposure']['value']; missing={}
    from .point_outcome_domain import validate as validate_domain
    validate_domain(s)
    # Keep standalone calls to plan subject to the same check as flow.base.
    from .network_upload_check import check as check_upload
    check_upload(case, r, s)
    if len(set(nodes)) != len(nodes): raise ValueError('DUPLICATE_NETWORK_NODES')
    if any(len(x)!=2 or x[0]==x[1] or not set(x)<=set(nodes) for x in net['edges']):
        raise ValueError('INVALID_NETWORK_EDGE')
    directed=net['undirected'] is False
    if directed:
        from .directed_local_contract import diagnose
        direction_questions,direction_limit=diagnose(s)
        if direction_limit:return flow.stop(r,'UNSUPPORTED',direction_limit,'当前有向局部入口尚未接入这项设计或暴露，未改用其他目标。')
        if direction_questions:
            e['missing_fields']=['network']
            return flow.stop(r,'NEEDS_INPUT','DIRECTED_REFERENCE_ROLE_REQUIRED','关系方向需要明确，其他已知内容保留。',direction_questions)
    if st['regime'] == 'OBSERVATIONAL':
        return flow.stop(r,'UNSUPPORTED','OBSERVATIONAL_BUNDLE_NOT_CONNECTED','这批问题来自观察性研究；当前多问题入口只复用随机试验的局部方法，未替你采用随机化。')
    missing.update(_study_questions(s))
    active=[c for c in s['remaining'] if c['status']!='NOT_ADOPTED']
    extra=[c for c in s['conditions'] if c['code'] not in _PREMISE_LABELS and c['status'] not in ('NOT_ADOPTED','UNKNOWN')]
    if active or extra:
        e['unhandled_declarations']=active+extra
        return flow.stop(r,'UNSUPPORTED','LOCAL_ADDITIONAL_RESTRICTIONS',
            '本入口尚不能联合核验这些声明：'+'；'.join(c['statement'] for c in active+extra)+'。声明已保留，未删去后继续计算。')
    required=['randomization','consistency','fixed_network','finite_means']
    if any(c['code']==PERIOD_CODE and (c['status']!='UNKNOWN' or c['evidence']) for c in s['conditions']):
        required.append(PERIOD_CODE)
    if d and d['kind']=='two_stage_quota_mixture_binary_v2_7': required.append('first_stage_exclusion')
    cs={k:[c for c in s['conditions'] if c['code']==k] for k in required}
    parts=[];pending={}
    for i,claim in enumerate(s['targets']):
        check_weight_table(case,claim)
        t,normalization=canonical_target(claim['value'])
        p=dict(id=f'q{i+1}',question=t['question'],target=deepcopy(t),state='READY')
        if normalization:p['weight_conversion']=normalization
        parts.append(p)
        def part_stop(state,message):p.update(state=state,message=message)
        # New source reviews preserve unresolved arm components. A known
        # post-treatment selection already rules this method out; do not ask
        # for irrelevant missing components or obscure it under generic OTHER.
        # Historical reports keep their original diagnostic for replay.
        if t['fixed_before_assignment'] is False and e['audit'].get('local_target_event_version'):
            part_stop('UNSUPPORTED','这问按处理后的信息选择对象或权重，当前处理前固定目标的方法不适用。');continue
        comparison = comparison_review.describe(case, r, i)
        if comparison:
            p['comparison'] = comparison
            if comparison['basis']=='SAME_OTHERS':
                part_stop('UNSUPPORTED',comparison['unsupported_message'])
                p['reason_code']='SAME_OTHERS_OUTSIDE_QUOTA_METHOD'
                continue
            if comparison['basis'] in comparison_review.AMBIGUOUS:
                missing[f'targets.{i}'] = comparison['question']
                part_stop('NEEDS_INPUT',comparison['question'])
                continue
        if t['kind']=='OTHER' or t['remaining_assignment']=='OTHER' or t['same_outcome_and_context'] is False:
            part_stop('UNSUPPORTED','这问不属于相同结果、时期和原设计下的局部比较，未改写为其他目标。');continue
        if t['fixed_before_assignment'] is False:
            part_stop('UNSUPPORTED','这问按处理后的信息选择对象或权重，当前处理前固定目标的方法不适用。');continue
        outcome=t.get('outcome')
        if outcome is not None and (not outcome['outcome'] or outcome['outcome_kind']=='unknown'):
            missing[f'targets.{i}.outcome']='第'+str(i+1)+'问关注哪个结果、怎样计量？'
            part_stop('NEEDS_INPUT',missing[f'targets.{i}.outcome']);continue
        if t['kind']=='UNKNOWN' or not t['first'] or (t['kind']=='CONTRAST' and not t['second']):
            missing[f'targets.{i}']='第'+str(i+1)+'问具体比较哪两种本人和同伴状态？';part_stop('NEEDS_INPUT',missing[f'targets.{i}']);continue
        if t['kind']=='MEAN' and t['second'] is not None:raise ValueError('MEAN_HAS_SECOND_ARM')
        pop=t['population']; weights=t['weights']
        if (not pop or weights is None or t['fixed_before_assignment'] is None
                or t['remaining_assignment']=='UNKNOWN' or t['same_outcome_and_context'] is None):
            absent=[]
            if not pop:absent.append('评价哪些对象')
            if weights is None:absent.append('这些对象等权还是按明确权重平均')
            if t['fixed_before_assignment'] is None:absent.append('名单和权重是否在处理前确定')
            if t['remaining_assignment']=='UNKNOWN':absent.append('其余对象是否按原抽签规则在对应条件下平均')
            if t['same_outcome_and_context'] is None:absent.append('是否使用共同的结果和时期')
            message='第'+str(i+1)+'问请说明：'+'；'.join(absent)+'。'
            missing[f'targets.{i}']=message;part_stop('NEEDS_INPUT',message);continue
        if len(set(pop))!=len(pop) or not set(pop)<=set(nodes) or set(weights)!=set(pop):
            raise ValueError('LOCAL_POPULATION_WEIGHT_KEYS:'+str(i+1))
        if any(F(v)<0 for v in weights.values()) or sum(map(F,weights.values()))!=1:
            # This is an invalid source specification, never a normalization.
            missing[f'targets.{i}']='第'+str(i+1)+'问的评价权重需要非负且合计1，请核对原表；系统未自动调整。'
            part_stop('NEEDS_INPUT',missing[f'targets.{i}']);continue
        impossible=checks.impossible_local_event(case,s,e['audit'],t,i)
        if impossible:
            part_stop('UNSUPPORTED',checks.impossible_message(case,s,impossible))
            p.update(reason_code='LOCAL_EVENT_IMPOSSIBLE',support_check=impossible)
            continue
        conflict=_scope_conflict(case,s,i)
        if conflict:
            part_stop('UNSUPPORTED',conflict)
            p.update(reason_code='TARGET_DATA_SCOPE_MISMATCH',
                     excluded_sources=[f'information.{j}' for j,_ in _sources_for(s,i)])
            continue
        scope_checks=[];part_pending={};required_review_codes=[]
        for k in required:
            derived=None
            need=set(nodes) if k in ('randomization','fixed_network','first_stage_exclusion') else {n for n in pop if F(weights[n])}
            state,reason=condition_scope(cs[k],need,code=k,target_index=i)
            if k=='finite_means' and state=='NEEDS_INPUT' and all(c['status'] in ('ADOPTED','UNKNOWN') for c in cs[k]):
                # Bounded potential outcomes imply finite event means. This is
                # a derivation from an audited all-assignment domain, not an
                # expansion of the scope of a separate existence declaration.
                derived=bounded_mean_basis(target_study(s,t),need,
                    count_support=condition_decisions.uses_current_scope(e))
                if derived:
                    state,reason='READY',None
                    if outcome is not None:derived['source']=deepcopy(claim)
                    e.setdefault('derived_conditions',[]).append(dict(code=k,target_index=i,**derived))
            if state=='NEEDS_INPUT':
                scope=condition_decisions.study_scope(target_study(s,t),nodes=[n for n in nodes if n in need],target_indices=[i])
                choice=condition_decisions.proposal(e,k,cs[k],scope)
                if choice:
                    part_pending[k]=choice
                    state,reason='READY',None
            if state=='READY' and derived is None:
                required_review_codes.append(k)
            if state!='READY':
                message=('“'+_PREMISE_LABELS[k]+'”的已声明范围未覆盖本问所需对象和完整安排，未扩大假设。'
                    if reason.startswith('已声明范围') else '“'+_PREMISE_LABELS[k]+'”：'+reason)
                scope_checks.append((k,state,message))
        if e.get('condition_scope_version') in SCOPED_REVIEW_VERSIONS:
            p['required_review_codes']=['targets','information',*required_review_codes]
            if (s.get('outcome_bounds') or {}).get('value'):
                p['required_review_codes'].append('outcome_domain')
        unsupported=[x for x in scope_checks if x[1]=='UNSUPPORTED']
        if unsupported:
            part_stop('UNSUPPORTED',unsupported[0][2])
        else:
            for k,choice in part_pending.items():
                if k not in pending:
                    pending[k]=deepcopy(choice)
                    pending[k]['required_scopes']=[]
                    pending[k].pop('required_scope',None)
                pending[k]['required_scopes'].append(choice['required_scope'])
            for k,state,message in scope_checks:
                missing[f'targets.{i}.conditions.{k}']=message
                part_stop(state,message)
    if e.get('condition_scope_version') in SCOPED_REVIEW_VERSIONS:
        for p in parts:
            if 'required_review_codes' in p:
                # Only a choice explicitly scoped to other questions is
                # irrelevant here. A refusal of a shared, known requirement
                # (including a range-derived fact) must never be ignored.
                p['required_review_codes'] += [k for k in required
                    if k not in pending and k not in p['required_review_codes']]
    e.update(parts=parts,required_conditions=required)
    if parts and all(p.get('reason_code')=='LOCAL_EVENT_IMPOSSIBLE' for p in parts):
        return flow.stop(r,'UNSUPPORTED','LOCAL_EVENT_IMPOSSIBLE',parts[0]['message'])
    if parts and all(p.get('reason_code')=='TARGET_DATA_SCOPE_MISMATCH' for p in parts):
        excluded={field for p in parts for field in p['excluded_sources']}
        e['input_diagnostics']=[dict(field=f'information.{i}',cause='INFORMATION_NOT_SUPPORTED',
            reason=parts[0]['message'],evidence=c['evidence'],question=None)
            for i,c in enumerate(s['information']) if f'information.{i}' in excluded]
        return flow.stop(r,'UNSUPPORTED','TARGET_DATA_SCOPE_MISMATCH',parts[0]['message'])
    infos=[x['value'] for x in s['information']]
    sample_only = _sample_only(infos)
    missing.update(_record_questions(s, infos, sample_only))
    if not sample_only:
        missing.update(_source_scope_gaps(s,parts))
    if sample_only:
        if any(x.get('observation') is not None for x in infos):
            if missing:
                e['missing_fields']=list(missing)
                return flow.stop(r,'NEEDS_INPUT','LOCAL_INPUT_REQUIRED','先核对所记录的变量与问题；不需要提供精确总体数值。',list(missing.values()))
        # This admission contract requires declared population operators.
        # A known lack of them cannot be cured by reconfirming the design,
        # weights or scientific premises. Do not call it nonidentification.
        for p in parts:
            if p['state'] in ('READY','NEEDS_INPUT'):
                p.update(state='UNSUPPORTED',message='材料只有有限样本，本入口尚不能据此核验所需总体信息；未把样本升级为总体。')
        return flow.stop(r,'UNSUPPORTED','LOCAL_SAMPLE_ONLY_INFORMATION',
            '材料已明确只有样本。本入口的总体资料合同尚未满足，不需重复确认已说明的条件；这不是数学不可识别的证明。')
    if missing:
        e['missing_fields']=list(missing)
        return flow.stop(r,'NEEDS_INPUT','LOCAL_INPUT_REQUIRED','有具体缺项，其他问题及资料均已保留。',list(missing.values()))
    if not any(p['state']=='READY' for p in parts):
        if all(p.get('reason_code')=='SAME_OTHERS_OUTSIDE_QUOTA_METHOD' for p in parts):
            return flow.stop(r,'UNSUPPORTED','SAME_OTHERS_OUTSIDE_QUOTA_METHOD',parts[0]['message'])
        return flow.stop(r,'UNSUPPORTED','LOCAL_TARGETS_OUTSIDE_SCOPE','各问的适用边界已分别列出，未生成识别结论。')
    items=[dict(code='targets',label='各问的对象、权重和比较方向',quote='；'.join(p['question'] for p in parts)),
           dict(code='information',label='资料来源与覆盖',quote='；'.join(x['quote'] for c in s['information'] for x in c['evidence']))]
    if (s.get('outcome_bounds') or {}).get('value'):
        items.append(dict(code='outcome_domain',label='结果的取值范围',quote='；'.join(x['quote'] for x in s['outcome_bounds']['evidence'])))
    items += [dict(code=k,label=_PREMISE_LABELS[k],quote='；'.join(
        c['statement'] for c in cs[k] if c['status']=='ADOPTED')+('；所问对象的结果范围有界，因此所需条件均值有限。' if k=='finite_means' and e.get('derived_conditions') else '')) for k in required]
    items=condition_decisions.replace_items(items,pending)
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),draft_sha256=r['draft_sha256'])
    if condition_decisions.enabled(e):sheet['decision_format']=condition_decisions.VERSION
    r['condition_review']=sheet
    bind_review(r)
    return flow.stop(r,'REVIEW_REQUIRED',None,'各问的对象和权重已分别核对；请确认本次采用的研究前提。')


def bind_review(report):
    sheet = report['condition_review']
    sheet.pop('binding', None)
    if 'network_update' in report:
        sheet['network_update_sha256'] = digest(report['network_update'])
    sheet['binding'] = digest([sheet, report['joint_entry']['audit']])


def native_task(s,t,review):
    from pfn_pipeline import identification as native
    from .research_spec_catalog import DESIGN_PROTOCOLS
    d=deepcopy(s['design']['value']);kind=d.pop('kind');net=s['network']['value'];ex=s['exposure']['value']
    protocol=next(p for p in DESIGN_PROTOCOLS if p.native_kind==kind)
    graph=dict(network_id='source-local-'+digest(s['network']),node_ids=net['nodes'],undirected_edges=net['edges'])
    args=dict(node_id=next(n for n in t['population'] if F(t['weights'][n])),
        own_treatment_value=t['first']['own'],exposure_value=t['first']['exposure'],
        source='reviewed_business_source',evidence=review['binding'],admitted=True,
        synthetic=review['authority']=='SYNTHETIC_TEST',
        query_authority='TRUSTED_FIXTURE' if review['authority']=='SYNTHETIC_TEST' else 'HUMAN_CONFIRMED',
        outcome_kind='continuous' if s['study']['value']['outcome_kind']=='count' else s['study']['value']['outcome_kind'],
        exposure_definition='strict_majority' if ex['grouping']=='strict_majority_ties_low' else ex['grouping'],
        core_collaborators=ex['core_collaborators'])
    if kind in ('unequal_probability_fixed_quota_binary_v1','rerandomized_balanced_binary_v1'):
        args['design']=s['design']['value']
    else:
        args.update(d)
        if kind=='two_stage_quota_mixture_binary_v2_7':args['profile_exclusion_admitted']=True
    return getattr(native,protocol.constructor)(graph,**args)


def solve(s,t,review,*,target_index=None):
    if s['network']['value']['undirected'] is False:
        from .directed_local_contract import solve as directed_solve
        return directed_solve(s,t,review,target_index=target_index)
    from pfn_pipeline.identification_batch import identify_randomized_network_batch
    from pfn_pipeline.identification_a4_shadow import declare_a4_source
    from pfn_pipeline.identification_composition import ArmLinearTerm,identify_verified_linear_target,replay_verified_composition
    if review['authority']=='EXTERNAL_RESEARCH_REVIEW':
        if (s['design']['value']['kind']!='heterogeneous_bernoulli_binary_v1'
                or s['exposure']['value']['grouping']!='strict_majority_ties_low'):
            return dict(state='UNSUPPORTED',reason_code='EXTERNAL_EFFECT_DESIGN_NOT_CONNECTED',
                message='已保留真实研究确认；当前真实研究合同尚未开放这项设计与暴露组合。')
    task=native_task(target_study(s,t),t,review)
    batch=identify_randomized_network_batch(task)
    terms=[ArmLinearTerm(n,a['own'],a['exposure'],str(sign*F(w)))
           for n,w in t['weights'].items() if F(w)
           for a,sign in [(t['first'],1)]+([(t['second'],-1)] if t['second'] else [])]
    failures=[]
    for index,claim in enumerate(s['information']):
        info=claim['value']
        if info.get('target_indices') is not None and target_index not in info['target_indices']:
            failures.append('资料'+str(index+1)+'未声明覆盖本问结果');continue
        if t.get('outcome') is not None and info.get('target_indices') is None:
            failures.append('资料'+str(index+1)+'尚未核对本问结果变量');continue
        observed=observed_operator(info)
        if (info['availability']!='SYMBOLIC_POPULATION_OPERATOR' and not observed) or info['same_scope'] is not True:
            failures.append('资料'+str(index+1)+'不是同一研究的总体信息');continue
        risk=assignment_risk_basis(s,claim,t)
        operator=observed or (risk and risk['operator']) or info['operator']
        if operator not in ('NODE_ARM_MEANS','NODE_FULL_LAW','FULL_JOINT_LAW'):
            failures.append('资料'+str(index+1)+'的算子暂未接入');continue
        if review['authority']=='EXTERNAL_RESEARCH_REVIEW':
            nodes=set(s['network']['value']['nodes'])
            full={(n,a,b) for n in nodes for a in (0,1) for b in (0,1)}
            if set(info['outcome_nodes'])!=nodes or (info['operator']=='NODE_ARM_MEANS' and not full<={(c['node'],c['own'],c['exposure']) for c in info['arm_cells']}):
                failures.append('EXTERNAL_EFFECT_FULL_BATCH_INFORMATION_REQUIRED');continue
        source=declare_a4_source(task,source_id='reviewed-local-source-'+str(index),operator=operator,
            provenance=digest(dict(source=claim,observation=information_basis(info),target_outcome=t.get('outcome'))) if observed else digest(risk or claim),
            admission='ADMITTED',availability='SYMBOLIC_POPULATION_OPERATOR' if observed else info['availability'],
            outcome_nodes=tuple(info['outcome_nodes']),node_order=tuple(s['network']['value']['nodes']),
            arm_cells=tuple((c['node'],c['own'],c['exposure']) for c in info['arm_cells']))
        try:
            result=identify_verified_linear_target(batch,source,tuple(terms))
            replay_verified_composition(result)
        except (ValueError,TypeError) as exc:
            failures.append(str(exc));continue
        expected={}
        for term in terms:expected[term.coordinates]=expected.get(term.coordinates,F(0))+term.coefficient
        expected={k:v for k,v in expected.items() if v}
        if {x.coordinates:x.coefficient for x in result.terms}!=expected:raise ValueError('LOCAL_NATIVE_TARGET_CHANGED')
        answer=dict(state='POINT',summary=result.summary(),native_evidence=payload(result),source_index=index,independent_replay=True)
        if observed:answer['information_basis']=information_basis(info)
        if risk:answer['information_basis']=risk
        if t.get('outcome') is not None:answer['outcome']=deepcopy(t['outcome'])
        return answer
    return dict(state='UNSUPPORTED',reason_code='LOCAL_INFORMATION_COVERAGE',message='现有总体资料尚不能覆盖本问所需状态；未用样本或其他问的证书替代。',details=failures)


def complete(case,report,review):
    if 'network_update' in report or 'network_update_sha256' in (report.get('condition_review') or {}):
        from cfm_id_llm.network_clarification import validate
        validate(case, report)
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('LOCAL_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading']);a=reader.check_audit(case,s,e['audit'])
    if any(f['verdict']!='MATCH' for f in a['findings']):raise ValueError('LOCAL_SOURCE_NOT_REVIEWED')
    r=plan(case,flow.base(report,case,s,a));current=r['joint_entry']
    if r.get('condition_review')!=report.get('condition_review'):raise ValueError('LOCAL_REVIEW_CHANGED')
    scoped=current.get('condition_scope_version') in SCOPED_REVIEW_VERSIONS
    if scoped:
        flow.check_review(r['condition_review'],review)
        r['review_record']=deepcopy(review)
        labels={x['code']:x['label'] for x in r['condition_review']['items']}
        for p in current['parts']:
            if p['state']!='READY':continue
            decisions={k:review['decisions'][k] for k in p['required_review_codes']}
            refused=[labels[k] for k,v in decisions.items() if v=='DECLINED']
            unsure=[labels[k] for k,v in decisions.items() if v=='UNSURE']
            p['review_decisions']=decisions
            if refused:
                p.update(state='UNSUPPORTED',reason_code='TARGET_PREMISE_DECLINED',
                    message='本问不采用以下前提：'+'；'.join(refused)+'。未按这些前提计算。')
            elif unsure:
                p.update(state='REVIEW_REQUIRED',reason_code='TARGET_PREMISES_NOT_CONFIRMED',
                    message='本问还需决定：'+'；'.join(unsure)+'。已保存“暂不确定”，未执行本问。')
        if not any(p['state']=='READY' for p in current['parts']):
            if flow.record_review_decisions(r,review):return r
    elif flow.record_review_decisions(r,review):return r
    for index,p in enumerate(current['parts']):
        if p['state']!='READY':continue
        try:p.update(solve(s,p['target'],review,target_index=index))
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:
            p.update(state='UNSUPPORTED',reason_code='LOCAL_NATIVE_REJECTED',message='原方法未核准本问，未换问题或删除对象。',details=[str(exc)])
    complete=all(p['state']=='POINT' for p in current['parts'])
    current.update(completed=True,state='BUNDLE_COMPLETE' if complete else 'BUNDLE_INCOMPLETE',
        message='各问已分别核验。' if complete else '各问的结果和未完成原因分别列出。',
        native_result=dict(parts=deepcopy(current['parts']),independent_replay=complete))
    if scoped:current['pending_review']=any(p['state']=='REVIEW_REQUIRED' for p in current['parts'])
    r.update(review_record=deepcopy(review),backend_called=True,independent_replay=complete,decision='CONDITIONAL_RESULT')
    r['proof']=dict(binder=flow.VERSION,method=FAMILY,source_binding=reader.binding(case,s),
        review_binding=review['binding'],parts=deepcopy(current['parts']))
    return r
