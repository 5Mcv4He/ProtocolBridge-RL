# 初稿给了多少线索

同样的队列设计，满载时允许同拍读写，或必须等下一拍才能写入。这两条规则只在特定输入上要求不同输出。[配对诊断](../../../docs/specification-pairs.md)让模型分别解决两题，用相同的错误初稿消除一部分代码提示。每题独立会话，不展示另一题的答案。主指标要求两边都交付正确，空结果保留在分母。

## 三次相同的总分掩盖了哪些变化

[64 个问题](../results/conflict-manifest.jsonl)包括四个控制机制，每个机制两条规则，每条规则八个起点。同一问题独立启动三次，三轮各答对 43/64，只有 27/64 三轮均答对。所有会话都读到了规格和初稿，这不能说明答案依赖哪一部分信息。183/192 次首先修改，9 次首先测试，按读取之外首个已执行动作统计。

| 成对起点 | 探索轮双对 | 随后两轮双对 | 三轮合计 |
|---|---:|---:|---:|
| 含规则线索的极性和优先级缺陷 | 8/8 | 8/16 | 16/24 |
| 上行仅保留极性缺陷 | 4/4 | 5/8 | 9/12 |
| 规则间共用错误稿，含两种等价表达和一种联合缺陷 | 2/12 | 9/24 | 11/36 |
| 上行再加空稿 | 3/16 | 12/32 | 15/48 |

行间重叠。首轮后冻结了前三行的比较，随后两轮的差异比首轮小。优先级初稿本身实现相反的规则。各行也改变了待修工作量。四个机制共享生成器，不能以这些分母估计行业差异。[逐题数据](observations.jsonl)与[比较结果](comparison.jsonl)还显示：

* 共用初稿含空稿的 48 对中，有 38 对交付可求值的两份答案。其中 21 对还改变了两条规则要求相同的行为。16 个问题对仅 1 对在三轮中始终双对。
* 规则不变，只重写同一个错误函数，24 对中 9 对双对。20 对可比较输出函数，其中 9 对函数相同。联合缺陷有 23 份有效交付，8 份既修复了部分输入，又改坏其他输入。
* 192 次启动中通过 129，失败 47，12 份交付不合法，4 次未提交。41 条完整修复链。对可求值交付枚举所有输入并交叉执行 HDL。按轮次、规则和二值结果分层，优先未抽过的文件和函数，抽取 [43 份不同文件](sample-vcs.jsonl)用工业仿真器 VCS 复验，24 份通过，19 份复现引脚反例。

## 原稿可能已经正确

从六份真实错误稿出发，每份分别交给两条规则。包括采样接收器和显示接口的设计及记分板。记分板根据输入独立预测正确输出，并在观察值不符时报警。每个条件三次求解，共 [36 次](review.jsonl)。

[原样提交控制](unchanged.jsonl)通过同一环境读取、测试和提交，确认允许零次编辑。12 个起点中 4 个已满足要求，8 个需要修改，公开和独立判定在这些原稿上相同。此控制没有调用模型。

* 36 次实际求解都编辑了代码，35 次先编辑后考虑测试。原已合规的 12 次有 10 次最终仍通过，另两次改坏了。需要修改的 24 次只有 1 次修对，22 次失败，1 次未提交。按旧文件和轮次配对，只有 1/18 两边都对。
* [局部规格对照](review-vcs.jsonl)覆盖 35 份提交。16 份与目标规则相符，8 份匹配另一条，11 份两者都不匹配。16 份中仍有 5 份错过了更长检查中的错误。[复位扰动和终局重跑](regression.jsonl)分别通过 11 份。VCS [复查](extended-vcs.jsonl)了这 16 份的终局序列及 11 份成功稿的复位扰动。所有交叉运行与开放工具一致。
* 这 5 份来自同一个显示器记分板契约。引脚应当在复位期间归零，但记分板也要检查有无违规。[只在复位拍替换报警输出](alarms.jsonl)，其余时刻和内部状态逻辑保持原样。24 份记分板中 12 份未通过孤立的复位纠错检查。干预后上述 5 份通过所有六项检查，另 7 份仍有反例。[工业对照](alarm-vcs.jsonl)覆盖五份修改前后的孤立检查和终局序列。封装实验不符合单模块交付限制，不能回填历史成功。

## 对账和隔离

在[完成旧稿对照的快照](../closed/README.md)之后，增加 228 次诊断求解，提交 223，二值判定 211，成功 140，失败 71，空奖励 17，43 条完整修复链。两面板都使用 2026 年 12 月 22 日的 deepseek-flash，关闭思考，单会话 16 次动作、16 次请求、3 次公开测试，服务未给出可验证权重版本。新增 1,727 次请求、3,265,241 Token，其中 2,705,664 缓存命中。按冻结高峰费率估计 2.38 元，忽略缓存折扣约 7.68 元，均非账单。

此处冻结的 [4,243 次记录](current.jsonl)修订后有 1,892 次成功、1,968 次失败和 383 次空奖励。[逐项需求](obligations.jsonl)和[确认依据](confirmations.jsonl)保留原始分母。这些诊断与标准和开发角色分开，受同源关系影响，不能合并为独立测试。所有诊断排除出训练候选。[分词后身份](diversity.jsonl)及[包含关系](containment.jsonl)在相同模板下得到 527 条标签与提示关联，保留 62 条面板外复审候选，不证明无泄漏。

## 独立复算

在完整克隆的根目录按[历史构建](../../phase-iv6/README.md#一次重建全部已发布面板)生成 latest，PB_IV 指向 Icarus Verilog 13 安装根目录。所有输出都用新路径。审计器默认检查已发布的摘要与回执，指定前缀还会重跑交付和控制。无需模型密钥。工业复查的日志摘要可核对，实际重跑需要相应授权。

~~~sh
python3 -m research.phase_v.snapshots paired summary --axis study_role
python3 -m research.phase_v.history . latest/ledger.jsonl versions.jsonl
python3 -m research.phase_v.snapshots paired build latest versions.jsonl joint --prefix "$PB_IV"
python3 -m research.phase_v.snapshots paired trace joint review-round1-001
python3 -m research.phase_v.paired_audit verified.jsonl --prefix "$PB_IV"
cmp verified.jsonl experiments/phase-v/paired/audit.jsonl
python3 -m research.phase_v.review_challenge probes.jsonl --prefix "$PB_IV"
cmp probes.jsonl experiments/phase-v/paired/regression.jsonl
python3 -m research.phase_v.alarm_probe alarms.jsonl --prefix "$PB_IV"
cmp alarms.jsonl experiments/phase-v/paired/alarms.jsonl
~~~
