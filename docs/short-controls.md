# 用短控制逻辑研究修复与泛化

假设微控制器把新的占空比写到缓冲寄存器，脉宽调制器（PWM）在周期结束时才把缓冲值送到输出。恰好同拍写入，应该生效的是新值还是旧值？两种设计都合理，但对应的更新顺序、待处理标志和数据选择信号不同。只修正其中一个信号仍可能得到错误电路。

[短控制器生成器](../task_families/pulse_controls/design.py)把问题拆成单拍事件、下一拍状态和多输出组合。输入包含当前状态。模型交付一组单比特连续赋值。验收范围是这些局部方程，不包括完整串行总线、跨时钟同步或模拟电路。需要完整模块时转到[工程套件](engineering-suite.md)。

## 先选数据用途

| 视图 | 交付 | 如何解释 |
|---|---|---|
| train | 8 条完整错误稿与已验证修复目标 | DMA 描述符发放，含计数门槛、清除优先级及中断组合。工程对照，非模型轨迹 |
| diagnostic | 14 条仅含问题的对照 | 同规则不同错误稿 3、新门槛 3、未组合过的优先级与门槛 2、Gray 编码 3、串行 SPI 接收 3 |
| evaluation | 6 条仅含问题的 PWM 任务 | 单独设计的传输顺序规则。与训练候选分离，仍共用表达式语法及仿真框架 |
| observed | 从模型公开失败稿恢复的真实修复对 | 另行重建，需按最新来源关系复审。不自动并入训练集 |

25 个局部工程契约产生 28 个问题。新初稿对照的三个答案均与训练标签重复，特意留在诊断组。新参数、不同编码和跨接口对照也不计为独立来源。PWM 使用独立规则和起点，发布后无法保证未被模型见过。不要让求解者读取仓库或可信评分端。只把所需视图中单条记录的 `messages` 交给模型。不得把测试题反复用作调参依据。

## 生成和核验

按[分词器准备说明](../experiments/phase-v/README.md#从文件数到实际行为)设置 TOKENIZER。使用相同版本的 tokenizers，在项目根目录执行。PB_IV 为 Icarus 安装前缀。

~~~sh
python3 -m research.phase_v.pulse_entry controls --prefix "$PB_IV"
python3 -m research.phase_v.portable "$TOKENIZER" short
cmp short/index.jsonl experiments/phase-v/short-index.jsonl
~~~

[冻结索引](../experiments/phase-v/short-index.jsonl)同时记录样本摘要、各分层的不同输入与目标数量、行为和训练样本的重合度。可单独交付指定子目录。使用者有本地完整包时可以做如下检查。

~~~python
from pathlib import Path
from research.phase_v import semantics, portable
import os

codec = semantics.chatml(Path(os.environ["TOKENIZER"]))
pin = "25d020be04019ae7e5bf691452eb01ffd53ad03baba212061bb64f2cc1794e9a"
train = portable.load(Path("short"), pin, "train", codec)
row = train[0]
print(row["problem"], row["length"], row["answer"])
messages = row["messages"]
prefix = codec(messages[:2])
full = codec(messages)
assert full[:len(prefix)] == prefix
labels = [-100] * len(prefix) + full[len(prefix):]
~~~

上述标签遮蔽了提示部分，保留答案和结束标记。只生成数据，不训练。训练候选合计长度每条 230–386 Token，答案 16–68 Token。三个公开版本的分词器和模板逐字节相同，分别重建索引一致。该证据限于 [0.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct/tree/ea3f2471cf1b1f0db85067f1ef93848e38e88c25)、[1.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct/tree/2e1fd397ee46e1388853d2af2c993145b0f1098a) 和 [3B](https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct/tree/488639f1ff808d1d3d0ba301aef8c11461451ec5) 的指定文件。不推断量化版本的分词一致性或小模型实际能力。

## 评分和行为保持

可信侧调用 `portable.grade(row["problem"], Path("candidate.sv"), prefix)`。按规格解析后只将受限语法树重新生成的逻辑送入仿真。公开检查和终局都遍历相同的完整合法输入域，顺序不同。终局重新编译并比对独立状态步骤与位并行执行结果。任一错误令奖励为 0，格式无效返回空奖励，工具异常中止复核。不存在额外的秘密输入泛化结论。

仅训练规则允许额外指定 `diagnostic=True`。按 `inputs` 从高到低排列输入位，行号从零开始。返回错误集合、修复、新增回归、保留正确行数、各输出错误量以及复位等边界的比较。正确比例是诊断量，不能覆盖严格奖励。独立评测和对照接口拒绝此参数。完整参考逻辑及运行回执留在可信侧。

[开放对照](../experiments/phase-v/compact-open.jsonl)中 50 个合法实现通过，77 个缺陷实现得到预期首个反例，包括清除与写入优先级、复位和使用旧状态。[工业复核](../experiments/phase-v/compact-vcs.jsonl)对每个契约另取一份等价结构和一份缺限定条件的实现，25 对均吻合。VCS 累计编译约 59.93 秒、执行约 16.01 秒。两条路径共享同一测试平台，跨工具一致性只覆盖执行差异。该集合独立于冻结标准面板。

## 恢复真实修复对

按[联合台账说明](../experiments/phase-v/README.md#联合台账和单条轨迹)重建 joint1082 后运行以下命令。

~~~sh
python3 -m research.phase_v.repair_export joint1082 experiments/phase-v/development/atlas1082.jsonl "$TOKENIZER" pairs --prefix "$PB_IV" --sha256 fa52e2402cd37a7f7f60dc64de40c7cfca4622582bef387be0ee006d87816adf
cmp pairs/summary.jsonl experiments/phase-v/observed-pairs1082.jsonl
~~~

[首个开发快照](../experiments/phase-v/observed-pairs1082.jsonl)仅考察时钟逻辑开发样本，排除标准配置和当时与保留或基准相连的组。取已送达的第一个公开引脚失败版本，复现公开失败，再独立执行终稿和实际标签文本，复核修改前后的终局行为。12 条中排除 1 条不满足公开失败条件的记录。11 对来自 7 个契约，只有 1 个保守组。5 对完整样本在 1,024 Token 内，另 6 对在 2,048 Token 内。这些配对是重建的单轮提示，不是原模型完整采样上下文。

`pairs.jsonl` 保存可追溯配对。`review.jsonl` 在同一输入、规范化文本、标签或 Token 串传递相连的组内取短答案代表。使用新数据时必须更新台账和分区，不可直接沿用旧版资格。对其他数据集先对齐分词、提示和父来源标识，再检查跨集合重复。没有做参数训练，也没有证明训练增益。

## 实际求解后还剩多少不同的目标

[66 次短控制器求解](../experiments/phase-v/short-runs.jsonl)覆盖 22 个完整输入和 22 份初稿、19 个契约、两种工程机制、一个生成模板。每题三次，PWM 保留组未参加。提交 64 次，成功 39 次，失败 24 次，无判定 3 次。按任务划分，事件 9/18、状态 14/24、联合输出 16/24。各组题目构成不同，不能从这些比例推断模型规模效应。

[逐稿穷举](../experiments/phase-v/short-observations.jsonl)得到 54 份不同文件、52 种标签 Token 序列和 28 个行为函数。只看正确交付则分别为 31、30、15。24 份失败中有 21 份修对了部分输入，同时破坏了原本正确的行为。所有含训练方向成功稿的组都与诊断样本相连。严格隔离后本批实际成功稿的独立训练候选为 **0**。先前 8 个工程参考只适用于独立构建的控制面板，不能据此把本批模型答案纳入训练。

~~~sh
python3 -m research.phase_v.short_runs experiments/phase-v/development/compact-7.jsonl "$TOKENIZER" observed-short --prefix "$PB_IV" --sha256 864d14914b4568bbe7afbd8a2b0573d347e7a80d996e756c69b018bb52547ef5
~~~

这一步读取完整交互，按指定分词器重新计算输入与监督标签，并对能解析的提交检查完整输入空间。行为相同仅限给定端口和局部方程。输出中的统计与诊断供研究使用，只有 review 视图经过上述分组过滤。

## 把同一个验证流程迁移到新规则

旋转编码器用两根线的组合表示位置。从 00 到 01 是一步，从 00 直接跳到 11 则应报告非法转换，不能据此改变方向。温度保护器在读数达到 5 时置位，不超过 2 时清零，读数 3、4 要保留状态。二者都要区分“没有采样”和“采到了零”。

[传感器设计](../task_families/sensor_decisions/design.py)分别给出事件、下一状态和联合输出任务，每个任务有忽略采样有效位与决策条件错误两种初稿。独立规则通过状态表或数值范围判断，重用[表达式检查与 HDL 重建](../task_families/pulse_controls/verify.py)。6 份契约、12 个起点单列为开发集，不计入 Standard。只考查采样后的数字决策，不能评价模拟采样或同步电路。

~~~sh
python3 -m research.phase_v.sensor_entry list
python3 -m research.phase_v.sensor_entry controls --prefix "$PB_IV"
python3 -m research.phase_v.sensor_entry start --task quadrature_decoder_joint_v1 --origin decision --out encoder
python3 -m research.phase_v.sensor_entry evaluate --task quadrature_decoder_joint_v1 --origin decision --src encoder/target.sv --prefix "$PB_IV"
~~~

最后一条命令直接运行时应拒绝错误初稿。修改后可再次判定。[24 次 Icarus 对照](../experiments/phase-v/sensor-open.jsonl)覆盖每份契约的两种合法结构和两种错误。[12 次 VCS 对照](../experiments/phase-v/sensor-vcs.jsonl)覆盖另一种合法结构与决策错误。两种工具重用相同向量。另由位并行求值和按输入独立计算的规则逐行比对。完整参考样本按上述分词配置为 303 到 501 个 Token。这里没有训练小模型。

## 复核真实传感器修复

[36 次开发交互](../experiments/phase-v/results/sensors.jsonl)有 11 次成功、20 次失败和 5 次空结果。10 份失败稿消除了一部分旧错，又破坏了原来的正确行为。33 次提交对应 32 个文件、31 种实际标签序列。可解析稿共 24 种行为，正确稿有 5 种。筛选后可复审的 5 份模型答案和下文的同会话修复来自重叠实验，不应相加。

[同会话修复](../experiments/phase-v/results/sensor-pairs.jsonl)取模型测试过且确实收到失败反馈的版本，再复验原提交和去掉首尾空白后的目标。6 条真实修复对有 4 种目标行为，都在一个保守来源组内。[失败再生产](../experiments/phase-v/results/second-pass.jsonl)从 20 个确认失败稿中取得 19 种初始行为和 6 种目标行为。后一步使用工程参考答复，不能作为模型自行修复的证据。

按照[独立复算](../experiments/phase-v/results/README.md#独立复算)得到 joint。先检查完整输入、分词及与评测面板的关联，再构造两种模型数据视图和一个工程视图。运行命令时使用新的输出目录。

~~~sh
G=experiments/phase-v
D=$G/development
P=$(shasum -a 256 "$G/current3277.jsonl" | cut -d' ' -f1)
python3 -m research.phase_v.diversity joint/revised "$D/atlas3277.jsonl" "$TOKENIZER" identities --sha256 "$P" --formal "$G/formal/formal.jsonl" --extra "$G/supplement/extra-38.jsonl"
cmp identities/summary.jsonl "$G/results/diversity.jsonl"
I=identities/identities.jsonl
python3 -m research.phase_v.transfer "$D/sensor-4.jsonl" "$I" "$TOKENIZER" solutions --prefix "$PB_IV" --sha256 "$(shasum -a 256 "$D/sensor-4.jsonl" | cut -d' ' -f1)" --identity-pin "$(shasum -a 256 "$I" | cut -d' ' -f1)"
python3 -m research.phase_v.sensor_pairs joint "$TOKENIZER" "$I" observed --prefix "$PB_IV"
python3 -m research.phase_v.second_pass "$TOKENIZER" generated --prefix "$PB_IV"
cmp solutions/summary.jsonl "$G/results/sensors.jsonl"
cmp observed/summary.jsonl "$G/results/sensor-pairs.jsonl"
cmp generated/summary.jsonl "$G/results/second-pass.jsonl"
~~~

研究者可从 solutions/review.jsonl 读取模型交付，从 observed/review.jsonl 读取行为去重的修复对，从 generated/examples.jsonl 读取工程对照。诊断字段只供评测者使用。测量对规格的响应时改用[配对任务](specification-pairs.md)。只传单题公开消息，同一来源内的多次成功不能作为独立泛化证据。
