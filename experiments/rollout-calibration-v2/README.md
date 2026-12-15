# 公开通过的代码，最后交付了吗？

公开测试帮助模型判断当前文件。只有显式调用 `submit` 才会冻结文件并触发独立评分。[首轮普查](../../docs/rollout-calibration-report.md)中有 11 次求解在最后一次公开通过后结束，却没有交付。第二轮先检验能否减少这类损耗，再研究怎样从已确认的错误生产修复任务。

[综合结论](../../docs/rollout-calibration-round2.md) · [批次与复算](#怎样复核全部-58-次求解) · [逐试次表](results/trials.csv)

## 提交提醒的交错对照

从原生工具环境中选取位计数修复和 I²C 组字骨架。每个任务开六个独立会话，A 使用原文，B 只在末尾[追加四句交付提醒](../../research/submission_guidance_v2.py)。两组均由模型决定是否提交。每个会话最多 20 次请求、20 个动作、4 次公开测试，单次输出上限 7,000 Token。两批的顺序、起点和提示见 [S1](S1-plan.json) 与 [S2](S2-plan.json)。模型服务未提供可匹配的采样种子或精确权重版本。

| 工程任务与提示 | 有公开 PASS | 同一通过文件交付 | 终局 1 / 0 / 空 | 报告 Token | 执行秒数合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 位计数 A | 3/3 | 3/3 | 3 / 0 / 0 | 21,625 | 113 |
| 位计数 B | 3/3 | 3/3 | 3 / 0 / 0 | 16,823 | 106 |
| I²C 组字 A | 3/3 | 1/3 | 1 / 0 / 2 | 43,285 | 299 |
| I²C 组字 B | 3/3 | 3/3 | 3 / 0 / 0 | 46,676 | 510 |

I²C 的[第一个未提交会话](reminder-second/exchange/rc2-s2-01/training/rollouts.jsonl)两次编辑后公开通过，随后以文字结束。它和[另一次未提交](reminder-second/exchange/rc2-s2-05/training/rollouts.jsonl)均保留空奖励。提醒组多交付两份，也多执行了终局及保留评估。位计数没有观察到交付差异。每格仅三次，观察到的差异不足以外推到其他任务。

[位计数的一次真实修复](reminder-second/exchange/rc2-s2-02/training/rollouts.jsonl)展示了另一种数据价值。模型用两位变量保存四个输入位的合计，四位全为 1 时需要表示 4，进位被截掉。收到公开失败后，它把两个部分和分别补零再作三位相加。第六个动作复验通过，第七个动作提交同一文件，独立终局也通过。该链条有实际编辑和复验证据。仅靠终局 1 无法识别这个过程。

## 核查边界

[独立窗口](window.json)约束所有新启动。真实调用与反馈按内容哈希和独立评分记录复核。保留成绩单独存放，不用于选择起点、分组或数据用途。十二次求解全部完成交互审计，十份正确交付对应九种文件内容。训练用途仍属候选，未做参数训练。

从仓库根目录复算两批结果，输出文件写入指定目录。

```bash
python3 -m research.rollout_round2 reminder-first reminder-second --out .local/recheck-reminder
```

[首批逐动作记录](reminder-first/summary.json) · [次批逐动作记录](reminder-second/summary.json) · [阶段库存](reminder-second/inventory.json)

## 从上一条错误交付生成下一道任务

一次 APB 写入可以只更新四个字节中的一个。每个选通信号要扩展为八个写使能位，再与目标寄存器的可写位求交。对写一清零寄存器（W1C），只有写入 1 且获使能的位才清零。这一关系可以在两个不同位置出错。

* [第一个失败起点](../../tasks/rc2_apb_199564ff1bca_v1/workspace/bridge.sv)把展开结果压进四位变量，高位更新丢失。[三次独立修复](adaptive/summary.json)都提交并通过完整判据。其中两次实际测试了错误文件，随后分别在第 4 次和第 2 次测试通过，第三次直接改对。合计 67,172 报告 Token。
* [第二个起点](../../tasks/rc2_apb_b89184ea6777_v1/workspace/bridge.sv)展开了字节，但对 W1C 和普通读写寄存器用了同一位掩码。[原始求解](mixed/exchange/rc2-p3-00/training/rollouts.jsonl)在公开失败后修正并提交。取其中真实失败的文件另立[三个独立会话](M2-plan.json)，不把原会话后面的修复交给模型。

[材料生成器](../../task_families/register_repair_v2.py)只接收已经审计、实际送达的公开功能失败。它逐项核对候选、激励及执行身份，保留基础任务的完整终局判据。对第二条会话的第七个动作尝试生成修复起点时，程序拒绝了已通过文件。两组均是观察到失败后追加的探索，不能与从模板开始且只有两次测试的条件直接比较通过率。

[提交与测试材料](repair-profile.md) · [AHB 任务梯度与误拒复核](bridge-local.md) · [复位观察器修正](reset-observation.md) · [历史入口检查](legacy-review.json)

## 同一份弱测试，能补出不同的检错能力吗？

两组起点都是可以在合法桥上跑完的[短事务表](../../fixtures/stimulus/weak.json)。[第一种任务](../../tasks/rc2_stimulus_mapping_v1/spec.md)要求用地址、部分写与读回检出数据错误。[第二种](../../tasks/rc2_stimulus_timing_v1/spec.md)要求制造等待、背压和错开的通道。两者分别继承完整的合法桥、必要活动和错误对照，生成器检查起点以前的真实漏检或活动缺口。参见[生成与准入绑定](../../task_families/stimulus_extension_v2.py)。

| 真实交付 | 合法桥核对笔数 | 终局检出 | 报告 Token |
| --- | ---: | --- | ---: |
| [原始地址激励](mask-transfer/exchange/rc2-h1-00/training/rollouts.jsonl) | 31 | 写选通、读数据 | 9,450 |
| [已有激励补强，地址](strengthen/exchange/rc2-t1-00/training/rollouts.jsonl) | 29 | 写选通、读数据 | 24,036 |
| [已有激励补强，时序](strengthen/exchange/rc2-t2-00/training/rollouts.jsonl) | 13 | 错误响应、时序 | 8,145 |

三个交付均通过独立终局。地址补强的首份文件含未对齐地址，在部署前被判无效，模型重写后才进入仿真。它提供了有效输入构造的纠错案例，不能计作已经完成过一次功能检错再改进的轨迹。每个条件只有一次，长度和成本无法直接推断难度。

## 补测与反馈决策

[历史入口复核](legacy-review.json)保留 11 个未恢复的 X2P 身份。上一轮只验证了依赖的三个有限任务已实跑。结构优化和地址激励通过，[RFFE 试次](serial/summary.json)的四次公开和一次终局都先遇到非二值帧信号，不能据此评价写一清零逻辑。

[第一次路由求解](route-first/summary.json)两次公开测试与最终提交的源码相同，AXI 接收超过 16 周期。[另一个路由任务](route-second/summary.json)首次出现 APB 未完成就响应的错误。第六个动作改为在本拍地址握手时使用新译码结果，同时调整了选中目标的就绪信号。第七个动作复验通过，第十个动作提交，终局也通过。多个位置同时改变，不能单独归因于其中一行。

[AHB 反馈研究](address-feedback/summary.json)的两臂各两次，全部独立终局失败，四次都在最后一次测试后又编辑，最终文件均无公开测试记录。起始说明只增加一对实测地址，没能使这两条记录摆脱错误。四个最终文件都包含对齐后再加回基址的表达式。按 450,000 报告 Token 的逐试次停止线，第四条启动前累计 334,834，结束时为 516,741。单次请求上限不能保证整个会话的消耗，批次没有继续扩样。

## 怎样复核全部 58 次求解？

[综合报告](../../docs/rollout-calibration-round2.md)说明为什么将一个真实错误分成不同起点。先从[逐任务表](results/tasks.csv)查基础身份，再用[逐试次表](results/trials.csv)的 `task`、`arm` 和 `condition` 找[同条件分母](results/conditions.csv)。表中的 `actual`、`one`、`zero` 和 `null` 是本轮增量。未启动行保留零次，比例留空。跨条件汇总只描述生产产量。

从仓库根目录可以离线复算，无需调用模型。以下顺序来自[最终汇总](results/totals.json)，每一批都要匹配上一批清单的哈希。

```bash
out=.local/recheck-round2
python3 -m research.rollout_round2 \
  reminder-first reminder-second checker-repair boundary bridge-local \
  adaptive mixed peers serial address-feedback mask-transfer strengthen \
  route-first timing-first route-second multi-state transplant --out "$out"
python3 -m research.round2_distribution "$out"
for table in tasks.csv conditions.csv trials.csv materials.csv distribution.csv \
             totals.json costs.json cumulative.json
do
  cmp "$out/$table" "experiments/rollout-calibration-v2/results/$table" || exit 1
done
```

* 每条记录的 `wave/exchange/trial/` 下包含原版清单、实际交互与候选。按 [v19 库存](transplant/inventory.json)回溯证据。保留评估只贡献独立成本项，判定不参与材料选择。
* [材料表](results/materials.csv)指向各起点元数据。真实模型候选可能有多个错误。[单缺陷移植](../../task_families/ahb_transplant_v1.py)从实测合格的结构生成错误版本，要求先获得绑定源码、公开输入和日志的预期地址失配。改变父计划、测试额度、输入摘要、见证来源或起点文件摘要，分别在运行前被拒。
* [用途复核](mechanisms.json)以实际收到失败和最终提交测试为线索，再检查修改是否涉及错误。以 `rc2-m1-01` 为例，模型在第一次编辑之前就测试了起点，因此首次编辑交付与成功修复可以重叠。
* [成本](results/costs.json)给出逐次测量与分阶段统计。[封存清单](results/closure.json)来自可信区的原始文件复核，包含未启动的计划位置。公开导出能复核统计与候选，无法重建私有执行包或替代工业准入。
