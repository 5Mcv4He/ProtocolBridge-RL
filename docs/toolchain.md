# 工具与验证能力：哪些已具备，哪些需要补齐

本页解释工具用途与当前能力。历史 v3 的工具版本保持在原证据中；新实验以各自的 toolchain、freeze 和实际执行记录为准。[综合工具接口](synthesis-tools.md)中的自身网表等价独立于 X2P 功能 Reward；后续[独立参考修复任务](verification-resources-tasks.md)则使用 Formality 作为专用功能验收，两种比较关系不可混用。

[项目入口](../README.md) · [功能与场景计划](verification-plan.md)

当前任务级协议资源覆盖 AMBA、UART、I²C、RFFE、SWD 的已声明有限角色，不是整套协议的完整符合性证明。新增主动 APB Master 已由[实际角色探针](../verification_components/apb_master_v1/README.md)确认，并用于[寄存器生成域](register-family-runtime.md)。新生成路由与组合实际采用 VCS O-2018.09-SP2、AMBA VIP R-2020.12，运行横幅为 UVM 1.1d.Synopsys；历史 UVM 1.2 证据保持原范围。详见[生产证据](task-space-production.md)。

| 能力 | 具体含义 | 工具／条件 |
|---|---|---|
| 定向扫描 | 直连与复用下的先前寄存器读回 | [指令与数据对照](../experiments/phase-iv/README.md#扫描测试中的串行读回)，不含完整激活流程 |
| 并行显示 | 主动与被动事务比较、双端像素引脚观测 | [位翻转与同步对照](../experiments/phase-iv/README.md#显示事务匹配能证明像素接线正确吗)，事务匹配无法保证全部物理位一致 |
| 四线串行音频 | 双向收发、时隙与声道对齐 | [四次 VCS 运行与独立解码](../experiments/phase-iv/README.md)，有限采样证据，不代表完整协议准入 |
| LIN 三节点总线 | 引脚解码、发送方与多端记录核对 | [单次 VCS 观测与离线挑战](../experiments/phase-iii/README.md#lin-事务记录与线上帧数)，串行前端未取得任务准入。[LIN 外设控制](../experiments/phase-iii/README.md#从总线事件到外设状态)在解码后独立验收 |
| 理想线路与接收器逻辑 | HSPICE 测单调充电，Icarus 与解析模型检查采样后的状态决策 | [精度边界、错误对照和求解](../experiments/phase-iii/README.md)，仅限给定离散域 |
| 工业 VIP 仿真 | 在具体激励下检查协议、事务与时序 | 历史 v3：VCS V-2023.12-SP2；后续任务实测：VCS-MX O-2018.09-SP2、AMBA SVT R-2020.12、UVM 1.2 |
| UART 发送器功能验收 | 工业 Monitor 解码与独立周期模型共同检查帧、输入锁存及 ready；范围仅 8N1／8E1 固定速率发送 | UART VIP R-2020.12、VCS O-2018.09-SP2；[当前修订 5 的 32 项准入检查](../experiments/task-production-v2/uart-quality-v5.json) |
| 串行接收断言 | UART 主动驱动与自建接收器，SPMI 扩展写的被动引脚采样及收发记录核对。模型交付断言体，VCS 在解码边界独立检查触发、误报与漏报 | [实测范围与门禁](../experiments/activity-v3/README.md#从真实引脚到一条可执行断言)。未验证 SPMI 设备实现 |
| SWD 双向换向 | 实测 48 次主机读取，独立观察引脚和目标驱动使能。受控错误分别提前驱动和延迟释放 | [采集、断言与工具交付](../experiments/activity-v4/README.md#总线已经交还了吗)。此项断言修复尚未开展模型求解 |
| SPMI 扩展读写 | 逐笔检查引脚、发送与接收记录，VCS 回放时检验目标与字节位置、读前状态及误报漏报 | [读回门禁](../experiments/activity-v3/scoreboard.json)与[交互验收](../experiments/activity-v3/scoreboard-sdk.json)，尚无模型试次 |
| Agent 在执行后端内运行 | DSH Runtime、SDK 和 API 请求发生在隔离的 Linux 运行环境内 | SDK/Runtime 0.2.2rc2 已有真实试次；OS、Python 与客户端身份以各批次冻结记录为准，历史用户态配置不是任务要求 |
| Agent OS 隔离 | 限制求解进程能访问的文件、进程和权限 | 使用独立低权限 UID、chroot、mount/PID/IPC namespace、no_new_privs；已做负向访问探针 |
| 私有测试 | 具体输入不进入求解工作区，提交后由外部控制器调用 | 需要独立存放输入、冻结版本及受控反馈；不需要另买 EDA 工具 |
| 事务中复位 | 在请求半包、APB Setup/等待、AXI 响应背压阶段取消并恢复 | 需要激励、VIP 取消通知处理和复位感知 Scoreboard；用现有 VCS/VIP 实现 |
| 计划内覆盖闭合 | 每个需求有检查器，必要场景／交叉 bin 实际命中，缺口有解释 | 主要是验证工程；不等于穷尽所有状态或代码覆盖 100% |
| RTL 综合 | 将 RTL 转换为逻辑网表，检查可综合性与结构 | Design Compiler O-2018.06-SP1 已实际综合；受控 synth_check 与验收范围见[新报告](synthesis-tools-evaluation.md) |
| 形式属性验证 | 在明确的环境假设下证明性质，或得到反例 | 当前未验收 VC Formal FPV；尚无队列容量／仲裁属性证明 |
| 形式等价检查 | 比较 RTL 与综合网表等两个设计是否等价 | Formality O-2018.06-SP1：已验收自身网表等价与独立参考累加器修复；后者另有[15 项准入检查](../experiments/verification-resources-v1/independent-reference-quality.json)，二者均不同于 FPV |

## 工具版本与测量边界

新工具无需与历史 VCS 精确同版本；应使用实际正反例验收，而不是凭可执行文件、帮助输出或许可条目推断能力。DC、Formality、PrimeTime PX 的已发布流程证据使用 O-2018.06-SP1。这些特定流程证据不等于重新核验全部安装能力；首轮能力映射见[资源任务报告](verification-resources-tasks.md)，新 Checker、状态寄存器和 RFFE 活动层见[后续生产报告](task-production-stage-v2.md)。安装及许可配置由环境管理员维护，不是 Task 的组成部分。

PrimeTime 使用 `pt_shell` 的 averaged PX 流程。当前 `class.db` 是教学库：阈值与功耗表不完整，DBR-207 保留在记录中，internal/leakage 为零不代表真实功耗为零。面积、时序和功耗只作流程验证或固定条件下的相对测量，不进入现有功能奖励。Library Compiler 可作为未来换用经过验收的工艺库的准备路径；当前没有正式物理优化任务。

TetraMAX 已用于[组合电路制造测试对照](../experiments/phase-iv/README.md)，独立核对无故障响应与引脚故障检出数。模型向量使用开放仿真器逐位检查。

SpyGlass、ICC2 等未接入当前已验收的 Agent 工具配置或奖励。程序、介质或授权条目的存在不能替代功能验收。

## 隔离与证明的边界

Agent 的隔离探针已确认低权限 UID、进程命名空间、不可见宿主 home／评分器目录、不可改写 worker 程序、无有效 capabilities、禁止提权。网络仍用于调用模型服务；这不是完整的网络沙箱。历史文本worker共用该低权限UID和根文件系统，未隔离试次目录；新原生worker已验收独立工作／临时目录和PID／IPC命名空间，但仍共用UID与网络命名空间，不能称为完整恶意多租户隔离。详见[原生交付验收](native-tool-delivery-evaluation.md)。文件读取动作受当前试次的材料白名单限制；支持 observe 等动作的 X2P 配置另经受控接口查询公开实验，不能任意读取日志或可信目录。有限任务的已发布配置仅开放 read/edit/test/submit。

候选 RTL 另有受限语法检查和执行超时。当前不能把这些描述为已完成恶意编译器输入审计或所有形式的沙箱逃逸防护。

形式验证也不是“装好工具就证明正确”。必须逐条报告 proven、failed、bounded、inconclusive，说明输入假设和覆盖／非空性；综合通过也不证明协议功能正确。这些能力可以补齐，但各自需要真实运行证据。

新增 FIFO Checker 使用 VCS O-2018.09-SP2 与独立事件模型；状态寄存器使用同版 VCS 及 Formality O-2018.06-SP1，不使用工艺 PPA 奖励。此前 RFFE R-2020.12 / UVM 1.1d 的读写例程有一次实际读回比较，当时仅达到厂商例程层；[能力与证据范围](task-production-stage-v2.md#验证资源扩大到了哪一层)不将它列为任务后端。

I²C 写入任务另以 VCS O-2018.09-SP2、VIP R-2020.12、UVM 1.1d 完成自建对象、32 项正反对照与两条真实求解；实际版本见[清单](../experiments/i2c-sink-v1/toolchain.json)，支持范围见[有限任务指南](tasks/i2c-write-sink.md)。[该阶段能力映射](../experiments/i2c-sink-v1/capability-map.json)逐项绑定证据；UART 修订 5 当前有正反对照，但尚无该修订的新模型校准。该记录不改变 AMBA、UART 或历史 UTM 版本。

新增 RFFE 与 I²C 补全使用 VIP R-2020.12／UVM 1.1d；综合修复使用 DC 与 Formality O-2018.06-SP1。版本来自本阶段实际日志头，[清单](../experiments/task-production-v3/toolchain.json)与[任务解释](tasks/bitfold-synthesis-repair.md)分开记录功能等价和自身网表等价。教学库只用于明确结构条件，没有 PPA 奖励。

[此前能力映射](../experiments/task-production-v3/capability-map.json)把 RFFE、综合修复、Checker 扩展与 I²C 补全的门禁和真实模型轨迹分别绑定到具体任务；未采样的同族实例不会自动获得模型结论。该阶段SPMI／SWD只有例程证据。SWD后续已形成[有限读响应任务](swd-read-evaluation.md)：VCS O-2018.09-SP2、VIP R-2020.12、UVM 1.1d，19项工业门禁及一条真实失败轨迹，见[增量映射](../experiments/swd-read-v1/capability-map.json)。SWD 的有限读响应不涵盖完整 DP。SPMI 后续取得[有限引脚观测和回放证据](../experiments/activity-v3/README.md)。

[固定流程结构优化](bitfold-optimization-evaluation.md)进一步把DC映射实例数作为受限工程条件，前提是完整功能、独立参考与自身网表等价均通过。15项门禁和一条真实失败试次绑定[新能力映射](../experiments/bitfold-optimization-v1/capability-map.json)；不是面积、时序或功耗奖励，也不改变此前物理流程的能力状态。
