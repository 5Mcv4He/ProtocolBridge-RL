# 从读响应电路拆到一条断言

SWD 调试主机读取数据时，如果目标设备要求等待，主机应该重试。但如果此时有设备不该驱动总线却仍在驱动，就必须报告错误。在[整段读响应实验](../capture/README.md)中，36 次启动只有 3 次正确。短探针发现多份交付在事务完成时输出错误。把应答和传输阶段先解码好，只让模型检查局部关系，能做到什么程度？

## 检查什么

这里交付一条 SystemVerilog 时序断言。断言要指定何时检查、当拍还是下一拍生效、哪些输出必须满足要求。只写永远不会触发的断言，即使从未报错也不能过关。[六个契约](../../../research/phase_v/host_properties.py)分别检查非成功应答后的短返回或补齐时隙、等待期间有无驱动冲突、正确或错误的奇偶校验。

对每一对规则给出同一份错误断言，另提供语法不同但错误行为相同的版本。每项独立求解三次，按配置摘要打乱轮内顺序。首次两项计入原计划。模型只能提交限定语法的断言体。公开测试抽取 24 个相邻采样对，终评穷举四个二值信号的全部 16 × 16 组合，对照触发、当拍失败及次拍失败。额外时序检查与穷举空间存在重叠。这个范围不包括任意长度的 SystemVerilog 断言或总线解码。

## 实际观察

[36 次求解](summary.jsonl)全部有完整回执，35 次提交，33 次二值判定，32 次正确，1 次功能失败，3 次空奖励。5 条完整修复链。规则切换与写法切换各得到 18 对匹配观察，两种比较中均有 15 对双方可判定，14 对双方正确。[两套配对](pairs.jsonl)共用这 36 次实验。

|检查对象|规则一|规则二|
|---|---|---|
|非成功应答|短返回 6/6|补齐时隙 5/6|
|等待|无冲突 3/6|驱动错误 6/6|
|数据校验|校验错 6/6|校验正确 6/6|

无冲突时的两份非法交付都使用了未声明的 request。原规格用英文动词 request 描述重试动作，尚不能确定这个用词是否诱发错误。另一份交付 `host-v1-w2-08` 检查了驱动状态，却没有检查重试和报错输出。在 256 对输入中有 64 对触发不同，112 对当拍报错不同。两种差异可能重叠。[逐版诊断](effects.jsonl)保留全部 69 次编辑。补齐时隙任务另有一次耗尽动作预算未提交。

[数据隔离](integration.jsonl)保留 12 个完整问题输入和 6 份初稿。35 份提交有 23 份不同文件、19 种标签序列。只看正确稿有 20 份不同文件、16 种标签序列、6 种有界行为。标签序列根据指定消费格式和冻结分词器重建，不能替代服务端采样记录。行为比较仅在同信号含义的接口上成立。材料与原主机共享来源组，不增加独立来源数，不进入训练候选或 Standard。

短断言与完整电路涉及不同信息、不同交付长度和不同验证范围。两者不能用来估计单个工具的因果收益，也无法证明完整设计失败仅源于架构规划。这里的 2026 年 12 月 22 日 deepseek-flash 服务关闭思考模式，16 次请求、16 个动作、3 次公开测试。196 个响应合计 252,821 Token，含 200,931 缓存命中和 9,291 输出，估算约 0.17 元。服务没有冻结权重证据。

## 运行与复核

在仓库根目录执行。先从 list 取一个配置摘要作为 CONFIG。可用 [Agent 接口](../../../docs/engineering-suite.md#诊断会话)和参数 panel='host' 运行独立求解。

~~~sh
python3 -m research.phase_v.diagnostic --host list
python3 -m research.phase_v.diagnostic --host start "$CONFIG" inputs
python3 -m research.phase_v.diagnostic --host score "$CONFIG" property.sv
python3 -m research.phase_v.registry --latest trace host-v1-w2-08
python3 -m research.phase_v.host_results replay-host
~~~

[工业门禁](../host-vcs.jsonl)包含六个契约各两种合法实现和四种错误变体。模型交付另按契约汇编成[六组仿真](vcs.jsonl)，覆盖 33 份可解析交付。工业工具只执行白名单解析后重新输出的表达式。仿真器在复位与连续采样下比较触发和报错并核对整组判定。每组另放入合法和错误控制。公开复算核对测试材料及回执，不需要商业工具，也不会发起新推理。

完整复算先按[上游说明](../capture/README.md#复用和核对)生成 joined-capture 等目录。以下命令重建[原 91 项需求的研究对照](scope.jsonl)、台账和合并索引。

~~~sh
python3 -m research.phase_v.host_results joined-host \
  --join joint/revised versions.jsonl "$PB_CODEC" \
  with-ids/results/ledger.jsonl join-samples/ledger.jsonl join-production/ledger.jsonl \
  join-flow/ledger.jsonl join-probes/ledger.jsonl join-stops/ledger.jsonl joined-capture/ledger.jsonl \
  historical-ids/identities.jsonl with-ids/results/identities.jsonl join-samples/identities.jsonl \
  join-production/identities.jsonl join-flow/identities.jsonl join-probes/identities.jsonl \
  join-stops/identities.jsonl joined-capture/identities.jsonl
~~~

## 写对之后发生了什么

在 144 次电路和断言求解的 591 次编辑中，54 个会话曾经写出通过原终评的版本，最后有 51 次正确交付。其余三次有两种不同的经过。

- 两次双路入队任务都用完了三次公开测试。检查器在动作 13、被检查电路在动作 10 和 11 写出了正确版本，之后又被改坏。一个会话未提交，另一个提交了失败版本。
- 补齐时隙断言在最后一个动作才写对。还剩一次测试额度，已经用完全部 16 个动作，无法提交。

这四份中间稿的同版公开测试都没有送达。事后分别重放公开测试、追加独立事件检查或断言表检查，并做了[四次工业复验](intermediate-vcs.jsonl)。四份都通过，原始奖励、工业终稿覆盖和模型试次数不变。出现这些问题的会话数很少，不能据此推算增加测试预算的效果。

运行 `python3 -m research.phase_v.edit_review "$PB_IV"` 从两组模型交互重建选择过程并核对工业回执。分析使用了终评，只可用于离线复核，不能当作模型当时可用的版本选择策略。

后续[双路入队对照](../queue-budget/README.md)固定动作上限，比较三次和五次测试，分别记录执行测试、接收结果和提交。
