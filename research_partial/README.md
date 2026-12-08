# PARTIAL 研究试验与早期兼容示例

本目录的研究脚本不自动批准科学条件，也不改变原数学 Core。有向事件和配对网络已接入公共 API、普通文字与文件入口；条件对照是原分析之后的可选操作。下面早期审计和试点记录保留当时状态，不能将历史“未接入”描述当作当前支持边界。

## 当前入口

- [条件对照支持说明](CONDITION_COMPARISON_STATUS_ZH.md)：按原分析列出可以改变的条件、资料要求、输出含义及未接入项；这是当前范围的统一入口。
- [两项真实研究的网页演示](https://github.com/autoCFM/autoCFM_Research/blob/3ce1441/web_demo/ID_RESEARCH_DEMO_ZH.md)：五校普通数据／关系文件、Centola 配对汇总；包括缺信息后的继续及可选对照。
- [分层与局部特征平均的有界结果](ADJUSTED_LOCAL_BOUNDS_ZH.md)：二元及有定义范围的连续结果，撤去或放宽可比性；不把样本范围当潜在结果范围。
- [部分分配概率资料](PARTIAL_ASSIGNMENT_INFORMATION_ZH.md)：保留完整人群占比、已知概率与混合权重；未知规律不补默认值，复用现有概率计算和求界器。

## 专题说明与历史记录

下列专题记录保留其核对范围。标明“早期”的文章记载当时进度，不覆盖上述当前入口。

- [均值条件对照的共用转换](MEAN_RESTRICTION_EDITS_ZH.md)：有限均值限制、网络均值关系、配对网络与有向事件共用数值／符号偏差转换；保留各路线的来源与条件审核，不按业务例子新增求解分支。

- [网络假设放宽的文献与实现记录](../literature_support/assumption_relaxation/README_ZH.md)：固定7份来源的阅读版本、章节、支持和不支持的内容；核对五校、Centola及观察性网络候选，不把有限样本改填成总体信息，不把原题没有的假设做成开关。

- [复用已有政策识别路线的条件对照](ROUTE_CONDITION_COMPARISON_ZH.md)：撤去均值充分性后重查完整安排方法；观察性二元结果撤去可比性后复用保守求界。保留原材料、人群、目标及其余条件，不追加 LLM 请求；缺资料、方法不支持与不可识别证明分别处理。

- [固定名额的保守区间与条件曲线](DIRECTED_CONFIDENCE_ZH.md)：非负 HT、Markov 和联合概率界，不新增学生/学校独立性；同时覆盖原目标与整条偏差轴，通常很宽。范围由用户明确声明，统计依据与因果证书分开；HAC 保留为单独数值参考。

- [学校真实网络的作者结果复现](LEUNG_NETWORK_REPRODUCTION_ZH.md)：Leung（2022）的五校任务，3,306条记录和有向提名；明确规格网页、实际采用决定、证书核验和原HT已贯通，复现0.1500及0.0407。不替代Paluck原四暴露题，不冒充PFN。
- [同一目标的条件对照](LEUNG_CONDITION_COMPARISON_ZH.md)：必要前提未决定/不采用时原路线停止；另行声明均值连接偏差后复用符号求界器计算保守外界。总体界限公式与样本端点代入分开，不宣称网络sharp或置信区间。
- [有向事件条件合同](../docs/DIRECTED_EVENT_CONTRACT_ZH.md)：`cfm_id/directed_event_*` 保留有向来源、目标、前提及总体算子；`run_leung_conditional_theorem.py` 从原始文件复跑。底层输出 `CONDITIONAL_POINT`，不自动批准真实研究。
- [有向事件公共API](https://github.com/autoCFM/autoCFM_Research/blob/3ce1441/pipeline/DIRECTED_EVENTS_ZH.md)：显式数学规格→现有科学审核表→独立重放→原HT；`run_leung_public_api.py` 为真实学校材料生成待确认表，可读取研究者实际回复继续。[网页入口](https://github.com/autoCFM/autoCFM_Research/blob/3ce1441/web_demo/DIRECTED_STUDIES_ZH.md)一次提交决定，不自动填写接受。
- `directed_event_handoff.py` / `run_leung_handoff.py`：前一步概率及来源绑定验收继续可用；实现已移至 `cfm_id/directed_event_binding.py`，旧路径兼容导出。支持核对不单独充当因果识别证明。
- [学校同伴干预的真实输入与适配](SCHOOL_NETWORK_FIT_ZH.md)：24,471条公开记录已读入；有向提名、原分析名单和分组暴露规模尚有缺口。明确已有HT/Hájek可复用，但本题未生成识别证书或因果估计，不冒充全链路完成。
- [真实网络材料、规模和交接审计](REAL_NETWORK_PILOT_ZH.md)：两份作者公开复制包，保留原始人群、数据与问题。
- [Gossip 政策比较接入](GOSSIP_POLICY_CHAIN_ZH.md)：213 村原始记录、条件性 ID 证书及样本代入；另复现作者 OLS。跨村影响尚缺研究依据，正式因果交付仍待审核；没有冒充 PFN 全链路。
- [研究依据与估计器适配（早期）](REAL_STUDY_ESTIMATION_FIT_ZH.md)：记录从 Gossip 转向 Centola（2010）六对网络汇总的依据及通用估计器适配。文中的“未改网页”是当时状态；当前普通文件入口与对照已接入，仍为非 PFN。
- [同一真实研究的条件对照](CENTOLA_CONDITION_COMPARISON_ZH.md)：保留目标和真实样本，撤去均值可比性后输出符号界限；样本代入独立标记，不冒充总体界限或置信区间。网络间隔离未知时停止；Lean仅核验数值LP实例。
- `joint_condition_comparison.py`：同一目标、同一资料下，分别审核并核验有限均值约束版本。修改目标或把样本当总体均值会停止比较。
- [Lean 证书核验](lean_pilot/README.md)：固定版本的独立检查器；不更换原求解器，不证明现实科学假设。
- `joint_pilot_example.py`：明确标注的合成数学测试，不能当作真实论文的识别或估计结果。

当前有限 PARTIAL 合同、求界与独立验证在 `cfm_id/bounded_policy_*`、`cfm_id/bounded_contrast_*`、`cfm_id/mean_order_*`、`cfm_id/finite_mean_joint_*` 和 `cfm_id/symbolic_mean_*`；业务连接在相应 dispatch / workflow。完整地图见 [开发入口](../docs/DEVELOPMENT_ENTRY_ZH.md)。

旧文件与导入路径保留供回归研究；新同学先运行 `python -m examples.student_handoff --allow-synthetic-reviews --output outputs/first_run`。

## 网络标准误复算

五校研究新增可复用的网络距离加权标准误参考，逐项匹配作者 Table I，未增加推断条件或置信区间。说明与复算命令见 [NETWORK_UNCERTAINTY_ZH.md](NETWORK_UNCERTAINTY_ZH.md)。原识别、证书与HT估计不变。
