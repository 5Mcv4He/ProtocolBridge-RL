# 同一任务交给两种模型，怎样确认它们面对相同的问题

先分清任务和求解条件。给定同一段 FIFO 事件，可以要求找出能检出错误的最短序列，也可以从一份顺序有误的提案开始修复。二者共享硬件和判据，模型看到的起点不同。把这两次求解当成同条件重复，会把起点的影响混进模型差异。

DeepSeek 与 Qwen 均在 SWD 换向断言任务上走通了读、改、测、交和独立评分。148 个条件在两侧各启动三次，888 个位置都有记录。[全量结果与计数偏差](#第三轮已覆盖哪些条件)保留全部启动，[能力比较](#单轮差异能重复吗)单列受影响条件。先导使用新的直接函数调用入口，沿用四动作控制器、固定文件权限与独立评分。它与历史 DSH 结果分组。

## 配对实验怎样读

[分轮库存](paired-study/sweeps-0888.json)将同一条件、同一重复序号下的两次求解配成一对。首轮 148 个条件都在两侧启动，141 对有两条完整轨迹，127 对取得两个可信二值终局。其余 21 对都留在覆盖表中。先导、派生试验和检查器复测单独记账。连同历史记录，累计 1,339 条研究记录、1,277 条完整轨迹。

[主队列首轮 296 个位置](paired-study/inventory-0296.json)包含 148 对启动，下表列出其中十一对。[逐条件覆盖表](paired-study/coverage-0296.csv)保留首轮快照和别名。每对使用同一规格、起始文件和工具权限。只有两侧都有可信二值终局才可直接比较。一次中断仍占用计划位置，服务返回的 Token 也计入消耗。

| 工程要求 | DeepSeek Flash | Qwen4-Max |
| --- | --- | --- |
| AHB 窄访问与 APB 转换 | [时序失败](paired-study/training/deepseek-001512a49acf7c78ea96-01.json)，153,441 Token | [公开仿真超时](paired-study/interruptions/qwen-001512a49acf7c78ea96-01.json)，6,327 Token |
| APB 只读寄存器错误检出 | [通过](paired-study/training/deepseek-009fe56abadd0a8de585-01.json)，12,183 Token | [通过](paired-study/training/qwen-009fe56abadd0a8de585-01.json)，4,382 Token |
| X2P 等待、响应与背压激励 | [通过](paired-study/training/deepseek-01756062ee07c93cf985-01.json)，8,488 Token | [可信构建复制失败](paired-study/interruptions/qwen-01756062ee07c93cf985-01.json)，4,777 Token |
| APB 混合寄存器错误区分 | [通过，公开通过后曾回归](paired-study/training/deepseek-0308fda248187c79b3fd-01.json) | [通过，终稿未公开复测](paired-study/training/qwen-0308fda248187c79b3fd-01.json) |
| X2P 三个相邻的非页对齐窗口 | [超出响应时限](paired-study/training/deepseek-04b7d625bb5349fbf3af-01.json) | [两次编译失败后提交通过](paired-study/training/qwen-04b7d625bb5349fbf3af-01.json) |
| AHB 整字访问与地址映射 | [终局功能失败](paired-study/training/deepseek-04f34f8e3580cba58810-01.json) | [服务限流](paired-study/interruptions/qwen-04f34f8e3580cba58810-01.json)，第 4 次请求缺少用量 |
| AHB 跨边界地址窗口 | [功能失败](paired-study/training/deepseek-067aa831e39bbfb5c6bd-01.json) | [功能失败](paired-study/training/qwen-067aa831e39bbfb5c6bd-01.json) |
| RFFE 寄存器读写 | [事务不匹配](paired-study/training/deepseek-0689fce147361adc21ce-01.json) | [事务不匹配](paired-study/training/qwen-0689fce147361adc21ce-01.json) |
| X2P 两个相邻窗口和一个远端窗口 | [通过](paired-study/training/deepseek-0ea8f99fe97bd42793b2-01.json)，40,891 Token | [通过](paired-study/training/qwen-0ea8f99fe97bd42793b2-01.json)，15,076 Token |
| 写一清零状态检查器 | [通过](paired-study/training/deepseek-0f9920d078c6b474cbc1-01.json) | [通过](paired-study/training/qwen-0f9920d078c6b474cbc1-01.json) |
| 尾零计数综合修复 | [通过](paired-study/training/deepseek-14b5a0c385d3023a272f-01.json) | [通过](paired-study/training/qwen-14b5a0c385d3023a272f-01.json) |

AHB 请求进入 APB 时，首周期应选中从设备并保持使能为低。DeepSeek 的终稿同时拉高了选择和使能。两次公开测试均返回时序错误，此后又编辑十次，其中两次回到先前版本，最终提交没有经过公开复测。Qwen 的仿真超时，没有收到测试反馈。另一处 X2P 中断源于共享构建被误清，恢复后用同一份已通过的激励复测，合法桥完成 22 笔事务，等待时序错误桥被拒绝。两次中断均保留空奖励。

两侧均通过的寄存器任务仍能区分行为。Qwen 首测通过后提交，DeepSeek 首测通过后增加输入，第二次输入无效，第三次通过再提交。无效输入没有进入功能验证。这个过程不算功能失败后的修复。

非页对齐路由上，Qwen 前两版因信号存在多个驱动而编译失败。第三版直接提交，终局通过。这可以作为正确交付候选，但缺少公开复验。整字桥上，DeepSeek 首版也未编译成功。原审计器要求检查不存在的仿真器版本，重放因而中断。[修正后的审计](../../research/cross_model_compile_review.py)核对候选诊断、实际编译器版本及材料包。[恢复记录](paired-study/compile-review.json)保留原有编译失败与后续功能失败。Qwen 的公开测试确实执行，但下一次请求遇到限流，不能确认模型收到了反馈。

[早期库存](inventory.json)加上 Qwen 先导和首轮正式启动，合计 703 条研究记录、652 条公开完整轨迹。主队列中 178 次成功、95 次失败。其余 23 次奖励为空，包括 7 次中断、10 次未提交、5 次无效提交和 1 次提交后评分超时。

| 首轮模型 | 启动 | 完整轨迹 | 已提交 | 成功 / 有二值结果 | 成功 / 全部启动 | 完整修复链 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| DeepSeek | 148 | 148 | 143 | 84 / 137 | 84 / 148 | 14 |
| Qwen | 148 | 141 | 136 | 94 / 136 | 94 / 148 | 16 |

在可直接比较的 127 对中，72 对同成，28 对同败，17 对仅 Qwen 通过，10 对仅 DeepSeek 通过。按同一基础对象先平均配对差值，再对 83 个对象等权，DeepSeek 减 Qwen 为 −9.56 个百分点。逐个移去一个对象重算，范围为 −10.89 至 −8.46 个百分点。这反映结果对对象构成的敏感性。每个条件只有一对，缺失结果也未必随机，尚不能据此判断稳定能力差异。

[执行账目](paired-study/work-0296.json)分开统计公开、终局和保留运行。主队列报告 9,983,850 Token，按未折扣单价估计 66.614244 元，实际账单未知。限流请求的预留不计入报告用量。1,076 次编译和 1,968 次仿真中分别有 1,005 次和 1,004 次可直接取得工具计时。桥修复先检查引脚，部分终局再运行独立套件。套件按实际退出记录计次，整段墙钟时间包含传输。1,166 次评分调用共耗时约 34,824 秒。

[交付与成本分解](paired-study/yield-0296.json)保留每次求解，另按最终文件去重。178 次正确交付对应 162 份不同文件。161 次在最后一次编辑后通过公开复验，17 次提交了未公开测试的版本。30 条完整修复链中有一条先通过再回归。计入中断和失败的已知消耗后，每次正确交付平均约用 5.61 万报告 Token 和 196 秒评分时间。任务构成变化会改变这个平均数。

[独立评估](paired-study/evaluation/comparison-0296.json)只比较绑定同一终稿的两份回执。65 份诊断提交另测额外故障。36 份同时达到原目标并检出额外故障，12 份未达到原目标但检出了额外故障，11 份只达到了原目标，3 份两项都失败，另 3 份两项均无二值结果。其余任务按各自的保留判据复核。保留结果不参与训练筛选、选题和原奖励计算。

### 重复一次，模型之间的差异还在吗

[两轮共 592 次启动](paired-study/inventory-0592.json)，579 条完整轨迹，357 次成功、190 次失败、45 次奖励为空，空值含 13 次中断。[逐条件覆盖表](paired-study/coverage-0592.csv)保留第三轮的 296 个位置。[执行账目](paired-study/work-0592.json)与[数据用途](paired-study/yield-0592.json)按试次核算。已报告 19,379,378 Token，按不计缓存折扣的单价估算 130.85 元，实际账单未知。

| 第二轮模型 | 启动 | 完整轨迹 | 提交 | 成功 | 失败 | 空值 | 完整修复链 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DeepSeek | 148 | 147 | 142 | 85 | 52 | 11 | 19 |
| Qwen | 148 | 143 | 137 | 94 | 43 | 11 | 18 |

[按相同条件配对](paired-study/repeats-1-2-0592.json)后，148 个条件中有 111 个取得四次可信二值结果。82 个条件的两侧结果在两轮间完全相同，29 个发生变化。在首轮只有一方通过的 24 个可比较条件中，第二轮有 9 个仍由同一方单独通过，13 个变成同成或同败，2 个胜负互换。另 37 个条件至少缺一个二值结果，无法判断是否延续。

### 缺少终局结果会怎样影响比较

两轮共 296 对求解。254 对有双方二值结果，144 对同成、56 对同败、33 对仅 Qwen 通过、21 对仅 DeepSeek 通过。同一工程对象可能派生多种任务，先在对象内平均差值，再对有可比较结果的 90 个对象等权，DeepSeek 减 Qwen 为 −6.48 个百分点。

[缺失结果敏感性分析](paired-study/sensitivity-0592.json)保留已知一侧的结果，对未知一侧分别取最不利和最有利的二值边界，再对全部 93 个对象等权，得到 −17.27 至 −0.47 个百分点。这个范围只描述当前记录的缺失影响，不代表统计置信区间。单目标 AHB 桥尤其需要谨慎，60 对中只有 43 对取得双方二值结果，边界从 −34.47 到 +1.14 个百分点，方向都可能改变。原始空奖励不变。

[独立保留评估](paired-study/evaluation/comparison-0592.json)单独存放。重复求解检查的是相同条件的可重复性，不能用来证明遇到新硬件或新缺陷时的迁移能力。

有些中断甚至没有拿到判定所需的回执。[路由任务](paired-study/interruptions/qwen-8d6607f081df26da337d-02.json)在公开测试中拿到了前 14 个场景的通过记录，第 15 个场景缺少退出状态，不能据此认证整套测试。[寄存器激励缩减](paired-study/interruptions/qwen-96929b8043b7f02a55a8-02.json)收到七次模型响应后，第八次请求没有返回响应头。最后一次编辑已落盘，反馈送达无法确认。该请求的用量保持未知，预算预留不计入实测 Token。两次都没有提交。

### 第三轮已覆盖哪些条件

[主矩阵 888 个位置](paired-study/inventory-0888.json)全部启动，留下 871 条完整轨迹。独立终局有 536 次成功、282 次失败、70 次空奖励，空值中包含 17 次中断。[逐条件表](paired-study/coverage-0888.csv)可按任务、起点和交付目标查询。第三轮 148 对中有 144 对两边都留下完整轨迹，123 对两边都取得二值结果。

| 第三轮 | 启动 | 完整轨迹 | 提交 | 成功 | 失败 | 空值 | 完整修复链 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DeepSeek | 148 | 148 | 140 | 82 | 53 | 13 | 14 |
| Qwen | 148 | 144 | 137 | 97 | 39 | 12 | 19 |

[最后 44 个位置](paired-study/closure-0888.json)按原顺序补齐第三轮，逐条核对了[此前 844 条记录](paired-study/inventory-0844.json)没有改动。两侧各 22 次，共 389 次模型请求、102 次公开测试调用、1,810,044 个报告 Token。40 次提交中 20 次通过、19 次失败、1 次交付无效，另有 4 次未提交。[结构预算修复](paired-study/training/deepseek-e1a12d6f95e4c5553452-03.json)在一次公开失败后通过，[路由修复](paired-study/training/deepseek-f6469952d4e1a60f0707-03.json)在三次公开失败后通过。两者都在复验后提交相同文件并通过独立终局。

这 4 次未提交都耗尽了 20 个动作，且没有一版公开测试通过。它们共用去 730,290 个报告 Token，占追加批次的 40.3%。其中[一份 AHB 实现](paired-study/training/qwen-f1e5226639537143246b-03.json)两次公开测试都失败。这类记录适合研究如何定位工程错误，单独提醒模型提交未必能解决问题。未测试的中间版本仍然未知。

[主矩阵的交付用途](paired-study/yield-0888.json)按原始行为统计。共 835 次提交，536 次成功对应 437 份不同的文件，100 次有失败反馈、修改、公开复验和终局通过的完整链条。280 次提交的最终版本未经公开测试，其中 31 次独立终局通过。[执行账目](paired-study/work-0888.json)包含 3,211 次编译和 6,232 次仿真，部分执行缺少计时。主矩阵报告 29,478,966 Token，按未折扣单价约 197.54 元。缓存与套餐抵扣会影响实际账单。

**启动计数偏差。** 此前的恢复逻辑漏计三组派生实验，每侧各 11 次。到第 844 个位置时，合并主队列、派生和检查器试次，两侧各有 444 次得到模型回复。Qwen 另有[一次首请求被拒](paired-study/checker-retest/continuation.json)，占用启动名额。因此[第 843 个位置](paired-study/training/qwen-d67b939fb7b7318fa95d-03.json)超出当时的启动上限一次。原始统计保留这次成功，能力比较与数据选择隔离该条件。[修正后](../../research/cross_model_resume.py)按两侧实际试次目录核对总数，另行冻结的追加授权只适用于最后 44 个位置。[回归测试](../../tests/test_cross_model_rejoin.py)验证恢复计数、遗漏分支及追加范围。

### 单轮差异能重复吗

[三轮对照](paired-study/three-sweeps-0888.json)将受计数偏差影响的 1 个条件和另有空奖励的 50 个条件分开。余下 97 个条件都有六个二值结果。51 个条件双方三轮均成功，7 个双方始终失败，2 个仅 Qwen 三轮成功，1 个仅 DeepSeek 三轮成功。其他 36 个条件的配对结果发生过变化，其中 3 个条件出现过两边轮流成功。[首轮与第三轮对照](paired-study/repeats-1-3-0888.json)另存未筛选的逐条件结果。

相近任务可能共享基础设计。[按基础对象等权比较](../../research/cross_model_closure.py)排除受影响条件的全部三轮，在 92 个对象中有 91 个至少一对结果可判定。按这些对象各自的可判定配对计算，DeepSeek 的平均通过率比 Qwen 低 8.55 个百分点。若把缺失结果分别取对两侧最有利的值，全部 92 个对象的差值范围为 −18.73 至 −1.59 个百分点。单目标 AHB 的范围则为 −36.36 至 +5.30 个百分点，方向仍可能改变。这些界限只描述[本次样本中空奖励的影响](paired-study/closure-0888.json)，不反映再次采样的不确定性。

例如在深度 2 的 FIFO 错误区分任务中，[首轮 DeepSeek](paired-study/training/deepseek-84ad04ee93f0efaec10e-01.json)在一次失败后改到通过，第二轮双方均失败，[第三轮 Qwen](paired-study/training/qwen-84ad04ee93f0efaec10e-03.json)先交了无效输入，随后两次测试失败，最后一次通过并提交。仅凭首轮无法判断哪一边能稳定区分四种错误。

[四份失败终稿](paired-study/fifo-depth-two.json)可派生为[固定行数的修复任务](../../research/cross_model_fifo_transfer.py)。其中三份只需改一个字段。余下一份七行输入让“满时拒绝交换”和“用新编号代替队首编号”同时报错。穷举一至三个字段的修改均未解开冲突，四处修改可以。枚举利用了这五台状态机仅按相等关系比较编号的性质。局部仿真重放两份成功稿和四份修复方案的全部修改子集，共 24 次。改法来自离线研究，尚无新增工业准入或模型求解。下一步适合比较只需一处改动与需要重组多个事件的修复条件。

### 写请求被接收后还需要保存什么

[一份未提交的单目标桥](paired-study/interruptions/qwen-7bd8a82145a8ce69098b-03.json)在后续数据阶段仍查看输入引脚 HWRITE。若测试台一直保持原来的写方向，设计读错了时刻也可能写对数据。为隔离这个问题，[重放程序](../../research/cross_model_write_direction.py)先断开两处就绪信号的组合反馈，再分别改变整字写选通与访问方向的来源。四种修改都由研究者完成。

[固定 270 笔访问的对照](paired-study/write-direction.json)中，修正就绪信号和写选通后，保持方向时 270 笔均通过。只在地址接收后的空闲周期翻转 HWRITE，135 笔写全部出现数据错误，135 笔读仍通过。改用接收时锁存的方向后，两种调度均通过，两份合法参考也都通过。这个差异支持在测试里主动改变后续空闲周期的方向，不能据此给原稿补发奖励。

另一条[真实交互](paired-study/interruptions/qwen-bba900b00cf196f9480a-03.json)先收到功能失败反馈，第二版公开测试超时。[复位边界重放](../../research/cross_model_retirement_change.py)让下游写入完成，紧接着复位并重新读回。[三种等待长度](paired-study/retirement-change.json)都显示第一版在写入当拍尚未返回响应，第二版已经同拍返回。两版都只写入一次、读回一次。提前响应和重复写入的对照分别被识别。这组引脚实验不能替代完整桥接验证，两条中断均保留空奖励。

### 为什么只修空闲状态还不够

[这份未提交的 AHB 原稿](paired-study/interruptions/qwen-6b4e409d818d125280bd-03.json)编译成功，首场公开仿真超时。它用就绪信号判断是否接收请求，接收时又拉低就绪信号。空闲、正常完成和错误完成三个分支都写了这段逻辑。在后两个分支，上一笔响应结束时下一笔地址可能已经到达。

[局部修复任务](../../research/cross_model_ready_sites.py)只允许改变这三处赋值。[探针](../../research/cross_model_ready_sites.sv)在指定状态下把接收条件分别固定为 0 和 1，测量返回的就绪值。若分别返回 1 和 0，在有效请求下两种假设都不自洽。这个检查隔离各个分支，不能证明原稿通过正常传输到达了每个状态。

[八种改法的实测](paired-study/ready-sites.json)中，只改空闲状态仍有另外两个状态各四个地址不稳定。三处都改后，再从复位开始，仅驱动外部引脚，正常读、从设备报错、窗口外访问后紧接下一笔读的 14 组测试均通过。四动作脚本另测越界编辑、提交冻结和独立重跑。所有场景公开，换等待长度只检查稳健性。这里没有新增模型调用、工业准入或完整协议桥判定，原稿仍为空奖励。

### 复位后为什么接不到第一笔请求

[DeepSeek 的未提交原稿](paired-study/interruptions/deepseek-56a45fe9630bc6a336f0-02.json)在公开测试超时。接收条件要求状态为 `ST_WRITE` 且就绪信号为高，但这个状态本身又把就绪信号拉低。复位释放后立即发请求，外部看见握手，内部却没有捕获请求。先空闲一两拍，请求连握手也无法完成。

[首笔传输修复](../../research/cross_model_first_transfer.py)保留原稿，只允许改动复位状态、等待条件和两处相同的局部地址表达式。[独立引脚检查](../../research/cross_model_first_transfer.sv)从上游握手开始计时，观察下游建立、访问、数据和上游完成。两个参考在 54 个公开场景、270 个终局场景和另换等待与数据的 270 个场景中均通过。[24 种改法](paired-study/first-transfer.json)中只有一种在三组中全部通过。只修等待和地址会漏掉复位释放后立即到达的请求。

[双接口重放](paired-study/first-session.json)用脚本分别检查原稿失败、越界编辑无效、修复成功和同源码提交。没有发起模型请求。检查限于复位后的首个对齐整字访问，所有场景公开，尚未通过工业准入。原始中断保留空奖励。

### 同一道桥接题，为什么两次超时要分开记

总线桥可以在 APB 写入完成的同一拍结束上游 AHB 响应，也可以多等一拍。原[复位场景](../../task_families/ahb_to_apb_v1/tb.sv.in)等待写入已经生效但 AHB 仍有响应未完成的时刻，再复位并读回。对同拍完成的实现，这个中间状态可能根本不存在。

[Qwen 的公开测试](paired-study/interruptions/qwen-9df66e379eab748f348b-01.json)前三个场景通过，第四个场景的内部计时器到期，记录了一个已接受且已完成的请求。仿真进程正常退出，任务没有提交。[独立引脚重放](paired-study/commit-reset.json)使用三种等待长度。原稿在写入完成时已结束上游响应，两种参考结构仍有待完成响应。三者复位后均能读回数据。过早响应和复位期间重新发起写入的对照各自暴露异常。这个局部检查解释了触发条件的限制，无法证明原稿满足完整契约。后续需要分别观察同拍完成和延迟完成，并在后者继续验证复位取消。

另一次 [Qwen 的两次编辑](paired-study/interruptions/qwen-5b2e2d1a34143d29cebf-02.json)展示了修正错误后仍无法评分的情况。第一版在 APB 建立阶段送出零值，到访问阶段才改用正确数据。第二版改为直接使用写数据，公开测试的前三个场景通过，第四个复位场景超时。[两版原码和四个对照的独立重放](paired-study/reset-progress.json)确认写数据已修正，两版均在同一拍完成写入和响应。这里可以确认局部修改的效果，不能计作成功交付。

[DeepSeek 的同题轨迹](paired-study/training/deepseek-9df66e379eab748f348b-01.json)有两次公开时序失败，之后修改并提交。终局和保留仿真分别达到外部时间限制，均返回 124。独立重放确认交互、终稿以及两次超时记录，可以保留完整轨迹。两侧都没有可信二值奖励，均不进入成功或失败对照。参见[公开中断核验](../../research/cross_model_interrupt.py)和[已提交超时核验](../../research/cross_model_terminal_timeout.py)。

另一个采用共享构建的[整字桥提案](paired-study/interruptions/qwen-adfad62948271a4e4712-01.json)也在第四个场景超时。Icarus 未能编译原稿中的枚举表达式。保留原稿，改用 Verilator 5.054 做[五种实现与三种等待的复查](paired-study/banked-reset.json)。原稿同拍完成，两份延迟响应参考均在复位前保留待处理响应，另两份错误对照分别出现过早完成和重复写入。[第二轮独立提案](paired-study/interruptions/qwen-adfad62948271a4e4712-02.json)的源码不同，也在第四个场景超时。[同一组局部探针](paired-study/banked-reset-repeat.json)再次观察到写入与响应同拍完成。这个现象可以重复观察，完整功能仍未判定。

[窄访问提案](paired-study/interruptions/qwen-f9e9cfb8704ba03abe8e-01.json)则在首场仿真被外部计时器停止。它用就绪信号判断是否接收请求，又在接收合法请求时撤销就绪。[握手探针](paired-study/window-ready.json)固定接收条件为假或真，看到三个窗口内地址的就绪信号分别返回真或假，两种假设都不能自洽。两个窗口外地址能稳定。只改这处逻辑的离线对照在五处都能稳定。它解释了特定时序错误，不能替代一次完整交付。两份提案均未提交，原奖励仍为空。

用原始公开制品重新执行这两组局部探针，分别需要 Verilator 5.054 和 Icarus Verilog 13。

```sh
python3 -m research.cross_model_banked_reset
python3 -m research.cross_model_ready_window
```

### 同样没通过，继续删就能解决吗

[深度 3 FIFO 的缩减任务](../../tasks/subset_isolate_fifo_checker_d3_v1/spec.md)要求从 16 行输入中删去多余事件，既要让五种行为两两可区分，又要达到最短长度。[原工业穷举](../activity-v4/deletions.json)覆盖 65,535 种非空保序删除方式，其中 88 种满足区分要求，最短的三种都剩 10 行。本地用 Icarus 重放六个实现，逐拍核对了 3,145,728 个错误输出位。

[DeepSeek](paired-study/training/deepseek-5a75e608c007a3d2a313-01.json)只改变了排版，提交的事件仍有 16 行。[Qwen](paired-study/training/qwen-5a75e608c007a3d2a313-01.json)留下 14 行，拒绝满队列交换和比较新输入身份的两种错误给出了相同的报警序列。由这份终稿继续删除，连一份满足区分要求的序列都找不到。[离线复核](paired-study/subset-review.json)发现，在第五行后恢复原有复位，三种最短解又都可以通过删除得到。两次求解的原始奖励均为零。恢复复位是研究者的事后操作。

### 一个地址能改变哪些诊断结果

[同一座桥](../../tasks/diag_isolate_a2p_r2_carry_small_lanes_v1/spec.md)在完整实现和激励设计中考察不同工作。两份 RTL 终稿都未通过事务检查。换成隔离四种故障的任务后，[DeepSeek](paired-study/training/deepseek-5be10632c51077101a6e-01.json)前三次输入无效，第四次用连续四个单字节访问区分全部十对行为并提交通过。[Qwen](paired-study/training/qwen-5be10632c51077101a6e-01.json)最后只区分九对。它的半字访问始于字边界，无法暴露局部地址未向下对齐的问题。两种任务的公开测试额度分别为两次和四次，不能单独归因于交付形式。

[局部修复候选](paired-study/lane-repair.json)保留 Qwen 的八次传输及各自大小，最多改一个地址。127 种合法地址变化中，独立引脚模型和原判据一致判定仅 15 种可行，都改在最后一行。Icarus 重放原稿、仍然失败的地址变化和成功对照，每份各核对 48 个输出。这个起点沿用父契约，尚未取得独立工业准入或新的模型结果。

### 两份失败的时序约束，差在哪里

[双通道约束任务](../../tasks/two_channel_io_budget_v1/spec.md)要求填写四个端口的最小和最大延迟。接收器要求新值在时钟沿后至少 300 ps 才能到达 z 通道的接收端。最短连线已经贡献了 70 ps，芯片端还需保证 230 ps。按题目采用的 SDC 符号约定，z 的最小输出延迟应填 −230 ps。

[DC 和 PrimeTime 回执复核](paired-study/io-review.json)从八次公开测试和两次独立终局中确认九次实际测量，每次八项约束都已施加。另一次输入违反最小值不得超过最大值的约束，未计入测量。两份终稿都只错在两个输出的最小延迟，且都未经公开复测。[DeepSeek 首次测试](paired-study/training/deepseek-54be526a6d3f48094660-01.json)的两个数值大小正确、符号相反。[Qwen 首次测试](paired-study/training/qwen-54be526a6d3f48094660-01.json)只错了 z 一项，填入的 −110 ps 恰好等于最长连线延迟减去保持要求。这个数值关系无法证明模型的思考过程。公开反馈只报告整份文件是否匹配。后续可单独比较指出错误字段能否帮助保留已正确的约束。

### 反复编辑时，工程状态真的改变了吗

[逐次编辑核对](paired-study/edit-cost-0068.json)覆盖主队列前 68 个位置和派生试验中的 95 条完整轨迹，不含先导和另列的检查器复测。369 次编辑中有 35 次写回与当时完全相同的内容，另有 40 次恢复到更早的版本。前者对应的请求共报告 435,899 Token，占这批轨迹 2,752,422 Token 的约 16%。这个比例反映重复操作的实际成本。改变反馈后模型会采取什么行动，还需要实测。

例如在路由与退休队列组合桥上，[独立引脚探针](paired-study/response-probe.json)发现，两侧首次被测的版本都在 APB 建立阶段过早给出上游响应。三个目标各做一次读、一次写，六次均暴露问题。未映射地址的两次错误响应正常，两份合法结构各通过八次检查。Qwen 在后续连续十二次编辑中没有改变文件，最终未提交。离线探针只能解释被测版本，不能为未提交的试次补分。

### 改了输入，能多检出一种错误吗

以深度 5 FIFO 的身份检查为例。13 行事件的操作顺序已固定，只能修改一处身份。[穷举检查](paired-study/id-search.json)覆盖 6,631 份允许的文件。六个实现逐拍比较，共核对 517,218 个输出。八种不同输出轨迹中，只有两份输入完成全部检错。Qwen 改动最后一行并通过。DeepSeek 连续修改同一行的退休身份，最后三个数值产生完全相同的输出。最后一个数值只经过终局评分。

[跨对象重放](paired-study/search-0068.json)只使用公开测试和已提交终稿。24 次诊断求解的 65 次公开测试中，10 次输入无效，24 次是各自第一次有效测试。后续 31 次中，1 次换了文件却重复了输出，16 次输出变化但区分出的实现对集合已经出现过，14 次得到了不同的集合。新集合也可能漏掉原先能区分的故障。两条复核命令加上 `--simulate` 可用 Icarus 复跑，结果仅用于离线归因。

### 为什么两个请求都无法结束

两次 Qwen 的公开仿真超时分别发生在[支持窄访问](paired-study/interruptions/qwen-001512a49acf7c78ea96-01.json)和[只支持整字](paired-study/interruptions/qwen-3a47e18c3b90bcc74b1a-01.json)的桥上。两份候选都用就绪信号决定是否接受请求，却在同一个组合逻辑周期内因接受请求而撤销就绪。有效地址阶段的电路因此没有稳定的二值解。

[独立探针](paired-study/ready-probe.json)固定内部接受信号为零和一，原稿的就绪输出分别为一和零。去掉外力后，空闲对照能推进，有效请求超时。只改变空闲态就绪赋值后，窗口内外的有效请求都能稳定被接受。四次本地编译、32 次运行确认了这个局部问题，仍不能说明原仿真只受它影响，也未验证控制稿的完整传输。两条记录仍无终局奖励。

[另一对整字桥](paired-study/word-phase.json)可以推进，但数据通路仍有问题。逐项修正 DeepSeek 终稿的局部地址、写数据时点、过早完成和访问尺寸判断，16 种组合中仅四项全改通过全部 14 个写入场景。Qwen 公开测试版在建立阶段数据不符，未公开复测的终稿在相同场景中通过。该研究另行运行，没有向原模型送达新的反馈。

### 能检出四种错误，为何不能区分

在深度五 FIFO 上，[八拍输入](paired-study/training/qwen-2a6934c9ce425c7ff8e0-01.json)能让每个错误设备的输出都与正确设备不同。满队列交换时，拒绝交换的设备报错，把新 ID 当作旧队首的设备也报错。两者之后都保持错误，观察者无法判断是哪种缺陷。

至少需要五次入队、一次合法的满队列交换、一次错误身份出队，以及出错后一次空闲。若只有这八拍，错误出队必须在满队列交换之后，否则正确设备已进入粘滞错误状态。比较新 ID 的设备只能在两次出队时首次报错或一直不报错，必然与另一个设备相同。插入一次额外的合法出队，就能让两个故障分别在不同拍暴露。[三个深度的边界对照](paired-study/fifo-edit.json)同时保留近失与成功样例。

[局部激励修复](../../research/cross_model_fifo_edit.py)固定原提交的拍数，逐个计算更改的整数格数。深度五的两份隔离终稿中，[Qwen](paired-study/training/qwen-2ea7def1fe478afce8e4-01.json)只需改一格，[DeepSeek](paired-study/training/deepseek-2ea7def1fe478afce8e4-01.json)需要三格。后者先排除 270 个一格和 43,920 个两格代表。原缺陷仅比较 ID 相等性，两个新 ID 可以代表此前未出现的两种取值，不能把这个约简用于逐位故障。另有一份检错失败终稿可改一格修复。这里的修法均来自离线研究，三个条件均通过[独立工业门禁](paired-study/continuation/fifo-gate/controls.json)。

### 读回碰撞能否归因到选通

同一组含写一清零寄存器的隔离任务中，[DeepSeek](paired-study/training/deepseek-327bf52750f2dd734df7-01.json)经历两次失败和一次非法输入，最后复验通过并提交。[Qwen](paired-study/training/qwen-327bf52750f2dd734df7-01.json)终稿中，正确设备与允许写入保留位的设备仍有相同读回。第一行选通值为 3，只写低两字节，触及不到第三字节的保留位。

[逐行替换选通](paired-study/strobe-sensitivity.json)保留地址、数据、行序和其他选通。Qwen 终稿的 45 种单行变化中，仅第一行改为 4、5、7、12 或 14 可以修复。DeepSeek 终稿的 120 种变化里，16 种会破坏隔离，集中在第二行和第八行。包括原稿在内的 167 次本地仿真都核对了六份 RTL 的实际读回。这些变化说明了输入敏感性，不能据此推断模型的思考过程。

```bash
python3 -m research.cross_model_transfer 296
python3 -m research.cross_model_fifo_edit
python3 -m research.cross_model_mask --simulate
```

后两项使用 Icarus Verilog 13。对照试验与原始工业终局分别记录。

### 区分成功的探针为何仍然失败

[DeepSeek](paired-study/training/deepseek-215a97c3349d750437d4-01.json)和 [Qwen](paired-study/training/qwen-215a97c3349d750437d4-01.json)都从八行寄存器操作出发。要求保留行序，删到仍能区分四种行为的最短序列。两份七行提交都能区分，均在最后一次公开测试之后改过。逐项核对原有工业枚举，每份还能继续删出 12 种两行最短解。

八次公开测试都返回同一失败类别。把[原有计数反馈](../../task_families/probe_reduction_v1/observed.py)应用于同一输入和原始公开回执，[离线复核](paired-study/trim-signal.json)显示七次已能区分，可以继续缩短。只有 Qwen 第二次测试还需要消除碰撞。两次终局仍是失败。两种模型都没收到这些补充提示，其效果需要新的配对试验。

### 读请求的名额何时释放

历史 X2P 003 队列允许同时保留两笔读请求。若第一笔正在等待上游接收响应，第二笔地址仍须写入另一个槽。读写交替时，提前移动读指针可能碰巧不影响下一次访问。[独立引脚账本](../../research/cross_model_queue.py)的首版就漏掉了一个读指针负例和[历史第 77 行的错误提交](../task003-v1/repair/r03-test_diagnostic/submission/bridge.sv)。增加连续读、响应停顿中到达和同拍退休场景后，两个合法对照仍通过，15 个错误对照均被拒绝。15 份历史提交中只有第 71 行通过这些检查。[前后复验](paired-study/queue-replay.json)保留两版结果和未纳入的七条记录。

只将指针移动推迟到响应交付，仍会在同拍接收与退休时算错占用量。只修计数，地址仍错误。[局部修复任务](../../research/cross_model_read_credit.py)允许通过四个布尔选择修改已冻结的读路径。[16 份 RTL 的 64 次仿真](paired-study/read-credit.json)中只有一种选择通过。这里使用 Icarus Verilog 13 和本地合成激励，覆盖范围限于读请求生命周期。没有取得新的工业消费资格，也没有修改历史奖励。

```bash
python3 -m research.cross_model_trim_signal
python3 -m research.cross_model_queue
python3 -m research.cross_model_read_credit --simulate
```

## 从失败制品派生新任务

要判断模型卡在哪里，可以固定故障发生前的输入，让模型只补一项观察，也可以给出一个漏检该故障的检查器，让模型修复验证逻辑。以下试验根据前九次观察选择，独立冻结，不计入主队列的 888 个位置。

**补一次寄存器访问。** 在错误区分任务中，即使合法设计和所有错误设计都运行完毕，也可能有两种设计给出相同的读回序列。两份[真实失败输入](../../research/cross_model_append.py)都只剩这样一对。DeepSeek 使用的字节选通反转后不变，Qwen 的访问没有暴露保留位误写。固定原有测试行及顺序，要求恰好追加一行，将六种行为全部区分。两种模型都在两个起点上求解，不告知起点来自哪个服务。

[工业对照](paired-study/derived/append-controls.json)包含两个起点、三种输入和三个评价阶段。12 次实际编译仿真共用约 14.9 秒编译和 3.7 秒仿真。六份修改原始前缀的输入在执行前被拒。充分输入在公开与终局运行中区分六种行为，不充分输入只能区分五种。独立保留运行考察另一缺陷，不充分输入也可能通过该项。保留结果不参与奖励或选题。

**修复读桥时序检查器。** [单笔读取波形](paired-study/read-probe.json)来自两份固定候选的独立仿真。DeepSeek 的提交跳过 Setup，Qwen 未提交的版本未推进到下一采样边沿。研究者的局部变更只用于诊断。由此设计三种[受控错误起点](../../research/bridge_phase/generate.py)，交付[有限状态表](../../research/bridge_phase/spec.md)。[终局判据](../../research/bridge_phase/checker.py)逐个比较所有可达状态对的 64 种下一拍信号，分别检查误报和漏报。该切片只判断读通路时序，未取得完整桥或新 VIP 的工业资格。

[对照复查](paired-study/phase-controls.json)中，同一组随机路径单独使用时，32 组有 4 组漏掉跳过 Setup 的错误。增加定向路径后没有漏掉该错误，两种合法表均通过全部 32 组。这个结果只适用于所测控制集。两模型在该起点均出现宽泛匹配规则挡住更具体规则的情况。Qwen 没有提交，工作区观察不能用作终局判定。

| 探索条件 | 启动 | 成功 / 失败 / 空 | 报告 Token | 观察 |
| --- | ---: | --- | ---: | --- |
| [追加激励](paired-study/derived/append-scope.json) | 4 | 4 / 0 / 0 | 45,928 | [Qwen](paired-study/derived/training/qwen-extend-bb1fa6e29187.json)两次失败后公开通过并提交。[DeepSeek](paired-study/derived/training/deepseek-extend-3c876bb42e86.json)一次终稿未经公开复测 |
| [检查器修复](paired-study/derived/phase-scope.json) | 6 | 0 / 2 / 4 | 227,475 | 两次未提交、一次无效交付、一次在下一请求发出前因预算预留不足中断 |

[首批十次探索](paired-study/derived/inventory.json)增加九条完整轨迹。[六次验证工程求解](paired-study/validation/results-06.json)和[十次受限激励修复](paired-study/continuation/scope.json)另行冻结。再加入[四次前缀修复与两次桥修复](paired-study/recovery/scope.json)，连同主队列前 68 个位置和早期库存，[用途和来源索引](paired-study/recovery/summary-0068-06.json)合计 507 条研究记录、458 条可复核轨迹。父任务、同一错误实现和派生输入应留在同一数据分组。不同任务的预算和判据不同，不能用这些结果比较交付形式的普遍优劣。

### 为什么同样通过还要保留修改过程

在六种历史 Checker 修复条件上，两侧使用相同的错误起点，重新验证了 24 次工业对照。[第一份记录](paired-study/checker-retest/summary.json)封存六次 DeepSeek 求解。Qwen 有一个首请求在产生模型回答前被拒，没有工具动作或奖励。其余五项随后完成。针对原来的缺口，[单独运行一次](paired-study/checker-retest/retry.json)复核起始请求完全一致，另存新会话。原拒绝记录仍在分母说明中。

[复测汇总](paired-study/checker-retest/reconciled.json)包含 12 次有模型回答的求解，全部提交并通过，共报告 102,340 Token。按当时 68 个主位置计，累计 519 条研究记录、470 条完整轨迹。两侧各有一次求解的条件只有六个，不能据此认定稳定通过。

其中十一条首次公开测试即通过。另一次 [Qwen 深度五 FIFO 修复](paired-study/checker-retest/training/qwen-checker-0-retry-1.json)先后两次收到状态转移错误。前两版把出队和入队分别处理，同拍交换时扣减了占用量。终稿为交换单设分支，移出旧队首并写入新队尾，占用量保持不变。第三次公开测试通过，模型提交同一文件，独立终局也通过。这条记录适合研究反馈后的修复。其余十一条可研究直接修复，无法观察同样的失败反馈过程。

**能否从已有失败继续修复？** 选两个只能删行的 APB 起点和三个只能改少量单元格的 FIFO 起点。两组[寄存器](paired-study/continuation/trim-gate/controls.json)与[队列](paired-study/continuation/fifo-gate/controls.json)门禁各运行 12 次独立 VCS 编译和仿真，共核对 1,308 项观察。另有 16 次越界对照在仿真前拒绝。每份输入分别进行公开和终局对照。

[十次求解](paired-study/continuation/diagnosis.json)用去 113 次请求、239,686 个报告 Token。九份提交中一份成功、七份功能目标未达成、一份超出修改范围。剩下一次用完动作仍未提交。唯一通过的 [Qwen 三行寄存器起点](paired-study/continuation/training/qwen-continue-00.json)先收到失败，再修改、公开复验通过并提交同一文件。另一份六行起点中，[四次公开测试](paired-study/continuation/training/qwen-continue-01.json)都能区分错误，仍然太长。

[事后分析](../../research/cross_model_repair_review.py)按每次实际被测文件重建 37 次公开决策。14 次漏检，8 次有碰撞，8 次过长，6 次越界，1 次通过。有三次测试重复检查了同一会话中已经测过的文件。模型当时只收到类别。下次应优先对照提示“仍有漏检”和“能检出但不能区分”，分别观察能否恢复满队列交换以及保持已经分离的错误。现有小样本无法证明这种反馈有效。

## 怎样证明两份失败只代表一个缺陷

在跳过 Setup 的检查器修复中，[DeepSeek 终稿](paired-study/derived/training/deepseek-setup_bypass.json)有三个状态，[Qwen 未提交的最后一次编辑](paired-study/derived/training/qwen-setup_bypass.json)有六个。两者都把较宽的空闲匹配放在接收请求之前。枚举所有可达状态对后发现，任一允许继续的采样都会留在初态，两个监视器对每个前缀的首次拒绝位置相同。这里的等价只针对有限六位采样契约。

[反例生成器](../../research/cross_model_witness.py)将这两个失败合为一个复现任务。给出有缺陷的规则表，要求交付 `witness.json`，用相同前缀和两个不同末拍分别证明误报和漏报。[控制结果](paired-study/witness-controls.json)显示最短前缀为一拍，有 32 组最短答案。逐条解释规则与编译后的表独立核对。第二份表仅验证等价行为，未测试跨缺陷泛化。两次真实提交均失败。

[逐次编辑重放](paired-study/prefix-repair.json)显示，两侧七份输入都在末拍之前就被契约或监视器拒绝。DeepSeek 的第一拍已有请求却未就绪。Qwen 的前两次编辑进入建立阶段，监视器已拒绝第二拍。由两份失败终稿派生[前缀修复](../../research/cross_model_prefix_repair.py)，允许保留一拍，再对这拍和两个末拍共 18 位做有限修改。分别至少要改 3 位和 5 位。每份起点的 32 个最短解只有一个达到最低修改数。这里的 396 次检查涵盖三种评分角色，之后两个模型各自从两个起点求解。[四次提交](paired-study/recovery/summary-0068-06.json)全部检出不足，共消耗 56,875 个报告 Token。最短解存在仍不足以让模型找到合法前缀。

[反馈复查](paired-study/phase-feedback.json)只重建首个可解释公开失败之后的下一次请求，去掉新增字段后须还原原请求摘要。五条完整轨迹中四条可显示首处信号差异，一条只有无效交付。这些信息从未发给原模型。用 `python3 -m research.cross_model_witness "$NEW_DIR" --materials` 可在新目录生成可见文件。

## 已经能区分错误，为什么还会失败

把一次足以区分所有错误的测试缩短到最少几行，既要选对输入，还要判断何时可以继续删除。我们在原环境的八份历史提交中核对了这两种要求。四个工程对象各有两份轨迹，普通反馈只给类别，另一组还报告序列长度、是否达到最短以及实际区分数。

| 历史反馈 | 公开测试 | 只差长度 | 过长且仍有碰撞 | 无效输入 | 终稿 |
| --- | ---: | ---: | ---: | ---: | --- |
| 类别 | 15 | 8 | 4 | 3 | 3 份只差长度，1 份非法 |
| 另报数量 | 11 | 10 | 0 | 1 | 4 份只差长度 |

[原始接口重放与引脚核对](paired-study/history-trim.json)确认只有第二组的十次合法测试实际送达了区分数。普通组的细分原因来自事后重放。两组均无成功提交，各条件样本很少，而且同一次求解里的多次测试相关。这个差异不足以说明数量反馈提高了求解能力。

一种解释是，之前的修改删掉了所有最短答案，模型必须回到更早的文件。我们将[工业穷举记录](../activity-v3/subsets.json)与[独立重算](paired-study/trim-paths.json)对齐，在每个终稿内再找保持顺序和重复次数的子序列。七份合法终稿均保留至少一个全局最短解。例如历史第 394 行的 W1C 终稿有三笔请求，删除其中恰好一笔可以保留五种可区分行为，另两种删法均丢失区分能力。这次分析没有向原模型追加反馈。

[起点生成器](../../research/cross_model_trim_starts.py)排除一份不合法文件和两份与原始行序列相同的文件，得到[五份约束更窄的起点](paired-study/trim-starts.json)。它们沿用原设备和最短长度，只允许从失败终稿继续删除。W1C 的三行起点和混合寄存器的六行起点分别有一个和两个最短答案。[本地逐子序列复验](paired-study/trim-lab.json)重新编译仿真全部 70 种非空选择，核对 1,416 次观察。3 种达到最短，11 种能区分但过长，56 种仍有碰撞。这里按保留的行位置计数。[工业验收入口](../../research/cross_model_trim_gate.py)还要求旧起始文件越过新范围时被拒绝。原始提交、离线可达性和新起点的实际功能准入分别记录。

```sh
python3 -m research.cross_model_trim_history
python3 -m research.cross_model_trim_paths
python3 -m research.cross_model_trim_lab "$NEW_DIR/lab.json"
python3 -m research.cross_model_trim_starts --material av4-t-00 "$NEW_DIR/w1c"
```

前两项默认核对公开汇总。持有原始归档时可以分别加 `--archive "$ACTIVITY_V4"` 复查原始测试。第三项使用 Icarus Verilog 13。最后一项从公开训练侧提交生成新的工作区，不读取保留评价。

## RFFE 读回失败能说明寄存器写错吗

两份终稿在工业评分中都没有完成正确的读回。要把存储内容与总线驱动分开，可以在读数据、奇校验、Bus Park 和释放时刻分别观察输出。Bus Park 要求从设备先驱动低电平，再放开总线。若检查器只比较解释为零的数字输入，持续高阻就可能冒充正确的低电平。

[新编写的主设备](../../research/cross_model_rffe.sv)先读复位值，写两个不同地址，再检查读回、别名和复位。两份原始终稿的五帧在这十一处采样均为高阻。缺少应答已足以判错，存储更新还没有从引脚得到验证。[22 次独立编译仿真](paired-study/rffe-pins.json)也包括普通读写和写一清零两种规则下的四个合法实现和十六个错误对照。两种地址错误在这些读回上表现一致，不能据此判定写入端或读取端哪一个有错。

据此派生[采样点检查器修复](../../research/cross_model_pin_checker.py)。要求在 `accept.sv` 交付单个受限的 SystemVerilog 表达式。可信侧解析允许的标记，再把表达式放入固定测试台。每个结果必须是确定的接受或拒绝。除实际引脚记录外，还穷举 160 个有限输入组合，包括输出使能与物理总线不一致的情形。

[终局控制](paired-study/pin-controls.json)中两种合法表达式都正确判定全部 820 个样本。忽略使能漏报 18 次，误用普通相等比较产生 174 个不确定输出。保留运行改用写一清零的记录，仍共享同一张穷举表。这里只验证采样点判断，不能证明任意帧时序正确。[两个接口的脚本回放](paired-study/pin-native.json)都完成了失败、非法、通过、提交和独立复核。它们不计入真实模型记录。

[定向试验清单](paired-study/validation/scope.json)冻结上述检查器、同前缀反例和整字写入诊断。每种交付各由两个模型独立求解，共报告 91,331 Token。RFFE 两份提交都通过，但 DeepSeek 最终修改后没有公开复验。整字写入只有 DeepSeek 通过，经历失败、无效输入和复测通过。反例任务两侧均失败。本地 Icarus 对照不能替代工业 VIP 资格。复核命令使用新目录。

```sh
python3 -m research.cross_model_rffe "$NEW_DIR/pins.json"
python3 -m research.cross_model_pin_checker "$NEW_DIR/checks.json"
python3 -m research.cross_model_pin_session "$NEW_DIR/pin-session.json"
```

## 相同终局错误能否用相同方法修复

两份跨边界桥的工业终局均报功能错误。把提交文件逐字取回，给两个桥相同的七个整字写请求，用 [Icarus 测试台](../../research/cross_model_boundary.sv)逐拍检查 APB 选择、地址、数据和字节使能。[逐例记录](paired-study/window-writes.json)说明两者需要不同的修复。

| 提交 | 原文件 | 研究者只改一处 | 研究者改两处 |
| --- | ---: | --- | ---: |
| DeepSeek | 3/7 | 只改选通或只取消高位截断均为 3/7 | 7/7 |
| Qwen | 1/7 | 修复 Setup 数据得到 5/7，修正窗口长度得到 3/7 | 7/7 |

DeepSeek 原稿只通过了三个越界请求。Qwen 把窗口上界当成长度，还在写数据有效前就取值。若只保留一个总分，很难看出两个缺陷会彼此遮挡。这里用新编写的公开用例定位问题，修改均来自研究者，七例通过不能代表完整协议验证通过，原奖励保持不变。

**从写错数据到设计检错输入。** 另取两条整字桥轨迹的[实际公开失败版本](paired-study/word-probes.json)，要求提交不超过三笔写入的 `writes.json`，区分正常、过早取数、只开低字节、丢失高位四种行为，并覆盖零等待和两拍等待。观测仅给逐笔通过与否。零值能遮住取数过早，非零低字节值能遮住高位截断。若只使用宽数据，几个错误就会同时暴露却无法区分。

[独立判据与六个 RTL 版本](../../research/cross_model_word_tests.py)逐笔比对。用一、二、三笔最多区分二、三、四种行为。[正反对照](paired-study/word-controls.json)与[脚本会话](paired-study/word-native.json)确认区分不足、等待缺失及输入非法都无法通过。可用 Icarus Verilog 13 运行下列复核，每个输出使用新路径。模型求解、完整桥工业准入和跨未知缺陷迁移均另计。

```sh
python3 -m research.cross_model_boundary "$NEW_DIR/window.json"
python3 -m research.cross_model_word "$NEW_DIR/probes.json"
python3 -m research.cross_model_word_tests "$NEW_DIR/controls.json"
python3 -m research.cross_model_word_session "$NEW_DIR/session.json"
```

以下命令只复核封存数据。最后一项重算定向路径的增量。给 ready 和 word_phase 两个模块分别加 `--simulate`，可用 Icarus Verilog 13 重新执行本地探针。重新运行商业工具需另有合格环境。

```sh
python3 -m research.cross_model_checkpoint experiments/cross-model-v1/paired-study 296
python3 -m research.cross_model_followup experiments/cross-model-v1/paired-study/derived
python3 -m research.cross_model_lineage 296
python3 -m research.cross_model_resource_rows 296
python3 -m research.cross_model_yield 296
python3 -m research.cross_model_cohorts 68 10
python3 -m research.cross_model_recovery_report 68 6
python3 -m research.cross_model_checker_report --resumed
python3 -m research.cross_model_sweeps 296
python3 -m research.cross_model_sweeps 592
python3 -m research.cross_model_repeatability 592
python3 -m research.cross_model_sensitivity 592
python3 -m research.cross_model_sweeps 888
python3 -m research.cross_model_repeatability 888 --later 3
python3 -m research.cross_model_three_sweeps 888
python3 -m research.cross_model_closure
python3 -m research.cross_model_first_transfer
python3 -m research.cross_model_io_review
# 以下引脚实验需要 Icarus Verilog 的 iverilog 与 vvp
python3 -m research.cross_model_ready_sites
python3 -m research.cross_model_write_direction
python3 -m research.cross_model_retirement_change
python3 -m research.cross_model_fifo_transfer
# 生成一份独立起点。修改 tests.json 后可用最后一行做本地验证
parent=qwen-84ad04ee93f0efaec10e-01
python3 -m research.cross_model_fifo_transfer --parent "$parent" --out .local/fifo-two
python3 -m research.cross_model_fifo_transfer --parent "$parent" --candidate .local/fifo-two/tests.json
python3 -m research.cross_model_commit_reset
python3 -m research.cross_model_first_transfer --simulate
python3 -m research.cross_model_first_session
python3 -m research.cross_model_reset_progress
python3 -m research.cross_model_subset_review
python3 -m research.cross_model_lane_repair
python3 -m research.cross_model_edit_cost 68
python3 -m research.cross_model_retirement_probe
python3 -m research.cross_model_id_space
python3 -m research.cross_model_search 68
python3 -m research.cross_model_repair_review
python3 -m research.cross_model_prefix_repair
python3 -m research.cross_model_ready
python3 -m research.cross_model_word_phase
python3 -m research.bridge_phase.challenge
```

## 先导中观察到的行为

| 条件与公开轨迹 | 工具动作 | 公开测试 | 提交与终局 | 报告 Token | 总秒数 |
| --- | ---: | --- | --- | ---: | ---: |
| [从原始捕获缩短 FIFO 序列](training/compat.json) | 20 | 4 次输入非法 | 未提交，空值 | 57,089 | 9.46 |
| [修复 SWD 换向断言](training/swd.json) | 5 | 通过 | 同一文件通过 | 4,299 | 19.36 |
| [修复违反顺序的 FIFO 提案](training/order.json) | 13 | 4 次功能失败 | 提交了新版本，失败 | 32,800 | 39.34 |

[Qwen 的 SWD 先导](paired-study/training/qwen-compatibility-swd.json)用 4 次请求、5 个动作、3,958 Token 和 22.26 秒交付了与 DeepSeek 相同的断言文件。两份独立评分均通过。先导只验证兼容性，不计入正式配对。

表中第一条用完动作仍未提交。四份提案都把后出现的事件移到了较早事件之前，违反只能删除的约定，没有进入硬件仿真。错误反馈四次都进入了下一请求。第二条检查目标设备是否在两个规定的换向点释放输出。公开、终局和[保留运行](evaluation/swd.json)分别执行，终局检查 2,722 个采样点，命中 192 个前件，漏报与误报均为零。

第三条来自第一条的首次被拒文件。生产器把不可改变的原始捕获放进规格，将提案作为可编辑文件。复用原有[完整枚举](../activity-v4/deletions.json)确定最低长度，再用[新对照](repair-controls.json)核对顺序、长度和检错能力。三份越界提案被输入规则拒绝，五次 VCS 独立运行中两次通过、三次功能失败。两个通过的删除位置组合保留了相同的空闲行，得到同一份文件。复用缺陷库和最短长度不等于复用评分。

第三次求解的公开序列分别为 13、14、15、9 行，检出 3、3、4、4 种缺陷。模型只收到失败类别。最后编辑后直接提交了另一份 15 行文件，终局检出全部四种缺陷，超过 6 行最小值。**检出充分与是否最短需要分别评价**。两次 FIFO 共享父对象、故障与失败来源，应放在同一个数据划分中。这里没有公开失败后同源码复验成功的修复链。

[累计库存](inventory.json)在前期 403 条记录和 359 条公开轨迹上增加三条。[逐条统计](results.json)含 35 次请求，输入 91,251、输出 2,937 个 Token。模型请求等待合计约 17.08 秒。三次求解含终局与保留运行共 68.16 秒，不包括研发、准入和离线审计。按[官方定价](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)使用繁忙时段且不计缓存折扣，估算约 0.206 元。实际账单未知。一次正确交付不足以估算稳定单位成本。

[逐试次成本与编辑记录](pilot-effort.json)显示，第一次 FIFO 求解共有 12 次编辑，其中 8 次发生在最后一次测试之后。按文件字节核对，10 次产生新内容、1 次没有改变文件、1 次退回较早的版本。这 10 份不同文件都没有获得公开二值功能判定。顺序修复则有 5 份不同文件，最后一份未公开复验。三次试验合计报告 81,536 个缓存输入 Token，属于输入的一部分。

[审计程序](../../research/cross_model_effort.py)分开统计创建目录、留下请求、收到回复和完成审计。三次有回复的先导中成功一次，有可信二值结果的两次中成功一次。未封存的试次单列，未收到回复时无法推断服务是否已计费。工程工具只统计明确报告的退出状态和耗时，缺报留空，不能据此推断完整的编译次数。

## 从全量库存找到可比较条件

[冻结目录](registry/index.json)覆盖 93 个基础身份。11 个历史 X2P 的完整实现仍需对应版本恢复，受限修复单列。[入口](registry/entries.jsonl)包含 24 个有限任务、53 份来源匹配的生成 RTL 和 77 个工程活动。按原有证据合并六个检出与区分等价目标，得到 148 个独立条件。历史路由五份保留原运行器状态。[历史索引](registry/history.jsonl)以清单摘要和行号定位 399 条交换记录，包括 40 条缺少完整工具轨迹的记录。另四条中断、独立复核或仅私有记录列在目录中。未知字段留空。

[主矩阵](registry/matrix.jsonl)按轮次先覆盖，再重复。两个服务各 148 个首轮位置，三轮共 888 个计划位置。条目包含原运行配置，实际启动还需专用资格复核、费用授权及两侧兼容性验收。增强反馈、替代语法和从本次失败派生的修复不占主矩阵名额。按相同条件和重复序号配对，缺失、未提交和不可判定单列。需增加采样时冻结独立探索计划。

模型服务当前公布 [DeepSeek Flash](https://api-docs.deepseek.com/news/news261214/) 对应 V4.1-Flash-1214，先导返回 deepseek-flash。保留请求时间、服务端名称、指纹和实际用量，权重快照与采样种子未知。[Qwen4-Max](https://help.aliyun.com/zh/model-studio/qwen4-max) 适配使用中国大陆常规 API。可指定工作空间端点，或显式选择 `DASHSCOPE_REGION=cn-beijing` 使用[共享端点](https://help.aliyun.com/zh/model-studio/base-url)。本轮服务返回 `qwen4-max`，未提供不可变权重标识。两侧关闭思考，共用提示和工具定义。同一响应中的调用依序处理，提交后不执行剩余动作。反馈仅在携带它的下一次请求收到回复后计为送达。

[逐条件表](coverage.csv)保留 154 行。六个等价入口标为 `alias`，不分配重复试次。按历史同名、同规格和同起点三个条件同时筛选，148 个主条件里有 53 个没有匹配的旧记录，其中 36 个是工程活动，17 个是生成 RTL。先导触及其中两个，第三条顺序修复独立派生。若要补足证据，优先看余下 51 项的工程差异。旧记录即使匹配也不抵扣本次启动。

## 哪些路径已核对

[本地核对](binding-review.json)逐项解析了 71 个独立活动、53 个生成 RTL 包和 24 个有限任务，检查初始文件、规格、专业评分入口和复核入口。148 项都可绑定。这一检查没有调用模型，也没有对每一项重新仿真。原始四座桥的九份历史功能对照及七个生成包的归档复核与冻结证据一致。历史 X2P 当前只按受限修复进入矩阵。特别是 001 的[旧评分漏检](../activity-v3/README.md)仍然影响完整设计的资格。

| 新执行的检查 | 实际观察 | 耗时口径 |
| --- | --- | --- |
| [寄存器、单目标与多目标 AHB](material-controls.json) | 3 个参考通过。忽略字节选通、丢失选通和广播目标选择都触发了事务错误 | 6 次评分的墙钟合计 251.08 秒 |
| [路由与路由队列组合](route-controls.json) | 合法参考分别通过 27 和 44 个场景。无所属读请求的响应和提前释放名额均在首个场景被拒 | 4 次适配器计时合计 770.21 秒 |
| [有限任务](finite-controls.json) | 4 个参考通过，8 个错误被拒。含无条件接受与拒绝、FIFO 回绕、寄存器更新、Formality 优先级反例和位计数错误 | 12 次评分的墙钟合计 55.77 秒 |
| [串行检查与端口约束](role-controls.json) | SPMI 忽略目标地址、端口延迟符号错误、奇校验采样错拍、UART 断言前件从不触发均失败。修改后的同一制品通过公开、终局和保留检查 | 4 条脚本交互共 16 次评分，记录合计 91.30 秒 |

后两类工程活动使用已有引脚记录、独立检查器或固定工具流程。端口约束检查只反映约定教学模型。以上耗时不包括所有准备、传输与审计开销。一次复杂路由参考的执行就可能超过数次小型检查的总和，直接套用三个先导的平均时间会低估预算。

[历史实验对照表](history-map.json)按原记录中的研究标识索引 399 行。211 行与主矩阵同名且可见输入摘要相同，7 行指向等价目标，25 行缺少对比所需的输入摘要，156 行没有同名入口。输入相同只说明规格与起点相同，仍需核对工具、反馈、策略与评分器。第 148 行带有原交换的质量暂停标记。未提供此字段的记录也需要按历史版本单独核对。另四条独立记录保留原入口。

### 为什么恢复了起点还要重新分组

156 行没有同名入口的历史记录中，107 行来自 X2P 文本动作实验。其余 49 行可按原计划哈希找回。[逐行核查](historical-views.json)将它们还原到 13 个基础对象和 30 个派生身份。若把工具入口、提示与预算也算入条件，一共得到 33 组。同一项寄存器故障隔离就用过四种入口与反馈组合。这些分组不能直接当成 33 个相互独立的工程问题。

例如寄存器状态检查器与它的两个局部修复起点，规格和文件摘要都不同。只按相同文件和同族入口合并，会让原题与修复题出现在评估的两侧。[重新连接父对象](historical-groups.json)发现 17 个这样的跨组身份。保留原来所有同组约束后，30 组变成 21 组。这是未来划分必须满足的约束，尚未实际划分学习集或证明泛化。

公开复核可运行下面两条命令。可信侧给第一条命令附加 `--plan-index FILE`，用原计划哈希到冻结文件的映射重查依赖、配置与任务材料。四份早期 AHB 起点依赖私有原件。公开复核只能重查其摘要和历史关联。恢复材料不授予运行资格，也不更新原有奖励。

```sh
python3 -m research.cross_model_restoration
python3 -m research.cross_model_family_split
```


按家族、父对象、规格和制品哈希合并有关联的条目后，最大的关联组含 114 个标识。它们有些仅共享模板。这个保守的分组适合检查随机划分的泄漏风险，无法证明组内语义等价或组外完全独立。新派生的 FIFO 条件随原起点分组。

## 握手之后输入引脚改变会怎样

AXI4-Lite 的地址和数据可以分开到达。[单笔桥原规格](../../tasks/axil_to_apb4_001/spec.md)要求桥保存已经接受的部分。假如先交付地址，之后地址引脚就可以变化。如果测试一直保持原值，直到发起 APB 写入时才取地址的错误实现也能表现得和参考一样。

[写通道挑战](../../research/bridge_acceptance.py)沿用原来的选通驱动，分别在各自握手后改变地址、数据、选通或同时改变三者。逐笔记录两次握手值和变化后的空闲引脚，再核对 APB 建立、两个等待周期和完成时的数据。每份源码覆盖三种先后关系和 16 个掩码。下表给出[24 次独立 VCS 构建](write-capture.json)中每 48 笔的错误数。

| 固定源码 | 只变地址 | 只变数据 | 只变选通 | 三者都变 |
| --- | ---: | ---: | ---: | ---: |
| 冻结参考、调整赋值顺序的等价写法（各一次） | 0 | 0 | 0 | 0 |
| 使用当前地址 | 48 | 0 | 0 | 48 |
| 使用当前写数据 | 0 | 48 | 0 | 48 |
| 使用当前选通 | 0 | 0 | 48 | 48 |
| 地址先到且全零选通时使用当前数据 | 0 | 1 | 0 | 1 |

最后一行只有一个组合暴露问题。即使选通全零，本题仍明确要求写数据逐位透传。只比较存储结果会漏掉这个错误。共检查 1,152 笔，编译与仿真分别合计 29.04 和 7.52 秒。测试仅接受六份固定源码，不能推断任意实现的握手延迟、读请求或复位行为。

[首次参考运行](capture-review.json)中解析器把相邻采样的时间差误写成 10 ps，实际为 10,000 ps。原运行保留为观测异常，修订后先重读同一日志确认零错误，再重新运行整组。首次运行未计入表格。私有证据持有者可用 `research.bridge_acceptance.evaluate(directory, config)` 复核归档，默认不会启动工业作业。

### 同一源码在原功能场景中会怎样

[新驱动](../../research/bridge_idle.py)只在 VALID 无效时改变地址、数据和选通，保留原版事务清单与 VIP 检查。另用[握手账本](../../research/bridge_idle_audit.py)在 APB 建立时逐笔核对已接收字段。原来漏过的选通错误在第一笔写就暴露了，地址错和数据错也在第一笔写暴露。组合错误到第 4 个场景才出现，此时已观察 215 次建立。参考实现完成 22 个场景，核对 2,842 笔，取消 26 笔，覆盖 576 项。[五次独立构建](idle-replay.json)合计 577.46 秒，包含传输。保留旧判定。

### 从控制转向真实历史提交

第一份交换清单里有 21 份 001 最终文件。[固定序列](../../research/bridge_sequence.sv)交替发出读写，分别在只收到一半写请求、APB 等待及响应受阻时复位。另跑两份合法结构和四份定向错误。首次参考构建因测试台把三位保护信号声明成四位而[停止](sequence-precheck.json)，未仿真，修正后重新冻结[输入](sequence-plan.json)。

[27 次独立运行](sequence-observations.json)的编译与仿真分别合计 33.17 和 9.63 秒。合法结构各观察 100 笔 APB 完成和 98 笔 AXI 响应消费，差额是两笔完成后被复位取消的响应。四份错误控制都触发对应违例。旧通过的 10 份在这组序列中没有观察到违例。旧失败的 11 份中，5 份请求接收超界，复位输出、额外访问、访问中断和重复活动各 1 份，另 2 份未重现。[观察器](../../research/bridge_observer.py)只归因首个可证实的违例，超时本身没有功能判定力。这组有限挑战不授予开放式 RTL 设计资格。

### 为什么交替读写漏过了两份错误

两份未重现的旧记录都在连续写场景失败。只改变[请求顺序](../../research/bridge_repeat.py)，先写 48 次再读 48 次，第二笔写就能区分两个问题。

| 原始文件 | 连续写时最早能证实的违例 | 研究者只移除了什么条件 |
| --- | --- | --- |
| [第 29 行](../batch-study-001/text-v2-independent/r04-test_diagnostic/submission/bridge.sv) | 第 36 拍开始提供写数据，第 52 拍仍未接收 | 写地址与写数据就绪依赖上一笔写方向 |
| [第 34 行](../batch-study-001/text-v2-independent/r06-spec_only/submission/bridge.sv) | 第 59 拍已收齐写请求，第 75 拍仍未建立 APB 访问 | 启动写访问要求上一笔方向为读 |

[六次独立构建](repeat-observations.json)中两份合法对照和两份研究者修改均完成连续读写。两份原文件的仿真最后都运行到 20,000 拍，判定依据是前面已经记录的 16 拍期限。交替读写恰好让上一笔方向符合错误条件。只看交替序列的覆盖数，无法发现这样的跨事务依赖。新检查只定位接受及启动问题，未给研究者修改授予完整功能资格。编译与仿真分别合计 7.37、2.08 秒。

### 响应被阻塞时，什么代码可以交给模型修复

[第 14 行的历史提交](../batch-study-001/text-v1-stopped/r05-test_diagnostic/submission/bridge.sv)在第 11 拍完成写访问，第 12 拍仍保持 APB 选择和使能，尽管没有下一笔请求。[派生条件](../../research/bridge_patch.py)只允许替换访问阶段两个输出赋值的右侧，其他字节必须原样保留。这样能测量等待与结束的关系，同时限制可执行代码的范围。

[全部 16 种组合](access-repair.json)有 5 种产生非法阶段、4 种在完成前丢失访问、4 种违反访问稳定性、2 种产生额外访问。余下一种通过引脚检查。另用脚本读取规格与源文件，依次观察原始错误、越界改动被拒、修复公开通过，再提交同一文件。终局与保留各自重新构建，场景清单摘要不同，各完成 22 个场景、2,842 笔检查、26 笔取消和 576 项交叉覆盖。保留运行仍是同一契约，不能用来证明已迁移到不同协议。

这组检查共 22 次构建。编译和仿真区间分别合计 184.76 和 286.20 秒，完整套件的区间含传输。本项未加入冻结的 148 个主条件。原提交的奖励仍是 0。[两次真实修复](paired-study/recovery/summary-0068-06.json)中，两个模型都在公开测试中遇到过早撤销访问。DeepSeek 有一次越界改动被拒，最后修改未经复验，终局违反访问稳定性，共报告 65,785 Token。Qwen 再改后公开复验，并提交同一文件。[独立终局](paired-study/recovery/activity/qwen-recover-2/terminal.json)通过全部 22 个场景，共报告 33,153 Token。这说明该起点能够产生可复验的修复过程。各一次求解不足以比较模型的稳定表现。

下列命令从公开历史材料重建两个可见文件，并独立检查公开证据。将 `NEW_VIEW` 设为新目录。可信侧可调用 [recheck](../../research/bridge_patch_review.py) 核验原始日志和逐次交互。

```sh
python3 -m research.bridge_patch_review --material "$NEW_VIEW"
python3 -m research.bridge_patch_review
```

## 从一次失败中得到什么新任务

先导的检错任务只评价最后保留下来的序列。在工程回归测试中，逐步缩小一段激励时还可能要求每次变更都能继续检出已知缺陷。于是可以交付一份按原行号描述的删除计划，要求每步从干净的初态重跑，最后达到最短长度。

[两份旧起点的对照](paired-controls.json)共执行八次独立仿真。两个起点的规格和最终文件完全相同，删去一个事件后分别检出三种和四种缺陷。两次公开失败的原因不同。[八次先导公开测试的离线分析](feedback-analysis.json)进一步区分了顺序错误、检出不足和长度超限。这里的诊断没有发给模型，仍需用匹配实验测量反馈价值。

[删除计划生产器](../../research/cross_model_v1/checkpoints.py)从第三条先导的最后一次公开测试和真实提交各取一份输入。对两个捕获分别枚举非空子序列，将其映射回原始 16 行捕获的实测引脚记录。再独立搜索能否在每一步都检出四种错误的前提下达到六行。

| 源文件 | 非空位置组合 | 检错充分的组合 | 每步只删一行能否达到六行 |
| --- | ---: | ---: | --- |
| 9 行公开失败候选 | 511 | 4 | 不能。唯一保留检错能力的单行删除会走入死路，任务允许一次删除两行 |
| 15 行真实提交 | 32,767 | 272 | 能。要求提交九次单行删除，行号始终以原始文件为准 |

两份文件都能检出四种缺陷，却都无法通过删除得到能区分全部缺陷的序列。因此只生成检错保持任务。[新对照](checkpoint-controls.json)中两份错误计划都到达了正确终点。9 行起点的中间版本仅检出三种缺陷，15 行起点连续四步仅检出三种，均被整体拒绝。三个合法计划通过，两份未缩至最短的计划失败，六份格式或操作越界的计划未进入仿真。26 次终局检查点与 9 行起点脚本交互的 8 次检查点独立构建，合计 34 次。

[15 行起点的脚本交互](checkpoint-long.json)先后得到输入无效、检出不足、公开通过三种反馈。最后一次公开测试、终局和保留检查使用同一份提交内容。两次有效公开测试和两次独立评分分别重建九个检查点，合计核对 2,250 个事件，编译和仿真时间分别合计 43.82 秒和 11.21 秒。连同前面的 34 次，共有 70 次独立构建。两种起点均完成脚本验收，尚未由模型求解，未计入主矩阵或新基础身份。

## 哪些轨迹可以供下一轮研究

[用途索引](pilot-uses.json)保留测试的候选摘要、反馈是否送达、最终文件和最后一次匹配的公开结果。SWD 是一条正确交付候选。FIFO 的两次试验分别留下输入合法性研究材料，以及一次未经公开测试就提交、终局确认失败的文件。用途有重叠。分组字段 `keep_together` 取关联组内字典序最小的标识，只用于阻止同源文件跨数据划分，具体工程对象由 `base` 指定。

[选择程序](../../research/cross_model_uses.py)对新记录要求完整回放，并接受独立的质量排除清单。每个条件只有在三轮均有两侧可信二值结果时才提出追加测量问题。共同失败、成对结果相反、同一服务的结果波动和公开复验链分别计数。程序不会自动花费额度，也不读取保留评分来挑选样本。首批还没有完成三轮的条件。

第一次 FIFO 缩减和后续顺序修复有两个不同的失败点。新[反馈适配器](../../research/cross_model_fifo_arm.py)对违反顺序的文件指出第一个无法继续匹配的行，对已执行但不充分的文件只提示应增加检出或缩短长度。它从当前公开评分读取信息，后续编辑和预算拒绝都不会继承旧提示。[八次公开测试的双入口回放](order-arm.json)保持读取、编辑、测试请求不变，只有测试后的请求增加相应说明。使用脚本检查，原模型没有收到新增信息。此对照单列，不改变主矩阵。

## 在调用前能核对哪些差异

[历史负载表](historical-load.csv)按主矩阵的条件顺序列出可见规格和起点完全一致的记录。每个条件先取历史耗时中位数，再按入口加总，用于识别耗时集中的入口。没有记录的条件留空。

| 入口 | 有匹配记录的条件 / 待测 | 历史记录 | 仅有一次 | 中位数合计（秒） |
| --- | ---: | ---: | ---: | ---: |
| 工程活动 | 35 / 71 | 87 | 14 | 2,135.88 |
| 有限交付 | 24 / 24 | 84 | 13 | 2,016.90 |
| 生成 RTL | 36 / 53 | 40 | 33 | 8,910.38 |

生成 RTL 的历史负载最高，且有匹配记录的 36 个条件中有 33 个只有一次观测。调度时保留逐次预算检查。反馈、工具和服务版本可能不同，不能用表中时间推算全量工期或直接比较成功率。

[反馈回放](feedback-replay.json)取六个任务、16 个历史会话中的 58 次公开测试，分别通过两个模型适配器构造普通与增强反馈后的请求。扣除模型和思考模式字段，两侧一致。56 次有具体提示差异，另一次通过和一次非法输入没有额外提示。原轨迹中实际送达提示的是 26 次。232 次脚本检查没有模型请求，不能说明提示提高了修复率。

## 复核

从仓库根目录执行下列命令，将 `NEW_PILOT_INDEX`、`NEW_PILOT_EFFORT` 设为两个新文件路径，`NEW_MATERIAL_DIRECTORY` 设为新目录。第一条命令重建请求与工具历史，核对反馈、文件哈希、提交及评分摘要。公开投影不含私有评分输入，无法代替原始工业归档重审。模型服务未提供逐 Token 行为概率或确切权重，数据只能作为研究候选。

```sh
python3 -m research.cross_model_v1.report
python3 -m research.bridge_retest_report
python3 -m unittest discover -s tests -p 'test_bridge_retests.py'
python3 -m research.cross_model_uses "$NEW_PILOT_INDEX"
python3 -m research.cross_model_effort "$NEW_PILOT_EFFORT"
python3 -m research.cross_model_v1.checkpoints "$NEW_MATERIAL_DIRECTORY"
python3 -m unittest discover -s tests -p 'test_cross_model_v1.py'
```

可信操作者可用 [registry.py](../../research/cross_model_v1/registry.py) 的四个位置参数重新生成目录，依次提供 v13 索引、消费配置、早期 v2 清单和全新输出目录。生产者使用 [repair.py](../../research/cross_model_v1/repair.py) 的 `derive` 从第一条轨迹第 3 个动作的原始编辑字节重建修复规格。保留评价单独储存，不能用于任务选择。下一项应比较在同一顺序约束下，仅反馈错误类别与显示第一个无法匹配的提案行能否减少无效测试。

[复核器](../../research/bridge_retest_report.py)的 `recheck(manifest, config, directory)` 从原交换清单、执行配置和归档重建 27 份观察，不启动作业。可信环境另可用 [cross_model_load](../../research/cross_model_load.py) 传入目录、早期交换清单和新 CSV 路径重建负载，用 [cross_model_feedback](../../research/cross_model_feedback.py) 传入活动归档和新 JSON 路径重建反馈对照。

### 可信环境中的续跑顺序

以下命令使用已授权的本地运行包。运行包包含活动绑定、任务池索引与配置、按角色冻结的输入路径和摘要。运行包、授权文件和原始回执留在私有目录。执行前优先复核两个来源。

* [历史对照生成器](../../research/cross_model_v1/history.py)读取早期交换清单，按原始条件和版本分组。缺少原始材料时只查公开索引。
* [配置冻结器](../../research/cross_model_v1/freeze.py)要求全新目录，绑定本次检查、资源监视配置和非重叠预算。每个服务都要指定最大启动数、费用上限（百万分之一元）、报告 Token 停止线和截止时间（UTC 秒）。费用按未折扣价格保守预留，服务端的实际计量和费用可能不同。没有预算时只运行检查。

```sh
REGISTRY=experiments/cross-model-v1/registry
python3 -m research.cross_model_v1.history "$REGISTRY" "$EARLY_MANIFEST" "$HISTORY"
python3 -m research.cross_model_v1.campaign "$REGISTRY" "$BUNDLE" check "$CHECK"
python3 -m research.cross_model_v1.freeze "$REGISTRY" "$BUNDLE" "$CHECK" "$MONITOR" "$ROOT" "$GRANT" "$POLICY"
python3 -m research.cross_model_v1.campaign "$REGISTRY" "$BUNDLE" run "$POLICY" "$ROOT" "$MONITOR" "$PROVIDER" --batch "$COUNT"
```

先导策略 `compatibility` 只接受单个服务的一次 SWD 试次。主策略 `paired` 要求独立复核两个服务的原始四动作证据，按相同规格和起点进行串行采样。上面的单服务命令可用于先导。正式实验使用下面的[配对调度](../../research/cross_model_dispatch.py)，按矩阵依次启动，交替安排每对的首个服务。每次从首个待执行位置恢复，双方当轮完成后再进入下一轮。一次最多新增 COUNT 个位置，两边各自的累计限额始终沿用原策略。未封存的输出会停止调度。只有在[独立核对](../../research/cross_model_interrupt.py)请求回执、未送达反馈和工具证据后，才能另行冻结[续跑清单](../../research/cross_model_resume.py)，跳过该位置并保留原始中断。任何未决请求都不会自动重发。

```sh
python3 -m research.cross_model_dispatch "$REGISTRY" "$BUNDLE" "$ROOT" "$POLICY" "$MONITOR" --count "$COUNT"
python3 -m research.cross_model_v1.pairs "$REGISTRY" "$ROOT" "$POLICY" "$SNAPSHOT"
python3 -m research.cross_model_effort "$NEW_EFFORT" --primary "$ROOT" "$POLICY"
python3 -m research.cross_model_coverage "$NEW_CSV" --primary "$ROOT" "$POLICY"
python3 -m research.cross_model_uses "$NEW_INDEX" --primary "$ROOT" "$POLICY" "$EXCLUSIONS"
```

`EXCLUSIONS` 是本批经复核的 JSON 数组，列出应暂停选择的基础身份、任务或试次。汇总将未执行、待复核、空值和二值结果分开。尝试目录可能在实际请求之前就已创建，不能直接作为已调用模型的分母。成对二值差按基础对象等权，逐个移除对象重算的范围用来检查单个对象的影响。它不能提供置信区间。保留评分单独封存，不进入选题与训练侧汇总。
