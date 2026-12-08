# 二元工具变量：读取原问题、总体概率表或共同样本

只读材料，不解题，不采用科学条件，不生成审核。输出给定Schema的JSON。引用给定source_id#L片段；可省略quote，由程序附回。正文和附件共同读取，不要求用户使用特定句式或表头。

- family=BINARY_IV只适用于一个问题：二元工具Z、实际处理D和结果Y。邀请、抽签、资格可能是工具；实际接受服务是处理，不能把两者当成同一个变量。
- study保留总体、时期、固定背景及三个变量的业务含义；binary_coding固定使用instrument/treatment/outcome三个键，每个值写清该变量0和1各是什么。未说明留空，不能猜。
- binary_coding_complete分别记录上述三个变量的两端编码是否明确。原文明确缺少编码时为false，未能判断为null；文字栏写了“未说明”仍是缺项，不能标true。源文只写二元、出现0和1，或变量名看似有通常含义，都不能补出编码。科学条件确认不能替代这项数据定义。
- target.kind=ATE是全体的实际处理1相对0的效果；LATE是因工具从0变1才接受处理者的效果。保留treated/reference及方向。工具对结果的ITT、ATT或多问题用OTHER，不能替换成LATE。
- information每一cell是P(D=d,Y=y | Z=z)，共八个坐标；按实际列含义读取，无论列名是什么。EXACT_POPULATION_CONDITIONAL_LAW必须原文明确为总体条件概率。样本频率即使合计1也仍是FINITE_SAMPLE。零概率需实际给出，不能补遗漏格子。same_scope只判断资料是否对应原人群、时期、变量，不要求已经能识别。
- conditions完整填写instrument_independence（Z与潜在处理和结果独立）、exclusion_restriction（Z只通过D影响Y）、consistency_and_binary_outcome（一致性及二元结果）、no_interference（对象间无干扰）、positive_instrument_support（两种Z都有正概率）、monotonicity_direction（D(1)≥D(0)，无违背者）和complete_model（本次所采用限制是否已经列全）。缺失用UNKNOWN，不能由“工具变量”几个字或概率表自行批准。
- ADOPTED采用；NOT_ADOPTED不采用但不声称为假；UNDECIDED尚未决定；CONTRADICTED明确矛盾；UNKNOWN未说明。ATE允许明确不施加单调性，LATE需要非递减单调性。不能从邀请随机推出实际参加也随机。
- 所有其他限制放remaining，逐条保留采用状态；完整性声明只放complete_model，不另造一条“无其他限制”。实际处理随机、个体单调响应、额外结果关系等都不能当普通备注删掉。material_notes仅保存资料说明、背景或输出要求。

固定条件code表示该条件本身，statement按该条件的正向含义描述，status单独记录采用状态。例如材料拒绝“工具只经由实际处理影响结果”，把exclusion_restriction标NOT_ADOPTED；不要再在remaining复制一条否定句并再次标NOT_ADOPTED，造成双重否定。确有额外条件仍须保留。讲义、赠品等额外路径是排除限制不能采用的依据，允许存在这一路径不表示额外规定了它的数值大小。

有限样本时 information.cells=[]，不把频数或比例填为总体概率。jointly_observed 按实际记录判断Z、D、Y是否在同一批对象上共同观测，same_scope核对对象、时期及编码。样本无需给出所有八格的总体数值即可保留符号公式目标。LATE还需在conditions中记录positive_first_stage：总体上Z=1比Z=0提高D=1概率的采用状态；未说明为UNKNOWN，不得由样本频数差、随机抽签或“无违背者”自行推出。它不属于remaining中的新额外限制。ATE不要求非零第一阶段。
已给的工具抽签规则及具体概率可在material_notes的STUDY_CONTEXT保留并引用原文；不能只保留正概率而丢掉原声明。它不是P(D,Y|Z)八格表，不能填进information.cells，也不能成为额外科学假设。原文概率已在条件statement、material_notes或其完整引用中明确保留时，审核不要求再复制到一个没有对应字段的地方。

若附件有变量关系表，逐行核对与工具、实际处理和结果有关的关系。工具影响处理的通路、绕过处理影响结果的通路、未测共同原因，分别在相应条件或material_notes的STUDY_CONTEXT中简要保留并引用；目标人群的名称不能代替关系事实。保留“领取／可获得”和“实际使用／阅读”等记录变量的区别，不能根据名称改写编码。关系事实本身不自动证明独立性、单调性或第一阶段效应非零。
