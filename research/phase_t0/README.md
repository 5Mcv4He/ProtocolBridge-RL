# 本地训练研究入口

这些程序将已冻结的工程交互转成完整的规格、错误起点和正确交付，使用本地模型更新参数，再让原有工程判据检查实际生成的代码。训练数据、模型、适配器和原始结果保存在研究者指定的私有目录。程序不调用付费模型服务，也不上传数据。

适用基线是 `88ca4e34fd2843077c9e91717e08f7e90539b898`。研究结果和限制见 [T0 研究报告](../../docs/phase-t0-training.md)。本入口没有替换历史 Runtime 或工业验证器。

## 准备独立环境和数据

在独立 Worktree 中运行。下列依赖锁定本次 Apple Silicon / Python 3.12 环境；Windows CUDA 环境另行核实。

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r research/phase_t0/requirements.txt
export T0_ROOT=/path/to/private/t0-storage
export HF_HOME="$T0_ROOT/cache/huggingface"
export UV_CACHE_DIR="$T0_ROOT/cache/uv"
```

数据入口需要可信 Phase IV.6 联合台账，包含 `ledger.jsonl`、`eligibility.jsonl`、`manifest.jsonl`。先检查其外部固定摘要，再从本 Worktree 的冻结 `experiments/` 查回原始会话。不要把另一个线程正在增长的目录当成冻结输入。

```sh
.venv/bin/python -m research.phase_t0.audit "$T0_LEDGER" "$T0_ROOT/data/audit"
.venv/bin/python -m research.phase_t0.lengths "$T0_MODEL" \
  "$T0_ROOT/data/audit" "$T0_ROOT/data/lengths.json"
.venv/bin/python -m research.phase_t0.strict_data "$T0_ROOT/data/audit" \
  "$T0_ROOT/data/pilot" --prefix "$T0_ICARUS"
```

`T0_MODEL` 是本地 Qwen2 模型目录；`T0_ICARUS` 是包含 `bin/iverilog`、`bin/vvp` 和运行库的安装前缀。本次实际使用 Icarus 13.0。数据构建逐稿运行终局和保留检查，冻结训练、验证及四个评测层级。新输出目录必须不存在；失败记录不会被覆盖。导出器只选择模型可见字段，训练格式化器只读取规格和初稿。检查结果及保留输入不进入模型提示。

## 获取模型和量化

先保存官方 Hugging Face 模型元数据，其中应包含固定 revision、权重大小与 LFS SHA256。`download.py` 可以从免费静态镜像下载，下载后逐权重核对官方摘要。它不执行远程模型代码。3B 的非商业研究许可需要先阅读并显式传入本地许可文本；其他用途不能从本研究推导授权。

```sh
.venv/bin/python -m research.phase_t0.download model-metadata.json \
  "$T0_ROOT/models/qwen-bf16"
.venv/bin/python -m research.phase_t0.guard --out "$T0_ROOT/runs/convert" -- \
  .venv/bin/python -m research.phase_t0.convert \
  "$T0_ROOT/models/qwen-bf16" "$T0_ROOT/models/qwen-q4"
```

这里的 4bit 是 MLX affine 量化，group size 64；不是 bitsandbytes NF4。保存原始许可和来源记录。权重及适配器均不提交仓库。

## 先评测，再训练，再用新进程重载

```sh
.venv/bin/python -m research.phase_t0.guard --out "$T0_ROOT/runs/base" -- \
  .venv/bin/python -m research.phase_t0.evaluate \
  --model "$T0_MODEL" --dataset "$T0_ROOT/data/pilot" \
  --out "$T0_ROOT/runs/base/evaluation" --prefix "$T0_ICARUS"

.venv/bin/python -m research.phase_t0.guard --out "$T0_ROOT/runs/sft" -- \
  .venv/bin/python -m research.phase_t0.train \
  --model "$T0_MODEL" --data "$T0_ROOT/data/pilot/train.jsonl" \
  --valid "$T0_ROOT/data/pilot/valid.jsonl" --out "$T0_ROOT/runs/sft/model" \
  --steps 152 --layers 8 --rank 8 --lr .0002 --accumulate 2 \
  --max-length 1024 --checkpoint

.venv/bin/python -m research.phase_t0.guard --out "$T0_ROOT/runs/post" -- \
  .venv/bin/python -m research.phase_t0.evaluate \
  --model "$T0_MODEL" --adapter "$T0_ROOT/runs/sft/model" \
  --dataset "$T0_ROOT/data/pilot" --out "$T0_ROOT/runs/post/evaluation" \
  --prefix "$T0_ICARUS"
```

训练仅监督完整 assistant 答案，包括结束标记；不监督提示。超长样本会被拒绝，不截断 RTL。Qwen2 的输出头只计算答案位置，数值检查确认其与完整 logits 后掩码的损失一致。新进程首先复算保存的损失探针，再以同样的贪心解码和 512-token 预算生成交付。严格结果使用原始回复；另外记录只剥离包装、不改写表达式的探索性格式提取结果。

`--steps` 是本次运行新增的优化器步数。恢复时指定 `--resume OLD_MODEL_DIRECTORY` 并使用新输出目录，保持模型、层数、rank、学习率、数据、seed 和梯度累积配置一致。程序恢复适配器、Adam 状态和已完成的样本顺序；正常中断也保存最终状态。每 25 步另存适配器，异常发生在首次检查点之前时不能假设已有恢复点。内存压力或文件损坏后，应先检查实际进程与日志，不能根据观察超时重启。

## 算力探针、统计和图

```sh
.venv/bin/python -m research.phase_t0.matrix --storage "$T0_ROOT" --size 15
.venv/bin/python -m research.phase_t0.matrix --storage "$T0_ROOT" --size 15 \
  --lengths 2048 --target 1024
.venv/bin/python -m research.phase_t0.analyze "$T0_ROOT/runs/base/evaluation" \
  "$T0_ROOT/runs/post/evaluation" --out "$T0_ROOT/paired.json"
```

`matrix` 的目录约定是 `models/qwen-coder-{05,15,3}-{q4,bf16}`。探针使用重复的合成 token，目的是测计算和内存；其低损失不能作为工程学习证据。默认答案长度只有 128 token，长答案应单独用 `--target` 测量。每个配置都执行实际更新并保存适配器。出现失败即停止提高该组压力。

监控器只控制自己启动的进程组，记录可用内存、内核内存压力、Swap 增量、磁盘和短命令响应时间，并在阈值触发时中断该作业。MLX allocator 上限另在训练进程内设置。2 秒采样的进程 RSS 不是精确 GPU 峰值，须同时读取 `peak_mlx_bytes`。已有的高 Swap 水位和本作业新增的 Swap 应分开报告。

`plot.py STORAGE OUTPUT_DIRECTORY` 按本次命名重建损失和工程结果图。样本级 Wilson 区间与 McNemar 结果仅作描述；按契约聚类的 bootstrap 仍不能消除共用模板、参考行为和工程来源的相关性。

## 极小在线奖励实验

```sh
.venv/bin/python -m research.phase_t0.guard --out "$T0_ROOT/runs/online" -- \
  .venv/bin/python -m research.phase_t0.online \
  --model "$T0_MODEL" --adapter "$T0_ROOT/runs/sft/model" \
  --train "$T0_ROOT/data/pilot/train.jsonl" --prefix "$T0_ICARUS" \
  --out "$T0_ROOT/runs/online/model"
```

这是单次局部修复的 on-policy、组内相对优势 REINFORCE，**不是 GRPO**。每组从当前策略实际采样四份交付，保存 token、行为概率和策略版本，运行原有工程奖励，再重算同策略概率和梯度。空奖励保留为空；无奖励方差的组不更新。没有产生非零更新时程序明确失败，不能宣称实现了 RL。训练后仍须运行相同独立评测。

该实验不含多轮工具操作、参考策略 KL 或完整工业任务。旧 DeepSeek 交换记录缺 token/probability，且导出器固定了服务身份，不能直接充当本地当前策略的在线样本。接入完整 Runtime 需要新的来源记录和工具动作/观察的 loss mask，而不是把本地模型改名成 DeepSeek。
