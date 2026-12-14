"""Source-based interpretation of a fixed evaluation roster; never admission."""
from .network_evidence import FRAME_RULE

RULE = (
    '本字段核对评价对象的选择规则是否在处理前已确定，不是询问用户何时提出问题。'
    '原文明确评价处理前研究名册的全体，或按已确定的处理前规则选择子集，且不随本轮实际处理或结果改变时，'
    '可据这些材料记录true；用户在试点结束后提出同一固定总体问题，不因此记为未知。'
    '必须同时有评价范围和名册/选择规则的处理前依据，单独存在名单、名单等于study.nodes、'
    '随机抽签或网络固定，都不足以证明这个字段。若按本轮实际中签、启用、回访结果或表现筛选评价对象，'
    '记录false；选择依据不明则为null，材料冲突另记unresolved。回访记录的覆盖名单不替代评价名单。'
    'source_ids引用支持判断的原文；这是待审核的读取声明，不是科学批准。')

QUESTION = ('本次评价的是处理前研究名单中的全体／事先确定的小组，'
            '还是按本轮实际启用、回访或结果筛选出的对象？请说明选择依据；不需要提供提出问题的日期。')

# Shared by reading, source audit and proposed-question review. These are
# interpretation rules, not inferred premises or an approval of any roster.
TIMING_SCOPES = (
    FRAME_RULE +
    '分别核对三个对象的时间依据：关系网、评价对象的选择规则、评价权重的确定规则。'
    '关系网在处理前记录或固定，只说明关系网；协变量在处理前测量，只说明协变量。'
    '两者都不能证明评价名单或权重在处理前确定，即使这些内容写在同一段。'
    '列出对象编号、评价全体、给出等权，也不能单独证明研究名册的处理前依据。'
    '评价明确的处理前研究名册全体，并给出等权时，可按原合同保留固定评价规则；'
    '提问时间或根据既定规则计算权重的时间，不等于选择对象或确定权重规则的时间。'
    '针对子群或不等权，须核对它们各自的选择/加权依据，不能借用关系网的时间。'
    '未说明相关依据时保留未知，不能因通常做法推断true。'
    '复核已引用的原文是否真正说明当前字段；出现其他对象的“处理前”字样不构成读取遗漏。')


def audit_context():
    return dict(population_rule=RULE, timing_scopes=TIMING_SCOPES,
                approval=False, missing_population_question=QUESTION)

def field_constraints(paths):
    path='/target/population_fixed_before_assignment'
    return [dict(field_path=path,description=RULE)] if any(
        p=='' or p==path or p.startswith(path+'/') or path.startswith(p+'/') for p in paths) else []
