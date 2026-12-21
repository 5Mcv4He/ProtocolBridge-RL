# Phase T0 公开复核

[完整报告](../../docs/phase-t0-training.md) · [训练与评测入口](../../research/phase_t0/README.md) · [统计代码](../../research/phase_t0/review.py)

## 无需模型即可复算

从分支根目录运行，使用启用断言的 Python 3.12。前两条命令只需标准库，不需要网络、原始语料或显卡。第三条另需 NumPy、SciPy，第四条另需 NumPy、Matplotlib。输出文件请选择新路径。

```sh
python3 -m research.phase_t0.review
python3 -m research.phase_t0.report experiments/phase-t0/summary.json /tmp/t0-report.md
python3 -m research.phase_t0.review --intervals
python3 -m research.phase_t0.plot experiments/phase-t0 /tmp/t0-figures
```

五次评测按基础、历史 seed21、一致 seed21、历史 seed22、在线更新的顺序，主集通过数应为 0、1、5、4、2，分母均为 24。检查输出中还应有旧版 8 个验证及 8 个主集输入重叠，正式版 S7 的历史标签重合，以及更新组 1、2、5、6。区间复算沿用 731 号种子，重复抽取 17 个契约块 10,000 次，保留块内所有初稿。各分层按自身的契约数抽取。配对检验按是否通过二分，原始无效类别始终保留。

## 字段与证据边界

|公开文件|可以核对什么|
|---|---|
|[summary.json](summary.json)|模型 revision、权重摘要、16 个实测配置、训练和评测参数、重载误差、各层统计与配对区间|
|[cases.csv](cases.csv)|5 × 32 份按原顺序的冻结评分。M 为记忆，S 为同源新输入，C 为未见组合，X 为跨来源。只有 S、C、X 进入主集|
|[split.csv](split.csv)|152 个训练、8 个验证、24 个主集位置。各分区内部沿用原顺序，主集对应 S1 到 X8。没有重复添加记忆样本|
|[withdrawn.csv](withdrawn.csv)|仅供复核早期撤回的 6/24 口径，编号与正式版不通用|
|[lengths.csv](lengths.csv) 和 [traces.csv](traces.csv)|两份各 2,338 行的排序长度对，分别为输入和答案、完整交互和动作正文。两表各自排序，行间无关联。第一份的三个实际分词器计数分布相同|
|[steps.csv](steps.csv)|每个优化器步的平均答案损失、总 token、答案 token 和该步秒数。吞吐按总量除以步时之和|
|[pressure.csv](pressure.csv)|约每两秒采样，内核压力空值表示未记录。最低可用内存和相对启动时的最大 Swap 增量均为字节|
|[gradients.json](gradients.json)|每组四个奖励、相邻策略摘要、实测参数差和事后梯度复算。original_gradient_norm 为空，表示无原始梯度读数|
|[结果图](training-and-engineering.svg)|两种目标策略的损失及五组评测的分层通过数|

**分区表的数字是匿名等价类编号。** input 为规格与初稿的完整文本对，prompt 为真实提示 token 序列，initial 仅看初稿，group 为工程联合来源组，contract 为契约。target 和 consistent 共用原始目标文件摘要的编号空间。label 和 short_label 共用格式化后监督 token 的编号空间。tokens、answer、short 分别是提示、历史及一致答案长度。不同字段的编号不能直接比较。

**逐项表保留失败类别。** terminal 与 heldout 分列，pass、transition_mismatch、invalid_submission 分别对应 1、0、空。tokens 与 seconds 为生成长度及含预填充耗时。跨来源 diagnosis 记录格式围栏、括号解析失败或存在分歧的输出名，disagreements 为全域错误输入数量。matches_history 与 matches_consistent 表示去除首尾空白后与任一相应训练标签相同，不能据此判定模型内部的解题方式。

这些表不含题目、答案文本、隐藏向量、生成序列或模型参数。它们允许审查统计和配对关系。原始仿真、策略梯度与参数差的重新计算需要有权访问原始文件。哈希只绑定文件，无法单独证明原始判定正确。
