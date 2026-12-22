# 同一份读回记录，复测前要不要重新上电

一个控制器在断电前保存了数据。上电后解除隔离，第一次读到零。可能保存位已经丢失，也可能数据还在，只是输出隔离晚一拍解除。**保持当前状态，再等一拍就能区分两者。** 如果重新初始化，线索也随之消失，至少需要七条指令重新制造差异。

这里有两类可运行的数字工程模型，用来研究测试生成和故障诊断。开放仿真、工业仿真和程序对照已经完成。[真实模型求解和失败派生研究](study.md)单独给出。这些研究配置未进入正式 Standard。工业仿真验证的是数字引脚行为，结论不涉及实体存储器良率、模拟掉电过程或工艺功耗。

## 怎样定义一次有效的测试

[存储器](../../../task_families/production_test/memory.py)有四个一位单元。每条指令按升序或降序扫过所有地址，可以读、写或逐地址先读后写。例如先写全一，再连续读两遍，破坏性读故障在第二遍才暴露。相邻单元之间的写干扰还依赖地址顺序。

[断电保持电路](../../../task_families/production_test/retention.py)用常供电控制器依次隔离输出、断电、上电、恢复和释放。既可以单独保存，也可以在同一拍写入并保存。每条指令之后都观察输出，恢复了正确的最终数据仍可能错过第一拍。

|交付任务|验收问题|契约|起点数|
|---|---|---:|---:|
|故障检出|每个故障与正常芯片是否至少有一个读数不同|8|16|
|故障区分|包括正常芯片在内的各条读回记录是否两两不同|12|24|
|读回诊断与复测|能否列全相容假设、正确分组，再区分所有可分的组|30|30|

前两种任务共用[20 份测试目标](catalogue.jsonl)，从空数组或合法但不合格的程序开始。只计指令数，要求固定、最短的程序，禁止根据中间结果分支。第三种任务从空诊断表开始。[15 份记录](comparison.jsonl)逐一比较延续状态与重置后再测。所有题都假设至多一个永久故障。

开头的例子对应 `HTIPWRU` 返回 `1100000`。只剩 `lost` 与 `late`。继续测试可用 `N` 或 `S`，重置后可用 `TIPWRUN`。另一个例子更能检验对规则的理解。若 `HSIPWRU` 返回 `1100001`，要区分正常保存与误存上一拍，延续状态只能用 `FIPWRU`，重置后只能用 `TIPWRU`。两边长度完全相同。

**有的故障永远无法区分。** 存储器从零初始化，单元 2 无法从零写成一与该单元始终为零会产生相同读数。生成器拒绝要求分开这两个故障的题。若 `U1 UR` 返回 `1101`，正确诊断是把两者归入一个组，复测指令为空。这个结论依赖初态与允许的指令。

## 如何避免从题数高估信息量

[搜索器](../../../task_families/production_test/search.py)同步推进各假设的状态，把已经区分的假设对一起记入搜索节点。按指令数逐层扩展，要求测试结束时控制器回到允许运行的状态。另行枚举全部最短答案，核对数量并直接比较读回字符串。[复测器](../../../task_families/production_test/retest.py)从实际剩余状态或重置状态搜索所有可达转移。只有在任意合法后续测试都无法分开时才合并假设。

按解析后的完整正确答案集合比较，20 道测试生成题只有 19 类，30 道复测题只有 25 类。15 对中有 2 对答案集合完全相同，4 对部分重叠，9 对互斥。互斥的 9 对里有 5 对最短长度相同。仅比较最短长度或单个参考答案都会漏掉差异。

[盲选脚本](../../../research/phase_v/production_policy.py)事先知道每个设备、每类文件的整个答案库。它对该组所有空白起点使用同一份固定顺序表，按接口要求打开两个文件，但不读取内容作决策。合法候选失败时只能看到统一失败类别。脚本最多试三个，遇到通过便提交，否则交第四个。用答案覆盖的并集精确求出这种策略的上限，再通过真实公开工具与独立终评逐题核对。[执行明细](policy.jsonl)保留所有失败。

|同一组可用的提示|题数|固定一个答案|最多三次测试命中|还可提交第四个答案|
|---|---:|---:|---:|---:|
|存储器测试生成|10|2|4|5|
|断电保持测试生成|10|2|5|6|
|存储器复测|18|4|9|11|
|断电保持复测|12|2|5|6|
|合计|50|10|23|28|

答案库包含目标题，结果只刻画已曝光面板的捷径。移除同一故障集合或同一读回记录后，每组只取其余题最高频的合法答案，平手按编码排序，结果为 0/50。这个简单策略不能代表所有检索方法。允许公开选择后，盲选表甚至能在 9 对互斥题中同时答对 1 对。因此比较规格理解时还应保留首次作答。

[筛选器](../../../research/phase_v/production_selection.py)在每组内选取答案集合两两互斥的最大子集。复测保留完整的两侧，测试生成保留两种初稿。共保留 17 份测试目标和 8 对复测，即 33 份契约、50 个配置。[筛选记录](screen.jsonl)保留全部原分母、冲突与配置身份。筛选只减少同一答案复用，无法消除公开试错。枚举仅用于每组不超过 20 个候选块的小面板。

## 单个标签会漏掉多少可共用的答案

每题只留字典序第一份合法答案，用于导出短样本。在 50 份契约的 1,225 种两两组合中，这一做法只能找到 13 对答案重合。枚举所有最短答案后找到 17 对有交集，只有 9 对答案集合完全相同。**选定答案不同不能保证两份契约没有共同解，选定答案相同也不能推出两份契约等价。**

[历史交叉检查](overlap.jsonl)将全部最短答案统一为 1,431 份紧凑 JSON，按固定模板编码后有 1,431 种目标标签。对照 Phase V 的 4,321 次真实启动，在 16,075 次已执行的整稿编辑和 3,980 份提交里，都没有发现符合交付长度、解析后与这些答案相同的文件。历史提交与上述标签也没有完整词元串重复。检查只覆盖这些文件和编码，不能排除局部复用或其他表达的语义重合。

有 249 条历史记录使用相同的空数组初稿，涉及五种文件名。它们属于同一保守来源组，该组包含本阶段 3,985 次启动。按初稿关系，这批工程对照需要和该组一起隔离。当前 62 条面板外正例复审候选均不属于该组。没有把工程对照当作新增历史试次或独立留出题。

## 证据覆盖到哪里

[开放工具](program-open.jsonl)和 [VCS](program-vcs.jsonl)逐条运行到达状态的前缀及其后的一条合法指令。存储器覆盖 7 个联合状态的 70 条转移，保持电路覆盖 70 个联合状态的 285 条转移。另测 608 和 68 个不同最短测试程序。逐个把 12 个故障器件替换成正常器件，都在预测的第一个不同采样点、对应通道上观察到差异。[复测开放记录](retest-open.jsonl)和[工业记录](retest-vcs.jsonl)覆盖两种初始化策略的全部最短复测路径。Python 状态更新与硬件描述语言实现分开编写，共享指令编码和采样安排。两台仿真器的一致性只能说明执行一致。

[程序控制](program-controls.jsonl)与[复测控制](retest-controls.jsonl)合计 323 项，其中 97 项通过、176 项功能或成本不合格、50 项无效。合法输入每次重新仿真，格式或控制阶段非法得空奖励，工具异常或两侧不一致中止评测。公开与终局重跑同一精确要求，没有额外的隐藏工况。

[新增工业用量](industry.jsonl)为 20 次编译和 20 次仿真，分别约 24.76 秒和 6.51 秒。[上一版](../selection/industry.jsonl)加上本次后累计 1,249 次编译和 1,247 次仿真。工业检查仍关联 400/3,980 份模型提交、397 个不同文件。新增运行全部用于工程对照。

[跨任务隔离复核](../session/README.md#同一答案能解决多少个不同问题)把每个目标的全部最短答案与历史提示交叉检查。样本导出只选取其中一种，写盘前复核诊断用途和内容摘要。

## 独立使用

在仓库根目录使用 Python 3.11 或更高版本。以下 `IV` 指向 Icarus Verilog 安装前缀，沿用[工程操作指南](../../../docs/engineering-suite.md)。测试生成省略 `retest` 子命令。每次输出请选择新路径。

```bash
python3 -m research.phase_v.production_entry list
python3 -m research.phase_v.production_entry retest list
task=retention_island_retest_HTIPWRU_1100000_warm_v1
python3 -m research.phase_v.production_entry retest start --task "$task" --origin blank --out case
printf '%s\n' '[[["lost"],["late"]],["N"]]' > candidate.json
python3 -m research.phase_v.production_entry retest evaluate --task "$task" --origin blank --src candidate.json --prefix "$IV"
python3 -m research.phase_v.production_entry controls --prefix "$IV"
python3 -m research.phase_v.production_entry retest controls --prefix "$IV"
```

[冻结清单](panel.jsonl)绑定规格、初稿、评分版本、公开测试 3 次、动作和请求各 16 次。批量使用时，每个求解者只接收单题目录下的两个文件。禁止暴露题名、答案库、分组或其他题目。将完整回答存为 `answers/<问题摘要>.json`，缺交保留分母。批量评分统计两侧都正确的次数，按是否存在共用答案分开报告。

```bash
python3 -m research.phase_v.production_audit prepare problems
mkdir answers
# 将各题候选写入 answers 后运行
python3 -m research.phase_v.production_audit score problems --answers answers --prefix "$IV" --out results.jsonl
python3 -m research.phase_v.production_audit report blind.jsonl
python3 -m research.phase_v.production_policy policy.jsonl --prefix "$IV"
python3 -m research.phase_v.production_selection screen.jsonl
python3 -m research.phase_v.production_audit industry industry.jsonl
```

可与[盲选统计](blind.jsonl)、[逐题控制](policy.jsonl)及[选择结果](screen.jsonl)逐字节比较。安装可选的 `tokenizers` 并备有[固定词表及模板](../../../research/phase_v/semantics.py)时，可用 `python3 -m research.phase_v.production_audit export examples.jsonl --codec "$CODEC" --prefix "$IV"` 复验每题按字典序选取的一份最短交付，导出完整问答。70 个不同输入有 4 份初稿、41 种目标标签，长度为 418 至 573 个词元，目标部分合计 1,411 个词元，按标签去重后为 894 个。共用生成器和判据，保守归入同一组。样本只供诊断，未用作训练或独立留出。


按[联合数据的复算步骤](../pin-faults/README.md#独立复算)生成 `ids/identities.jsonl` 后，以下命令核对历史输入、编辑及交付，并重新生成交集统计。

```bash
python3 -m research.phase_v.production_overlap ids/identities.jsonl "$CODEC" overlap.jsonl
cmp overlap.jsonl experiments/phase-v/production-test/overlap.jsonl
```
