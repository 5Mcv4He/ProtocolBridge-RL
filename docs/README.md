# 人类阅读入口

[两行控制逻辑与历史稿修复](../experiments/phase-viii/README.md) · [配对计数和留一对象分析](../experiments/phase-viii/results.md) · [训练与留出分区](../experiments/phase-viii/protocol.md)

[跨来源迁移与真实 RTL 修复](../experiments/phase-vii/generalization/README.md) · [从测量读数到可检验的训练收益](../experiments/phase-vii/README.md) · [重建能力统计、反例对和训练样本](../experiments/phase-vii/methods.md)

[同一份初稿，两种相反的工程要求](../experiments/phase-v/capture/README.md)给出接收器、队列和调试接口的复验方法。[短断言与完整电路](../experiments/phase-v/host/README.md)说明如何区分交付文件和行为。

[从一次提交查到工程证据](trial-index.md)提供离线检索、原始轨迹和现判对照。

首次使用可先读[一次复位修复怎样引入跨行错误](../experiments/phase-v/monitor/README.md)，再按[工程操作指南](engineering-suite.md)提交文件、接入模型或离线比较。识别任务捷径时可对照[同一初稿下的两份规格](specification-pairs.md)和[只改一位就不能沿用的答案](../experiments/phase-v/contrast/README.md)。[联合基线](../experiments/phase-v/channel-change/README.md)处理声道切换时的误奖。[配对增量](../experiments/phase-v/clock-wave/README.md)提供三轮真实求解、中间版本复验、工业抽查和累计结果。下文入口保留原始研究版本及当时的统计范围。

要检查公开反馈会不会透露答案，可从[漏采、滤波及掉电保持](../experiments/phase-v/sample-history/README.md)入手。文中还用全部最短测试程序说明如何按硬件输出识别重复。另见[从真实误报到配对实验](../experiments/phase-v/sample-history/study.md)、[相同初稿下的三条规则](../experiments/phase-v/stream/study.md)、[能否按读数选择测试](../experiments/phase-v/probe-study/README.md)和[从真实超长程序到故障诊断](../experiments/phase-v/production-test/study.md)。

[生成与选稿对照](../experiments/phase-v/session/README.md)把只读初稿的编辑脚本、拿到备选答案的选稿脚本和历史模型求解分开比较。[工程对照导出](../experiments/phase-v/session/README.md#同一答案能解决多少个不同问题)另行核对输入、答案复用和历史分区。

[同一份读回记录，复测前要不要重新上电](../experiments/phase-v/production-test/README.md)展示如何从设备状态推导下一步测试，并用答案集合排查评测捷径。

[第二拍读完，为什么还占着位置](../experiments/phase-v/response-probes/README.md)从两份真实错误实现推导中途取消测试，解释为什么只测正常结束会漏掉缺陷。

[测完一批芯片，什么时候值得改变下一条指令？](../experiments/phase-v/adaptive/README.md)比较固定程序、按读数停测与改变后续指令。

[统一评测入口](engineering-suite.md)提供任务查询、起点导出、终局评分和标准面板的模型接入方法。[五次启动的基线](../experiments/phase-v/README.md#五次独立启动的实测基线)分别保留原判和修订结果。[短控制逻辑和真实修复对](short-controls.md)提供独立的行为枚举、分词核验与分区消费入口。

这里帮助读者从工程问题进入机制、代码和证据。当前总览以[首页](../README.md)、[任务目录](task-catalog.md)、[可独立读取的数据集](evaluation-dataset.md)与[冻结交换库存](../experiments/cross-model-v1/paired-study/sweeps-0888.json)为准；研究报告中的“当前”属于各自冻结阶段。历史结果不因新功能出现而改写。

[标准评测与字节转换](paired-engineering.md)演示如何重建任务、评分并提取一条真实失败轨迹。

[跨阶段评测第二版](../experiments/phase-v/README.md#跨阶段评测第二版)提供任务查询、评分、模型回调与离线复验。

[跨阶段评测入口](../experiments/phase-iv6/README.md#跨阶段评测入口)包括任务查询、导出、独立提交评分、历史对照和[当前基线](../experiments/phase-iv6/README.md#跨阶段基线)。

[跨阶段结果和独立复算](../experiments/phase-iv6/consolidation.md)解释哪些数据可以比较，如何核对原始奖励和保留来源。

[全量台账与覆盖矩阵](../experiments/phase-iv6/README.md#一次重建全部已发布面板)提供可复算的分组统计和逐项补测状态。

[多周期设计与验证对照](../experiments/phase-iv6/README.md#从系统行为到逐拍检查)包含开放复验和参考模型符号扩展错误的案例。

[补测证据与 UART 工程对照](../experiments/phase-iv6/README.md)可用于核对跨仿真器结果、空奖励和历史配置分母。

想评估证据是否充分，可以[重建任务与实验覆盖矩阵](../experiments/phase-iv5/README.md)，逐项检查历史重复、配对缺失和空奖励。也可直接读取[分批结果](../experiments/phase-iv5/outcomes.json)、[等权口径](../experiments/phase-iv5/balance.json)和[补测方案](../experiments/phase-iv5/choices.json)。

[跨来源研究报告](phase-iv-report.md)汇总 17 批真实求解、不同用途的采样成本及验证器反例。

使用 `python3 -m research.phase_iv.suite summary --current` 查看当前评测范围。从[可重建的工程任务与修复轨迹](phase-iv-consumption.md)开始，可选声道接收、扫描控制、显示监测、闪存页接收、门级检错和突发数据一致性六类问题。[工程实测](../experiments/phase-iv/README.md)给出实际观测与反例。

[开放工程复验](task-catalog.md#开放工程复验)可从实际实验条件生成工作区，用开源仿真器重新核对提交。要检查判据能否区分合法实现与真实错误，可[按工程义务复现反例](task-catalog.md#按工程义务复现反例)。

[跨模型登记、试次与中断审计](../experiments/cross-model-v1/README.md)分别列出任务覆盖计划、已观察行为及独立评分。[从失败制品派生新任务](../experiments/cross-model-v1/README.md#从失败制品派生新任务)展示如何用同一条失败记录设计另一种工程交付。[历史提交复测](../experiments/cross-model-v1/README.md#从控制转向真实历史提交)说明如何从未重现的失败发现遗漏的事务关系。

## 先理解系统，再选择任务

| 想了解什么 | 阅读入口 |
| --- | --- |
| 组合工程任务与编译成本 | [串口与队列组合](uart-spool.md)展示如何用两种仿真器检查满队列交换和溢出策略，并测量固定控制的编译成本。 |
| 项目为什么做、完成到哪里 | [项目首页](../README.md)、[新契约生产与当前准入](task-space-production.md) |
| Task、Environment、Verifier 和 Reward 怎样协作 | [架构总览与 001 Scoreboard 实例](architecture.md) |
| 终稿未测试时还有多少预算，哪些试次有修复证据 | [888 次启动的文件与终局复核](phase-ii-evidence.md)、[96 次预算和版本状态对照](revision-study.md#预算与状态放在一起看) |
| 工程误判怎样改变任务生产和实验选择 | [Phase III 研究结论、成本与复核入口](engineering-evidence.md) |
| 成功稿被反例推翻后怎样重新验收 | [五份路由修复的交付与再验证](../experiments/phase-iii/README.md#补充检查会改变实际交付吗) |
| 怎么知道原判经得起另一套测试 | [独立复验、路由暂停与检查器反例](../experiments/phase-ii/README.md) |
| 如何按工程能力查询任务、从历史错误构造修复起点 | [能力映射与选题回测](capability-study.md) |
| 总线流量能否检出复位和邮箱优先级错误 | [LIN 外设控制](../experiments/phase-iii/README.md#从总线事件到外设状态) |
| 如何独立替换工具分派 | [SDK 离线重放与真实对照](../experiments/phase-iii/README.md#保留工程会话替换工具执行器) |
| 如何把修复中新引入的错误转成验证题 | [寻找最近的回归输入](../experiments/phase-iii/README.md#找出补丁引入的最近回归) |
| 只能删除事件时如何证明最短长度 | [控制器序列的穷举与模型对照](../experiments/phase-iii/README.md#从实际捕获中删除事件) |
| 为何合法且已检出错误的序列仍会失败 | [FIFO 首错反馈与长度约束](../experiments/phase-iii/README.md) |
| 剩余测试额度与文件状态如何影响交付 | [版本与预算受控实验](revision-study.md) |
| 如何在没有商业工具的环境读取数据 | [离线数据卡与独立读取器](evaluation-dataset.md) |
| 选哪个任务、使用哪条执行路径 | [任务目录](task-catalog.md)、[有限工程任务指南](tasks/README.md) |
| 工具能判断什么，尚不能证明什么 | [工具与证据层次](toolchain.md)、[VIP 接入范围](vip-inventory-r2020.12.md) |
| 怎样区分错误、构造最短复现 | [跨对象实验证据](../experiments/activity-v1/README.md)、[实际选择与备选清单](../experiments/activity-v1/selection.json) |
| 同一组缺陷怎样转化为不同交付 | [修 RTL、设计检出与区分激励](../experiments/semantic-calibration-v1/README.md)、[逐条件成本和用途](../experiments/semantic-calibration-v1/results/selection.json) |
| 公开反馈怎样影响验证和交付，如何验收时序约束 | [十组原生交付、八项端口时序验收与增量修复](../experiments/activity-v4/README.md) |
| 怎样把真实引脚活动变成断言和读回检查任务 | [SWD 换向与驱动权](../experiments/activity-v4/README.md#总线已经交还了吗)、[SPMI 扩展读写、UART 偶校验与独立门禁](../experiments/activity-v3/README.md) |
| 哪些工程活动已经运行，如何从既有交付派生新任务 | [实测覆盖](../experiments/activity-v4/results/coverage.json)、[跨对象复用与未测队列](../experiments/activity-v3/README.md#换了对象旧答案能直接用吗)、[按历史清单复验桥接器](../experiments/activity-v4/README.md#提交了哪一份桥)、[从漏检文件派生单编号修复](../experiments/activity-v4/README.md#只改一个身份就能修复测试吗)、[检出与区分的缩减路径](../experiments/activity-v4/README.md#能否每次只删一行)、[总线激励缩减与 FIFO 追加](../experiments/activity-v3/README.md)、[执行成本](../experiments/activity-v3/costs.json) |
| 怎样区分检出与诊断，何时值得合并任务 | [批量对照、UART 主动发送及真实失败案例](../experiments/activity-v2/README.md)、[模型窗口的活动清单](../experiments/activity-v4/results/activities.csv) |
| 哪些任务做过真实求解，如何判断验证与修复 | [同条件复测](../experiments/activity-v4/README.md#哪些条件下观察到了不同结果)、[84 份终稿的公开验证与提交](../experiments/activity-v4/README.md#终稿没有测试额度花在了哪里)、[第二轮结果与下一批任务选择](rollout-calibration-round2.md)、[全量任务地图](../experiments/activity-v4/results/tasks.csv)、[第二轮提交对照](../experiments/rollout-calibration-v2/README.md)、[修复案例](../experiments/rollout-calibration-v2/bridge-local.md)、[首轮求解与数据用途报告](rollout-calibration-report.md)、[逐任务普查和案例](../experiments/rollout-calibration-v1/README.md)、[校准计划](rollout-calibration-research-plan.md) |
| 怎样交付并审计真实求解轨迹 | [当前 v5–v19 入口](task-rollout-exchange.md)、[早期契约演进](rollout-data-contract.md) |

[I²C 历史研究](i2c-sink-evaluation.md)连接串行时序、事务边界、被拒绝的生成版本、实际修复和成本；[此前 Checker 与状态寄存器研究](task-production-stage-v2.md)保留各自冻结范围。

[寄存器检查器研究](register-checker-evaluation.md)进一步展示同一设备语义如何成为另一种交付形式：候选检查器接受独立误报／漏报评价，并完成真实模型求解。

## 从工程契约到可靠任务

[单目标 AHB 重新准入](../experiments/semantic-calibration-v1/ahb.md)展示了怎样修复接口误拒、核对真实正反例和限制旧证据的复用范围。

| 工程问题 | 方法与证据 |
| --- | --- |
| 怎样判定一个任务可以进入模型评测 | [任务质量门禁](task-quality-gate.md) |
| 怎样从此前不存在的合法契约生产可运行任务 | [两轮生产、分层准入与成本](task-space-production.md)、[生成包实际求解](generated-task-calibration.md) |
| 成本与真实求解怎样影响下一批选择 | [第二轮跨域生产](evidence-guided-production.md)：实际准入、选择规则与反事实分数检查 |
| 剩余候选怎样批量成为可运行任务 | [21 份跨域工业准入、成本与恢复审计](banked-crossdomain-production.md)；明确共享构建和逐例结果的边界 |
| 共享编译如何进入真实准入与求解 | [完整对照、逐实例收据与消费资格](register-banked-admission.md)；不复用任意提交的评分 |
| 不同工程域怎样共用生产流程 | [跨域批量生产与实例准入](cross-domain-production.md)：材料、功能证据、任务池与修复起点分别统计 |
| 求解数据怎样触发质量修正 | [三条真实试次与同步复位误拒绝](material-calibration-quality.md)、[v2 完整功能对照](register-verifier-v2.md)、[重新准入与消费边界](register-readmission-v2.md) |
| 新任务怎样进入共用求解入口 | [共用消费接口、两域实际验收及复现](material-task-consumer.md) |
| 新资源角色如何进入任务池 | [APB 寄存器运行闭环](register-family-runtime.md)、[组合运行与失败分析](composed-runtime-calibration.md) |
| 新协议关系怎样增加转换义务 | [AHB→APB 候选生产与独立检查](ahb-conversion-production.md)、[任意候选评分与审计](ahb-independent-grading.md)、[AHB 主动角色资格](../verification_components/ahb_master_v1/README.md)、[多目标转换与响应身份](ahb-router-controls.md)、[双、三目标独立评分](ahb-router-grading.md)与[当前运行资格](material-task-consumer.md) |
| 如何降低工业构建成本且保留检查 | [修正版寄存器等工作量对照](register-build-cost-v2.md)、[历史 v1 对照](shared-register-build.md)、[AHB 逐场景复核](ahb-build-cost.md)、[跨实例构建与 40 对场景](ahb-cross-instance-build.md)、[四实例共享构建准入及消费](ahb-banked-production.md) |
| 地址窗口变化会引入哪些验证义务 | [路由族生产](task-family-production.md)、[漏检与校准](router-family-evaluation.md)、[生成器入口](../task_families/router_v1/README.md) |
| 容量变化怎样影响回绕与退休账目 | [队列族生产](queue-family-production.md)、[实际验收与模型研究](queue-family-evaluation.md)、[生成器入口](../task_families/queue_v1/README.md) |
| 路由与排队组合会新增什么风险 | [组合契约与独立检查](composed-task-production.md)、[组合阶段研究](composed-environment-evaluation.md)、[新组合实例运行闭环](composed-runtime-calibration.md) |
| UART、测试激励和参考修复如何分别评分 | [三类任务与同源码漏检复验](verification-resources-tasks.md)、[首轮准入及试次索引](../experiments/verification-resources-v1/README.md) |
| 检查器自己怎样接受评价，状态更新怎样独立核验 | [新生产方法与真实修复](task-production-stage-v2.md)、[当前阶段证据](../experiments/task-production-v2/README.md) |

## Agent 怎样利用工具和反馈

[同一组寄存器错误的不同交付](../experiments/semantic-calibration-v1/README.md)解释为什么正确交付数量与多轮修复数量相差很大。

[原生工具交付研究](native-tool-delivery-evaluation.md)区分提案、执行与实际送达；[数据用途规则](trajectory-data-uses.md)说明历史成功、修复与失败材料怎样进入不同的待审查集合。


| 研究问题 | 接口与实际结果 |
| --- | --- |
| 已确认缺陷怎样成为可执行修复起点 | [历史 AHB 错误生产](historical-repair-production.md)与[受控寄存器变异](repair-material-consumption.md)：区分来源、修复身份和实际运行资格；[两条真实修复与候选选择](history-repair-calibration.md)进一步核对求解行为 |
| 怎样修正等价端口写法的误拒绝 | [源码正反对照](register-source-gate-v3.md)与[原生消费重新准入](semantic-consumer-readmission.md)：分层复核、SDK 实测、审计挑战及一条真实求解 |
| 真实采样怎样挑战提交规则与验证决策 | [四条求解、v15 与等价端口声明误拒绝](banked-task-calibration.md)：保留全部已启动试次，按质量规则停止 |
| 新生成任务能否留下可核查的修复轨迹 | [跨域真实求解与审计](cross-domain-calibration.md)：首次通过、有效修复与持续失败分别解释 |
| 可以看到什么、获得什么测试反馈 | [Observation / Feedback Policy](observation-policy.md)、[原 Policy 实验](policy-evaluation-report.md) |
| 编译与需求级诊断是否帮助修复 | [受控工程工具](engineering-tools.md)、[配对修复研究](engineering-tools-evaluation.md) |
| 怎样观察握手并构造局部实验 | [运行时实验](runtime-experiments.md)、[事件导航 v2](runtime-events-v2.md)、[原版实测](runtime-tools-evaluation.md) |
| 综合、自身网表等价与时序功耗分别说明什么 | [工具接口](synthesis-tools.md)、[验收与模型试次](synthesis-tools-evaluation.md) |
| 如何避免将旧候选的结果当作新版本证据 | [九动作综合环境](engineering-lab.md)、[候选回退研究](composed-environment-evaluation.md) |
| 更多测试额度是否改变最终候选选择 | [预算对照与候选演变](verification-budget-study.md)、[冻结运行入口](../task_families/verification_budget_v1/README.md) |

## 按阶段核查历史结果

这些页面保留当时的任务、工具、样本和结论范围，不是当前项目能力的总清单。001 的标准基线仍为 revision 3，旧 128 笔交付已废弃。

| 范围 | 核查入口 |
| --- | --- |
| 001 revision 3 | [任务](../tasks/axil_to_apb4_001/README.md)、[验证计划](verification-plan.md)、[评估报告](../mvp-evaluation-report.md)、[历史运行手册](mvp-running.md)、[原 Agent 工作流](agent-workflow.md) |
| 001 批量 A/C/E 与修复 | [批量研究](batch-evaluation-report.md)、[执行契约](batch-study.md)、[证据索引](../experiments/batch-study-001/README.md) |
| 002 路由 | [任务](../tasks/axil_to_apb4_router_002/README.md)、[研究报告](task002-evaluation-report.md) |
| 003 队列 | [任务](../tasks/axil_to_apb4_queue_003/README.md)、[独立生成](task003-evaluation-report.md)、[同起点修复](task003-repair-report.md) |
| 004 执行／响应解耦 | [任务](../tasks/axil_to_apb4_decoupled_004/README.md)、[研究报告](task004-evaluation-report.md) |
| 早期方法与资源 | [001–003 阶段总结](multi-task-research-report.md)、[研究设计](research-design.md)、[历史资源审计边界](vip-audit-2026-11-24.md) |

[SWD有限读响应研究](swd-read-evaluation.md)展示新协议资源怎样推进到独立评分，并保留一条有效编辑后持续失败的轨迹。

## 文档维护

创建或更新面向人类的页面时，遵循[文档设计规范](documentation-guidelines.md)；图源及视觉参考见[图形目录](diagrams/README.md)。

## 新任务或版本更新时

每个任务必须提供固定的人类入口，说明 Spec、验证计划与运行步骤。新包应在冻结前包含 README；已有冻结包若未包含，使用本目录 `tasks/` 下的指南并从任务目录链接，避免添加文件改变材料包身份；后续实测报告和证据由[统一任务目录](task-catalog.md)持续链接，历史冻结任务包不回改。不能只增加 RTL、YAML 或日志。描述该任务的对象、协议边界、典型事务图、检查与奖励、Agent 权限、可复用步骤，以及已验证／未验证／未实现的区别。

系统公共机制放本目录，任务特有内容放任务目录或上述外置指南，并相互链接。修改共同机制时同步架构／工作流／运行文档；改变 Spec 或评分规则时更新版本和报告，保留历史结果对应的冻结版本。图表用于解释真实结构，不能把计划画成已实现。

[第四阶段综合报告](task-production-stage-v4.md)解释原生交付、专业判据与数据用途之间的关系；[结构优化研究](bitfold-optimization-evaluation.md)提供功能回归的具体例子。

[寄存器任务运行闭环](register-family-runtime.md)展示新 VIP 角色、设备语义判据与既有原生交互机制如何分别取得资格，并通过一条真实求解核查实际候选、反馈和成本。
