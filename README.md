# ProtocolBridge-RL

**将成熟工业验证资源与芯片工程知识转化为可持续生产、可交互、具有可信奖励的 Agent 学习任务。**

大模型能给出一份电路设计，怎样知道它真的解决了问题？一次[闪存页接收实验](experiments/phase-iv/README.md#同一拍确认旧页并交付新页)中，两份设计都能读对连续送来的数据。但如果处理器恰好在新页完成时确认旧页，两份设计都会把新结果丢掉。只看读回数据，可能把有缺陷的实现当成正确示范。

ProtocolBridge-RL 从 AXI4-Lite 到 APB4 的协议转换出发，用工业验证 IP（VIP）观察接口行为，用电子设计自动化工具（EDA）运行设计，再用独立工程判据检验交付。模型可以读取规格、修改工程文件、公开测试和显式提交。研究者能追溯每次反馈与文件版本，查清一项修改解决了什么，又破坏了什么。

[查询任务和接入 Agent](docs/engineering-suite.md) · [工程任务目录](docs/task-catalog.md) · [重建数据与读取轨迹](experiments/phase-v/channel-change/README.md#独立复算) · [评测证据](experiments/phase-v/channel-change/README.md) · [研究档案](docs/README.md) · [从已有 RTL 生成新题的研究](docs/eda-reuse.md)

[训练数据怎样影响真实修复？](experiments/phase-viii/README.md) 同样两行控制逻辑，换一种方式制造训练错误后，模型在新电路上修好的初稿更多，但在历史真实错误稿上没有复现这一优势。[逐组对照](experiments/phase-viii/results.md)把训练、外部工具和交付格式分开统计。也可以沿着[工程测量](experiments/phase-vii/README.md)、[跨来源实验](experiments/phase-vii/generalization/README.md)、[同题训练](experiments/phase-vii/generalization/scale.md)和[整模块修复](experiments/phase-vii/handoff/README.md)复查前置证据。

## 从一个工程问题开始

运行 `python3 -m research.phase_v.catalog list --view quick` 查看低成本面板。想先读数据，可用 `python3 -m research.phase_v.registry --latest summary --by activity` 查看工程活动、样本和判定。[交互索引](docs/trial-index.md)可直接调出一次提交，核对模型拿到的反馈、当时奖励和后来复验的结论。两条命令均可离线使用。

[扩展目录](experiments/phase-v/extended.jsonl)提供 35 个任务族、254 个任务身份和 1,125 个运行配置。例如，同一条队列规则可以让设计者实现硬件，也可以让验证者检查硬件的每一次输出。两种任务复用接口和激励，交付物承担不同职责。更换初稿或反馈还会产生不同配置。

[标准评测](experiments/phase-v/README.md#五次独立启动的实测基线)覆盖 31 个任务族、122 个配置，快速检查取其中 16 个。运行 `python3 -m research.phase_v.reference --channels` 可离线复算。DeepSeek 在 610 次启动中提交 562 次，获得 549 次二值判定。帧重启和[音频切换声道](experiments/phase-v/channel-change/README.md)时的反例使正确交付由 310 降至 307。旧版 [27 项基线](experiments/phase-iv6/README.md#跨阶段基线)独立保留。

[一份视频检查器](experiments/phase-v/monitor/README.md)修好了复位时的报警，却在换行时丢失此前累积的数据。[短控制器实验](docs/short-controls.md#实际求解后还剩多少不同的目标)逐项枚举输入，24 份失败交付里有 21 份出现这种回归。39 份成功交付只对应 15 个行为函数。计算学习数据的多样性需要同时看输入、输出行为和来源。

[同初稿异规格的对照](docs/specification-pairs.md)揭示了另一种风险。一个只会组合相邻任务补丁的程序，无需读取目标规格也能通过 328/372 个修复起点。排除同族补丁后只通过 84 个。为区分局部修复与规则理解，[实测面板](experiments/phase-v/paired/README.md)让两份规格共用初稿。DeepSeek 三轮都答对 43/64，但 16 对共用初稿的问题中，只有 1 对在三轮里都能把两条规则做对。[公开测试也能帮助程序选答案](experiments/phase-v/selection/README.md)。在另一个多周期面板中，脚本忽略规格内容，仅凭历史提交和公开测试就同时答对了 21/62 对。

[共用错误稿的真实求解](experiments/phase-v/clock-wave/README.md)给出更严格的检验。比如串口校验方式改变后，记分板应当改变报警时机。61 对多周期问题中，17 对至少有一轮双方都对，只有 2 对连续三轮都对。[诊断会话](docs/engineering-suite.md#诊断会话)可以分别复查首次编辑与终稿，区分写出候选和利用反馈选稿。

如果有两份现成答案，公开测试能否替求解者选出正确的一份？[一次漏采检查](experiments/phase-v/sample-history/README.md)演示怎样在发现错误的同时保留对规格理解的要求。再看[真实波形对照](experiments/phase-v/sample-history/study.md)，即使直接给出电路每一拍的输出，模型仍可能把首次差异填错。[存储器测试](experiments/phase-v/production-test/study.md)则展示了另一种风险，程序变短了，却漏掉本来能检出的故障。

有时交付物本身能工作，却实现了另一套产品要求。[流控制实验](experiments/phase-v/stream/study.md)逐份更换验收规则，在 204 份具有明确引脚结果的交付中找到了 24 份这样的案例。

[存储器和断电保持电路的复测](experiments/phase-v/production-test/README.md)给出另一个判断标准。同一份读回记录，复测前是否重置可能让最短测试从一拍变成七拍。用脚本和两种仿真器可以独立核对这些题。[比较全部最短答案](experiments/phase-v/session/README.md#同一答案能解决多少个不同问题)还能找出哪些题允许交同一份程序。例如，[验证请求是否按时释放](experiments/phase-v/response-probes/README.md)和验证能否立即接收下一个请求，有时可以共用同一组输入。

[原始 91 项需求的复审](experiments/phase-v/results/README.md)补上了全部 32 项缺失观测，仍有 88 项缺少第二个确认来源。[一份寄存器反例](experiments/phase-iv6/consolidation.md)展示了为什么修掉第一个错误后还要检查其余字节。若想直接试做验证任务，可以从[检查串行读响应](experiments/phase-iv6/README.md#读响应的检查器能识别哪些错误)开始。

[逐拍检查示例](experiments/phase-iv6/README.md#从系统行为到逐拍检查)提供电源控制、时间戳、数据搬运和数字滤波的开发任务。

[发送器与检查器示例](experiments/phase-iv6/README.md#从同一串行帧派生发送器和引脚检查器)展示如何在同一接口上分别实现串行传输、识别引脚错误，并用公开工具复验。

<details>
<summary>展开查看分阶段工程资产与冻结统计</summary>

| 公开成果 | 封存范围 |
| :--- | :--- |
| 工程研究基础 | 35 个历史任务身份：11 个 X2P、24 个有限工程交付 |
| 自动生产 | 路由两轮共 40 份候选；跨域 36 份、4 份单目标与 2 份多目标 AHB 契约完成工业准入 |
| 新准入任务池 | 53 份在旧入口来源匹配。[引脚复验](experiments/phase-ii/README.md)发现历史成功稿出现反例，现行入口暂停 5 份路由，开放 48 份。另有[五份修订路由完整设计](experiments/phase-iv/README.md#五份完整设计的实际交付)单独验收。22 份单目标 AHB 仅在新版预检下恢复。两份组合桥已完成[复位观测修正与独立复验](experiments/rollout-calibration-v2/reset-observation.md)，旧包继续暂停 |
| 验证工程活动 | [77 个活动入口](experiments/activity-v4/README.md)包括 43 个诊断条件、十一个序列派生起点、串行接收覆盖与[换向断言](experiments/activity-v4/README.md#总线已经交还了吗)、读回检查、十一座桥的受限修复及板级时序约束补全与修复 |
| 工业资源 | AMBA、UART、I²C、RFFE、SWD 五类有限任务级 VIP，另有 SPMI 扩展读写实测引脚回放。另有 [TetraMAX 故障检出复核](experiments/phase-iv5/tester.json)、[VCS 与 URG 覆盖观测](experiments/phase-iv5/code-coverage.json)、DC、Formality 及 [PrimeTime 端口约束差分检查](experiments/activity-v4/README.md#观察哪些约束确实作用在时序路径上) |
| 跨模型主实验封存时的交付 | 1,339 条研究记录、1,277 条公开可复核工具轨迹。研究总数含 20 条中断和一条覆盖不足的独立复核记录。交换 v1–v19 与[直接函数调用先导](experiments/cross-model-v1/README.md)。[148 个配对条件](experiments/cross-model-v1/binding-review.json)均已在两侧各启动三次，[一对因启动计数偏差单列](experiments/cross-model-v1/README.md#第三轮已覆盖哪些条件)。[主队列 888 次、32 次派生试验与 12 次检查器复测](experiments/cross-model-v1/README.md#配对实验怎样读)分开核算 |
| Phase II 研究 | [九批 DeepSeek 求解](docs/revision-study.md)共 124 次，122 条完整轨迹、109 次二值判定、50 次成功、15 条严格修复链。与此前封存库存合计 1,463 条研究记录、1,399 条完整工具轨迹 |
| [Phase III 工程与反馈研究](docs/engineering-evidence.md) | 1,598 次 DeepSeek 启动，1,597 条完整轨迹，427 份正确交付，含 197 条复验修复链。[开放套件](docs/task-catalog.md#开放工程复验)可重建 444 个规格起点。当时累计封存 3,061 条研究记录、2,996 条完整工具轨迹 |
| [Phase IV 跨来源研究](docs/phase-iv-report.md) | [17 批](experiments/phase-iv/publication.json)共 1,640 次 DeepSeek 启动，1,628 条完整交互。754 次终局成功，复核排除两份误判，留下 752 份示范候选，含 191 条完整修复链。当时累计 4,701 条研究记录、4,624 条完整工具轨迹。没有进行模型参数训练 |
| [Phase IV 配置补测](experiments/phase-iv/README.md#配置覆盖补测) | 216 个未运行配置和 90 个仅有空奖励的配置各启动一次，另有一次中断后独立补测。当时 1,471 个配置中 1,442 个有二值结果 |
| [系统性能力评测](experiments/phase-iv5/README.md) | 追加 3,382 次 DeepSeek 求解，793 次成功、2,145 次失败、444 次未判定。原配置中 1,465 个取得二值结果。当时累计 8,390 条研究记录、8,310 条完整交互 |

</details>

[从一个补丁理解新任务怎样产生](experiments/phase-iii/README.md#找出补丁引入的最近回归)。模型修掉了测试指出的错误，是否也破坏了别的输入？项目将修改前后的两份真实电路交给下一次求解，要求只改变尽量少的引脚就能复现新错误。枚举和独立逻辑检查验证答案，允许存在多种同样短的解。

表中分别是历史库存、候选生成、当前准入和实际数据产出的统计，不能互相替代。以[任务目录](docs/task-catalog.md)、[当前准入依据](docs/task-catalog.md#新契约生成与当前可运行池)、[本阶段交付](docs/evaluation-dataset.md)和[历史交换库存](experiments/cross-model-v1/paired-study/sweeps-0888.json)为准。历史任务需匹配各自冻结来源，并非全部已在最新 checkout 重新验收。

历史试次中的[同步复位评分误拒绝](docs/material-calibration-quality.md)保留原始零奖励；此前[四条真实求解与端口声明质量挑战](docs/banked-task-calibration.md)又发现等价写法被提前拒绝，按计划停止后续两条采样。轨迹审计通过不等于奖励依据可靠，质量复审可以暂停已经取得历史准入的任务。

[主实验版本审计](docs/phase-ii-evidence.md)发现，835 次提交中有 280 份终稿没有公开测试。其中 269 份在最后一次内容变化前已经收到测试额度用完的反馈。判断模型是否有机会复验，需要同时查看文件版本和工具余量。

[能力地图与选题回测](docs/capability-study.md)按基础对象、工程活动和缺陷查询 148 个实验条件，也可导出四份来自真实失败的修复起点。它们沿用原有功能契约，单独统计交付条件。

[版本与测试额度研究](docs/revision-study.md)在冻结库存之外单列 DeepSeek 先导与干预实验。在 16 个条件的 96 次对照中，按条件等权，多给两次测试后未测终稿占全部启动的比例下降 21.9 个百分点，成功率上升 7.3 个百分点。条件集中在四个来源组，成功率差异仍有很大不确定性。

[两个新增的发送队列](docs/uart-spool.md)要求在清空、丢字节和串口发送之间维持正确的状态关系。八次求解首测全部失败，其中两次在修改和复验后正确交付。其余六份的错误均由独立符号反例和连接完整发送器的仿真复现。

[首轮真实求解研究](docs/rollout-calibration-report.md)覆盖 34 个基础身份、62 条新试次。47 条取得可信终局判定，36 条通过。11 条在公开测试通过后以文字答复结束，没有提交。为什么要追踪模型实际交付的版本？双目标桥试次中，模型收到失败反馈后又调用了编辑工具，但提交的仍是已经失败的同一份源码。判断模型是否验证过修改，需要把实际文件内容、反馈送达与最终评分连起来。

[第二轮研究](docs/rollout-calibration-round2.md)把真实失败文件用作新起点。一个寄存器实现把 32 位写掩码压进四位变量，三个新会话都修好了它，其中两个先复现失败再修改并复验。该轮 58 次真实求解中，39 次正确交付，7 次有完整修复链。把成功的文件和产生它的过程分开看，才能判断下一批任务适合练习实现还是调试。

**同一块电路，换一种交付，能观察到什么？** 在[同一寄存器的四种受控错误](experiments/semantic-calibration-v1/README.md)上，模型交付了 8 份正确实现，却没有一次在求解中收到失败再修复。让模型为这些缺陷设计测试，四次首测都失败，三次经过修改和复验正确交付。另一次始终同时选中或关闭首尾字节，无法发现字节选通反接。这个差别提示我们，想研究多轮修复，可以保留电路和已验证的缺陷，改变模型需要交付的工程成果。

[跨对象诊断研究](experiments/activity-v1/README.md)把相同问题带到另一组寄存器、AHB 桥和 FIFO 检查器。举例来说，一次写入让三个错误电路都读出了错误值，其中两个却给出完全相同的值。这份测试能发现故障，无法指出是哪一处故障。把这两个目标分开评分，可以分别观察模型的检错和诊断能力。[查看先导前 93 个基础身份的实测地图，其中 78 个有研究记录](experiments/activity-v4/results/tasks.csv)。

实际求解会暴露哪些任务值得继续生产？[最近两轮的 84 次求解](experiments/activity-v4/README.md#哪些条件下观察到了不同结果)中，44 次正确交付合计 33 份不同文件。6 条轨迹保留了失败、修改、最后修改后公开复验和同一文件终局通过的完整过程。按文件去重时，选择成本最低的记录会丢掉其中两条。

**换了交付目标，真的多测了一种能力吗？** [批量门禁与目标重叠检查](experiments/activity-v2/README.md)发现，两份限定的 AHB 桥上，只要检出全部缺陷，就一定能区分它们。相同推理用到 FIFO 就会出错。一次满队列交换可能让两个错误检查器同时报错，紧接着复位又会抹去后续差异。新的采样入口保留这类能拉开差别的目标，合并已证实等价的选项。[对寄存器实测](experiments/activity-v3/insertion.json)还发现，多写一次可能抹去原先能区分两种错误的读值。因此缩减测试序列时，每一种删法都要从复位重新执行。

**适用范围**　现有证据覆盖具体工程契约的生产、工业准入、Agent 求解和数据审计。任意拓扑组合及大规模在线训练采集尚未验证。独立的 [T0](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/8db83c6ff9502d83784feaaaed0e2a7dd33e2fef/docs/phase-t0-training.md) 和 [T1](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/97aefd8c10475c7baac41b3d56fedeaf07d3ae09/docs/phase-t1-training.md) 研究考察有限任务上的参数更新。本评测流程不更新参数，不能由通过率推断训练收益。

[整体架构](#1-整体架构) · [工程资源](#2-工程资源与任务空间) · [任务生产](#3-任务生产) · [验证与准入](#4-验证与奖励) · [Agent 环境](#5-agent-求解环境) · [数据策略](#6-rollout-与数据策略) · [复用入口](#8-项目结构与快速开始)

## 1. 整体架构

一个专业任务要同时回答三个问题：要求模型完成什么、怎样可靠判断交付、怎样从真实求解获得学习材料。随着任务增加，还要回答如何复用已有验证能力来生产以前不存在的任务。

<p align="center"><img src="docs/diagrams/task-production-architecture.svg" alt="工业资源与工程知识进入有限契约和任务生成器，经实例功能验收与运行资格进入任务池；Agent 求解产生轨迹和独立奖励，数据研究反向指导生产；RL Trainer 尚未接入。" width="760"></p>

[查看原尺寸架构图](docs/diagrams/task-production-architecture.svg)。

| 系统 | 核心职责 | 交付 |
| :--- | :--- | :--- |
| **任务生产** | 定义合法工程契约，生成 Task 与验证材料，完成分层准入 | 来源匹配的可运行任务池 |
| **Agent 求解** | 在受控环境中阅读、编辑、测试、提交；独立评分 | 实际求解轨迹、最终制品和 Reward |
| **数据策略** | 区分真实反馈、有效修复、回归、失败及成本 | 待复审学习材料与下一轮生产依据 |

Task 是一份明确的工程工作契约；Verifier 是独立判断该契约是否满足的程序；Environment 负责模型可以操作的文件、工具及反馈；Quality Gate 则先检验任务及判据是否有足够的准入证据。Task Generator 与 Task Pool 将这套单任务闭环扩展到重复生产和跨域查询。

项目已有两个实际循环：内层是模型使用工具求解，外层是研究者依据结果修订任务、验证器、反馈及生产分布。一次 Rollout 中模型参数保持不变；外层研究迭代也不是训练器参数优化。

## 2. 工程资源与任务空间

芯片工程中的协议、时序、状态和结构可以提供明确的输入输出与可观察行为。成熟 VIP 能驱动并监测真实接口；EDA 软件能够编译、仿真、综合和检查等价。但单端协议合法不等于设备功能正确：例如一笔 AXI 请求被错误地转换到另一个合法 APB 地址，两端握手可以都合法，端到端映射却不正确。

因此项目将工业工具提供的判断与任务专用的独立工程语义相结合。

| 工程资源 | 已实际用于哪些有限任务 | 项目补充的判断 |
| :--- | :--- | :--- |
| AMBA VIP | AXI4-Lite → APB4、AHB-Lite → APB4、测试生成、主动 APB Master 驱动寄存器 | 地址与数据阶段映射、队列与退休、错误响应身份、寄存器更新 |
| UART VIP | 8N1／8E1 发送器修复、[主动发送 8N1](tasks/uart_rx_sequence_v1/spec.md) | 位时间、停止位边界、接收脉冲与连续帧交互 |
| I²C VIP | 写入接收、事务内组字、骨架补全 | ACK 时序、实际引脚解码、输出时刻与 STOP 状态 |
| RFFE VIP | 有限 RW／W1C 寄存器设备 | 串行帧、方向、寄存器状态与读回 |
| SWD VIP | 有限 DP 读响应 | 换向、捕获载荷、校验、复位与驱动权 |
| VCS / 独立事件模型 | FIFO、寄存器 Checker、结构化测试与功能检查 | 对照实际事件、误报／漏报、活动完整性 |
| DC / Formality | 可综合性修复、独立参考等价、固定流程结构预算 | 完整功能优先、综合结构与变换一致性 |

资源能力限定于已验证的接口角色和契约。例如 SPMI 任务使用独立解码的引脚回放，载荷断言已有模型交付，[读回检查器](experiments/activity-v4/L/results.json)也有两次实际正确交付。PrimeTime/PX 的历史教学库测量仅用于约定条件下的流程验证，不是工业 PPA 奖励。[工具能力与版本](docs/toolchain.md) · [VIP 资源范围](docs/vip-inventory-r2020.12.md)。

### 从一个工程对象到多个任务形式

以 X2P 为例，Agent 可以实现协议桥，也可以构造能够暴露桥接错误的激励。[两份历史提交](experiments/cross-model-v1/README.md#为什么交替读写漏过了两份错误)都能处理交替读写，却在连续写时分别卡在接收请求和启动下游访问。RFFE 的 RW／W1C 状态语义还可以单独变成寄存器 Checker，让模型根据已解码的读写事件判断实际读回是否正确，不必同时实现串行引脚逻辑。

| 交付形式 | 代表实例 | 独立验收 |
| :--- | :--- | :--- |
| RTL 实现 | X2P、I²C、RFFE、SWD、APB 寄存器 | VIP 与独立功能／时序模型 |
| 缺陷修复／骨架补全 | UART、累加器、状态寄存器、I²C | 独立回归或可信参考等价 |
| 验证激励 | X2P、寄存器、AHB、FIFO、UART | 合法行为核验、缺陷检出与区分、最短复现或场景覆盖 |
| Checker 与断言 | FIFO、寄存器、SPMI 读回、UART 接收及 SWD 换向 | 独立模型与实测事件核对触发、误报和漏报 |
| 约束补全与修复 | 双通道输入、输出的建立与保持要求 | 固定网表上对照八条路径的余量变化 |
| 综合修复／结构优化 | 位计数、尾零计数、位计数资源预算 | 功能、综合、两类等价及固定指标 |

完整历史任务、生成任务与各自入口见[任务目录](docs/task-catalog.md)；24 个有限工程交付见[逐任务指南](docs/tasks/README.md)。

### 任务空间不是任务数量

任务空间由接口角色、功能语义、拓扑、参数、状态与交付要求共同决定。工程上可以实现的组合，不一定已具备可生成和可验证的资源。

目前[有限空间分类器](task_families/router_space.py)会区分协议契约矛盾、尚未验收的接口角色、缺少位宽转换判据、需要组合验证义务和当前可生成的候选。它不是任意协议组合引擎，也不授予工业准入。

## 3. 任务生产

早期先手工构建代表性工程问题，再从中提取可复用规则。原始 X2P 四题分别测量基本转换、空间路由、有限并发和执行／响应解耦；后续生成器开始接受新的有限契约。

| 原始样板 | 工程能力 |
| :--- | :--- |
| [Task001](tasks/axil_to_apb4_001/README.md) | 单目标、单笔事务、独立 AW/W 接受、等待、错误与复位 |
| [Task002](tasks/axil_to_apb4_router_002/README.md) | 三目标地址译码、局部地址转换、响应归属与 DECERR |
| [Task003](tasks/axil_to_apb4_queue_003/README.md) | 独立 AW/W/AR 请求队列、配对、轮询仲裁、有限未退休容量 |
| [Task004](tasks/axil_to_apb4_decoupled_004/README.md) | APB 执行与 AXI 响应消费解耦、独立响应队列与数据快照 |

最新生产研究不再仅从预定义目录复制任务，而是在支持域内从新契约装配 Spec、初始 RTL、多种合法结构、适用错误对照、激励、验证义务、独立判据和来源清单。生成成功仍只是候选；工业功能对照和运行准入另行完成。

[跨域两轮生产](docs/evidence-guided-production.md)使用冻结生产器生成 20 份寄存器与 16 份 AHB 转换契约，36 份现均完成[独立实例验收](docs/banked-crossdomain-production.md)。寄存器和 AHB 的完整控制集合均已有来源匹配的共享构建方法；[新四份 AHB 契约](docs/ahb-banked-production.md)进一步完成实例准入与消费资格。每个实现仍实际仿真，领域独立判据保持不变。复用的是来源匹配的机制，新实例的功能结果不会从旧任务继承，也无需为新身份增加运行器分支。第二轮选题使用契约特征和实测成本；历史失败加分在该小批次未改变选中结果，尚不能据此宣称模型反馈改善了生产分布。

把单目标桥接到两个外设会带来新的问题。两个地址都换算成偏移 4，桥怎么知道应返回谁的数据？[多目标转换实验](docs/ahb-router-controls.md)分别检查每个目标的存储、等待、响应和复位，并直接统计上一笔退休和下一笔接受同拍发生时的目标切换。两种拓扑均已完成[独立评分与提交验收](docs/ahb-router-grading.md)。[原生工具验收](docs/material-task-consumer.md)进一步核对提交前后的行为，两份契约已进入任务池。

### 3.1 从新地址契约批量生产

下面是[字对齐路由生产器](task_families/router_v6/README.md)支持的一份示例契约。窗口以基址和字节长度表示，接口仍为 32-bit AXI4-Lite 到三个 APB4 目标、全局最多一笔未退休事务。

```json
{
  "task_id": "x2p_router_example_v1",
  "windows": [[4108, 4100], [327692, 16], [2147549196, 64]],
  "purpose": "Exact local address across a page and small-target boundaries."
}
```

首个窗口从 `0x100c` 开始，跨越全局地址 `0x2000`。访问 `0x2000` 时正确局部地址是 `0xff4`，不能用直接截取低 12 位代替完整基址相减。新参数因此引入新的边界和内部进位义务。可信侧另外枚举字节归属作为独立锚点，并生成适用的错误实现，避免参考与检查只互相认同同一表达式。

| 生产证据 | 第一轮：页对齐域 | 第二轮：字对齐域 |
| :--- | ---: | ---: |
| 生成并静态通过 | 20 | 20（24 个提案中先拒绝 4 个） |
| 当轮完整工业对照 | 5（历史判据） | 3 |
| 修订后来源匹配准入 | 2 | 3 |
| 完整模型求解记录 | 2 | 1 |

第一轮另有一条可信分类问题导致的中断。第二轮依据已观察的质量问题、验收成本与地址特征选择三份实例，未使用保留评估或模型成功率筛选。

20 份第二轮材料约 72.2 秒生成；选中实例的完整工业对照分别约 722.8、692.8、640.8 秒。每份有两种合法结构、17 个错误对照和 116 条实际仿真记录。控制银行在同一实例中一次编译、二十次复用构建产物，不复用判定结果，也没有证明跨实例通用编译缓存。

[实际生产、选择和成本](docs/task-space-production.md) · [批量生成代码](task_families/router_v6/batch.py) · [选择器](task_families/router_v6/select_v2.py)。

减少重复编译需要先确认验证工作没有减少。[AHB 等工作量构建对照](docs/ahb-build-cost.md)对两份契约重跑 40 对场景，判定与活动账目一致；封闭控制集合的编译次数从 24 次降为 2 次，两份总耗时分别从 593.1 / 487.6 秒降至 172.3 / 152.1 秒。每条路径只有一次测量，且这一复用不适用于任意 Agent 提交，也不继承旧奖励。

[寄存器 v2 的新对照](docs/register-build-cost-v2.md)也保留修正版复位检查，23 对完整控制的结果与活动一致；一次编译封闭控制集合后，相同工具工作量耗时由 503.5 秒降至 131.8 秒。随后[共享构建取得实例准入与消费资格](docs/register-banked-admission.md)，并在[21 份跨域候选的完整剩余集合](docs/banked-crossdomain-production.md)中实际复用：12 次编译、326 次仿真，54 个合法实现通过、191 个错误实现被拒绝。它只优化可信控制集合的构建，任意 Agent 提交仍独立评分；本批没有增加模型轨迹，也没有用未测的独立编译时间计算加速比。

### 3.2 新的资源角色如何扩大生产域

过去 X2P 使用主动 AXI Master 与 APB Slave 验证协议转换；主动 APB Master 是不同的验证角色。新角色探针实际完成六笔访问、十二个等待边沿，三个行为错误被拒绝后，才用于生成 APB 寄存器设备。

[APB 寄存器任务族](task_families/apb_register_v1/README.md)接受 2–4 个独立地址的 32-bit 寄存器、RW／RO／W1C 访问方式、复位值、位写掩码以及 0–3 拍等待。合法域还受错误见证适用性约束。设备专用状态由独立模型维护，而不是让通用 VIP 存储预测代替功能判据。

例如普通寄存器旧值 `0x12345678`，写入 `0xa1b2c3d4`，PSTRB 为 `0101`，全部位可写时应读回 `0x12b256d4`；若是 W1C，则写入 1 只清除允许修改的相应位。两种语义需要不同的验证义务。

mixed 与 status 两份实例在早期评分版本下完成了正反对照和运行准入，其中 mixed 的历史模型试次首份编辑通过、提交同一源码，终局检查 582 笔访问及 51 项必要覆盖。后续合法结构挑战确认了同步复位观察误拒绝，旧版新采样暂停；[v2 完整功能对照](docs/register-verifier-v2.md)与[独立原生消费及重新准入](docs/register-readmission-v2.md)已完成，历史奖励保持不变。[主动角色探针](verification_components/apb_master_v1/README.md) · [真实寄存器求解与成本](docs/register-family-runtime.md)。

### 3.3 工程能力组合产生新验证义务

地址路由解决请求属于哪个目标；请求队列解决何时接受、执行及退休。组合后，目标身份必须贯穿整个生命周期。两份新组合契约固定三目标、每个 AW/W/AR 通道两个未退休名额、单 APB 执行器，接受新的有限地址布局。

不能简单合并原有两套覆盖表。新判据要求三个目标在写／读 Setup、写／读 Access、B／R 响应等待六种阶段实际经历复位，即 18 项交互义务。两份实例各有两种合法结构通过 44 个完整场景、38 个功能错误对照被拒绝，并分别取得运行准入。

开发时还发现错误注入的非阻塞赋值被后续正常赋值覆盖；原负例没有产生预期缺陷。通过定向复验修正错误注入，再执行完整验收。

[组合生产](task_families/composed_v2/README.md) · [组合运行与实际失败](docs/composed-runtime-calibration.md)。

## 4. 验证与奖励

### 4.1 工业 VIP 与独立 Scoreboard 分别负责什么

<p align="center"><img src="docs/diagrams/verifier-architecture.svg" alt="X2P 中主动 AXI 与 APB VIP 驱动和观察 DUT，独立 Scoreboard 比较预期及实际事务，并结合时序和活动检查产生评分。" width="760"></p>

[原尺寸图](docs/diagrams/verifier-architecture.svg)。图以 X2P 为例，其他任务使用各自专用判据。

在基础协议桥中，实际 APB 内存根据 APB Monitor 观察到的地址、数据与字节使能更新，独立预期内存根据原始请求更新。如果两端合法握手但桥接地址错了，端到端 Scoreboard 仍能拒绝它。队列任务又加入独立引脚账本，核对已接受请求与退休响应，避免只依赖检查器内部队列状态。

一个任务也可以评价功能以外的明确工程要求。位计数结构任务先检查全部 256 种输入、DC 完整组合映射、独立参考等价和候选自身网表等价，再读取映射实例数是否不超过 22。功能错误不能凭更小结构通过。这个固定教学库指标不是芯片面积或真实工艺 PPA。[结构优化实测](docs/bitfold-optimization-evaluation.md)。

### 4.2 Quality Gate 检验奖励是否可信

如果错误 RTL 也能获得 Reward=1，训练数据就可能产生错误学习信号。质量门禁因此不仅运行正确实现，还用有针对性的错误制品挑战判据；功能负例必须真正进入相应验证路径，不能把编译失败当作功能检错。

早期非二次幂路由的一个错误地址掩码曾在 27 个 case 和 1728 个必要交叉 bin 全满的情况下获得 1。新增窗口内部进位激励后，同一错误源码实际失败。UART 停止位结束边界、FIFO 回绕后的错误身份也出现过类似漏检。这说明必要覆盖不等于完备性，组合与参数变化必须产生新的验证义务。

[路由漏检同源码复验](docs/router-family-evaluation.md) · [UART 与 Checker 漏检](docs/task-production-stage-v2.md)。

最新生成任务采用分层准入，而不是为所有实例无条件重复公共验收或继承旧结论：

| 层次 | 检查内容 |
| :--- | :--- |
| 资源资格 | 实际 VIP 角色、工程能力与工具链 |
| 契约与生成检查 | 合法参数、完整材料、适用错误见证、依赖 |
| 实例功能对照 | 正确结构通过、功能错误被拒绝、活动与覆盖 |
| 运行资格 | 真实工具机制、权限、预算、提交停止和反馈边界 |
| 来源匹配准入 | 实际材料、实例对照、运行资格、配置与输入一致 |

匹配的公共机制证据可在其适用范围内复用，具体实例仍须自己的工业对照。当前跨域池在来源匹配之外检查后续质量审查。二十二份寄存器曾因等价端口声明误拒绝暂停；[新源码入口与原生消费资格](docs/semantic-consumer-readmission.md)重新实测，并逐份复核未变的功能证据后，原四十七份实例恢复开放；随后[四份共享构建 AHB 实例](docs/ahb-banked-production.md)完成独立功能与消费验收。加上双目标与三目标桥，共五十三份来源匹配。新的[复位观测复核](experiments/rollout-calibration-v1/README.md#复位时为什么会漏记响应)曾暂停两份组合桥。[复位前采样与重新准入](experiments/rollout-calibration-v2/reset-observation.md)后，新包恢复开放。随后[单目标 AHB 接口误拒复核](experiments/rollout-calibration-v2/bridge-local.md)暂停了 22 份使用旧预检的单目标入口。[新的语义入口](experiments/semantic-calibration-v1/ahb.md)分别验收逐实例与共享构建两条路径，逐份核对来源后恢复了这 22 份。旧版暂停与历史奖励不变。[质量门禁](docs/task-quality-gate.md) · [含质量暂停的跨域查询](research/phase_ii/screen.py) · [共用消费入口及真实验收](docs/material-task-consumer.md)。

### 4.3 Reward 的边界

| 结果 | 含义 |
| :--- | :--- |
| `1` | 完整通过任务约定的必要检查 |
| `0` | 确认违反任务契约，包括按契约确认的候选编译／结构错误 |
| `null` | 未提交、无效提交、可信环境故障或其他不可可靠判定情形；保留具体分类 |

公开测试是模型开发反馈，不是最终奖励。提交冻结并确认求解停止后，可信侧使用冻结的终局输入独立评分；另行保留评估用于研究，既不回流求解，也不用于替模型选择提交或筛选训练样本。

## 5. Agent 求解环境

模型提出读取、修改、测试和提交请求。控制器独立检查权限和预算，把实际执行的文件版本、返回内容和后续模型请求关联起来。比如一份设计通过检查后又被编辑，工具应当让之前的读数失效。只有冻结提交之后，评分器才在独立环境里检查最终文件。

[当前开放接口](docs/phase-iv-consumption.md#核查提交与接入自己的-agent)把模型请求交给调用方提供的发送函数，既能接推理服务，也能用公开回执重放。历史 DeepSeek Harness（DSH）路径则通过 SDK 管理工具。二者都需要保留工程权限和制品核验。仿真器内部的验证环境负责驱动和观察设计，模型不能操作其中的私有判据。

| 工具配置 | 实际范围 |
| :--- | :--- |
| `read / edit / test / submit` | 新有限任务及生成任务的原生交付路径：读 Spec 和唯一交付物、编辑、公开验证、冻结提交 |
| `compile / synth_check / inspect / experiment / observe` | 与基本动作组成九动作工程配置，已在特定 X2P 三深度队列契约上联用验收；其他任务不自动继承 |

早期文本 JSON 动作研究发现，模型提出编辑时，代码有可能并未改变。历史原生接口通过 DSH SDK 注册工具，可信控制器独立检查参数和固定交付文件，分别记录提案、执行、反馈送达和下一轮模型请求。模型用文字结束但没有 submit 时，不代交、不补分。工作／临时目录及进程、IPC 隔离已有实测，网络与执行身份仍共享，并非完整恶意多租户隔离。

![原生工具交付的模型提案、控制器执行、实际反馈送达及提交边界。](docs/diagrams/native-delivery.svg)

[原尺寸图](docs/diagrams/native-delivery.svg) · [原生工具实测](docs/native-tool-delivery-evaluation.md) · [九动作环境](docs/engineering-lab.md)。

### 一次真实的生成任务 Rollout

新生成的路由 E 契约实际经历：read Spec/RTL → edit → test FAIL → edit → test PASS → submit。首个被测候选未驱动 PPROT，工业协议检查发现未知值；模型当时只收到受控错误类别。后续修改包含 PPROT 驱动与其他逻辑调整，公开 22 case 通过后提交同一源码，终局与保留各 27 case 通过。该条试次记录了真实失败后修复，但不能把全部改善归因于单一代码修改或某种反馈方法。

另一条 A 契约先通过部分场景，随后在相同公开输入上产生回归，最终未公开测试的版本提交失败。真实轨迹及版本关系见[生成任务校准](docs/generated-task-calibration.md)。

### 为什么需要主动实验与精确观察

Task003 的容量契约要求请求直至 B/R 响应握手才释放未退休名额。历史错误 RTL 在 APB 执行完成后提前接受第三个 AW；受控运行时实验通过引脚事件记录了这个具体违规。综合通过或工具返回更多信息都不能自动解决状态推理问题。

主动实验与事件导航支持受控激励及指定握手附近的时序观察，不开放任意内部信号、自建可执行 SV Testbench 或可信测试文件。[运行时实验](docs/runtime-experiments.md) · [事件导航](docs/runtime-events-v2.md) · [实际错误证据](experiments/runtime-tools-v1/observed-capacity-counterexample.json)。

同一功能契约还可以生产不同的修复起点。[历史 AHB 失败材料](docs/historical-repair-production.md)保持原模型错误源码与原功能判据；[两条新修复求解](docs/history-repair-calibration.md)均实际编辑、测试并提交，终局都失败。一条提交未测新源码，另一条恢复已测失败的同一源码，说明数据分析需要核对候选身份，而不能只数编辑次数。这新增的是交付条件与真实轨迹，没有新增功能契约。早期[寄存器受控变异修复](docs/repair-material-consumption.md)保留自己的来源和资格边界。

## 6. Rollout 与数据策略

一个任务环境可以供未来不同模型反复执行；一次 Rollout 则是固定模型在特定任务、工具和预算下发生的实际求解。二者是不同的交付物。

| 数据分区 | 用途 |
| :--- | :--- |
| `training/rollouts.jsonl` | 实际模型动作、执行与送达观察、候选、提交和终局奖励 |
| `evaluation/heldout.jsonl` | 独立保留评估，不替换终局训练奖励 |
| `analysis/offline.jsonl` | 研究者事后分析及相应成本，不补写为模型当时的观察 |
| `artifacts/` 与来源清单 | Prompt、可见制品、候选、任务及实际运行身份的内容绑定 |

原生轨迹进一步区分模型提案、实际操作与反馈是否出现在后续有响应的模型请求中。通过审计不表示验证器完备，也不表示所有记录都适合训练。

[数据契约与各版本入口](docs/task-rollout-exchange.md) · [当前生成域统一导出](scripts/generated_exchange.py)。

### 6.1 难度、反馈与实际工程行为

对组内相对奖励方法而言，同组二值结果全部为 1 或全部为 0 时，这部分奖励缺少区分度。但这不是判定所有任务价值的普遍阈值。难度取决于模型、工程契约、起点和工具条件。

项目的历史研究包括不同诊断反馈、受控工具、候选版本绑定、验证次数预算及不同起点。在队列预算对照中，12 条真实试次只改变两次或六次公开测试额度，更多测试没有在这批样本中带来额外成功修复；这不证明更大预算普遍无效。[预算研究](docs/verification-budget-study.md)。

当前新组合任务也暴露了基础能力问题：一条真实试次执行四次编辑、两次公开检查，仍然把 B/R 响应归属颠倒，最终为 0。基础协议错误会先于复杂队列义务出现，不能把这种失败直接解释为模型不会更深层组合。该轨迹支持进一步研究受控错误定位与任务分解，而不是宣称某种反馈已经更优。[组合行为分析](docs/composed-runtime-calibration.md)。

### 6.2 不只是按 Reward 筛选数据

在冻结的历史 132 条记录中，规则识别出 30 条正确实现示范待审查候选，其中 15 条有实际失败后成功修复证据。新原生与生成任务分别审查，不将这些集合合并成一个训练成功率。此前一组六条生成任务启动记录包含五条完整交换轨迹及一条单独审计的中断；五条中三条可进入实现示范复核，其中一条有实际 FAIL→PASS 修复证据。

有效修复需要对照实际收到的失败、不同源码的有效编辑、同一最终版本的公开通过及独立终局结果；未测试的中间候选保持未知。失败轨迹可用于分析回归、交互错误与提交决策，但不能自动作为成功示范。

[历史用途规则](docs/trajectory-data-uses.md) · [新生成任务用途审查](experiments/task-space-v1/data-use-v1/review.json)。

### 6.3 用结果指导下一批生产

![两次与四次公开测试的逐启动比较。更多机会带来更多完整修复链，也有更多试次没能提交。](docs/diagrams/retest-outcomes.svg)

同样 316 个起点，给四次测试机会后，平均每百万 Token 得到的完整修复链由 1.67 增至 2.50 条，正确候选由 17.46 降至 11.48 份。用同一预算收集修复过程与收集正确示例时，合适的配置可能不同。[配对结果与适用边界](experiments/phase-iv/README.md#更多复验机会的代价) · [按真实成本选择任务](experiments/phase-iv/README.md#选题策略在新求解中保留了哪些能力)

生产选择已经在两轮地址契约中实际使用验收耗时、验证缺口及工程边界特征；任务分解也曾根据 I²C 模型反复遇到的 ACK 时序失败，提供已验证协议骨架来单独测量组字与事务局部状态。这些是数据策略的具体实例，尚未证明训练后的能力提升。

继续扩大任务空间时，需要分开统计理论组合、实际候选、工业准入、模型采样和数据用途。任务实例数、随机种子及不同验证器版本不是独立能力数。

## 7. 当前完成度与限制

| 已有实际证据 | 尚待验证或扩展 |
| :--- | :--- |
| [同一初稿下的不同规格](docs/specification-pairs.md)已有短方程穷举和多周期交叉检查 | 新模型对规则变化的响应与跨来源泛化 |
| 五个生成域共 53 份来源匹配实例，覆盖单目标和多目标 AHB 桥 | 更广 AMBA 角色、跨协议转换、多接口异构拓扑及更大生成域 |
| [AHB 转换候选及漏检复验](docs/ahb-conversion-production.md)、[独立评分与两份实例准入](docs/ahb-independent-grading.md)、[两域共用消费入口](docs/material-task-consumer.md)、[三条真实试次及复位质量挑战](docs/material-calibration-quality.md) 与[寄存器 v2 重新准入](docs/register-readmission-v2.md) | 更广参数与交互义务的独立挑战 |
| 五类有限任务级协议 VIP、独立功能判据、结构预算任务 | 任意协议的可组合验证器、完整属性证明、真实工艺 PPA |
| 分层准入、可恢复批次；[寄存器构建对照](docs/register-build-cost-v2.md)、[21 份批量准入](docs/banked-crossdomain-production.md)、[AHB 跨实例对照](docs/ahb-cross-instance-build.md)与[四实例准入／消费](docs/ahb-banked-production.md) | 跨批次编译复用、更广域生产与仿真成本优化 |
| 原生四动作路径、特定 X2P 九动作工具 | 更广工具资格、受控阶段级定位与完整对抗性隔离 |
| [独立消费、来源隔离与工程复验](docs/phase-iv-consumption.md) | 验证激励的跨缺陷迁移、更多语义组合采样、在线 Collector 与参数训练 |

目前的关键瓶颈不仅是工业执行成本，也包括提交规则是否忠实于任务契约。历史工业任务池查询覆盖五个生成域。单目标 AHB 的两条修订入口都已完成[工业复核、真实求解和轨迹核验](experiments/semantic-calibration-v1/ahb.md)。等价端口声明误拒绝曾触发质量暂停；[新分层准入与 v16 真实求解](docs/semantic-consumer-readmission.md)验证了修正后的消费链路，并保留旧失败、暂停和停止批次。寄存器重新准入后的单条试次首编辑通过，随后两条历史 AHB 修复均失败；这些不同条件不能合并解释为能力升降。[前批研究](docs/banked-task-calibration.md)中的实际修复、持续失败和不可判定记录仍分别解释。各域仍保留专用评分适配，没有任意契约的通用生成器。有限仿真、正反对照和独立参考不能证明全部可能行为。

现有黑盒 API 轨迹缺少 Token IDs、行为策略 log probability 和精确权重版本，不是无损 on-policy 优化器输入。公开代码也可能被模型预训练接触，运行时文件隔离不等于长期未见测试。下一阶段重点是扩大实际合格资源与生产域、降低准入成本，并依据真实模型行为选择值得继续采样的任务。

## 8. 项目结构与快速开始

```text
ProtocolBridge-RL/
├── tasks/                   # 历史任务、Spec、初始材料及版本化 Registry
├── task_families/           # 有限契约、生成器、验证义务与批量生产
├── verification_components/ # 工业资源角色探针与复用基础
├── verification_resources/  # 能力映射与有限交付材料化
├── verifier/                # VIP/UVM、独立模型、场景与评分器
├── environment/             # 准入、任务池、受控工具、运行及原生接口
├── fixtures/                # 合法参考与错误对照
├── scripts/                 # 执行入口、审计及数据导出
├── research/                # 轨迹用途与生产研究
├── experiments/             # 冻结研究、实际结果及证据
├── schemas/                 # 数据交换约束
├── tests/                   # 机制与边界测试
└── docs/                    # 架构、指南、研究报告和 SVG
```

### 在本地复核一份工程交付

研究公开的决策逻辑、检错输入或连续事件任务，可以用 Python 生成工作区，用 Icarus Verilog 独立运行评分器。这个入口不调用模型服务。[任务目录](docs/task-catalog.md#开放工程复验)说明了怎样选取起点、试交文件和重跑整组实验。

```bash
python3 -m research.phase_iii.suite list --profile logic-study
python3 -m research.phase_iii.suite prepare logic-study logic-0-00-1 work-example
```

### 查询历史任务与新任务池

以下查询、历史基线核对和单元测试不启动商业仿真或模型。请在独立的完整 Git 克隆根目录运行。早期路由、队列和组合任务生成器需要从历史提交提取文件。浅克隆可能缺少对应版本，把源码副本嵌在另一份仓库中也可能提取到空归档。

```bash
git clone https://github.com/5Mcv4He/ProtocolBridge-RL.git
cd ProtocolBridge-RL
python3 scripts/tasks.py list                  # 四个原始 X2P
python3 -m environment.artifact_task.cli_v4 list # 24 个有限交付
python3 -m environment.check_baseline
python3 -m unittest discover -s tests -v
```

要启用可选的开放工具测试，可将 `PB_IV` 和 `PB_VL` 分别设为 Icarus Verilog 和 Verilator 的安装前缀，`PB_SAT_BIN` 指向 Yosys 可执行文件。未配置时请检查测试输出中的跳过项。

另七个历史生成 X2P 契约通过 `scripts/tasks.py --package PACKAGE list` 查询。新的跨域实例需要匹配的可信本地任务包、准入与配置索引；当前质量审查另行限制可采样范围：

```bash
python3 -m research.phase_ii.screen PRIVATE_POOL_INDEX.json PRIVATE_PROFILES.json
```

此入口重新核对准入、来源及后续质量审查，不从公开摘要直接授予运行资格。第二份参数指定单目标 AHB 的资格档案，缺失的入口保持暂停。见[任务池使用说明](docs/material-task-consumer.md#怎样使用)。跨域材料生产见[生成入口](docs/cross-domain-production.md#如何复用)，共享构建与逐实例工业准入见[当前批次入口](docs/banked-crossdomain-production.md#怎样复用)。各域的模型试次入口见[路由生产器](task_families/router_v6/README.md)、[寄存器当前运行指南](docs/semantic-consumer-readmission.md)和[组合运行指南](docs/composed-runtime-calibration.md)。

<details>
<summary><strong>复现原始 Task003 的 reset / test / submit / quality / rollout</strong></summary>

使用合法授权的 VCS、AMBA SVT VIP、UVM 及匹配配置，创建工作区并修改其中的 bridge.sv：

```bash
python3 scripts/tasks.py reset axil_to_apb4_queue_003 .local/queue-work
python3 scripts/tasks.py test axil_to_apb4_queue_003 .local/queue-work .local/queue-public
python3 scripts/tasks.py submit axil_to_apb4_queue_003 .local/queue-work .local/queue-submit
python3 scripts/tasks.py quality axil_to_apb4_queue_003 .local/queue-gate
python3 scripts/tasks.py rollout axil_to_apb4_queue_003 -- \
  --admission .local/queue-gate --out .local/queue-pilot \
  --protocol text-json-atomic-v2 --repeats 3 --limit 9 \
  --max-tokens 600000 --max-seconds 5400
```

上述为历史任务路径；正式运行需当前源码及工具链匹配的实际门禁。手动 submit 使用默认可重放输入，正式试次冻结私有与保留输入。新任务使用各自运行入口。所有真实运行需要新输出目录及明确资源预算，不覆盖历史证据。

</details>

商业工具与 VIP、工艺库、私有输入及本地配置不随仓库分发。公开轨迹可离线读取。开放任务可用 Icarus Verilog 重跑，真实求解需提供模型服务或求解器。复现历史 DSH 和工业运行还需对应运行环境、授权工具和冻结材料。

### 继续阅读

| 阅读目的 | 入口 |
| :--- | :--- |
| 了解系统职责 | [架构与验证实例](docs/architecture.md) · [质量门禁](docs/task-quality-gate.md) |
| 选择任务与实际运行 | [Task Catalog](docs/task-catalog.md) · [有限工程交付指南](docs/tasks/README.md) |
| 理解最新生产能力 | [任务空间生产](docs/task-space-production.md) · [生成任务真实校准](docs/generated-task-calibration.md) |
| 研究工具反馈与数据 | [研究文档索引](docs/README.md) · [轨迹交换](docs/task-rollout-exchange.md) · [用途规则](docs/trajectory-data-uses.md) |

长期希望积累的不只是一个芯片题库，而是能够随成熟工业资源与独立验证知识增加而持续扩大、实际准入并产生可研究数据的专业任务生产体系。
