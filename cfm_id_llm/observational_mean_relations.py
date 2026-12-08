"""Source claims about the original two potential means; never permissions."""
from typing import Literal
from pydantic import Field, field_validator
from .network_policy_reading import Record, Cited, exact_number


class MeanTerm(Record):
    side: Literal['FIRST','SECOND']
    coefficient: str

    @field_validator('coefficient')
    @classmethod
    def number(cls,v):
        exact_number(v)
        return v


class MeanStratum(Record):
    label: str | None = None
    own_feature: int | None = None
    neighbor_feature_count: int | None = None


class MeanScope(Record):
    nodes: list[str]
    node_aggregation: Literal['EQUAL_MEAN','EACH','OTHER','UNKNOWN']
    stratum_aggregation: Literal['POPULATION_MEAN','EACH','SPECIFIC','OTHER','UNKNOWN']
    stratum: MeanStratum | None


class MeanRelation(Cited):
    id: str = Field(pattern=r'^[A-Za-z][A-Za-z0-9_]{0,39}$')
    description: str = Field(min_length=1)
    adoption: Literal['ADOPTED','NOT_ADOPTED','UNDECIDED']
    role: Literal['RESEARCH_ASSUMPTION','POPULATION_INFORMATION','OTHER','UNKNOWN']
    quantity: Literal['POTENTIAL_MEANS','OBSERVED_MEANS','INDIVIDUAL_OUTCOMES','OTHER','UNKNOWN']
    terms: list[MeanTerm] = Field(min_length=1,max_length=2)
    relation: Literal['EQ','LE','GE','ABS_LE','OTHER','UNKNOWN']
    rhs: str | None
    unit: str | None
    scope: MeanScope

    @field_validator('rhs')
    @classmethod
    def number(cls,v):
        exact_number(v)
        return v


GUIDANCE='''mean_relations只记录原文明确声明的、涉及本题两端潜在平均结果的关系；没有则[]，不为了求界新增条件。
terms.side=FIRST/SECOND引用target.first/second，coefficient保留原线性系数及比较方向。均值相等用EQ；不低于用GE；不超过用LE；差的绝对值不超过用ABS_LE，不把单侧“最多提高”变成绝对值。rhs与unit保留原结果单位，二元概率用比例（5个百分点=1/20）。不是这种关系的额外条件仍完整保留additional_restrictions，不硬套字段。
scope.nodes只列原声明覆盖的评价对象。node_aggregation=EQUAL_MEAN表示这些对象平均；EACH表示逐个对象都满足。stratum_aggregation=POPULATION_MEAN表示按原总体分层占比平均后满足；EACH表示每个处理前分层分别满足（仅与逐对象EACH组合）；SPECIFIC表示只在明确指定分层，stratum填原label或局部特征的own_feature/neighbor_feature_count。其余模式stratum=null。缺范围保留UNKNOWN，不能将总体平均条件变成逐人逐层条件。
quantity=POTENTIAL_MEANS仅限潜在总体均值关系；逐人结果单调性、观察均值关系不等同于它。role=RESEARCH_ASSUMPTION是本次采用的研究限制，POPULATION_INFORMATION是给定总体事实（不可作为假设撤去）。未知保留UNKNOWN。采用ADOPTED、不采用NOT_ADOPTED、未决定UNDECIDED分别记录；只确认引用含义，不批准科学条件。
每条关系的source_ids必须共同支持系数、方向、单位、范围、角色和采用决定。完整表达的关系不重复到additional_restrictions；未表达的真实限制仍保留。读取与复核必须逐项核对以上区别。
内容、范围和采用态度已经明确的定量关系，即使联立可能不相容，也要逐条完整记录。可行性由数学库核验；不能仅因它们可能相互冲突就放入unresolved。原文态度或含义本身矛盾、无法确定时才保留读取疑点。'''
