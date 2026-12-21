# Phase T1 复算数据

从[研究问题与结果](../../docs/phase-t1-training.md)进入，或直接在仓库根目录用标准库核算。输出文件应为新文件。GitHub 可能折叠大表，下载分支后可读取全部行。

```sh
python3 -m research.phase_t1.recompute experiments/phase-t1 --out summary.json
```

结果包含每个训练作业的吞吐和损失、各面板分组计数、配对变化与聚类区间、在线奖励复算，以及图中使用的同契约配对。检查保留面板时，例如访问 `panels.final.f-canonical-15-21.overall`。比较项 `effects.final-canonical-mixed` 取后者减前者。图中两组见 `matched.r2-canonical-21.known_objects` 与 `matched.r2-neutral-21.known_objects`，再核对种子 22、23。

## 从问题到逐题结果

|证据|单位与用途|
|---|---|
|[历史台账](history.json)、[分区与身份](datasets.json)|按实际 Token、契约和有限域行为聚合。catalog 按文件计数，多个文件会复用样本|
|[初稿诊断](shortcut.csv)|每行一个开发或配对诊断题。取 G1 至 G4 的前 60 行得到 31/60，另有 pair 60 行和 new-G1、new-G3 共 48 行|
|[评测身份](evaluation.csv)|每次生成的面板、策略、解码上限、代码和数据摘要、生成及验证秒数|
|[主评测 F](cases-final.csv)、[共用初稿 B](cases-blocked.csv)、[采样单元 N](cases-native.csv)|58×208、30×124、16×48。同一契约可能在 F 内重复，也可能在 B 上测量|
|[开发与记忆](cases-development.csv)|G0 单列，overall 排除 G0。exact_train 取本次能确认见过的完整提示|
|[局部共享](cases-pairs.csv)、[完全共享](cases-orth.csv)、[等价改写](cases-rewritten.csv)|开发诊断。前两表按相邻两行组成一对，要求不同规格都正确|
|[音频故障](cases-history.csv)、[实际历史错误](cases-legacy.csv)、[上游关系](legacy-links.csv)|相同故障带或不带公开反例。legacy 表用 i 关联上游关系，在同一轨迹内可能有多个错误版本|

同面板内用 `run,i` 定位一次预测，用 `contract` 的匿名摘要保留重复关系。`obj` 表示工程对象，`form` 为交付形式，`level` 为评测层级。`text_id` 只在该次运行内表示原样相同的输出。三个 seen 标记分别比较训练提示、契约和去首尾空白的答案。中间检查点按已执行位置标记，继续监督的中间点只看本段前缀，故可能低估继承的曝光。

`delivered` 表示非空，`syntax`、`compiled` 和 `executable` 依次反映语法、编译与执行。历史路径只能从终局检查联合判断有效性。`cap` 表示未正常结束，`timeout` 表示评分超时。`reward` 为严格 0/1，无效留空，仍进入通过率分母。行为和边界错误只在有效输出上统计。有可比初稿时满足 `errors = original - eliminated + new_errors`。不同对象输入域大小不同，逐行平均与逐题严格通过须分别报告。

## 从训练预算到策略变化

- [监督训练](training.csv)有 81 行，排除 T0 的 `m0v2-replica` 后为 80 个 T1 作业。模型代号 05、15、3 对应 0.5B、1.5B、3B。恢复片段 offset 非零。tokens 含输入和监督部分，answers 为监督量，active_s 只计更新段。种子 21 的 3B 规范组训练名含 3v2，共用组成功重试名含 retry，评测可按适配器摘要对应。
- [训练曲线](curves.csv)每行最多八步，loss、grad、delta 为段内均值。[检查点](checkpoints.csv)列出验证损失、适配器、Adam 摘要与参数变化。[资源](resources.csv)按作业给出时间、压力、字节数和监控次数。峰值与系统可用量为不同口径。
- [在线预算](online.csv)、[逐组策略链](groups.csv)、[逐样本观测](samples.csv)、[在线状态](online-states.csv)按运行名关联。group 从零开始，状态表 group 为已完成组数。正式组名为 o1-observe、o1-strict、o1-dense、o1-mean。smoke 和 proof 仅测试实现。逐组的 position 是训练位置。逐样本 reward 是严格判定，value 是训练奖励，adv 是优势。mean_logp 来自采样，nll 来自批量重算。
- [复验摘要](checks.json)包括恢复、数值误差、梯度重放和工程复判。开发及保留的总计用于清点交付，跨面板合并的比例没有独立泛化含义。

公开表能验证统计和策略摘要链。重算原始梯度、重新执行历史交付、检查历史提供者记录需要另有使用权的本地材料。提示、轨迹原文、私有测试、Token 序列、梯度张量、权重、检查点及运行环境记录不随表分发。重新生成开放任务与运行模型见[本地手册](../../research/phase_t1/README.md)。
