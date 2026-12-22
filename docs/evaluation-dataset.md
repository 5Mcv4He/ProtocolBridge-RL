# 离线交付与独立消费

在 [交互索引](trial-index.md) 使用 `--latest` 可同时读取接收与入队研究数据。缺回执的请求保留派发摘要和已知前缀，模型费用与 Token 只对完整响应计算。研究面板不自动进入训练候选。[断言数据](../experiments/phase-v/host/README.md)展示同一功能在文件、标签序列与行为三个层次的去重差异。

在[交互索引](trial-index.md)中查询单条试次或筛选修复链，不需要先重建历史台账。

[联合基线](../experiments/phase-v/channel-change/README.md#独立复算)从多个冻结产品重建 17,541 条研究记录，17,446 条具有完整交互。加上[配对诊断增量](../experiments/phase-v/clock-wave/README.md)、[采样历史研究](../experiments/phase-v/sample-history/study.md)、[生产测试](../experiments/phase-v/production-test/study.md)、[流控制](../experiments/phase-v/stream/study.md)、[测试设计](../experiments/phase-v/probe-study/README.md)和[停止时机](../experiments/phase-v/probe-study/stopping/README.md)共 1,728 条，合计 19,269 条，19,174 条完整交互。增量单独读取，整组排除在训练候选之外。历史奖励与修订评分分别保留。应从新台账读取 current_reward 和 eligibility，防止将已撤销的 35 项成功混入正例。用 [短控制入口](short-controls.md)提取经过复验的实际修复对，用[配对诊断](specification-pairs.md)识别共用代码与等价行为。回放、工程参考和实际采样分开。下文保留早期独立包的消费方法。

[工程对照样本](../experiments/phase-v/session/README.md#同一答案能解决多少个不同问题)用于检查评分器和数据隔离。导出前按完整输入和可接受答案核验。它们单独存放，不进入真实试次统计。

想研究模型收到哪条反馈后修改了哪个文件，可以直接使用公开轨迹。若要重新判断硬件是否符合协议，则要另行运行验证器。这里交付的是前一种能力。

[Phase IV 跨来源数据包](phase-iv-consumption.md)在下述两份冻结数据包基础上核对关联，并单独导出新增记录。新包明确保留中断前缀，用 `reviewed=true` 选取完整交互。

## 消费 Phase III 冻结数据

用 `python3 -m research.phase_iii.delivery study --full` 在一个新目录构建当前研究集。它会重放公开的模型历史、文件与反馈，校验角色回执，输出清单摘要。版本 `engineering-observations-2` 保留初稿、题面、动作、奖励和请求用量，另将执行器、复测、版本回退和中断列为可查询字段。旧切片依然使用各自冻结的读取器。

本次 25 组在新目录独立构建取得相同的清单摘要。479 个条件键按已核对的别名合并为 459 个起点，含开放套件 444 个。任务视图只带公开材料，复现实验还要读取相应反馈、执行器和预算。

|视图|记录数|使用边界|
|---|---:|---|
|tasks|459|按起点合并，不能当作独立能力数|
|evaluation|1,598|1,527 份提交，929 次确认失败，427 次正确，242 次无二值奖励|
|trajectories|1,597|排除一次派发前中断，保留完整交互中的未提交和无效提交|
|solutions|427|313 份字节不同的文件，197 条修复链是其中一部分|
|failures|1,171|含 171 次提交无判定、70 次未提交、1 次中断|

[结果与行为分析](engineering-evidence.md)基于 17,707 次请求，报告 38,196,375 Token，缓存命中 33,014,679，输出 1,149,695。全组折合每份正确交付 89,453 Token，每条修复链 193,890 Token。

审核清单后，用下列命令校验本次发布并读取。只需 Python 标准库。第一条比较不同实验组，第二条查看在注册工具执行器路径上经历有效修改和复测的轨迹。

~~~sh
pin=33329234fa4083beaa08417e13ccbedebe5209cd2f5fa32b066545c151991f71
python3 -IS study/reader.py study --sha256 "$pin" --view costs
python3 -IS study/reader.py study --sha256 "$pin" --filter executor=sdk --filter repair=true --view trajectories
~~~

- `disposition` 区分成功、确认失败、提交后无判定、未提交及资源中断。旧视图 `failures` 收录所有非成功记录，要取确认失败请再选 `--filter disposition=failure`。
- `public_checks` 只计实际有公开结果的测试，包括格式拒绝。`attempted` 还含派发前被资源保护拦下的扣次。`restorations` 表示回到见过的文件字节，不能断言这是有意恢复。`checked_after_change` 只说明提交前最后的文件经过检查，不保证该检查通过。
- `costs` 用全组投入除以对应产出。无产出时单位成本为空。会话秒数包括等待，不能与内含的评分时间相加。并行会话相加也不是实际经过时间。`scenario_cny` 按每百万 Token 缓存命中 0.04、未命中输入 2、输出 8 元的统一情景重算，仅供横向比较，并非账单。不同采样设计和任务结构不直接可比。

## 查看带主动输入查询的研究记录

在仓库根目录构造下面的冻结切片。下文的 667 条已包含在内。两者不能相加。

~~~sh
python3 -m research.phase_iii.delivery joined --include partial-study --include wave-study \
  --include active-study --include logic-study --include join-study \
  --include reduce-study --include reserve-study
pin=986aadd2af96c553cfc07defe868580fa7a1f65f1073304da9af8cd7b0b6a8b1
python3 -IS joined/reader.py joined --sha256 "$pin"
python3 -IS joined/reader.py joined --sha256 "$pin" --view trajectories --filter trial=enable-0-2-0
~~~

[这次交互](../experiments/phase-iii/join-study/enable-0-2-0.json)的第七个动作查询当前电路。独立读取器核对权限、输入名、信号取值范围、次数及文件版本。重算逻辑结果由导出时的[工程重放](../research/phase_iii/sideband_study.py)承担。离线读取不重新运行仿真器。

在仓库外仅用标准库读取，953 条评估均可恢复轨迹。214 份正确交付候选中有 95 条完整修复链。739 条其余记录含 539 条零奖励和 200 条空奖励。原始 274 个条件身份中，20 个序列起点在两项研究中重复，核对规格、输入、对象与验证器后，任务视图返回 254 个起点。评估视图保留原条件及对应的 `base_condition`。

**来源分组随交付范围变化。** 新的组合对象同时使用采样与外设控制组件。包含这批交互的联合切片把两边的父任务和派生任务合并为一组，加上 FIFO 共两组。不能沿用旧切片的三组划分，也不宜用这两组估计跨领域泛化。

## 读取工程活动与反馈研究

想比较同一电路的不同交付方式，先使用[活动与反馈研究](../experiments/phase-iii/README.md)的固定切片。它包含 667 次独立求解和 198 个规格与起点条件。原始电路、故障、任务条件和重复采样不能互相代替。此切片包含接收器、LIN 外设控制与 FIFO，独立于下方的历史包。

从仓库根目录生成一个新目录。第一条命令会从原始公开记录重放请求与工具过程，检查研究分组及评分回执。生成后可单独复制目录，仅用 Python 标准库读取。请用可信版本的读取器与这里固定的摘要。

~~~sh
python3 -m research.phase_iii.delivery sample --include partial-study --include wave-study --include active-study
pin=c11a980b92841102761220e41932a6b38713dddb9624751dea167494e6f777db
python3 -IS sample/reader.py sample --sha256 "$pin"
python3 -IS sample/reader.py sample --sha256 "$pin" --view tasks --filter object=mailbox
python3 -IS sample/reader.py sample --sha256 "$pin" --view trajectories --filter trial=scope-0-00-1
python3 -IS sample/reader.py sample --sha256 "$pin" --view solutions --filter repair=true
~~~

| 视图 | 行数 | 解释 |
|---|---:|---|
| tasks | 198 | 规格、起始文件及交付目标，实验预算和反馈另按试次查询 |
| evaluation | 667 | 包括 341 次确认失败、145 次无效交付、12 次未提交和 169 次正确交付 |
| trajectories | 667 | 原始公开动作、版本、反馈、终局结果。完整交互记录也可能没有二值奖励 |
| solutions | 169 | 共 120 份不同成功文件，68 条具备失败后修改、同版本复验并交付的记录 |
| failures | 498 | 所有未正确交付的记录。按 `reward=0` 筛选已判定失败，`reward=null` 保留其他原因 |

[读取器](../research/phase_iii/reader.py)核对清单、重复响应、模型调用参数与执行文件、公开回执、终稿和修复链。共 7,030 次请求，报告 13,451,682 Token，其中 11,488,513 为缓存命中。合格修复链要求失败已送达后再修改，最后一次有效修改后同版通过且通过信息已送达，提交同版并独立通过。这只能说明模型有机会利用反馈。

三组 `keep_together` 是保守关联边界。接收器逻辑与其检错激励同组，LIN 控制器及其故障对同组，FIFO 沿用父任务分组。按任务 ID 随机划分会泄露同源信息。不能将三个组视作足以估计跨域泛化的独立样本。示范候选仍需去重和质量筛选；偏好比较还要匹配任务、起点、工具及预算。这里只交付可审计观察，缺少完整采样概率、精确权重和 Token ID，不能直接还原在线强化学习样本。无商业工具也能读出原始记录，重新判定工程行为需要对应验证环境。

## 读取主实验和 Phase II 增量

这个版本包含主实验及[九批后续求解](revision-study.md)，覆盖 **163 个条件、1,012 次启动**。项目更早的研究、派生试验与检查器复测保留在[研究档案](README.md)。下列命令按固定顺序构建，使用当前路由暂停规则。请在仓库根目录选择不存在的输出目录。

~~~sh
python3 -m research.phase_ii.dataset combined --include pilot --include block1 --include block2 \
  --include spool --include repeat --include pin --include hold --include focus --include trim
pin=0f1de6791185d52989be4677ad03a2f0f28b412f665431e1d88bdafcaf325085
python3 -IS combined/consumer.py combined --sha256 "$pin"
python3 -IS combined/consumer.py combined --sha256 "$pin" --view trajectories --filter trial=trim-02
~~~

在仓库外清空环境并禁用第三方包，独立读出 tasks 163 行、evaluation 1,012 行、trajectories 993 行、solutions 569 行、failures 426 行。核对了单条轨迹查询及错误摘要拒绝。成功示范候选为主实验 519 份加本阶段 50 份。失败视图包括 341 条原始零奖励和 85 条空奖励。另有 17 条原始成功被排除出示范，仍可在评估视图中查到。五种视图有交集，不能相加。

## 只复核主实验与先导

在仓库根目录执行导出。目标目录必须尚不存在。默认只导出主队列，以下命令另加 [8 次预算先导](revision-study.md)。导出方从公开版本读取材料和回执，不需要模型密钥或商业工具。

```sh
python3 -m research.phase_ii.dataset delivery --include pilot
```

下方 pin 是此组合的清单摘要。应通过可信渠道向使用者提供摘要。交付目录内只有清单、任务表、记录表和标准库读取器。使用者从已核验的版本取得读取器，在执行前检查其来源。命令中的摘要核对目录内容，不能防止未经信任的程序冒充读取器。

```sh
pin=659781efe5d424a367aea164bfd28605c07ae9d934eb2a7eaea96603165471ea
python3 -IS delivery/consumer.py delivery --sha256 "$pin"
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view tasks --filter requirements=capacity
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view trajectories --filter trial=pilot-03-01
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view evaluation --filter provider=deepseek --filter tests_allowed=2
```

已在临时目录清空环境变量、禁用用户路径与第三方包后读取五个视图，另测摘要不符时拒绝。每种视图按行输出 JSON。条件键 condition 连接任务与求解，trial 唯一标识一次启动，cohort 分开主队列与先导。请求保存输入摘要和实际响应。trace 列出可见动作、是否执行、返回值与反馈是否送达。submission 是实际冻结的内容。用 receipt 对照公开源文件，按 source 核对终稿。读取器逐步恢复编辑、核对公开测试字节、终局、送达与用量。核对完整请求还可运行[原始审计](phase-ii-evidence.md)。

| 视图 | 行数 | 可以回答什么 |
| --- | ---: | --- |
| tasks | 150 | 主队列 148 个条件和 2 个先导起点，含可见规格、初始文件、工程义务、父关系与来源组 |
| evaluation | 896 | 每次启动的结果、预算、限制和排除原因。主队列 888 次与先导 8 次独立报告 |
| trajectories | 879 | 871 条主队列完整轨迹与 8 条先导轨迹，包含未提交和无效交付 |
| solutions | 524 | 主队列 519 份和先导 5 份成功示范候选，允许重复文件，尚未人工逐份复核 |
| failures | 355 | 285 条二值失败及 70 条空奖励，须按 category 和 reviewed 区分原因 |

主队列 536 条成功中，启动计数偏差影响的条件有一份成功，另因[路由复核](../experiments/phase-ii/README.md)排除五份同族任务的 16 份成功稿，剩 519 份。被排除的成功仍保留在评估表，不能从失败表反推全部排除数。17 条中断只提供已有的部分证据。保留评估、私有测试、商业工具日志和可信参考不进入交付目录。

## 用途和边界

- **示范与过程研究**。先按候选标记筛选，再审查最终文件、重复实现及[独立复验覆盖](../experiments/phase-ii/README.md)。repair 要求收到实际失败反馈、后来请求改变内容、最终版本重新公开通过并送达、提交和终局通过。仅有首次编辑成功也可作为正确交付候选。
- **偏好研究**。只比较任务、起点、验证器和工具配置均匹配的可信结果。空奖励、未提交和环境异常不能直接作为负例。按 keep_together 整组隔离学习与评估，新增派生条件继承父关系。公开任务仍有预训练污染风险。
- **在线交互**。可执行环境需另行配置受控工作区、已准入评分入口及工具授权。离线记录未提供精确权重版本、行为概率或采样 Token ID，不能直接用于要求这些信息的在线策略更新。本项目没有据此验证参数训练收益。

[导出实现](../research/phase_ii/dataset.py)和[独立读取器](../research/phase_ii/consumer.py)可用下方命令增加 32 次分组干预。新增 31 条完整轨迹、12 份正确交付候选和 1 次公开测试中断。为复算旧摘要，以下命令特意使用历史策略。当前选数请移除 `--archived` 并使用导出的新摘要。

```sh
python3 -m research.phase_ii.dataset extended --archived --include pilot --include block1
pin=6152c4cdf75eeb349e1fbba8920c91c26f7adaa35eece8a7d3b44ab150042308
python3 -IS extended/consumer.py extended --sha256 "$pin" --filter cohort=block1
```

在上述扩展命令后增加 `--include spool` 可再加入[八次串口组合求解](uart-spool.md)。同一发送器来源并入历史 UART 发送任务关联组，不按帧格式拆分训练与评估。

其他历史实验按[研究档案](README.md)单独访问。

## 联合使用多个版本

只核对单个数据包内部的 `keep_together` 不够。旧的验证激励与新的回归检查都可能从同一个空数组开始。相同的三个整数也可能在一处表示事件，在另一处表示要保留的位置。文件完全相同能提示潜在泄漏，却不能证明工程问题相同。

先按本页生成旧版 `combined` 与新版 `study`。用新版清单摘要运行下列命令。旧版清单摘要已固定在[联合检查程序](../research/phase_iii/lineage.py)内。程序核对两个包的完整性，输出跨版本关联摘要，另写一份逐试次的索引。

~~~sh
python3 -m research.phase_iii.lineage combined study --sha256 "$pin" --index joint.jsonl
~~~

`inherited` 保留原组。`joint` 在其上合并显式父会话、字节相同的规格、起点、实际执行的编辑和提交。先按联合组隔离用途，再在各组内做质量筛选和重复检查。不要单独抽出同组的近似解作独立评测。这个规则偏保守，短文件也会连接大量会话。没有发现相同字节的记录仍可能共享参考、算法或模板。

本阶段 1,598 次启动中，1,515 次归入同一个保守来源组。组合控制器复用了接收逻辑和外设状态组件，补丁任务又从这些会话派生。它们适合机制对照，不能按会话数量估算独立工程来源。

本次两包共 2,610 次启动，显式父子关系 1,139 对。原 22 组按上述规则合并为 21 组，最大一组 2,248 条。跨原组发现两种完全相同的短文件。没有足够证据把大组内随机划分的结果称作跨来源泛化。更早的历史研究不在此次两包联合核对范围。
