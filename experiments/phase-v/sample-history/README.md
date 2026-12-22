# 既能发现漏采，又不替求解者选择恢复策略

一个计数器只送出低四位。上一次恢复出的时间是 23，低四位为 7。新读数 13 意味着前进了 6，超过允许的 5。两种合格设备都应报告漏采。一种应保留 23，另一种应从 13 重新计时。初稿却报告接收成功，时间跳到 29。

如果公开测试把两种恢复策略也判出对错，手里已有两份实现的求解者可以依次试交，借助通过与否选择一份。若直接跳过分歧点，测试又会放过上述漏采错误。我们把两个问题拆开，**最后一拍公开检查是否漏采，终局继续检查完整时间和后续行为**。记分板也有相应任务，它必须识别引脚上错误的接收报告。

这些是可以独立运行的工程对照。下文记录生成器、脚本和硬件工具的实测结果。对照不计入模型解题记录、训练样本或正式基准。另见[408 次真实求解与波形研究](study.md)，其中包括从错误测试程序派生的修表任务。

## 选择任务

三个时序对象各有两套合法规则。每套规则都要求实现设备，或编写只凭真实输入推进预期状态、逐拍检查观测引脚的记分板。两种角色分别提供空模块、声明骨架、共用缺陷、同缺陷改写、状态缺陷和复合缺陷。每个对象还派生两项短程序交付。

| 工程对象 | 两套规则的差异 | 另一个待查缺陷 |
| --- | --- | --- |
| [事件计时](../../../task_families/sample_history/timebase.py) | 读数不连续时丢弃或重新同步 | 无效输入清除了历史 |
| [有符号抽取滤波](../../../task_families/sample_history/decimator.py) | 对成对有效采样先加权累积，半值取偶或远离零，最后饱和 | 间隔使待配对的样本丢失 |
| [配置掉电保持](../../../task_families/sample_history/retention.py) | 写入与保存同拍，保存旧值或新值 | 掉电首拍没有隔离输出 |

[原始登记](panel.jsonl)共 72 个硬件配置和 6 个测试程序配置。它们为历史需求 needs-17、19、16 提供补充工程对象。掉电对象是数字控制模型，只处理电源指示和状态恢复，未建模模拟电压或提前掉电预告。不能据此补记历史模型观测、断言、等价修复或第二个独立来源组。

在仓库根目录按[运行指南](../../../docs/engineering-suite.md)准备 Python 和 Icarus。以下命令使用新目录，给第一份共用错误稿评分，预期看到功能反例。

```bash
python3 -m research.phase_v.diagnostic --samples list --panel sample > samples.jsonl
C=$(python3 -c 'import json; print(next(r["config"] for r in map(json.loads,open("samples.jsonl")) if r["slot"]["origin"]=="shared"))')
python3 -m research.phase_v.diagnostic --samples start "$C" sample-work
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --samples score "$C" sample-work/target.sv
```

改用 `--samples list --panel screen` 可查询测试程序，提交文件为 `stimulus.json`。用 `--common list --panel common` 选择 72 个共用测试条件，`--common list --panel status` 选择 24 个漏采检查条件。按 `parent_config` 回连原始配置。后两组只替换公开检查，不增加任务身份。接入回调时分别传 `panel="samples"` 或 `panel="common"`。仅发送运行器组装的请求，答案、测试材料和审计文件都留在操作者侧。

## 公开测试透露了什么

[脚本](../../../research/phase_v/sample_blind.py)按运行要求读取两份文件，选稿时忽略规格，只凭初稿摘要查找预置参考库。每组有一到两份答案，按文件摘要排序。先算固定选第一份的结果，再实际运行编辑、测试和提交，选第一份公开通过的答案。各答案均另行终评和保留检查。这个强假设只适合检查答案已经可得时的选稿捷径。

| 公开条件 | 固定第一份正确 | 借测试选稿正确 | 错误实现检出 |
| --- | ---: | ---: | ---: |
| [常规硬件测试](blind.jsonl) | 42/72 | 72/72 | 48/48 |
| [将规则分歧替换为复位](neutral.jsonl) | 42/72 | 42/72 | 40/48 |
| [仅取上述时间戳子集](common.jsonl) | 14/24 | 14/24 | 8/16 |
| [时间戳尾段加漏采检查](masked.jsonl) | 14/24 | 14/24 | 16/16 |

检出分母是每项规格的四种缺陷，排除了固定报警、静默和另一种合法策略。时间戳两行是同一组配置的两种公开处理。共用测试保留周期数，但复位会改变到达的历史，不能将影响全部归因于某一位信号。漏采检查替换尾段，设备只在最后一拍屏蔽时间值，记分板检查一次两套规则都应拒绝的错误报告。两种规格收到完全相同的公开检查材料。在本次库中，它重新检出 8 份漏检稿，全部 24 个配置仍无法依靠通过与否区分规则。

12 份状态缺陷初稿能唯一识别各自的规格。其余 60 个硬件配置两两共享初稿，固定第一份在每对只能选对一次。6 个短程序另计，固定选择对 3 个，参考库试交对 6 个，其中两次尝试可从长度非法得到线索。不得从这些数推断未知模型的规格理解能力。

## 哪些程序算不同答案

测试机向两种合法设备和两种错误设备发出同一串指令。筛查要求保留合法设备间的一致性且检出两种错误。诊断要求四种设备两两可分。都要交付指令与六对设备的首次差异位置。

计时器如果要求比较全部输出，筛查无解。首次暴露无条件接收错误的跳变也会区分两套恢复策略。[搜索器](../../../task_families/sample_history/screen.py)穷尽 21 个可达组合节点后确认无解。独立定义的筛查任务只接入状态引脚，诊断仍观察完整输出。两者不能共用成功率分母。

| 对象和活动 | 最短拍数 | 最短程序 | 完整可见输出轨迹 | 首差报告 |
| --- | ---: | ---: | ---: | ---: |
| 计时筛查 | 3 | 9 | 1 | 1 |
| 计时诊断 | 3 | 5 | 5 | 1 |
| 滤波筛查 | 3 | 3 | 3 | 1 |
| 滤波诊断 | 5 | 24 | 24 | 4 |
| 保持筛查 | 7 | 1,024 | 1 | 1 |
| 保持诊断 | 11 | 32,768 | 2 | 2 |

宽度优先搜索、按历史分区计数和后缀枚举核对了最短解数。全部 [33,833 个最短程序](language.jsonl)逐个复位，合计 401,620 拍，在开放仿真器上同时对照七份 RTL。只按四种设备的有序输出归类，同一任务内忽略输入差异。因此 [36 份代表](portfolio.jsonl)适合减少重复观测，仍有不同的输入覆盖价值。保持诊断的两类输出各对应 16,384 个程序。不能将它们当作数万个独立故障或独立评测样本。

## 复核与隔离

[两套计算](tables.jsonl)逐项比较了 13,568 个可达参考状态与输入组合。[开放测试](sample-open.jsonl)覆盖公开、终局和另一条连续输入序列。终局重放参考机各状态的到达前缀与单步输入，不能证明任意候选没有额外隐藏状态。[36 项有界检查](bounded.jsonl)要求首拍复位，其后输入不受限。17 拍内，12 对合法实现及 6 对错误改写输出一致，12 对错误与合法实现、6 对不同规则均有区分输入。该结论限于二值同步模型和检查深度。

VCS 工业仿真复核 [84 项终局对照](sample-vcs.jsonl)、[6 组测试机对照](screen-vcs.jsonl)和 [28 项漏采公开对照](status-vcs.jsonl)，分别对齐开放回执。共 118 次编译和仿真，记录时间合计 141.569 秒与 37.673 秒。工业测试机使用状态边见证和一份最短解，全部最短程序的逐项检查由开放工具执行。两种仿真器共用测试台，一致性证据与独立转移计算分开看。

[分词审计](diversity.jsonl)保留 78 个不同完整输入、45 个不同初稿、18 份规格和 18 个不同参考标签。去重后的标签共 3,461 个 Token，六个短程序的最长完整样本为 632 个 Token。按[固定分词与对照版本](../../../research/phase_v/sample_data.py)，九个字段在前 4,687 条记录中均未命中。此检查未排除语义和模板重合。整组保留为工程对照，连同反馈变体一起隔离，不分作训练与独立评测。

以下命令重建[选稿汇总](summary.jsonl)和程序选择。第三条实际运行全部最短程序。最后一条需 Yosys，本次使用 0.72。

```bash
python3 -m research.phase_v.sample_report summary.jsonl
python3 -m research.phase_v.sample_portfolio portfolio.jsonl
python3 -m research.phase_v.sample_language language.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.sample_equivalence bounded.jsonl --yosys "$PB_SAT_BIN"
```

复跑选稿对照时使用不同输出路径。对照的原始文件依次为 blind、neutral、masked。

```bash
python3 -m research.phase_v.sample_blind base.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.sample_blind same.jsonl --common --prefix "$PB_IV"
python3 -m research.phase_v.sample_blind status.jsonl --status --prefix "$PB_IV"
```

## 只复验这一组任务

在包含这份报告的提交上，可以从仓库根目录提取源码和证据。使用绝对路径设置 `PB_IV`。统一运行入口导入旧任务时还会读取历史校准和音频两份清单，下面一并保留。这个子集仅供本页工程复核，分词重合分析仍需要历史数据和对应的分词器。

```bash
mkdir sample-review
git archive HEAD research task_families verification_components verification_resources \
  tasks scripts environment fixtures schemas verifier tests/test_sample_history_v.py \
  experiments/phase-v/sample-history experiments/semantic-calibration-v1/legacy-review.json \
  experiments/phase-iv/audio.json | tar xf - -C sample-review
cd sample-review
python3 -m unittest discover -s tests -p test_sample_history_v.py
python3 -m research.phase_v.sample_report audit.jsonl
cmp audit.jsonl experiments/phase-v/sample-history/summary.jsonl
```
