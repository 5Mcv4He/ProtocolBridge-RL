# 可组合生产与成本研究

本阶段研究新增工程资源、组件组合和工业准入成本如何共同扩大任务生产范围。历史任务及准入不因新代码自动继承。

当前完成[共享寄存器构建对照](shared-register-build-v1/manifest.json)：两份契约、17 份正反对照，在相同源码和输入下比较独立与共享编译。结果支持受限成本优化的可行性，尚未授予新任务或运行准入。机制、实测成本和限制见[研究说明](../../docs/shared-register-build.md)。

[AHB→APB 修订版功能对照](ahb-conversion-controls-v2/manifest.json)包含两份契约、34 次正反对照，以及同源码漏检复验和可信响应故障检查。旧版 [32 次对照与真实漏检](ahb-conversion-controls-v1/manifest.json)保持冻结：固定错误地址曾放过忽略 PSLVERR 的实现。当前改为同地址的成功／失败读写，实测拒绝同一错误源码；完整任务与运行准入仍待完成，详见[研究说明](../../docs/ahb-conversion-production.md)。

AHB 主动角色的[独立正反对照](ahb-master-role-v1/qualification.json)与[复现说明](../../verification_components/ahb_master_v1/README.md)验证了新的有限资源角色，尚未增加任务准入。
