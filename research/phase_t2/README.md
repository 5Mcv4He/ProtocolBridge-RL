# 复核规格理解与交互训练

先读[研究报告](../../docs/phase-t2-training.md)了解每一分的工程含义。没有模型也可以按[公开表说明](../../experiments/phase-t2/README.md)复算。以下命令从仓库根目录执行，使用 Python 3.12，保持断言开启。

## 从已有本地资产重建

完整重跑需要 Apple Silicon 训练环境和两套只读资产。使用 [T1 安装说明](../phase_t1/README.md)的 MLX 环境。第一套资产含 Icarus Verilog 13 前缀 `icarus` 及 `models/qwen-coder-{05,15}-q4` 两个本地模型目录。权重和分词器身份见[摘要](../../experiments/phase-t2/identities.json)。

第二套是 [T1](../../docs/phase-t1-training.md) 的原始实验树。需要 data 下的 panel-v1、r1-v1、r2-v1、blocked-v1、alignment-v1 和 native-v1，runs 下四个 o1 采样组及六个 r2 的 canonical 和 neutral 第 288 步适配器。沿用 neutral 21 的 retry 收据。历史版本的精确摘要校验会拒绝不同权重。公开分支不含这些本地资产。缺失历史对照时可另行定义研究，不能将新结果填回原表。

下例的三个变量分别指向全新的本地实验目录、第一套与第二套资产。不要将实验目录置于 Git 跟踪路径。不要在多个进程里同时调用阶段入口。

```bash
set -eu
: "${RUN:?}" "${ASSETS:?}" "${T1:?}"
t2_study() {
  .venv/bin/python -m research.phase_t2.study "$RUN" "$ASSETS" "$T1" "$@"
}
t2_study build
t2_study train
t2_study shift
t2_study mine
t2_study confirm
t2_study locked
t2_study export "$RUN/public-audit"
```

这是复放已经选定的实验设计。研究当时先看开发集，再逐轮增加探索项。不要在看到锁定成绩后修改同一计划。

| 阶段 | 检查点和产物 |
|---|---|
| build | [配对构造](panel.py)、[偏好](rubric.py)、[诊断环境](lab.py)和 plans。检查版本、合法输入、正负例和分区 |
| train | [串行队列](queue.py)依次运行探针、监督对照、[偏好与在线训练](learn.py)、[交互训练](agent.py)、曝光及恒零初稿对照。每个模型独立进程重载评测 |
| shift、mine | 开发集表述干预、[真实拒绝项替换](mined.py)及[均衡版本实验](balanced.py) |
| confirm、locked | [绑定](seal.py)候选、数据和权重摘要，写入开启收据，执行统一终点评测 |
| export | [逐案重验](audit.py)、[身份与日志核查](supplement.py)、[复算](recompute.py)。目标目录和 statistics.json 必须尚不存在。完成后单独做公开审查 |

## 中断和边界

用 `t2_study status` 和本地 journal 查状态。队列持有文件锁，校验计划、依赖及结果摘要，只跳过通过校验的已完成作业。每个任务单独监测可用内存、压力、交换量、磁盘和响应时间。保持原工作路径、代码与输入不变，安全退出后从未完成阶段恢复。这里支持作业间续跑。任务内部的半成品会阻止自动覆盖，不能把它当作已完成的优化器步骤。

仅在多轮锁定作业被资源保护中止、尚无任何预测文件且人工确认无其他任务执行时，可以运行 `.venv/bin/python -m research.phase_t2.recover "$RUN" "$JOB"`。它隔离旧收据、核对程序与模型、等待资源恢复。成功后再运行 locked。已有预测的情况须保留现场并重新判断评测有效性。

诊断只接受有限动作，RTL 仅接受受限表达式。[修改过程评分](edits.py)需要调用方按任务维护历史集合。所有清单、路径和模型必须来自可信本地资产。不要把任意生成的 HDL 直接交给仿真器。公开复算无需执行 HDL。
