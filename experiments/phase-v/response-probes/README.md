# 两拍读完，为什么还占着位置

一个读请求需要返回两拍数据。第一拍发完，电路已经把地址加了四，表示还剩一拍的状态却没有更新。第二拍到了，电路又把它当成第一拍，始终不肯释放位置。两份真实提交都出现了这个现象。一份把标记重新写成 1，另一份漏掉了赋值。

这给验证工程师留下两个不同的问题。怎样写一个尽量短的程序，区分几种合法的设备规则？如果设备本身有错，同一个程序能找出哪些错误？[逐次结果](summary.jsonl)给出的一个反例是，**所有正常收尾的测试都通过，仍可能在中途取消请求时留下错误输出**。

这里复用两个已有工程对象，提供三类测试生成任务、15 份契约和 30 个起点配置。它们只用于诊断。[后续实验](../probe-study/README.md)给出两个起点下的模型成绩。下文列出的答案和工程控制只供评测端使用。

## 从历史失败定位验证缺口

[Standard](../selection-review/README.md) 有 30 个配置在五次启动中均未成功。[逐项记录](misses.jsonl)保留 150 次启动，127 份提交中 94 份引脚不符、28 份检出不足、5 份无效。其余 23 次达到动作上限未提交。

我们扩大到 Standard 中全部 17 个按时钟采样的任务族，包括成功过的配置。68 个配置共启动 340 次，309 份提交逐拍检查。每个配置都用合法实现、仅反转复位时输出、仅反转非复位时输出三种控制，检查分类是否准确。完整记录每个采样点是否出错，比第一次出错就停止多提供了哪些信息？

- [原终局采样](maps.jsonl)中，190 份没有差异，83 份仅在非复位时不同，9 份仅在复位时不同，27 份两者都有。190 份中另有两份在[独立边界检查](../README.md#复查公开通过和终评通过的两类风险)中撤奖，保留原判和现判。
- 34 份首处差异出现在复位期间，其中 25 份还存在其他差异。对这 25 份，即使比较器忽略复位输出，仍会观察到不符。此结论只描述原采样，不能判断修改复位逻辑后的内部状态。

## 第一次生产 · 区分合法规则

[任务生成器](../../../task_families/response_slots/probes.py)把读桥和双标签返回通路各自变成四台可比较的设备。每台设备采用一种接单时机和一种出错处理方式。求解者交付一个最短的指令数组，让输出恰好按照指定规则分组。只区分接单时机时，具有相同接单规则的两台设备必须看起来完全一样。联合区分则要求四条输出记录互不相同。

|同一初稿下的目标|只区分接单|只区分错误|联合区分|
|---|---:|---:|---:|
|有序读桥|7 拍，1 解|4 拍，1 解|7 拍，3 解|
|双标签，允许单独发起|3 拍，8 解|3 拍，4 解|3 拍，4 解|
|双标签，起始两拍分配两个标签|6 拍，576 解|6 拍，240 解|6 拍，1,392 解|

[事务枚举](../../../task_families/response_slots/enumerate_probes.py)从未完成请求推导合法程序和最短答案。[另一路计算](../../../research/phase_v/response_gate.py)逐条驱动引脚模型，穷举长度上限内全部 [3,126,648 个非空指令串](universe.jsonl)，确认 208 个读桥程序和 5,664 个双标签程序合法。双标签有 1,240 个程序只能区分六对设备中的五对。仅观察到不同输出，仍可能把两台设备混为一谈。[答案集合](coverage.jsonl)按指令序列计数，忽略 JSON 排版。

对两个对象分别用两种 RTL 写法实现四台设备，真实仿真所有合法程序。另外逐对把一台错接为另一台，检查首个偏差的拍号和引脚值。见 [Icarus](open.jsonl)、[VCS](vcs.jsonl) 和 [67 组交付控制](controls.jsonl)。

### 不读规格能选对多少题

[测试脚本](../../../research/phase_v/response_selection.py)预先拿到九题各一份正确答案。所有会话使用同一顺序，按接口分组后按摘要排序。脚本调用读取工具，但不使用文件内容。一次只尝试一份答案，通过即提交，额度用完可直接提交下一份。第二种策略还会根据首次测试是否返回输入无效，选择尝试另一个接口的候选。

|可利用的公开结果|首次编辑|一次测试后|两次测试后|三次测试后|
|---|---:|---:|---:|---:|
|仅通过与否|2/18|4/18|6/18|8/18|
|另分无效与功能失败|2/18|6/18|10/18|14/18|

[36 个脚本会话](choices.jsonl)都走了实际四动作接口和终评。前三列按各自的编辑顺序和全部最短答案复算，末列直接使用终评。只看通过与否时有 6 份终稿无效，仍计入分母。两组均可见相同反馈，区别在脚本如何使用反馈。功能失败统一对外返回 `insufficient_detection`，防止细分类别被旧控制器误记成环境故障。此实验测的是有备选答案时的选择机会。应将无先行测试的首次编辑与交互后的最终成绩分开分析。

## 第二次生产 · 从真实错误推导取消测试

在 Standard 六个返回通路设计配置的 30 次启动中，29 次提交，1 次未交。把各自接口的所有合法短程序用于这些历史文件，每个程序前都施加一次复位。[完整筛查](transfer.jsonl)中，12 份原成功稿未出现差异，15 份在非复位拍出错，2 份只在复位时出错。非复位拍包括末尾的空闲检查。

逐份另开仿真，失败稿取筛查中最短的非复位反例，只有复位差异时取最短合法程序。检查非复位现象时仍驱动复位，只跳过该拍的输出比较。成功稿每个适用目标取一个最短见证。[VCS](samples-vcs.jsonl) 与 [Icarus](samples-open.jsonl) 对这 29 份文件的采样结果一致。这里检验了选定输入，不能据此宣称跨工具全域等价。

其中 `vstd-2-v-ee582824534ea6` 和 `vstd-5-v-ee582824534ea6` 对三拍程序 `A00` 都没能在第二次返回时结束。第一代四种三拍联合区分答案都漏掉了这两份稿的非复位问题。要求并发时，1,392 个联合最短答案中有 480 个能触发。于是对[两份源稿分别干预](../../../research/phase_v/response_mechanism.py)，交叉改变首拍后的剩余拍数和复位期间的占用输出。下表逐行给出每种写法的结果，不能将两份同源稿当作独立工程来源。

|首拍后推进|复位时占用归零|正常收尾程序的非复位偏差拍数|另加中途取消时出错|原终局偏差拍数|
|---|---|---:|---|---:|
|否|否|7,088|是|256|
|否|是|7,088|否|218|
|是|否|0|是|37|
|是|是|0|否|0|

[开放复验](beat-open.jsonl)还记录公开测试与保留输入的结果。另写一个按标签保存地址和剩余拍数的预测器，把不递减的错误表示成无限剩余拍数。每种变体预先复位一拍，再比较 45,219 拍，包括新增三拍分配、取消和空闲。[工业记录](beat-vcs.jsonl)的通过表示错误预测和实际引脚相符。原模型提交及奖励保持不变。

[取消任务](../../../task_families/response_slots/cancellation.py)要求区分推进故障、复位故障或者两者的组合。原设计必须在末尾空闲，错误设计可以卡住。比如 `A00C` 只能在未推进的设备上暴露取消时的占用输出。要区分四种情况，可以先分配并取消，再观察新请求的两次返回。双标签版本要求开头分配两个标签。

[19,530 个非空指令串](cancel-universe.jsonl)中有 388 个满足通用调度约束。再按标签和区分目标筛选，六个目标共 21 个最短解。[126 次交叉评分](cancel-controls.jsonl)中，21 次目标匹配，105 次被拒绝。公开测试与终评分别使用两份真实稿派生的不同结构，检查四个故障组合。两种仿真器都逐一验证全部合法程序，另有 16 次单项故障切换，必须命中约定的第一处偏差。见[开放回执](cancel-open.jsonl)和[工业回执](cancel-vcs.jsonl)。

### 数据隔离与可用范围

两代任务内部各自不存在一份最短答案通吃两题的情况。**跨代却有 13 个答案重合**。推进故障的单标签最短解及全部 12 个双标签最短解也能区分第一代的接单规则。这些配对不能用于声称必须读懂规格才能答对两题。

[隔离检查](exposures.jsonl)使用冻结分词器复核两个起点下共 4,500 个规范答案位置，涵盖 2,237 个不同指令序列。没有枚举所有等价文本拼写。[导出](preflight.jsonl)每个配置只取一份控制，30 份完整输入、4 种初稿、15 种答案集合、13 种实际选用的答案标签，共 13,538 个词元。目标部分 366 个词元，按标签去重后 159 个。两个既有对象、共用初稿和派生关系形成一个保守隔离组。全部保留诊断身份，不能拆出独立训练与评测集。第二代已经使用 Standard 失败稿做开发。

[工业核算](summary.jsonl)把控制和历史文件抽查分开。两代任务及故障分析共 77 次 VCS 编译和仿真，编译累计 93.560 秒，仿真累计 24.757 秒，包含 29 次历史最终提交复验。按试次关联，3 次与旧抽查重叠，故覆盖从 400/3,980 增至 426/3,980，对应 423 份不同文件。同一稿的多次干预不扩大分母。

## 复现

从仓库根目录运行。按[操作说明](../../../docs/engineering-suite.md)设置 Icarus 前缀。先查看[首批目录](panel.jsonl)或[取消测试目录](cancel-panel.jsonl)。以下示例给第一个读桥目标提交一份七拍控制，只在验收时使用。

```bash
python3 -m research.phase_v.diagnostic --responses list > probes.jsonl
C=$(python3 -c 'import json; print(json.loads(open("probes.jsonl").readline())["config"])')
python3 -m research.phase_v.diagnostic --responses start "$C" draft
printf '["A","A","O","R","W","O","R"]\n' > draft/stimulus.json
python3 -m research.phase_v.diagnostic --responses --prefix "$PB_IV" score "$C" draft/stimulus.json
```

无法解析或超出输入格式的提交记为空，合法格式但非法调度、错误区分或非最短记 0，符合全部条件记 1。仿真与判据不符应中止复核。终评与保留检查共用规则和实现，只能说明执行一致性。旧版成绩不因诊断结果而变化。

按[联合数据重建说明](../pin-faults/README.md#独立复算)准备 `joint/revised`。下列命令重新计算工程结果，商业部分校验冻结证据，重新执行开放仿真。计时不要求逐字节相同。

```bash
python3 -m research.phase_v.response_gate gate --prefix "$PB_IV" --exhaustive
python3 -m research.phase_v.standard_faults fault --prefix "$PB_IV"
python3 -m research.phase_v.response_history transfer.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.response_selection choices.jsonl --prefix "$PB_IV"
python3 -m research.phase_v.response_report joint/revised summary.jsonl --prefix "$PB_IV"
D=experiments/phase-v/response-probes
for name in controls coverage universe; do cmp "gate/$name.jsonl" "$D/$name.jsonl" || exit 1; done
for name in maps misses; do cmp "fault/$name.jsonl" "$D/$name.jsonl" || exit 1; done
for name in transfer choices summary; do cmp "$name.jsonl" "$D/$name.jsonl" || exit 1; done
```

另按[分区复核说明](../session/README.md#怎样重建和核验导出)准备词表、身份表和基线关联。导出必须整组通过摘要校验。

```bash
python3 -m research.phase_v.response_data --prefix "$PB_IV" "$TOKENIZER" review joint/revised ids/identities.jsonl partition/edges.jsonl check
for name in exposures preflight; do cmp "check/$name.jsonl" "experiments/phase-v/response-probes/$name.jsonl" || exit 1; done
python3 -m research.phase_v.response_data --prefix "$PB_IV" "$TOKENIZER" export response-controls.jsonl
```
