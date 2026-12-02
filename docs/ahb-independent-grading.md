# 从固定功能对照到独立候选评分

AHB→APB 的生成器已经能产生两种合法结构和一组针对性错误，但这还不能直接支持 Agent：固定控制银行只能选择预先编译的实现，Agent 则会交付此前不存在的源码。本页说明新增评分路径怎样接收这份源码、重新编译、执行完整检查，并将结果绑定回同一候选。

**实际评分资格批次完成 11 项检查、9 次编译和 27 次仿真；随后 15 项 Session／运行适配检查全部通过。** 合法结构通过，功能错误与编译错误得到零奖励，空提交与注入的环境故障保持不可评分。这两批执行见[评分证据及来源清单](../experiments/task-space-v2/ahb-independent-grade-v1/manifest.json)。在此基础上，两份实例另行执行当前评分义务下的完整控制银行，取得了来源匹配的实例准入；[共用消费入口](material-task-consumer.md)现已完成两域 SDK 机制验收并接入任务池，[两份 AHB 真实模型求解](material-calibration-quality.md)已完成，均保留失败轨迹。历史 [40 次功能对照](ahb-conversion-production.md)及漏检记录保持不变。

## 三种输入用途，共用一个功能判据

公开测试帮助 Agent 修改设计；终局评分独立判断冻结提交；保留评估在求解停止后另行执行。三者使用相同的工程契约、VIP、引脚账本和评分规则，但分别冻结实际输入。改变随机数据不能算作新的工程任务，也不能据此声称任务对模型完全未见。

新输入保留地址边界、字节使能、错误响应身份、流水接受与复位场景，并增加受限随机读写。APB 等待从 0 到 7 个等待边沿全部实际命中，达到规格允许范围的上界。每次成功评分需要完成五次仿真：普通请求、Setup 取消、Access 取消、外部写入完成而 AHB 尚未退休时复位，以及流水发送。

例如，在外部写入完成后复位，桥应取消尚未退休的 AHB 响应，却不能撤销 APB 目标已经保存的数据。评分器要求观察到外部完成一次、复位前 AHB 退休零次、复位后直接读回一次。只是没有 UVM 报错，并不足以通过。

这里的输入分离是用途与数据流边界。真正的安全隔离还依赖求解进程的文件与工具权限；生成不同种子本身不构成隔离。当前源码约束只支持固定接口的单模块 RTL，拒绝文件访问、仿真系统调用、层次访问和外部包含等构造。这一受限交付格式不是任意 SystemVerilog 的安全执行证明。

## 什么情况下给出 1、0 或 null

| 实际结果 | 奖励 | 必要依据 |
| --- | --- | --- |
| 满足全部有限检查 | 1 | 五次仿真完整、事务账目一致、必要行为实际出现 |
| 确认的事务或时序错误 | 0 | 独立功能检查或已识别的协议检查报告实际违例 |
| 候选语法错误 | 0 | 编译诊断明确来自候选文件，而非可信测试台或环境 |
| 无效交付 | null | 空文件或违反允许交付格式，在编译前拒绝 |
| 环境异常或验证未完整完成 | null | 独立分类；不能解释成 RTL 功能失败 |

成功路径核对源码、输入、检查器、工具入口及执行二进制身份。离线审计重新读取真实日志，核对五个场景的顺序、数量和实际活动，再重算结论；它不只检查结果 JSON 中的 `reward` 字段。另有七项离线挑战，在真实成功证据的临时副本中删掉场景、重复场景、改变检查器或必要活动等，确认审计拒绝不一致记录。原始奖励不受这些挑战影响。

## 实际资格结果与成本

这次使用支持字节、半字和字访问的同一契约。公开、终局、保留输入分别包含 56、78、77 笔请求；它们的原始内容保存在可信研究存储，公共证据提供输入哈希和实际结果。

| 对照类别 | 次数 | 实际结果 |
| --- | --- | --- |
| 两种合法结构的公开评分 | 2 | 均为 1 |
| 合法结构的终局、保留评分 | 2 | 分别为 1 |
| 地址错配、以地址代替错误响应、忽略等待、复位重放 | 4 | 均为 0，实际功能／时序拒绝 |
| 候选语法错误 | 1 | 0，编译错误 |
| 空提交 | 1 | null，无编译 |
| 可信工具入口缺失的故障注入 | 1 | null，无编译 |

11 项合计约 **430.1 秒**，其中编译 **275.1 秒**、仿真 **154.7 秒**。这是串行单批实测，不是吞吐量保证。独立评分目前每份候选重新编译；固定控制银行的共享构建不能直接用于未经审查的模型源码。两条路径的输入及场景数量不同，不能用这些时间推导加速比。

## 接入 Session 后，谁控制执行与反馈

[新适配器](../environment/ahb_backend_v1.py)复用已有四动作 Session：读取规格和 RTL、编辑、公开测试、提交。它先按当前生产器完整再生成并核对任务材料，不能通过从清单中删掉某个依赖来继承资格；每次评分再绑定当前候选及对应用途的输入。共享的 [冻结作业传输层](../environment/frozen_eda_job_v1.py)只负责提交一次作业、记录身份和取回同一个结果，不负责解释功能正确性。目前这一新传输层只在本 AHB 适配器中完成真实验收，尚不能宣称已证明跨域复用。

实际 [Session 验收](../experiments/task-space-v2/ahb-independent-grade-v1/session-acceptance.json)依次测试初始模板、编辑为合法参考、测试新版本、提交、终局评分和保留评估。这是确定性机制测试，由可信验收程序提供参考，不是模型自动解题。额外检查确认：第 3 次公开测试不启动仿真；20 次总动作上限生效；旧反馈保留旧源码哈希；参考、输入及评分器路径不可通过 read 读取；提交后不能编辑；求解未停止时不能启动终局评分。

四次实际评分得到 `0、1、1、1`，共 4 次编译、16 次仿真。终局和保留结果不改变求解轨迹，公开反馈仅返回状态、错误类别、源码身份与剩余额度。重新收集已结束作业没有增加编译、仿真或评分调用。Session 验收整体约 **263.2 秒**，包括远程提交、等待、传输和审计，不能把全部时间都算成 EDA 执行。

这些检查证明了适配器与 Session 的相应边界。后续分层准入核对原生 SDK／worker／controller／Session 的九个必要文件，确认与既有真实机制资格逐字节一致，因此在原有作用域内复用权限与预算证据，没有重复模型调用。这不构成完整对抗式操作系统隔离证明：临时工作目录与临时目录隔离，固定 UID 和网络命名空间仍共享。任务池消费与真实模型启动检查不能由这份资格自动替代；后续[共用入口验收](material-task-consumer.md)已另行执行相应启动与 SDK 检查。

## 完整实例准入为什么仍要单独运行

一个评分器能接受某份合法 RTL，不代表新契约的全部必要反例都已经实际检出。[实例控制入口](../task_families/ahb_to_apb_v1/instance_controls.py)重新生成完整材料，把经过审查的控制集合编入一个封闭银行，并使用与独立提交**相同的检查器、输入和结果投影**。它复用已有选择器及执行组件，但每份契约重新构建；没有复用旧评分，也没有把这一封闭构建开放给 Agent。

| 当前评分义务下的新执行 | 字节／半字／字契约 | 只支持字契约 |
| --- | --- | --- |
| 实际控制运行 | 21 | 19 |
| 合法结构通过 | 10 | 10 |
| 适用错误／初始模板拒绝 | 11 | 9 |
| 编译时间 | 35.1 秒 | 35.3 秒 |
| 编译及仿真时间 | 128.6 秒 | 131.1 秒 |

这是新输入下的 40 次执行，不是前一版固定开发输入的 40 次结果改名。只支持字契约排除不适用的丢失窄写使能和窄写未知位反例。两个实例的完整活动、来源与准入摘要见[实例证据](../experiments/task-space-v2/ahb-instance-admission-v1/manifest.json)。四项离线绑定挑战也确认任务身份、材料、运行资格或配置不一致时拒绝继承准入。

为检验封闭构建是否改变观察，在字节契约上核对了两种合法结构和四种错误源码：与独立编译路径重合的 **14 个源码／输入／场景组合全部得到相同判定与活动投影**。[配对记录](../experiments/task-space-v2/ahb-instance-admission-v1/consistency.json)保留双方日志身份。完整运行清单并不相同：独立评分在首个失败后停止，控制银行还包括其他反例，并直接运行某些故障的目标复位场景。因此当前只能报告一致性与各自成本，不能计算一个等工作量的加速倍数。

当前分层准入把“未变化的公共机制资格”“AHB 适配与评分资格”“具体契约的完整控制证据”分开。两份实例不再需要各自重跑原生 SDK 机制，但各自的功能义务不能省略。它们已有来源匹配的实例准入记录，并在独立消费资格验收后进入 Task Pool v3（共十一份实例）；后续两条真实失败记录可用于行为分析，但不构成稳定难度估计。

## 怎样复现及核查

在已合法配置的 EDA 环境中，先用 [生产入口](../task_families/ahb_to_apb_v1/README.md)生成材料，再分别冻结三种用途的输入。工具位置只在私有配置中提供。

```python
import json
from task_families.ahb_to_apb_v1.grade_inputs import write

contract = json.load(open('.local/a2p-candidate/contract.json'))
# 研究者在运行前选择并冻结三个不同的种子；不交给求解 Agent。
write(contract, {'public': 101, 'terminal': 102, 'heldout': 103},
      '.local/a2p-inputs')
```

```bash
python3 -m task_families.ahb_to_apb_v1.grade \
  --contract .local/a2p-candidate/contract.json \
  --source .local/candidate.sv --input .local/a2p-inputs/terminal.json \
  --config .local/a2p-tools.json --out .local/a2p-grade
python3 -m task_families.ahb_to_apb_v1.audit_challenges \
  .local/a2p-grade .local/a2p-audit-challenges.json
```

输出目录必须全新。后一条命令只适用于完整成功的真实评分，执行离线完整性挑战，不重新运行 EDA。示例种子用于复现机制，不等于历史资格批次的私有输入。

代码入口：[输入派生](../task_families/ahb_to_apb_v1/grade_inputs.py)、[候选执行](../task_families/ahb_to_apb_v1/grade.py)、[判定规则](../task_families/ahb_to_apb_v1/grade_results.py)、[证据审计](../task_families/ahb_to_apb_v1/grade_audit.py)。有限随机输入、错误库与多种合法结构仍不构成功能完备证明；错误响应与读完成阶段的复位交互仍需独立挑战。

<details>
<summary>运行完整实例控制及分层准入</summary>

```bash
python3 -m task_families.ahb_to_apb_v1.instance_controls \
  --package .local/a2p-candidate --input .local/a2p-inputs/public.json \
  --config .local/a2p-tools.json --out .local/a2p-instance-controls
python3 -m environment.ahb_acceptance_v1 \
  .local/a2p-candidate .local/a2p-runtime.json \
  .local/a2p-role-plan.json .local/a2p-session-acceptance
python3 -m environment.ahb_admission_v1 qualify \
  .local/native-mechanism-evidence .local/a2p-session-acceptance \
  .local/a2p-grade-qualification .local/a2p-candidate \
  .local/a2p-runtime.json .local/a2p-runtime-qualification.json
python3 -m environment.ahb_admission_v1 admit \
  .local/a2p-candidate .local/a2p-instance-controls \
  .local/a2p-runtime-qualification.json .local/a2p-runtime.json \
  .local/a2p-admission.json
python3 -m environment.ahb_admission_v1 verify \
  .local/a2p-admission.json .local/a2p-runtime.json
```

这些命令要求已有实际来源匹配的证据，不能用公共摘要代替。角色计划提供 `inputs`（三种用途的本地输入路径）和 `seeds`；运行配置在工具位置之外提供已有 SSH 连接、独立执行根、统一环境文件哈希及工具链身份。配置保留在私有目录，候选不能选择这些字段。`qualify` 检查 11 项评分分类证据、15 项 Session 检查及精确匹配的原生机制范围；缺项、版本变化或结果不完整均拒绝。若复现环境没有这些原始资格记录，需要先实际运行相应验收，不能手写一份通过摘要。

</details>
