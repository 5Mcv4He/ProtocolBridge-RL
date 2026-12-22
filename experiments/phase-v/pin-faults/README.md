# 哪些错误能穿过两层检查

一个设备已经存好一对左右声道采样。处理器取走它时，第三个字节也刚好到齐。此时还没有下一对，旧结果必须退出。一个设计和另一个检查器都漏掉了这次取走操作。分别用旧终评和保留测试检查，两份都通过了。

[独立周期表](../../../research/phase_v/boundary_checks.py)按字节数、消费拍和页校验关系计算期望值，再与原来的逐拍状态预测器核对。这次复审撤销了六项开发集成功。原始奖励保留。所有新增验证、回放和研究者修订均不计为模型求解。

## 为什么需要改变真实输入

检查器根据请求历史预测输出，看到错误引脚就应报警。只翻转观察到的输出，不能让检查器走过它从未遇到的请求历史。

| 检查 | 受测对象及结果 | 局限 |
|---|---|---|
| [观察引脚扰动](traces.jsonl) | 17 个任务族的 62 种检查器。1,417 次启动中 1,282 份可执行，累计 6,960,942 个采样点。复现 713 份旧失败中的 695 份 | 562 份首先误报，125 份首先输出未知值，8 份首先漏报。旧版仍判成功的 569 份全部通过 |
| [真实输入扰动](edges.jsonl) | 对上一步无差异的 587 份检查器，从最近复位重放，逐拍翻转一个非复位的单比特输入，最多再观察三拍。复现另 8 份旧失败，发现 2 份误奖 | 248 份合法设计与检查器对照通过。相同方法检查 [677 份成功设计](designs.jsonl)，发现另 3 份误奖 |
| [定向冲突](overlap.jsonl) | 为余下 10 份错误增加复位与返回、寄存器延后写入、显示行重试。10 份均复现，276 份既有成功和 56 份合法对照通过 | 另有 3 份之前可复现的错误在这组测试上通过。必须保留前两组 |
| [独立交付窗口](combined.jsonl) | 两个任务族、24 个设计与检查器契约、48 个合法对照、124 次原始成功。复核前面 5 份误奖，再找到第 6 份 | 只覆盖列明的事务边界。旧版已经撤销的一份成功在这组检查上通过，仍维持撤销 |

第一组排除 124 次未完成、6 份编译错误和 5 份无效交付。[汇总](coverage.jsonl)中 713/713 是逐轮追查已知失败的样本内结果，不能估计对未知错误的检出率。单比特扫描在每一拍覆盖每个观察位，前面各拍也可能有扰动。另含无扰动、相邻双位和突发翻转。

[缩短后的十个反例](reduced.jsonl)只用公开规则另行构造。反复删除前缀中的单拍并清零非复位字段，直到无法这样进一步缩短且仍在末拍得到相同报警值。七条突发读检查器错误都可以用复位时出现返回信号触发，其中六条仅需一拍。寄存器错误在复位时输出未知值。两条显示错误涉及提前行尾后重新接收。按原稿和输入去重的 [9 次 VCS 复查](reduced-vcs.jsonl)都复现。缩短过程不保证全局最短或唯一原因。

## 六份误奖与新修复题

| 开发试次 | 交付 | 反例 |
|---|---|---|
| handoffs-round1-018 | 设计 | 页尾取消仍报告丢失 |
| handoffs-round3-006 | 设计 | 空槽确认与有效页完成同拍，结果未置为可读 |
| handoffs-round3-046 | 检查器 | 忙时应忽略新的起始标志，却把末字节当作页头 |
| media-round1-035 | 检查器 | 发布后未消耗左声道，再次配对 |
| media-round2-063 | 检查器 | 收齐第三字节时漏掉取走操作 |
| media-round3-056 | 设计 | 同一取走条件下继续保留旧结果 |

[首轮窗口](windows.jsonl)检出四份，加入页尾确认与取消后检出六份。[第一组](windows-vcs.jsonl)与[第二组](combined-vcs.jsonl)工业复验共比较六份原稿与六份研究者修订稿。两种仿真器一致，独立功能判断来自周期表。每题[另测两种合法实现](repairs.jsonl)。原稿全都通过旧终评和保留检查，在新边界检查失败。人工修改通过三层检查，不能据此推断其全部行为正确。[目录入口复验](catalog-check.jsonl)也逐份区分了原稿和修改稿。

[共用初稿运行器](../../../docs/specification-pairs.md#多周期的反事实任务)也复现了同样的盲区。[新旧判据](challenge.jsonl)分别对六份原稿及研究者修改做公开、终局与保留检查。公开结果不变，新终局和保留检查均拒绝六份原稿。124 个问题中有 [24 个配置](transition.jsonl)更新评分身份。[496 次门禁检查](gate.jsonl)覆盖每题两份合法实现、初稿与对侧实现。对照使用研究者与历史材料，不增加已求解配置数。

## 检查器会漏掉哪一位

从开发集[194 条真实失败](parents.jsonl)中找到两两可比较的检查器。给出同一份正常记录及两段代码，只改变要求分析的对象。求解者须在首次误报那一拍翻转一个观察位，使错误检查器保持沉默，而合法检查器仍能检出。每题在这一拍枚举所有单比特选择，只有一个正确答案。[开放门禁](controls.jsonl)对 33 对问题逐个检查正确答案、对侧答案、提前一拍和错误类型。[工业复验](industrial.jsonl)把正常设备、合法检查器、真实错误检查器一起运行。

[留出整对再猜答案](shortcuts.jsonl)时，最常见答案答对 7/66，相同端口布局答对 10/58，相同记录与布局答对 9/30。没有同类的题不计相应分母。[按指定检查器的观察信号出现次数猜引脚](baselines.jsonl)，固定周期 1 和位 0，答对 9/66。以上方法均未同时答对一整对。57 题目标是单比特信号，61 题目标位为 0。只看位号会严重高估能力。

[双检查器](features.jsonl)和[单检查器](single.jsonl)逐项共用答案、记录和验收方法。前者有 66 种完整输入、一个初稿、23 种数值记录、41 种标签 Token 串，覆盖 12 个既有任务族。单检查器版本移除对侧程序，合并每拍的数值列，保留目标代码和全部信号。按固定单轮模板计算，完整样本在 2,048 Token 内由 2/66 增至 57/66，总量从 177,639 降至 114,392，答案均合计 1,095 Token。单检查器降低了选择对象的要求，不宜合并计算。两种题面和六份修复起点均限诊断，尚无新模型求解。按[配对评测说明](../../../docs/specification-pairs.md#如何比较换目标和换题面)可重新评分并复核[三组程序对照](panel-controls.jsonl)。

## 联合数据与使用边界

[当前台账](current.jsonl)在[前一版](../clocked/README.md)上增加 control-boundaries-v4。合并历史共 17,541 条记录、17,446 条完整交互。下表仅计本阶段，分组结果见[自动报告](summary.jsonl)。

| 口径 | 记录 |
|---|---:|
| 启动 / 完整交互 / 提交 | 4,321 / 4,317 / 3,980 |
| 二值 / 提交后无判定 / 未提交 | 3,898 / 82 / 341 |
| 原成功 / 失败 / 空奖励 | 1,918 / 1,980 / 423 |
| 修订成功 / 失败 / 空奖励 | 1,894 / 2,004 / 423 |
| 成功占启动 / 占二值 | 43.83% / 48.59% |
| 完整修复链 / 未同版公开测试终稿 | 513 / 1,658 |

[撤奖对历史研究的影响](../rule-review/README.md)逐条核对 648 次启动的首次编辑与终稿，另外复算了 24 契约的起点对照。

[标准面板](../README.md#五次独立启动的实测基线)仍为 308/610。仅[离线回放](replay.jsonl) Quick 的 80 次及标准中本次判据覆盖的 40 次。核对了原始请求摘要、120 次交互结果及 108 份提交的独立重评。61 次成功、107 次二值判定，逐项一致。

原始奖励读 reward，现判读 current_reward，复审资格读 eligibility。保留的原始 candidate 字段不能用于筛选。全历史 5,453 条正例可复审，其中本阶段 1,438 条。排除预留同源后本阶段余 156 条，再排除评测等关联后余 62 条。[单轮身份](diversity.jsonl)保留 1,328 种输入、789 份初稿、3,758 份交付及 3,725 种标签串。[包含关系审计](partition.jsonl)在加入两种检查器题面和六份修复题后识别 808 条标签与输入的包含关系，未再缩小这 62 条。17,090 条可关联记录中最大组占 14,987 条。不能据此认定跨来源泛化或训练收益。

[91 项需求](obligations.jsonl)原始缺观测 32 项、缺入口 9 项和缺重复 25 项均已获得对应证据，另见[重复核查](confirmations.jsonl)。原始基础对象不足、第二来源不足、文件类型不足分别仍有 15、46、42 项，加上取得观测后暴露的新缺口共 56、88、83 项，类别重叠。

[工业计量](industry.jsonl)新增 87 次 VCS 编译与仿真，分别累计 106.84 秒和 27.99 秒。累计 1,095 次编译、1,093 次仿真，两次编译失败，另有 DC 96 次、Formality 40 次、HSPICE 12 次。直接绑定 400/3,980 次提交、397 个不同文件，包括错误检查器在派生测试中的执行。研究者改稿不增加模型提交分母。模型调用与费用沿用[已冻结计量](../clocked/README.md#当前可重建的联合结果)。

## 独立复算

在隔离环境用全新输出目录，PB_IV 指向 Icarus Verilog 13 安装前缀。评测端仅向求解者公开导出的两个文件，不能开放参考实现、控制回执或其他归档。下例修复题直接评原稿应得 0。

~~~sh
python3 -m research.phase_v.snapshots pin-faults summary --axis activity
python3 -m research.phase_v.pin_report start --trial handoffs-round3-046 --out exercise
python3 -m research.phase_v.pin_report score --trial handoffs-round3-046 --src exercise/target.sv --prefix "$PB_IV"
~~~

按[历史重建指南](../../phase-iv6/README.md#一次重建全部已发布面板)取得 latest，运行以下命令。joint/clocked 保存上版判据，joint/revised 保存修订。商业工具回执仅校对，不重新调用商业工具或模型。

~~~sh
python3 -m research.phase_v.history . latest/ledger.jsonl versions.jsonl
python3 -m research.phase_v.snapshots pin-faults build latest versions.jsonl joint --prefix "$PB_IV"
python3 -m research.phase_v.snapshots pin-faults trace joint handoffs-round3-046
python3 -m research.phase_v.pin_report audit --root joint/revised --prefix "$PB_IV" --out review
python3 -m research.phase_v.pin_quality joint check --prefix "$PB_IV"
python3 -m research.phase_v.replay replay --boundaries --prefix "$PB_IV"
cmp replay/comparison.jsonl experiments/phase-v/pin-faults/replay.jsonl
~~~

完整重跑扰动实验时依次执行下列命令。按[分词器说明](../README.md#从文件数到实际行为)设置 TOKENIZER 以复核输入隔离。各命令输出可与本目录同名文件核对。

~~~sh
python3 -m research.phase_v.pin_faults joint/clocked sweep --prefix "$PB_IV"
python3 -m research.phase_v.input_edges joint/clocked edges.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.input_edges joint/clocked designs.jsonl --designs --prefix "$PB_IV"
python3 -m research.phase_v.overlap joint/clocked overlap.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.escape_entry controls --prefix "$PB_IV"
python3 -m research.phase_v.escape_analysis "$TOKENIZER" features
python3 -m research.phase_v.escape_compact verify --tokenizer "$TOKENIZER" --out single.jsonl
E=experiments/phase-v
python3 -m research.phase_v.diversity joint/revised "$E/development/atlas3603.jsonl" "$TOKENIZER" ids --sha256 "$(shasum -a 256 "$E/pin-faults/current.jsonl" | cut -d' ' -f1)" --formal "$E/formal/formal.jsonl" --extra "$E/supplement/extra-38.jsonl"
python3 -m research.phase_v.containment joint/revised ids/identities.jsonl "$TOKENIZER" partition --boundaries
cmp partition/summary.jsonl "$E/pin-faults/partition.jsonl"
~~~
