# 给模型看旧错误稿有没有帮助

同一份设计改对了第一处错误，却破坏了一部分原本正确的行为。给出上一个版本，能否帮助恢复这部分行为？

[28 份回归稿](../recovery-v2.jsonl)每份有两种起点，两侧需要修复的文件相同。其中一侧还在题面中看到了更早的错误稿。每侧独立求解三次。版本信息会改变可见材料和上下文长度，不能单独归因于模型的调试能力。

| 可见材料 | 启动 | 正确 | 失败 | 空结果 | 完整修复链 | Token |
|---|---:|---:|---:|---:|---:|---:|
| 当前稿 | 84 | 22 | 60 | 2 | 8 | 3,585,408 |
| 当前稿加旧稿 | 84 | 21 | 59 | 4 | 9 | 4,577,611 |

[完整配对分析](contrasts.jsonl)没有显示普遍收益。按任务等权，附加旧稿后成功率低了约 1.19 个百分点。任务来自同一个保守关联组，不能从一份成功的差距推断稳定劣势。对全部 162 份提交[重新评分](recheck.jsonl)，43 份通过终局、保留及复位扰动，119 份在三项中均失败。该复验使用有限序列。

## 与原快照对账

[原快照](../results/README.md)在第三轮结束前停止。[未启动清单](../not-launched.jsonl)的 20 个位置按原序完成，未增加同一位置的重试。保持每次求解的公开预算，按先前消耗收紧后两个批次的总费用与 Token 上限。新增 6 次成功、13 次失败、1 次未提交，189 个请求合计 1,113,278 Token。两批合计按未折扣费率约 2.71 元，峰时缓存情景约 0.80 元，均为估算。

本快照累计 4,015 次本阶段启动，4,011 次完整交互。修订后 1,752 次成功、1,897 次失败、366 次空奖励。[扩展目录](../extended.jsonl)中 1,003 个配置有三次完整交互，27 个有五次，95 个有八次。25 个原有重复缺口全部清除。[逐项结果](obligations.jsonl)仍保留 56 个基础对象不足、88 个缺第二个确认来源和 84 个交付单一或未知的重叠标记。

按[历史联合构建](../../phase-iv6/README.md#一次重建全部已发布面板)与[版本索引](../results/README.md#独立复算)准备 latest 和 versions.jsonl。以 PB_IV 指向 Icarus 13 安装根目录。使用新目录，原快照仍可独立重建。

~~~sh
python3 -m research.phase_v.snapshots closed summary
python3 -m research.phase_v.snapshots closed build latest versions.jsonl joint-closed --prefix "$PB_IV"
python3 -m research.phase_v.snapshots closed trace joint-closed recovery-round3-055
python3 -m research.phase_v.recheck_repairs joint-closed/revised replay.jsonl --prefix "$PB_IV"
cmp replay.jsonl experiments/phase-v/closed/recheck.jsonl
~~~
