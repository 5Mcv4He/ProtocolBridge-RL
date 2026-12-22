# 一份初稿能对应两种不同的电路吗？

队列只剩一个空位，同时来了两个请求。允许部分接收时，先让第一路进入。要求成对接收时，两路都要等待。两个任务给出逐字节相同的起始文件。只看初稿，即使找到疑似错误的位置，也无法判断该用哪条规则。

[工程定义](../../../task_families/edge_capture/design.py)还包括 UART 串行接收器。一个比特采样四次，中心点与三点多数表决在短脉冲下可能得出相反结果。[第三个设计](../../../task_families/read_collector/design.py)是 SWD 调试主机的读响应片段。收到非成功应答后，一条规则尽快交还总线，另一条仍等到补齐数据时隙。这里检查约定的引脚行为，不涵盖完整总线协议。

## 读规格、实现和检查

每个设计有两种规则、两个角色和三种起点。交付一份 SystemVerilog 模块，负责产生输出，或独立预测输出并标记任何差异。三个起点分别只给接口、给骨架、给两条规则都不满足的实现。每个配置独立启动三次。两份原始计划分别覆盖前两个设计和第三个设计，[合并清单](enrollment.jsonl)保留试次身份与顺序。研究配置没有进入冻结的 Standard，也没有获准用作独立训练示范。

|工程对象|启动|提交|正确|失败|空奖励|终稿未公开测试|
|---|---:|---:|---:|---:|---:|---:|
|双路入队|36|30|13|17|6|7|
|UART 接收|36|31|3|28|5|23|
|SWD 主机|36|28|3|25|8|17|
|合计|108|89|19|70|19|47|

[逐对检查](paired.jsonl)按同角色、起点和轮次匹配两条规则。只给接口时正确 4/36，给骨架 3/36，给错误实现 12/36。两条规则都正确分别只有 1/18、0/18、1/18。没有一份正确交付同时通过相反规则。共同初稿减少了从初稿反推规格的机会，结果仍无法证明模型实际读懂了哪一条规则。不同起点的差别也包括已有逻辑量和编辑负担。

[汇总](summary.jsonl)保留 106 次完整交互。全启动成功率为 19/108，二值结果成功率为 19/89。36 项中 24 项三次均未成功，只有一项三次全对。8 次形成完整修复链，3 次在编辑中出现通过后退化。一次编辑只算同一条轨迹的中间版本。每个设计只有两条专门选择的规则，不能用 108 次启动估计独立工程来源上的总体表现。

## 复验发现

- [开放检查](checks.jsonl)从合法对照、不同结构的等价实现及有意引入的错误出发。原始门禁包含 [96 次开放检查](../capture-open.jsonl)和 [48 次开放检查](../collector-open.jsonl)，另有 [32 次](../capture-vcs.jsonl)和 [16 次](../collector-vcs.jsonl)工业对照。对照不计入模型求解。
- [终稿复验](replay.jsonl)中 10 份编译失败未进入行为比较。独立事件集在其余 79 份里复现 60 份反例，19 份正确稿未发现新反例。UART 检查器 `capture-v1-w2-09` 通过了原先对齐的复查。复位结束后先空闲一拍，再发全零字节，第 42 个采样点就出现误报。保留两次复查和原失败判定。队列检查枚举抽象队列内容和单步输入，不能穷尽候选内部的全部历史。
- [SWD 定位程序](../../../research/phase_v/collector_probe.py)在 10 份交付上首先看到复位差异。只屏蔽复位期间的比较、保留实际复位激励后，10 份仍有差异，其中 7 份首先在完成阶段出错。另有一份失败稿通过短探针，说明短探针不能替代终评。
- [工业抽查](vcs.jsonl)先按设计与活动抽样，再补齐正确交付。40 份提交共编译 51 次，含公开与终局两种检查。两份原判失败的交付因驱动冲突各被拒绝两次。实际仿真 47 次，其中终局仿真覆盖 38 份，19 份通过、19 份复现反例。其余 9 次是公开检查。跨仿真器一致性与独立功能检查分别计量。

## 数据边界与计量

[来源分析](integration.jsonl)保留 36 个不同完整输入、18 份初稿、12 个含角色的规格和 89 份不同交付。按冻结分词器得到 89 种标签序列。三个设计复用两种生成模板，只落在两个保守关联组。UART 和队列均与既有材料关联，只有 SWD 主机增加一个关联组。不同交付文件不等于不同函数，有限事件检查也不证明全域等价。

[原始口径](requirements.jsonl)保持 91 项及原评测资格。[并入研究观察的对照](scope.jsonl)只把本组直接加入同一冻结基线，逐项列出受影响的试次统计。缺第二组的需求从 88 降到 84，基础对象不足从 56 降到 52，交付类型单一或未知仍有 83 项。UART 改变的是具体活动中的覆盖，不增加全局隔离组。[关联约束](constraints.jsonl)显示原来 88 项中有 44 项只允许一个任务族标签。其余标签即使全部加入会连通，也不表示当前每项活动都看到了这些来源。

2026 年 12 月 22 日的 deepseek-flash 服务关闭思考模式。每次最多 16 个动作、16 个请求、3 次公开测试。服务标识无法锁定权重。两份队列检查器试次在第 2 和第 9 个请求中断，保留前缀和末次派发摘要，不重发。于是有 34/36 个配置完成三次交互，队列检查器出现一个新的需求级重复缺口。[计量](meters.jsonl)仅覆盖 1,071 份完整回执，共 5,045,755 Token，其中 4,270,464 缓存命中，505,210 输出。按批次费率估算 4.75 元，全冷缓存估算 13.12 元。无回执部分费用未知，估算不能替代账单。

## 复用和核对

在仓库根目录运行。查询历史试次无需模型服务。取 list 中的配置摘要作为 CONFIG。提取初稿、运行评分和复验使用与[运行指南](../../../docs/engineering-suite.md)匹配的 Icarus Verilog。将 collector 换成 capture 即可访问另外两个设计。评分时使用相应配置的 target.sv。

~~~sh
python3 -m research.phase_v.registry --latest trace capture-v1-w1-05
python3 -m research.phase_v.diagnostic --collector list
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --collector start "$CONFIG" inputs
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --collector score "$CONFIG" target.sv
python3 -m research.phase_v.capture_wave controls --prefix "$PB_IV"
python3 -m research.phase_v.collector_wave controls --prefix "$PB_IV"
python3 -m research.phase_v.capture_results summary
python3 -m research.phase_v.capture_results verify replay-only "$PB_IV"
~~~

verify 对每一版编辑重放开放判据，并重建工业抽样材料与公开回执核对。它不会重新调用工业仿真器。完整重建索引还需按[既有台账](../probe-study/stopping/README.md#使用和重放)和[历史版本提取](../paired/README.md)生成上游文件。在新的输出目录运行以下命令。

~~~sh
python3 -m research.phase_v.capture_results verify joined-capture "$PB_IV" \
  --join joint/revised versions.jsonl "$PB_CODEC" \
  with-ids/results/ledger.jsonl join-samples/ledger.jsonl join-production/ledger.jsonl \
  join-flow/ledger.jsonl join-probes/ledger.jsonl join-stops/ledger.jsonl \
  historical-ids/identities.jsonl with-ids/results/identities.jsonl \
  join-samples/identities.jsonl join-production/identities.jsonl \
  join-flow/identities.jsonl join-probes/identities.jsonl join-stops/identities.jsonl
~~~
