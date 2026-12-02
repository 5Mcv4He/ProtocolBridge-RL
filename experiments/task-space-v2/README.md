# 可组合生产与成本研究

本阶段研究新增工程资源、组件组合和工业准入成本如何共同扩大任务生产范围。历史任务及准入不因新代码自动继承。

当前完成[共享寄存器构建对照](shared-register-build-v1/manifest.json)：两份契约、17 份正反对照，在相同源码和输入下比较独立与共享编译。结果支持受限成本优化的可行性，尚未授予新任务或运行准入。机制、实测成本和限制见[研究说明](../../docs/shared-register-build.md)。

[AHB→APB 当前功能对照](ahb-conversion-controls-v3/manifest.json)包含两份契约、40 次正反对照，并补充已完成外部写入与未退休 AHB 响应之间的复位边界。旧版 [32 次对照与真实漏检](ahb-conversion-controls-v1/manifest.json)和[响应解耦后的 34 次对照](ahb-conversion-controls-v2/manifest.json)保持冻结；后者包含同源码复验及可信响应故障检查。完整任务与运行准入仍待完成，详见[研究说明](../../docs/ahb-conversion-production.md)。

AHB 主动角色的[独立正反对照](ahb-master-role-v1/qualification.json)与[复现说明](../../verification_components/ahb_master_v1/README.md)验证了新的有限资源角色，尚未增加任务准入。

[独立候选评分与 Session 验收](ahb-independent-grade-v1/manifest.json)另行完成 11 项评分检查和 15 项运行适配检查，保留实际源码、输入与结果身份。新评分按公开、终局和保留用途分别执行，不能把控制银行的结果直接作为候选奖励。七项离线审计挑战全部被拒绝；无模型调用，尚未授予任务池准入。[判据、成本与复现](../../docs/ahb-independent-grading.md)解释当前可复用范围。

[当前评分义务下的实例准入](ahb-instance-admission-v1/manifest.json)另行执行两份完整控制银行，共 40 次仿真；14 项与独立编译路径重合的源码／输入／场景投影一致。两份实例取得分层准入，但统一任务池消费和模型求解尚待接入。两个构建路径的完整执行清单不同，当前不报告等工作量加速比。
