"""Classify proposed input questions against sources; never complete a reading.

The response can request a bounded reread, or authorize a specific question.
It cannot supply field values, approve assumptions, or bypass the main audit.
"""
import json
from typing import Literal
from pydantic import Field
from .population_ate_reading import Strict
from .compact_study import digest
from . import joint_reading as sources
from . import network_population_contract


class Finding(Strict):
    field: str
    cause: Literal['READING_OMISSION','MISSING_IN_SOURCE','EXPLICIT_UNKNOWN',
                   'SOURCE_CONFLICT','INFORMATION_NOT_SUPPORTED','DECLARATION_CONFIRMED']
    evidence: list[sources.Citation]
    reason: str = Field(min_length=1)
    question: str | None


class Review(Strict):
    binding: str
    scientific_approval: Literal[False]
    findings: list[Finding]


RULES='''只输出符合 output_schema 的 JSON 对象，不加 Markdown 或解释前缀。
你只判断程序准备追问的每项缺口究竟来自哪里，不解题，不填字段，不批准假设。
对照全部原材料、用户补充、candidate的具体值和gaps逐项核对：
READING_OMISSION=原文已经明确提供，但候选缺失/错填；指出原句，question=null，交给后台重读。
MISSING_IN_SOURCE=原文确实没有说明；EXPLICIT_UNKNOWN=原文明说不知道或尚未决定；SOURCE_CONFLICT=原文有冲突或确实歧义。上述三类用一句具体易答的问题，不要让用户重复填写整套材料。
问题须区分事实缺失与研究前提待决定：前者问具体记录、编码或抽签规则；后者明确问“本次是否采用”并用该研究的变量说明含义，不让用户再写一篇研究说明。保留不采用、不知道和尚未决定的选择，不暗示必须同意。不要只列数学术语。
INFORMATION_NOT_SUPPORTED=原文明确提供的资料不符合当前方法所需的资料种类；说明实际资料与所需资料，不把它说成用户漏写，question=null。
DECLARATION_CONFIRMED=程序因明确不采用前提或未表达的额外科学限制而停止，且候选忠实保留了原文；保留停止，question=null。只允许用于明确标有declaration_stop的项。若该限制只是已有字段的重复、待定说明或资料备注，却被错当作额外限制，判READING_OMISSION；不能用此分类批准执行。
凡原文已提供不要追问；不因candidate为null就判定原文缺失。所有cause忠实原文，不替用户接受常用前提，不用模型数学答案。
MISSING_IN_SOURCE可无引文；其他结论必须给原文片段编号。每个gap恰好一项，binding照抄，scientific_approval=false。'''


def declaration_gaps(reading, declarations, reason, questions=()):
    """Locate a declaration in its actual source field before requesting repair.

    No statement is classified or removed here. A fresh source comparison must
    decide whether it is misplaced; a subsequent full audit still gates use.
    """
    gaps={}
    for field in ('conditions','remaining'):
        rows=reading.get(field,[])
        blocked=[r for r in rows if r in declarations]
        if not blocked:continue
        gaps[field]=dict(candidate=rows,unhandled_declarations=blocked,
            reason_code=reason,declaration_stop=all(r['status'] in ('ADOPTED','CONTRADICTED') for r in blocked),proposed_questions=list(questions),
            instruction='核对本字段中的声明是否为额外科学限制，还是已表达的目标、设计或资料事实被重复归类。'
                '实际限制必须保留；误填由后台修正这个字段并完整独立复核。'
                '若需要移动到其他字段而非仅删除重复项，应完整重读，不能丢失原文含义。')
    return gaps


def binding(case,candidate,gaps):
    return digest(['source-gap-review/1',case,candidate,gaps])


_REFERENCE = {'$ref': '#/candidate'}
_REFERENCE_RULE = (
    '\n[gap-input/2] 在 gaps 各项的 candidate 位置，{"$ref":"#/candidate"} 指本次请求顶层的完整 candidate。'
    '请逐项对照该候选和原文，保留不同的局部值。引用只用于输入，不能当作证据或输出。')


def _wire_gaps(candidate, gaps):
    """Share only byte-identical full readings in one outbound model request.

    All internal bindings and validation continue to use the expanded values.
    Never resolve references in supplied text, local field values or replies.
    """
    if not isinstance(candidate, dict) or not candidate:
        return gaps, ''
    full = json.dumps(candidate, ensure_ascii=False, allow_nan=False)
    saving = len(full) - len(json.dumps(_REFERENCE))
    if saving <= 0:
        return gaps, ''
    replacements = []
    for field, gap in gaps.items():
        part = gap.get('candidate')
        if not isinstance(part, dict):
            continue
        if part == _REFERENCE:
            return gaps, ''  # A literal in the input must never become a reference.
        if part is candidate or json.dumps(part, ensure_ascii=False, allow_nan=False) == full:
            replacements.append(field)
    if saving * len(replacements) <= len(_REFERENCE_RULE):
        return gaps, ''
    wire = dict(gaps)
    for field in replacements:
        wire[field] = dict(gaps[field], candidate=dict(_REFERENCE))
    return wire, _REFERENCE_RULE


def request(case,candidate,gaps,*,reading_contract=None):
    schema=Review.model_json_schema()
    if not any(x.get('declaration_stop') is True for x in gaps.values()):
        # A normal question cannot be answered by confirming a nonexistent
        # refusal/extra-constraint stop. Do not offer an unusable enum option.
        causes=schema['$defs']['Finding']['properties']['cause']['enum']
        causes.remove('DECLARATION_CONFIRMED')
    schema['$defs']['Finding']['properties']['field']['enum']=list(gaps)
    sources.fragment_citation_schema(schema,case)
    schema['properties']['findings'].update(minItems=len(gaps),maxItems=len(gaps))
    wire, reference_rule = _wire_gaps(candidate, gaps)
    language = (
        'Write each user-facing question in plain language, matching the original business question '
        'even if file descriptions and field labels are in another language. '
        'If the question about other units is genuinely unresolved, distinguish keeping the usual '
        'assignment process from fixing exactly who received the treatment. Do not ask for this '
        'distinction if the material already resolves it. Ask only about the flagged gap.'
    )
    if any(x.get('reason_code')=='TARGET_DATA_SCOPE_REQUIRED' for x in gaps.values()):
        from .target_data_scope import rule_for
        field = 'same_scope' if 'information' in gaps else 'matches_target'
        language += (' ' + rule_for(field) + ' Ask only about unresolved dimensions. For a missing group link, '
                     'ask which group the table covers. Do not ask about known periods or file types.')
    if any(x.get('comparison_gap') for x in gaps.values()):
        from .local_target_event_audit import REMAINDER_RULE
        language += REMAINDER_RULE + 'Ask only about this choice unless other facts are also missing.'
    family = candidate.get('family') if isinstance(candidate, dict) else None
    if isinstance(family, dict) and family.get('value') in (
            'NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY', 'NETWORK_OBSERVATIONAL_POLICY'):
        from .observed_records import scoped_questions
        wire, focus = scoped_questions(candidate, wire)
        language += focus
    if isinstance(family, dict) and family.get('value') == 'NETWORK_LOCAL_BUNDLE':
        language += (' For local means, check for outcome-to-complete-assignment links in the '
                     'original sources. When those population links are supplied, no additional '
                     'joint distribution across outcomes is required. Keep gaps in those links.')
        if any(k.endswith(('.same_scope','.target_indices')) for k in gaps):
            from .target_data_scope import rule_for
            language += (' '+rule_for('same_scope')+' Identify the specific unresolved dimension, '
                         'if any. Do not ask about known facts, or ask the user for a target index. '
                         'A table may use a shared definition from the study. Look for conflicting '
                         'or missing measurement windows, outcomes, or subgroups.')
    if isinstance(family, dict) and family.get('value') == 'BINARY_IV':
        from .iv_source_reading import MODEL_SCOPE
        language += ' ' + MODEL_SCOPE
    if case.get('response_language') == 'en':
        language += (
            ' The requested response language is English. Write every non-null question in English. '
            'Internal checks, proposed questions and guidance may be in Chinese. Do not copy their '
            'language into the question. Retain the meaning of each verified gap.')
    return dict(system_prompt=RULES+'\n'+language+'\n'+sources.SOURCE_INTERPRETATION+'\n'+network_population_contract.TIMING_SCOPES+reference_rule,user_prompt=json.dumps(dict(
        binding=binding(case,candidate,gaps),candidate=candidate,gaps=wire,
        source_catalog=sources.sources(case),source_descriptions=sources.source_descriptions(case),reading_contract=reading_contract,
        output_schema=schema),ensure_ascii=False))


def check(case,candidate,gaps,raw):
    value=Review.model_validate(raw).model_dump(mode='json')
    if value['binding']!=binding(case,candidate,gaps):raise ValueError('SOURCE_GAP_REVIEW_STALE')
    if sorted(x['field'] for x in value['findings'])!=sorted(gaps):raise ValueError('SOURCE_GAP_REVIEW_COVERAGE')
    for row in value['findings']:
        row['evidence']=sources.resolve_evidence(case,row['evidence'])
        omission=row['cause']=='READING_OMISSION'
        no_question=row['cause'] in ('READING_OMISSION','INFORMATION_NOT_SUPPORTED','DECLARATION_CONFIRMED')
        if row['cause']=='DECLARATION_CONFIRMED' and gaps[row['field']].get('declaration_stop') is not True:
            raise ValueError('SOURCE_DECLARATION_STOP_REQUIRED')
        if no_question and row['question'] is not None:raise ValueError('OMISSION_MUST_NOT_ASK_USER' if omission else 'UNSUPPORTED_INFORMATION_MUST_NOT_REPEAT_QUESTION')
        if not no_question and not (row['question'] or '').strip():raise ValueError('SOURCE_GAP_QUESTION_REQUIRED')
        if row['cause']!='MISSING_IN_SOURCE' and not row['evidence']:raise ValueError('SOURCE_GAP_EVIDENCE_REQUIRED')
    return value
