# README 架构图

架构、任务族、研究对照和验收依据图均为可维护的静态源文件，与首页章节对应，手工设计节点、层级、连线及留白。统一 760 单位宽度、圆角和低饱和度颜色：蓝色用于核心架构、任务及奖励，绿色用于执行与工具交互，灰色用于控制和基础设施，琥珀色用于错误对照。虚线表示独立作用域或尚未接入的关系，以图中标签为准。

SVG 内含系统深色偏好样式，不支持时仍可使用浅色画布；不依赖脚本、外链字体或第三方图片服务。每张图保留 title / desc 与 README 替代文本。后续更新时同步核对图中的能力与状态，不将计划画成已实现，不修改冻结实验或任务契约。

新图与文档的叙事、图形语义、配色数值及渲染验收见[文档设计规范](../documentation-guidelines.md)。复用现有样式，不机械复制布局；此目录保存图源，临时预览留在本地。

[同契约修复对照](phase-t1-transfer.svg)展示[训练研究](../phase-t1-training.md)的实测值。两种初稿上的三种子配对可由[公开表](../../experiments/phase-t1/README.md)复算。

新增 [reward-distribution.svg](reward-distribution.svg) 用于说明二值奖励的组内差异，数据为明确标注的示意，不是实测分布；其绿色和灰色单元分别表示 1 和 0，数字标签同时承担含义。实际成功率仍以研究报告为准。

[task-family-production.svg](task-family-production.svg) 用于解释有限任务族从契约特化、候选检查、工业准入到真实求解的责任边界。它复用同一配色与字体；上排从左向右生产候选，下排从右向左经过检查与门禁，底部才启动模型求解。通过证据绑定源码与工具链，不能由生成器自授。

[queue-lifecycle-obligations.svg](queue-lifecycle-obligations.svg) 表达队列契约中的接受、APB 完成和响应退休三个事件，以及两条独立账目检查路径。图中是契约示意，不是实测波形；数量不一致与候选违例分别对应不可判定和功能失败。

[composed-route-retirement.svg](composed-route-retirement.svg) 表达路由与队列组合中的两条执行路径：映射请求访问选中 APB 目标，未映射请求形成 DECERR；两者都保持名额直到 AXI 响应退休。区域包含关系表示未退休生命周期，图为契约示意。

[verification-budget.svg](verification-budget.svg) 表达测试额度对照的固定条件、Agent 自主验证决策与提交后的评分边界。它是实验设计图，不是成功率或模型内部推理示意。


## 不同验收依据

[verification-bases.svg](verification-bases.svg)表达三类有限工程交付在提交冻结后的不同判据：UART 的工业解码与周期模型、激励任务的合法／错误设计区分、RTL 修复的独立参考等价。并排区域表示责任不同，不表示证明强度相同。对应[研究报告](../verification-resources-tasks.md)中的实际验收与限制；沿用蓝／绿／灰／琥珀的角色语义。

## 当前整体架构

[task-production-architecture.svg](task-production-architecture.svg) 表达当前有限生产系统的三个职责：工业资源与契约产生候选，实例工业对照及匹配运行资格共同形成任务池；Agent 受控求解并独立评分，数据策略反向指导生产。虚线反馈是研究选择，不是参数更新；在线采集与 RL Trainer 尚未接入。原 [project-architecture.svg](project-architecture.svg) 保留为早期单任务闭环图。

## 图形的适用范围

整体架构中的 Task 使用“初始材料”，涵盖 RTL 和结构化激励。九动作工具图、桥接验证器图及 001–004 演进图仍以 X2P 为范围，不代表其他有限工程任务自动继承同一权限或 Scoreboard。首轮三类有限交付的差异由 verification-bases.svg 说明；奖励边界图表达公共控制原则，具体验收输入和分类仍由任务契约规定。

[返回首页](../../README.md)

[checker-task-boundary.svg](checker-task-boundary.svg) 将候选检查器和可信比较器分开：相同事件输入候选与独立模型，逐周期核对误报／漏报。它表达 Checker 任务的评分边界，不表示验证器已被形式证明完备。

[i2c-word-boundary.svg](i2c-word-boundary.svg) 用两个事务区域说明残余半字不能跨 STOP；数值为契约示意，不是实际波形。对应 [I²C 任务研究](../i2c-sink-evaluation.md)。

[functional-structural-acceptance.svg](functional-structural-acceptance.svg) 将综合修复的功能判据与结构判据分成两个区域：独立整数模型、独立参考等价、综合结构以及自身网表等价分别承担不同职责。四项都是必要条件，图不表示执行并行，也不赋予教学库 PPA 奖励。见[任务解释](../tasks/bitfold-synthesis-repair.md)。

- [native-delivery.svg](native-delivery.svg)：区分原始提案、实际执行、SDK 结果与后续模型请求曝光；提交后终局及保留评估另行执行。对应[原生交付研究](../native-tool-delivery-evaluation.md)。

- [register-checker-boundary.svg](register-checker-boundary.svg)：寄存器事件源、候选检查器与独立逐位状态模型；对应[寄存器任务研究](../register-checker-evaluation.md)。

- [swd-read-boundary.svg](swd-read-boundary.svg)：SWD主机／目标分段交接驱动权，以及VIP接收与独立引脚检查的职责。对应[有限SWD研究](../swd-read-evaluation.md)，不表示完整DP实现。

- [功能优先的结构优化](function-first-optimization.svg)：四类前置检查与资源判定边界，对应[实际研究](../bitfold-optimization-evaluation.md)。颜色沿用可信工具／任务语义，不将较小结构直接画作正确结果。

- [AHB 转换检查职责](ahb-conversion-checks.svg)：AHB 主端、候选桥、APB 从端与独立接口账本；对应[候选生产研究](../ahb-conversion-production.md)。图不表示已通过任务池运行准入。
- [同一偏移与独立目标](ahb-target-identity.svg)展示双目标地址换算、选中响应和分目标核对，见[多目标组合实验](../ahb-router-controls.md)。

- [历史失败到修复交付](historical-repair-boundary.svg)：历史公开错误见证、受控求解与独立新评分的边界；对应[生产及实际机制验收](../historical-repair-production.md)。图不把确定性 SDK 正对照描述为模型修复。

[五次独立求解](rollout-calibration.svg)把未提交留在原来的启动位置。每行对应[条件表](../../experiments/rollout-calibration-v1/results/map.json)中的一个任务，方格依次对应五个试次，蓝条按每秒 0.32 个绘图单位编码累计执行时间。颜色与符号同时表示结果。
