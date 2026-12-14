# 查找任务、轨迹与可判定结果

要查某个工程对象是否测过，从 [tasks.csv](tasks.csv) 的 `task_id` 开始。要判断模型在哪里犯错，继续查 [map.json](map.json) 的 `conditions`，再沿 `trials` 找到 [behavior.json](behavior.json) 和[各阶段轨迹](../README.md)。读者可从[综合报告](../../../docs/rollout-calibration-report.md)理解研究问题和结论。

例如，`a2p_byte_offset_v1` 是基础身份，本轮的 `repair_a2p_byte_offset_address_v1` 从过去公开失败的源码开始。两个身份的对应关系记录于[试次计划](../D1-plan.json)。不能把这次修复的零奖励当作一次新的空模板实现失败。

## 读表时需要区分什么

- [库存起点](../baseline.json)保存领域、角色、能力、参数、规格摘要、起点、评分版本和历史条件。CSV 的 `historical_*` 是历史记录计数，含仅有摘要的记录和不同条件。当前重测不更改这些记录。`initial_sha256` 指基础材料，修复条件以其计划中的实际起点为准。
- `status` 按[当前资格快照](../pool-v10.json)与实际运行证据更新。`pool_open` 有池入口，`quality_hold` 暂停，`native_exercised` 有专用原生实跑，`source_only` 仅核对来源，`needs_recovery` 尚需核对原冻结入口。
- `slots` 包括未启动计划。用 `new` 看实际收到模型回复的试次。零次表示本轮未执行，不能读作失败。`audited` 是完整轨迹数，`valid_audited` 只计有效的已审查提交。`one / zero / null` 按实际启动计，含一个 `research_only` 的 null。`no_submit` 是未提交子集。计数不用于合并异质条件的成功率。
- [行为表](behavior.json)的 `changed_after` 只说明收到失败后出现不同字节，`rechecked` 指首次相关变化之后是否再次测到这份字节，并不判断错误已经修复。核实具体机制时见[个案复核](review.json)。[组合桥独立记录](../reset-review.json)未进入该表。
- [成本](costs.json)只从保留侧读取成本投影，不用结论筛选样本。每个批次的 `independent.json` 另存独立评估。原始日志和输入留在可信工作区。[封存摘要](closure.json)提供相对时间、文件计数及原结果指纹，公共导出不能替代原始记录复验。

## 从公开证据重新生成

在本版仓库根目录执行，输出位置须尚不存在。下列计算检查已发布材料的哈希、轨迹身份、费用投影及结果关联，不启动模型或工业仿真。

```bash
python3 -m research.calibration_release calibration-rebuilt \
  --waves first-six reset finite repair checkers serial restored bitfold stimulus parity extension priorities depth population assembly registers full-sink \
  --blocks A1 A2 A3 A3b A4 B1 D1 C1 C2 B2 B3 C3 B4 C4 E1 E2 E3 E4 E5 F1 F2 F3 G1 G2
python3 -m unittest research.test_calibration_release
```

测试比较重新生成的四份结果、人工复核集合、停止条件和图中五次判定。复核标签与原始封存摘要不由统计程序推断。需要重新求解时应另建计划，重新确认[执行条件](../../../docs/material-task-consumer.md)与[历史入口](../../../docs/task-catalog.md)，使用新会话和独立工作区。
