# 接受等价端口写法，仍然验证原始提交

同一个电路接口可以有不同的 SystemVerilog 写法。如果入口按整段文本比较，模型可能还没有进入仿真，就因合法的声明分组被拒绝。[上一轮真实采样](banked-task-calibration.md)发现了这一问题。本次新增版本化的端口检查与评分适配器，**保留原始源码编译和既有功能判据，不改写历史奖励**。

十项源码对照已实际验收：等价写法通过，真实功能错误、编译错误和非法交付分别归类。本阶段结束时尚未完成原生 SDK 消费资格与具体任务重新准入，因此当时任务池为 **47 份历史来源匹配、25 份开放、22 份寄存器暂停**。这不是新的工程任务，也不是一次模型能力测量。后续[新消费资格、22 份恢复与真实求解](semantic-consumer-readmission.md)另有证据，不改写本阶段结果。

[源码对照与成本](../experiments/task-space-v2/register-source-gate-v3/source-audit.json) · [证据篡改挑战](../experiments/task-space-v2/register-source-gate-v3/challenges.json) · [实现](../verification_components/register_source_v3/policy.py)

## 接口相同，声明不必逐字相同

下面两种声明均表示两个单比特输出：

```systemverilog
output logic pready, pslverr
// 与下面的接口一致
output logic pready, output logic pslverr
```

新入口将端口解析为有序的名称、方向、位范围与符号属性，再与固定接口比较。新出现的 `input`、`output` 或 `inout` 开始一份新声明，不能错误继承前一个向量的位范围。逗号分隔但没有重复方向的名字则继承当前声明。名称、顺序、方向、位范围或符号属性不符仍会被拒绝。

这个有限解析器不是完整的 SystemVerilog 编译器：仅支持无参数模块的 ANSI 端口、可选 `wire/reg/logic`、符号属性以及单个十进制字面量位范围。不支持的语法明确返回 `unsupported_interface_syntax`；不能据此声称所有合法 SV 表达都已经支持。既有外部引用、系统任务、层次访问及其他源码安全限制保持不变。未来消费资格也需要如实说明交付语言范围。

解析器只回答“是否属于允许的接口与源码范围”。真正的编译、APB 协议活动、状态更新、字节使能、等待与复位仍由原有 VCS/VIP 和独立检查器执行。即使接口完全正确，忽略 PSTRB 的实现仍然得到功能失败。

## 三个边界分别留证

执行关系是：**安全限制 → 语义接口比较 → 原始候选快照 → 独立编译与仿真 → 日志重算与来源审计**。

新包装层通过检查后，才允许调用旧功能评分路径的可信控制入口；包装层固定 `variant=0`，不给调用者选择参考、替代判据或其他变体的参数。候选字节不被规范化或自动修正，执行前后的 SHA-256 与实际编译输入一致。旧 `apb_register_v2` 源码、材料、控制集合和冻结结果保持不变。

公开、终局和保留输入仍为三份分别冻结的材料。验收使用独立正确参考，只改变端口声明；没有将上一轮被拒绝的模型候选重新评分，更没有用参考实现替模型完成修复。

| 源码对照 | 实际执行与结果 |
| --- | --- |
| 原参考、等价声明参考 | 两次公开执行均通过：各 529 笔访问、19 次复位、1587 个等待边沿、51 个必要覆盖项 |
| 等价声明参考的终局、保留输入 | 分别通过：各 577 笔访问、19 次复位、1731 个等待边沿、51 个必要覆盖项 |
| 等价声明但忽略字节使能 | 实际仿真确认 `transaction_functional_error`，Reward=0 |
| 接口合法、模块体语法错误 | 实际编译确认 `compile_error`，Reward=0 |
| 错误方向、宽度、名称及系统任务 | 四项均为 `invalid_submission`，Reward=null，没有启动 VCS |

十项共 6 次编译尝试、5 次仿真；编译合计约 86.0 秒，仿真约 29.1 秒。工具为 VCS O-2018.09-SP2、AMBA VIP R-2020.12、UVM-1.1d.Synopsys。有限对照证明本次声明差异及相应拒绝路径，不证明解析器或功能验证穷尽所有输入。

离线审计从归档、实际源码、工具日志、请求身份及完整依赖重新核对结果。对真实记录副本修改候选、奖励、解析器身份、删除检查器，或伪造非法源码已启动执行，五项均被拒绝；副本同步重封外层摘要，避免只测陈旧哈希。原证据未改变，挑战不调用 EDA 或模型。

另外，[17 项真实 Session 检查](../experiments/task-space-v2/register-source-gate-v3/session-audit.json)通过：从失败模板开始，编辑为另一种合法结构并使用等价端口声明，实际公开、终局、保留评分均通过；第三次公开测试没有执行，20 次总动作上限生效，旧反馈保持旧候选身份，submit 冻结当前源码，终局要求求解停止且不进入公开反馈。编译错误与故意缺失环境入口分别得到 0 和 null。恢复已完成作业没有再次评分。

这组独立检查另执行 5 次编译、4 次仿真，以及一次编译前环境故障对照。两组共 **11 次编译、9 次仿真、零模型请求**。四项实际 Session 记录副本挑战均被拒绝；新解析器及相关历史机制共 34 项本地测试通过。确定性 Session 验收没有调用原生 SDK，也不构成新的操作系统隔离证明。

## 如何复现，哪些资格还不能继承

需要合法 EDA 环境配置及同版本、完整来源匹配的寄存器材料包。公开摘要用于核查研究结论，不能替代私有运行配置或完整原始证据。验收目录必须全新；中断后应按已记录作业身份恢复，不能盲目重跑覆盖。

```bash
# 10 项源码与实际后端验收：最多 6 次编译、5 次仿真、0 次模型请求
python3 -m environment.register_source_acceptance_v3 run PACKAGE CONFIG NEW_RUN

# 只重放已完成证据，不连接远端或重新评分
python3 -m environment.register_source_acceptance_v3 audit PACKAGE CONFIG RUN
python3 -m scripts.challenge_register_source_v3 PACKAGE CONFIG RUN NEW_REPORT.json

# 独立的 Session 生命周期检查；INPUT_PLAN 含三种角色的输入路径与种子
python3 -m environment.register_acceptance_v3 PACKAGE CONFIG INPUT_PLAN NEW_SESSION_RUN
python3 -m environment.register_source_acceptance_v3 session-audit PACKAGE CONFIG SESSION_RUN
python3 -m unittest tests.test_semantic_register_ports_v1
```

源码门槛验收、Session 生命周期、原生 SDK、任务实例准入分别承担不同职责。前两项通过也不自动恢复任务池，更不能修改旧收据的哈希获取新资格。本阶段提出的后续工作已由[独立消费验收](semantic-consumer-readmission.md)接续：原生输入、反馈与停止边界实际验证，再按明确依赖关系取得新资格；旧质量暂停及停止的模型批次继续保留。
