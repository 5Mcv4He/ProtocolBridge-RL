# 从工程契约到参数更新

[研究报告](../../docs/phase-t1-training.md) · [分区和方法](../../docs/phase-t1-methods.md) · [公开字段说明](../../experiments/phase-t1/README.md)

本目录提供三种用途。读者可以用标准库复核统计，在 Apple Silicon 上重新生成有限控制任务并执行训练，或在拥有使用权和完整材料时重做历史轨迹实验。所有命令从仓库根目录运行，保留 Python 断言。请将新输出放在仓库之外的专用目录。

## 只复算结果

```sh
python3 -m research.phase_t1.recompute experiments/phase-t1 --out summary.json
python3 -m unittest discover -s tests -p 'test_t[01]*.py'
```

第一条从逐题记录统计严格通过、非法交付、错误消除与新增回归，复算种子配对和按工程对象聚类的区间。它不下载模型。第二条包含真值表、解析器、输入隔离、概率损失和参数更新测试。没有 MLX 的环境会跳过依赖 MLX 的数值测试。

## 准备模型和仿真器

实验依赖 Python 3.12、Apple Silicon 和 [T0 环境版本](../phase_t0/requirements.txt)。按 [T0 获取与量化方法](../phase_t0/README.md#获取模型和量化)准备有使用权的模型，核对[固定模型身份](../../experiments/phase-t0/summary.json)。训练程序强制检查权重和分词器摘要，不接受同名但不同的权重。3B 仅用于许可范围内的非商业研究。

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r research/phase_t0/requirements.txt safetensors==0.8.0
export ASSETS=/path/to/readonly-assets
export RUNS=/path/to/new-research-directory
export HF_HUB_OFFLINE=1 HF_HOME="$RUNS/cache" TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
run_study() {
  .venv/bin/python -m research.phase_t1.study "$RUNS" "$ASSETS" "$@"
}
```

ASSETS 需要包含三个 MLX 量化目录 `models/qwen-coder-05-q4`、`models/qwen-coder-15-q4`、`models/qwen-coder-3-q4` 和 Icarus Verilog 13 的独立安装前缀 `icarus`，后者包括 `bin/iverilog`、`bin/vvp` 及 `lib/ivl`。核心数据从公开契约生成，不依赖历史交互。研究用的其他工作区、设备和商业作业不进入本队列。

## 先冻结题目和计划，再做开发实验

```sh
run_study prepare
run_study first
run_study run first
run_study check
```

`prepare` 需要空的研究目录。它重新构建正负控制，冻结训练、验证、开发和保留分区，建立表达、行为、顺序和额外诊断对照。检查 `data/panel-v1/freeze.json`、`audit/overlap.json` 和 `plans/roster.json`。其中最后一项事先指定哪些训练策略参与哪一批确认性评测。复算历史研究时会一次生成包括追加对照在内的所有计划，实际研究中的追加实验由先前开发结果触发。

`first` 写计划。`run first` 运行三个基础模型、训练以及中点与终点的新进程评测。需要缩小复现实验时，可用 [Plan](plan.py) 单独建立一个研究计划，使用新的运行名称和目录。不要将删减后的实验当作原分母。完整复验可继续执行以下命令。

```sh
run_study run r1a c1 r1b coverage r2-21 r2-22 r2-23 alignment
run_study online
run_study run o1-smoke
run_study check
run_study run o1-observe o1-strict o1-dense o1-mean o1-continue
.venv/bin/python -m research.phase_t1.policy_check rescore "$RUNS" "$ASSETS" "$RUNS/audit/rescore.json"
.venv/bin/python -m research.phase_t0.guard --out "$RUNS/runs/cache-replay" --rss-gib 4 --swap-growth-gib .375 -- \
  .venv/bin/python -m research.phase_t1.policy_check replay "$RUNS" "$ASSETS" "$RUNS/audit/cache-replay.json"
.venv/bin/python -m research.phase_t1.verify_adam "$RUNS" --out "$RUNS/audit/adam.json"
```

- [SFT](fit.py) 每次完整读取一条样本，按两条样本的平均梯度更新。训练记录保存原始位置顺序、步数、参数变化、验证损失和 Adam 状态。使用 `--stop` 时配置中的 epochs 是可用顺序的上限，实际曝光量以执行位置为准。
- [在线训练](online.py) 以首个 1.5B 规范答案训练终点为共同起点，重新初始化 Adam。在新策略上采样四次，再运行工程验证。每个任务只进入一个组。四组小试只校验流程。正式比较严格奖励、细粒度奖励、含自身均值基线、无更新采样和继续 SFT。对照关系见 [计划实现](online_plan.py)。
- [第二轮干预](ambiguity.py) 用同对象共用的初稿消除代码形状对答案的暗示。两个训练种子会从已有检查点恢复完整 Adam。恢复必须使用相同代码、样本、全局顺序与超参数，另建输出目录。`--warm` 只继承适配器。

## 有条件重做历史训练

```sh
run_study history
run_study run h1-21 h1-22 h1-23 legacy
```

只有在 ASSETS 下具备原始 `data/pilot-v4`、分区清单和合法使用权时才运行。程序核对 T0 发布摘要，逐条确认失败测试对应的编辑版本、公开反例及后续交付，复跑原终局和保留验证器。追加的 legacy 诊断先按父轨迹、初稿文本和错误行为排除复用，再评测其他实际失败。其中公开反例是用公开验证器新查得的，原轨迹没有记录。独立测试向量和评分脚本不进入训练提示。本分支不分发原始轨迹、训练样本文件和模型。

## 锁定评测和审计

```sh
run_study confirm
.venv/bin/python - "$RUNS" "$ASSETS" <<'PY'
import json, pathlib, subprocess, sys
root, assets = sys.argv[1:]
batches = json.loads((pathlib.Path(root) / 'release/batches.json').read_text())
subprocess.run([sys.executable, '-m', 'research.phase_t1.study', root, assets, 'run', *batches], check=True)
PY
run_study check
.venv/bin/python -m research.phase_t1.regrade development "$RUNS" "$ASSETS" "$RUNS/audit/regrade-dev.json"
.venv/bin/python -m research.phase_t1.regrade locked "$RUNS" "$ASSETS" "$RUNS/audit/regrade-locked.json"
.venv/bin/python -m research.phase_t1.public_tables "$RUNS" "$RUNS/audit/tables"
.venv/bin/python -m research.phase_t1.recompute "$RUNS/audit/tables" --out "$RUNS/audit/summary.json"
```

`confirm` 将候选表解析为明确的权重、适配器及题目摘要。首次读取每个保留面板前创建独占凭据。F 为原始 208 题，B 在其中 124 个不同契约上替换初稿，N 为旧采样单元的 48 个 RTL 适配题。三个分母分开报告。已看结果后不得更换候选。

每项工作在 `runs/<name>` 保存资源采样、终局收据和独立模型目录。`journal.jsonl` 记录开始、完成及停止。计划按设备串行执行，内存、Swap、磁盘或响应越界时只处理当前子进程。前置检查未通过且未建作业目录时，可以待资源恢复后重新运行原计划。已经完成且摘要有效的项目会跳过。若中途失败，保留原目录，先审查日志。开发训练可将未执行项写入新计划，从完整检查点续训。在线训练没有实现任意组中途无损恢复。已开启的保留实验不能自动重开。

[收据核验](receipts.py)检查样本顺序、步数、参数变化、重载、逐题分母和策略链。[公开表导出器](public_tables.py)只选取计算所需字段。对外发布前还需独立检查内容。实际数据目录、提示、权重、原始梯度、检查点和运行日志须保留在私有研究环境。


## 哪些输出可以与发表值直接比较

先按数据和权重摘要核对身份，再比较实际训练位置、监督 Token、策略与逐项奖励。历史 T0 复验、两次独立的四组在线小试以及已中止的数值检查没有全部纳入新目录默认执行序列。公开的 81 行监督表包含一次 T0 复验，正式 T1 计数排除该行。新的执行目录不补造这些记录。已发表的代码摘要对应实际运行时的各次版本，诊断修订前后的摘要不同。

[审计摘要导出](evidence.py)针对本次归档的历史版本、恢复试验和数值复查，不能仅靠开放任务重建这些审计材料。有历史权限时可用 [ancestry](ancestry.py) 在 public_tables 导出后、recompute 之前追加上游关联表。无需历史材料也可以直接复算本分支附带的全部数值表。
