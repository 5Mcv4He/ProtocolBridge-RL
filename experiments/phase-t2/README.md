# Phase T2 的证据与复算

[研究结论](../../docs/phase-t2-training.md) · [重跑训练](../../research/phase_t2/README.md) · [逐项复算实现](../../research/phase_t2/recompute.py)

只需 Python 3.12 标准库。在仓库根目录执行下列命令，输出到新目录。

```bash
out=$(mktemp -d)
python3 -m research.phase_t2.recompute experiments/phase-t2 "$out/statistics.json"
python3 -m unittest discover -s tests -p 'test_t2_release.py'
python3 - "$out/statistics.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
print(s["comparisons"]["locked-chosen-to-dpo-all-both-paired"])
print(s["diagnosis"]["lab-locked-lab-balanced23"]["real"])
print(s["budgets"]["repair-dpo"])
PY
```

## 读数顺序

先从 [jobs](jobs.csv) 选 name。前缀 dev、locked 分别对应开发与保留，lab 开头的是故障诊断。训练种子为作业名末尾的 21、22、23。评测作业的 seed 字段不表示训练初始化。批量统计排除含 smoke 的作业，保留 pilot05。公开试跑表额外含 4 个训练和 1 个开发评测。诊断表和修复表禁止拼成一个通过率。

| 要复查的问题 | 证据和单位 |
|---|---|
| 是否使用同一模型和任务 | [模型、分词器、数据摘要](identities.json)、[任务成本](costs.csv)、[成功开启](openings.csv)、[中断](interruptions.csv)。context 和 labels 为含对话模板的输入与含结束符的目标 Token 数。空初稿没有编辑距离 |
| 是否真实更新和重载 | [状态](states.csv)为文件摘要，[分段曲线](curves.csv)为每 16 步均值，[后续逐组更新](updates.csv)为梯度和内存参数摘要。文件与内存摘要算法不同。无更新组保留，梯度空白 |
| 模型交付是否可靠 | [逐题](cases.csv)、[成对](pairs.csv)、[无判定分类](failures.csv)、[语言干预](language.csv)。reward 留空表示无有效判定，严格通过的分母始终含这些项。old 为初稿错误行数。按 run、group、side、form 关联，native 单列 |
| 偏好来自何处 | [候选关系](preferences.csv)、[替换记录](substitutions.csv)、[偏好变化](margins.csv)。ref 和 final 是两答案的序列对数概率差，margin 是差值的变化。chosen 和 rejected 列只记录长度 |
| 策略梯度是否有信号 | [修复采样](samples.csv)、[重算误差](drift.csv)、[训练轨迹判定](episodes.csv)、[动作分布](decisions.csv)。i 为组号，k 为组内编号。reward 是原始功能判定，value 或 score 是训练用值 |
| 是否使用真实反馈 | [诊断评测](diagnosis.csv)按同一 run 和 mode 将同契约相邻两个 id 配对。单题时间为批时间均摊。三种双动作条件复用首次选择和测量，各列估计单独运行成本，不能相加作实际墙钟 |

jobs 的 wall 是保护进程记录的秒数，rss、peak、swap 和 available 单位均为字节。peak 指 MLX 分配峰值。训练 seconds 不含启动和独立参考缓存，ref_tokens 另计。训练 tokens 按实际序列长度含重复上下文计算，不含填充、额外检查或验证。answers 为 SFT 标签、DPO 参与比较的答案位置或在线非零优势的动作位置，不能合称正确答案。诊断 samples 以动作计，episodes 以两动作交互计。

复算结果中 runs 的计数为分子与分母，all-paired 是按单题计，all-both-paired 才是同初稿双规格全对。跨面板汇总不用于推断独立性，all-strict 会混入额外对象。comparisons 的 after 减 before 为方向，按对象整体有放回抽样 4,000 次，固定种子 926，保留对象内全部种子与相关样本。这里只给探索性区间。独立测试另从逐题判定交叉复核，公开表不能还原模型的原始生成、完整训练样本或私有验证输入。
