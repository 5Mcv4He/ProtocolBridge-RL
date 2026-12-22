# 多两次测试，能保住已经写对的队列吗？

[早前的两次求解](../host/README.md#写对之后发生了什么)都在用完三次公开测试后写出了正确版本，交付前又改坏了。我们据此提出两个可能性。多给测试机会，模型可能及时确认已写对的版本。测试也要占用动作，模型可能耗尽提交机会。

## 对照条件

双路入队器只有一个空位时，两路同时申请。允许按顺序接收第一路，还是必须整批接收？两种规则分别要求实现电路或检查器，初稿分别为骨架或共用错误稿。对这八个条件各做三轮，每轮在相同条件下独立启动两次，唯一干预是公开测试上限为三次或五次。测试、编辑和提交共享 16 个动作，模型请求最多 16 次。按摘要排列轮内条件和组内顺序。首对先导计入[冻结清单](enrollment.jsonl)，不替换空奖励或中断。

使用 2026 年 12 月 22 日的 deepseek-flash 服务，关闭思考模式，无法确认不可变权重。两种额度复用同一评分器。所有记录与原队列同源，单独用于研究，不补写原试次、不计入 Standard。

## 观察


|同一任务的测试上限|提交|正确|失败|未提交|正确／二值判定|完整修复链|未测试终稿／提交|
|---|---:|---:|---:|---:|---:|---:|---:|
|三次|22/24|8/24|14|2|8/22|4|7/22|
|五次|17/24|6/24|11|7|6/17|3|9/17|

五次组有 18 次实际用了第四次测试，其中 13 次用满五次。两组全部 9 次空奖励都发生在动作耗尽时。[24 对结果](pairs.jsonl)中，双方正确 1 对，仅三次组正确 7 对，仅五次组正确 5 对，双方都未正确交付 11 对。每组都有 6/8 个条件至少成功过一次。这些条件共享同一队列设计，重复次数少，无法据此断言增加测试机会会降低成功率。

比较 244 次编辑时，我们用原终评离线检查每个版本。17 个会话曾写对，14 个正确交付。另三个会话暴露了两种不同问题。

* 三次组的 `queue-tests-v1-w2-08` 在动作 9 和 12 写对，当时分别还剩两次和一次测试机会。两份文件都在测试前被改掉。
* 五次组的 `queue-tests-v1-w3-01` 和 `queue-tests-v1-w3-07` 在动作 15 写对。动作 16 实际执行测试并通过，但没有下一轮接收反馈或提交。这与根本没测过不同。

[四份中间稿](intermediate-vcs.jsonl)均通过额外工业复验。复验信息没有交给模型，原始空奖励保持不变。若要研究保留提交机会，应另设对照，不能把最后一次测试自动计作提交。

[独立检查](checks.jsonl)按队列内已有的 85 种数据排列构造状态，对每种状态施加 128 种同拍事件并排空，复现了 14 次正确和 25 次失败。检查器另接受错误观察。有限前缀不能覆盖任意隐藏状态。按额度、角色与结果分层，补查全部正确稿和公开通过但终评失败的稿件。[24 次工业仿真](vcs.jsonl)含 22 份终稿和 2 次公开测试重放，终稿中 14 份正确、8 份出现反例。以上均为补充检查。

[两组用量](summary.jsonl)分别为 218 次响应、862,917 Token 和 300 次响应、1,349,510 Token。合计估算约 1.91 元，非账单。公开的会话记录、[版本分析](../../../research/phase_v/edit_review.py)和[任务对照](scope.jsonl)可用于复核。

## 复核

安装与[接收器实验](../capture/README.md)相同的开放仿真环境。先从 list 选择一个配置摘要作为 CONFIG。在新的目录生成起点，评分时传入自己的实现。接入 [Agent 接口](../../../docs/engineering-suite.md#诊断会话)时使用 panel='queue-budget'。

~~~sh
python3 -m research.phase_v.diagnostic --queue-budget list
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --queue-budget start "$CONFIG" inputs
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" --queue-budget score "$CONFIG" target.sv
python3 -m research.phase_v.registry --latest trace queue-tests-v1-w1-00
python3 -m research.phase_v.queue_results replay-budget "$PB_IV"
python3 -m research.phase_v.edit_review --queue-budget "$PB_IV"
~~~

复算会重放候选版本、检查配对、重建独立检查和工业抽样材料并核对回执，不会请求模型或调用商业工具。需要重建跨阶段关联时，先完成[上一层数据合并](../host/README.md)，再执行以下命令。

~~~sh
python3 -m research.phase_v.queue_results joined-budget "$PB_IV" --join joint/revised versions.jsonl "$PB_CODEC" \
  with-ids/results/ledger.jsonl join-samples/ledger.jsonl join-production/ledger.jsonl \
  join-flow/ledger.jsonl join-probes/ledger.jsonl join-stops/ledger.jsonl joined-capture/ledger.jsonl joined-host/ledger.jsonl \
  historical-ids/identities.jsonl with-ids/results/identities.jsonl join-samples/identities.jsonl \
  join-production/identities.jsonl join-flow/identities.jsonl join-probes/identities.jsonl \
  join-stops/identities.jsonl joined-capture/identities.jsonl joined-host/identities.jsonl
~~~
