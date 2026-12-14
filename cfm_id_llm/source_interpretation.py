"""One source interpretation contract shared by reading, audit and gap review.

These instructions grant no adoption, supply no facts and waive no audit.
"""

DAG_INTERVENTION_SEMANTICS = '''Intervention meaning in an adopted structural causal model:
When the sources explicitly adopt a structural causal model and the question asks what would happen if specified treatment variables were set to specified values in that model, this is the ordinary do-intervention defined by replacing those equations. Record perfect_intervention as ADOPTED (or true in the legacy scope), citing BOTH the adopted-model statement and the intervention question/definition. Explain that this records the requested model intervention; it does not verify a real implementation. Do not require a second literal sentence saying "other mechanisms remain unchanged". Other variables may respond through the model's causal paths; unchanged mechanisms does not mean unchanged variable values. Missing outcome coding still requires clarification.
This rule is not a default from a DAG, an association, treatment received, a proposed model not yet adopted, or an unspecified real rollout. If the requested action's correspondence to a variable setting is genuinely ambiguous, retain UNKNOWN and ask what action is being compared. Preserve explicit refusal, uncertainty, changed mechanisms, treatment versions and additional actions; do not replace a soft/stochastic/bundled intervention by a fixed do-query. Cite and retain those restrictions in their actual fields. Source audit must check these boundaries independently. The ordinary bound scientific/target confirmation remains required; this rule creates no approval record.
中文同义：材料已采用结构因果模型，问题是在该模型内设定指定处理变量时，perfect_intervention记录这一目标的干预定义，引用模型采用声明和问题，不再索要同义术语。仅有图、尚未采用模型、实际方案与变量设定关系不清、明确拒绝或改变其他机制时，不能套用；真正缺失的编码和干预含义仍需追问。'''

FINITE_MOMENT_DECLARATION_RULE = '''Finite means and source declarations are different records. In contracts with finite_conditional_first_moments plus outcome_definition_range or outcome_domain, the former records only the source's explicit declaration: retain null/UNKNOWN (UNSTATED in the independent declaration inventory) when no separate declaration is made. Put the actual outcome definition, bounds, scope and evidence in the range/domain field; existing applicability checks derive finite means from an adequate bounded domain. The audit must accept this faithful separation, not require true/ADOPTED or another user sentence. Do not infer bounds from sample extrema, extend a partial scope, overwrite refusal/uncertainty, or invent a range. A missing standalone finite-means declaration is not a reason to reread when the declared domain already suffices.
中文同义：finite_conditional_first_moments记录原文明确声明；仅给有界结果定义时保留null/UNKNOWN，独立声明清单为UNSTATED，范围及来源存outcome_definition_range/outcome_domain。适用条件检查据此推出均值存在；读取与复核都不能要求把推论伪写为已采用声明，也不再为同一事实追问。范围不足、样本极值、明确拒绝或矛盾仍照实保留。'''

from . import network_premises

RULES = '''共同的来源解释规则（读取、复核和追问使用同一标准）：
原文明确给定结果在所需对象、时期及全部相关安排下均为二元变量，或处于固定有限数值上下界内时，该范围已经保证相应均值存在且有限。仅在合同明确允许记录推论的finite_first_moments字段中，可记录为由这项已声明范围推出，引用范围原文并保留适用范围；网络读取中另有结果定义时，finite_means只记单独声明，无单独声明留UNKNOWN。采用独立声明和结果范围字段的合同则按下面的Finite means and source declarations规则分开记录。无需用户再单独声明“采用有限均值”。这是所给定义的数学后果，不是新增科学假设。样本里数值有限、样本最小最大值、只给部分安排的有限均值，都不能推广成未覆盖范围的总体有界或有限均值。明确拒绝、未知或相互矛盾的原文不得静默覆盖；范围不明时保留未知。
结果时期保留原文的时间范围，不擅自添加起算事件。“30天内”本身不等于“自报名／活动开始／处理日起30天”。没有起算说明时保留原来的范围，不为文字更具体而补出；只有影响本题所需范围的真实歧义才追问。原文已给起算点、两个期间不同或需要比较其先后时仍须准确记录和核对，不能用这条规则删除时间条件。
1. 抽签怎样实施是design事实；完整安排与全部潜在结果独立是randomization研究前提。已实施抽签、给出名单概率、记录与抽签一致，都不要自行转成研究者已采用后一项前提。原文仅提供设计事实时，randomization保留UNKNOWN，引用设计事实解释为何待确认；明确说尚未决定用UNDECIDED。明确采用或拒绝该前提时才记录相应状态，不要求用户说出英文或特定术语。后续研究条件确认会记录实际采用决定，不把缺少这一决定当作事实漏读或要求用户重写材料。
2. 根据完整机制解释设计，不能只看某个关键词。只有各人/各组的机会、已实现人数或“不共用名额”，仍不足以自行补齐联合规律；保留已有事实，只问尚缺的关联规则。完整安排概率表已经给出联合律时，按表核对，不再追问独立性。原文明示同一前置名单、处理前固定关系、评价全部成员且等权，则目标名单已固定，等权也不依赖抽签结果；fixed_before_assignment可为true，引用共同原文，不额外要求“权重在抽签前决定”的重复声明。事后筛人、非等权或子群必须另核对，不能沿用此解释。
3. 同一关系文件的业务称呼和时间属性可同时成立，例如关系的用途/频率与它在处理前已登记。措辞不同本身不是SOURCE_CONFLICT；先核对是否指同一文件、对象和关系定义。只有原文给出不同定义、不同范围或明确矛盾时才追问，不能制造一张未提供的第二关系网，也不能忽略真实方向、遗漏或范围限制。
4. 明确的设定均值算例没有指定现实日历日期时，保留“原算例背景，未指定现实日期”的时期说明及来源即可，不索要现实日期。原文有多个期间、先后变化或缺少结果随访长度时仍必须区分或追问；不得借算例规则给实际研究补时期。
5. 引文引用#L时由程序附回原句。旧记录的quote只要是同一source_id下的连续逐字子串就是合法引用；不要求加回该子串外的行号或整段文字。不能拼接不连续多行、改字、换来源；含义与范围仍需独立核对。
6. ADOPTED、NOT_ADOPTED、UNDECIDED、UNKNOWN、CONTRADICTED分别保留。未知不是拒绝，拒绝不是未知；事实缺项不是额外假设。已在专用字段完整记录的条件不重复放remaining；真实额外限制必须保留。
7. 字段职责贯穿读取和复核：评价名单、权重及其确定时间属于目标事实；安排方式和概率属于设计事实；这些都不另建conditions中的科学前提。conditions记录本入口列明的科学条件，其他实质限制放可表达的约束字段或remaining。已经完整表达的事实无需换名重复；未进入专用字段的资料说明可用material_notes保留。不能把跨人群外推、效果同质、潜在结果顺序或数值限制降为备注。复核发现归类错误时，指出它实际所在字段；正确保留尚未决定的采用状态可以MATCH，由条件确认记录研究者的决定，不要求重写材料。'''


QUESTION_OWNERSHIP = """Keep source statements and follow-up questions separate.
Record an unknown value once in its own field with its original evidence. Do not put
a proposed follow-up question into a statement, material_notes, remaining, or a quote.
Only an explicit question field may carry a new question for the user. Preserve the
user's actual requests, uncertainties, refusals, and all restrictions in their own fields.
追问只写入专门的提问字段。材料说明只记录原文内容，不能把模型拟问的话当作用户给出的事实或限制。"""

RULES += '\n' + DAG_INTERVENTION_SEMANTICS + '\n' + FINITE_MOMENT_DECLARATION_RULE + '\n' + QUESTION_OWNERSHIP
RULES += (
    '\nCheck coding across the entire definition. A shared coding legend can govern a list '
    'of variables if its scope is clear. A parenthesis beside one item may be local to that '
    'item. Do not infer coding from column order, binary values, or common practice. '
    'Where scope is genuinely ambiguous, retain the stated parts and request the specific '
    'missing mapping. An unresolved mapping is not a missing table or a new assumption.'
)


_PREMISE_CHECKS = {
    **{code: rule.meaning for code, rule in network_premises.RULES.items()},
    'graph_complete': 'Which arrows and hidden common causes are covered? This alone does not state independence of all outside influences.',
    'recursive_scm': 'Check BOTH an acyclic structural model and mutually independent disturbances except for the listed common causes. Accept equivalent language. A complete drawing, no feedback or no hidden common cause alone does not settle the full premise.',
    'strict_positivity': 'Check explicit population support for every joint cell. Preserve an exact probability table as information. Do not invent a researcher decision from its cells, a sample or a diagram.',
}


def premise_checks(codes):
    return ' '.join(f'{code}: {rule}' for code, rule in _PREMISE_CHECKS.items()
                    if code in codes)


def condition_schema(schema, codes):
    """Request known premise slots without closing the extra-constraint list.

    Existing persisted readings remain readable. This shapes new extraction
    requests; neither a schema nor a code match validates a source statement.
    """
    fields=schema['properties']
    if codes:
        item=fields['conditions']['items']
        fields['conditions']['items']={'allOf':[item,{'properties':{'code':{'enum':list(codes)}}}]}
    fields['conditions']['description']='本入口列明的科学条件及其采用状态。目标、设计、资料事实放各自字段；额外实质限制保留在约束字段或remaining。'
    # Graph and network joint readings use an existing Literal instead of a second enum.
    values = codes or schema.get('$defs', {}).get('CoreCondition', {}).get(
        'properties', {}).get('code', {}).get('enum', ())
    checks = premise_checks(values)
    if checks:
        fields['conditions']['description'] += (
            ' Check the whole claim in its original scope. If an essential part is unstated, '
            'preserve UNKNOWN. Keep explicit uncertainty, conflict or refusal. ' + checks)
    fields['remaining']['description']='当前专用字段不能表达的真实科学限制，保留其采用状态。不能放入已表达的目标定义、抽签事实或资料备注，也不能漏掉真实额外条件。'
    if 'single_period_response' in values:
        fields['remaining']['description'] += (
            ' Use conditions.single_period_response for an explicit no-carryover premise '
            'in a single-round model. Preserve any stronger statement here.')
    return schema


def field_meanings(schema):
    """Reuse schema descriptions in source audit; do not restate them by hand."""
    meanings={}
    def visit(node,path):
        if not isinstance(node,dict):return
        if node.get('description'):meanings[path]=node['description']
        for key,value in node.get('properties',{}).items():visit(value,path+'.'+key if path else key)
        # Preserve meanings attached to list elements and union alternatives,
        # including distinct branches that share a property name.
        if isinstance(node.get('items'),dict):visit(node['items'],path+'[]')
        for combinator in ('anyOf','oneOf','allOf'):
            for index,value in enumerate(node.get(combinator,[])):
                visit(value,f'{path}.{combinator}[{index}]')
    visit(schema,'')
    for key,value in schema.get('$defs',{}).items():visit(value,key)
    return meanings
