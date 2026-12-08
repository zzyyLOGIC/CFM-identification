# 有限均值联合求界：Lean 核验小试点

本目录不替换任何数学 Core，也不接入网页默认路径。Python 原求解器仍生成证书，导出器把**原始问题**和原证书转换给独立的纯 Lean 检查器。

依赖固定为 Lean 4.33.1、[LPVerify](https://github.com/leanprover/lp-verify/tree/1131b0a11c683d4833cd735c83157a32952ad3aa) 提交 `1131b0a11c683d4833cd735c83157a32952ad3aa`、其 LPCore 提交 `8b6d241bc84e54357aa6628f1b18ff795d53de7e`。遵守上游 Apache-2.0 许可；本项目未复制上游源码。未链接 SoPlex/C++，未引入优化器作为证明公理。

## 证明范围

- 有理数线性约束、坐标上下界、已知均值和目标常数项均保留。
- 下端点：可行解＋对偶证书证明全局最小，并核对声称的数值。
- 上端点：对目标取负后同样证明全局最优，并核对原目标的数值。
- 矛盾条件：Farkas 证书证明所编码的有限线性系统不可行。
- 实例证明使用 `decide +kernel`，没有 `sorry`、`native_decide` 或自定义公理。有效实例的 `#print axioms` 只列出 Lean 标准公理 `propext`、`Classical.choice`、`Quot.sound`。

**尚未形式化**：原文到规格的读取、科学假设的真实性、因果问题到这个 LP 的等价性、Python 导出器的正确性。问题指纹保留来源绑定，但指纹本身不证明数学等价。Lean 当前检查的是有理数 LP，尚未单独形式化向实数可行域的提升，也没有形式化统计置信区间。

例如，如果导出时把四家店的前提错误扩大到全体，正确的 LP 证书也救不了原题。因此科学审核和原有证书重放继续保留，不能由 Lean 标签代替。

## 运行

先在此目录执行 `lake update`、`lake build LPVerify`，需要获取上述两个固定依赖。再在 identification 目录导出现有问题/证书：

```text
python -m research_partial.lean_joint_export problem.json certificate.json <新的输出目录>
```

回到此 Lean 目录：

```text
lake env lean <输出目录>/Certificate.lean
```

完整的正负例试点可在 identification 目录运行：

```text
python -m research_partial.run_joint_pilot --lake <lake可执行文件> --lean-project research_partial/lean_pilot --output <新的本地结果目录>
```

该命令同时保存四次条件对照及十四份 Lean 检查结果。依赖找不到、工具启动失败或超时均记为试验失败，不当作“成功拦截反例”。

退出码非零、超时或出现 `sorryAx` 都不能记为通过。导出成功只表示产生了文件；`binding.json` 的 `lean_executed` 初始为 false，不冒充已经核验。

本轮实测 6 份有效证书（普通界、均值顺序、联合限制、点值、矛盾、非零目标偏移）通过；8 份篡改证书被拒绝（端点、端点世界、对偶权重、负权重、目标、约束、常数项、Farkas）。反例故意重算了 JSON 指纹，保证测试并非仅靠哈希拒绝。

每份两变量小实例约 3.2–3.5 秒，包含 Windows 启动 Lean；这是小试点，不是大规模性能保证。后续先用真实来源对应的有限均值问题检验导出，再决定是否接入可选核验按钮，不急于把整个因果库搬到 Lean。
