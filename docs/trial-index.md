# 从一次提交查到工程证据

[工程资产再利用实验](../experiments/phase-vi/README.md)单列新会话、历史复验和衍生关系，未计入下方历史合并口径。

想找一份修复成功的真实交付，先看当时给了什么奖励，再看后续复验是否还认可。例如 `frames-round1-033` 的原始轨迹保留成功记录，但修订判据将它判为失败。用终稿做示范之前，还需排除与预留和评测材料相连的样本。

[查询程序](../research/phase_v/registry.py) · [冻结索引](../experiments/phase-v/trial-index.jsonl) · [需求对照](../experiments/phase-v/probe-study/stopping/requirements.jsonl) · [研究扩展](../experiments/phase-v/probe-study/stopping/extensions.jsonl)

## 最新合并口径

运行 `python3 -m research.phase_v.registry --latest summary` 或 `python3 -m research.phase_v.registry --latest audit`。加入[接收与入队实验](../experiments/phase-v/capture/README.md)、[局部时序断言](../experiments/phase-v/host/README.md)和[队列测试额度对照](../experiments/phase-v/queue-budget/README.md)后，本阶段 6,241 次启动，6,235 次完整，5,775 次提交。原判正确 2,394 次，当前正确 2,359 次、失败 3,124 次、空奖励 758 次，完整修复链 656 条。跨阶段共 19,461 条记录，19,364 条完整。19,010 条有关联信息，共 22 组，最大组 16,607 条。

`--latest` 置于子命令之前，同样适用于 list 和 trace。合并数据有 54,046 份模型响应及两次缺回执的请求。已知用量 189,507,916 Token，按批次估算 153.11 元。工业检查直接覆盖 748 份提交，涉及 729 份不同文件。新增的两份工业编译拒绝未计入此覆盖，另有 48 次电路门禁及 6 组断言门禁。断言复查覆盖可解析的表达式，按规范化后的行为计入工业覆盖。

[未提交分析](../experiments/phase-v/unsubmitted/README.md)覆盖 466 次未提交。25 份最后编辑稿离线通过，其中 4 份虽然同版测试已经运行，反馈却未送达。原始未提交记录仍为空奖励。运行 `python3 -m research.phase_v.registry --latest unsubmitted` 可逐项检查停止原因和最后一步。

## 原有需求与新发现的缺口

运行 `python3 -m research.phase_v.gap_delta --include-budget` 比较四个固定范围，加上 `--rows` 可逐项查看需求、缺口与试次。原有 91 项需求按六个维度共标记 179 次。原表中 32 项缺观测同时标有待建设，按同一原因只计一次。一项需求可以有多个问题，标记没有难度或成本权重。

- 冻结范围消除原标记 76 个。加入接收器与队列研究后为 82 个，再加入主机断言后为 84 个。后续额度实验补足一项新暴露的重复缺口，原标记消除数保持 84。新增 192 次启动中有 132 次匹配旧需求，另 30 次补全和 30 次调试未计入这些活动。
- 目前 45 项旧标记全部消除，只有 3 项在新检查中也没有缺口。原有 95 个标记仍在，另有 122 个在原清单上没有出现。例如从没有任务到有一个可运行对象后，才会检查它是否覆盖了第二个来源。
- [逐项对照](../experiments/phase-v/queue-budget/scope.jsonl)采用冻结基线加指定研究面板。它衡量观测覆盖，不赋予新配置正式基准资格，也不把全部档案中的研究样本自动计入评测。

## 复现扩展前的冻结索引

在仓库根目录用 Python 3.11 或更高版本运行。summary 输出总体数据，可按工程活动、任务族、起点、实验用途或来源组拆分。list 每行一条，多个条件同时生效。trace 返回台账记录和原始公开交互。audit 逐份核对 631 个文件的摘要、会话和响应标识、交付内容与使用量，不重跑仿真。

~~~sh
python3 -m research.phase_v.registry summary --by study_role
python3 -m research.phase_v.registry list --study-role standard --current-repair
python3 -m research.phase_v.registry list --outcome withdrawn
python3 -m research.phase_v.registry list --outside-panels --industrial-check
python3 -m research.phase_v.registry trace frames-round1-033
python3 -m research.phase_v.registry audit
~~~

索引中的 reward 是当时奖励，current_reward 是当前判定。完整交互允许模型用完预算而未提交。untested 表示实际提交的最后一个版本没有对应公开测试。outside_panels 只表示通过已有候选筛选，不能代替授权、数据质量和任务级复核。原始记录中的 initial、trace、public、submission、terminal 和 calls 分别保存起点、动作、公开测试、交付、终评与调用证据。实际未提交时没有 submission。

## 冻结范围与解释

本索引覆盖 Phase V 的 6,049 次启动。包括 6,045 次完整交互、5,612 次提交和 5,322 个二值判定。原判 2,329 次正确，其中 35 次在复核后撤销。按现判，全部启动正确率为 2,294/6,049，二值正确率为 2,294/5,322。727 次无判定中，437 次没有提交，290 次提交后没有二值结果。四次不完整交互单独保留在原分母中。

|用途|启动|提交|现判正确|现判失败|空奖励|完整修复链|
|---|---:|---:|---:|---:|---:|---:|
|校准|240|232|151|81|8|35|
|开发|3,057|2,807|1,224|1,549|284|342|
|补充重复|108|102|53|42|13|7|
|Standard|610|562|307|242|61|76|
|早期诊断|306|277|148|101|57|48|
|规则配对|366|337|94|243|29|35|
|采样历史|408|390|169|163|76|36|
|生产测试|420|401|27|281|112|12|
|流控制|228|218|106|100|22|37|
|测试设计与停止时机|306|286|15|226|65|8|
|合计|6,049|5,612|2,294|3,028|727|636|

[正式基准](engineering-suite.md)固定 122 个配置各 5 次，其中 609 次完整交互。Quick 是子集。其他面板依据失败和研究问题选入，不能把混合正确率当作固定模型基准。不同日期服务标识相同也不能确认权重一致。

与[更早的历史台账](evaluation-dataset.md)合计 19,269 条记录，19,174 条完整交互。历史原判为 7,344 次正确、9,773 次失败、2,148 次显式空奖励和 4 次未知。18,818 条能关联到来源，保守分为 21 组，最大组 16,487 条。相同的空数组也会产生传递关联。62 条通过面板隔离的早期正例候选保持原资格，新增研究面板不用于增加该数字。索引没有把模型响应当作无损的同策略训练轨迹。

## 成本和工业参与

模型侧累计 52,261 个不同响应、181,996,913 Token，其中 154,601,856 缓存命中、14,217,473 输出。按各批记录合计估算 146.28 元，全冷缓存情景 449.30 元。两者都不是实际账单。批次运行时间合计 39,769 秒，请求累计 51,288 秒，评分累计 15,014 秒，存在并发和重叠。

工业检查关联到 655/5,612 次提交，涉及 648 份不同文件。检查包含直接评分、补充复核和测试程序激励下的硬件行为检查。复核激励下的引脚不能证明测试程序已达到诊断目标。该列不区分每一种用途，具体证据见[历史工业统计](../experiments/phase-v/channel-change/accounting.jsonl)及[各研究面板](../experiments/phase-v/README.md)。

按上述历史统计和六批增量回执，VCS 编译 1,688 次，仿真 1,686 次，分别约 2,360 和 561 秒。包含两次编译异常，也包含工程控制。另计综合 103 次、等价检查 40 次、电路仿真 12 次。此处统计有归档的执行，不能据此推断所有提交都做过工业独立判定。

## 从已验证的分批台账重建

按[停止时机的复算说明](../experiments/phase-v/probe-study/stopping/README.md#使用和重放)依次生成上游台账，下面的命令验证各版本依据、关联原始记录并写入新的索引文件。输出文件必须不存在。普通查询只需要发布的索引和公开证据。

~~~sh
python3 -m research.phase_v.registry verify rebuilt.jsonl joint/revised \
  with-ids/results/ledger.jsonl join-samples/ledger.jsonl \
  join-production/ledger.jsonl join-flow/ledger.jsonl \
  join-probes/ledger.jsonl join-stops/ledger.jsonl
~~~
