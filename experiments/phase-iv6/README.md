# 如何核对历史评测还缺多少次实验

同一初稿配两种公开反馈，产生两个运行配置。每个配置可以从头求解多次。一次求解内反复修改同一个文件，仍只记一次启动。这里先固定旧配置和它们的原始分母，以便后续检验新增实验究竟补到了哪里。

## 复核原始分母

[基线摘要](intake.json)对应 [eba5f21](https://github.com/5Mcv4He/ProtocolBridge-RL/tree/eba5f2150d40003b6ef4123a7e1a9d35eb5d6b98)。[原始清单](original.jsonl)逐配置保留试次标识、来源关联组、二值次数和补测要求。原 1,471 个配置中，1,271 个一次、142 个两次、58 个至少三次。只看启动数，需要再启动 2,684 次才能全部达到三次。四次资源预留中止和一次输出截断缺少完整工具轨迹，因此按完整交互另预排五个位置，共 2,689 个。保留所有旧结果。模型正常结束但未提交也可以是完整交互，不用重抽来补二值结果。

| 范围 | 登记项 | 纳入的历史记录 | 解释 |
|---|---:|---:|---|
| A | 1,471 | 1,829 | 原开放配置，包含后续同配置复测 |
| B | 741 | 3,147 | IV.5 中不属于 A 的配置，含 72 项对更早条件的复测 |
| C | 148 | 888 | 每个条件各有两个服务的三次历史启动，五个旧路由条件保持暂停 |
| D | 1,896 | 2,526 | 其他历史证据。缺少配置指纹时仅按观察登记 |
| E | 72 | 不汇入 | 32 个未匹配活动入口的诊断候选和 40 个历史路由生成对象 |
| F | 20 | 不汇入 | 工程需求条目。按活动检查是否已有任务，条目数不表示空白数量 |

A 至 D 分配每次启动一次。E 是资格核查范围，可与历史对象重叠。F 来自[需求目录](../../research/phase_iv6/needs.jsonl)，用于发现已有实验表之外的空白。工程来源、配置及隔离组必须分开解释。同一服务标识无法证明不同日期的模型权重相同。保留同源关系用于数据隔离，不能按结果优劣打散。

## 重建清单

先按[历史复算说明](../phase-iv5/README.md)生成联合目录 `current`。以下命令在仓库根目录运行，写入新的空目录，不访问模型服务。

~~~sh
python3 -m research.phase_iv6.intake current/trials.jsonl frozen
cmp frozen/intake.json experiments/phase-iv6/intake.json
cmp frozen/original.jsonl experiments/phase-iv6/original.jsonl
python3 -m unittest tests.test_coverage_iv6
~~~

`registry.jsonl` 可用任务、规格、模型和试次标识回查原始数据。模型计数来自各自的历史记录。`requested` 在 A 中表示冻结补测数，在 B、C 中表示资格复核后的初步需求，空值表示不能直接规划。C 的历史证据与当前授权、运行资格分开。`queue.jsonl` 为 A 的独立启动顺序，按运行入口轮转，在入口内优先完整交互少的条件。第一轮逐一补齐 1,413 个条件的一次观察，第二轮有 1,276 个预定位置。执行结果须单独对账，队列长度不计作完成次数。

## 提交、二值和正确交付

[历史动作预算实验](../../docs/paired-engineering.md)固定十个动作时，两次测试组有 19/32 提交，其中 18/32 获得二值判定，3/32 成功。四次测试组提交 6/32，获得二值判定 6/32，成功 5/32。提交减少与成功增加同时出现。原始表格保留正确数值。[回归测试](../../tests/test_coverage_iv6.py)从原始审计逐条复算，分别核对表头、分子和分母。这组定向样本不足以估计一般任务的预算效果。

## 检查一次真实的公开通过与终评失败

[首段校准样本](calibration/index.jsonl)固定补测队列的前 206 个位置，包含最初 14 个兼容性试次。它适合复核运行链路和分母，选取顺序与工程覆盖有关，不能代替统一标准套件。以下命令只读取公开文件。加上 `--simulate` 时需要 Icarus Verilog 和 vvp，可用 `--prefix` 指定其安装前缀。

~~~sh
python3 -m research.phase_iv6.calibration
python3 -m research.phase_iv6.calibration --simulate
python3 -m unittest tests.test_calibration_iv6
~~~

每次运行先核对发布摘要、原始配置和请求身份，再按记录的公开观测重放工具。206 次启动对应 1,872 次模型响应，202 次有完整过程，192 次提交，191 次得到二值奖励。原始成功 93 次、失败 98 次，另有 14 次未提交和 1 次提交后无判定。25 条记录符合失败后修改、复验和同版本正确提交的修复链定义。4 次资源中断均在未提交组，保留 10 个已返回请求及空奖励，未送达模型的反馈不计入行为分析。服务标识为 deepseek-flash，无法据此冻结模型权重。7,494,929 个 Token 包含 6,529,664 个缓存命中输入 Token。按[原实验费用规则](../../research/phase_iv/reservations.py)估算约 5.05 元，未核对账单。

一次突发读写检查中，写入首个字后，读快照与新写命令同拍到达。新命令尚未携带数据，先前写入的字节应当仍可比较。[五拍对照](../../research/phase_iv6/restart.py)只改变是否同时发出新写命令。提交稿把新命令当作写入，漏掉低字节不匹配。两种合法实现和研究者的一处局部修改都通过两组输入。模型原稿仍记 0。旧过程检查会把同一文件公开通过、终评失败视为异常，复查后只为[该试次与源码摘要](../../research/phase_iv6/review.py)放行过程重放。

[工业记录](calibration/industrial.jsonl)包含上述 8 次 VCS 运行及[分层抽查](../../research/phase_iv6/cross.py)。抽查限定前 110 次启动的 106 份提交，按任务族和原始二值结果分层，排除编译错误，按固定散列顺序每层至多选两份不同文件，共选 23 份，其中 11 份成功、12 份失败。抽查对齐编译输入及观察结果。门级检错任务检验故障响应表，响应表与仿真一致的激励仍可能因未达到检出要求而失败。跨仿真器一致只支持这些输入下的执行一致性。五拍对照另外给出了独立于原随机序列和状态模型的局部功能判断。

## 从同一串行帧派生发送器和引脚检查器

主机在 UART 空闲时交出一个字节，发送器将它逐位送上串行线。忙时即使输入改变，也不能改写已经接受的字节。[8N1](../../tasks/uart_tx_8n1_v1/spec.md)不带校验位，[8E1](../../tasks/uart_tx_8e1_v1/spec.md)多一个偶校验位。两者共用工程来源。每种格式有两种交付。发送器生成就绪和数据引脚。检查器根据理想握手自行推进时间，报告当前观察值是否出错。若错误的就绪信号能改变检查器的状态，它可能错过之后的错误。

每个交付有空模块、声明骨架、位周期错误、数据未锁存、数据未锁存兼提前接受五种起点。同一交付使用相同规格、判据和预算。20 个条件是工程研究入口，未计入原 1,471 个配置或正式模型基线。例子将错误起点原样交付，复现有意义的功能失败。修改工作副本后，应为每次评分指定新的输出目录。

~~~sh
python3 -m research.phase_iv6.uart list
python3 -m research.phase_iv6.uart start --task frame_tx_8e1_v1 --origin timing --out tx
python3 -m research.phase_iv6.uart evaluate --task frame_tx_8e1_v1 --origin timing --src tx/target.sv --out tx-check
python3 -m research.phase_iv6.uart controls
~~~

后两条命令使用 Icarus，均可加 `--prefix`。评分只执行过接口和语法子集检查的 RTL，仍应在隔离的工程环境运行。逐拍判断通过为 1，功能不符或编译失败为 0，非法交付无二值奖励。无法完成的工具检查会中止，不能记作功能失败。

[开放对照](uart-open.jsonl)包含 126 次执行。两种合法实现分别使用移位寄存器和按剩余时间索引的帧，合计 24 次通过。78 次有具体行为错误的对照和 24 次未完成起点均有可复现反例。判据以帧展开和时间戳两种算法交叉检查期望值。终局遍历所有字节，另测握手边界和忙时扰动。检查器还要识别两根引脚单独及同时出错。有限调度和采样时刻无法证明任意输入下都正确。

[工业对照](uart-vip.jsonl)分两条路径。发送器使用[既有 UART VIP 测试平台](../../verifier/uart_tx/tb_v5.sv)独立编译运行。每个合法稿完成 256 帧，包括连续帧、忙时输入和停止位边界。历史错误稿、提前接受及未锁存错误均被检出。检查器使用 VCS 复跑开放引脚序列，10 次结果与 Icarus 对齐，未使用 VIP 推断检查器正确性。一次先行部署未完成可用编译，记作基础设施异常，不在上述 20 次有效运行内。

## 任务缺口和来源复核

用历史基线生成[需求矩阵](../../research/phase_iv6/matrix.py)，再把已经发布的补测接入[同源审计](../../research/phase_iv6/unified.py)。以下目录与[前一阶段的复现步骤](../phase-iv5/README.md)一致。历史包和公开轨迹均留在研究侧，不能挂载给求解端。

~~~sh
python3 -m research.phase_iv6.matrix current/trials.jsonl before
python3 -m research.phase_iv6.unified combined study released current/trials.jsonl merged
python3 -m research.phase_iv6.matrix merged/ledger.jsonl after
python3 -m unittest tests.test_matrix_iv6
~~~

- `matrices.jsonl` 每个视图分别按试次分组。交付文件、基础对象、模型和工程能力的分布可以分别查询，同一次启动会出现在多个视图中。
- `requirements.jsonl` 在原始 20 项需求之外加入[补充映射](../../research/phase_iv6/requirements.jsonl)。按任务族和活动找出待查条件，同时列出历史观察、具有开放入口的记录和待校准起点。命中任务族不能证明某一具体协议义务已充分检验。未命中也可能来自旧记录缺少标签、活动别名或工业入口尚未复核。
- `industrial_jobs` 只连接能定位到提交的[历史抽查](../../research/phase_iv5/participation.py)和首轮补测抽查。一次提交可能有多个探针。未关联的记录保留未知状态。独立研究脚本中的工业终评不一定在这两个面板内。
- `eligibility.jsonl` 区分历史奖励、可复审的正例和排除预留同源组后的候选。根据初稿、实际编辑、提交、规格和父子关系重新计算关联组。任何历史组被拆散都会使核对失败。关联组约束数据划分，不能用来直接计数独立工程设计。

## 跨阶段评测入口

[Standard 候选清单](standard.jsonl)从 III、IV 及其补测、IV.5 的开放入口选择 27 个配置，涉及 11 个任务族和 24 个任务标识。Quick 取其中 7 个，适合检查工具连接。两组共享记录。旧工业专用入口、待复核路由和新 UART 先导没有混入本组。

举例来说，同一个字节总线控制器可以交给模型修复，也可以要求模型写出能区分多个实现的测试。两类交付使用不同文件和判据。短测试能够通过语法检查，仍可能让两个错误实现表现相同。

~~~sh
python3 -m research.phase_iv6.panel list --quick
python3 -m research.phase_iv6.panel list --filter byte_walk
python3 -m research.phase_iv6.panel start --key pb24 --out case24
python3 -m research.phase_iv6.panel evaluate --key pb24 --src case24/tests.json --out grade24
~~~

这里初稿为空数组。直接运行最后一步应得到无效提交和空奖励。用户可编辑测试并在新的输出目录提交。使用仓库的 Python 环境和 Icarus Verilog，必要时用 `--prefix` 指向安装前缀。可信操作端使用 `panel.interact(item, out, send, prefix)` 接入模型，`item` 取自 `panel.roster()`。传输函数接收请求序号、公开请求体和超时，返回原生工具调用回复。调用方管理授权、成本和隔离。输出目录包括研究侧记录，不能对求解端开放。

### 如何复查

~~~sh
python3 -m research.phase_iv6.panel rebuild --history current/trials.jsonl
python3 -m research.phase_iv6.panel history --history current/trials.jsonl
python3 -m research.phase_iv6.panel_check current/trials.jsonl study released
~~~

[选取规则](../../research/phase_iv6/panel.py)先定任务族与活动，再按对象覆盖和配置摘要选取，不使用正确率。退出、任务难度及历史表现不参与排名。各配置保留原始验证器、接口、公开反馈和预算，跨任务的动作与测试次数并不相同。四个基础动作包括读取、编辑、公开测试和提交。求解后独立评分，保留检查单列。原始提交失败记 0，无效交付和中断保留空值。

[工程复验](standard-controls.jsonl)含 27 个初稿、47 份历史模型交付和 5 个工程对照。每个条件均观察到正确交付和功能性反例。共计 27 次正确、47 次功能失败和 5 次无效交付。旧稿用于挑战判据，不计为新增真实求解。通过复验也不证明所有合法实现均可接受。

按配置指纹查询历史对照会命中 99 条记录。进一步逐字段匹配，15 条来自反馈标签不同的研究条件，严格视图仅保留 84 条，其中正确 24 条。不同标签可能实现相同语义，此处不借此推断干预效果。[分组统计](../../research/phase_iv6/comparison.py)按配置、工程对象、任务族、能力标签及历史同源组分别汇总。二值比例排除空值，启动比例保留空值。留一组范围用于观察单组影响，不是置信区间。成功率无法代表训练效果。

新基线计划按 5 个独立轮次执行。每轮按固定摘要顺序覆盖清单，每次重新开始。服务标识为 deepseek-flash，关闭思考模式，无法核实跨日期权重相同。新基线完成前只提供可复核的历史对照。
