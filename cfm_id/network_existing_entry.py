"""Natural-material adapter for already implemented network policy methods.

No identification algebra lives here. Components are solved and replayed by
the native library before its finite-mixture constructor can receive them.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm import network_existing_reading as reader
from cfm_id_llm import policy_source_gaps
from cfm_id_llm.network_evidence import PERIOD_CODE
from cfm_id_llm.compact_study import digest
from . import joint_natural_entry as workflow
from .native_evidence import payload
from .local_observation_contract import observed_operator,information_basis,bounded_mean_basis,policy_mean_scope
from . import condition_decisions, responsive_policy_bounds as responsive
from . import whole_assignment, policy_requirements
from . import network_mean_outer_entry as mean_outer

FAMILIES=('NETWORK_FINITE_POLICY','NETWORK_OBSERVATIONAL_POLICY')
NAMES={'consistency':'实际结果对应实际完整安排','fixed_network':'使用处理前固定的网络',
    'finite_means':'所需平均结果存在且有限','randomization':'完整抽签安排与潜在结果独立',
    'full_vector_exchangeability':'在固定背景下，整个使用名单与潜在结果可比较',
    'mean_sufficiency':'所有完整安排的平均结果由本人和同伴状态决定',
    'first_stage_exclusion':'第一阶段方案不直接影响结果',
    'selection_on_potential_outcomes_allowed':'允许实际排班与站点在目标时期的潜在产量有关',
    'complete_bounded_model':'除所列信息、结果范围和条件外，本次没有其他限制',
    PERIOD_CODE:'其他时期的安排不影响本期结果'}
NATIVE={'consistency':'consistency','fixed_network':'fixed_pretreatment_network',
    'finite_means':'finite_conditional_first_moments','randomization':'full_vector_randomization',
    'full_vector_exchangeability':'full_vector_conditional_exchangeability',
    'first_stage_exclusion':'first_stage_profile_no_direct_outcome_effect'}


def native_stop_message(answer):
    if answer.reason_code=='OFF_SUPPORT_ALTERNATE_THEOREM':
        return '原安排不会产生本题的一份目标使用名单，当前直接政策公式不能用于它；已保留全部方案，未删除这一项或改算另一政策。这不是已证明不可识别。'
    return '已有方法未核准本题，具体检查记录已保留；这不等于已证明目标不可识别。'


def proposed(case,draft):
    return bool(workflow.route_hints(draft).intersection(FAMILIES))


def prepare(case,report,call):
    return workflow.prepare(case,report,call,reader_module=reader,planner=plan,gap_resolver=gaps,
                            scope_boundary=_policy_boundary,diagnose_stop=whole_assignment.link_boundary)


def _responsive_boundary(case):
    return ('RESPONSIVE_POLICY_NOT_CONNECTED',
        'The plan depends on current conditions. To bound this policy we need its overall plan shares and matching population means for each unit and plan from a randomized study.'
        if case.get('response_language')=='en' else
        '方案随当时情况选择。当前求界方法需要政策下各套方案的总体占比，以及随机试点中各对象在对应方案下的总体均值。')


def _policy_boundary(case,s,a):
    """Diagnose an independently supported exclusion despite a disputed annotation."""
    from cfm_id_llm.source_role_repair import cites, only_statement_errors
    if s['family']['value'] == 'OTHER':
        return whole_assignment.link_limit(case,s,a)
    if (not only_statement_errors(a) or s['family']['value'] not in FAMILIES
            or responsive.supported_source(s)):
        return None
    target=s['target']['value']
    if target['quantity'] not in ('MEAN','DIFFERENCE'):
        return None
    findings={f['field']:f for f in a['findings']}
    for prefix in ('','reference_') if target['quantity']=='DIFFERENCE' else ('',):
        key=prefix+'draw_rule'
        rule=target.get(key) or {}
        finding=findings.get('target.value.'+key) or {}
        if (rule.get('value')=='RESPONSIVE' and len(target.get(prefix+'components') or [])>=2
                and finding.get('verdict')=='MATCH' and cites(rule,finding)):
            reason,message=_responsive_boundary(case)
            note=(' The review also left a statement unclassified. No calculation was made.'
                  if case.get('response_language')=='en' else
                  ' 另有一项说明的归类还未核实，本次未计算。')
            return reason,message+note
    return None


def gaps(r):
    e=r['joint_entry']
    reason=e.get('reason_code')
    if reason in ('UNEXPRESSED_ADDITIONAL_RESTRICTION','UNDECIDED_RESTRICTION'):
        from cfm_id_llm.source_gap_review import declaration_gaps
        return declaration_gaps(e['reading'],e.get('unhandled_declarations',[]),
            reason,r.get('clarification_questions',[]))
    questions=r.get('clarification_questions')
    if not questions:return {}
    fields=e.get('missing_fields',[])
    paired=reason=='NETWORK_INFORMATION_REQUIRED' and len(questions)==len(fields)
    proposed={k:dict(candidate=e['reading'].get(k),reason_code=reason,
        proposed_questions=questions[i:i+1] if paired else questions) for i,k in enumerate(fields)}
    if reason=='TARGET_DATA_SCOPE_REQUIRED':
        return policy_source_gaps.with_plan_gaps(e['reading'],proposed)
    return proposed


def plan(case,r):
    e=r['joint_entry'];s=e['reading'];family=s['family']['value'];e['operation']=family
    if family not in FAMILIES:return workflow.stop(r,'UNSUPPORTED','NETWORK_TARGET_NOT_CONNECTED','原问题不是本入口的完整政策均值，未改写原目标。')
    st=s['study']['value'];net=s['network']['value'];t=s['target']['value'];info=s['information']['value']
    method = policy_requirements.resolve(case,e)
    required = list(method.codes)
    whole = method.randomized_whole
    bounded = method.observational_bounds
    if whole:
        e['operation'] = whole_assignment.OPERATION
    cs={x['code']:x for x in s['conditions']}
    finite=cs.get('finite_means',{})
    scoped=condition_decisions.uses_current_scope(e) and condition_decisions.unasserted(finite)
    mean_nodes=policy_mean_scope(s,e) if scoped else net['nodes']
    finite_basis=(bounded_mean_basis(s,set(mean_nodes),count_support=scoped)
        if finite.get('status')=='UNKNOWN' else None)
    if (not finite_basis and condition_decisions.uses_current_scope(e)
            and finite.get('status')=='UNKNOWN' and 'exact_means' in s):
        from .local_observation_contract import exact_policy_mean_basis
        path='conditions.'+str(s['conditions'].index(finite))
        if (e['audit'].get('network_premises') or {}).get(path)=='NOT_STATED':
            finite_basis=exact_policy_mean_basis(s,set(mean_nodes))
    if finite_basis:e['derived_conditions']=[dict(code='finite_means',**finite_basis)]
    ranges = (s.get('outcome_bounds') or {}).get('value') or {}
    declared = any(row['range_basis'] != 'SAMPLE_EXTREMA' for row in ranges.get('ranges', []))
    if not bounded:
        from .point_outcome_domain import validate as validate_domain
        validate_domain(s)
    if bounded and st['outcome_kind'] != 'binary' and (t['quantity'] == 'DIFFERENCE' or len(t['components']) > 1):
        return workflow.stop(r,'UNSUPPORTED','BOUNDED_FIXED_POLICY_REQUIRED',
                             '本产量界限路线适用于一张固定的完整排班表；已保留所问的政策。')
    from .network_policy_population import contexts,validate as validate_population
    averaging=contexts(s)
    adaptive=responsive.arms(t)
    if adaptive and (t.get('responsive_shares') or {}).get('value')=='SAMPLE_FREQUENCIES':
        # A reviewed sample-only menu is already a decisive stop. Do not
        # reread the entire study to align means that cannot be used here.
        return workflow.stop(r,'UNSUPPORTED','RESPONSIVE_SAMPLE_SHARES_ONLY',
            'The file gives sample frequencies. This calculation requires the overall share of each plan under the proposed policy.'
            if case.get('response_language')=='en' else '表里是样本频率。这种求界方法需要目标政策下各套方案的总体占比。')
    if adaptive and cs.get('mean_sufficiency',{}).get('status')=='ADOPTED':
        return workflow.stop(r,'UNSUPPORTED','RESPONSIVE_SUFFICIENCY_NOT_PROJECTED',
            'This policy calculation cannot yet include the stated equality of means across plans.'
            if case.get('response_language')=='en' else '当前按情况选择方案的计算尚不能纳入跨方案均值相等的条件。')
    if averaging and bounded:return workflow.stop(r,'UNSUPPORTED','BOUNDED_CONTEXT_AVERAGE_NOT_CONNECTED','有限背景的点识别平均已接入；本求界路线尚不能合并这些背景，未将它们视作固定。')
    # An audited table can contain exact values for an unspecified or
    # explicitly different study. Resolve that before substituting any mean.
    # A genuine gap still goes through the independent source-gap review.
    if info['availability']=='SYMBOLIC_POPULATION_OPERATOR' and info['same_scope'] is not True:
        if info['same_scope'] is None:
            e['missing_fields']=['information']
        return workflow.scope_stop(case,r,'information',match_field='same_scope')
    if bounded and not adaptive and mean_outer.bind_observed(e,s):
        # The bounds adapter validates every mean against the intersection
        # of audited ranges and user replies, in the target units. The
        # point-only validator rejects replies even before that check.
        from .network_policy_population import validate_records
        validate_records(s)
    else:
        validate_population(s)
    if method.needs_role_review:
        return workflow.stop(r, 'READING_RECHECK_REQUIRED', 'POLICY_SCOPE_REVIEW_REQUIRED',
            'The review still needs to check whether the study group, plans, assignment frequencies '
            'or outcomes depend on the network. The original materials have been kept.'
            if case.get('response_language')=='en' else
            '还需核对研究对象、比较方案、分配频率和结果是否依赖关系网。已保留原材料。')
    missing={}
    if not st['treatment'] or not st['outcome'] or not st['period'] or not st['fixed_background'] or st['outcome_kind']=='unknown':
        missing['study']='请说明处理含义、结果、评价时期，以及本题固定的处理前背景。'
    if method.uses_links:
        boundary=workflow.directed_network_stop(r,net)
        if boundary is not None:return boundary
        if not net['nodes'] or net['complete'] is not True or net['undirected'] is not True:
            missing['network']='关系表是否列全了本次对象之间的无向关系？'
    elif not net['nodes']:
        missing['network']='Which units belong to the study?' if case.get('response_language')=='en' else '研究的完整名单有哪些对象？'
    experimental=family=='NETWORK_FINITE_POLICY'
    if st['regime']=='UNKNOWN':
        missing['study']=('How were assignments made in the original study?'
            if case.get('response_language')=='en' else '原研究中，参与对象的安排是怎样决定的？')
    elif st['regime']!=('EXPERIMENTAL' if experimental else 'OBSERVATIONAL'):
        return workflow.stop(r,'UNSUPPORTED','ASSIGNMENT_REGIME_MISMATCH','原材料的安排产生方式与本入口不一致，未把观察资料改成随机试验。')
    if experimental and (not s['design'] or not s['design']['value']):missing['design']='过去试点怎样抽签，概率或名额是多少？'
    if not experimental and s['design'] and s['design']['value'] is not None:
        return workflow.stop(r,'UNSUPPORTED','OBSERVATIONAL_RANDOM_DESIGN_CONFLICT','观察性研究同时填写了实验抽签规则，需要重新核对安排的来源。')
    if t['quantity'] not in ('MEAN','DIFFERENCE'):return workflow.stop(r,'UNSUPPORTED','POLICY_FUNCTIONAL_NOT_CONNECTED','此入口核验完整政策的均值和两端均值差；未改写其他目标。')
    if t['quantity']=='MEAN' and t.get('reference_components'):raise ValueError('MEAN_HAS_UNDECLARED_SECOND_TARGET')
    draw_sources=[]
    if t.get('responsive_shares') and not adaptive:
        raise ValueError('RESPONSIVE_SHARES_WITHOUT_RESPONSIVE_RULE')
    for prefix in ('','reference_'):
        rule=t.get(prefix+'draw_rule')
        if rule is None:continue
        if len(t.get(prefix+'components') or [])<2:
            raise ValueError('POLICY_DRAW_MIXTURE_REQUIRED')
        if rule['value']=='RESPONSIVE':
            if not responsive.supported_source(s):
                return workflow.stop(r,'UNSUPPORTED',*_responsive_boundary(case))
            shares=t.get('responsive_shares') or {}
            if (shares.get('value')!='POLICY_MARGINALS' or t['distribution_complete'] is not True
                    or any(row['probability'] is None and not row.get('probability_bounds')
                           for row in t[prefix+'components'])):
                missing['target']=('What share of the time does the proposed policy use each plan overall? Please include every plan.'
                    if case.get('response_language')=='en' else '按准备采用的规则，每套方案总体上各占多少？请包括全部方案。')
            draw_sources.extend(x['quote'] for x in shares.get('evidence',[]))
        if rule['value']=='UNRESOLVED':
            missing['target']=('How is the plan selected? Do the stated probabilities change with circumstances?'
                if case.get('response_language')=='en' else '方案是怎样选定的？列出的概率会随实际情况变化吗？')
        draw_sources.extend(x['quote'] for x in rule['evidence'])
    if t['quantity']=='DIFFERENCE' and not t.get('reference_components'):missing['target']='第二端要比较哪份完整安排或哪些随机方案？'
    if not t['components'] or not t['weights']:
        missing['target']='请说明完整的使用方案、方案选择概率和参与平均的对象。'
    if policy_source_gaps.missing_shares(t):
        missing.setdefault('target','What chance does each plan have in the proposed draw?'
            if case.get('response_language')=='en' else '新方案抽签时，每种安排各有多大机会被选中？')
    observed=observed_operator(info) if experimental else None
    if experimental and info['availability']=='FINITE_SAMPLE' and not observed:
        obs=info.get('observation') or {}
        if any(obs.get(k) is False for k in ('complete_assignment_recorded','outcomes_with_assignment','complete_outcome_recording')):
            return workflow.stop(r,'UNSUPPORTED','OBSERVATION_SCOPE_NOT_CONNECTED',
                '已读到本题有未记录的处理或结果。当前完整观测分布接口不能直接使用这份记录；未把缺测对象视为已观测。')
        from cfm_id_llm.observed_records import measurement_question, coverage_question
        record_questions=[coverage_question(obs)]
        if obs.get('treatment_matches_definition') is not True:
            record_questions.append(measurement_question(obs))
        if info['same_scope'] is not True or info['complete'] is not True:
            record_questions.append('这份记录覆盖本次研究的哪些对象和安排？')
        missing['information']=''.join(q for q in record_questions if q)
    if (info['availability']!='SYMBOLIC_POPULATION_OPERATOR' and not observed) or info['same_scope'] is not True or info['complete'] is not True:
        missing.setdefault('information','现有资料覆盖哪些对象和安排，是总体信息还是有限样本？')
    operators=('NODE_FULL_LAW','FULL_JOINT_LAW','ASSIGNMENT_NODE_MEANS','NODE_SIGNATURE_MEANS') if experimental else ('OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS',)
    if (observed or info['operator']) not in operators:
        if info['operator']=='UNKNOWN':missing['information']='现有资料提供哪些总体分布或条件平均数？'
        elif info['operator']!='FINITE_SAMPLE':return workflow.stop(r,'UNSUPPORTED','POPULATION_OPERATOR_NOT_CONNECTED','已有总体信息的形式尚未接入本政策方法，未丢弃或改写资料。')
    if not experimental and not info['assignment_masses'] and not averaging:
        missing['information']='请提供完整使用名单的实际总体概率及对应条件均值的覆盖说明；边际使用比例不能代替联合分配律。'
    pending={}
    period=cs.get(PERIOD_CODE)
    if (experimental and period and period['status']=='ADOPTED'
            and st.get('period') and period.get('evidence')):
        required.append(PERIOD_CODE)
    for code in required:
        if code=='finite_means' and finite_basis:continue
        if code=='selection_on_potential_outcomes_allowed' and code not in cs:
            missing['conditions']='本研究是否允许实际排班与站点在目标时期原本能达到的产量有关？'
            continue
        if code=='complete_bounded_model' and code not in cs:
            missing['conditions']='除已列资料、结果范围和采用条件外，本题还有其他限制吗？'
            continue
        if code not in cs:raise ValueError('REQUIRED_CONDITION_READING_OMITTED:'+code)
        if cs[code]['status'] in ('NOT_ADOPTED','CONTRADICTED'):
            return workflow.stop(r,'UNSUPPORTED','REQUIRED_PREMISE_NOT_ADOPTED','本研究不采用所需前提：'+NAMES[code]+'；未替你批准。')
        if cs[code]['status']!='ADOPTED':
            needed=mean_nodes if code=='finite_means' else None
            choice=condition_decisions.proposal(e,code,[cs[code]],condition_decisions.study_scope(s,nodes=needed)) if not bounded else None
            if choice:pending[code]=choice
            else:missing['conditions']='本次是否采用以下前提：'+'；'.join(NAMES[k] for k in required if cs.get(k,{}).get('status')!='ADOPTED' and not (k=='finite_means' and finite_basis))+'？'
    optional=cs.get('mean_sufficiency')
    # An unused standard premise left UNKNOWN is not a new scientific claim.
    # Keep it in the reading, but do not turn a questionnaire slot into a user
    # obligation. Explicit pending/declined/adopted claims keep their meaning;
    # unknown restrictions in remaining are still asked about.
    extras=[c for c in s['conditions'] if c['code'] not in required and c['code']!='mean_sufficiency'
        and not (not method.uses_links and c['code']=='fixed_network')
        and not (experimental and c['code']=='complete_bounded_model')
        and not (bounded and c['code']==mean_outer.POLICY_CODE and mean_outer.selected(e,s))
        and not (c['status']=='UNKNOWN' and c['code'] in NAMES)]+s['remaining']
    if optional and optional['status']=='CONTRADICTED':extras.append(optional)
    # A pending optional premise does not restrict the model. Full-assignment
    # identification can run without it; the signature-only branch below asks
    # for it when needed. Keep the source declaration unchanged in all cases.
    if experimental and info['operator']=='NODE_SIGNATURE_MEANS' and (not optional or optional['status']!='ADOPTED'):
        if optional and optional['status']=='NOT_ADOPTED':
            return workflow.stop(r,'UNSUPPORTED','SIGNATURE_SUFFICIENCY_NOT_ADOPTED',
                '本题只有按本人和同伴状态汇总的总体均值，但明确不采用相应的均值充分性；不能据此外推完整政策，未替你采用该前提。')
        missing['conditions']='仅有本人和同伴状态的汇总均值。本次是否采用：对同一个对象，所有完整安排下本人状态和同伴状态相同，其平均结果也相同？'
    if any(c['status'] in ('UNDECIDED','UNKNOWN') for c in extras):
        e['unhandled_declarations']=deepcopy([c for c in extras if c['status'] in ('UNDECIDED','UNKNOWN')])
        return workflow.stop(r,'NEEDS_INPUT','UNDECIDED_RESTRICTION','还有尚未决定的条件，已保留。',
            ['这项条件本次采用、不采用还是尚未决定？ '+c['statement'] for c in extras if c['status'] in ('UNDECIDED','UNKNOWN')])
    blocked=[c for c in extras if c['status'] in ('ADOPTED','CONTRADICTED')]
    if blocked:
        e['unhandled_declarations']=deepcopy(blocked)
        return workflow.stop(r,'UNSUPPORTED','UNEXPRESSED_ADDITIONAL_RESTRICTION',
            '读取结果中以下声明尚未接入本政策方法：'+'；'.join(c['statement'] for c in blocked[:3])+
            '。原声明已保留，未忽略它们继续计算；可在读取记录中核对是否与原文含义一致。')
    if missing:
        e['missing_fields']=list(missing)
        return workflow.stop(r,'NEEDS_INPUT','NETWORK_INFORMATION_REQUIRED','有具体研究信息需要核对。',list(missing.values()))
    nodes=set(net['nodes'])
    if len(nodes)!=len(net['nodes']) or any(len(edge)!=2 or not set(edge)<=nodes or edge[0]==edge[1] for edge in net['edges']):raise ValueError('INVALID_NETWORK_ROSTER_OR_EDGES')
    if set(t['weights'])!=nodes or any(F(v)<0 for v in t['weights'].values()) or sum(map(F,t['weights'].values()))!=1:raise ValueError('COMPLETE_NORMALIZED_TARGET_WEIGHTS_REQUIRED')
    def assignment(z):
        if set(z)!=nodes or any(type(a) is not int or a not in (0,1) for a in z.values()):raise ValueError('COMPLETE_BINARY_POLICY_REQUIRED')
    sides=[t['components']]+([t['reference_components']] if t['quantity']=='DIFFERENCE' else [])
    for side in sides:
        for c in side:assignment(c['assignment'])
        if any(c.get('probability_bounds') is not None for c in side):
            from .policy_choice_range import check_side
            check_side(side)
            if t['distribution_complete'] is not True:raise ValueError('FINITE_POLICY_DISTRIBUTION_COMPLETENESS_REQUIRED')
            continue
        if len(side)>1 or side[0]['probability'] is not None:
            if any(c['probability'] is None or F(c['probability'])<=0 for c in side):raise ValueError('FINITE_POLICY_PROBABILITIES_REQUIRED')
            if sum(F(c['probability']) for c in side)!=1:raise ValueError('FINITE_POLICY_PROBABILITIES_NOT_NORMALIZED')
            if t['distribution_complete'] is not True:raise ValueError('FINITE_POLICY_DISTRIBUTION_COMPLETENESS_REQUIRED')
    if not experimental:
        laws=[x['assignment_masses'] for x in averaging['strata']] if averaging else [info['assignment_masses']]
        for law in laws:
            for row in law:assignment(row['assignment'])
            if any(F(row['probability'])<=0 for row in law) or sum(F(row['probability']) for row in law)!=1:raise ValueError('COMPLETE_OBSERVATIONAL_LAW_REQUIRED')
        if info['assignment_cells']:
            # Some readers repeat the same conditional-mean scope here.
            # Accept only an exact duplicate of the already audited law,
            # never extra or missing cells; retain both source-bound fields.
            def key(z):return tuple(z[n] for n in net['nodes'])
            for z in info['assignment_cells']:assignment(z)
            cells=[key(z) for z in info['assignment_cells']]
            if len(cells)!=len(set(cells)) or set(cells)!={key(row['assignment']) for row in info['assignment_masses']}:
                raise ValueError('OBSERVATIONAL_MEAN_SCOPE_DISAGREES_WITH_LAW')
    for cell in info['assignment_cells']:assignment(cell)
    if not set(info['outcome_nodes'])<=nodes:raise ValueError('OUTCOME_NODES_NOT_IN_STUDY')
    signature_cells=info.get('signature_cells',[])
    if info['operator']=='NODE_SIGNATURE_MEANS':
        cells=[(c['node'],c['own'],c['exposure']) for c in signature_cells]
        if not cells or len(cells)!=len(set(cells)) or not {c[0] for c in cells}<=set(info['outcome_nodes']):
            raise ValueError('EXPLICIT_SIGNATURE_MEAN_COVERAGE_REQUIRED')
        if info['assignment_cells']:raise ValueError('SIGNATURE_MEANS_HAVE_ASSIGNMENT_CELLS')
    elif signature_cells:raise ValueError('SIGNATURE_CELLS_REQUIRE_SIGNATURE_OPERATOR')
    if optional and optional['status']=='ADOPTED':
        if bounded:
            return workflow.stop(r,'UNSUPPORTED','BOUNDED_EXPOSURE_RESTRICTION_NOT_PROJECTED',
                '已保留采用的均值充分性。当前观察性界限转换尚不能一起表达它，未忽略此条件求界。')
        if not s['exposure'] or s['exposure']['value']['grouping'] in ('OTHER','UNKNOWN'):
            e['missing_fields']=['exposure'];return workflow.stop(r,'NEEDS_INPUT','NETWORK_INFORMATION_REQUIRED','均值充分性的同伴状态尚未明确。',['本次均值充分性采用哪种同伴状态？'])
        scope=(s.get('mean_sufficiency_scope') or {}).get('value')
        if not scope or scope['scope']=='UNKNOWN':
            e['missing_fields']=['mean_sufficiency_scope']
            return workflow.stop(r,'NEEDS_INPUT','SUFFICIENCY_SCOPE_REQUIRED','这项假设的适用范围尚未明确。',
                ['相同本人和同伴状态对应相同平均结果，这项假设适用于哪些对象？是所有可能的使用名单，还是仅列出的几份？'])
        covered=scope['covered_nodes']
        if len(set(covered))!=len(covered) or not set(covered)<=nodes:raise ValueError('INVALID_SUFFICIENCY_NODE_SCOPE')
        for z in scope['assignments']:assignment(z)
        if scope['scope']=='ALL_BINARY_ASSIGNMENTS' and scope['assignments']:raise ValueError('CONFLICTING_SUFFICIENCY_ASSIGNMENT_SCOPE')
        if scope['scope']!='ALL_BINARY_ASSIGNMENTS':
            return workflow.stop(r,'UNSUPPORTED','SUFFICIENCY_ASSIGNMENT_SCOPE_NOT_CONNECTED',
                '本次假设只覆盖所列使用名单；现有签名政策方法要求覆盖所有可能名单，未扩大原假设。')
        from .method_preparation import signature_scope_covers_target
        target_nodes=[n for n in net['nodes'] if F(t['weights'][n])>0]
        if not signature_scope_covers_target(scope['scope'],covered,target_nodes):
            e['uncovered_nodes']=[n for n in target_nodes if n not in covered]
            return workflow.stop(r,'UNSUPPORTED','SUFFICIENCY_NODE_COVERAGE_INCOMPLETE',
                '该假设未覆盖本题参与平均的对象：'+'、'.join(e['uncovered_nodes'])+'。未将其他对象的假设扩大到这些对象。')
        required.append('mean_sufficiency')
    e['required_conditions']=required
    from . import randomized_policy_bounds as policy_bounds
    if whole:
        try:
            e['problem'] = whole_assignment.prepare(case, e)
        except ValueError as exc:
            messages = {
                'WHOLE_PLAN_NO_SUPPORT': ('The original draw cannot produce one of the requested plans.',
                                          '至少有一种目标安排不可能被原抽签选中。'),
                'WHOLE_PLAN_MEAN_UNAVAILABLE': ('The supplied means do not cover all requested plans.',
                                                '已有均值没有覆盖全部目标安排。'),
                'WHOLE_PLAN_OUTCOME_SCOPE': ('The data do not cover all required outcomes for the draw.',
                                             '资料没有覆盖抽签安排下所需的全部结果。'),
                'WHOLE_PLAN_SOURCE_CELLS': ('The declared outcome information conflicts with the assignment law.',
                                            '所列结果资料与原抽签规则不符。'),
            }
            if str(exc) not in messages:
                raise
            return workflow.stop(r, 'UNSUPPORTED', str(exc), messages[str(exc)][0 if case.get('response_language')=='en' else 1])
    elif adaptive:
        reason=responsive.attach(case,e)
        if reason:
            return workflow.stop(r,'UNSUPPORTED',reason,
                'This method needs one policy with known overall shares, bounded outcomes and matching population means for every relevant plan and unit.'
                if case.get('response_language')=='en' else '当前方法需要一套按实际情况选择的政策、已知方案占比、有界结果和各相关对象在相应方案下的总体均值。')
    elif policy_bounds.selected(s):
        closure=cs.get(policy_bounds.CLOSURE)
        english=case.get('response_language')=='en'
        if mean_outer.selected(e,s):
            # All scientific premises, unknown extras and explicit exclusions
            # have passed their own gates above. Only sharpness is pending.
            e['bound_scope']=mean_outer.scope(s)
        elif not closure or closure['status'] in ('UNKNOWN','UNDECIDED'):
            return workflow.stop(r,'NEEDS_INPUT','POLICY_BOUND_MODEL_SCOPE_REQUIRED',
                'The trial could not assign every plan in this comparison. Other restrictions could narrow the range.'
                if english else '试点的分配规则无法产生要比较的全部方案。其他限制可能会缩小结果范围。',
                ['Do any other rules limit the outcomes under these plans? If so, describe them. You can also say none or unsure.'
                 if english else '除了材料里已经写明的限制，各方案下的结果还要满足什么条件？也可以回答“没有”或“不确定”。'])
        elif closure['status']!='ADOPTED':
            return workflow.stop(r,'UNSUPPORTED','POLICY_BOUND_MODEL_NOT_COMPLETE',
                'The stated restrictions are incomplete or disputed. The tightest range cannot be verified.'
                if english else '现有材料中的限制尚未列全或存在分歧，无法核验最紧界限。')
        else:
            required.append(policy_bounds.CLOSURE)
        try:e['problem'],e['projection']=policy_bounds.project(case,s)
        except (ValueError,ArithmeticError) as exc:
            return workflow.stop(r,'UNSUPPORTED',str(exc),'完整材料已保留，当前完整安排求界转换尚不能处理：'+str(exc))
    if bounded:
        from .observational_policy_bounds import plan_validated
        if any(c.get('probability_bounds') is not None for side in sides for c in side):
            return workflow.stop(r,'UNSUPPORTED','OBSERVATIONAL_BOUND_POLICY_SHARES_REQUIRED',
                'These bounds need the probability of each plan under the proposed policy.'
                if case.get('response_language')=='en' else '当前求界方法要求给出目标政策中各方案的概率。')
        return plan_validated(case,r)
    target_quote='\n'.join(dict.fromkeys([t['description'],*draw_sources]))
    items=[dict(code='target',label='本次问题与方案概率',quote=target_quote),
        dict(code='information',label='资料覆盖与实际安排',quote='；'.join(x['quote'] for x in s['information']['evidence']))]
    if adaptive:items.append(responsive.review_item(case,e['projection']))
    if 'bound_scope' in e:items.append(mean_outer.policy_item(case.get('response_language')=='en'))
    if whole:items.insert(1,whole_assignment.review_item(case.get('response_language')=='en'))
    for key,label in (('outcome_bounds','结果的取值范围'),('averaging','共同背景的总体平均'),('exact_means','精确总体均值资料')):
        if (s.get(key) or {}).get('value') is not None:
            items.append(dict(code=key,label=label,quote='；'.join(x['quote'] for x in s[key]['evidence'])))
    finite_quote='所问对象的结果按定义有界，因此所需均值有限。'
    if finite_basis and finite_basis['rule']=='EXACT_MEANS_COVER_DESIGN_AND_TARGET':
        finite_quote=('The supplied population means are finite for every required unit and plan.'
            if case.get('response_language')=='en' else '已给出各评价对象在所需安排下的有限总体均值。')
    items += [dict(code=k,label=NAMES[k],quote=finite_quote if k=='finite_means' and finite_basis else cs[k]['statement']) for k in required]
    items=condition_decisions.replace_items(items,pending)
    sheet=dict(kind='joint_natural',items=items,case_sha256=digest(case),reading_binding=reader.binding(case,s),draft_sha256=r['draft_sha256'])
    if e.get('problem'):sheet['problem_sha256']=digest(e['problem'])
    if 'bound_scope' in e:sheet['bound_scope_sha256']=digest(e['bound_scope'])
    if condition_decisions.enabled(e):sheet['decision_format']=condition_decisions.VERSION
    sheet['binding']=digest([sheet.copy(),e['audit']]);r['condition_review']=sheet
    return workflow.stop(r,'REVIEW_REQUIRED',None,'原文与资料已核对。请确认本次问题及所列科学前提。')


def _execute(s,review,*,reviewed_entry=None):
    from pfn_pipeline import identification_business as core
    from pfn_pipeline._internal.identification.schemas import Assumption
    from pfn_pipeline.network_inquiry_shadow import declare_network_study,fixed_policy_target_from_context,declare_network_a4_source
    st=s['study']['value'];net=s['network']['value'];t=s['target']['value'];info=s['information']['value']
    experimental=s['family']['value']=='NETWORK_FINITE_POLICY';nodes=tuple(net['nodes']);cs={c['code']:c for c in s['conditions']}
    observed=observed_operator(info) if experimental else None
    if observed:
        info=deepcopy(info)
        info.update(operator=observed,availability='SYMBOLIC_POPULATION_OPERATOR')
    provenance='source audited and explicitly confirmed; review='+review['binding']
    study=declare_network_study(network_id='source_'+digest(net),node_order=nodes,
        undirected_edges=tuple(tuple(e) for e in net['edges']),treatment_variable=st['treatment'],
        outcome_variable=st['outcome'],outcome_kind='continuous' if st['outcome_kind']=='count' else st['outcome_kind'],
        context_reference=st['fixed_background']+'；时期：'+st['period'],observation_regime='experimental' if experimental else 'observational',
        assignment_design=s['design']['value'] if experimental else None,protocol_provenance=provenance,
        network_provenance=provenance,graph_timing_claim='DECLARED_PRETREATMENT_FIXED')
    def assumption(code):
        derived=None
        if code=='finite_means' and cs[code]['status']=='UNKNOWN':
            # Use the proof already rebuilt by plan() from this exact source.
            # Do not expand a subgroup's bound to zero-weight bystanders.
            if reviewed_entry is not None:
                derived=next(({k:v for k,v in row.items() if k!='code'}
                     for row in reviewed_entry.get('derived_conditions',[]) if row['code']==code),None)
            else:
                derived=bounded_mean_basis(s,set(nodes))
        return Assumption(name=NATIVE.get(code,code),source='human_confirmation' if review['authority']=='EXTERNAL_RESEARCH_REVIEW' else 'demo_specification',confirmed=True,status='ADMITTED',
            evidence=[provenance,*([str(derived)] if derived else [cs[code]['statement'],*[x['quote'] for x in cs[code]['evidence']]])])
    required=policy_requirements.point_codes(s)
    if reviewed_entry is not None and not set(required)<=set(reviewed_entry['required_conditions']):
        raise ValueError('NATIVE_POLICY_PREMISE_NOT_REVIEWED')
    # Keep the native certificate order. The design precedes any stage assumption.
    assumptions=tuple(assumption(k) for k in required if k!='first_stage_exclusion')
    if experimental:
        assumptions+=(Assumption(name='known_assignment_law',source='human_confirmation' if review['authority']=='EXTERNAL_RESEARCH_REVIEW' else 'demo_specification',confirmed=True,status='ADMITTED',evidence=[provenance,*[x['quote'] for x in s['design']['evidence']]]),)
        if 'first_stage_exclusion' in required:assumptions+=(assumption('first_stage_exclusion'),)
    def target(component):
        return fixed_policy_target_from_context(study,tuple(component['assignment'][n] for n in nodes),
            unit_weights=tuple(t['weights'][n] for n in nodes),authority='HUMAN_CONFIRMED' if review['authority']=='EXTERNAL_RESEARCH_REVIEW' else 'TRUSTED_FIXTURE')
    common=dict(source_id='source_'+digest(info),provenance=provenance,admission='ADMITTED',
        availability=info['availability'],outcome_nodes=tuple(info['outcome_nodes']))
    inputs=[];attempts=[]
    def solve(q):
        before=digest(payload(q));answer=core.identify_network_business_query(q)
        if digest(payload(q))!=before:raise ValueError('NATIVE_INPUT_MUTATED')
        if answer.status=='POINT' and not core.replay_verified_business_outcome(answer):raise ValueError('NATIVE_REPLAY_FAILED')
        inputs.append(payload(q));attempts.append(answer.summary());return answer
    signature=sufficiency=None
    if cs.get('mean_sufficiency',{}).get('status')=='ADOPTED':
        from pfn_pipeline.identification_policy_r2 import declare_policy_signature,admit_mean_signature_sufficiency
        signature=declare_policy_signature(study,**s['exposure']['value'])
        declaration=Assumption(name='mean_signature_sufficiency',source='human_confirmation' if review['authority']=='EXTERNAL_RESEARCH_REVIEW' else 'demo_specification',confirmed=True,status='ADMITTED',evidence=[provenance,cs['mean_sufficiency']['statement']])
        scope=s['mean_sufficiency_scope']['value']
        from .method_preparation import signature_scope_covers_target
        if (not signature_scope_covers_target(scope['scope'],scope['covered_nodes'],[n for n in nodes if F(t['weights'][n])>0])
                or not set(scope['covered_nodes'])<=set(nodes)):
            raise ValueError('SUFFICIENCY_SCOPE_NOT_ESTABLISHED')
        sufficiency=admit_mean_signature_sufficiency(study,signature,covered_nodes=tuple(scope['covered_nodes']),assumption=declaration)
    if experimental:
        sources=()
        if info['operator']!='NODE_SIGNATURE_MEANS':
            sources=(declare_network_a4_source(study,**common,operator=info['operator'],
                assignment_cells=tuple(tuple(z[n] for n in nodes) for z in info['assignment_cells'])),)
        signature_sources=()
        if signature is not None and info['operator'] in ('NODE_SIGNATURE_MEANS','NODE_FULL_LAW','FULL_JOINT_LAW'):
            from pfn_pipeline.identification_policy_r2 import declare_signature_population_source
            signature_sources=(declare_signature_population_source(study,signature,**common,operator=info['operator'],
                signature_cells=tuple((c['node'],c['own'],c['exposure']) for c in info.get('signature_cells',[]))),)
        components=[]
        for component in t['components']:
            q=core.FixedPolicyInquiryV21(study,target(component),assumptions,sources,signature,sufficiency,signature_sources);answer=solve(q)
            if answer.status!='POINT':return answer,inputs,attempts
            r=answer.result
            expected_sources=q.r2_sources if answer.route=='R2_MEAN_SIGNATURE' else q.r1b_sources
            if r.study!=q.study or r.target!=q.target or r.sources!=expected_sources or r.assumptions!=q.assumptions:raise ValueError('COMPONENT_INPUT_MISMATCH')
            components.append(r)
        if len(components)==1:return answer,inputs,attempts
        q=core.FinitePolicyInquiryV21(tuple(components),tuple(c['probability'] for c in t['components']))
    else:
        from pfn_pipeline.identification_observational_r3 import declare_observational_population_v23
        source=declare_observational_population_v23(study,**common,
            assignment_masses=tuple((tuple(row['assignment'][n] for n in nodes),row['probability']) for row in info['assignment_masses']))
        q=core.ObservationalPolicyInquiryV23(study,target(t['components'][0]),source,assumptions,signature,sufficiency)
    answer=solve(q)
    if answer.status=='POINT' and experimental:
        expected=sorted((tuple(v.target.policy_assignment),F(p)) for v,p in zip(q.components,q.policy_probabilities))
        actual=sorted((tuple(v.target.policy_assignment),F(p)) for v,p in zip(answer.result.components,answer.result.policy_probabilities))
        if expected!=actual:raise ValueError('FINITE_POLICY_INPUT_MISMATCH')
    if answer.status=='POINT' and not experimental:
        for key in ('study','target','source','assumptions'):
            if getattr(answer.result,key)!=getattr(q,key):raise ValueError('OBSERVATIONAL_INPUT_MISMATCH:'+key)
    return answer,inputs,attempts


def complete(case,report,review):
    e=report['joint_entry']
    if e['case_sha256']!=digest(case) or report['draft_sha256']!=digest(report['draft']):raise ValueError('NETWORK_SOURCE_CHANGED')
    s=reader.inspect(case,e['reading'])
    # Adaptive plans require design, coverage and information checks on replay too.
    if responsive.arms(s['target']['value']):
        a=reader.check_bound_policy(case,s,report,review)
    elif 'bound_scope' in e:
        # No version of this policy route predates the independent scope audit.
        a=reader.check_audit_current(case,s,e['audit'])
    else:
        a=reader.check_audit(case,s,e['audit'])
    if any(f['verdict']!='MATCH' for f in a['findings']):raise ValueError('NETWORK_SOURCE_NOT_REVIEWED')
    r=plan(case,workflow.base(report,case,s,a));current=r['joint_entry']
    if current.get('bound_scope')!=e.get('bound_scope'):raise ValueError('POLICY_BOUND_SCOPE_CHANGED')
    if r.get('condition_review')!=report.get('condition_review'):raise ValueError('NETWORK_REVIEW_CHANGED')
    if whole_assignment.OPERATION in (current.get('operation'), e.get('operation')):
        if (current['operation'] != e['operation'] or not current.get('problem')
                or not r.get('condition_review') or current['problem'] != e.get('problem')):
            raise ValueError('WHOLE_PLAN_REVIEW_CHANGED')
        if workflow.record_review_decisions(r, review):
            return r
        for key in ('attempts','audit_repairs','reading_repairs','gap_reviews','semantic_repairs'):
            if key in e:current[key]=deepcopy(e[key])
        return whole_assignment.complete(r, review, workflow.VERSION)
    if responsive.OPERATION in (current.get('operation'),e.get('operation')):
        if (current.get('operation')!=e.get('operation') or not r.get('condition_review')
                or current.get('problem')!=e.get('problem') or current.get('projection')!=e.get('projection')):
            raise ValueError('RESPONSIVE_POLICY_REVIEW_CHANGED')
    if workflow.record_review_decisions(r,review):return r
    from . import randomized_policy_bounds as policy_bounds
    if current.get('projection',{}).get('version') in (policy_bounds.VERSION,responsive.VERSION):
        if current['problem']!=e.get('problem') or current['projection']!=e.get('projection'):
            raise ValueError('NETWORK_POLICY_BOUND_INPUT_CHANGED')
        adapter=responsive if current['operation']==responsive.OPERATION else policy_bounds
        result=adapter.complete(case,r,review)
        for key in ('attempts','audit_repairs','reading_repairs','gap_reviews'):
            if key in e:result['joint_entry'][key]=deepcopy(e[key])
        return result
    from .policy_choice_range import requested as choice_range,complete as complete_choice_range
    if choice_range(s):return complete_choice_range(case,r,review)
    t=s['target']['value'];signature_used=any(c['code']=='mean_sufficiency' and c['status']=='ADOPTED' for c in s['conditions'])
    from .network_policy_population import contexts,conditional_readings,evaluate_report
    composition=bool(contexts(s)) or t['quantity']=='DIFFERENCE' or ((s['family']['value']=='NETWORK_OBSERVATIONAL_POLICY' or signature_used) and len(t['components'])>1)
    if composition:
        components=[];coefficients=[];attempts=[];failure=None
        sides=[('1',t['components'])]+([('-1',t['reference_components'])] if t['quantity']=='DIFFERENCE' else [])
        for sign,side in sides:
            groups=[(sign,side)] if s['family']['value']=='NETWORK_FINITE_POLICY' and not signature_used else [(str(F(sign)*F(c['probability'] or '1')),[dict(c,probability=None)]) for c in side]
            for coef,group in groups:
                child=deepcopy(s);child['target']['value'].update(quantity='MEAN',components=group,reference_components=None)
                for mass,context,conditional in conditional_readings(child):
                    answer,inputs,trace=_execute(conditional,review,reviewed_entry=current);attempts.extend(trace)
                    if answer.status!='POINT':failure=answer;continue
                    part=dict(kind='EXISTING_NETWORK_POLICY',operation=current['operation'],target=child['target']['value'],
                        study=conditional['study']['value'],native_inputs=inputs,native_outcome=payload(answer),identified_functional=answer.result.identified_functional)
                    if context is not None:part['source_context']=context
                    if observed_operator(conditional['information']['value']):
                        part['information_basis']=information_basis(conditional['information']['value'])
                    components.append(part);coefficients.append(str(F(coef)*F(mass)))
        verified=failure is None
        certificate=dict(kind='EXISTING_NETWORK_POLICY_COMPOSITION',operation=current['operation'],target=t,study=s['study']['value'],
            components=components,coefficients=coefficients,
            identified_functional=' + '.join('('+v+') * ('+c['identified_functional']+')' for v,c in zip(coefficients,components)) if verified else None)
        status='POINT' if verified else failure.status;reason=None if verified else failure.reason_code
        summary=dict(status=status,components=len(components),coefficients=coefficients)
    else:
        answer,inputs,attempts=_execute(s,review,reviewed_entry=current);verified=answer.status=='POINT';summary=answer.summary();status=answer.status;reason=answer.reason_code
        certificate=dict(kind='EXISTING_NETWORK_POLICY',operation=current['operation'],
            target=s['target']['value'],study=s['study']['value'],native_inputs=inputs,native_outcome=payload(answer),
            identified_functional=getattr(answer.result,'identified_functional',None) if verified else None)
        if observed_operator(s['information']['value']):
            certificate['information_basis']=information_basis(s['information']['value'])
    current.update(completed=True,state=status,reason_code=reason,candidate_findings=attempts,
        native_result=dict(state=status,certificate=certificate,summary=summary,independent_replay=verified),
        message='识别库已按本题目标计算，并独立核验证书。' if verified else native_stop_message(failure if composition else answer))
    for key in ('attempts','audit_repairs','gap_reviews'):current[key]=deepcopy(e.get(key,[]))
    r.update(review_record=deepcopy(review),backend_called=True,independent_replay=verified,
        decision='CONDITIONAL_RESULT' if verified else 'WITHHELD')
    if verified:
        r['proof']=dict(method=current['operation'],binder=workflow.VERSION,certificate=certificate,
            source_binding=reader.binding(case,s),review_binding=review['binding'])
        evaluated=evaluate_report(r)
        if evaluated is not None:current['native_result']['population_evaluation']=evaluated
    return r
