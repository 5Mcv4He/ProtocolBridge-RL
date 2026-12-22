# 换声道时，上一字节的最后一位属于谁

双声道接收器每收满八位才拼出一个字节。先收左声道字节，再收右声道字节，才允许发布一对采样值。现在依次发送 **右七位、左七位、右一位**。三个片段都不完整，一对数据都不该出现。

一份曾获成功的 [Standard 提交](changes.jsonl)（试次 vstd-2-v-ff74e5f6e48cf7）却发出了发布信号。它只检查之前已经收到七位，忘记检查新位是否仍属于原声道。第一次切换拼出虚假的左字节，第二次切换又拼出虚假的右字节。只看接收后的数值，容易漏掉提前一个时钟出现的发布信号。

## 哪些结论需要修订

[现判台账](current.jsonl)沿用全部试次、原始奖励和旧版资格，在[前一版复核](../pin-faults/README.md)上增加声道边界检查。此次没有调用模型。所有新任务和脚本对照都不进入下表。

| 指标 | 本阶段 | 其中 Standard |
|---|---:|---:|
| 启动 | 4,321 | 610 |
| 提交 | 3,980 | 562 |
| 二值判定 | 3,898 | 549 |
| 原成功 | 1,918 | 310 |
| 上版成功 | 1,894 | 308 |
| 现成功 | 1,883 | 307 |
| 现失败 | 2,015 | 242 |
| 空奖励 | 423 | 61 |
| 现修复链 | 508 | 76 |

[全部 84 份声道原成功稿](changes.jsonl)中，前一版撤销的四份都能通过这组新检查，仍然保留原来的反例。余下 80 份里又发现 11 份，含五条原修复链。八份在首段就出错，三份需要更长的同声道连续输入。32 个合法对照都通过，16 个组合缺陷均被检出。各层判据累积使用，公开反馈不变。

[610 次会话离线复验](standard-replay.jsonl)按原请求核对了 4,905 份响应，重新执行全部提交，逐配置结果与新版基线一致。[选择策略](yield.jsonl)按冻结顺序先取首份提交答对 59/122，优先取已收到公开通过的同版本交付答对 90/122，事后检查五次求解中至少有一次成功的配置为 92/122。消耗的位置数分别为 134、317、610，不能按相同成本比较。

[台账按工程活动拆分](summary.jsonl)并保留 [91 项原需求](obligations.jsonl)。读取原始奖励用 reward，读现判用 current_reward，筛选要使用 eligibility。全历史正例复审候选 5,443 条，本阶段 1,428 条，按保守分组排除预留关系后剩 156 条，再排除面板等关系剩 62 条、53 份文件。[输入和交付身份](diversity.jsonl)与前版逐字节相同。最大保守组仍占 14,987/17,090 条可关联记录。不能据此声称跨来源泛化或训练收益。

### 同一初稿，两种规格是否都答对

[重新检查](rules/checks.jsonl)覆盖 648 个历史位置的 647 次首次编辑和 562 次提交。其中四份终稿也在上述 11 份里。210 份终稿符合本侧局部规则，只有 196 份完整通过。[配对汇总](rules/summary.jsonl)采用相同工程对象、相同起点类别和开发轮次，计入未提交。两个规格的求解相互独立。

| 匹配范围 | 位置对数 | 单题通过 | 两侧都通过 | 三轮都双对 |
|---|---:|---:|---:|---:|
| 全部空模块 | 186 | 75/372 | 14 | 0/62 |
| 匹配空模块 | 138 | 38/276 | 4 | 0/46 |
| 匹配骨架 | 138 | 121/276 | 31 | 2/46 |

匹配骨架的双对数从最初 34 降到[上版的 32](../rule-review/README.md)，本次变为 31。去掉任一任务族后，两组双对率差值在 15.87 至 24.56 个百分点间。骨架也提供可用逻辑并减少代码量，无法单独识别架构规划的影响。另一个 24 契约起点对照的结果本次未变。两个研究面板存在重叠。

[共用错误初稿](transition.jsonl)另有 62 对。16 份声道题的评分版本更新，规格、初稿、预算和公开反馈均保持原样。[前后交叉评分](challenge.jsonl)中，11 份真实稿旧版通过，新版只在公开测试通过。给开头的例子加上同声道条件后，新旧检查都通过。另有 [496 项正负对照](gate.jsonl)。这些检查不能替代剩余 61 对的真实求解。

## 怎样找到旧评分漏掉的错误

[比较器](../../../research/phase_v/symbolic.py)将候选电路和合法实现接到同一组输入，要求所有可见输出在每个采样点一致。Yosys 0.72 先检查复位可以释放，再从首拍复位起搜索能使输出不同的二值输入。记分板也可以收到任意被测引脚值。每条反例再由两种合法实现、原稿仿真和独立的周期预测共同核对。

- [首轮](comparisons/profiles.jsonl)覆盖 Standard 的 68 个时钟配置、309 份提交、68 个不同结构的合法对照及 68 个组合缺陷。深度 12 时，52 个含存储器的比较改用寄存器展开。两项超时延长时限后在相同深度得到一致结果。四份无法建立比较电路的提交另作综合检查。
- 原有 121 份失败中，深度 12 能检出 113 份。五份在这个深度未出现差异，另三份存在工具错误。扩展到声道 36 拍和显示器 20 拍后，五份都找到反例，另发现一份原成功稿错误。两个加深面板分别有 6 和 11 次超时，不能当作通过。对开头的例子，13 至 15 拍无差异，16 拍出现反例，包含首拍复位。最短性限于该输入与时钟模型。
- [385 次调用](comparisons/calls.jsonl)包括失败拆分及延期检查，累计 3,123.14 秒。557 个案例位置包括重复深度和一次局部修订。[203 条见证](comparisons/replay.jsonl)均在 Icarus 重现差异，其中 10 条的最早失配位置不同。保留两边的位置，不假定二值求解与四态仿真的初始值相同。有限深度内一致无法证明更长输入上等价。

## 从反例生产两种不同的激励题

**辨识合法规则。** 八个接收器在采样时机、满时覆盖和清除优先级上不同。给所有接收器相同输入，要求观察结果恰好按指定规则分组，且程序尽可能短。[全部 648 个输入](coverage.jsonl)用字节切片和串行状态机独立判定。九种目标共有 32 个最短答案，正确集合互斥。每个目标有空白与共用错误稿两种起点。

**隔离真实缺陷。** 直接把这 32 个答案用在[十份开发错误稿](transfer.jsonl)上，竟然没有一个能发现错误。把输入扩展到 648 个程序和 66 组边界序列，十份代码对应两组错误触发集合、三组逐拍失配位置。七份混淆声道归属，另三份重复使用了上一字节的末位。[单点干预](repairs.jsonl)后的十份稿在每份 24,308 个采样点上均无新差异。这只能支持所测行为。

第二轮因此改变输入范围，允许两段或三段交替声道，加入七位残段、连续十五位和完整十六位等长度。[462 个合法输入](search-controls.jsonl)中，单独触发归属错误有 29 个，单独触发末位复用只有 1 个，同时触发有 4 个。最短分别需要 15、24、23 个数据时钟，各有且仅有一个最优程序。**同时击中两个错误比只击中第二个更短。** 这解释了为何单看检出数量可能掩盖定位难度。

| 任务 | 配置 | 首份答案 | 试一次再选 | 试两次再选 | 试三次再选 |
|---|---:|---:|---:|---:|---:|
| [规则辨识](choices.jsonl) | 18 | 2 | 4 | 6 | 8 |
| [缺陷隔离](search-choices.jsonl) | 6 | 2 | 4 | 6 | 6 |

脚本预先知道每种目标的一份最优答案，忽略规格和初稿，按固定顺序公开测试，直到通过或提交最后一份。表中较短预算按实际编辑顺序截取。三种目标都可以用反馈选对，故应单报首版，不能凭终稿推断读懂了规格。两次终局读取检查同一有限定义，不能当作两份独立证据。

[规则样本](preflight.jsonl)含 18 个不同完整输入、两份初稿、九种标签串。[缺陷和修复样本](fault-preflight.jsonl)另有 16 个输入、12 份初稿和 13 种标签串，六个短样本不超过 1,024 Token。十个修复目标来自开发稿的人工干预，按契约保守关联，不以源码摘要判断功能等价。两批共用工程来源，均隔离为诊断材料。不要把导出的答案、触发条件对照表或其他题目的回执提供给求解者。

## 工业执行范围

[资源对账](accounting.jsonl)在前版基础上增加 71 次 VCS 编译和 71 次仿真，分别累计约 86.21 和 22.60 秒。

- [27 次声道检查](changes-vcs.jsonl)含 11 份反例、五份同任务通过稿、十份合法实现和一份受控修订。与开放仿真一致。
- [14 次规则辨识检查](vcs.jsonl)含两种实现和十二种相邻规则替换。另有 [30 次真实错误检查](search-vcs.jsonl)覆盖十份原稿、十份修订和十份合法对照。每次逐拍核对全部 462 个程序，共 9,634 个采样点。对故障稿，回执中的通过只表示精确重现预测的错误行为。
- 本阶段累计 1,436 次 VCS 编译、1,434 次仿真。可直接关联的正式及研究提交从 426 增至 441/3,980，涉及 438 份文件。抽样有目的性，不能外推全部交付的误奖率。
- [七次工业综合](synthesis.jsonl)共 8.88 秒。四份开放工具报错的设计中，两份在展开阶段停止，两份各保留两个电平敏感的存储元件。工具返回码均为零，必须检查阶段标志。对其中一份补齐组合逻辑默认值后，锁存器由二降至零，另一合法设计为零，专门的存储对照为一。修订在 12 拍比较内无差异。结构检查未计为功能复验，也未改变功能奖励。

## 独立复算

从仓库根目录运行。仅列题和读取结果无需商业软件。仿真使用 Icarus Verilog 13，PB_IV 为安装前缀。新目录不能与已有证据重名。评测端保存题号和答案，求解者只看导出的两个文件。

~~~sh
python3 -m research.phase_v.snapshots channel-change summary --axis activity
python3 -m research.phase_v.reference --channels
python3 -m research.phase_v.diagnostic --stereo list
python3 -m research.phase_v.diagnostic --search list > problems.jsonl
K=$(python3 -c 'import json; print(json.loads(open("problems.jsonl").readline())["config"])')
python3 -m research.phase_v.diagnostic --search start "$K" draft
python3 -m research.phase_v.diagnostic --search score "$K" draft/stimulus.json
python3 -m research.phase_v.channel_repairs start repair --trial media-round1-005
python3 -m research.phase_v.channel_repairs score grade.jsonl --trial media-round1-005 --src repair/target.sv --prefix "$PB_IV"
~~~

空数组应得空奖励，原始修复稿应得零。接入 [Agent](../../../docs/engineering-suite.md) 时给 diagnostic.interact 的 panel 传入 stereo、search 或 clockv5。封存后用相应面板的 first 查看首次编辑是否发生在反馈前。

先按[上版联合重建](../pin-faults/README.md#独立复算)取得 latest 和 versions.jsonl。以下新目录 joint 的 boundaries 子目录对应上版的 revised，当前版本保存在 revised。复验没有联网模型请求。

~~~sh
D=experiments/phase-v/channel-change
python3 -m research.phase_v.snapshots channel-change build latest versions.jsonl joint --prefix "$PB_IV"
python3 -m research.phase_v.snapshots channel-change trace joint media-round1-005
python3 -m research.phase_v.channel_report joint/boundaries accounting.jsonl --prefix "$PB_IV"
cmp accounting.jsonl "$D/accounting.jsonl"
python3 -m research.phase_v.rule_revision joint/revised rules --channels --prefix "$PB_IV"
cmp rules/summary.jsonl "$D/rules/summary.jsonl"
python3 -m research.phase_v.channel_pairs joint/boundaries pairs "$PB_IV"
python3 -m research.phase_v.replay replay --channels --standard --prefix "$PB_IV"
cmp replay/comparison.jsonl "$D/standard-replay.jsonl"
python3 -m research.phase_v.symbolic_audit replay "$D/comparisons/calls.jsonl" checked --prefix "$PB_IV"
cmp checked/replay.jsonl "$D/comparisons/replay.jsonl"
~~~

重新求解有界问题可运行 `python3 -m research.phase_v.symbolic_audit run "$YOSYS" proofs`，再运行 `python3 -m research.phase_v.symbolic_audit collect proofs observations --prefix "$PB_IV"`。求解时间、超时和反例选择可变。商业日志仅保留摘要和必要计量。

按[上版数据检查](../pin-faults/README.md#独立复算)从 joint/boundaries 生成 ids 和 partition。历史关联边、冻结词表和旧资格仅用于检查暴露，现判资格另读新版。两版身份文件摘要相同。

~~~sh
python3 -m research.phase_v.repeat_yield joint/revised ids/identities.jsonl yield.jsonl --channels
python3 -m research.phase_v.stereo_data --prefix "$PB_IV" "$TOKENIZER" export calibration.jsonl
python3 -m research.phase_v.stereo_data --faults --prefix "$PB_IV" "$TOKENIZER" export fault-controls.jsonl
python3 -m research.phase_v.stereo_data --faults --prefix "$PB_IV" "$TOKENIZER" review joint/boundaries ids/identities.jsonl partition/edges.jsonl review
cmp review/fault-preflight.jsonl "$D/fault-preflight.jsonl"
~~~
