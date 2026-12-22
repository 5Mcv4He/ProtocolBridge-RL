# 修好复位检查后，视频数据还对吗

一个显示接口每帧有三行，每行五个像素。记分板是检查硬件的程序。它根据真实输入自行计算一帧的按位异或值，发现观察到的输出与预期不同就报警。一份[真实初稿](../development/alarm-round2-from000/records.jsonl)在复位期间完全关闭报警。规格只允许忽略数据，仍须检查控制引脚。

模型修好了复位，但把每一行结束当成可以输出数据的时刻。**局部检查从错 1,792 处变为全部正确，整稿仍然失败。** 沿用初稿、只改一行报警逻辑反而能通过。这说明测量修复时需要同时观察原有正确行为。

## 怎样区分理解规格与沿用代码

[上一组维护实验](../paired/README.md#原稿可能已经正确)中，五份真实交付有相同的复位盲区。把每份交付当作初稿，增加一份采样接收器的构造错误稿。在相同的引脚、时钟与设计行为下，只改变允许忽略数据的时段。六份初稿各有三份规格，共 [18 个诊断输入](../paired/monitor.jsonl)。每个对象只取一份初稿进入真实求解，显示接口取最早符合条件的交付。其余四份保留为工程对照。不同版本、参考实现及父稿必须整组隔离。

| 应检查哪些观测 | 显示接口正确 / 启动 | 采样接收器正确 / 启动 |
|---|---:|---:|
| 所有周期检查全部引脚 | 1/3 | 3/3 |
| 仅复位期间忽略数据 | 1/3 | 0/3 |
| 复位及解除后第一拍忽略数据 | 0/3 | 1/3 |

每题独立求解三次。服务标识为 `deepseek-flash`，同一套读、改、测试和提交权限，最多 16 个动作、16 个请求和 3 次公开测试。不能确认底层权重恒定。[四批回执](../development/alarm-4.jsonl)包括全部 18 次启动，15 次提交，6 次成功、9 次失败、3 次未提交。同对象同轮的三条规则全对为 0/6。轮次只用于对齐，不代表共享随机种子。两类对象和六个条件不足以推断普遍难度。

**不读规格能得多少分？** [事后构造的两条补丁规则](../../../research/phase_v/alarm_blind.py)只读初稿。找到唯一一处关闭报警的赋值，分别替换为“任意观测引脚为高就报警”和“任意单比特观测引脚为高就报警”。前者只在第一条规格通过 6/6，后者只在第二条规格通过 6/6，其余均为 0/6。[两种程序](blind.jsonl)各答对 6/18，均无一份初稿能同时答对两条规则。只取模型使用的两份初稿时，每个程序也都是 2/6。重复三遍会与模型的总正确数相同，却完全无法做对第三条规则。清单与补丁表按 `initial` 关联，使用规范封装后的初稿身份。与运行回执核对文件字节时用补丁表的 `initial_sha256`。重复运行确定性程序不增加样本。不能凭相同分数断定模型使用了同一方法。

[逐稿换规则](crossed.jsonl)对 15 份交付分别执行三条规则的终局和保留检查。6 份成功稿只符合指定规则，9 份失败稿换规则仍然失败。另有一份公开通过、终局失败的稿件。对其执行[三拍反例](../../../research/phase_v/alarm_disagreement.py)及[双实现复核](../paired/disagreement-alarm-round1-001.jsonl)，保留零奖励。该例说明公开通过不能代替独立终评。

## 如何找出模型改坏的部分

[独立引脚实验](../../../research/phase_v/alarm_windows.py)先复位、启动一次事务，再在中途复位。此时设备预期输出全零。分别在取消当拍、解除第一拍和第二拍枚举整个观测字。每次只扰动一个周期，按每位报警结果对比初稿与交付。显示接口每个窗口有 2,048 个组合，接收器有 8,192 个。在相邻规则间，只有全部控制位为零且数据非零的 255 种组合应改变报警结果。每种规则的两种合法实现均经此检查。

[行为变化](windows.jsonl)中，15 份交付有 13 份修复至少一个输入，3 份引入新错误，7 份全部通过这些窗口。枚举覆盖固定历史下的观测字，并未穷尽输入历史。在局部通过的 7 份中，`alarm-round2-001` 没有通过完整评分。于是进一步[构造完整帧](../../../research/phase_v/alarm_transfer.py)，只在选定像素输入 1，其余输入 0。这样能直接从脉冲个数判断预期异或值。

| 终稿上恢复的逻辑 | 仍能触发误报的输入示例 |
|---|---|
| 只限制为最后一行输出 | 最后一像素单独为 1 |
| 再把当拍像素计入输出 | 第一像素单独为 1，跨行累积丢失 |
| 再保留此前各行的累积 | 六组定向输入、公开、终局和保留检查均通过 |

[八种组合](transfer.jsonl)用位 0、1、2 分别表示这三项修改。八种里只有全部修改通过。另两项对照是初稿和初稿的单行修复。[十次工业终局复查](transfer-vcs.jsonl)与开放仿真一致。两种仿真共用终局激励，独立功能依据来自固定历史下的枚举和脉冲实验。此处是观察结果后设计的局部干预，不能据此把所有失败归因于重写代码。修复对照没有产生额外模型启动。

## 当前联合数据

[可复算统计](summary.jsonl)在[原快照](../results/README.md)的 3,995 次上加入[补齐的 20 次](../closed/README.md)、[配对的 228 次](../paired/README.md)和本组 18 次。开发、校准、历史补测、标准和诊断分别为 3,057、240、108、610 和 246 次。正式面板单独按冻结条件计分。

| Phase V 统计 | 数量 |
|---|---:|
| 启动 / 完整交互 / 提交 | 4,261 / 4,257 / 3,941 |
| 有二值结果 / 提交后空奖励 / 未提交 | 3,875 / 66 / 320 |
| 原始成功 / 失败 / 空奖励 | 1,916 / 1,959 / 386 |
| 修订成功 / 失败 / 空奖励 | 1,898 / 1,977 / 386 |
| 修订成功占启动 / 占二值 | 44.54% / 48.98% |
| 修订完整修复链 / 未经同版本公开测试的终稿 | 512 / 1,633 |

[原判与修订](current.jsonl)保留 18 项误通过的修订关系。36,270 次请求共 139,257,845 Token，含 118,459,661 个缓存命中及 11,560,651 个输出 Token。按冻结峰值费率情景估算为 115.70 元，不能当作实际账单。累计请求 37,654 秒，判分 14,672 秒，批次历时相加 33,675 秒。并发、重叠与独立复验使这些时间不能相加充当项目墙钟。

[工业计量](industry.jsonl)包含 936 次 VCS 编译和 934 次仿真，2 次编译未成功。另有 96 次 DC 综合、40 次 Formality 等价检查和 12 次 HSPICE 电路仿真。按试次与文件双重绑定，有 302/3,941 次提交接受 VCS 补充仿真，涉及 299 个不同文件。另有一份文件只能按内容关联。抽查优先关注风险，控制、变体与重复复验都不增加抽样试次数。

[91 项原需求](obligations.jsonl)与[新增证据](confirmations.jsonl)分别计数。缺少观测的 32 项、缺少当前入口的 9 项和重复不足的 25 项均已补齐。原有基础对象不足 17 项仍有 15 项，缺第二来源 47 项仍有 46 项，交付形式单一或未知 49 项仍有 43 项。随着原先未测的需求取得证据，三类缺口另暴露 41、42、41 项。各项可能重叠。[扩展目录](../extended.jsonl)的 1,125 项配置中有 1,003 项完成三次交互，27 项五次，95 项八次。正式评测仍只取[冻结启动](../README.md#五次独立启动的实测基线)。

合并历史后有 17,481 条记录、17,386 条完整交互。保守来源图中，451 条缺失关联，最大组占 14,927/17,030，共 20 组。[输入和标签](diversity.jsonl)使用固定单轮格式重建本阶段 1,314 种输入、783 份初稿和 384 个任务标识。3,720 种交付文件对应 3,687 种标签 Token 串，33 组标签分别对应多个文件。文件、任务标识与行为函数不能互换。[跨字段检查](containment.jsonl)找到 542 条标签与提示关联。诊断交付排除在训练候选之外。本阶段 1,444 条正例可复审，排除预留同源后有 156 条，再去掉评测组和诊断关联后有 62 条。没有证明这些候选不存在语义泄漏或具有训练收益。

## 独立复算

在仓库根目录可直接执行前两条命令。重建联合数据需先按[历史说明](../../phase-iv6/README.md#一次重建全部已发布面板)生成 latest，使用新的输出目录，PB_IV 指向 Icarus Verilog 13 安装前缀。无需密钥。最后一组复验会执行归档硬件代码，宜在隔离工作区运行，只核对已归档的工业回执。

~~~sh
python3 -m research.phase_v.snapshots monitor summary
python3 -m research.phase_v.snapshots monitor summary --axis activity
python3 -m research.phase_v.history . latest/ledger.jsonl versions.jsonl
python3 -m research.phase_v.snapshots monitor build latest versions.jsonl joint-monitor --prefix "$PB_IV"
python3 -m research.phase_v.snapshots monitor trace joint-monitor alarm-round2-001
python3 -m research.phase_v.alarm_assessment joint-monitor/revised verify-monitor --prefix "$PB_IV"
python3 -m research.phase_v.alarm_blind blind.jsonl --prefix "$PB_IV"
cmp blind.jsonl experiments/phase-v/monitor/blind.jsonl
cmp verify-monitor/controls.jsonl experiments/phase-v/paired/monitor-open.jsonl
for t in crossed windows transfer industry; do
  cmp verify-monitor/$t.jsonl experiments/phase-v/monitor/$t.jsonl
done
~~~

单独试做一题时，取首行的公开起点。这里用原稿作为负对照，应得到 0。求解者只接收 ticket 中的文件。清单、报告和反例仅供评测端使用。

~~~sh
python3 -m research.phase_v.alarm_tasks list problems.jsonl
ID=$(python3 -c 'import json; print(json.loads(open("problems.jsonl").readline())["problem"])')
python3 -m research.phase_v.alarm_tasks start ticket --problem "$ID"
python3 -m research.phase_v.alarm_tasks score grade.jsonl --problem "$ID" --src ticket/target.sv --prefix "$PB_IV"
~~~
