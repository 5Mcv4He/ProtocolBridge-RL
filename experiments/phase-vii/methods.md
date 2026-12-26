# 离线复算与数据接口

[结论、反例和成本](README.md) · [源码](../../research/phase_vii) · [公开证据的 SHA-256](pins.json)

从仓库根目录使用 Python 3.11 或更高版本。以下分析不调用模型，不需要商业工具。先运行一次总核对，再按研究问题选用入口。核对使用固定提交中的摘要，不能抵御连同可信提交本身一起被换掉的情况。

```sh
p=research.phase_vii
python3 -m $p.verify
python3 -m $p.historical --by skill family feedback > atlas.ndjson
python3 -m $p.historical --weak
python3 -m $p.assessment --rows > trials.json
python3 -m $p.uptake
python3 -m $p.diagnosis --pairs > comparisons.ndjson
python3 -m $p.effects > effects.json
python3 -m $p.rebuild eval15-712-binding work/fit
python3 -m unittest discover -s tests -p 'test_phase_vii*.py'
```

## 怎样从汇总回到个例

[历史底表](atlas.ndjson.gz)与[无轨迹索引](other.ndjson.gz)合计 19,515 个唯一身份，截止到 Phase VI。前者的 key 绑定阶段和试次。按需用 `historical --trial KEY` 读取。原奖励保存在 reward，current 仅在已有复审信息时反映变更，否则沿用原值，不能作新准入依据。404 条无轨迹索引包含 399 条早期记录、4 条未知结果和一条发送前记录，不能计为 404 次新增调用。

[能力标签](../../research/phase_vii/atlas.py)按对象、活动、文件等匹配事务归属、跨拍状态、数据流、组合控制、实验设计、属性检查、工程约束、修复和结构规划。标签可重叠，未映射的保留。阶段和模型始终分列，预算、环境、工具和反馈只能据原记录重建，缺失字段和服务端权重变化限制了严格复现。按条件平均先算各条件原始成功率，再等权平均。pass@k 按不放回抽取 k 次至少一次成功的组合概率估计，各 k 的适用条件数量不同。重复采样不保证独立。按来源、任务族、角色、预算、交付类别和首次公开判定可另选 `--by lineage family role budget category first`。

[选题规则](../../research/phase_vii/historical.py)筛除已有暂停、归档、保留或基础设施标记的记录，从至少三次启动、无成功且两次以上确认失败的条件中优先审核换稿复验多的例子，每个任务族最多一个。只提出候选。类别是可观察现象，判断原因还要看干预或反例。失败后首次动作、反馈送达、版本变更、终稿复验各有独立字段。试次原始行为和评分资格不得互相替代。

新增研究中 [batches](batches.ndjson.gz) 按试次封存摘要关联 [agents](agents.ndjson.gz)，再以 trial 查 [gates](gates.ndjson.gz)。数据保留公开动作、响应、工具反馈、初稿与交付、终局摘要，完整模型请求用摘要表示。以下示例检查总线案例。若用于评测，必须将评分、控制和已给出答案的样本与模型隔离。

```python
from research.phase_vii.archive import load
from research.phase_vii.assessment import restore

index = {r["trial"]: r for r in load("gates")}
for d in load("agents"):
    r = index[d["slot"]["trial"]]
    if r["gate"]["family"] == "bus_controller" and r["job"]["kind"].startswith("echo"):
        print(d["slot"]["trial"], restore(r).report, d["submission"], d["audit"]["reward"])
```

Agent 使用 DeepSeek Flash、关闭思考，读取、整稿编辑、公开测试和提交四种动作。每次最多 12 个动作、12 个请求、3 次测试，每次响应上限 3,500 Token。受控实验按基础任务配对。探索性对照有顺序和批次差异，未校正多重比较。未测试者的首次测试成功标记为零，须结合 tested 分母。公开测试通过只表示当前探针通过。单轮动作选择 [single](single.ndjson.gz) 不计入 Agent 轨迹。工业抽查分别见 [VCS 两版逻辑](vcs.ndjson.gz)、[扫描稿](scan-vcs.ndjson.gz)和[改写复验](formal.ndjson.gz)。这些摘要不包含商业库或工具，无法仅凭它们重新运行工业流程。

## 怎样重做工程验证

[原始工程复用指南](../../docs/eda-reuse.md)说明工具和历史数据。只在受限、无秘密的隔离执行环境运行历史 RTL。临时目录、文件白名单和超时不能替代沙箱。IV、VL 分别指向 Icarus Verilog 13 和 Verilator 5.054 安装前缀，YS 指向 Yosys 0.72 的可执行文件。使用新目录。

```sh
mkdir -p work
python3 -m research.phase_vi.assets work/inventory.db
python3 -m research.phase_vii.recheck work/inventory.db work/grids
python3 -m research.phase_vii.verify --rescore
```

第二条 Python 命令重新生成三套扫描激励、正负对照、逐稿结果和 32 对单因素对照。最后一条按提交内容重算本轮 Agent 评分并比对汇总。无商业环境可复核公开证据与开放判据，不能据此声称工业工具已在本机执行。原始历史大表的首次构建还绑定当时的研究台账，本目录的压缩投影可直接复算统计。

[差异集合](peer_edits.ndjson.gz)记录首次差异消失与新破坏。[短词漏检](peer_final.ndjson.gz)与[扩大输入](stress.ndjson.gz)按 key 关联。按 [128 组因素](scan.ndjson.gz)、[32 组移位和复位](serial.ndjson.gz)、[32 组连续事务](multi.ndjson.gz)依次筛查偏好对。comparisons 中相同 task 才可比较，first_grid_fixed、serial_regressions、multiscan_regressions 是场景下标，可回查 [GRID](../../research/phase_vii/legal.py)、[GRID2](../../research/phase_vii/serial.py)、[CASES](../../research/phase_vii/multiscan.py)。survived 仅代表该有限面板未发现新增失败。两边原始标签均为零，不能当成正确示范。

## 怎样检查训练效果

[字节面板](wave.ndjson.gz)用父文件、字节对和历史关联组控制分区。[后续扫描对照](transfer.ndjson.gz)从另一个受控实验提取，不能视为第二个独立来源。字段 hit 表示能区分的测试，miss 表示另一条两版结果相同的测试，same 是它的读数。原面板可从历史工程复用指南的 allpairs、allclock 和 [序列索引](../phase-vi/sequence-index.ndjson)用 `python3 -m research.phase_vii.evidence work experiments/phase-vi/sequence-index.ndjson work/bytes.json` 重建。

[本地读数](learning.ndjson.gz)保留模型摘要、计划、每个动作的两个对数概率、预测、耗时、训练步数对应的决策数和适配器摘要。rebuild 从原始引脚对照按 run 恢复 corpus.json 与 plan.json，核对训练脚本和语料摘要。训练只用 plan 指定的 train 分支，test 含独立评分标签，禁止整体送入训练。应用配置只比较 A/B 两个动作，模型没有自由生成长代码。答案字母平衡，blind 去除观测后同题有相反标签，应回到一半。另存[被拒绝的计划](interrupted.ndjson.gz)，不计训练结果。

需要重新拟合时，另备[历史训练实现](https://github.com/5Mcv4He/ProtocolBridge-RL/tree/d1e7a1e2855ad899b8d9ca70de2b2cbbd650e1f6/research)及其本地四位 Qwen Coder 权重和 MLX 依赖。使用文件校验相符的 phase_t0、phase_t1 和 phase_t2 模块。先按训练实现取得独占资源，再从其根目录执行以下命令。VII 为本分支根目录，D 为上面重建出的 fit 目录，OUT 为未使用的输出目录，均使用绝对路径。权重、检查点与优化器状态不随研究数据发布。

```sh
export PYTHONPATH="$PWD" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
.venv/bin/python -B -m research.phase_t0.guard --out "$OUT" \
  --rss-gib 2.7 --swap-growth-gib .2 --seconds 500 -- \
  "$PWD/.venv/bin/python" -B "$VII/research/phase_vii/learn.py" \
  "$OUT" "$D/corpus.json" "$D/plan.json"
```

[训练代码](../../research/phase_vii/learn.py)只更新末八层注意力的查询和值投影低秩适配器（秩 8）。使用 Adam、学习率 0.00005，每步四个决策。主对照固定 160 步。题型长度和不同提示带来的上下文 Token 差异需单独核算。未运行在线强化学习或偏好优化。这些实验衡量特定读数条件下的判别和迁移，不能替代完整 RTL 设计或通用调试能力评测。

## 版本与用途

[早期训练可行性](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/8db83c6ff9502d83784feaaaed0e2a7dd33e2fef/docs/phase-t0-training.md)提示交付文件不同仍可能是同一学习输入。[初稿对照](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/97aefd8c10475c7baac41b3d56fedeaf07d3ae09/docs/phase-t1-feedback.md)提示不读规格也可能答对。[诊断研究](https://github.com/5Mcv4He/ProtocolBridge-RL/blob/d1e7a1e2855ad899b8d9ca70de2b2cbbd650e1f6/docs/phase-t2-training.md)区分了选测试和使用测量结果。本次用真实 RTL 读数、同图换标签、只换可见时间窗和逐输入分词拦截分别检验这些风险。训练线程原始结果不计入本轮实验。

本轮试题、对照、交付和评分均已公开，适合研究复核。更换模型作新评测应另冻来源，禁止把本轮输出当作未接触过的保留集。若要把偏好对送入训练，仍须整体隔离同源制品、按实际分词复核输入冲突，并另做终局和独立效果验证。
