"""Render the source-bound aggregate evidence into a human-facing research report."""
import argparse
import json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('summary',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();s=json.loads(a.summary.read_text())
    ev={r['name']:r for r in s['evaluations']};tr={r['name']:r for r in s['training']}
    primary=lambda name:ev[name]['groups']['primary']['correct']
    dataset=s['dataset'];raw=tr['formal15-raw'];consistent=tr['formal15-consistent']
    contrast=s['data_strategy_pairwise']['primary']
    lines=[f'''# 本地参数训练可以运行，跨来源收益仍须独立证明

Phase T0 已在 16GiB Apple M4 上完成真实 LoRA/4bit QLoRA、保存和新进程重载，并用实际工程仿真比较训练前后的交付。修正输入重叠后，正式评测固定为 24 个非记忆输入：基础模型 **{primary('formal15-base')}/24**，历史答案 SFT **{primary('formal15-raw-eval')}/24**，一致目标稿 SFT **{primary('formal15-consistent-eval')}/24**，历史答案独立种子 **{primary('formal15-seed22-eval')}/24**。这些结果只支持下表的具体层级；不能用总体变化替代跨工程来源的判断。

[聚合证据](../experiments/phase-t0/summary.json) · [操作入口](../research/phase_t0/README.md) · [训练实现](../research/phase_t0/train.py) · [独立工程评分](../research/phase_t0/evaluate.py)

## 实验边界与设备

使用冻结提交 `88ca4e34fd2843077c9e91717e08f7e90539b898` 的独立 Worktree、独立分支和 Python 3.12 虚拟环境。模型、缓存、原始轨迹、数据集和适配器单独保存，未上传权重或训练数据。没有付费模型调用、云 GPU、采购或自动合并；Phase V 的工作区、分支和实验进程没有被改写或中断。

|设备|实际核查|本阶段用途与限制|
|---|---|---|
|Mac mini M4|10 核、16GiB、macOS 26.6.2、MLX GPU 后端|MLX 0.33.0 / MLX-LM 0.31.3；全部真实语言模型训练和生成|
|Windows 11|实机返回 GTX **1650** 4GiB，而非预设的 Ti；compute capability 7.5|现有 Torch 2.14.1+cu126 可用；17MB 小矩阵梯度探针通过。这不是 Windows LLM 微调实测。没有 bitsandbytes，不给其 QLoRA 可行性结论|
|现有工程 VM|Ubuntu 18.04.6 x86-64、约 3.9GiB RAM，实际发现 VCS O-2018.09-SP2|只读核查；为避免占用正在生产的工业环境，本研究的评分使用独立 Icarus 13.0 副本|

设备已有 4B/9B GGUF 等模型，但它们不等同于经过本训练链路验收的 MLX 训练底座。4B、7B 语言模型训练没有实测：没有为可选规模重复下载大权重，也没有在原有高 Swap 水位下扩大资源占用；**这不是不能训练的证明**。本研究完成了 0.5B、1.5B、3B 的真实更新边界，持续工程 SFT 重点是 1.5B。

## 算力表证明了什么

模型均为公开 Qwen2.5-Coder-Instruct。原始权重实际为 BF16；量化采用 MLX affine int4、group size 64，不是 bitsandbytes NF4。原始下载逐权重匹配官方固定 revision 的 SHA256；完整身份、可训练参数及哈希保存在聚合证据中。3B 使用[Qwen 非商业研究许可](https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct/raw/488639f1ff808d1d3d0ba301aef8c11461451ec5/LICENSE)，不能据此假定商业用途获准。

以下每行执行了 3 次真实优化器更新并保存适配器。L/R 指最后若干 decoder 层及 LoRA rank，只训练 q/v 投影。长度是总序列→答案 token，batch=1，使用 gradient checkpointing。吞吐包含前向和反向，按输入及答案的总 token 计算；它不是纯有效监督 token/s。

|模型 / 精度|L/R|总长→答案|MLX 峰值 GiB|总 token/s|步时 s|
|---|---:|---:|---:|---:|---:|''']
    for r in s['matrix']:
        name=r['name'];size='0.5B'if name.startswith('probe05')else'1.5B'if name.startswith('probe15')else'3B'
        precision='BF16'if'bf16'in name else'Q4'
        lines.append(f"|{size} {precision}|{r['layers']}/{r['rank']}|{r['sequence']}→{r['target']}|{r['peak_mlx_bytes']/1024**3:.2f}|{r['tokens_per_second']:.0f}|{r['step_seconds']:.2f}|")
    lines.append(f'''
这些是重复合成 token 的计算探针，低损失不代表工程学习。只有三步，含首次计算开销，不能据此排序稳定吞吐；部分峰值不单调，也不能套用线性内存公式。3B 的长序列只测了 128-token 答案。1.5B 另测到 4096 总长、2048 答案的实际反向更新。各成功探针均无新增 Swap；没有测试全层或全参数训练。同八个实际提示的推理探针中，包含预填充的输出吞吐约为 0.5B 189、1.5B 52、3B 28 token/s；输出长度不同，3B 加载的是三步合成探针适配器，这不是工程能力的受控比较。

正式 1.5B SFT 使用 **4bit、最后 8 层 q/v、rank 8、batch 1、梯度累积 2、checkpointing、最大完整长度 1024**。可训练参数 {raw['trainable_parameters']:,}，权重约 0.81GiB，正式训练峰值 {raw['peak_mlx_bytes']/1024**3:.2f}GiB，持续吞吐约 {raw['tokens_per_second']:.0f} 总 token/s。当前可复验的低成本配置是这一档；3B 是已验证计算可行的后续候选，尚未比较同预算工程 SFT 收益，不能称为最优模型。

监控同时保留 MLX 峰值、2 秒采样 RSS、内核内存压力、可用内存、Swap 增量、磁盘和短命令响应。RSS 不等于 GPU 精确峰值。开发期曾因本线程整文件读取多 GB 权重造成额外 Swap；守护器停止当时训练，改为 4MiB 分块哈希后，逐值恢复适配器、Adam 第 29 步和样本顺序，最终接续到第 160 步。事故、停止稿和恢复证据全部保留；它既不能被隐藏，也不应被误归因为 1.5B 正常训练的内存需求。资源保护的故障注入测试确认只会停止本线程自己的子进程。

## 数据数量不等于训练任务数量

固定联合台账复核到 13,220 条研究记录、13,129 条完整交互、5,015 条原始成功、1,306 条完整修复链。排除保留来源关联后有 2,338 条正例复审候选、1,522 份不同交付。找回 11,881 条可见完整会话材料，涵盖全部 2,338 条候选；未找回的历史材料未进入训练。候选资格不替代独立功能复验。

候选中有 1,535 条 RTL 交付、803 条 JSON 交付、793 条历史完整修复链；980 条有已送达的公开失败，只有 8 条有公开编译失败、136 条有公开诊断/反例类信息。这些计数重叠，不是可直接相加的准入样本。

真实候选 Tokenizer 测量：完整“规格＋初稿＋答案”中位数 727 token，P95 约 1655，最大 5297。512/1024/2048/4096 容量分别完整容纳 599/2048/2306/2335 条候选；1024 时答案监督仅占约 9.8% 的保留 token，2048 时约 17.4%。完整动作/观察重编码保留全部已送达事件，包括 23 个被拒绝动作；其中位数 1890 token、P95 约 4136、最大 16,527。1024/2048/4096 仅完整容纳 73/1355/2215 条，动作正文监督占保留 token 约 6.8%/8.2%/11.7%。这是明确定义的本地消费格式，不是原生 API 的精确 token 历史，也不包含不可获得的内部推理。三个候选模型均分别运行真实 Tokenizer；不能用字符长度替代这些数据，也不能截断 RTL 后宣称保留了样本。

第一批选择串行音频接收邮箱的完整局部控制片段，输出虽短，仍须保留通道对齐、选择锁存、满/取走、丢弃/覆盖/保护、sticky 状态和清除优先级等工程条件。修正版 {dataset['counts']['train']} 条训练记录只有 **40 个不同输入、31 份初稿、8 种控制函数**；字节不同的目标稿不等于行为多样性。一个训练遍历有 112,175 总 token，其中 13,266 是答案监督，所有完整样本都短于 1024。

适用形式应分别处理：规格到 RTL 保留接口和完整契约；修复保留错误版本与真实送达的失败；编译修复不能补造缺失诊断；功能补丁只用允许公开的反例；Checker 必须另外通过正反对照；单次工具决策必须重建当时的可见文件状态，并 mask 工具观察。[DeepSeek 平台条款](https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html)允许在其条件下用输出训练其他模型，但这不授予第三方输入材料或商业 VIP 的再分发权。本研究没有把私有评分器、保留输入、隐藏向量、商业资源或凭据放入模型提示。

## 一个被撤回的评测口径，以及修正后的冻结

开发版曾得到 6/24，但复审发现标为“同来源未见”的 8 份规格＋初稿全部已见于训练，8 份验证输入也重叠。因此撤回其独立泛化含义，保留原始 24 分母、输出和日志；其中未见规则组合 3/8、独立来源 0/8 单列，不能用旧总体数字宣传收益。未完成的数据策略对照因此中断并保留，未拿部分训练与完整预算比较。

修正版先按完整输入分组，再取目标稿，并核对父/工程关联组和交付哈希。训练从原计划 160 降至有资格的 152，未通过放松隔离凑数。新的 **24 个唯一主评测输入**和 8 个验证输入与训练均无精确输入、目标哈希重叠；独立来源还整组隔离。冻结发生在新的基础评测和三次新 SFT 之前。消费入口重验，6 项回归测试会拒绝旧拆分和相应篡改。

|层级|样本 / 契约|能支持的判断|
|---|---|---|
|训练记忆|8 / 8|学习系统与记忆；不进入主分母|
|同来源未见初稿|8 / 8|已见规则/模板下新的完整修复输入|
|未见规则组合|8 / 4|四份完整契约留出；仍共享音频生成器和参考语义|
|独立工程来源|8 / 5|另一套 sampled-service 控制任务；不代表很多独立领域|

152 训练目标、8 验证目标和 24 主评测目标都重新执行终局及保留检查，全部通过；184 个初稿全为明确零奖励，共 552 次实际评分。这是原有有限工程判据的重复执行，不是本阶段新增的工业 VIP 签核，也不是新的任务来源。

## 工程评分优先于训练损失

所有模型使用同一冻结评测、贪心解码、单次生成、512-token 输出预算、相同格式化器及原有验证器。受限片段先解析，再包装编译并执行真实仿真；“编译通过”指这条具体路径，不冒充完整芯片 RTL 验证。严格指标不替回复改写表达式；额外的格式提取结果只去包装，不作修复。无效交付保留 null，主通过率仍按完整分母计算。

|模型|记忆 / 8|同来源新初稿 / 8|未见组合 / 8|独立来源 / 8|主通过 / 24|有效二值 / 24|
|---|---:|---:|---:|---:|---:|---:|''')
    labels={'formal15-base':'基础模型','formal15-raw-eval':'历史目标 SFT seed21',
      'formal15-consistent-eval':'一致目标 SFT seed21','formal15-seed22-eval':'历史目标 SFT seed22',
      'formal15-online-eval':'历史 SFT＋在线 REINFORCE'}
    for name,label in labels.items():
        if name not in ev:continue
        g=ev[name]['groups'];keys=['memory','same_source_unseen','unseen_combination','independent_source','primary']
        values='|'.join(str(g[k]['correct'])for k in keys)
        lines.append(f"|{label}|{values}|{g['primary']['valid_binary']}|")
    lines.append('''
本套受限片段中，解析/包装后编译通过数与有效二值数相同；没有把基础设施失败变成数值零。另行记录原始生成成本：

|模型|主集平均输出 token|主集24次预填充＋生成 s|
|---|---:|---:|''')
    for name,label in labels.items():
        if name in ev:
            g=ev[name]['groups']['primary']
            lines.append(f"|{label}|{g['mean_output_tokens']:.1f}|{g['seconds']:.1f}|")
    lines.append('''
为区分“消除给定缺陷”与“又破坏其他输入”，还对音频控制作事后全域诊断：每例枚举原判据规定的 6,144 个合法输入，比较初稿错误集合和生成稿错误集合。下表仅取同来源新初稿8例；无效输出不冒充零错误，分母单列。这些局部指标不替代冻结的完整串行/控制正确率。

|模型|有效输出 / 8|初稿错误消除比例中位数|引入新错误的例数|
|---|---:|---:|---:|''')
    for name,label in labels.items():
        if name not in s['local_error_diagnostics']['models']:continue
        g=s['local_error_diagnostics']['models'][name]['same_source_unseen']
        value='不可判定'if g['median_elimination_fraction']is None else f"{100*g['median_elimination_fraction']:.1f}%"
        lines.append(f"|{label}|{g['valid']}|{value}|{g['cases_with_new_errors']}|")
    lines.append('''
![修正版训练损失与三个非记忆评测层级的实际通过数量，跨来源结果单列。](../experiments/phase-t0/training-and-engineering.svg)

主集每份任务均配对保存原始回复、编译/功能结果、初稿错误消除、回归、输出长度和推理耗时；只有一次采样，因此报告 pass@1，不构造 pass@k。终局和保留执行的通过数一致。按完整输入隔离仍不能消除共用生成器和参考行为的相关性；样本级 Wilson/McNemar 仅作描述，另有按契约聚类的 bootstrap。只有两个工程来源，不给总体跨来源显著性结论。工程契约和历史任务原本已公开；没有证明它们不在基础模型预训练材料中，SFT 留出不等于预训练盲测。

0.5B 的 8 样本过拟合检查从基础 0/8、较小适配配置 4/8，增加层数、rank 和步数后达到 8/8；独立进程重载损失一致。这证明真实学习和训练实现有效，不是泛化成果。配置同时改变，不能把改进单独归因于某一个超参数。

## 目标稿一致性是否值得采用

第二轮只从同一批训练稿内，为每份精确契约选一份已复验的短目标稿，保持 152 份输入及顺序、基础权重、seed、层数、rank、学习率、152 个优化器步和两例累积相同。历史目标有 152 份不同文件，一致目标只有 8 份；每遍答案 token 从 13,266 降到 11,837。该对照同时改变目标风格熵和长度，不能拆解两者因果；它没有加入参考答案或评测材料。

|训练|验证损失 前→后|作业 wall s|总 token/s|MLX 峰值 GiB|
|---|---:|---:|---:|---:|''')
    for name,label in [('formal15-raw','历史目标 seed21'),('formal15-consistent','一致目标 seed21'),('formal15-seed22','历史目标 seed22')]:
        r=tr[name]
        lines.append(f"|{label}|{r['initial_validation_loss']:.4f}→{r['final_validation_loss']:.4f}|{r['guard_seconds']:.1f}|{r['tokens_per_second']:.0f}|{r['peak_mlx_bytes']/1024**3:.2f}|")
    lines.append(f'''
每次正式训练都记录了非零参数变化、不同的初始/最终适配器 SHA256，并在新进程逐值重算探针损失，再运行工程评测。两种目标策略的初始适配器哈希完全一致。数据策略配对新增 {contrast['improved']} 个通过、退步 {contrast['regressed']} 个；按契约聚类的通过率差 95% bootstrap 区间约为 [{contrast['contract_cluster_bootstrap_delta_95'][0]:.2f}, {contrast['contract_cluster_bootstrap_delta_95'][1]:.2f}]，仍属先导。

一个具体改善是满邮箱且没有取走时，丢弃策略不再错误发出写脉冲；一个具体退步是留出的一位延迟、保护与清除优先组合中，sticky 标志被错误置位。这两者都由实际串行仿真检出。不能因为损失更低就采用某种数据策略；一致目标的验证文本损失反而高于历史目标，但工程通过更多。重复 seed22 检查训练随机性，尚未对数据策略本身做完整多种子交互检验，不能把一次对照定为生产结论。

按历史目标 seed21 的实际 {raw['tokens_per_second']:.0f} 总 token/s，100 万同类总 token 约需 {1e6/raw['tokens_per_second']/60:.1f} 分钟；若预算指 100 万答案监督 token，按本批约 11.8% 的比例需约 {1e6/raw['tokens_per_second']/(13266/112175)/3600:.1f} 小时。两者只外推同类长度和配置，不包含模型下载、数据复验、完整评测或长序列变化。下一步无需购置设备：先改善输入与行为多样性，再在现有 Mac 上复验；工业任务可交由现有 Windows/VM 串行评分，按真实候选和验证版本复用编译缓存。

## 在线强化学习的实际边界
''')
    online=s.get('online')
    if online and 'updates'in online:
        lines.append(f'''执行了独立的 on-policy 组内相对优势 REINFORCE 微型试验：{online['groups']} 组、每组 {online['group_size']} 个当前策略实际生成，温度 {online['temperature']}，共 {online['rollouts']} 份候选，{online['binary']} 份有效二值奖励、{online['null_excluded']} 份 null 被保留排除，发生 {online['updates']} 次策略更新、{online['updated_tensors']} 个张量变化。耗时 {online['seconds']:.1f}s，MLX 峰值 {online['peak_mlx_bytes']/1024**3:.2f}GiB。每组保存采样策略版本、token 和真实行为 logprob，并与同策略重算概率核对；更新不用历史 DeepSeek 轨迹作当前采样。若更新数为零，不应称为已完成 RL。本次后验工程结果见同一 24 分母表。
''')
    elif online:
        lines.append(f"在线先导未完成非零更新验收，进程退出码 {online['exit_code']}，资源停止原因 {online['guard_stop']}。此项记录为失败，不称为真实 RL 收益。\n")
    lines.append('''
它**不是 GRPO**，没有 reference-policy KL、clipping 或多轮工具 rollout；只有实际出现非零更新并通过重载和独立评测时，才证明有限硬件下这类单次修复的完整闭环。组均值含自己的奖励，null 排除改变条件分布，都是先导限制。即使模型变好，也不能据此宣称稳定 RL 收益。

完整 Runtime 还需版本化本地模型身份、量化与适配器 hash，原生工具调用和观察的 token/loss mask，严格的策略新鲜度及候选组记录。当前历史交换导出器固定 DeepSeek 服务身份，缺精确 token、行为概率和权重版本，不能改名接成在线 GRPO。Mac 应串行生成与反向，Windows/VM 管理评分队列；工业仿真可能比参数更新更慢，需要按来源、候选 hash 和验证版本缓存并保持终局/保留权限隔离。当前微型闭环所需新增硬件为零；扩展工业多轮训练的最小新增工作首先是这些本地 Runtime 和数据记录适配，而不是先采购 GPU。

## 给 Phase V 数据生产的可执行建议

1. 在生产前给完整规格、初稿、验证版本、父任务和模板建立稳定问题身份，按输入及来源整组冻结；不要只按试次名或最终答案文件去重。
2. 同时报记录数、唯一输入、唯一初稿、行为函数、契约、模板和来源。本次 152 个不同目标只覆盖 40 个输入、8 种函数，是比总条数更直接的训练瓶颈。
3. 为公开失败保留最小、真实送达的反例和其候选版本。不要把终局/保留诊断回填成模型当时可见的信息；编译错误样本目前很少。
4. 把“可复审成功”与“独立复验成功”分开，维持正反对照及质量暂停。为局部修复、Checker、状态机和较完整 RTL 分别提供完整、上下文可容纳的消费格式。
5. 对同输入的多种合法目标保留关联，不把样式变体当作新任务。目标规范化和课程策略必须通过匹配预算的功能对照，不从训练损失直接选型。
6. 扩充真正独立的工程来源及规则组合；让验证反馈、规格理解和局部修复都有自然难度变化。当前两个来源和有限 Boolean 控制不足以证明一般芯片工程能力提升。
7. 为未来 RL 保存当前策略权重/适配器版本、实际 token、采样分布及被工具观察隔开的生成段。历史模型交互可用于监督研究，不能伪装成当前策略在线采样。

原始部署审计、完整训练日志、资源事件、逐任务配对结果和适配器在私有研究目录内；仓库仅提供无输入/输出向量的聚合证据及可复用代码。本报告的完成标准是可信闭环和可核查结论，包含无提升、回归、未测及无法外推的部分。
''')
    a.out.write_text('\n'.join(lines))
    print('Rendered',a.out)

if __name__=='__main__':main()
