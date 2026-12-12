# APB 寄存器：复位观察修正版

本版本修正可信检查器对同步复位的观察时刻，保留原有寄存器功能契约、任务身份、Spec 和初始 RTL。它不是新增的一类工程任务，也不会改写旧版本的奖励。

## 为什么需要独立版本

同步复位意味着状态在时钟上升沿更新。SystemVerilog 的非阻塞赋值在该时刻的 NBA 调度区生效；旧检查器在状态更新之前读取 PREADY，可能把尚未更新的值当作复位违例。已有[同源码复验](../../experiments/task-space-v2/register-reset-edge-v1/review.json)证明，一份合法的状态驱动输出实现被旧检查器误拒绝。

新检查器只将**复位分支的输出检查**移至上升沿后 1 ns；测试台时钟周期固定为 10 ns。正常 APB 请求、完成握手和读写状态检查仍在原上升沿采样，避免把事务完成后的新状态误当成该次响应。完成判定额外要求实际复位采样数精确等于初始 8 次加每次后续复位 3 次，缺失记录返回不可判定。

## 复用什么，重新验证什么

生成器复用 v1 的参数合法性、寄存器语义、激励和独立状态模型。新材料包绑定完整来源闭包，并通过重新生成逐字节核对，不能靠删除清单条目隐藏依赖缺失。

| 内容 | 本版本处理 |
| --- | --- |
| 原规格、模板、RW / RO / W1C、部分字节写入 | 保持不变 |
| 复位输出观察、完成证据 | 新版本实现 |
| 合法参考 | 保留逐位与掩码更新实现，增加状态驱动输出实现 |
| 错误对照 | 保留适用旧反例，增加复位时 READY 高、READY 恒高 |
| 旧准入与旧奖励 | 保留原记录，不继承为新版本通过 |
| Agent Runtime 与实例准入 | 独立验收，不能由功能对照自动授予 |

状态驱动参考在非零等待契约中由等待状态决定 READY；零等待契约仍需 APB 阶段门控，使用独立复位状态位。两者的适用条件不同。有限仿真及三种参考结构不能证明不存在其他合法实现，也不能证明验证器完备。

实际完成的两份契约、23 个功能对照与 17 项 Session 机制验收见[修正报告](../../docs/register-verifier-v2.md)。原生消费资格与任务池重新准入尚未完成，旧版本质量暂停仍有效。

## 从契约到功能对照

在可信、已配置的 VCS / AMBA VIP 环境中执行，配置及原始日志留在私有目录：

```sh
python3 -m task_families.apb_register_v2.generate contract.json materials
python3 -m environment.register_instance_controls_v2 \
  materials controls config.json --max-seconds 1800
```

生成入口拒绝覆盖已有目录。功能对照逐个独立编译；负例只有实际触发功能或协议时序错误才算检出，编译失败、超时和基础设施故障不能替代检错证据。磁盘不足或出现非预期结果时停止后续对照，保留已完成部分。

源码检查使用 `python3 -m unittest tests.test_register_reset_v2`。工业运行、来源审计及最终任务准入是不同状态；当前是否可采样应查询[任务池](../../docs/material-task-consumer.md)，不能依据本目录存在推断已准入。

## 从功能证据进入实际求解

[重新准入报告](../../docs/register-readmission-v2.md)说明三个不同条件：具体实例功能对照、后端与 Session 资格，以及原生消费资格。新版入口保留原有任务 ID，不把评分器版本计为新任务；v1 的质量暂停保持不变。

已有可信本地的原生机制记录和 v2 Session 记录时，可以独立核对并生成新资格文件：

```bash
python3 -m environment.register_admission_v2 qualify \
  NATIVE_MECHANISM_EVIDENCE SESSION_V2_EVIDENCE MATERIALS CONFIG.json \
  NEW_RUNTIME_RECEIPT.json
python3 -m environment.register_admission_v2 admit \
  MATERIALS INSTANCE_V2_EVIDENCE NEW_RUNTIME_RECEIPT.json CONFIG.json \
  NEW_ADMISSION.json
python3 -m environment.register_admission_v2 verify NEW_ADMISSION.json CONFIG.json
```

这些命令重放并核查真实证据，不生成仿真结果，也不启动模型。具体实例有准入后，原生消费路径仍需独立验收：以 `native-engineering-material-study-v2` 的 mechanism 计划运行 `environment.native_tools.run_material_v2`，再用 `environment.material_consumer_qualification_v2 PLAN.json EPISODE NEW_CONSUMER_RECEIPT.json` 核查实际 SDK、提交和三种评分角色。模型模式禁止机制预编排动作。当前池和模型准备命令见重新准入报告。
