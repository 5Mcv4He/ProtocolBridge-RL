# 当前架构：任务生产、Agent 求解与数据策略

[资产再利用研究](eda-reuse.md)说明如何从已归档的交付版本继续分析、提出新工程要求并独立验收，保留原题奖励。

[接收和入队实验](../experiments/phase-v/capture/README.md)复用工程文件接口、公开反馈与固定时钟采样。独立检查器另行构造事件和预期结果。工业编译拒绝、通过编译后的仿真结果和原终评分别记录。[局部断言](../experiments/phase-v/host/README.md)另用有限真值表和时序仿真交叉检查。

[交互索引](trial-index.md)把多轮研究台账与原始会话文件关联。消费端只读冻结索引，重建端验证上游摘要、提交版本和模型回执。

[工程生产与复查](../experiments/phase-v/results/README.md)使用两种身份。运行配置冻结规格、初稿、判据和交互额度，求解试次另存版本历史。研究者还可以把多个问题按工程来源、故障行为和目标行为关联。[反事实生成器](specification-pairs.md)从同一份实际失败稿出发，为两种规则生成不同的问题身份。求解者只见单题公开文件，可信评测端校验父稿、规则差异和两侧合法对照。[诊断轨迹](../experiments/phase-v/paired/README.md)单独标记，保留父任务、输入和交付摘要，不参与训练候选筛选。[波形对比](../experiments/phase-v/contrast/README.md)把已验证的两套设计与对应检查器装在同一个仿真平台上，检查模型交付的激励能否区分不同规则。[复位窗口检查](../experiments/phase-v/monitor/README.md)另行记录局部行为、换规则复验和真实交付的终评。[桥接器时序诊断](../experiments/phase-v/clocked/README.md)用独立周期表区分提前启动和延迟响应。[引脚扰动和交付窗口](../experiments/phase-v/pin-faults/README.md)进一步区分观察到的输出有误、真实请求变化和同拍状态冲突。[声道切换复核](../experiments/phase-v/channel-change/README.md)进一步把有界状态搜索给出的反例交给两份合法电路和独立的逐拍模型检查。复验发现的真实错误可以反过来定义激励任务。受影响的原始奖励、修订判决和正例资格分别保存。诊断结果与私有验收信息均不回流给求解者。

[诊断会话](engineering-suite.md#诊断会话)在原有任务和评分器外复用四动作控制器。操作者固定题目，求解器只接收可见请求。会话结束后按记录重建每次公开反馈，分别检查首版、终稿和保留结果。[工程对照导出](../experiments/phase-v/session/README.md#同一答案能解决多少个不同问题)在评分后核对整组样本的摘要，未登记的变体或分区不能写入正式对照文件。

[生产测试](../experiments/phase-v/production-test/study.md)在可达状态上跟踪尚未区分的故障对。独立检查器读取最终程序、逐拍输出和完整故障分组。只消除一个反例或只缩短程序都不能直接得分。

[采样历史对照](../experiments/phase-v/sample-history/README.md)从同一状态机生成设备、逐拍检查器和最短测试程序。公开测试可以只检查两套规格都要求的信号。每种检查保留独立配置身份，终评、保留验证和初稿按父配置核对。[读表实验](../experiments/phase-v/sample-history/study.md)从真实错误交付锁定输入程序，用四个设备的可见引脚输出构建可选波形。差异位置和逐项回归诊断只在离线复核时计算。

[测试程序和复测](../experiments/phase-v/production-test/README.md)共享状态搜索与硬件观测。搜索器给出最短成本及全部等价答案，提交时在硬件模型上重新执行。按答案交集检查不同规格能否共用交付。

[自适应测试](../experiments/phase-v/adaptive/README.md)在同一设备模型上生成分支策略。生成器保留每种故障的路径长度，评分器独立计算整批最低成本，逐对检查测试机是否在拿到不同读数之前就选择了不同指令。[固定程序](../experiments/phase-v/probe-study/stopping/README.md)把指令选择交给已有控制器，单独判断设备何时可以停机。

[响应与取消测试](../experiments/phase-v/response-probes/README.md)从接口规则或已归档的真实错误生成设备组合。生成器计算哪些指令序列合法，独立的引脚模型判断哪些设备可以区分，仿真器再逐拍核验电路输出。求解者只能提交指令数组。评测端保留故障组合、父稿关联和最短答案集合，分别复查初次编辑与终稿。

[流控制任务](../experiments/phase-v/stream/README.md)从同一行为契约派生设备、记分板和诊断测试。诊断侧独立压缩控制状态，再用真实 RTL 检查提交的每一拍。[交叉复验](../experiments/phase-v/stream/study.md)还会固定提交文件，切换调度规则，分开记录指定规格和其他规格的结果。[测试设计](../experiments/phase-v/probe-study/README.md)则先重建可见读数，再检查相同历史下是否采取相同的下一步。

[统一评测入口](engineering-suite.md)提供任务查询、起点导出、终局评分和标准面板的模型接入方法。[五次启动的基线](../experiments/phase-v/README.md#五次独立启动的实测基线)分别保留原判和修订结果。[短控制逻辑和真实修复对](short-controls.md)提供独立的行为枚举、分词核验与分区消费入口。

[短控制生产路径](short-controls.md#把同一个验证流程迁移到新规则)把逐输入规则与受限表达式编译分开。编码器和温度保护器共用求值器、仿真适配器和数据分区检查。开发样本只保存本身有权看到的输入。

[项目首页](../README.md) · [当前任务目录](task-catalog.md) · [跨域生产与准入](banked-crossdomain-production.md) · [路由生产研究](task-space-production.md)

[配对评测](paired-engineering.md)在同一规格和判据上分别绑定求解起点、工具预算和试次。控制器的独立参考检查与测试生成共享工程契约，分别验收设计和检错能力。门级故障测试用独立的网表求值和有限集合搜索复核模型提交，过程分析不回写终局分数。时序任务由端点计算独立判断，工业路径复核约束实际产生的裕量变化。

[第二版面板](../experiments/phase-v/README.md#跨阶段评测第二版)把旧配置和新工程集合绑定到同一模型回调。批量准备时只复用已验证的任务定义，逐份核对初始制品和评分器摘要。每次提交均在新目录执行评分。公开动作与可信评分分别审计。

[联合台账](../experiments/phase-v/README.md#联合台账和单条轨迹)把开发和正式评测的轨迹按批次摘要绑定到配置。新增父稿、编辑版本或共享组件可能使原本分开的组相连，复审时需同时重算历史数据的排除范围。

[统一复算](../experiments/phase-iv6/README.md#一次重建全部已发布面板)将历史轨迹和后续独立回执按试次身份连接。运行配置用于统计重复，工程父子关系用于隔离。工业工具记录按提交版本匹配，公开编译、终局调用和独立抽查分别登记。

[跨阶段汇总](../experiments/phase-iv6/consolidation.md)按试次身份去重。配置视图允许一个既有试次同时满足多个覆盖需求。独立复核另行记录测试台、输入和输出摘要，不改原始判分。

[跨阶段评测适配器](../experiments/phase-iv6/README.md#跨阶段评测入口)通过原始任务编号、真实启动记录和配置指纹绑定工程入口。求解端只接收规格、可编辑文件和公开工具响应，评分及留出复核由可信进程执行。[基线复核](../experiments/phase-iv6/README.md#跨阶段基线)先从请求回执还原交互，再将每次提交写入新工作区，重新调用相应终局评分器。两步分别检验记录一致性和评分可重现性。

[同步数字模型](../experiments/phase-iv6/README.md#从系统行为到逐拍检查)将同一驱动序列复用于实现与检查器。后者观察额外的输出端口，在每拍检测差异。两种交付分别绑定材料与检查结果。

[UART 帧任务](../experiments/phase-iv6/README.md#从同一串行帧派生发送器和引脚检查器)展示同一契约如何支持发送和独立观察。两者共用帧时间表，各自绑定端口、起点和终局检查。

[联合台账](../experiments/phase-iv5/README.md)按启动绑定规格、初稿、验证器和结果。任务结构从契约重建，同一电路换反馈不会增加电路数量。新增父子关系可能合并旧来源组，消费者应按最新的完整组隔离数据。规划器只提出建议，实际执行另行冻结任务顺序和费用预留。响应截断时，已执行的操作和已产生的费用保留，残缺调用不执行。

[跨来源任务入口](phase-iv-consumption.md)按规格、初稿、判据、交付物和实验条件匹配生成器与控制器。例如一次公开测试可以返回当前沿附近的输入和输出，也可以由模型另行读取。测量绑定被测文件，编辑后过期。终局独立运行。[显示监测的补充验证](../experiments/phase-iv/README.md#行切换时应当比较哪一个像素)改变了判据身份和示范筛选，旧分数单独保留。[闪存修复](../experiments/phase-iv/README.md#把一次中断变成可评分起点)还可以关联一次没有提交的测试。派生条件绑定该次检查的文件和诊断证据。离线消费者根据原始调用、实际操作与文件版本核查哪些反馈送达，保留未提交及中断前缀。

[正式交付](phase-iv-report.md#独立验收)把可重建任务、真实求解和离线消费分开验收。控制验证过的任务可能还没有模型轨迹。历史研究中的已知误判仍保留原分，在导出的示范视图中排除。

在[开放工程复验](task-catalog.md#开放工程复验)中，操作员按冻结条件重建规格和初稿。求解侧只接触导出的两份文件。操作员将提交副本交给原任务判据，在临时目录中重新仿真并复核回执。[批量生成](../experiments/phase-iii/README.md#第二份任务到底省在哪里)在同一进程复用已审计的父起点，每次仍核对生成文件，逐份重新评分。这个入口与工业任务池及离线数据读取器分开。受限连续赋值在公开、终局、保留三个角色上统一检查[运算符边界](../experiments/phase-iii/README.md#文本能否按原意进入仿真)。[本地使能与外设组合](../task_families/sampled_service/contract.py)只在新帧准入时使用采样结果，保留原有状态转移。

[补丁审查](../task_families/patch_review/contract.py)在修改前后都实测过的版本中寻找一组已修好行为和一组新破坏行为，再用近邻搜索定义最小输入改动。两份电路与派生任务保持同源。

[捕获序列的删减任务](../task_families/trace_shrink/contract.py)将诊断任务的真实过长文件绑定为不可编辑的事件表。求解者只交付位置。验收端按位置生成连续输入，重算三台控制器的响应并与该表可达的最短长度核对。

[路由修复入口](../research/phase_iii/repair_pool.py)只接受重新验收的五组规格与起点。操作员要核对父包和修订判据的角色摘要。在公开测试和独立终局，只有原套件通过后才运行两向引脚检查。任一方向的功能反例都能推翻这一次通过，缺证不能当作检错。原版资格继续暂停。

[执行器对照](../experiments/phase-iii/README.md#保留工程会话替换工具执行器)保留模型和环境会话。工具分派可以走已注册的 SDK 工具，工程文件与终局仍由宿主管理。

当前系统包括工程任务生产、受控 Agent 求解与数据策略三个相互连接的部分。主实验冻结的 93 个基础身份包括 35 个历史任务、53 份来源匹配的生成 RTL 实例和一个 [UART 主动驱动的接收覆盖任务](../tasks/uart_rx_sequence_v1/spec.md)，另有两个串行接收边界对象、一个 SPMI 读回对象和一个双通道时序约束对象。43 个诊断条件按父对象关联。[双服务函数调用](../experiments/cross-model-v1/README.md)走独立服务适配层，复用受控文件、动作、提交和专业评分路径。[配对队列](../research/cross_model_v1/campaign.py)按模型、条件和重复序号绑定试次。两侧均已通过 SWD 真实工具交互检查。[派生试验](../experiments/cross-model-v1/README.md#从失败制品派生新任务)另行冻结起点和预算。父任务、错误制品和派生试次沿用同一来源分组，主队列恢复前合并核对两条路径的消耗。[服务限流复核](../research/cross_model_rate.py)在首次未返回请求处终止重放，分开保存报告用量和未决请求预留。[编译错误复核](../research/cross_model_compile_review.py)只在编译失败且没有仿真运行时采用编译器证据，成功编译后的运行版本核验保持原样。[顺序执行入口](../research/cross_model_dispatch.py)按冻结顺序交替安排每对的首个服务，在第一侧开始前同时检查双方剩余额度。[中断复核](../research/cross_model_interrupt.py)将请求、未送达反馈与原始工具证据绑定。[续跑入口](../research/cross_model_resume.py)冻结主队列和各分支的累计请求回执，按服务共同计量，跳过已复核中断，遇到未知状态即停。

[接收器研究入口](../experiments/phase-iii/README.md#从采样时刻到接收器状态)复用单文件会话和独立终局。工具先测量线路，求解时用已冻结的过阈时间驱动数字仿真；独立解析判据交叉核对每份提交。从失败电路派生的诊断任务还会检查目标方向是否存在可行输入，按位串或高电平引脚集合检查误报与漏报。单输出逻辑修复还可复用[受限赋值解析器](../task_families/decision_logic/session.py)，将命名表达式与同一张真值表逐项核对。[LIN 外设控制](../experiments/phase-iii/README.md#从总线事件到外设状态)把实测发布方、校验结果与本地控制组合，另用穷举判据复核控制决策。[连续事件诊断](../experiments/phase-iii/README.md#连续事件能区分三个控制器吗)将单拍决策接回各自的状态寄存器，比较完整波形和独立的最短序列搜索。这些研究入口与下图的工业生产池分别统计。

单侧服务中断时，[暂停与恢复](../research/cross_model_rejoin.py)保留该侧未执行的位置，另一侧按原顺序推进。重新合并时逐侧检查顺序。[中断核验](../research/cross_model_handoff.py)只处理能从完整回执重放的单个公开仿真超时或限流，保留空奖励，重新确认下一未启动位置。若出现连续中断、记录漂移或未知错误，则暂停复核。首次请求被拒且尚无模型回答的记录单列。[另行启动的试次](../research/cross_model_checker_retry.py)在独立目录运行，核对首个请求、起点和预算，使用新评分回执。[入口核对](../experiments/cross-model-v1/binding-review.json)与实际模型启动分开统计。

生成 RTL 实例中，二十二份寄存器经新版消费资格恢复，四份 AHB 共享构建实例与两份多目标桥已完成准入，[复位观测复核](../experiments/rollout-calibration-v1/README.md#复位时为什么会漏记响应)曾暂停两份组合桥，[独立复验](../experiments/rollout-calibration-v2/reset-observation.md)后组合桥恢复，[单目标 AHB 接口误拒复核](../experiments/rollout-calibration-v2/bridge-local.md)后一度只开放三十一份。[有序端口比较与独立对照](../experiments/semantic-calibration-v1/ahb.md)后，具备两种新证据的任务池曾开放全部五十三份。当前[路由复审](../experiments/phase-ii/README.md)将其中五份隔离，完整索引下剩四十八份；生产候选、实际准入与模型采样分别统计。[首轮求解研究](rollout-calibration-report.md)把启动记录、实际工具反馈、提交版本与独立判定逐层核对。[第二轮](rollout-calibration-round2.md)从已审计的公开失败中提取起点，绑定初始文件和原任务的完整功能判据，再用独立会话复验。尚未接入在线参数训练。

![工业资源与契约经过有限生成、分层准入和任务池，再进入实际求解与独立评分；数据策略反向指导生产。](diagrams/task-production-architecture.svg)

[原尺寸图](diagrams/task-production-architecture.svg)。

[失败派生](capability-study.md)从通过来源审计的提交回到生产端。新条件同时绑定旧规格、错误源码、修复交付要求和父任务。原有功能门禁仍需匹配，公开和终局的正反对照重新执行。

[版本观察实验](revision-study.md)在原有单文件会话上记录公开测试历史和文件摘要。模型可见反馈与独立终局、保留执行分开，原跨模型入口保持冻结。

[离线交付层](evaluation-dataset.md)从冻结的公开材料派生五个视图。读取器不依赖生产系统，不获得评分器权限。

| 系统环节 | 当前实现与入口 |
| --- | --- |
| 工程契约与任务生产 | [新路由生产](../task_families/router_v6/README.md)、[APB 寄存器](../task_families/apb_register_v2/README.md)、[路由／队列组合](../task_families/composed_v2/README.md) |
| 新协议关系 | [AHB→APB 生成与工业对照](ahb-conversion-production.md)、[共用消费与真实求解](material-task-consumer.md)；角色资格、实例准入及求解分别验收 |
| 多目标互联 | [多目标 AHB 桥](ahb-router-controls.md)将单目标转换核心与译码器组合，分别实例化 APB 从端和 Monitor，独立核对跨目标切换、响应及复位。两种拓扑各自完成[提交与独立评分验收](ahb-router-grading.md)，共用[多目标运行资格](material-task-consumer.md) |
| 跨域批次 | [材料与准入控制器](cross-domain-production.md)：冻结新契约，按既有领域判据验收；[新控制器](banked-crossdomain-production.md)保留原跨域分组和恢复路径；[新增 AHB 共享构建与实例收据](ahb-banked-production.md)单独版本化，逐例重算功能判据 |
| 分层准入 | [质量门禁](task-quality-gate.md)；匹配公共运行机制证据与具体实例工业对照；[可信控制集合共享构建](register-banked-admission.md)另具方法与消费资格；[AHB 跨实例方法](ahb-cross-instance-build.md)已有等工作量对照，并完成[四实例准入及消费资格](ahb-banked-production.md) |
| 生产分布与证据交付 | [跨域选择与成本回看](evidence-guided-production.md)：契约差异、实际成本与公开行为；完整批次重放后整理公共证据 |
| 当前生成域任务池 | [研究筛选入口](../research/phase_ii/screen.py)先调用 [task_pool_v13](../environment/task_pool_v13.py)，读取明确的准入、配置索引及新入口证据；不自动授权历史任务 |
| Agent 求解 | [原生四动作](native-tool-delivery-evaluation.md)与独立域运行器；[九动作环境](engineering-lab.md)仅在特定 X2P 配置验收 |
| 评估交付 | [公开任务与轨迹视图](evaluation-dataset.md)按来源关联，独立于内部运行目录。[预算干预](revision-study.md)和[补充验证](../experiments/phase-ii/README.md)保留各自的证据与版本，不覆盖原奖 |
| 轨迹与研究 | [数据交换 v1–v19](task-rollout-exchange.md)、[用途规则](trajectory-data-uses.md)、[当前库存](../experiments/cross-model-v1/paired-study/sweeps-0888.json) |

Task 定义 Spec、起始材料和交付要求；Verifier 执行独立功能或结构判据；Environment 控制权限、预算、候选身份及反馈；Quality Gate 检查这些材料与机制是否具备来源匹配的准入证据。公共控制机制可以复用，但新工程域仍须实际验收自己的设备语义、输入与评分适配。

[整字写入诊断](../experiments/cross-model-v1/README.md#相同终局错误能否用相同方法修复)复用候选绑定与四动作会话。可信侧对同一组输入运行独立位级判据和实际 RTL 仿真。[RFFE 检查器](../experiments/cross-model-v1/README.md#rffe-读回失败能说明寄存器写错吗)沿用同一会话，以实际引脚记录和穷举输入检查四态表达式。两条本地路径单独验收，不继承父桥的工业资格。

## 选择对应的执行路径

[共用初稿的配对诊断](../experiments/phase-v/clock-wave/README.md)在正式面板外运行。问题身份绑定规格和起始文件，配置再绑定工具、预算与评分版本。每个会话单独封存。离线复验将每次编辑送回原判据，将首稿和终稿另送对侧判据。两份规格要求相反的观察结果，交叉评分可以区分选错规则与同时违反共有要求。复验结果和反例不回传给求解中的模型。

[串口与队列](uart-spool.md)展示一个独立的组合入口。它复用发送器，增加队列和线上帧的生命周期判据。固定控制可在一次作业内编译后分别运行，求解文件及评分角色不共享结果。

| 任务范围 | Agent 交付什么 | 执行与验收入口 |
| --- | --- | --- |
| 四个原始 X2P 任务 | 协议桥 RTL | `scripts/tasks.py`；各任务专用 VIP/UVM |
| 七个历史生成 X2P 契约 | 路由、队列或组合桥 RTL | `scripts/tasks.py --package PACKAGE`；各自冻结包与工业准入 |
| 24 个历史有限工程任务身份 | RTL、事务 JSON、Checker | `python3 -m environment.artifact_task.cli_v4 list`；参见[有限交付指南](tasks/README.md) |
| 五十三份来源匹配，四十八份通过后续筛选 | 路由桥、APB 寄存器、组合桥、单目标与多目标 AHB 转换 RTL | `python3 -m research.phase_ii.screen PRIVATE_POOL_INDEX PRIVATE_PROFILES`；各域匹配的生成包、工业对照及运行资格 |
| SPMI 的扩展读写 | 补全字节定位与告警表达式 | [读回契约](../tasks/spmi_scoreboard_completion_v1/spec.md)与[独立账本](../verification_resources/spmi_capture_v1/readback.py) |
| 双通道板级时序 | 有限整数约束表或[带符号增量](../task_families/io_patch_v1/task.py) | [DC 和 PrimeTime](../task_families/io_timing_v1/bank.py)比较相同网表上的八个路径变化。绝对余量不参与评分 |
| 十一座历史桥的受限修复 | 选通、读目标、容量或队头表达式 | `python3 -m scripts.activity_pool_v5 --domain x2p`，[单笔桥](../task_families/legacy_repair_v1/combined.py)、[三座原始桥](../task_families/bridge_sites_v1/task.py)与[生成桥](../task_families/capsule_repair_v1/task.py)分别绑定评分范围 |
| UART、SPMI 接收边界与 [SWD 换向](../tasks/swd_turnaround_repair_v1/spec.md) | 有限断言体 | [实测引脚与误报、漏报验收](../experiments/activity-v3/README.md) |
| 43 个诊断条件，绑定 21 个已有对象 | 事务或事件序列 | [候选生成](../scripts/diagnostic_candidates_v1.py)、[共享控制构建](../task_families/diagnostics_v2/batch.py) |
| 十一个序列派生起点 | 按契约自由修改、只删行、只追加或修复单个身份 | [原件、最短边界与实际输入检查](../experiments/activity-v3/README.md)、[检出和区分的不同最短序列](../experiments/activity-v4/README.md#能否每次只删一行)，[独立交付验收](../scripts/sequence_acceptance_v1.py) |
| UART 主动发送与接收覆盖 | 字节序列 | [独立位采样、接收事件与脉冲断言](../verification_resources/uart_active_v1/tb.sv) |

同一份装置也能用来评价不同的交付。以 [APB 寄存器](../experiments/semantic-calibration-v1/README.md)为例，修复 RTL 时，模型提交的电路接受 VIP 和独立功能模型的检查。改为设计测试时，固定两个合法和四个错误实现，只允许模型指定写数据与选通。可信驱动器重放输入，评分器核对读值，再判断哪些错误可以被检出或区分。两种交付共用缺陷来源，判定对象发生了变化。

[诊断任务](../experiments/activity-v1/README.md)进一步把读回、总线地址与字节选通、检查器错误位作为三种观察序列。每个领域保留自己的激励语言、引脚驱动与事件模型。共用部分只比较已经完整核对的序列，判断候选能否检出、区分或最短复现故障。

[验证活动入口](../scripts/activity_pool_v5.py)独立于原 RTL 任务池。[一次查询多个筛选条件](../scripts/activity_selection_v5.py)只共享本次枚举结果。[启动前检查](../scripts/activity_preflight_v5.py)对新增入口重验起点和运行材料，拒绝错误文件及错误配置。它按来源凭据选择适配器，提交后用原生记录和独立仿真或时序测量证据重放。共享编译仅用于固定门禁，每次模型评分仍有独立作业。两个目标若对所有合法输入判定相同，采样时可合并，原任务身份和记录保持独立。见[实际对照](../experiments/activity-v2/README.md)。

同一份原始提交可另作受限修复起点。[访问结束修复](../research/bridge_patch.py)先核对历史文件、规格与失败见证，再限制可编译改动。公开测试核对引脚，终局及保留对通过引脚检查的文件分别重建 VIP 套件。[材料重建与审计](../research/bridge_patch_review.py)可独立执行。[两次真实求解](../experiments/cross-model-v1/README.md#响应被阻塞时什么代码可以交给模型修复)各自绑定新的引脚观测。此路径只适用于已经穷举的局部改动。

[修复视图](repair-material-consumption.md)作为起点适配层，在已准入寄存器契约上选择具有实际错误见证的 RTL。它不改变验证后端或任务池功能契约；新运行资格另行核对 Spec／源码送达、编辑反馈身份及提交停止。机制验收记录与真实模型轨迹分开维护。[历史 AHB 修复视图](historical-repair-production.md)复用相同分工，从已审查公开失败生成原字节起点；其独立运行资格不继承寄存器 profile，也不改变 AHB 功能评分。[真实修复批处理与 v17](history-repair-calibration.md)已完成两条模型记录，导出同时绑定基础契约和修复起点；实际结果不继承旧奖励。

寄存器 v2 的[历史重新准入](register-readmission-v2.md)保留；[等价端口声明挑战](banked-task-calibration.md)确认入口过度限制，旧 v2 因此暂停新消费。质量登记是历史来源匹配之外的独立闸门。[语义入口与新原生消费资格](semantic-consumer-readmission.md)保留原始提交字节与 v2 功能判据，经过实际 SDK、逐份来源复核及一条真实模型校准，恢复二十二份实现任务。旧修复视图尚未取得这项新资格，不能自动恢复。旧执行入口与各自历史证据保持不变。当前任务池、公共运行机制与生成域统一导出有实际证据；评分适配器与输入派生仍保留领域专用实现，不是任意契约的万能运行器。新原生试次仍只开放四动作，特定历史 X2P 配置的九动作不会自动继承。

可信控制器负责动作白名单、预算、候选内容哈希、反馈投影与提交冻结。公开反馈供模型继续求解；终局评分和独立保留评估在求解结束后执行。原生接口还区分模型提案、实际执行、反馈送达与后续模型请求。文件／临时目录、进程和 IPC 隔离已有实测，网络和执行身份仍共享。

例如，UART 的“没有协议错误”不能证明 busy 期间不会重复装载；需要周期模型核对输入锁存。Formality 比较独立可信参考与比较候选自身综合网表也承担不同职责。详见[多种验收依据](verification-resources-tasks.md)和[固定流程结构优化](bitfold-optimization-evaluation.md)。

## 001 revision 3：具体实现与历史验收范围

下文保留单笔桥的详细配对、复位账目及复现方式，仅适用于 001。实际通过状态见[revision 3 评估报告](../mvp-evaluation-report.md)；队列、组合及有限交付不能沿用这里的单活动请求假设。

[文档入口](README.md) · [Agent 与奖励](agent-workflow.md) · [验证计划](verification-plan.md) · [复用命令](mvp-running.md)

### 系统分工

```mermaid
flowchart TB
    Task["Task：Spec + 初始 RTL"] --> Controller
    subgraph UTM["Linux 执行后端"]
      subgraph Solver["低权限求解进程：独立文件系统与 PID 视图"]
        DSH["DeepSeek Harness + API 客户端"]
        Work["spec.md / bridge.sv"]
        DSH --- Work
      end
      Controller["可信 Python 控制器：reset / read / edit / test / submit"]
      DSH <-->|"允许的动作 / 公开反馈"| Controller
      Controller --> Grade["campaign.py：编译、逐 case 仿真、检查完整性、封装 Reward"]
      Private["冻结的私有奖励集 / 保留评估集"] --> Grade
      Grade --> VCS["VCS + 主动 AXI/APB VIP + UVM Scoreboard + SVA"]
      VCS --> Evidence["日志、统计、覆盖 bin、result.json"]
    end
    DSH <-->|"模型请求"| API["DeepSeek API"]
```

启动端负责发起运行与收回证据。DSH、SDK 与 API 客户端在 Linux 求解环境内执行；VCS 与可信评分器在该进程的隔离文件系统之外运行。revision 3 的具体部署和工具版本见[历史工作流](agent-workflow.md)，机器身份不是 Task 契约。

| 概念 | 负责什么 | 实现入口 |
|---|---|---|
| Task | 支持行为、限制、接口、提交规则 | [Spec](../tasks/axil_to_apb4_001/spec.md)、task.yaml、workspace/bridge.sv |
| 外层环境 | 管理 Agent 文件、动作、试次和提交 | [environment/](../environment/) |
| 激励计划 | 定向 case、交叉组合、随机输入与复位位置 | [scenarios.py](../verifier/scenarios.py) |
| 内层 UVM 环境／验证器 | 驱动接口，检查协议与转换语义 | [vip.sv](../verifier/v3/vip.sv)、[tb.sv](../verifier/v3/tb.sv) |
| 评分器 | 判定验证是否完整，将真实结果映射为 Reward | [campaign.py](../verifier/campaign.py) |
| 验证器自检 | 参考实现 + 10 个故障实现 | [validate_v3.py](../environment/validate_v3.py)、fixtures/ |

Python 生成激励、调度工具、解析 UVM 证据；预期数据计算与功能比对在 SystemVerilog/UVM 中完成。task.yaml 仍是描述性元数据，没有多协议自动组装器。

### UVM 数据流

```mermaid
flowchart LR
    Plan["case 向量"] --> Seq["场景 sequence / 单事务 sequence"]
    Seq --> AXI["主动 AXI4-Lite Master VIP"]
    AXI <-->|"AXI 信号"| DUT["bridge"]
    DUT <-->|"APB 信号"| APB["主动 APB4 Slave VIP"]
    Seq -->|"plan：请求克隆"| SB["UVM Scoreboard"]
    AXI -->|"Monitor / axi_in"| SB
    APB -->|"Monitor / apb_in"| SB
    APB -->|"实际完成的写"| Actual["target_memory：实际内存"]
    Actual --> Target["target_sequence：读数据、等待、错误"]
    Target --> APB
    SB --- Expected["独立预期内存"]
    Pins["引脚断言与实际事件计数"] --> Checks["时序 / 覆盖 / 完整性检查"]
```

`bridge_vip_test` 创建两端 VIP、Scoreboard、内存订阅器，连接 analysis port 并管理运行阶段。普通场景共享单事务发送机制；复位 sequence 额外执行中断和恢复。case 是场景输入集合，sequence 是执行它的 UVM 对象，不能用类数量代替覆盖充分性。

### Scoreboard 如何配对

001 Spec 只允许一笔未完成事务，所以 `bridge_scoreboard` 保存一个活动的 `expected` 请求，以及 `have_axi`、`have_apb` 两个完成标记。发送前克隆预期请求；两端 Monitor 回调到达后立即比较，不依赖回调先后顺序，不使用旧版三个 FIFO 队列。

每笔检查地址、方向、写数据、字节使能、APB 错误注入、AXI BRESP/RRESP、APB 与 AXI 读数据。两个完成标记齐全才计为 `checked`。额外或重复事务立即报错；结束时还检查完整账目。

实际目标内存根据 **APB Monitor 观察的地址、数据和 PSTRB** 更新。预期内存根据 **原计划地址、数据和 WSTRB** 更新。两份状态独立；错误地址、错误字节使能不会因两端照抄同一错误事务而逃过比对。未写地址返回 `address XOR 32'h9e3779b9`；成功写更新选中字节，错误写不更新。等待和错误由输入独立指定，不再由地址位推导。

预期内存在 APB 完成时提交写入。这样复位发生在 B 响应背压期间时，已完成的外设写仍保留。复位发生在 APB 完成前则取消整笔请求；VIP 在复位时发布的取消通知与正常完成分开计数。

```text
planned = checked + aborted
AXI completed = checked
APB completed = checked + aborted_after_apb_completion
```

不能要求所有复位 case 的 AXI/APB 完成数相等：APB 已完成、AXI 响应被复位取消时，两者本来就不同。Reference Model 嵌在 Scoreboard 中，尚未拆成 predictor；实际与预期规则仍可能有共同建模错误，需靠故障对照和后续交叉验证降低风险。

### 检查和评分的分工

[引脚挑战库](task-catalog.md#按工程义务复现反例)按契约绑定激励、控制和第一个差异。它在求解环境外运行，不会将反例或私有判据返回模型。

商业 VIP 检查协议；Scoreboard 检查转换语义和完整性；SVA／引脚计数器检查复位、稳定性、提前响应与 Spec 的 16 周期进展上限。每个 case 有 400,000 周期 watchdog，另有工具运行的墙钟超时。二者失败分类不同。

APB 完成之外的 PRDATA/PSLVERR 被刻意扰动，避免提前采样的错误设计因目标恰好保持数据而通过。逐笔核对实际等待／背压与请求激励，最终检查必要的 576 个交叉 bin。性能统计包含接受请求至 Setup、APB 完成至 AXI VALID；没有 PPA 奖励，也没有宣称最大吞吐率已验证。

具体场景、随机策略、公开／私有分层和未覆盖边界见[验证计划](verification-plan.md)。001 标准基线使用 `verifier/v3/` 后端；已删除旧 128 笔实现及其生成器。

### 生命周期和复用

`reset(work)` 创建新工作区并复制 Spec／模板；`test(work,out)` 编译当前 RTL 并跑公开集；`submit(work,out)` 保存只读快照和 SHA-256，再执行完整回归。CLI 完整回归使用公开可复现 seed；真实 Agent 的终局评分由外部控制器传入预先冻结的私有输入。

每个 case 启动独立仿真。最终评分使用新运行目录；只有 RTL 与验证 SV 哈希相同才允许复制已有编译产物，不能复用测试结论。控制组为节约编译时间将 11 个实现编成一组，每次仅将选定实现连到 VIP；Scoreboard 不读取选择编号。Agent RTL 单独编译。

同 Spec 换 RTL 可以直接复用生命周期接口。修改 Spec、激励或验证器后，需重跑正反对照，冻结新版本，再评价 Agent。增加并发、乱序或其他协议需要重新设计配对和约束，不能只改 YAML。

新加入的 Checker 设计把候选验证组件本身作为被测对象，可信事件模型保留评分权；状态寄存器任务将 Formality 与独立逐位真值表结合。[生产阶段报告](task-production-stage-v2.md)说明这两种判据、反例与实际模型行为。

I²C 有限写入进一步区分工业协议观察、实际引脚解码和下游交付账目；[任务与验收说明](i2c-sink-evaluation.md)展示为什么单端协议无错误仍不足以判断事务内组字。历史运行器按各自冻结计划重现。

[综合修复](tasks/bitfold-synthesis-repair.md)增加独立功能、结构与变换一致性三层判断；[RFFE 寄存器](tasks/rffe-register.md)则连接工业协议检查、物理帧和寄存器语义。两者复用任务控制接口，但不共享功能 Oracle。新版本的准入和求解状态见[资源生产阶段报告](task-production-stage-v3.md)。

新的 [AHB→APB 独立评分路径](ahb-independent-grading.md)进一步把固定功能对照与任意受限候选分开：控制银行验证生产规则，候选评分则重新编译提交并分别运行公开、终局和保留输入。适配器复用已有 Session，通过单次冻结作业取得实际证据，再由任务专用审计重算结果。这个域已经通过[共用消费入口](material-task-consumer.md)的实际验收，已有两条真实失败试次；共享传输代码不意味着不同任务可以共享功能判据或旧奖励。
