# 从已有实验查找工程缺口

一份能正确排队的电路和一个能检出队列错误的记分板，需要交付不同文件，也需要不同的证据。模型在其中一项成功，并不能填补另一项的空白。

[冻结清单](original.jsonl)保留 [IV.6 联合台账](../phase-iv6/consolidation.md)的 91 项工程要求。每行给出原判定条件、历史统计、当前入口证据和按需求编号登记的问题。同一要求可以同时缺第二个来源和另一种交付形式。32 项未观察到的需求也标有待建设标记，不能按标记数累计任务。

先按[原台账说明](../phase-iv6/README.md#一次重建全部已发布面板)得到 `latest`。在仓库根目录执行以下命令可验证起始分母。命令不会运行模型。

~~~sh
python3 -m research.phase_v.intake latest intake.jsonl
cmp intake.jsonl experiments/phase-v/original.jsonl
python3 -m unittest discover -s tests -p 'test_intake_v.py'
~~~

`binary_equal_group` 仅汇总具有二值观测且有来源关联的组，每组权重相等。`omit_one_group_range` 逐次去掉一组，用于判断对来源构成的敏感性。少于两组时不计算。工业证据链接包括复核和抽查，不能据此认定所有提交都接受了工业终评。

## 谁拥有正在等待的响应

当队列已满，读走一条旧数据的同一拍还能接收新数据吗？[队列契约](../../task_families/transaction_paths/design.py)要求可以，并且先返回旧队头。换成两个客户共享的下游设备，还必须保存每个请求的客户和标签。即使请求引脚已改变，停顿的回复仍属于原客户。

两个对象都用三项缓存。队列分别支持空队列直通和先存后取，共享设备分别采用固定优先和轮转仲裁。每份契约都可交付实际电路或逐拍记分板。记分板要根据输入独立推算正确状态，即使被观察电路给出了错误的握手信号。每种交付有空模块、带存储部件的骨架、两种单错稿和一份双错稿，共 40 个研究配置。四份契约共享生成器和存储部件，不能作为四个独立来源。

在仓库根目录用 Python 3.11 以上版本列出配置和生成起点。在 PATH 提供 Icarus Verilog 13 及 vvp，或为仿真命令加上指向安装根目录的 `--prefix`。先对错误起点运行，预期看到首个引脚反例。修改文件后可再次评分。

~~~sh
python3 -m research.phase_v.channels list
python3 -m research.phase_v.channels start --task queue_stored_design_v1 --origin accept --out work
python3 -m research.phase_v.channels evaluate --task queue_stored_design_v1 --origin accept --src work/target.sv
python3 -m research.phase_v.channels controls
~~~

[开放检查](paths-open.jsonl)覆盖公开、终局与保留三组输入。每组分别验证环形存储和移位存储，并挑战满时拒收、回绕丢序、两者叠加，以及记分板始终报警或从不报警。[工业对照](paths-vcs.jsonl)记录 VCS 对相同 48 个终局用例的观测。重建命令重新执行 144 次开放仿真，按源码、向量和测试台摘要核对工业回执。独立功能判断来自[软件队列模型](../../task_families/transaction_paths/score.py)，跨工具一致仅说明这些输入下的执行一致。

仅向求解器提供生成的两个文件和公开测试反馈。终局有限向量全通过记 1，编译错误或引脚反例记 0，源文件超出约定子集或未提交时无二值结果。基础设施异常中止并复核。该检查不能证明任意长序列正确或保证可综合性。保留测试不参与反馈。这里的工业数据只覆盖对照稿。

## 首批提交能否通过另一组检查

DeepSeek 在上述 40 个配置上各启动一次，39 份提交获得二值结果，26 份通过，13 份引脚不符。另一次达到动作上限，未提交。全启动成功率为 26/40，二值判定成功率为 26/39。设计与记分板分别通过 15/20 和 11/20。同一初稿只有一次观察，两类电路还共享存储逻辑，不能据此断言验证工作普遍更难。

[复验记录](path-review.jsonl)逐份绑定提交文件。除了重跑原终局输入，还从手工推导的序列检查复位、清空、满时交换、连续标签及回复停顿。两种检查在这 39 份文件上的通过与失败分类一致。13 份失败中，6 份在第一拍已经出错。比如 `paths-cal1-00` 在时钟沿才更新报警，采样时仍未定义。另一份 `paths-cal1-14` 已能完成满时交换，却在清空当拍显示了旧占用量。只看首个修复动作容易漏掉这类错误。

先导四次和后续 36 次共用同一评分口径。先导交互结束后，复验回调重复传入评分对象，导致归档中止。修正后直接用原文件和原请求完成复验及封存，没有补抽。服务返回标识为 `deepseek-flash`，无法确认权重快照。303 个响应共 1,225,489 个 Token，含 1,025,024 个缓存命中 Token。按项目高峰费率估算约 1.14 元，实扣不从轨迹推算。8 条完整修复链与 11 份未经同版本公开测试的终稿分别计数。

从[批次索引](calibration/paths-4.jsonl)离线重建逐次记录及统计，或用 Icarus 重跑 39 份真实交付。输出位置须不存在。

~~~sh
python3 -m research.phase_v.calibration results
python3 -m research.phase_v.path_review review.jsonl
cmp review.jsonl experiments/phase-v/path-review.jsonl
~~~

## 将缓存检查迁移到外设

发送器有一个等待槽和一个发送中的帧。取旧字节启动一帧时允许同时压入下一个字节，暂停位时钟时不能移位。寄存器接口则需要在等待期间保存地址与字节选通，区分完成当拍写入和延后一拍写入。这两个[外设](../../task_families/clocked_services/design.py)复用前面的接口生成、逐拍观测和评分机制。位序列和寄存器更新由[独立事件模型](../../task_families/clocked_services/score.py)推算。

运行 `python3 -m research.phase_v.services_entry list` 查询 40 个起点。起点生成和评分参数与前节相同。四份行为契约均有两种合法实现，错误挑战覆盖错误捕获、提前释放及二者叠加。记分板另测固定报警。检查要求反例出现在预期时刻。可用 `python3 -m research.phase_v.services_entry controls` 重跑[开放检查](services-open.jsonl)并核对[工业对照](services-vcs.jsonl)。寄存器接口允许取消，不能据此声称覆盖完整 APB 协议。UART 采用每次使能消耗一位的同步模型，尚未验证模拟采样或时钟偏差。

## 同一份工程起点重复三次

上述两个系列的[完整校准](calibration)包含前面的 40 次，每个配置独立运行三次。前两组索引是累计前缀，不能相加。统计只读 [队列与回复](calibration/paths-12.jsonl)及[外设](calibration/services-12.jsonl)两个完整索引。每次均使用四种工具、16 次动作及请求上限、3 次公开测试、类别反馈和独立终评。

| 任务 | 启动 | 正确交付 |
| --- | ---: | ---: |
| 三项缓存 | 60 | 37 |
| 回复归属 | 60 | 32 |
| 串行缓存 | 60 | 37 |
| 寄存器接口 | 60 | 45 |

240 次中 232 次提交并取得二值结果，151 次通过，81 次失败。其余 8 次达到动作上限未提交。全启动成功率 62.92%，二值结果成功率 65.09%。35 次形成完整修复链，62 份终稿未经同版本公开测试。1,787 个模型响应共 6,684,752 个 Token，缓存命中 5,619,830 个，按相同口径估算约 6.05 元。费用估计不含工业软件和设备成本。

55 个配置既有成功也有确认失败，21 个三次都通过。按配置等权、不放回选择三次中任一次，至少交付一次正确答案的概率均值为 62.92%。保留全部三次机会后，77/80 个配置至少通过一次。后者需要知道哪次正确，不是模型能自行选中正确文件的概率。

按原始要求重新匹配，未出现对应观测的需求由 32 降至 27，只有历史记录且缺少当前入口证据的需求由 9 降至 4。保守隔离中，同一批生成组件、同一历史任务族以及各次修改中相同的文件都会连在一起。新实验将若干旧组相连，组数从 29 降至 26，最大组由 6,694/12,769 变为 7,034/13,009。任务覆盖增加，独立来源并未同步增加。另有 451 条历史记录未纳入此来源图。未经独立审核，不能把成功稿直接用作训练示范。

先依照[联合重建说明](../phase-iv6/README.md#一次重建全部已发布面板)准备同一目录下的 `combined`、`study`、`released` 和 `latest`。从仓库根目录执行以下命令。第二条命令的结果目录含逐项需求变化、追加试次、分组明细和总数。前缀复算保持不变。

~~~sh
python3 -m research.phase_v.history . latest/ledger.jsonl versions.jsonl
python3 -m research.phase_v.consolidate latest/ledger.jsonl versions.jsonl rebuilt
cmp rebuilt/results.jsonl experiments/phase-v/calibration-results.jsonl
~~~

历史台账中的编辑字段有两种口径。逐次比较重写前后的字节摘要，1,034 条记录把内容未变的写入也计为编辑，520 条只统计有变化的写入，11,213 条两者相同，另有两条原字段未知。来源索引记录所有已执行的写入，保留旧口径。

## 从交付文件进入研究环境

通过统一的[研究入口](../../research/phase_v/workbench.py)列举任务，按输出中的 `config` 选择一个起点。交给模型的工作目录只含规格和交付文件。私有环境保留控制库、评分器、历史轨迹和其余材料。完整仓库适合离线复验，不适合直接挂载到求解器中。

~~~sh
python3 -m research.phase_v.workbench list --bank properties
python3 -m research.phase_v.workbench start --task byte_walk_wait_address_property_v1 --origin phase --out example
python3 -m research.phase_v.workbench evaluate --task byte_walk_wait_address_property_v1 --origin phase --src example/property.sv --out verdict
~~~

最后一条先检查未修复的初稿。初稿在错误的时钟周期检查地址保持，预期奖励为 0。每次评分写入新目录，核对输入摘要并独立重跑候选。Python 调用方可以从 `inventory()` 选一行，用 `bind(row, directory, prefix)` 获得与四动作运行环境兼容的任务、公开文件、评分器与复验函数。仅将公开文件及公开测试反馈传给模型。终局与保留评分由受信执行端调用。

| 研究库 | 交付要求 | 复验依据 |
| --- | --- | --- |
| `paths`、`services` | 缓存、仲裁和外设的设计或记分板 | [首轮实验与手工推导序列](#首批提交能否通过另一组检查) |
| `bridges` | AHB 分阶段地址与数据、分离写通道配对、双目标路由。六份契约各有两种交付和五种起点 | [逐拍模型](../../task_families/bridge_lifetimes/score.py)、[216 次开放检查](bridges-open.jsonl)、[72 次 VCS 对照](bridges-vcs.jsonl) |
| `properties` | 十个引脚义务各有空白起点、时序、触发和检查错误三种初稿 | [有限断言语法](../../task_families/event_properties/verify.py)、[十组工业核对](properties-vcs.jsonl) |
| `repair` | 首批 13 份实际失败稿各提供普通和补充采样提示两组，保留原试次关联 | [原稿重新评分](parent-check.jsonl)，[起点与干预](../../research/phase_v/repairs.py) |

桥接任务是明确限定接口和响应时序的局部工程模型，与原始工业 VIP 验收分开。两种合法编码共享转移规则，独立检查使用事务记录。举例来说，未选中的外设先就绪时，即便内部提前退出了等待，首个可见差异也可能在下一拍才出现。门禁要求检查引脚首次不符的时刻。

断言只支持四个布尔信号和当拍或下一拍蕴含。开放终评枚举 256 种连续采样组合，分别比较触发覆盖和错误报告时刻，拒绝永不触发的空洞解。语法越界无二值奖励。保留序列只更换时间排列，不能作为独立语义留出。每个工业作业同时仿真两条合法断言和四条错误断言，逐拍核对 VCS 的触发与失败事件。回执通过表示解释器与仿真一致，包含被正确识别的错误断言。这些义务有的使用已经解码的信号，不能代替完整协议接收器或物理电源验证。

## 复用固定对照的成本

在相同的外设终局向量下，[逐份编译](services-vcs.jsonl)的 48 个 VCS 作业累计编译 58.29 秒、仿真 15.48 秒。[分组版本](services-packed.jsonl)保留每个实例独立的首个反例，八个作业分别累计 9.87 秒和 2.53 秒。两条执行路径的观测全部一致。这是一次固定控制库对照，计时不含调度和通信，无多次重复计时，不能推算端到端求解加速比。每份模型提交仍单独评分。

### 一份被公开样本漏掉的错误断言

写入有效且选中字节时，如果硬件同时置位，软件清除不能真正生效。一份模型交付却把检查推迟了一拍，还写反了置位的条件。它通过了全部 24 个公开样本，终局穷举发现当拍与下一拍各 16 个错误时序判断。两个计数不能直接当成互不重叠的输入对数。

[独立 VCS 反例](collision-vcs.jsonl)在复位后的第一拍同时拉高四个信号，预期当拍报警，实际没有报警。可阅读[原断言与复验输入](../../research/phase_v/collision.py)。历史轨迹工具曾假定同一文件公开与终局结论相同，因此归档被中止。复核后仅允许这份已确认的失败稿按原记录归档。公开结果仍为通过，终局仍为 0，没有补抽，也不计为成功修复。
