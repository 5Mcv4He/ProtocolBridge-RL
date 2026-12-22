# 已经读出了故障，可以停机了吗

一次读取把掉电保持电路的故障和其他可能性区分开了。但电路还处在隔离状态。工程师此时可以判断故障，却必须等控制器回到运行状态才能停机。在本组 39 条假设路径中，有一条需要多等四条指令。只检查读数会提前放行。

[完整策略实验](../README.md)的 96 次求解均未通过。为了分开研究分支选择、停止时机和成本优化，我们固定控制器执行的指令，只要求交付 JSON 数组，按假设顺序给出每台设备最早可以停止的指令编号。换一种故障发生频率不会改变这个答案，因此从原有 16 个问题中保留 8 个不同问题。每个问题从全部执行到底的同一张表出发，分别只提供规则，或再提供按指令分组的读数。两组保持相同判据。

## 模型能从读数推导出停止时机吗

[48 次交互](summary.jsonl)均提交并取得二值结果。每组每题三次，先导两次计入。只给规则时正确 0/24，附读数后正确 2/24。两次均为首次编辑成功，分别来自掉电保持电路的两道不同问题。没有同一配置三轮都通过。这个小面板只能说明在两题上出现了成功。

|设备|只给规则正确|附读数正确|至少一项过早|仅过晚|
|---|---:|---:|---:|---:|
|四单元存储器|0/9|0/9|18|0|
|掉电保持|0/15|2/15|21|7|

[配对清单](matched.jsonl)按问题和轮次匹配。旧实验还要设计策略和优化执行成本，不能用这里的成功率计算同条件提升。即使所有行都在最早时刻停止，[原契约复算](transfer.jsonl)发现只有 3/16 达到全局最优。其他问题还需要改变测试动作。

**初稿泄漏检查**　8 个问题只有 5 种初稿。先看过全部答案，再给每种初稿记住一份答案，最多能在同一批问题上答对 5/8。让每题改用另一道同初稿问题的答案，6 个具备邻题的情形全部失败。初稿能够提示行数和指令上限，但不足以确定完整规则。此处按问题统计，不重复计算两种反馈。

## 判据和证据

[生成器和评分器](../../../../task_families/production_test/stopping.py)逐条指令缩小仍不可区分的故障集合。另一路直接比较每对读数历史，再找允许结束的最早控制状态。每次评分用提交指定的前缀重新仿真。正式判断要求所有行准确，越界或格式无效记空，工具异常中止。[工业复核](vcs.jsonl)按设备、信息条件和结果类型取首例，对 7 份提交的前缀执行 VCS，编译和仿真分别累计 8.53 与 2.33 秒。它检查电路行为，最早停止时刻由上述两条路径判断。

本次使用 2026 年 12 月 22 日返回的 deepseek-flash，关闭思考，16 动作、16 请求、3 次测试，输出每次上限 7,000 Token。模型权重无法精确冻结。435 次请求、769,966 Token，缓存命中 644,352，输出 19,654。按使用量估算 0.39 元，冷缓存情景 1.66 元。批次耗时合计 96.61 秒，请求累计 240.41 秒，在线评分 8.30 秒。

[来源复核](integration.jsonl)保留原自适应任务关联。16 种完整输入、43 份不同提交和 43 种标签序列均属研究材料。新任务没有改变 Standard 或历史评分。

## 使用和重放

列出配置后，取其中的 config 作为下列 CONFIG。交付文件名是 stops.json。准备输入与评分需要匹配的 Icarus Verilog 前缀，读取历史结果无需仿真器。

~~~sh
python3 -m research.phase_v.diagnostic --stopping list
python3 -m research.phase_v.diagnostic --stopping start "$CONFIG" inputs
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --stopping score "$CONFIG" stops.json
python3 -m research.phase_v.stop_results summary
python3 -m research.phase_v.stop_results trace stops-v1-w1-03
~~~

可用 [Agent 回调](../../../../docs/engineering-suite.md#诊断会话)，传入 panel='stopping'。完整复算先按[上一组说明](../README.md#独立复算)生成台账，再在空目录重建下列结果。只复核本次交互可省略 --join 和后续参数。

~~~sh
python3 -m research.phase_v.stop_results build join-stops "$PB_IV" \
  --join joint/revised with-ids/results/ledger.jsonl join-samples/ledger.jsonl \
  join-production/ledger.jsonl "$PB_CODEC" historical-ids/identities.jsonl \
  with-ids/results/identities.jsonl join-samples/identities.jsonl \
  join-production/identities.jsonl join-flow/ledger.jsonl join-flow/identities.jsonl \
  join-probes/ledger.jsonl join-probes/identities.jsonl
~~~
