# 可组合生产与成本研究

本阶段研究新增工程资源、组件组合和工业准入成本如何共同扩大任务生产范围。历史任务及准入不因新代码自动继承。

当前完成[共享寄存器构建对照](shared-register-build-v1/manifest.json)：两份契约、17 份正反对照，在相同源码和输入下比较独立与共享编译。结果支持受限成本优化的可行性，尚未授予新任务或运行准入。机制、实测成本和限制见[研究说明](../../docs/shared-register-build.md)。

[AHB→APB 两份候选的功能对照](ahb-conversion-controls-v1/manifest.json)进一步验证新的协议关系。32 次工业运行包括两种合法采样结构、适用缺陷和初始模板；来源匹配任务准入与 Agent 求解尚未完成。独立质量挑战已确认固定错误地址导致漏检；该域保持未准入，修正与同源码复验先于扩大生产，详见[研究说明](../../docs/ahb-conversion-production.md)。

AHB 主动角色的[独立正反对照](ahb-master-role-v1/qualification.json)与[复现说明](../../verification_components/ahb_master_v1/README.md)验证了新的有限资源角色，尚未增加任务准入。
