"""One source interpretation contract shared by reading, audit and gap review.

These instructions grant no adoption, supply no facts and waive no audit.
"""

RULES = '''共同的来源解释规则（读取、复核和追问使用同一标准）：
1. 抽签怎样实施是design事实；完整安排与全部潜在结果独立是randomization研究前提。已实施抽签、给出名单概率、记录与抽签一致，都不要自行转成研究者已采用后一项前提。原文仅提供设计事实时，randomization保留UNKNOWN，引用设计事实解释为何待确认；明确说尚未决定用UNDECIDED。明确采用或拒绝该前提时才记录相应状态，不要求用户说出英文或特定术语。后续研究条件确认会记录实际采用决定，不把缺少这一决定当作事实漏读或要求用户重写材料。
2. 根据完整机制解释设计，不能只看某个关键词。只有各人/各组的机会、已实现人数或“不共用名额”，仍不足以自行补齐联合规律；保留已有事实，只问尚缺的关联规则。完整安排概率表已经给出联合律时，按表核对，不再追问独立性。原文明示同一前置名单、处理前固定关系、评价全部成员且等权，则目标名单已固定，等权也不依赖抽签结果；fixed_before_assignment可为true，引用共同原文，不额外要求“权重在抽签前决定”的重复声明。事后筛人、非等权或子群必须另核对，不能沿用此解释。
3. 同一关系文件的业务称呼和时间属性可同时成立，例如关系的用途/频率与它在处理前已登记。措辞不同本身不是SOURCE_CONFLICT；先核对是否指同一文件、对象和关系定义。只有原文给出不同定义、不同范围或明确矛盾时才追问，不能制造一张未提供的第二关系网，也不能忽略真实方向、遗漏或范围限制。
4. 明确的设定均值算例没有指定现实日历日期时，保留“原算例背景，未指定现实日期”的时期说明及来源即可，不索要现实日期。原文有多个期间、先后变化或缺少结果随访长度时仍必须区分或追问；不得借算例规则给实际研究补时期。
5. 引文引用#L时由程序附回原句。旧记录的quote只要是同一source_id下的连续逐字子串就是合法引用；不要求加回该子串外的行号或整段文字。不能拼接不连续多行、改字、换来源；含义与范围仍需独立核对。
6. ADOPTED、NOT_ADOPTED、UNDECIDED、UNKNOWN、CONTRADICTED分别保留。未知不是拒绝，拒绝不是未知；事实缺项不是额外假设。已在专用字段完整记录的条件不重复放remaining；真实额外限制必须保留。
7. 字段职责贯穿读取和复核：评价名单、权重及其确定时间属于目标事实；安排方式和概率属于设计事实；这些都不另建conditions中的科学前提。conditions记录本入口列明的科学条件，其他实质限制放可表达的约束字段或remaining。已经完整表达的事实无需换名重复；未进入专用字段的资料说明可用material_notes保留。不能把跨人群外推、效果同质、潜在结果顺序或数值限制降为备注。复核发现归类错误时，指出它实际所在字段；正确保留尚未决定的采用状态可以MATCH，由条件确认记录研究者的决定，不要求重写材料。'''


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
    fields['remaining']['description']='当前专用字段不能表达的真实科学限制，保留其采用状态。不能放入已表达的目标定义、抽签事实或资料备注，也不能漏掉真实额外条件。'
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
