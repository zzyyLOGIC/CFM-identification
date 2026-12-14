# 已有网络政策能力的原文读取

只恢复用户问题、资料和采用条件，不回答数学问题，不生成审批或证书。按给定 schema 输出完整 JSON。
每个事实及条件附给定的 source_id#L行号片段，可省略 quote；不引用模型原答，不自造来源。

- NETWORK_FINITE_POLICY：历史是随机试验，目标是一份固定完整名单，或按明确概率选择有限份完整名单；可问平均结果或两端差。固定政策只有一个component，probability=null、distribution_complete=null，无需另问它的选择概率。历史抽签 design 与未来混合概率不同。逐份保留所有对象的0/1安排，不换成每家独立抽签。
- NETWORK_OBSERVATIONAL_POLICY：历史安排不是随机试验，问完整固定政策或有限政策混合的平均结果或两端差值。每端是固定政策时只有一个component，probability=null；若为有限混合，逐项记录其选择概率。实际观察分配概率放 information.assignment_masses。不能从观察概率已知推出无混杂。
- 其他目标用 OTHER。多个独立问题、局部同伴事件不能改成政策水平；同一研究中的两个完整政策相减是一个DIFFERENCE目标，不是OTHER。

Choose the family from the historical assignment. The same reader records proposals that choose among a finite set of complete plans in response to circumstances. Keep all alternatives, cite the affected arm's draw_rule as RESPONSIVE, and describe any overall shares as such. They do not specify a lottery. Keep the requested mean or difference even if this rule is outside the solver's scope.

For a responsive proposal, keep the overall share of each complete plan in its probability field. Cite the statement defining those shares in responsive_shares. Check distribution_complete against the list of proposed plans, separately from the historical design. Neither an observed frequency nor a list of conditional probabilities establishes the target's overall shares. Keep information about how the choice depends on circumstances in the rule and description. A qualitative explanation of why the choice and outcome can be related belongs in STUDY_CONTEXT. Do not duplicate it as a new adopted restriction. Preserve separate causal assumptions, conditional distributions, quantitative restrictions and any changes beyond assignment in their own fields or remaining. The source audit must check both errors. Keep all exact population means by unit and full assignment in exact_means, including plans not selected by the target. Never substitute sample means.

study.period 单列评价时期；fixed_background 只放目标固定的处理前背景，不把它改成需要平均的协变量。network 按完整名册和关系文件保留，未知留空，不推断遗漏边不存在。target.weights 明确保留评价权重；已明确所有对象等权可写精确的1/n，未评价对象只有明确不参与时才填0。不自动归一化。
outcome_bounds是单独的顶层读取字段。每条范围记录站点（null表示全站共用）、下限、上限、单位、range_basis和assignment_scope。只有range_basis=DECLARED_SUPPORT且assignment_scope=ALL_ASSIGNMENTS时，才可作为潜在产量的范围。SAMPLE_EXTREMA只是样本最大/最小值，不能当作总体适用范围；若材料只给出样本极值，保留该事实并追问实际适用范围。研究者另补的范围须在后续单独确认，不能伪装成原文证据。
information：总体资料用 SYMBOLIC_POPULATION_OPERATOR；样本用 FINITE_SAMPLE，符号总体公式不需要数值结果。
NODE_FULL_LAW表示每个结果与整个处理向量的总体联合律；FULL_JOINT_LAW表示全部结果与整个处理向量的联合律；ASSIGNMENT_NODE_MEANS只涵盖assignment_cells列出的完整安排。
NODE_SIGNATURE_MEANS表示本人和同伴状态格子的总体条件均值。signature_cells逐一保留资料实际覆盖的node、own、exposure，不能按目标补出没有提供的格子；其他算子留空。这个算子需要明确exposure定义和独立记录的mean_sufficiency许可才能外推完整政策，不能从分组统计自动批准充分性。完整总体律也可与均值充分性共同使用。均值无需填写数值，保留符号信息身份。
information.complete只问原文已给资料的覆盖清单是否完整保留；不要求所有理论格子有资料，不要求目标已能识别。给出了完整格子清单但只有部分状态有信息，可以complete=true；具体目标是否有信息由原数学库检查。范围核对字段mean_constraints按分派合同只指额外均值等式/顺序，不包含单独登记的mean_sufficiency；不能因此将它误报为NOT_STATED与采用充分性冲突。
观察性策略合同需要完整的实际安排概率表及每个正概率安排下各对象的总体条件均值算子，operator=OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS。这些均值可为符号，不编数值。assignment_masses保留全部正概率行，亦登记这些行的条件均值覆盖；assignment_cells留空，不重复抄写同一名单。边际概率不擅自相乘。same_scope核对对象、结果、时期和固定背景，不表示目标安排有支持。

conditions逐项记录consistency、fixed_network、finite_means，以及实验的randomization或观察性的full_vector_exchangeability。均值签名充分性如原文采用，另记mean_sufficiency，实际范围单独保存在mean_sufficiency_scope，并引用原文：covered_nodes仅含明确采用的对象；scope按原文区分ALL_BINARY_ASSIGNMENTS（所有完整安排）、LISTED_ASSIGNMENTS（仅某些安排）或UNKNOWN。只对A采用而B、C、D不采用，covered_nodes只能为[A]，不得按目标名单扩展；仅试点安排成立不能升级为所有安排成立。LISTED_ASSIGNMENTS逐份保留assignments，其他范围留空。未知范围不补齐；这项假设尚未决定或不采用时可以scope=null，不根据分组表自动采用。二阶段设计另外记录first_stage_exclusion。未知条件保留UNKNOWN，不能自行批准。
randomization的科学含义是完整处理向量与所有潜在结果独立；仅给各对象独立抽签及其概率是design信息，不能单独当作这项科学许可的引文。原文另有明确采用声明时，statement和evidence应保留该声明；后续只补概率不应覆盖或替换原有科学声明。独立复核也须区分这两个含义，缺科学声明时保持UNKNOWN。
ADOPTED采用；NOT_ADOPTED不采用（不代表为假）；UNDECIDED尚未决定；UNKNOWN未说明；CONTRADICTED明确冲突。full_vector_exchangeability是固定背景下整个实际使用名单与各完整安排的潜在结果可比较，不等于只说明本人使用无混杂。
complete_bounded_model记录原文是否明确声明资料与科学限制已列全，随机试验和观察性研究都可填写；未说明时记UNKNOWN。它是求最紧界限需要核对的模型范围声明，不是新增数值限制，不应删除、降为备注或仅因当前点识别路线用不到而报错。已有额外限制仍须逐项保留。观察性材料明确不采用full_vector_exchangeability时可以核对完整有界模型；随机试验的完整政策在设计支持之外也可能用已给完整安排总体均值与结果范围求界，不需替用户采用均值充分性。
新增产量界限只接一张固定完整排班表。study.outcome_unit填写所问结果的单位。每条范围另填period；只有原文明示范围涵盖所问时期才与study.period对齐。原文只给往期范围就保留往期。各站上下限均按原单位抄录，只有原文或后续回答给出明确换算时才填outcome_unit_conversions（from_unit、to_unit、factor及原句）。每班计数是非负整数，均值可以有小数。二元结果明确给定的更窄范围也要保留。
在conditions中用selection_on_potential_outcomes_allowed单列“研究允许实际排班与站点潜在产量有关”的原句及采用状态；它表示模型允许相关，不声称实际存在相关。原文只说观察性、不采用无混杂或列出所有限制，均不能自动把这项记为ADOPTED。
researcher_supplied_outcome_bounds仅记录研究者在原问或后续答复中明确提出的附加范围，每行填period、unit和实际reply_source_id（question或系统提供的user_reply_编号，可带行号）。外部资料中的原始产能填outcome_bounds。追加的研究条件和原文范围分别确认、同时成立；不同站点可分别补齐。不得用新范围覆盖仍有效的协议。

For each future lottery over complete plans, keep its stated choice rule in target.value.draw_rule or reference_draw_rule with the original source citation. Preserve what varies and what stays fixed in the target description. An external draw independent of outcomes with prespecified probabilities defines the intervention being evaluated. It gives no approval for historical randomization or exchangeability. Check these facts separately in the audit. If the probability of choosing a plan depends on performance or context, preserve that dependence as RESPONSIVE even when marginal percentages are available. Keep an unclear stated choice rule UNRESOLVED. Do not infer a rule from historical data or invent one for a list of weights. Additional changes to outcome mechanisms, restrictions across plans and unresolved scientific claims still require their own fields or remaining. Never put substantive claims only in material_notes.

研究以单个时期的安排解释当期结果，原文明示其他时期的安排不影响本期时，在 conditions 中按 single_period_response 保留原句和采用状态，并核实适用时期。跨期结果独立、各期均值相同、跨对象排除、滞后效应和多期政策等更强或不同的限制仍需单列。
任何其他科学限制完整放remaining，不能遗漏或移到material_notes。没有其他限制不制造一条额外限制。material_notes可以保存数据说明及输出要求；与information一致重复不是误读。用户的后续回答可解决未知项，但不能无声覆盖明确矛盾。

完整安排政策使用整个处理向量；未采用均值充分性时，不需要另给暴露分组。单纯说“允许对象间相互影响”“不限制影响只看邻居人数”没有新增等式、独立性或排除限制，可作为STUDY_CONTEXT保留，不能制造interference_scope等ADOPTED限制；这也不表示影响必然存在。相反，“没有相互影响”“只受指定邻居影响”“同伴状态相同则均值相同”确实缩小模型，必须保留为科学条件，不能降为备注。
design等专用字段已经表达的缺项保留null/UNKNOWN，不在remaining重复为一项待采用的科学限制。历史抽签规则未知不表示目标固定政策还缺选择概率。只有原文另有无法表达的限制才放remaining；不知道一项当前方法用不到的可选定义，不自动产生额外限制。来源复核须检查这些区分，不能要求用户为模型错误补条件。

两份完整政策或有限政策混合的差：quantity=DIFFERENCE，components为第一端，reference_components为第二端，方向为第一端减第二端。每端混合概率分别合计1，不能把第二端写成负概率。均值没有第二端。观察性材料也可评价这些政策；政策选择概率不是历史采用概率，每份政策须使用原观察律单独核验支持。两端共同采用同一名单、权重、结果、时期和科学条件；不同研究不可合并。

结果本身的规定取值范围（例如比例0到1、评分的量表上下限）填outcome_bounds，明确引用范围、单位、时期、适用对象与安排；不要在remaining重复。样本最大最小必须标SAMPLE_EXTREMA，不作为潜在结果范围。跨安排均值相等、效果不降、均值顺序等关系不是结果取值域，仍须保留为科学限制。有限均值条件的范围按原文填写，不因某项已给有限均值而扩大到所有对象/安排。

共同处理前变量按其总体分布平均时，用averaging逐层保留标签、总体权重和该层完整安排的条件概率，固定背景不写成“C固定为某值”。population_complete只在总体层次已列全时true；pretreatment和shared_distribution按原文。此时information.assignment_masses留空（各层的规律在averaging），不能任取一层当共同规律。条件full_vector_exchangeability明确保留“给定何变量”的原句与范围。只有固定背景的题averaging=null。
精确总体条件均值表逐行保留在exact_means，并按context+完整assignment+node对齐，分数保持精确，不算答案；信息operator及覆盖仍分别记录。对符号总体算子可不提供数值；不要因缺数值追问只求公式的用户。不能把原文提供的总体表当成合同外信息，也不能把有限样本/经验频率升级为总体数值。

范围的适用性须按语义核对：结果定义本身的限值（例如二元0/1、成功比例的0到1、规定评分量表）随同一定义适用于任一安排，assignment_scope=ALL_ASSIGNMENTS，不要求用户额外重复“所有安排”四个字，也不新增科学假设。只给当期实际结果范围、观察均值范围或样本极值时不得作此解释，保留OBSERVED_ASSIGNMENTS_ONLY或SAMPLE_EXTREMA；原文明确限定某些安排时也不能扩大。

实验资料若明确列出原设计的完整安排概率，可在information.assignment_masses保留，程序会逐行与design精确核对；这不是观察性研究的判据。不要为消除重复而丢掉原文数字，也不能把未来政策混合概率写成原设计概率。

未来方案比例给定范围时，分别保留在每个component.probability_bounds=[下限,上限]，probability=null；不擅自取中点，不把它当历史抽签概率，也不因尚未选择一个点就让用户补上点值。该端仍须保留全部备选方案且distribution_complete=true。比例范围加每端合计1共同定义所问范围，不是对结果均值的额外限制；每份政策的均值是否可识别仍由库分别检查。有精确总体均值时保留exact_means；只有样本仍为FINITE_SAMPLE。
完整的历史安排概率表可以等价表达某个已有设计。只给各对象边际概率不足以推出独立；原文给全表时可以依据全部行读取等价的Design，同时在information.assignment_masses保留所有实际行供确定性核对，不要求原文额外写设计名称。

有限样本资料以operator=FINITE_SAMPLE、availability=FINITE_SAMPLE保留，observation分别记录完整处理名单、结果是否对应同一安排、所列结果对象是否完整记录。信息的complete指实际覆盖是否列全，不是样本覆盖所有可能安排。对随机试验，审核通过的完整观测范围可用于核验总体观测律的符号公式；实际样本不升级为已知总体数值。没有完整观测、存在选择性记录或缺失时据实保留。固定完整政策不需要为了套用分组均值而补充同伴分组或均值充分性；若原设计不支持目标政策，保留这条方法边界。
