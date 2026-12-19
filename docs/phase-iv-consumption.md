# 读取任务、接入求解器与核查工程轨迹

如果想知道一份错误的扫描链控制器还能否修复，可以做三件独立的事。先取回模型当时收到的规格和错误源码，交给自己的求解器。再用评测工具判断它交回的源码。还可以直接读取已有模型的尝试，比较哪次修改真正保住了原本正确的行为。

以下示例从仓库根目录运行，使用 Python 3.11 以上版本。建议从可信提交在干净目录重建。离线消费无需商业工具或模型账号。执行 HDL 时使用隔离的无网络、无凭据工作区，并限定时间和内存。文件约束和静态检查无法提供操作系统隔离。

## 找到一个真实错误起点

~~~sh
python3 -m research.phase_iv.suite summary --current
python3 -m research.phase_iv.suite list --profile scan-repair
python3 -m research.phase_iv.suite start --profile scan-repair \
  --trial scan-retry-0-000-A --out problem
~~~

[当前目录](../research/phase_iv/suite.py)覆盖六个来源的 52 份基础契约，392 种规格、初稿和判据组合，274 份字节不同的初稿。1,503 个实验位置按配置合并后得到 1,471 项。用 `list --current` 逐行查阅，按 `slots` 里的分组和试次名取回材料。配置可运行不意味着该组已经完成模型采样。

当前目录排除了旧显示检查和可能因外部校验回路而停滞的两个旧闪存分组。它纳入新显示检查、行为定位、行归属修复和闪存返回路径修复。闪存返回路径修复使用四份有真实中断稿的基础契约，同一任务的诊断段落会改变可见规格。完整设计与受控缺陷修复另用 `--profile page-revised`，覆盖全部八份契约，并检查校验输入的组合依赖。历史范围和当前范围重叠，不能相加。

不带 `--current` 的 `summary` 保留初版清单，重建六个工程来源、52 份契约、447 种规格与初稿及判据组合。334 个字节不同的初稿包括空模板、可触发的缺陷和历史模型错误。按任务、规格、交付物、验证器、初稿、预算和反馈合并，1,396 个分组位置对应 1,364 个运行配置。门级测试的两次分组共用 32 个配置。这是冻结的可构建清单，包含尚未执行的条件。实际求解以批次记录为准。

|来源|需要判断的工程行为|交付物|
|---|---|---|
|stereo|左右声道、接收邮箱与清除优先级|受限的控制逻辑文件|
|scan|扫描移位、捕获以及与主机更新的冲突|同步模块|
|pixel|有效像素、行帧边界与错误判定|监测模块|
|page|页校验和、部分传输取消与结果发布|流式控制模块|
|pin|门级输出与故障检出|输入及预期响应序列|
|burst|存储器突发、掩码、快照与并发|数据一致性检查模块|

`-budget` 比较公开测试次数，`-repair` 从真实的错误提交开始，`-scope` 比较公开测试的测量方式。请向模型只提供生成的两个文件和控制器允许的反馈。完整仓库含其他会话的解答与验证逻辑，不能当成模型工作区。已公开的评测也不能视作未曝光的盲测。

**显示监测的版本选择**。基础清单中显示来源的 264 个配置仅限历史研究，其中两批的运行与评分须显式选择 `historical=True` 或 `grade --historical`。新工作请用 `--profile pixel-revised`。它重新绑定原始 56 个起点的 112 个配置，继承全部旧检查并增加两行交接时的位宽检查。真实失败起点的旧修复分组不能自动取得新资格。三个定位研究扩展配置单列，`pixel-local` 用修订后的判据。

`pixel-line` 将两份历史误通过稿和四份受控错误分别交给新判据，提供 [24 个可重建配置](../experiments/phase-iv/README.md#把误通过稿变成可重做的修复任务)。另有 [五份闪存仿真中断稿](../experiments/phase-iv/README.md#把一次中断变成可评分起点)，通过 `page-path` 比较两种起点信息。它们绑定原来最后一次实际测试的文件。两个版本的交付记录同包保留，不能将旧判据下的成功直接作为新判据的验收结果。

## 核查提交与接入自己的 Agent

使用能找到 `bin/iverilog` 和 `bin/vvp` 的安装前缀。当前验证使用 Icarus Verilog 13.0。下例直接评测错误起点，可以核对文件摘要和终局零奖励。

~~~sh
python3 -m research.phase_iv.suite grade --profile scan-repair \
  --trial scan-retry-0-000-A --src problem/target.sv --out judged --prefix "$IV"
~~~

终局与保留检查读取同一份交付，各自重新执行。只用终局结果作为奖励。工具故障需独立处理，保留结果不进入模型反馈。每次操作使用新的输出目录。[门禁与行为证据](../experiments/phase-iv/README.md)区分真实工业信号、公开模型和另行工业复核的范围。这里的本地评分不会启动工业软件。

在操作者进程调用 `suite.run(profile, trial, out, send, prefix)`。两个目录参数使用 `pathlib.Path`。回调 `send(index, body, timeout)` 只接收当前请求序号、含原生工具的模型请求和超时秒数，返回 DeepSeek 兼容响应。请求先落盘，工具执行后记录文件版本和观察，提交后独立评分。操作者负责限制账户、费用和并发，对未收回执的请求先对账。禁止把输出目录、密钥或终局记录传给模型。[回归示例](../tests/test_suite_iv.py)使用公开响应重放控制器，在新工作区重跑实际工具，期间检查每份请求摘要，不调用付费服务。

## 从公开记录重建独立数据包

下例用 [17 个研究批次](../experiments/phase-iv/publication.json)重建独立包。先按[前两份数据包说明](evaluation-dataset.md)生成 `combined` 与 `study`。构建工具会核对这两份清单和 2,610 条历史记录，计算联合来源关系。导出目录只包含本阶段记录，派生起点与父批次一起导出。请保持列出的顺序以便复核摘要。

~~~sh
python3 -m research.phase_iv.delivery released combined study \
  stereo-budget scan-budget pixel-budget page-budget pin-budget \
  stereo-repair scan-repair pixel-repair pin-scope router-design \
  burst-scope stereo-local scan-local pixel-local pixel-line page-path page-revised
pin=14d54537ca1c3f38430d9aecfeb10bdda1caef40456b93c8f0a03e5b12266632
python3 -S released/reader.py released --sha256 "$pin"
python3 -S released/reader.py released --sha256 "$pin" --view repairs --filter family=scan_shadow
python3 -m research.phase_iv.publication released --sha256 "$pin" >recomputed.json
cmp recomputed.json experiments/phase-iv/publication.json
~~~

前两个读取命令只需要复制输出目录和可信摘要，在 Python 标准库环境即可运行。最后两行需要仓库源文件，用来从批次回执核对数据包。该包有 1,640 次启动、1,628 条完整交互、754 次原始成功、748 次确认失败、138 次无判定。[独立复验](../experiments/phase-iv/README.md#行切换时应当比较哪一个像素)确认两份旧成功稿在位宽切换时会报错。保留原奖励，示范候选为 752 条，其中 191 条有完整修复链。不要沿用尚未排除反例的早期导出。只在副本的 `study.jsonl` 末尾追加空格，再使用相同摘要读取，应拒绝加载。核对摘要不能验证服务账单或再次证明功能正确。

- `tasks` 按运行配置去重，`evaluation` 保留逐试次分母，`costs` 分组计算时间和估算费用。
- `trajectories` 保留中断前缀。需要完整记录时加 `--filter reviewed=true`。用 `--filter reward=null` 追查缺失结果。这里的 `failures` 只取可信零奖励。
- `solutions` 是成功交付候选。`repairs` 还要求已送达的真实失败、内容变化、随后同稿复验通过及终局成功。两者重叠。
- 从仓库运行 `python3 -m research.phase_iv.scorecard released --sha256 "$pin"` 可按工程来源、批次与活动复核分母。来源等权按设计系列平均，文件关联组另算。金额按研究预设缓存情景估算，耗时按会话相加，并发时不能当作墙钟。
- 按 `keep_together` 整组隔离。门级测试与旧集合共用三字节的空数组初稿，联合最大组由 2,248 条扩大到 2,440 条。这不表明其参考电路与旧任务相同。加入其他批次时应重算关联，不能把独立导出包的组名直接当成跨包安全划分。

没有精确权重、行为概率和完整采样 Token ID。保留样本用于工程评测、失败诊断与后训练候选审查，不能据此宣称同策略训练数据或训练效果。

### 按设计系列隔离

用 `python3 -m research.phase_iv.isolation combined study released --sha256 "$pin" --hold pin` 将门级测试系列单列。去掉 `--hold pin` 可查看所有设计系列与跨组共享文件。三个输入分别是前两份历史数据包和本次输出，标记为 `prior`、`current` 和 `iv`。

[隔离工具](../research/phase_iv/isolation.py)重算父子关系与规格、初稿、每次实际编辑和提交的文件关联，同时继承各包的原有分组。目标系列标记为 `evaluation`，与它直接或间接相连的其他记录标记为 `quarantine`，不能投入这一对照的学习侧。例如即使只共用空数组初稿，选择门级测试也会隔离 2,248 次历史启动。其余 `separate` 记录还需按质量和用途筛选。未找到文件连接无法排除相似的参考设计、生成器和公开案例带来的污染。这里给出可复核的划分建议，未在这些划分上训练模型。

## 检查本地交付能否独立运行

首次部署时建议运行以下验收。第一条只需开源仿真器，第二条还要上文构建的公开数据包与受信摘要。两者均不访问推理服务。

~~~sh
python3 -m research.phase_iv.acceptance --prefix /path/to/icarus
python3 -m research.phase_iv.acceptance --prefix /path/to/icarus --bundle released --sha256 "$pin"
~~~

[验收程序](../research/phase_iv/acceptance.py)按当前目录逐个重建工作区，核实可见文件恰为规格和交付起点。每个分组选取一个有已知错误的起点，并将同一契约的正确稿和错误稿分别交给终局和保留验证。若指定包中存在该组的完整轨迹，再抽取一条重跑工具、比对每次模型请求摘要和提交文件。报告中的 `replay` 给出实际复验的试次名。没有对应轨迹时省略该字段。它既不重发历史模型请求，也不对全部历史解重新仿真。

### 复核全配置补测

在上述 17 批冻结包之外，运行 `python3 -m research.phase_iv.supplement released`。它从原清单重新选择未运行与仅有空奖励的配置，逐项核对条件、工具操作、反馈、制品和用量。结果见[补测记录](../experiments/phase-iv/README.md#配置覆盖补测)。使用试次名区分独立会话。补测不改变旧包摘要。
