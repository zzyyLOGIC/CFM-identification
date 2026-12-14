"""Read-only ID presentation contract. Never grants approval or executes a method.

Hosts supply actions they can actually execute. Result, issue and progress are
independent: a downstream failure cannot erase an already verified ID result.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re

VERSION = 'identification-feedback/1'

COPY = {
    'running': ('正在分析', 'Analysis in progress', '正在执行当前步骤，无需重复提交。', 'The current step is running. No resubmission is needed.'),
    'missing': ('还需要补充信息', 'More information is needed', '请回答下面列出的具体问题。暂时不知道也可以说明。', 'Please answer the questions below. You may say that the information is unknown.'),
    'decision': ('请确认本次研究条件', 'Confirm the study conditions', '只确认本次愿意采用的条件；可以不采用或暂不确定。', 'Confirm only the conditions you adopt for this study. You may decline or remain unsure.'),
    'reading': ('材料读取尚未完成', 'Material review is incomplete', '模型读取或复核仍有分歧，尚不能据此给出核验结论。原文已明确的内容无需补写。', 'The reading or its review still has unresolved issues. No verified conclusion follows yet; do not add conditions to repair a model error.'),
    'declined': ('当前方法无法在这些条件下继续', 'This method cannot proceed under these conditions', '本次不采用该方法所需的条件。这个决定已保留，不会自动改为采用。', 'A condition required by this method was declined. That choice is retained.'),
    'coverage': ('当前方法暂不支持这项要求', 'This requirement is not currently supported', '当前入口不能完整处理本题的目标、资料或条件。这不是不可点识别的证明。', 'The current entry cannot handle all of the target, information or conditions. This is not a proof of non-identification.'),
    'limit': ('本题超过当前计算范围', 'The current computational limit was reached', '现有方法未完成所需计算，不能据此判断不可识别。请保留原研究范围。', 'The required computation was not completed. This does not establish non-identification; retain the original study scope.'),
    'conflict': ('资料与条件存在冲突', 'The materials or conditions conflict', '请查看具体冲突及其来源。模型读取有误时应重新核对，不应改写真实材料。', 'Check the conflicting statements and their sources. A reading error should be corrected without changing the actual materials.'),
    'file': ('部分文件未读完整', 'Some files could not be fully read', '请按文件回执检查格式、字段或记录范围，原输入保留。', 'Check the format, fields or record coverage in the file receipt. The input is retained.'),
    'timeout': ('模型请求超时', 'The model request timed out', '本次请求未及时返回。已完成的步骤和原材料保留。', 'The request did not return in time. Completed steps and original materials are retained.'),
    'connection_lost': ('模型连接中断', 'The model connection was interrupted', '未收到完整回复。已完成的步骤保留；重新请求可能再次计费。', 'No complete response was received. Completed steps are retained; retrying may incur another charge.'),
    'truncated': ('模型回复未完成', 'The model response was incomplete', '回复被截断，未作为完整读取或审核结果采用。', 'The truncated response was not accepted as a complete reading or review.'),
    'auth': ('模型连接需要检查', 'Check the model connection', '请检查所选平台、接口地址、密钥和模型权限。无需修改研究问题。', 'Check the provider, endpoint, key and model permissions. The research question need not change.'),
    'quota': ('模型账户额度不足', 'The model account quota is exhausted', '请检查所用账户的可用额度，原材料与已有记录保留。', 'Check the account quota. Materials and existing records are retained.'),
    'budget': ('已达到本次调用上限', 'The request limit was reached', '本次未继续发送模型请求。调整授权额度后再继续，原材料保留。', 'No further model request was sent. Continue only after the authorized limit is updated.'),
    'rate': ('模型服务暂时限制请求', 'The model service is limiting requests', '可能是请求过密或账户额度限制，请查看账户状态后再试。', 'Check the account status and service rate limits before retrying.'),
    'service': ('模型服务暂时不可用', 'The model service is unavailable', '服务未完成本次请求，原材料和已完成的步骤保留。', 'The service did not complete the request. Materials and completed steps are retained.'),
    'stale': ('当前记录已发生变化', 'The current record has changed', '旧操作不再适用于当前材料或程序版本。请刷新查看最新状态；不能直接沿用旧确认。', 'The old action no longer matches the current materials or program version. Refresh the status; old confirmations cannot be reused automatically.'),
    'system': ('本次处理暂时中断', 'Processing was interrupted', '程序未完成当前步骤，具体原因保存在诊断记录中。此时不能判断研究问题是否可识别。', 'The current step did not complete. Diagnostic details are retained; identifiability has not been determined by this interruption.'),
    'unverified': ('数学库核验尚未完成', 'Mathematical verification is incomplete', '模型原答保留供参考，目前没有核验通过的识别结论。', 'The model answer is retained for reference. No verified identification conclusion is available yet.'),
    'point': ('可点识别', 'Point identified', '识别公式与本次目标已核验；样本估计是否完成另行显示。', 'The identification formula and target have been verified. Sample estimation is reported separately.'),
    'partial': ('可确定上下界', 'Bounds identified', '已核验本次条件下的界限；是否最紧以结果中的说明为准。', 'The bounds under the stated conditions have been verified. See the result for sharpness.'),
    'nonid': ('当前条件下不可点识别', 'Not point identified under these conditions', '数学库已核验相应的不可点识别证明，适用范围见结果。', 'The mathematical library verified a non-identification witness; see the result for its scope.'),
    'incompatible': ('资料与条件不能同时成立', 'The information and conditions are incompatible', '数学核验未找到满足全部已列条件的共同解。', 'The verified constraints have no common feasible solution.'),
    'bundle': ('各问题已完成核验', 'All questions have been verified', '各问题的结论、条件和证书分别保留。', 'Each question retains its conclusion, conditions and certificate.'),
    'mixed': ('部分问题已完成核验', 'Some questions have been verified', '已完成的结果保留，其余问题的缺项或停止原因分别显示。', 'Completed results are retained; unresolved questions show their own missing information or stopping reason.'),
    'handoff': ('识别已完成，估计交接尚未完成', 'Identification is complete; estimation delivery is pending', '识别结果仍有效，估计端尚未确认收件。重试交接无需重新识别。', 'The identification result remains valid. Estimation delivery has not been acknowledged; retrying delivery does not require re-identification.'),
}
ACTION_COPY = {
    'retry_reading': ('重新核对材料', 'Retry material review'),
    'recheck': ('重新核对材料', 'Retry material review'),
    'retry_review': ('重新执行复核', 'Retry the review'),
    'retry_estimate_registration': ('重试估计交接', 'Retry estimation delivery'),
    'clarify': ('补充信息', 'Provide information'),
    'conditions': ('查看需要确认的条件', 'Review the pending conditions'),
    'connection': ('检查模型连接', 'Check model connection'),
    'refresh': ('刷新任务状态', 'Refresh task status'),
    'records': ('查看已有记录', 'View retained records'),
}
PHASES = {
    'PREPARING': ('整理输入', 'Preparing input'), 'READING': ('读取材料', 'Reading materials'),
    'DIRECT_DRAFT': ('模型起草回答', 'Drafting the model answer'), 'DIRECT_READ': ('读取研究信息', 'Reading study information'),
    'DIRECT_AUDIT': ('复核读取结果', 'Reviewing the reading'), 'A0': ('读取研究问题', 'Reading the research question'),
    'FACT': ('读取研究安排', 'Reading study facts'), 'READING_FACTS': ('读取研究安排', 'Reading study facts'),
    'REVIEW_REQUIRED': ('等待核对', 'Awaiting review'), 'READING_RECHECK': ('重新核对材料', 'Rechecking materials'),
    'SCIENCE_REVIEW': ('保存本次条件选择', 'Saving the study decisions'),
    'CLARIFICATION': ('等待补充信息', 'Awaiting information'),
    'RESULT': ('识别已完成', 'Identification complete'),
    'REVIEWING_READING': ('复核读取结果', 'Reviewing the reading'), 'IDENTIFYING': ('数学识别与核验', 'Identification and verification'),
    'IDENTIFICATION': ('数学识别与核验', 'Identification and verification'), 'ESTIMATING': ('估计交接', 'Estimation handoff'),
    'ESTIMATION': ('估计', 'Estimation'), 'POLICY': ('决策', 'Policy'),
}

DOWNSTREAM_PHASES = frozenset(('ESTIMATING', 'ESTIMATION', 'DATA_ALIGNMENT', 'POLICY', 'POLICY_PREPARATION'))


def phase_label(phase, english=False):
    key = str(phase).upper()
    key = re.sub(r'_RETRY\d+$', '', key)
    for suffix in ('_TIMEOUT_RETRY', '_LENGTH_RETRY'):
        key = key.removesuffix(suffix)
    if key.endswith(('_AUDIT','_GAP_REVIEW')) or key in ('JOINT_SOURCE_REVIEW', 'SOURCE_REVIEW'):
        key = 'DIRECT_AUDIT'
    elif key in ('JOINT_READ', 'JOINT_SOURCE_READ', 'DIRECT_READING', 'FACTS'):
        key = 'DIRECT_READ'
    return PHASES.get(key, ('当前步骤', 'Current step'))[int(english)]


def binding(view):
    """A revision token, not permission. The host must recheck the action too."""
    fields = {k: view.get(k) for k in ('id', 'stage', 'status', 'error', 'result', 'case', 'public_request', 'review_kind', 'estimate_receipt')}
    fields['event_count'] = len(view.get('events') or [])
    return sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False, default=str, separators=(',', ':')).encode()).hexdigest()


def error_kind(error):
    e = error or {}
    code = str(e.get('provider_code') or e.get('code') or '')
    # Legacy ValueError messages sometimes contain an exact machine code.
    if code in ('ValueError', 'RuntimeError') and isinstance(e.get('message'), str):
        candidate = e['message']
        if candidate.replace('_', '').isalnum() and candidate.upper() == candidate:
            code = candidate
    status = e.get('http_status')
    if code in ('LOCAL_API_CALL_LIMIT', 'LOCAL_AUTHORIZED_REQUEST_LIMIT', 'AUTHORIZED_REQUEST_BUDGET_EXHAUSTED', 'AUTOMATIC_MODEL_CALL_LIMIT', 'AUTOMATIC_READING_LIMIT'): return 'budget'
    if code == 'TIMEOUT': return 'timeout'
    if code in ('TRANSPORT_ERROR', 'EXTERNAL_OUTCOME_UNKNOWN'): return 'connection_lost'
    if code in ('INCOMPLETE_COMPLETION', 'INCOMPLETE_STREAM'): return 'truncated'
    if code in ('API_KEY_REQUIRED', 'PROVIDER_CREDENTIAL_MISMATCH') or status in (401, 403, 404): return 'auth'
    if code in ('insufficient_quota', 'credit_balance_exhausted', 'project_spend_limit_exceeded', 'organization_spend_limit_exceeded', 'organization_usage_limit_exceeded'): return 'quota'
    if code in ('rate_limit_exceeded', 'rate_limit_error') or status == 429: return 'rate'
    if status == 400: return 'auth'
    if isinstance(status, int) and status >= 500: return 'service'
    if code in ('BACKEND_VERSION_CHANGED', 'MODEL_SETTINGS_CHANGED_NEW_RUN_REQUIRED', 'STALE_RUN_ACTION', 'STALE_REVIEW', 'STALE_RECHECK_PREVIEW'): return 'stale'
    if code.startswith(('READING_', 'MATERIAL_COUNT_')) or code in ('MALFORMED_RESPONSE', 'INVALID_JSON', 'SCHEMA_ERROR'): return 'reading'
    return 'system'


def summarize(view, *, actions=(), language=None):
    """Summarize already computed records; never infer a mathematical proof."""
    v = view or {}
    lang = language or (v.get('case') or {}).get('response_language') or 'zh'
    en = lang.lower().startswith('en')
    idx = int(en)
    raw = v.get('result') or {}
    report = raw.get('direct_verification') or raw
    entry = report.get('joint_entry') or report.get('population_ate') or report.get('local_targets') or raw
    native = entry.get('state') or raw.get('state') or (report.get('conditional_answer') or {}).get('status')
    reason = entry.get('reason_code') or raw.get('reason_code') or ''
    replay = raw.get('independent_replay') is True or report.get('independent_replay') is True
    outcome = {'POINT':'point', 'PARTIAL':'partial', 'SYMBOLIC_BOUNDS':'partial', 'NONIDENTIFIABLE':'nonid',
               'INCOMPATIBLE':'incompatible', 'BUNDLE_COMPLETE':'bundle', 'NO_USEFUL_ID':'partial'}.get(native, 'unverified') if replay else 'unverified'
    parts = entry.get('parts') or []
    verified_parts = sum(p.get('independent_replay') is True for p in parts)
    if outcome == 'bundle' and len(parts)==1 and verified_parts==1:
        outcome = {'POINT':'point','PARTIAL':'partial','NONIDENTIFIABLE':'nonid','INCOMPATIBLE':'incompatible'}.get(parts[0].get('state'),'bundle')
    if outcome == 'unverified' and verified_parts: outcome = 'mixed'
    error = v.get('error')
    pending = (v.get('public_request') or {}).get('kind')
    questions = (v.get('user_question') or {}).get('items') or report.get('clarification_questions') or raw.get('clarification_questions') or []
    receipt = v.get('estimate_receipt') or raw.get('estimate_registration') or {}
    kind = outcome
    if error: kind = error_kind(error)
    elif reason == 'IV_PREMISE_NOT_ADOPTED' and native == 'UNSUPPORTED':
        rejected = entry.get('rejected_conditions') or []
        statuses = {row.get('status') for row in (entry.get('reading') or {}).get('conditions', [])
                    if row.get('code') in rejected}
        kind = ('conflict' if 'CONTRADICTED' in statuses else
                'declined' if 'NOT_ADOPTED' in statuses else 'coverage')
    elif reason == 'REVIEW_PREMISE_DECLINED' or reason.startswith(('REQUIRED_ASSUMPTION_NOT_ADOPTED', 'REQUIRED_PREMISE_NOT_ADOPTED', 'DECLARED_MODEL_EXCLUDES')) or reason in ('SCIENTIFIC_CONDITION_REJECTED', 'BOUNDED_MEAN_SIGNATURE_MODEL_NOT_ADOPTED'): kind = 'declined'
    elif native in ('READING_RECHECK_REQUIRED', 'RECHECK_REQUIRED'): kind = 'reading'
    elif reason == 'ATTACHMENT_EXTRACTION_INCOMPLETE': kind = 'file'
    elif reason in ('REVIEWED_CONFLICT_IN_BUSINESS_MATERIALS',) or native == 'CONFLICT': kind = 'conflict'
    elif native in ('UNSUPPORTED', 'NOT_COVERED', 'ADAPTER_NOT_CONNECTED', 'RESOURCE_LIMIT'):
        kind = 'limit' if native == 'RESOURCE_LIMIT' or any(s in reason for s in ('ENUMERATION_LIMIT','SEARCH_LIMIT','OUT_OF_RANGE','NODE_LIMIT','PROJECTION_LIMIT')) else 'coverage'
    elif pending == 'CLARIFICATION' or questions: kind = 'missing'
    elif pending in ('SCIENCE_REVIEW', 'DATA_ALIGNMENT', 'RESEARCH_USE', 'EXTERNAL_DISCLOSURE') or (v.get('review_kind') in ('science','data','information') and v.get('stage') == 'REVIEW_REQUIRED') or native in ('REVIEW_REQUIRED','READY') and report.get('condition_review'): kind = 'decision'
    elif pending in ('FIELD_REVIEW','METHOD_READING_REVIEW','READING_RECHECK','READING_CHANGE_REVIEW','MATERIAL_REVIEW','NOTE_REVIEW','PLAN_REVIEW','INFORMATION_REVIEW'): kind = 'reading'
    elif native == 'NEEDS_INPUT': kind = 'missing'
    elif receipt.get('state') == 'DELIVERY_FAILED' and outcome != 'unverified': kind = 'handoff'
    downstream = outcome != 'unverified' and (v.get('pipeline_stage') or v.get('stage')) in DOWNSTREAM_PHASES
    if v.get('busy'): kind = 'running'
    # This card reports ID only. Later modules retain their own progress/errors.
    if downstream: kind = outcome
    title, message = COPY[kind][idx], COPY[kind][idx+2]
    if kind=='partial' and native=='PARTIAL' and replay:
        certificate=(report.get('proof') or {}).get('certificate') or {}
        if (isinstance(certificate,dict) and certificate.get('status')=='PARTIAL'
                and certificate.get('sharp') is False
                and certificate.get('kind') in ('NETWORK_MEAN_OUTER_BOUND','RESPONSIVE_POLICY_OUTER_BOUND')):
            title = 'Verified outer bounds' if en else '已核验保守范围'
            message = ('The effect lies within this range. Other limits could narrow it.' if en else
                       '现有条件能保证结果落在这个范围内。其他限制可能使范围更窄。')
        elif (isinstance(certificate,dict) and certificate.get('status')=='PARTIAL'
              and certificate.get('version')=='finite-mean-joint-1' and certificate.get('sharp') is True
              and (entry.get('projection') or {}).get('version')=='randomized-full-assignment-means/1'):
            title = 'Verified sharp bounds' if en else '已核验最紧范围'
            message = ('Both endpoints are possible under the confirmed conditions.' if en else
                       '按已确认的条件，上下限都能达到。')
    if not v.get('busy') and not error and not downstream and native=='UNSUPPORTED':
        if reason=='LOCAL_EVENT_IMPOSSIBLE':
            title = 'The draw cannot produce this comparison' if en else '抽签规则无法产生所问的比较'
            message = entry.get('message') or message
        elif reason=='IV_PREMISE_NOT_ADOPTED' and entry.get('audited_stopping_conditions'):
            title = 'This instrument cannot be used as proposed' if en else '本题无法按提出的方式使用这个工具变量'
            message = entry.get('message') or message
    if kind=='coverage' and reason in ('RECORDED_TREATMENT_DIFFERS','SAME_OTHERS_OUTSIDE_QUOTA_METHOD'):
        if reason=='RECORDED_TREATMENT_DIFFERS':
            title = 'The records measure a different treatment' if en else '记录和研究问题中的处理不同'
        else:
            title = 'The fixed quota cannot keep all other assignments unchanged' if en else '固定总名额与保持其他人安排不变无法同时满足'
        message = entry.get('message') or message
    kept = []
    if v.get('case'): kept.append('原问题与附件' if not en else 'Original question and materials')
    if report.get('draft') or report.get('original_model_answer'): kept.append('模型原答' if not en else 'Model answer')
    if outcome != 'unverified': kept.append('已核验的识别结果' if not en else 'Verified identification results')
    if v.get('prior_results'): kept.append('旧版本结果（不用于当前交接）' if not en else 'Previous results (not valid for current delivery)')
    allowed = []
    if not v.get('busy'):
        for action in actions:
            if action.get('id') not in ACTION_COPY: continue
            item = deepcopy(action)
            item['label'] = ACTION_COPY[item['id']][idx]
            allowed.append(item)
    phase = ((v.get('failure_phase') if error or v.get('busy') else None) or v.get('stage') or '')
    label = phase_label(phase, en)
    if v.get('busy') and phase == 'CLARIFICATION':
        label = 'Processing the additional information' if en else '正在处理补充信息'
    # Issue details come only from retained diagnostic records, not from a new LLM.
    details = []
    for d in entry.get('input_diagnostics') or []:
        if d.get('reason'): details.append(d['reason'])
    for d in entry.get('failure_details') or []:
        if d.get('reason'): details.append(d['reason'])
    if not en and entry.get('message') and kind not in ('running', 'point', 'partial', 'bundle', 'mixed'):
        details.append(entry['message'])
    return dict(version=VERSION, language='en' if en else 'zh', binding=binding(v),
        progress=dict(phase=phase, label=label, busy=bool(v.get('busy')), downstream=downstream),
        category=kind, title=title, message=message, retained=kept,
        outcome=dict(kind=outcome, verified=outcome!='unverified', verified_parts=verified_parts, total_parts=len(parts)),
        issue=dict(code=(error or {}).get('code') or reason or None, details=list(dict.fromkeys(details))[:4]) if kind not in ('running','point','partial','nonid','incompatible','bundle','mixed') else None,
        actions=allowed, scientific_approval=False)
