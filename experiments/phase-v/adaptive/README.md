# 测完一批芯片，什么时候值得改变下一条指令？

两批芯片各有九颗，使用同一个断电保持电路，故障清单和交付初稿也完全相同。第一批有四颗隔离失效的芯片。第二批有四颗写入并保存时误存旧值的芯片。对每颗芯片，测试机只知道这份批次统计，看不到实际故障。每次都要区分正常芯片与五种可能的故障。

| 测试机可以做什么 | 隔离失效较多 | 误存旧值较多 |
|---|---:|---:|
| 每颗都执行同一份最短程序 | 135 | 135 |
| 指令顺序固定，诊断明确后允许停测 | 91 | 118 |
| 还能按已读到的信号切换后续指令 | 85 | 108 |

单位是全批指令数，不是测试时间。第一批的最优策略允许隔离失效的芯片在第六条指令后停测。第二批的最优策略把误存旧值的检测路径从 14 条指令缩短到 13 条。把两份[参考策略互换](controls.jsonl)，仍能正确诊断每颗芯片，但第一批从 85 条增加到 90 条，第二批从 108 条增加到 109 条。两种批次均限制每颗至多 15 条指令。[逐项成本](costs.jsonl)保留两种最优路径长度和起点摘要。

## 哪些任务真的需要理解规格

研究从[固定程序](../production-test/README.md)的全部 12 个故障区分目标出发，复用四单元存储器和断电保持电路。对每个目标，依次把一种假设的数量设为四，其余各一，包含正常芯片，共检查 53 种批次。每份契约都要求测试机独立诊断每颗芯片，不能通过其他芯片的结果排除假设。

[生成器](../../../task_families/production_test/adaptive.py)保存各假设所需的指令数。若另一份策略每一项都不更长且至少一项更短，前者在正权重下不可能最优。按读回结果递归分组，在每个状态、剩余步数和相容假设组上只保留互不支配的长度向量，同一向量只留一份见证。

- 四个目标在所有受检批次中都有通用最优解。它们保留在成本表中，不参加规格敏感性比较。
- 其余八个目标各取第一对最优向量集合不相交的批次，按故障表顺序比较，正常芯片排在最后。相同答案一定有相同长度向量，因此这两边没有通用最优答案。回归还逐对核对了入选的全部 16 份契约。
- [32 个配置](panel.jsonl)覆盖这 16 份契约的空白起点和原有固定程序起点。同一对在两种起点下都逐字节匹配。它们共享两个设备模型，不计作 32 个独立来源。

在给定单颗上限下，最长的一条固定路径必须是最短固定程序。因此可以枚举所有最短固定程序，在每个允许终止且已能唯一诊断的前缀停测，得到**只许提前停测**的最低成本。16 份契约中有 10 份这样就能达到最优。另 6 份必须改变后续指令，其中存储器两份、断电保持四份。单看相对原程序节省的指令，会高估切换指令的价值。

## 怎样识别提前偷看故障的答案

交付文件 `policy.json` 每个子数组对应一种假设，记录在该假设下执行的指令。它是一个嵌套 JSON 数组，行号只用于描述结果。测试机不能直接按行号选择动作。假如两颗芯片都只执行了写入，尚无读数，一颗立即停测、另一颗继续读就违反了因果要求。即使继续读确实能找出故障，这个选择仍然过早。

[评分器](../../../task_families/production_test/branch_score.py)逐对比较路径，检查首次分歧前是否已经获得不同读数。另用只保留相容假设的标量搜索独立求最低总成本。两种搜索对 53 种批次的最低成本一致，共享单步设备规则。开放仿真器对每份格式合法的交付重新检验硬件引脚。正确、可执行且最优得 1，超前决策、无法区分或成本不合格得 0，格式或控制器序列非法无二值奖励。基础设施失败中止复查。公开反馈只给类别，未达标的合法程序统一返回 `insufficient_detection`。三次评分使用相同确定性要求，不代表三套独立测试。

[128 份评分对照](controls.jsonl)包括非最优但能诊断的程序、提前停测、超前选指令和无法区分的程序。对 39 条不同路径另做[开放仿真](open.jsonl)和[工业仿真](vcs.jsonl)。两组正常硬件通过。在 25 组负对照中，将一个故障通道替换成另一个，正常通道保持不变，两种工具都在预期位置报告了首个引脚差异。VCS 共编译 27 次、运行 27 次，合计分别约 33.33 秒、8.59 秒。这里验证的是数字硬件行为，工业工具不负责证明调度最优，也没有执行模型提交。

## 两种脚本对照

[脚本](../../../research/phase_v/adaptive_probe.py)首先保留全部设备规则和故障集合，忽略批次数量，按等权成本选稿，平手按长度向量的字典序决定。两个起点各通过 7/16，均无一对同时正确。第二种脚本预先得到两份最优候选，按摘要排序，先测初稿，再测试两个候选，只根据通过标志选稿。[32 个脚本会话](probes.jsonl)全部通过。后者能选出答案，不能证明能生成测试策略。两组均无真实模型调用。

## 独立复验

在仓库根目录用 Python 3.11 以上版本运行。将 PB_IV 指向含 bin/iverilog 和 bin/vvp 的 Icarus Verilog 13 安装目录，使用空输出路径。下面的示例给未优化的原程序评分，预期为 0。

```bash
python3 -m research.phase_v.adaptive_entry list
python3 -m research.phase_v.adaptive_entry controls --prefix "$PB_IV"
task=retention_island_isolate_bypass_lost_late_stale_ignored_v1_adaptive_bypass_v1
python3 -m research.phase_v.adaptive_entry start --task "$task" --origin fixed --out tester
python3 -m research.phase_v.adaptive_entry evaluate --task "$task" --origin fixed --src tester/policy.json --prefix "$PB_IV"
python3 -m research.phase_v.adaptive_probe probe.jsonl --prefix "$PB_IV"
cmp probe.jsonl experiments/phase-v/adaptive/probes.jsonl
```

[诊断会话](../../../docs/engineering-suite.md#诊断会话)支持独立调用、首次编辑复核和封存校验。保留原九组面板，新增面板使用单独的选择开关。只向求解者提供规格、初稿和公开交互。不要公开挂载评测者的候选、批次身份、判据或回执。

[数据检查](preflight.jsonl)覆盖 32 个不同输入、9 份初稿、16 种已选答案标签。一组共享生产测试来源，全部限定为诊断用途。每份只取一个已验证的最优见证，完整样本长 605 至 889 个词元。[逐问题记录](exposures.jsonl)中的 16 个空白起点共享历史初稿。标签检查只覆盖选定见证，契约之间无通用最优解的结论来自长度向量证明。没有训练、模型基线或独立留出成绩。

按[隔离复算说明](../session/README.md#同一答案能解决多少个不同问题)准备冻结的分词器、原始记录、身份表和分区关联。导出会校验整组样本，任何一份缺失或被改动都不能通过。

```bash
python3 -m research.phase_v.adaptive_data --prefix "$PB_IV" "$TOKENIZER" review joint/revised ids/identities.jsonl partition/edges.jsonl check
for name in exposures preflight; do cmp "check/$name.jsonl" "experiments/phase-v/adaptive/$name.jsonl" || exit 1; done
python3 -m research.phase_v.adaptive_data --prefix "$PB_IV" "$TOKENIZER" export adaptive.jsonl
```
