# 跨实例 AHB 对照构建

本组件研究如何减少任务准入中的重复编译：把多个**规范生成且可信的控制集合**装配成同一个构建，每次运行仍只选择一个实例和一个实现，使用该实例自己的完整输入和检查。

它不接受任意 Agent 提交，不复用评分结果，也不直接授予任务准入。原 AHB Spec、生成器、功能判据及实例准入入口保持不变。

- `materialize.py`：核对完整规范包，装配原字节控制源码和受限选择器；只调整检查器数组容量和初始化选择，保留实际请求数。
- `compare.py`：运行逐实例构建和跨实例构建的相同工作负载，核对实际判定、活动、源码、输入与工具版本；另执行非法选择检查。
- `production.py` / `job.py`：冻结 2–4 实例生产、启动一次并恢复同一作业；新[实例准入器](../../environment/ahb_banked_admission_v1.py)独立重放归档与完整对照。
- [四份实例的实际准入与消费](../../docs/ahb-banked-production.md)：新收据、实际 SDK 验收和当前任务池。
- [研究结果与边界](../../docs/ahb-cross-instance-build.md)：实际工作量、成本、复核和下一步。

使用合法 EDA 配置、私有输入与冻结计划，在 Linux 工具环境运行：

```bash
python3 -m verification_components.ahb_shared_v1.compare \
  run PLAN.json OUTPUT --config CONFIG.json

# 具有原始材料与归档时，离线核对；不调用 EDA。
python3 -m verification_components.ahb_shared_v1.compare audit PLAN.json OUTPUT
python3 -m unittest tests.test_ahb_cross_instance_build -v
```

计划绑定完整源码闭包、规范包与输入哈希，并指定执行顺序及边界时间预算。装配器接受 2–4 个实例；方法对照实际验证两个实例；后续生产已实际执行四个实例，更多成员不在当前范围。配置和商业工具内容不属于公开任务包。
