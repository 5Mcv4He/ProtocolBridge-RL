# 修对代码是否需要读懂规格

一个队列已经满了，此时读和写同时到达。允许立刻复用位置的实现要接收写入，要求等一拍的实现要拒绝。**两题使用完全相同的错误代码。** 如果一套方法不读规格，每次交回同一个答案，最多只能答对其中一题。评测要检查两边是否都正确，还要验证两份规格确实存在能区分它们的合法输入。

[先生成，再选稿](../experiments/phase-v/session/README.md)比较首次编辑和终稿。公开测试本身可能区分两份规则，因此要分别测量不借助测试写出答案和利用反馈选稿。

这里给出两个研究面板和一组[维护任务](#该修复还是该保留)。短方程适合穷举，一拍之外的队列、外设和总线要按时间检查。[真实求解](../experiments/phase-v/paired/README.md)覆盖全部 64 个短控制问题和 12 个维护问题，各三次。其中的复位错误还产生了[三种观测规则和 18 次新求解](../experiments/phase-v/monitor/README.md)。62 对多周期设计与检查器问题已完成工程对照。[总线设计先导](../experiments/phase-v/clocked/README.md)在其中一对上使用共用错误稿，各求解三次。[其余 61 对](../experiments/phase-v/clock-wave/README.md)已按当前评分版本完成 366 次求解。[从这批对象派生的验证任务](../experiments/phase-v/contrast/README.md)另有 54 次真实启动，检查相同初稿会不会泄漏可重复使用的答案。它们与[已测标准套件](engineering-suite.md)分开。所有结果只反映给定契约和输入范围。

[复测前是否重置](../experiments/phase-v/production-test/README.md)用全部最短答案划分配对。9 对不存在共用正确答案，其中 1 对仍能由预先见过候选库的程序靠公开试错答对两侧。评测应同时保留首次答案。

同样要检查输入无效这一反馈。[返回通路实验](../experiments/phase-v/response-probes/README.md)中，脚本不使用规格，预先持有每题一份答案。在同样的三个测试机会下，只看通过与否能答对 8/18，另行区分无效输入后能答对 14/18。两个接口接受的命令不同，试探一次就可以排除一个接口。

[三种策略共用一份初稿](../experiments/phase-v/stream/README.md)把相同输入扩展到记分板看到的引脚。固定补丁能修好全部 12 份局部状态错误，却只能通过 4 份共用错误。两种结果都是程序对照。[允许公开试错](../experiments/phase-v/selection/README.md)后，相同初稿不再足以隔离规格理解。[从检索库删除配对双方的历史交付](../experiments/phase-v/selection/README.md#如果候选库里没有同题交付)后，固定程序从 72/124 降至 0/124。建议同时隔离两侧任务的全部起点，并将首次编辑与终稿分开统计。

## 为什么要把修复成绩拆开看

对独立研究 [T1 的冻结记录](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/97aefd8c10475c7baac41b3d56fedeaf07d3ae09/docs/phase-t1-training.md)按对象、契约和种子[复算](../experiments/phase-v/results/t1-readout.jsonl)，原面板取契约首次出现的题目。每种训练方法均有 60 个契约、三个种子。保留无效输出。

| T1 训练初稿 | 原初稿正确 /180 | 共用初稿正确 /180 | 两种都对 /180 | 三个种子两边都对 /60 |
|---|---:|---:|---:|---:|
| 常规 | 160 | 2 | 2 | 0 |
| 共用 | 71 | 40 | 23 | 2 |

23 次双对中 15 次来自 APB，两个稳定契约也都来自 APB。开发集中，仅按运算树就能在生成器中定位 38/42 个修复目标。忽略规格的极性对照通过 31/60。固定初稿同时改变了信息量和修复工作量。这些数字不能单独解释模型内部的推理过程。若本地已有该 Git 对象，可执行 `python3 -m research.phase_v.t1_review t1.jsonl`，无需检出研究分支。

## 在旧生成器上测量捷径

[身份审计](../experiments/phase-v/results/shortcut.jsonl)逐阶段去重初稿与规格摘要，字段缺失单列。在本轮 1,232 个输入中，498 个能从初稿摘要唯一对应一个规格摘要。另按当前目录的 35 个任务族分别统计 1,125 行配置。已知任务族时，文件名可唯一定位 34 行的规格，初稿可定位 481 行，配置键可定位全部。这里是库内识别风险。规格文字可以不同而行为相同，知道某项的编号也不意味着能算出答案。求解端只应看到单题公开材料，不能传送内部键、故障名、配对顺序和评分路径。

**短方程。** 在原短控制与传感器的 34 个修复起点上，去掉叶子名和取反后的运算树在各自生成器内唯一对应 24 个位置的目标函数。仅按名字把缺少的 ready 或 sample 条件补回，穷举通过 14/22 和 6/12。复制和固定输出零都没有通过。这是读过生成器之后写的诊断规则。对同一契约有两种初稿的历史 DeepSeek 记录，按原轮次对齐，事件控制两边都对 7/9，传感器为 3/18。含空结果，同轮没有共用采样种子。此前的优先级和采样错误仍可用于局部调试。

**完整硬件与记分板。** [单补丁](../research/phase_v/blind_rtl.py)从同一生成器其他任务的错误稿和第一种参考实现提取完整行修改。排除目标任务、相同规格和相同初稿。只应用能唯一定位的整块修改，按相同结果的票数选择。看到联合缺陷全部失败后，追加[组合补丁](../research/phase_v/combine_edits.py)，按频次和长度选择不重叠的修改，再排除整个目标任务族做迁移检查。每个起点只交一份答案，终局、保留检查和既有修订都要通过。检索库有已标注的相邻实现，算法不读目标规格、任务编号或测试反馈。它和模型获得的材料不同。

| 事后盲修诊断 | 单缺陷 /248 | 联合缺陷 /124 | 合计 /372 |
|---|---:|---:|---:|
| [单份补丁](../experiments/phase-v/results/blind-rtl.jsonl) | 212 | 0 | 212 |
| [组合修改](../experiments/phase-v/results/combined-edits.jsonl) | 208 | 120 | 328 |
| [组合并排除同族](../experiments/phase-v/results/transfer-edits.jsonl) | 76 | 8 | 84 |

联合缺陷本身没有阻止模板复用。同族来源并非唯一线索，移除同族后仍有 84 个成功。若某生成器只含一个任务族，排除后没有可借用的补丁，此时保留初稿。各组共享问题，不能按三批独立样本统计。

[关联历史启动](../experiments/phase-v/results/shortcut-report.jsonl)覆盖这 372 个配置的 1,288 次真实求解。组合程序能修对的位置上，模型成功 603/1,126，其他位置为 126/162。只有 10 次模型交付与组合程序的结果逐字节相同。选择比例、难度和任务族不同，无法据此判断模型是否用了捷径。**旧奖励不变。** 在能力报告中，这些起点提供局部修复证据，规格理解还要看反事实对照。

## 短控制的配对测量

[规则生成器](../task_families/conflict_rules/design.py)处理队列复用、写一清零与硬件置位、DMA 释放后授权、分频器同步与计数。状态显式输入，所有二值组合合法。每个机制有两条冲突规则。独立的动作顺序模型计算每个输出，表达式解析后分别用位并行求值和重新生成的 HDL 检查。语法无效和未交付保持空结果，合法但行为有误判 0，全域相符判 1，工具异常中止比较。

| 起点 | 测量用途 |
|---|---|
| local、polarity、priority | 状态保持、极性、优先级修复。可带强结构提示，互换优先级甚至可能给出另一题的答案 |
| shared、rewrite | 同一错误函数的两种不同表达，分别在两条规则下使用 |
| coupled | 两个输出联合出错，初稿也保持不变 |
| complete、blank | 提供一个输出或从空文件实现整个单拍控制器 |

[身份清单](../experiments/phase-v/results/conflict-manifest.jsonl)有 64 个完整输入、43 份初稿、31 种完整错误函数和 8 种正确函数。分词后输入共 15,694 Token，工程参考标签重复计算为 2,728，按标签串去重只有 341。所有题在同一诊断分区，禁止按行随机切分。输入与输出、规范化文本、来源、表达式模板、故障端口和行为摘要可查。空稿和缺失输出不算错误函数。

[64 次开放仿真](../experiments/phase-v/results/conflict-open.jsonl)包括两种合法表达和六种错误表达。[24 次工业仿真](../experiments/phase-v/results/conflict-vcs.jsonl)选另一合法表达、优先级互换和联合错误。两个仿真器共用输入，独立功能依据来自逐行状态模型。[完整对照](../experiments/phase-v/results/conflict-baselines.jsonl)中，固定翻转第一输出可解 8/48 个完整错误稿，但共用初稿的 16 对无一双对。合法替代实现通过 64/64。

在仓库根目录运行。PB_IV 为 Icarus Verilog 13 安装前缀，TOKENIZER 按[短控制说明](short-controls.md)准备。使用新路径。可信分发器只把一条记录的 messages 给求解方。独立收集每个 problem 的 answer 字符串，未交付用 null。每个重复单独写一份含 64 行的 JSONL，缺行或重复均拒绝。

~~~sh
python3 -m research.phase_v.counterfactual prompts questions.jsonl
python3 -m research.phase_v.counterfactual manifest identity.jsonl --tokenizer "$TOKENIZER"
python3 -m research.phase_v.counterfactual controls checks.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.counterfactual score results.jsonl --answers answers.jsonl --prefix "$PB_IV"
~~~

输出的 details 区分严格得分、消除旧错和新增回归。pairs 的 both 要求两边都对，same 检查两个答案的完整行为是否相同。same_start 固定初稿改变规则，exact_response 要求应变位置两侧均正确、其余位置不变化。若稳定保留其他位置的错误，仍然无法双对。equivalent_fault 检查错误表达变化后的稳定性。same_rule 可按左右故障类型或起点统计。未执行和非法答案不产生行为比较，仍占双对分母。故障间一致性不能证明训练迁移。要测未见对象还需在接触样本前整组留出新来源。

## 多周期的反事实任务

[62 对任务](../experiments/phase-v/results/rule-pairs.jsonl)覆盖 17 个任务族，设计和记分板各 31 对。每对接口相同，先复位，用相同输入时序找出首个不同输出。检查器还要接收完全相同的被测引脚，一边应报警而另一边不应报警。每个任务有两个结构不同的合法实现。[620 项验收](../experiments/phase-v/results/rule-checks.jsonl)中，248 次本规格通过、248 次对侧规格拒绝、124 次初稿拒绝。58 对起点取自本轮开发失败提交，其余四对使用工程联合缺陷。只接受双方均有确定功能反例的初稿。保留父试次，整对和父来源一起隔离。此处的完整行为证据限于冻结事件序列。

[16 次工业复验](../experiments/phase-v/results/rule-vcs.jsonl)在八个生成入口各选首对的第二种合法设计，分别检查原规则和另一规则。组合盲修对共用稿通过 7/124，双对 0/62。其中只有 8 份初稿能匹配到修改块。初稿来源和可编辑结构也变了，不能将降幅直接解释为规格推理难度。约束同一输出不可能同时通过两份规格是判据要求，未证明模型能跟随规则。

[上一版配对判据](../experiments/phase-v/pin-faults/transition.jsonl)覆盖全部 124 个问题，保留每项原规格、共用初稿、公开反馈和额度。页接收与双声道的 24 个配置有新的判据身份。六份曾被误判正确的真实交付也能穿过旧配对判据，现已在终评和保留检查拒绝，公开结果保持不变。详见[逐稿对照](../experiments/phase-v/pin-faults/challenge.jsonl)。

[当前配对判据](../experiments/phase-v/channel-change/transition.jsonl)对其中 16 个声道接收问题再加一项检查。接收了七位就换声道，新位不能补齐旧字节。[11 份真实反例](../experiments/phase-v/channel-change/README.md)说明即使选对了两种合法行为中的一种，也可能违反共有的工程要求。新增测评使用 `clocked_entry --channels`，Agent 接口使用 `diagnostic.interact` 的 `panel="clockv5"`。

[三轮实测](../experiments/phase-v/clock-wave/README.md)将早期桥接器另列，对其余 61 对按轮次检查两份终稿和首次编辑。183 个同轮配对中，首次编辑有 9 对双方都正确，终稿有 25 对。三轮中任何一次双对的有 17/61，三轮都双对的有 2/61。这个指标禁止跨轮次挑选成功稿配对。完整机制包括测试反馈，无法把变化全部归因于阅读规格。

以下命令导出第一对的一个成员并评分。仅向模型提供 task 目录下的两个文件，评分在独立可信环境运行。直接提交原稿应得到 0。终局与保留检查通过后还要经过修订和同引脚对照。

~~~sh
R=experiments/phase-v/results
ID=$(python3 -c 'import json,sys; print(json.loads(open(sys.argv[1]).readline())["problems"][0])' "$R/rule-pairs.jsonl")
python3 -m research.phase_v.clocked_entry --channels start task --problem "$ID" --prefix "$PB_IV"
python3 -m research.phase_v.clocked_entry --channels score result.jsonl --src task/target.sv --problem "$ID" --prefix "$PB_IV"
~~~

用 `python3 -m research.phase_v.channel_pairs joint/boundaries rebuilt-v5 "$PB_IV"` 复算[当前对照](../experiments/phase-v/channel-change/gate.jsonl)。输入取自[联合重建](../experiments/phase-v/channel-change/README.md#独立复算)。上一版用 `python3 -m research.phase_v.clocked_current rebuilt --prefix "$PB_IV"` 复建配置映射、逐稿复查与[496 项对照](../experiments/phase-v/pin-faults/gate.jsonl)。输出 transition、challenge 和 gate 三张 JSONL 表。三者都可以与归档逐字节比较。若要复现旧方法，先按[历史联合重建](../experiments/phase-v/results/README.md#独立复算)取得 joint。

按以下顺序重建离线证据。最后一项从仓库中固定的研究表关联真实记录。复算时逐一将新表与结果目录相应文件作字节比较。未指定模型或调用 API。

~~~sh
python3 -m research.phase_v.shortcut joint/revised shortcut.jsonl
python3 -m research.phase_v.blind_rtl blind-rtl.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.rule_pairs build rule-pairs.jsonl --root joint/revised --prefix "$PB_IV"
python3 -m research.phase_v.paired_gate joint/revised rule-checks.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.combine_edits joint/revised combined-edits.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.combine_edits joint/revised transfer-edits.jsonl --prefix "$PB_IV" --transfer
python3 -m research.phase_v.shortcut_report joint/revised shortcut-report.jsonl
~~~

## 原有求解能否同时满足两份规格

这 62 对规则在开发时都曾用过相同的空模块，其中 46 对还有逐字节相同的骨架。可以先用[真实 DeepSeek 交付](../experiments/phase-v/results/observed-rules.jsonl)检验规则差异。[现行复核](../experiments/phase-v/channel-change/rules/summary.jsonl)逐版本重验 648 次启动，含两次页接收和四次声道撤奖。取开发和校准的前三轮，先导占原第一轮的位置。按任务对、起点和轮次匹配，核对模型服务标识、工具环境、反馈、预算、初稿与判据。每个配对轮次含两次独立启动，空结果留在分母。没有重用后续补测或正式成绩。

| 起点与范围 | 单题正确 | 空结果 | 两边都对 | 三轮始终双对 |
|---|---:|---:|---:|---:|
| 空模块，全部 62 对 | 75/372 | 52 | 14/186 | 0/62 |
| 空模块，匹配子集 | 38/276 | 43 | 4/138 | 0/46 |
| 骨架，匹配子集 | 121/276 | 36 | 31/138 | 2/46 |

第二行是第一行的子集。匹配的 138 组里，30 组仅骨架双对，3 组仅空模块双对，1 组两种起点均双对，104 组均未双对。逐一去掉一个任务族后，两种起点的双对率相差 15.87 至 24.56 个百分点。这是来源构成敏感性检查。设计的双对数从 3/69 增至 19/69，记分板从 1/69 增至 12/69。三轮均成功的是 AHB 传输宽度和 SPMI 在途读取处理两对设计。骨架同时提供结构信息并减少实现工作，旧题面还可能保留名称提示。数据无法分离这些因素，也没有测量模型在新共用错误稿上的表现。

[当前复算命令](../experiments/phase-v/channel-change/README.md#独立复算)需要最新联合台账。以下旧版命令仅在原始 results 快照上复验 648 次不同启动。对其中原始仿真通过或有引脚反例的 557 份交付，在两侧使用相同的有限激励，记分板还接收相同的被观察输出。210 份通过，347 份失败，其余 91 次启动没有本项判断。旧版判成功的 202 份全部通过这项补充检查，其中 196 份也满足现判。单独通过有限激励不改变原有失败结论。

~~~sh
python3 -m research.phase_v.observed_rules joint/revised observed-rules.jsonl --prefix "$PB_IV"
cmp observed-rules.jsonl experiments/phase-v/results/observed-rules.jsonl
~~~

## 一份正确答案恰好是另一道题的故障

连续三个有效采样确认输入翻转时，硬件上报事件。若软件在第三拍同时确认旧事件，置位优先的设计会保留新事件，清零优先的设计会取消它。负责检查引脚的记分板必须在下一拍给出不同判断。

[跨字段检查](../experiments/phase-v/results/containment.jsonl)发现，三次真实成功提交是同一个文件，逐字节等于另一项标准任务的错误初稿。两种任务正好要求相反的优先级。[终局和保留复验](../experiments/phase-v/results/priority-case.jsonl)确认该文件在前者通过、后者失败。用复位、三次采样和一次观察单独检验。保持被观察的引脚值不变，去掉同时确认，两种规则均认可这组引脚。恢复同时确认，清零优先的记分板应报错，候选却保持沉默。另一种合法结构作对照。[8 次 VCS 执行](../experiments/phase-v/results/priority-vcs.jsonl)与开放仿真的首个差异和结果相同。一个任务的正确稿可能携带另一个任务的关键信息，不能把两者跨区分配。

在[短控制消费](short-controls.md#复核真实传感器修复)的基础上，用下列命令复核。把已提交的答案去除会话结束标记后，在完整提示中检查连续 Token 串，另用规范化文本在用户消息中查找。题面采用统一单轮重建。覆盖本轮 3,995 次启动和两个新诊断面板的 188 个输入，后者采用工程参考。多轮历史中出现过的中间稿不在此检查内。

~~~sh
python3 -m research.phase_v.containment joint/revised identities/identities.jsonl "$TOKENIZER" cross-field
cmp cross-field/summary.jsonl experiments/phase-v/results/containment.jsonl
cmp cross-field/edges.jsonl experiments/phase-v/results/containment-edges.jsonl
python3 -m research.phase_v.priority_collision joint/revised witness.jsonl --prefix "$PB_IV"
cmp witness.jsonl experiments/phase-v/results/priority-case.jsonl
~~~

得到 513 条不同的标签与提示关联，其中 479 条同时命中两种方法，34 条仅命中文本。按出现位置拆分，一个关联可能涉及多个试次。短于 8 个 Token 的标签单列，短串、原稿照交和父任务派生均可能产生包含关系。历史分组和标签相等的连通关系全部保留，新增包含边后再排除可达的评测、预留、诊断问题及其父稿。本轮原有的 62 个面板外正例复审候选仍有 62 个，三次重合已在之前的隔离范围内。此处没有证明其余样本不存在语义泄漏。其他任务或分词方式应重新计算。

## 该修复还是该保留

采样接收器的寄存器已满时，新数据是覆盖旧值，还是被丢弃？在要求覆盖的题目中，有模型实现了保留旧值。改变规则后，维护工程师需要识别原实现何时已经正确。如果承诺每题必有错误，模型就可以跳过这一步。

先把上面的 557 份真实交付放到[两份规格下复验](../experiments/phase-v/results/rule-response.jsonl)。针对记分板，既观察第一种合法设备，也观察第二种。每种输入在两个判据间完全相同。单侧检查时，7 份原任务失败稿符合另一条规则。切换被观察设备后，立体声邮箱的记分板 media-round2-059 在两种情况下都只符合被观察设备自身的规则，不能稳定识别其中一种。这解释了为什么只给检查器看一侧的正常输出可能高估其能力。

| 对照结果 | 设备设计 | 记分板 | 合计 |
|---|---:|---:|---:|
| 符合本侧有限序列 | 116 | 94 | 210 |
| 符合对侧有限序列 | 2 | 4 | 6 |
| 两侧均不满足 | 160 | 181 | 341 |

[现判](../experiments/phase-v/channel-change/rules/summary.jsonl)中，210 份匹配本侧局部行为的交付只有 196 份整体正确。按前一版判据，本侧的 210 份里，8 份没有通过当时的完整检查，另有 2 份在后续边界复核中撤奖。对侧的 6 份中，4 份通过对侧终局、保留和修订检查。另两份均为显示器逐行重试记分板，虽然匹配了局部取消行为，对侧终局及保留检查仍然失败。这 6 份均来自配对顺序中的第二侧，仅涉及两个任务族，不能用来估计普遍的规则误读率。对最先筛出的 7 份交付做了 [24 次 VCS 交叉复验](../experiments/phase-v/results/response-vcs.jsonl)，12 次通过、12 次检出反例，与开放仿真一致。

从这 6 份稿件分别生成[两种维护要求](../experiments/phase-v/results/change-review.jsonl)。保留原稿可通过 4/12，两边都对 0/6。不同结构的合法对照通过 12/12，交错规则的错误对照通过 0/12，均有功能反例。求解者只接收一份规格与一份初稿，不得看到父试次、原始成绩或是否需要修改的标记。每份交付继续按完整功能评分，不因编辑与否加减分。这是按结果挑选的诊断集，不能代表普通维护工作。六个父试次须连同派生问题整组隔离。

~~~sh
R=experiments/phase-v/results
python3 -m research.phase_v.rule_response joint/revised response.jsonl --prefix "$PB_IV"
cmp response.jsonl "$R/rule-response.jsonl"
python3 -m research.phase_v.change_review controls joint/revised changes.jsonl --prefix "$PB_IV"
cmp changes.jsonl "$R/change-review.jsonl"
ID=$(python3 -c 'import json,sys;print(json.loads(open(sys.argv[1]).readline())["problem"])' changes.jsonl)
python3 -m research.phase_v.change_review start joint/revised ticket --problem "$ID" --prefix "$PB_IV"
python3 -m research.phase_v.change_review score joint/revised grade.jsonl --problem "$ID" --src ticket/target.sv --prefix "$PB_IV"
python3 -m research.phase_v.containment joint/revised identities/identities.jsonl "$TOKENIZER" extended-links --review
cmp extended-links/summary.jsonl "$R/containment-review.jsonl"
~~~

示例中第一题原稿应得 1。把维护问题加入原有两个诊断面板后，[包含关系](../experiments/phase-v/results/containment-review.jsonl)从 513 增至 525 条，62 个面板外正例复审候选未再减少。新增问题本身全部排除在训练候选和正式评测之外。上述对照可离线复算。随后[36 次维护求解](../experiments/phase-v/paired/README.md#原稿可能已经正确)中，已有正确代码仍被修改，12 次中有 2 次改坏了。

## 当错误检查器放过了坏数据

给定一段正常的引脚记录，两份检查器都会在某个时刻误报。指定其中一份，找出它首次误报的周期，并翻转这一拍的一个观察位，让错误检查器漏掉这次破坏。交付的 JSON 记录周期、信号名和位号。两题的初稿和记录完全相同，选择的检查器不同，合法答案也不同。

[33 对诊断题](../experiments/phase-v/pin-faults/README.md)都可从公开材料重建。用以下命令列举任务或导出一题。评测方保管任务标识和答案，只发出工作区中的规格和初稿。将求解者填写的 stimulus.json 交给最后一条命令。空白初稿是无效提交。

~~~sh
python3 -m research.phase_v.escape_entry list
T=escape_502cdd9d62c92ae0_A
python3 -m research.phase_v.escape_entry start --task "$T" --out paired
python3 -m research.phase_v.escape_compact start --task "$T" --out single
python3 -m research.phase_v.escape_entry evaluate --task "$T" --src paired/stimulus.json --prefix "$PB_IV"
~~~

single 只保留目标检查器，使用同一评分命令。每种版本应在独立会话求解。两种题面、配对问题与父稿必须一起隔离。题目旨在测量能否沿着指定的错误实现推导信号，不用于断言独立设计能力。两种题面均未参与真实模型采样。

### 如何比较换目标和换题面

[配对评测器](../research/phase_v/escape_panel.py)按 33 个记录与代码组合，分别指定检查器 A 或 B，再比较双检查器和单检查器两种呈现。评测端生成 132 个问题目录。打乱执行顺序，在隔离会话中把每个目录内的两个文件交给求解者。保留原始目录不动。将每次实际提交保存为 answers 下的 `问题目录名.json`。没有提交时不创建该文件。不要把答案、相邻题目或评测端目录名提供给模型。

~~~sh
python3 -m research.phase_v.escape_panel prepare assignments
python3 -m research.phase_v.escape_panel evaluate assignments evaluated --answers answers --prefix "$PB_IV"
python3 -m research.phase_v.escape_panel controls assignments panel-controls.jsonl --prefix "$PB_IV"
cmp panel-controls.jsonl experiments/phase-v/pin-faults/panel-controls.jsonl
~~~

第一条准备任务。第二条独立读取交付，输出 scores.jsonl 和 summary.jsonl。第三条可单独验证评分器，不调用模型。比较时重点看三种分母。

* change_checker 在每种题面上统计 33 对，第一项是 A，第二项是 B。
* paired_then_single 在同一目标上比较两种题面，共 66 对。只有一侧正确时，对侧也可能缺交。both_binary 单独报告两边都能判分的数量。
* all_four 要求每组的四份交付都正确，分母为 33。各指标按预定问题统计，缺少交付只说明没有收到文件，不能推断模型是否启动。

[三组程序对照](../experiments/phase-v/pin-faults/panel-controls.jsonl)展示了为什么需要成对测量。给出目标检查器对应的已知正确答案，33 组全部通过。如果总是取第一份可见代码对应的已知答案，双检查器题仍能通过 33/66，但没有一组能在换目标后都正确。这一对照故意提供了答案，用于隔离选择错误。只猜频繁出现的引脚，两种题面各通过 9/66，换目标后同样没有一组都正确。
