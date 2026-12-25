# 多任务入口与准入

[从已有 RTL 生成新题](eda-reuse.md)介绍如何验证版本差异、设计翻转测试和定位锁存器。这些研究任务单独登记，未进入下列正式套件。

[接收与入队任务](../experiments/phase-v/capture/README.md)提供 UART 四倍采样、双路事件队列、SWD 主机读响应三种设计的 36 个研究配置。每个接口有两个互相冲突的行为规则，分别交付电路和独立检查器。[队列测试额度对照](../experiments/phase-v/queue-budget/README.md)复用其中八项，各增加一种测试上限，工程要求不变。同一 SWD 主机还有[六个局部断言契约](../experiments/phase-v/host/README.md)，比较触发时刻与故障类型。它们单独登记，不计入下方冻结的扩展目录。

[按任务族查实测记录](trial-index.md)可区分当前基准、探索试次和已撤销的历史成功。

推荐查看[扩展目录](../experiments/phase-v/extended.jsonl)。其中 1,125 项配置对应 254 个任务身份、35 个任务族，含正式面板和研究配置。[逐项复核](../experiments/phase-v/channel-change/obligations.jsonl)保留原 91 项需求。另列[规格敏感性研究](specification-pairs.md)中的 64 个有限问题、62 对多周期问题和 6 对维护问题，其中短控制和维护题均有[三次真实交互](../experiments/phase-v/paired/README.md)，多周期问题包括[一对总线先导](../experiments/phase-v/clocked/README.md)和[其余 61 对三轮测量](../experiments/phase-v/clock-wave/README.md)，分协议版本报告。由后一组派生的连续字节修复、检出与区分任务只计工程验证。另有[检查器诊断和边界修复](../experiments/phase-v/pin-faults/README.md)，33 对观察任务与六个修复起点可独立评分，尚未计入正式目录或模型样本。

[音频诊断](../experiments/phase-v/channel-change/README.md)沿用同一接收器来源。9 种规则辨识目标与 3 种真实错误检出目标各有两种起点，另有 10 份历史错误稿可作局部修复。公开试错能解出小型封闭答案库中的全部检出题，建议先比较第一次编辑。[配对实测](../experiments/phase-v/probe-study/README.md)覆盖规则辨识和边界搜索。

[诊断会话](engineering-suite.md#诊断会话)默认将九组研究任务接入同一接口。374 个配置含扩展目录的 34 个短控制器，不能与目录直接相加。[工程对照导出](../experiments/phase-v/session/README.md#同一答案能解决多少个不同问题)覆盖流控制和生产测试，单独列出可接受答案跨契约复用的范围。

[流控制与仲裁](../experiments/phase-v/stream/study.md)占默认目录中的 76 项，包含 6 条调度规则的设备和记分板，以及 4 项激励任务。

[生产测试](../experiments/phase-v/production-test/study.md)在默认目录的 70 项之外增加 18 个超长程序修复配置、52 个辅助诊断配置。两批都沿用存储器和掉电保持设备，复用原有判据，单列为研究用途。

[采样历史](../experiments/phase-v/sample-history/README.md)另列 72 个硬件与 6 个测试程序配置，覆盖事件计时、有符号滤波和配置掉电保持。96 个公开反馈对照复用同一批硬件问题。[真实求解与故障拆解](../experiments/phase-v/sample-history/study.md)再增加 18 个拆解配置和 12 个波形条件。在合计 204 个研究配置中，有 124 个具备真实求解记录。其余 80 个仅有工程对照，均不计入正式基准。

另有[读桥、双标签和取消测试](../experiments/phase-v/response-probes/README.md)。同一份初稿分别要求区分单条规则或多条规则，交付最短的事务程序。三个任务族共 15 个契约、30 个诊断配置，复用了两个已有工程对象。[三轮实测](../experiments/phase-v/probe-study/README.md)分别列出控制合规和正确区分的结果。

[测试程序与读回诊断](../experiments/phase-v/production-test/README.md)另列 20 份检出或区分契约、30 份复测契约，合计 70 个研究配置。[实测](../experiments/phase-v/production-test/study.md)纳入默认目录，计数一次。

[自适应故障诊断](../experiments/phase-v/adaptive/README.md)从上述两个设备派生 8 对批次要求，各有空白和固定程序两个起点，共 32 个配置。独立于原九组面板，已完成开放和工业工程对照。[96 次交互](../experiments/phase-v/probe-study/README.md)均未成功。随后将[停止时机](../experiments/phase-v/probe-study/stopping/README.md)独立为 8 个问题、16 个配置。

[分发与报文合并](../experiments/phase-v/stream/README.md)另外提供 72 个设备与记分板起点、4 个最短测试生成任务。对应上文的流控制与仲裁，全部配置已实测。

[对比两种设备行为](../experiments/phase-v/contrast/README.md)提供 31 道定位、31 道激励生成和 18 道序列缩减题。只读波形和反事实配对是诊断变体。三类设备已接受真实求解，缩减题只有工程对照。

[复位观测任务](../experiments/phase-v/monitor/README.md)让显示接口和采样接收器的检查程序分别遵守三种观测规则。18 个可重建起点与规则组合中，6 个已各运行三次，独立于正式面板。

[统一评测入口](engineering-suite.md)提供任务查询、起点导出、终局评分和标准面板的模型接入方法。[五次启动的基线](../experiments/phase-v/README.md#五次独立启动的实测基线)分别保留原判和修订结果。[短控制逻辑和真实修复对](short-controls.md)提供独立的行为枚举、分词核验与分区消费入口。

[采样控制开发集](short-controls.md#把同一个验证流程迁移到新规则)提供方向解码和温度保护两个对象。6 份局部行为契约各有两种真实缺陷起点，与标准面板分开计数。

历史研究集合有 **11 个 X2P 与 24 个有限工程任务身份**。其中两个 I²C 补全任务复用已有功能契约；35 个身份不等于 35 种独立能力，也不表示它们具有相同的模型样本量或难度。

[跨阶段目录与实测结果](../experiments/phase-iv6/consolidation.md)区分标准评测、历史校准和需要工业环境的复验。

[同契约起点对照](paired-engineering.md)在四个已有系列上提供 16 份契约的四种起点，另有一个新增字节总线系列，包含四份契约、28 个设计起点及独立的验证活动。门级测试方向提供八个电路上的读值预测、故障检出、最短检出和联合交付。在已有电路上还能比较自由重写、按序删除和仅相差一位的初稿。闪存页尾修复保留早期六份错误稿，逐位检查入口再加入一份真实漏检稿。另有六份同步接口契约可用于研究时钟偏移、互斥工况和约束符号。它们与历史配置分列。

[按来源查询实际结果](phase-iv-report.md#实验规模和使用边界)时，六个开放系列与修订路由分列。后者的工业重评需要授权环境，公开轨迹可以离线检查。

| 要复用什么 | 身份与材料来源 | 查询和运行路径 |
| --- | --- | --- |
| [跨阶段评测第二版](../experiments/phase-v/README.md#跨阶段评测第二版) | 固定 122 项及 16 项快速子集。历史条件保留原预算 | `python3 -m research.phase_v.suite list --quick` |
| [事件监控](../experiments/phase-v/README.md#从设备驱动到事件监控) | 服务窗口、滤波、事件选择及中断冲突，共八份契约。设备和记分板使用不同交付接口 | `python3 -m research.phase_v.supervisor_entry list` |
| [复位修复](../experiments/phase-v/README.md#从真实错误稿生成修复条件) | 60 份历史交付的两种公开提示，共用加强后的判据 | `python3 -m research.phase_v.workbench list --bank reset` |
| [跨对象研究入口](../experiments/phase-v/README.md#从交付文件进入研究环境) | 分阶段桥接、独立握手与双目标路由、双槽读桥、交错返回、采样与页校验交付、已解码的 SPMI 和 LIN 帧接收、算术与编码等价修复、映射报告审计与分区优化、立体声接收、图像帧处理及覆盖激励、局部断言、射频寄存器引脚修复、故障区分和真实错误稿修复。与历史标准基线分列 | `python3 -m research.phase_v.workbench list` |
| [中断检出和区分](../experiments/phase-v/README.md#用一次失败设计最短中断实验) | 仅观察中断引脚，15 个最短序列目标，30 个研究起点 | `python3 -m research.phase_v.workbench list --bank diagnosis` |
| [串行缓存与寄存器提交](../experiments/phase-v/README.md#将缓存检查迁移到外设) | 帧启动与等待槽替换、立即与延后写入，共四份契约和 40 个研究起点 | `python3 -m research.phase_v.services_entry list` |
| [缓存与响应归属](../experiments/phase-v/README.md#谁拥有正在等待的响应) | 四份行为契约，设计与记分板共 40 个研究起点，独立于冻结标准套件 | `python3 -m research.phase_v.channels list` |
| [串行验证任务](../experiments/phase-iv6/README.md#读响应的检查器能识别哪些错误) | I²C、SWD、RFFE 的 3 份采样契约和 9 个起点，分开统计模型和工业对照 | `python3 -m research.phase_iv6.observers list` |
| [跨阶段 Quick 与 Standard](../experiments/phase-iv6/README.md#跨阶段评测入口) | 27 个开放条件覆盖 11 个任务族，Quick 取其中 7 个。[每项五次的基线](../experiments/phase-iv6/README.md#跨阶段基线)另附交付复验 | `python3 -m research.phase_iv6.panel list --quick` |
| [同步设计与检查器](../experiments/phase-iv6/README.md#从系统行为到逐拍检查) | 四个设计对象、两种交付、每种五个初稿。开放验证与工业对照通过，开发任务单列。 |
| [UART 帧发送与逐拍检查](../experiments/phase-iv6/README.md#从同一串行帧派生发送器和引脚检查器) | 同源两种帧格式、两种交付、每种五个起点。工程对照已验，尚未计入正式评测 | `python3 -m research.phase_iv6.uart list` |
| [六类状态、接口与检错任务](phase-iv-consumption.md) | 当前 52 份基础契约、392 种规格与起点及判据组合。旧显示与旧闪存分组单列，冻结清单另计 | `python3 -m research.phase_iv.suite summary --current`。查阅、重建与独立复验，运行配置不等于已求解会话 |
| [扫描与主机并发更新](../experiments/phase-iv/README.md#扫描和主机同时写入时谁保留结果)（研究入口） | 一种设计来源，8 份契约、56 个完整模块设计与修复起点 | `python3 -m research.phase_iv.scan_gate` 核对控制和首次偏离 |
| [双声道接收邮箱](../experiments/phase-iv/README.md#从引脚到带覆盖策略的接收邮箱)（研究入口） | 一种设计来源，12 份契约、60 个控制修复起点 | `python3 -m research.phase_iv.audio_gate` 核对开放与工业控制 |
| [修订路由评分](../experiments/phase-iii/README.md#修订后的路由评分能拒绝旧成功稿吗)（研究入口） | 五个旧路由契约的独立修订，旧入口暂停。[完整实现研究入口](../experiments/phase-iv/README.md#修订路由的完整实现入口)另验第二种合法结构 | `python3 -m research.phase_iii.routing_study` 对齐原检查和双向引脚复核 |
| [连续事件诊断](../experiments/phase-iii/README.md#连续事件能区分三个控制器吗)（研究入口） | 44 个组合条件、31 个合格输入集合 | [按故障对构建](../task_families/lin_sequence/session.py)，用 `python3 -m research.phase_iii.wave_review` 核查 |
| [LIN 外设控制](../experiments/phase-iii/README.md#从总线事件到外设状态)（研究入口） | 三个状态接口，两种规则各六个起点 | `python3 -m research.phase_iii.service_study`，仅受限组合决策 |
| 真实故障复现（研究入口） | [六个接收器、14 份失败稿、40 个可达诊断条件](../experiments/phase-iii/README.md#从一份错误电路生成几种测试) | `python3 -m research.phase_iii.witness_study`，另有[11 份有部分检错能力的修复起点](../experiments/phase-iii/README.md#已经奏效的半份测试能保住吗) |
| 接收器逻辑编程（研究入口） | [采样、状态与交付物](../experiments/phase-iii/README.md#从采样时刻到接收器状态)，六个逻辑对象、每个三种起点，支持[引脚集合及受限连续赋值](../experiments/phase-iii/README.md#输入格式和工程推理能分开测吗) | `python3 -m research.phase_iii.make_receiver --help`，独立于生产 RTL 池 |
| 真实失败激励与约束整稿修复 | [深度 5 FIFO 失败稿](../research/phase_ii/trim.py)、[时序定位](../research/phase_ii/focus.py) | [公开求解与任务材料](evaluation-dataset.md)保留起点、条件和父记录。完整终局目标不变，单列研究条件 |
| 历史失败稿整文件修复 | [两个 Checker 与两种总线对象](capability-study.md) | `python3 -m research.phase_ii.repairs` 查看独立起点，沿用原父任务的功能契约 |
| 诊断激励、串行覆盖与断言、读回检查、历史桥受限修复和时序约束补全 | [当前清单](../experiments/activity-v4/admissions.json)与[模型窗口的活动清单](../experiments/activity-v4/results/activities.csv) | `python3 -m scripts.activity_pool_v5 --compact` |
| 原始单笔、路由、队列、解耦桥（4 个） | 根 [Registry](../tasks/registry.json) | `python3 scripts/tasks.py list`，下文给出生命周期命令 |
| 路由族、队列族、组合桥（7 个） | 各生成包及来源清单 | `python3 scripts/tasks.py --package PACKAGE list`，包内独立准入 |
| UART／I²C／RFFE／SWD、测试生成、参考修复、Checker、综合修复与结构优化（24 个） | [追加 Registry（含原目录）](../tasks/artifact-registry-v4.json) | `python3 -m environment.artifact_task.cli_v4 list`；[逐任务说明与命令](tasks/README.md) |

这些入口复用控制与审计方法，但没有合并成同一个 CLI。根 `scripts/tasks.py list` 只列四个原始任务，不能用它的输出作为项目任务总数。[逐任务库存](../experiments/activity-v4/results/tasks.csv)列出先导前的实测与新版生成池状态。[跨模型登记](../experiments/cross-model-v1/README.md)列出 148 个独立条件。三轮均已在两侧全部启动，444 对中 377 对取得双侧二值结果。[三轮能力比较](../experiments/cross-model-v1/README.md#单轮差异能重复吗)隔离一个受启动计数偏差影响的条件。[配对结果](../experiments/cross-model-v1/README.md#配对实验怎样读)按实际执行位置统计，先导和中断另列。[读桥时序检查器与寄存器追加激励](../experiments/cross-model-v1/README.md#从失败制品派生新任务)形成五种探索条件，沿用父对象分组，单列于主矩阵之外。[从过长终稿继续缩减](../experiments/cross-model-v1/README.md#已经能区分错误为什么还会失败)有五个候选起点。[历史读队列修复](../experiments/cross-model-v1/README.md#读请求的名额何时释放)可在本地穷举四项更新选择，尚未进入工业任务池。[FIFO 激励修复](../experiments/cross-model-v1/README.md#能检出四种错误为何不能区分)的三份错误终稿和两个寄存器缩减起点均完成[工业对照与独立求解](../experiments/cross-model-v1/README.md#从失败制品派生新任务)。[深度 2 FIFO 的四个激励修复起点](../experiments/cross-model-v1/README.md#单轮差异能重复吗)仅有本地引脚重放，未进入工业任务池。单目标 AHB 的[复位触发限制](../experiments/cross-model-v1/README.md#同一道桥接题为什么两次超时要分开记)影响同拍完成的实现，相关超时保持不可判定。[复位后首笔传输修复](../experiments/cross-model-v1/README.md#复位后为什么接不到第一笔请求)和[连续请求就绪信号修复](../experiments/cross-model-v1/README.md#为什么只修空闲状态还不够)从各自未提交的原稿派生，均只做了本地有界验证。[AHB 单地址激励修复](../experiments/cross-model-v1/README.md#一个地址能改变哪些诊断结果)从一次隔离失败派生，目前仅完成本地对照。[RFFE 采样点检查器](../experiments/cross-model-v1/README.md#rffe-读回失败能说明寄存器写错吗)、[整字写入故障区分](../experiments/cross-model-v1/README.md#相同终局错误能否用相同方法修复)和[同前缀误报与漏报复现](../experiments/cross-model-v1/README.md#怎样证明两份失败只代表一个缺陷)均已完成独立双模型求解。两份未能区分误报与漏报的输入另用于四次前缀修复，仍未通过。新增顺序修复只作为先导起点。[逐步保持检错能力的删除计划](../experiments/cross-model-v1/README.md#从一次失败中得到什么新任务)另作派生条件，不增加基础身份。[X2P 访问结束修复](../experiments/cross-model-v1/README.md#响应被阻塞时什么代码可以交给模型修复)从真实失败派生，已跑完 16 种受限改法和脚本交互，两侧均已提交。历史任务另查原入口。完整研究记录与已审查轨迹的分母见[当前交换库存](../experiments/cross-model-v1/paired-study/sweeps-0888.json)，它不是任务准入证书。

**按工程交付选择。** 当前 93 个基础身份包括历史 35 个、生成 RTL 池 53 个和一个[主动 UART 接收覆盖任务](../tasks/uart_rx_sequence_v1/spec.md)，以及两个串行接收边界对象、一个 SPMI 读回对象和一个双通道时序约束对象。78 个有研究记录。另有 43 个诊断条件复用已有对象，交付 `tests.json`。[首批六个](../experiments/activity-v1/D-plan.json)覆盖四个对象。加入新条件后共覆盖 [21 个对象](../experiments/activity-v3/README.md)。查询时可按领域、对象、目标、缺陷和验证方式过滤。加上七个 FIFO 派生起点（含[单编号修复](../tasks/repair_id_fifo_checker_d5_v1/spec.md)与[两种保序缩减](../experiments/activity-v4/README.md#能否每次只删一行)）、四个总线激励缩减任务、UART 接收覆盖、七个断言条件、[读回检查器补全](../tasks/spmi_scoreboard_completion_v1/spec.md)、十一个受限桥修复、[双通道约束补全](../tasks/two_channel_io_budget_v1/spec.md)与两个[时序修复起点](../experiments/activity-v4/README.md#同一组路径提交增量修复)，77 个入口合并六对等价目标后有 71 个采样选项。[逐项对照](../experiments/activity-v4/results/coverage.json)显示，四轮活动研究覆盖其中 40 个入口，该快照未包含后续的 [SWD 换向断言真实先导](../experiments/cross-model-v1/training/swd.json)。实际运行另需匹配私有材料与配置。

11 份历史 X2P [冻结材料](../experiments/activity-v1/legacy.json)已通过[原生交付检查](../experiments/activity-v2/legacy.json)。单笔桥 001 已在[原冻结版本复跑功能对照](../experiments/activity-v3/legacy-control.json)。直接使用握手后的选通曾逃过旧评分。新增[握手后引脚检查](../experiments/activity-v3/handoff.json)后只开放一处赋值的修复。[独立写通道挑战](../experiments/cross-model-v1/README.md#握手之后输入引脚改变会怎样)还覆盖地址与数据，限于固定对照。001 的新起点有[真实模型交付](../experiments/activity-v3/X/results.json)。002 的读目标、003 的容量与 004 的响应顺序也已通过[表达式穷举、原终局套件及工具交付检查](../experiments/activity-v3/README.md#把完整工程收窄到可以逐项验收的修复)。[三次模型提交](../experiments/activity-v4/B/results.json)中 004 通过，002 和 003 因改动许可范围外的文件结尾被拒。两者另有[允许末尾换行可选的入口](../experiments/activity-v4/site-format-plan.json)，不另计任务。七份历史生成包都已恢复受限修复入口。其中三种路由考察读回目标，三种队列和组合桥考察写地址名额何时释放。见[逐包复核](../experiments/activity-v4/archive-audit.json)。完整功能验收和工具检查见[准入方法](../experiments/activity-v4/README.md#提交了哪一份桥)。11 份历史自由实现均未由此取得新版原生求解资格。

另有两份 [AHB→APB 转换候选](ahb-conversion-production.md)完成了工业功能对照，独立挑战发现的响应／地址相关漏检已完成修订与同源码复验；[独立评分及分层准入](ahb-independent-grading.md)已完成公开、终局与保留输入的真实执行，并以当前评分义务下的新一轮 40 次控制运行取得两份来源匹配实例准入。它们已通过[共用消费入口](material-task-consumer.md)的实际 SDK 与独立评分验收，当时进入十一份实例的任务池；当前跨域池见下节；两份 AHB 已分别完成一条真实试次，均为确认的功能／时序失败，样本不足以估计稳定难度。

[前两轮逐任务结果表](../experiments/rollout-calibration-v2/results/tasks.csv)保留当时资格，分别列出历史、首轮与第二轮的次数。合看两轮，24 个有限任务都有实跑证据，11 个旧 X2P 身份的[恢复缺口](../experiments/semantic-calibration-v1/legacy-review.json)另列。在后续语义校准的冻结快照中，88 个基础身份里有 67 个有求解记录。历史记录不能直接授予当前运行资格。

同一个基础契约还可以换起点。例如原本需要独立实现的寄存器组，可以从一份已证实掩码截断的候选开始修复。[18 份条件材料](../experiments/rollout-calibration-v2/results/materials.csv)按基础身份和初始字节归并为 17 组，未增加基础契约数量。见[第二轮研究与质量边界](rollout-calibration-round2.md)。

[寄存器缺陷生成](../experiments/semantic-calibration-v1/README.md)在同一个基础任务上增加四种受控修复条件，并从这些变异产生[检出](../tasks/sc1_detect_v1/spec.md)与[区分](../tasks/sc1_isolate_v1/spec.md)两种激励交付，独立记录起点、验证和交付，不增加基础身份。八次 RTL 修复全部通过。四次激励求解中三次修改后通过，一次未能区分字节反接。[逐次结果](../experiments/semantic-calibration-v1/results/trials.csv)还包括同批六次 FIFO 检查器提交对照。

## 新契约生成与当前可运行池

**组合研究入口**　[串口发送队列](uart-spool.md)提供两个模块体补全条件，共用验证器，分别处理保新和保旧。两例都已完成独立工业评分与真实模型求解，单列于 93 个冻结身份和 v13 生成池之外。

[多目标 AHB→APB 生成器](ahb-router-controls.md)产生了双目标窄访问与三目标整字访问两份契约。两份均完成逐目标功能对照，并分别通过[独立评分与会话验收](ahb-router-grading.md)。两份已通过[原生消费入口](material-task-consumer.md)的来源核对，计入下文的可运行池。

新生产研究另外生成两轮各 20 份地址契约。下列五份曾取得来源匹配准入，现因引脚反例全部暂停。它们是 `batcha`、`batche`、`roundwordn`、`roundworda`、`roundwordq`（完整身份均为 `x2p_router_<名称>_v1`）。其余候选与历史通过版本分别记录，不自动计为当前可运行任务。[生产报告](task-space-production.md)给出工程差异、拒绝原因与实际成本；[工业证据](../experiments/task-space-v1/production/word-controls-v1/manifest.json)不能被材料生成结果代替。

```sh
python3 -m environment.package_pool_v2 PRIVATE_ADMISSIONS PRIVATE_CONFIG
```

该历史入口只核对当时的任务包及运行机制依赖。当前选题必须使用下文包含质量暂停的筛选入口。[生产与运行说明](../task_families/router_v6/README.md)连接契约构造、静态生产、工业门禁、运行准入及原生批量求解。旧入口保持原有任务范围。

两份新增[路由与队列组合实例](../task_families/composed_v2/README.md)已在各自功能对照之外完成独立运行准入。[跨域入口 v13](../environment/task_pool_v13.py)核对五份路由、两份组合、二十二份单目标 AHB、两份多目标 AHB 和二十二份寄存器，共五十三份来源匹配实例。[复位观测复核](../experiments/rollout-calibration-v1/README.md#复位时为什么会漏记响应)后暂停旧包。[新版独立复验](../experiments/rollout-calibration-v2/reset-observation.md)后，组合桥恢复。[单目标 AHB 接口误拒复核](../experiments/rollout-calibration-v2/bridge-local.md)后，旧入口暂停二十二份单目标桥。[v13 重新准入](../experiments/semantic-calibration-v1/ahb.md)保留原始证据，两条消费路径分别通过新资格验证，原完整索引下曾开放五十三份。现行[筛选入口](../research/phase_ii/screen.py)在核对来源后另行暂停五份单笔路由，开放四十八份。原因见[路由引脚复核](../experiments/phase-ii/README.md)。[端口声明质量复审](banked-task-calibration.md)曾暂停二十二份寄存器的新消费；[新语义入口与原生资格](semantic-consumer-readmission.md)已实际验收并逐份复核未变的功能证据，原四十七份恢复消费后，[四份新增 AHB 实例](ahb-banked-production.md)完成共享构建准入和独立消费资格，随后两份多目标桥通过独立准入。来源匹配、后续质量审查和新版消费资格分别检查。原有两份寄存器保留任务身份，以修正复位观察的 v2 完成[完整对照与重新准入](register-readmission-v2.md)；旧版资格的质量暂停和历史模型奖励不变。

AHB 与寄存器共四十六份实例由版本化的共用消费入口处理，其他七份保持历史入口。[跨域两轮批次](evidence-guided-production.md)增加其中十二份：36 份新材料中预选十二份，每份完成独立工业对照；随后三份通过[共享构建准入](register-banked-admission.md)，剩余二十一份又完成[完整跨域验收](banked-crossdomain-production.md)，36 份候选现均准入。[历史准入快照](../experiments/task-space-v2/banked-backlog-v1/pool.json)记录当时身份与来源；[质量暂停时快照](../experiments/task-space-v2/banked-calibration-v1/pool-after-review.json)与[新版恢复快照](../experiments/task-space-v2/semantic-consumer-v3/pool.json)分别保留。四条历史求解见[校准报告](banked-task-calibration.md)，新消费链路另有[一条独立校准](semantic-consumer-readmission.md)，不续跑已停止批次。

mixed 与 status 均有[历史求解记录](../experiments/rollout-calibration-v2/results/tasks.csv)，不可跨版本合并计算难度。v2 原生运行资格来自零模型机制检查。早期新 RO 与混合契约各完成一条[真实模型求解](cross-domain-calibration.md)，分别首候选通过和公开失败后修复通过；AHB 上界窄访问试次仍失败。角色、功能对照与运行资格仍分别核对；[组合运行说明](composed-runtime-calibration.md)解释各层证据怎样关联。

```sh
python3 -m research.phase_ii.screen PRIVATE_POOL_INDEX.json PRIVATE_PROFILES.json
```

当前索引采用 `qualified-task-pool-index-v9`。`entries` 中每项显式指定可信本地的 `admission` 与 `config`；共用消费条目还需 `consumer_qualification`。旧索引与入口保持其版本范围，不能只改 schema 来继承资格。

新增共享构建 profile 的验收与消费见[寄存器运行说明](register-banked-admission.md#如何复用)与[AHB 运行说明](ahb-banked-production.md#可复现的生产与收据)；逐项编译 profile 的验收、启动与审计命令见[重新准入说明](register-readmission-v2.md#当前入口如何与历史共存)；[原运行说明](register-family-runtime.md#怎样复用运行入口)保留历史作用域。组合任务的运行与审计另见[对应入口](composed-runtime-calibration.md#怎样复用这条路径)。

已准入双 RW 寄存器契约另有三份[来源绑定的修复材料](repair-material-consumption.md)，分别对应地址别名、字节使能和复位 Ready 错误。新修复入口具备实际运行机制资格，三份均完成计划准备；本次只有地址别名起点执行完整 SDK 验收，尚无新模型试次。这些是同一契约的交付条件，不加入上述 53 份功能实例计数；旧修复 profile 尚未取得新版语义消费资格，不因实现任务恢复而自动恢复采样。

[历史 AHB 修复生产](historical-repair-production.md)另有两份保持原模型源码的起点，来自已有转换契约的实际公开失败。生产与 SDK 资格之后，[两份各完成一次真实修复求解](history-repair-calibration.md)，均有效提交、终局 Reward=0，已审计导出 v17；没有新增功能实例。

[新增四份 AHB 准入](ahb-banked-production.md)来自未改变生成器的精确窗口参数扩张：共八份合法结构与四十份错误实现完成八十次场景。四份实例随后各完成[一次真实模型求解](../experiments/rollout-calibration-v1/README.md#为什么要追踪每一次编辑的源码)。三份提交均在终局失败，另一条未提交。单次结果不足以估计各自难度。

## 四个原始 X2P 任务

原始四个 Task 定义共用[任务目录](../tasks/registry.json)与[元数据Schema](../tasks/registry.schema.json)。目录描述工程能力、协议、版本、Spec/初始RTL、验证后端、reset/test/submit接口、Policy和Reward契约；它不通过“status=ready”授予评测权限，也不把换随机种子计为新任务。

| Task | 新增能力要求 | 验收规则 |
|---|---|---|
| 001 revision3 | 单笔AXI4-Lite/APB转换、独立写半部、等待/错误/复位 | 原有基线与`validate_v3`保持不变 |
| 002 revision1 | 三目标译码、路由、返回选择、未映射DECERR | 两种参考+13错误对照+真实机制检查 |
| 003 revision1 | 两深度AW/W/AR容量、读写交叠、FIFO配对和仲裁 | 两种参考+15错误对照+真实机制检查 |
| 004 revision1 | APB执行与B/R消费解耦、完成快照、三深度非二次幂FIFO | 两种参考+14错误对照+真实机制检查；实际状态见[报告](task004-evaluation-report.md) |

```bash
python3 scripts/tasks.py list
python3 scripts/tasks.py show axil_to_apb4_queue_003
python3 scripts/tasks.py reset axil_to_apb4_queue_003 .local/queue-work
python3 scripts/tasks.py test axil_to_apb4_queue_003 .local/queue-work .local/queue-public
python3 scripts/tasks.py submit axil_to_apb4_queue_003 .local/queue-work .local/queue-submit
python3 scripts/tasks.py quality axil_to_apb4_queue_003 .local/queue-gate
python3 scripts/tasks.py rollout axil_to_apb4_queue_003 -- \
  --admission .local/queue-gate --out .local/queue-pilot \
  --protocol text-json-atomic-v2 --repeats 3 --limit 9 \
  --max-tokens 600000 --max-seconds 5400
```

统一入口调用既有任务专用实现，不重写UVM或奖励规则；直接使用`python3 -m environment.policy_experiment --task ...`仍有效。手动test/submit会先检查工作区Spec与所选任务一致，防止给相同端口的RTL套错功能契约。元数据非法、任务不存在、路径越界或版本不一致会拒绝执行。

002/003/004的Rollout仍要求当前源码及工具链匹配的实际Quality Gate。当前门禁保守冻结整个environment/verifier/fixtures/tests，因此增加其他任务代码也会使旧准入不能在新checkout直接复用；历史结果仍属于原提交。需要对新checkout重新验收，不能改旧freeze来“升级”。001默认命令、历史Spec及结果不变。

这个基础目录负责统一管理与调用；自动生产由独立的[有限路由任务族](task-family-production.md)与[队列任务族](queue-family-production.md)承担。增加一个Task需要独立契约、实现/错误对照、实际验证、明确版本与人类README。更新目录后仍须在控制器支持的任务集合中显式登记，避免任意元数据动态扩大求解权限。

验证目录和CLI：`python3 scripts/test_task_catalog.py`。这组测试不消耗VCS许可证；真正的RTL验收使用上面的quality命令。`quality`对001调用原有正反对照，对002/003/004执行新门禁；两者的历史验收范围不能混称。

## 生成任务怎样进入同一个执行路径

[路由任务族 v1](../task_families/router_v1/README.md)从 Task002 复用三目标、单事务的协议与验证基础，生成不同地址窗口契约。每份候选拥有自己的 Registry、Spec、验证后端和源码清单；正式 Rollout 仍需该包及工具链匹配的工业准入证据。原有四任务目录和历史结果不变。

[队列任务族 v1](../task_families/queue_v1/README.md)则从 Task003 生成 1/1/1、3/3/3 和 1/1/3 的 AW/W/AR 容量契约，增加与实际事件绑定的容量、回绕和退休边界义务。它使用同一包入口，但保留队列专用 Scoreboard；不是将路由判据套用于时序状态问题。[来源绑定目录](../experiments/queue-family-v1/catalog.json)记录三份准入及待校准状态。根目录 `list` 仍列四个基础任务，生成实例使用各自 `--package` 目录，不混入原冻结 Registry。

通过 `python3 scripts/tasks.py --package PACKAGE ...` 可使用同样的 list/reset/test/submit/quality/rollout 操作。相对工作路径以包为基准。参数化实例不等于独立工程能力，包清单核对也不等于质量验收；生成、准入和求解的区别见[生产方法](task-family-production.md)。

## 任务契约与研究元数据分开更新

[原始 X2P 工程阶段研究索引](../experiments/engineering-stage-research-index.json)（[上一阶段索引](../experiments/task-research-index.json)保留）将每个Task的能力、协议、验证后端、版本、污染风险与各次真实实验关联，提供逐Policy样本量、0/1/null、反馈曝光、Token、耗时和来源哈希。由`scripts/research_index.py`从已审查证据生成，不合并独立生成与修复，也不授予执行准入。每次有新结果更新研究索引，保持冻结Spec/任务包不变。

原始 X2P 的对应实测：[001批量研究](batch-evaluation-report.md)、[002路由](task002-evaluation-report.md)、[003独立生成](task003-evaluation-report.md)、[003同起点修复](task003-repair-report.md)、[003工程工具对照](engineering-tools-evaluation.md)、[004执行/响应解耦](task004-evaluation-report.md)。当前研究报告由此固定索引链接；历史冻结任务包不为追加结果回改。

## 组合契约与环境条件分别计数

[路由／退休组合契约](composed-task-production.md)增加一个 `x2p_routed_queue_v1` Task ID。两种合法结构、19 个错误对照、25 个完整 case、23 个公开 case、48 项需求覆盖和 40 项机制检查已通过[源码绑定的工业验收](../experiments/composed-stage-v1/composed-v2/summary.json)。它与四个原始任务、六个已验收生成实例构成 11 个任务身份，不等于 11 种独立工程能力。

[综合工程环境](engineering-lab.md)则复用 `x2p_queue_three_v1` 的同一 Spec。工具配置和候选版本反馈改变时，需要新的环境冻结与验收，不能增加任务数量，也不能继承旧环境的准入哈希。任务库库存、模型试次与训练候选应分别统计。

[组合阶段研究库存](../experiments/composed-stage-v1/task-inventory.json)逐项区分任务来源、契约差异、准入证据和模型试次状态；三条新试次及候选回退见[研究报告](composed-environment-evaluation.md)。初版组合验证曾漏掉目标相关复位错误，当前使用验证器修订 2，旧证据仍保留供核查。

## 历史有限工程交付：24 个任务身份

当前追加 Registry 为 [artifact-registry-v4.json](../tasks/artifact-registry-v4.json)，包括此前的 UART、I²C、RFFE、SWD、测试生成、累加器／状态寄存器修复、FIFO／寄存器 Checker、综合修复及结构预算任务。两个 I²C 补全起点与原任务共享功能契约。完整交付物、材料包入口及历史适用范围见[有限任务指南](tasks/README.md)。

```bash
python3 -m environment.artifact_task.cli_v4 list
```

这里的 24 个身份与上述 11 个历史 X2P 合计为 35 个历史任务身份；53 份新生成准入实例另列，不自动进入历史 CLI。不同任务的实际准入与模型测量须匹配各自冻结版本。历史 `environment.artifact_task` 及各版材料化入口仍适用于其明确范围。

以下各阶段的数量属于当时的历史库存，并非当前总数。

## 寄存器检查器：独立事件判据的新交付形式

新增[RW](../tasks/register_checker_rw_v1/spec.md)与[W1C](../tasks/register_checker_w1c_v1/spec.md)两种契约，使用VCS逐拍检查候选的状态预测与错误报告，不执行串行VIP。两者均完成工业准入及各一条真实原生工具试次，详见[研究与证据](register-checker-evaluation.md)。

寄存器阶段为11个X2P加22个有限任务身份，共33个身份、31个去重功能／结构契约。[当时追加目录](../tasks/artifact-registry-v2.json)引用原目录而不改写历史；当时cli_v2列出22个有限任务，最早CLI仍列此前20个。新任务的reset/test/submit、材料化及Rollout命令见[复现入口](../experiments/register-checker-v1/README.md)。

## SWD：有限双向传输的新工程对象

[SWD读响应规格](../tasks/swd_read_v1/spec.md)要求目标正确识别线复位与请求、捕获载荷并按阶段取得和释放数据线。它完成19项工业准入及一条真实失败轨迹，见[实际证据与限制](swd-read-evaluation.md)。SWD阶段总量为34个任务身份、32个去重功能／结构契约；新增的是一个有限传输契约，不是完整DP。

[该阶段追加目录v3](../tasks/artifact-registry-v3.json)保留旧目录；cli_v3列出23个有限任务。此契约目前为人工审阅样板，production_v7进行严格材料化，不宣称已能自动生成任意SWD任务。

## 功能保持的固定流程结构优化

[位计数预算任务](bitfold-optimization-evaluation.md)新增资源约束，要求完整功能与两类等价通过后，映射单元数不超过22。15项门禁与一条真实回归失败轨迹已完成。该历史目录合计35个身份、33个去重功能／结构契约；[目录v4](../tasks/artifact-registry-v4.json)与cli_v4列出24个有限任务。production_v8只材料化这份经审阅契约，不宣称任意PPA任务生成。


## 开放工程复验

以接收器中断逻辑为例。给定输入线的过阈时间、采样时刻以及清除和置位的优先级，求解者需要修复一条连续赋值。用 [suite](../research/phase_iii/suite.py) 选择实验中的一个真实起点，先导出题面和文件，再检查修改。本次复核使用 Python 3.14，评分还需能从命令行运行 Icarus Verilog 和 vvp，实测版本 13.0。若工具不在搜索路径中，给评分命令追加 `--prefix` 和安装前缀。

```bash
python3 -m research.phase_iii.suite list --profile logic-study
python3 -m research.phase_iii.suite prepare logic-study logic-0-00-1 my-repair
python3 -m research.phase_iii.suite check logic-study logic-0-00-1 my-repair/decision.sv
python3 -m research.phase_iii.suite recheck --profile logic-study
```

刚导出的原稿会报功能错误。按规格修改后重新执行第三条命令，核对返回的制品摘要、判定类别与奖励。第四条命令从归档重建每个工作区，重新评分每份真实提交并检查是否与原记录一致。去掉 `--profile` 可复查整组开放实验。重新评分不会向历史会话补交文件。

| 可选实验组 | 实际工程活动 |
|---|---|
| cells、pairs、encoding、logic-study | 修复采样逻辑，使用位置项、具名条件项或连续赋值 |
| witnesses、pin-study、active-study、partial-study | 生成或修复能触发特定误报、漏报的输入 |
| service0、service1、scope-study | 修复 LIN 帧结束时的邮箱接纳、响应或通知决策 |
| wave-study、reduce-study | 生成最短区分序列，或从真实过长稿继续 |
| join-study | [采样使能与外设管理](../experiments/phase-iii/README.md#采样允许新帧时旧状态还能正常更新吗)的联合修复 |

表中前 13 组产生了 807 次会话。曾独立从干净源码生成全部起点，重新运行 778 份提交，摘要、结果、评分类型与验证完成标记一致。29 次没有提交。这个检验能发现材料或执行漂移，不能排除评分器自身的共同盲区。它不覆盖商业评分器。

`list` 默认按起点、反馈、执行器与预算去重。前 13 组的 807 次对应 252 个原始条件标识。序列缩减组有 20 个单命令起点沿用同一序列任务，来源标识不同。逐一核对规格、初稿和评分器后，得到 232 个起点和 526 个可选配置。用 `base_condition` 查询同源起点，`aliases` 记录同配置的其他身份。不同反馈的历史会话分开保留。文件相同不能推断所有研究条件等价。

操作员可在新目录中调用 `bind` 装配会话，获得实验条件、任务说明、公开文件、独立评分器和回执复核函数。只将 `export` 导出的两个文件交给求解者。公开数据支持研究复现，不能把整个仓库放在正式盲测的模型工作区内。原始 HSPICE 测量和 LIN 引脚采集作为冻结的工程输入，开放检查不会重新执行这两项商业工作。

开放复验覆盖 21 组、444 个规格起点、976 个配置，1,515 条会话中 1,449 份提交已独立复验。patch-study 要在一对真实修改稿上寻找引脚改动最少的新错误输入，18 对电路各有两种题面。executor-study 的 12 个直接执行条件重用 keep-study 的起点和配置，12 个 SDK 执行条件按 `executor` 区分。shrink-study 将 20 份捕获按是否给出最短长度分成 40 个规格起点。mask-study 检查三种错误行为，18 份规格对应 [9 组可接受输入](../experiments/phase-iii/README.md#为什么-18-份规格只对应-9-组可接受输入)。keep-study 从出现新错的终稿派生 46 个起点，各有三种反馈。join-study 包含 18 个起点和三档环境。component-study 在 18 份源文件上分别提供原参数、增加采样表和再增加可用信号三种规格，按规格计 54 个起点。reserve-study 的提醒只增加 40 种配置，另外 40 条基线复用现有条件。受限赋值必须通过[运算符检查](../experiments/phase-iii/README.md#文本能否按原意进入仿真)。在异或和一元取反之间留空格，或用括号。调用者应使用 `suite.bind`，旧研究版本的评分器仅用于历史复现。

## 按工程义务复现反例

假设要验证“只取 APB 完成时的读数据”。总线另一端既可能是 AXI4-Lite，也可能是 AHB-Lite。两者对返回数据的采样义务相同，但握手和错误应答顺序不同。[挑战库](../research/phase_iii/challenges.py)把同一义务映射到不同的驱动与观察器。选取某种错误时，同时选取相同地址表和激励下的合法控制。只有首个差异的位置、类型、预期和实测值都符合记录，才算重现。

从仓库根目录运行。需要 Python 3.11 或更新版本、完整 Git 历史和 Icarus Verilog，实测版本 13。生成目录必须不存在。只检查 AHB 时可省掉第一条命令和其余命令的 `--routers rebuilt`。在 PATH 找不到仿真器时给仿真命令追加 `--prefix` 和安装前缀。

```sh
python3 -m research.phase_iii.rebuild_router rebuilt
python3 -m research.phase_iii.challenges --routers rebuilt --summary
python3 -m research.phase_iii.challenges --routers rebuilt --obligation completion_data --simulate
```

[修订后的五个修复条件](../experiments/phase-iii/README.md#补充检查会改变实际交付吗)单独查询。运行 `python3 -m research.phase_iii.repair_pool` 列出规格、起点与判据摘要。加 `--prepare x2p_router_batcha_v1 NEW_DIRECTORY` 生成公开规格和初稿。实际打分需操作员通过 `bind` 核对原准入及新门禁。这五项没有恢复旧版空起点的资格。

重建使用两轮公开生产计划和提交 `194ffbe`，对五份路由包逐一验证完整清单。可加 `--reuse` 校验已经生成的目录。挑战入口也可用 `--task` 选具体对象。不带 `--simulate` 只装配和核对证据，不执行新仿真。

|要验证的行为|选择条件举例|独立证据|
|---|---|---|
|写地址或写数据先到，复位后不与新请求配对|`partial_reset`|[先接收地址](../experiments/phase-iii/cancel_aw.json)和[先接收数据](../experiments/phase-iii/cancel_w.json)|
|等到真正完成才返回状态和读数|`completion_error`、`completion_data`|[不同的错误位驱动](../experiments/phase-iii/response-edge.jsonl)与[预备阶段就绪条件](../experiments/phase-iii/setup-ready.jsonl)|
|已映射目标与内部默认应答分开判断|`premature_completion`、`default_response`|[已选目标及单笔地址空洞复现](../experiments/phase-iii/setup-isolated.jsonl)|
|复查历史成功交付的真实错误|`historical_false_positive`|[四份终稿与原始试次的关联](../experiments/phase-iii/router-recheck.json)|

全库独立实跑覆盖 29 个对象、391 份不同源码、505 次源文件与调度组合。166 次合法对照通过，331 次受控错误和 8 次历史反例复现。后者来自 4 份终稿各两种调度。编译与仿真子进程合计 9.52 秒，不含重建与资料核对。这里统计可重现的观察，不能由此推断任务数量、全部错误的检出率或工业准入状态。检查没有调用模型，也不改变原有奖励。

[两种仿真器的补充对照](../experiments/phase-iii/README.md#更换仿真器后能否复现)另有 22 次 AHB 和 18 次写请求配对检查。其中复用既有挑战和历史交付，不能与上表相加统计独立任务。[FIFO 反馈研究](../experiments/phase-iii/README.md#fifo-的失败类型提示能保住正确前缀吗)沿用四个失败起点，新增反馈条件不增加基础契约。上述工业执行的公开记录可用[离线数据包](evaluation-dataset.md)与分组证据查阅，开放套件不包含商业工具。
