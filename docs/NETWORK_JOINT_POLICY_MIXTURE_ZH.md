# 有限随机名单的联合政策均值

网络联合均值入口现允许将固定名单替换为有限抽签方案。原 `first`、`second` 字典保持兼容，也可传入列表，每项为 `{"assignment":{"A":1,"B":1},"probability":"1/2"}`。每张名单必须完整覆盖网络节点并使用整数0/1，每套概率非负、精确和为1。重复名单允许累加，零概率名单仍检查完整性。概率错误不会自动归一化。

历史抽签方式放在 `design`，未来名单概率放在 `first`、`second`，门店评价权重放在 `weights`。两套方案必须评价同一批对象、同一时期的同一结果，并使用相同权重。比较方向为 `first - second`；`second=null` 时只求第一套方案的均值。范围有差异时应由来源审核指出，不能自行合并。

对名单 z、门店 i，由已有暴露映射计算坐标 c(i,z)。目标为

`sum_i sum_z w_i (q_first(z) - q_second(z)) m[c(i,z)]`。

只评价一套方案时，第二套系数取零。相同坐标共用均值，需要原文采用均值充分性并通过科学审核。全部可实现坐标、已知总体均值和约束交给现有 `finite_mean_joint` 求界器，直接求差值的上下界。目标抵消为零时，仍检查约束是否可行。

验证器从原始名单重新计算暴露和目标系数，随后由原数学验证器检查端点及对偶或不可行证书。概率、名单、条件和来源均纳入摘要；改变概率后，旧审核和证书不能继续使用。

以任务书中的 x+y=1 为例，半数抽取两张名单的均值为 (x+y)/2=1/2。都促销概率改为 3/4 后，均值为 3x/4+y/4=1/4+x/2；x 在 [0,1] 内，所以界为 [1/4,3/4]。两方案之差为 x/2-1/4，界为 [-1/4,1/4]。两端分别由 (x,y)=(0,1)、(1,0) 达到。再给定 x=1，正向差值为 1/4，反向为 -1/4。

## 重跑合成验收

在仓库根目录运行，输出目录必须尚不存在。

```powershell
python -m examples.store_policy_mixture --allow-synthetic-reviews --output outputs/store_policy_mixture
python -m pytest demo/tests/test_joint_policy_mixture.py demo/tests/test_joint_natural_entry.py -q
```

示例从门店促销原文开始，保存原文、实际读取请求、固定合成候选、来源审核、合成科学审核及包含证书的最终结果。未调用真实模型，固定候选不能作为模型首答，合成审核不能作为真实研究者批准。

| 案例 | 应得结果 |
|---|---|
| 各抽一半且 x+y=1 | POINT，1/2 |
| 都促销概率3/4 | PARTIAL，[1/4,3/4] |
| 3/4方案减1/2方案 | PARTIAL，[-1/4,1/4] |
| 额外采用x=1 | POINT，1/4 |
| 上例交换两套方案 | POINT，-1/4 |
| 同一方案且条件矛盾 | INCOMPATIBLE |

回归另覆盖名单顺序变化、非法概率、零质量不完整名单、旧固定名单和改概率后的证书失效。

暴露映射参考 Aronow 与 Samii (2017), *Estimating Average Causal Effects Under General Interference, with Application to a Social Network Experiment*, https://arxiv.org/abs/1305.6156 。概率加权目标按上式构造，求界沿用项目的有限均值模型。证书验证模型内的计算，不证明业务中的科学假设成立。
