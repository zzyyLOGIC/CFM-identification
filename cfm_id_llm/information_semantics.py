"""Source roles shared by the network reader, independent audit and gap review.

Check descriptions of evidence. Never derive a population claim from a
filename, numeric value, proposed intervention or scientific decision.
"""
from copy import deepcopy
import json

SOURCE_ROLES = """Network data: classify each source by what its numbers represent.
* Observations, observed counts, sample rates, fitted predictions and estimates are finite
  records or summaries, even with every unit present or many decimal places.
  A description of how to record or code an outcome alone supplies no sample.
* A study can supply an exact population quantity or define a probability within its
  stated model. Preserve what variable it describes. A recorded rate without a clear
  basis stays unknown. A symbolic law does not require a numeric table. Preserve
  both sources when a study actually gives records as well as a population law.
* Distinguish the original assignment probabilities, realized assignments, proposed plan
  shares and outcome information. None is a substitute for another. A list of assignments
  with probabilities alone supplies no outcome means. A mean is not a joint distribution.
* Record the actual unit and treatment coverage separately. A recording protocol does not
  prove a causal assumption. Refusal of an assumption does not reclassify the data.
Use the original source for each distinction. Keep conflicting claims and uncertainty."""


def without_repeated_roles(first, second):
    """When composing prompts retain one complete copy, never trim evidence."""
    if SOURCE_ROLES in first:
        return second.replace(SOURCE_ROLES, '')
    return second


SINGLE_POLICY_SOURCE = (
    'This policy contract has one information claim. Distinguish what was logged '
    'from which quantities the study makes available for this analysis. When a '
    'population source is supplied, cite a description of how actual outcomes '
    'were logged separately in material_notes (DATA_DESCRIPTION), retaining the '
    'linkage, coverage and any gaps. A description alone does not provide a '
    'second table. If records are the available information, retain FINITE_SAMPLE '
    'and the observation facts even without row values. If both sources are '
    'supplied for analysis, preserve both and flag an unsupported combination '
    'when one claim cannot express them. Never replace sample data by population '
    'values, infer causal conditions from logging, or omit an additional restriction.')

ASSIGNMENT_RISK_RULE = (
    'For a binary event, distinguish the probability of success GIVEN each complete '
    'allocation from the probability OF drawing the allocation. Use BINARY_RISK_BY_ASSIGNMENT '
    'for exact population chances of the stated event for each covered unit under EVERY '
    'complete schedule, including a symbolic source with no numbers pasted. For this '
    'operator use SYMBOLIC_POPULATION_OPERATOR, list the covered outcome_nodes and leave '
    'arm_cells empty. Verify the outcome, event coding, population, period and source scope. '
    'Keep an unknown lottery parameter in design, even when all the risks are known. '
    'Do not assert a joint distribution with assignments, a joint outcome vector or '
    'complete coverage from a subset, a sample, an exposure average, or marginal rates. '
    'If a joint law is supplied directly, retain its stronger information.'
)

LOCAL_DISTRIBUTION_SCOPE = """For local means and their differences, separate two questions.
1. Does a population distribution link each covered unit's measured outcome to
the complete assignment? Identify the covered units from the source. If so,
NODE_FULL_LAW (results=SEPARATE_OUTCOMES) represents these P(Y_i,T) links;
it makes no assertion about dependence between units' outcomes.
2. Is the entire outcome vector explicitly distributed together with T?
If yes, retain FULL_JOINT_LAW (JOINT_OUTCOMES). If only the first fact is
established, retain the per-unit links. Note any unstated dependence in
material_notes. It is not a gap for these means. Never assume independence.
If linkage, coverage or population status is unresolved, preserve the gap and
ask about that fact. Do not infer links from an assignment file, unpaired
marginals, averages, sample frequencies or the target. A definition of how
outcomes are recorded does not itself supply a separate sample."""

# Expected components of an independently described source. A missing component
# is deliberately unconstrained; all other components must match separately.
OPERATOR_SCOPE = {
    'BINARY_RISK_BY_ASSIGNMENT': ('BINARY_RISK_ALL_ASSIGNMENTS','SEPARATE_OUTCOMES','FULL_ASSIGNMENT'),
    'NODE_FULL_LAW': ('DISTRIBUTION','SEPARATE_OUTCOMES','FULL_ASSIGNMENT'),
    'FULL_JOINT_LAW': ('DISTRIBUTION','JOINT_OUTCOMES','FULL_ASSIGNMENT'),
    'NODE_ARM_MEANS': ('MEANS',None,'OWN_AND_EXPOSURE'),
    'NODE_SIGNATURE_MEANS': ('MEANS',None,'OWN_AND_EXPOSURE'),
    'ASSIGNMENT_NODE_MEANS': ('MEANS',None,'FULL_ASSIGNMENT'),
    'OBSERVATIONAL_ASSIGNMENT_NODE_CONDITIONAL_MEANS': ('MEANS',None,'FULL_ASSIGNMENT'),
}
AVAILABILITY = {'SYMBOLIC_POPULATION_OPERATOR':'POPULATION',
                'FINITE_SAMPLE':'FINITE_SAMPLE', 'UNKNOWN':'UNKNOWN'}


def population_means(value):
    """Check the type of a claim, never the truth or event direction of its values."""
    return (value.get('availability') == 'SYMBOLIC_POPULATION_OPERATOR'
            and OPERATOR_SCOPE.get(value.get('operator'), (None,))[0] == 'MEANS')


def separate_records(schema):
    """Raw records and population operators must keep distinct evidence."""
    info = schema['$defs']['Information']
    info.setdefault('allOf', []).append({
        'if': {'properties': {'availability': {'const': 'SYMBOLIC_POPULATION_OPERATOR'}}},
        'then': {'properties': {'observation': {'type': 'null'}}},
    })


def source_differences(value, scope):
    """Compare two descriptions, never correct one by copying the other."""
    errors = []
    if AVAILABILITY[value['availability']] != scope['nature']:
        errors.append('总体/样本性质')
    operator = value['operator']
    if scope['statistic']=='BINARY_RISK_ALL_ASSIGNMENTS' and operator!='BINARY_RISK_BY_ASSIGNMENT':
        errors.append('单独给定完整安排的事件概率')
    expected = OPERATOR_SCOPE.get(operator)
    if expected:
        for key, want in zip(('statistic','results','treatments'), expected):
            if want and scope[key] != want:
                errors.append(key)
        if scope['nature'] != 'POPULATION':
            errors.append('总体算子被用于非总体来源')
    if operator == 'FINITE_SAMPLE' and scope['nature'] != 'FINITE_SAMPLE':
        errors.append('样本算子与来源性质不同')
    observation = value.get('observation') or {}
    if observation.get('complete_assignment_recorded') is True and scope['treatments']!='FULL_ASSIGNMENT':
        errors.append('样本完整处理名单与来源不一致')
    if observation.get('outcomes_with_assignment') is True and scope['statistic']!='RECORDS':
        errors.append('共同观测声明需要逐条记录，汇总均值不能替代')
    if set(value['outcome_nodes']) != set(scope['outcome_nodes']):
        errors.append('结果对象覆盖')
    return errors


def claim_conflicts(value):
    """Internal contradictions that cannot be settled by an auditor saying MATCH."""
    errors = []
    if len(value['outcome_nodes']) != len(set(value['outcome_nodes'])):
        errors.append('重复的结果对象')
    if value['availability'] != 'SYMBOLIC_POPULATION_OPERATOR':
        if value.get('arm_cells') or value.get('signature_cells') or value.get('assignment_cells'):
            errors.append('未声明总体信息却列出了总体均值格子')
    elif value.get('observation') is not None:
        errors.append('同一资料项混有总体信息和逐条记录，须分别保留来源与范围')
    return errors


def has_uploaded_network(case):
    return any(s.get('source_id') == 'uploaded_network' for s in case.get('sources', ()))


def roles_for(case):
    """The mixed reader can also receive graph-only problems."""
    if has_uploaded_network(case):
        return '\n' + SOURCE_ROLES
    return ''


GUIDANCE = SOURCE_ROLES + '\n' + '''总体信息范围的读取顺序（解释字段，不是业务事实或科学许可）：
先区分材料给的是总体层面的分布/均值，还是有限样本记录、频数、回归估计及置信区间。样本数再大、估计再精确也只能保留为FINITE_SAMPLE。已明确给定的符号总体分布或总体均值用SYMBOLIC_POPULATION_OPERATOR；没有数值不构成此类符号识别的缺项，不为此追问数值分布或界限。
再区分一份分布里放了哪些结果变量。NODE_FULL_LAW和FULL_JOINT_LAW都含完整处理向量T；区别不在T是否完整，而在结果是单个Y_i还是全部结果向量。NODE_FULL_LAW的full指每个对象的结果与完整T的分布，不指所有对象结果联合出现。
NODE_FULL_LAW是一组逐对象的总体分布{P(Y_i,T|W):i属于已声明对象集}。即使每个对象各有一份这样的分布，也不等于知道P(Y_1,...,Y_n,T|W)：还未给出结果之间的联合依赖。不得假定结果独立来拼接这些分布。outcome_nodes只列这些单对象分布实际覆盖的对象。
FULL_JOINT_LAW只在原文提供全部结果变量在同一分布中联合出现、并与完整T联合的总体分布时填写。保留这份较强信息本身，不能因目标只用均值就把它改报为逐对象分布或均值清单。对结果向量及完整名单的联合分布、全部结果一起发生的各种组合与名单的联合概率，均按其实际变量范围读取。
仅有(Y_i,T_i)或两两边际，缺少完整T时，不能填NODE_FULL_LAW；已知历史分配律也不自动补齐这种联合关系。明确属于当前类别未覆盖的信息用OTHER，并在备注保留准确范围；原文没说清变量范围时用UNKNOWN，不猜成最强或最弱类型。
只有均值就保留均值表示。完整名单格子下的逐对象总体条件均值用ASSIGNMENT_NODE_MEANS，只填写原文列明的完整assignment_cells；本人处理/已定义暴露格子下的总体均值用NODE_SIGNATURE_MEANS，只填写已列明的node/own/exposure格子。不得把均值表改成完整分布，不凭目标或设计支持补造格子。来源含不同对象的不同格子覆盖时应分条保留，不能通过合并生成不存在的交叉覆盖。
同一来源、同一范围的一份信息不重复列出为多种强弱表示。材料明确有多种不同来源/范围时逐项保留。来源明确但总体或样本性质、结果对象、处理范围尚未明确时，保留UNKNOWN及实际缺项；完全未给总体信息来源时information=[]。目标评价全体不意味着信息也覆盖全体。
这些说明不证明原文陈述为真，也不替代A4审核、科学条件审核或数学支持检查。不得引用本说明作为source_ids，不得根据预期识别结果选择信息类别。'''


def with_information_scope(request):
    """Return a new request with explanatory text, leaving the wire unchanged."""
    result=deepcopy(request)
    body=json.loads(result['user'])
    props=body['output_schema']['$defs']['Information']['properties']
    props['operator']['description']=(
        '先看总体/样本，再看结果变量的联合范围。NODE_FULL_LAW=分别知道每个指定对象(Y_i,完整T)的总体分布；'
        'FULL_JOINT_LAW=全部结果向量与完整T在同一个总体分布中联合出现。完整T本身不区分二者。'
        '只有格子均值用对应MEANS，有限样本用FINITE_SAMPLE，范围未明用UNKNOWN；不能自动拼接或降格。')
    props['availability']['description']='符号总体对象无需给数值。有限样本/估计不能升级为总体；未说明性质为UNKNOWN。'
    props['outcome_nodes']['description']='该项信息原文明示覆盖的结果对象；不从研究名单或目标评价人群补全。'
    props['assignment_cells']['description']='仅ASSIGNMENT_NODE_MEANS：按study.nodes顺序记录原文明确列出的完整处理格子，不枚举未提供格子。'
    props['signature_cells']['description']='仅NODE_SIGNATURE_MEANS：保留原文明示的对象、本人处理、暴露及给定的精确总体值；不补全格子。'
    result['system']+='\n\n'+without_repeated_roles(result['system'], GUIDANCE)
    result['user']=json.dumps(body,ensure_ascii=False)
    return result
