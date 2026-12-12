# 真实错误起点：修复是否发生，最终提交了哪一版？

把历史错误源码变成修复材料，只完成了生产的一半：还需要确认模型能够在受控环境里操作这些材料，并留下可核查的修改、反馈与独立评分。本轮对[两份已完成来源核验的 AHB→APB 起点](historical-repair-production.md)各运行一次新模型试次，**两条都有效编辑并提交，终局奖励均为 0；独立保留评估也分别为 0。** 没有动作协议拒绝或基础设施失败，没有替换失败样本。

这两个结果不能估计稳定修复成功率，也不能证明增加预算或详细反馈一定有效。它们提供了更具体的观察：四次公开测试反复检出地址转换错误；一条提交了未经公开测试的新源码，另一条恢复并提交了已经明确失败的同一源码。

[预先声明的研究条件](../experiments/task-space-v2/history-repair-calibration-v1/study-design.json) · [实际结果与成本](../experiments/task-space-v2/history-repair-calibration-v1/summary.json) · [证据清单](../experiments/task-space-v2/history-repair-calibration-v1/manifest.json)

## 同一功能契约，新的求解起点

AHB-Lite 的请求携带系统地址，APB 目标在这里接收窗口内的局部字地址。例如窗口从 `0x80001004` 开始时，该地址应转换为 APB 地址 `0`。完成一次合法 APB 访问还不够，跨接口的地址、访问尺寸、数据和响应必须对应同一请求。

两份起点均来自历史模型**首次实际公开测试确认的功能失败**，保持原字节，没有人工整理成单一缺陷题。原任务 Spec、合法对照、错误对照和功能判据不变；终局和保留结果不用于挑选起点。历史审核会检查旧记录内部一致性，但选择规则只使用公开失败。

![历史公开失败经来源核验成为修复起点；求解只能读改 Spec 和 RTL，提交停止后执行独立新评分。](diagrams/historical-repair-boundary.svg)

[查看原尺寸图](diagrams/historical-repair-boundary.svg)。图中的机制验收与本轮真实模型求解是不同证据，不能互相替代。

首次调用前冻结两份源码、三类输入、运行及审计代码、执行顺序和停止规则。每份只启动一次独立会话，顺序为顶端地址窗口、非零偏移窗口，不补抽样本。工具为 `read/edit/test/submit`；每条最多 20 次动作、20 次模型请求、2 次公开测试。模型为 `deepseek-flash`、reasoning off，每次输出最多 4096 Token。精确权重版本、采样随机种子和温度不可取得，未声称确定性复现。

公开反馈包含 PASS/FAIL、错误类别、候选哈希和剩余次数；不含完整验证日志、具体向量或参考修复。模型自主决定是否先测后改、是否使用测试以及提交哪一版。提交后确认求解停止，才执行独立终局评分及保留评估。

## 两条轨迹发生了什么

| 起点 | 编辑 / 公开测试 / 总动作 | 公开测试 | 最终源码的公开验证身份 | 终局 / 保留 |
| --- | --- | --- | --- | --- |
| 顶端地址窗口 | 3 / 2 / 8 | FAIL → FAIL | 新源码，未测试 | 0 / 0 |
| 非零偏移窗口 | 4 / 2 / 9 | FAIL → FAIL | 恢复此前已 FAIL 的源码 | 0 / 0 |

两条都消耗了全部公开测试额度，四次失败反馈均实际进入后续模型请求。动作提案、执行与结果送达分别审计；17 次工具调用全部执行，没有把未执行的文本动作算作编辑。首条的第一次编辑实际失败；第二条在首次测试前已编辑两次，第一次编辑没有被测，不能替它补写正确或错误结论。

### 错误没有消失，编辑次数却增加了

事后核查[已执行的公开日志](../experiments/task-space-v2/history-repair-calibration-v1/public-witnesses.json)，第一条两次均报告 APB 地址为 `ffff0000`、预期为 `00000000`；第二条两次均报告 `80001004`、预期为 `00000000`。完整诊断**没有送给求解模型**，这里只作为离线解释，不伪装成当时反馈。

源码也支持这一判断：第一条最终实现先计算局部偏移，却在生成 `word_addr` 时重新加上 `BASE`；第二条最终实现直接将 `haddr` 按字对齐后输出。两者都保留了系统地址。终局独立评分确认最终实现仍存在事务功能错误，但首个失败会阻止后续检查，不能据此认为其余时序行为都正确。

### 最后一次编辑不一定产生新候选

第二条在动作 4 生成源码 `4ad53fc7…`，动作 5 测试 FAIL；动作 6 改为 `a86c0ace…`，动作 7 再次 FAIL；动作 8 恢复 `4ad53fc7…`，随后提交。最终源码与第一次已失败版本完全相同。它不是“从未测试”，也没有证据表明回退到更好的实现。[逐动作哈希与反馈](../experiments/task-space-v2/history-repair-calibration-v1/behavior-1.json)可直接核对这一点。

第一条最终源码 `74361502…` 则与两个已测试版本均不同，属于公开未测版本；[该条行为记录](../experiments/task-space-v2/history-repair-calibration-v1/behavior-0.json)单独标注。没有给未测试的中间候选追加仿真，没有利用保留评估替模型挑选版本，也没有观察到已证实的 PASS→FAIL 回归。

## 成本与实际验收范围

实际运行版本为 VCS O-2018.09-SP2、AMBA VIP R-2020.12、**UVM 1.1d.Synopsys**。[版本标注复核](../experiments/task-space-v2/metadata-review-v1/history-repair-toolchain.json)核对全部八次评分日志，确认公开研究计划中的 UVM 1.2 是标注错误。原计划保留，更正在此独立追加；源码、实际执行配置、奖励和轨迹不变。

两条合计 **80,476 Token**，控制器观察到执行耗时约 **475.2 秒**。8 次编译耗时 271.25 秒，8 次仿真耗时 34.64 秒；由于每次首场景即检出功能错误，实际执行数量小于完整通过时的预估，未将未运行场景计为通过。两条模型步骤墙钟时间分别为 14.180、17.081 秒，包含 SDK／服务等待，不能解释为纯推理时间。API 货币费用不可取得。

新[批处理器](../environment/native_tools/history_repair_batch_v1.py)在启动前持久化意图，完成后封存原始记录并重放审计，再进入下一条。已启动但不完整的试次不自动重跑；环境或审计失效会阻止下一次启动。[完成批次恢复检查](../experiments/task-space-v2/history-repair-calibration-v1/resume-audit.json)在禁止新模型和远端执行的条件下返回相同结果，原证据保持不变。

16 项本地单元检查通过。两条实际模型记录均通过来源、SDK 送达、候选演变、原始评分归档与停止状态重放；对第一条副本实施[四项篡改挑战](../experiments/task-space-v2/history-repair-calibration-v1/v17-challenges.json)和[修复／基础身份替换](../experiments/task-space-v2/history-repair-calibration-v1/repair-identity-challenge.json)，均被拒绝。实际求解沿用此前验收的文件、进程与临时目录隔离；网络和低权限执行身份仍共享，不声称完全系统隔离。

这新增的是两条修复轨迹及 v17 交付能力，**没有新增功能契约**；当前 47 份来源匹配任务池不变。历史失败、奖励、暂停批次和交换版本均保持原样。

## 怎样复用这条生产链

需要实际商业工具、来源匹配的基础准入、已验证修复运行资格及可信侧输入。公开仓库交付代码、说明和审查后的轨迹，私有输入与运行配置不随仓库发布。

```bash
# 从已准入基础实例及已核验起点准备独立模型计划
python3 -m environment.history_repair_consumer_v1 \
  POOL_INDEX BASE_TASK INPUT_PLAN STARTER REPAIR_QUALIFICATION PLAN TRIAL_ID

# 冻结研究设计后运行；预算和精确依赖须通过 validate
python3 -m environment.native_tools.history_repair_batch_v1 DESIGN RUNS

# 原始私有记录离线重放，不新增 API 或 EDA 调用
python3 -m scripts.check_history_repair_replay_v1 EPISODE --out AUDIT
python3 -m scripts.generated_exchange_v6 PLAN EPISODE EXCHANGE
python3 -m scripts.history_repair_behavior_v1 EPISODE BEHAVIOR
```

[导出 v17](task-rollout-exchange.md#历史错误修复与-v17)把实际模型消息、工具参数、实际反馈及候选分别记录，并区分基础功能身份与修复起点身份。训练侧终局结果、独立保留结果和离线诊断各在独立分区。缺失的 Token IDs、行为概率与精确权重继续标为不可用。

## 对下一批数据的判断

[用途与选择规则](../experiments/task-space-v2/history-repair-calibration-v1/data-uses.json)保留两条作为持续失败、实际反馈曝光和提交选择研究材料；不把它们归为成功修复示范，也不由导出成功推断训练价值。

本轮已排除“动作根本没执行”这一解释，却不能区分模型对地址语义的理解不足、类别反馈过粗或验证决策问题；两次测试都用完也不能证明预算是原因。最值得单独验证的下一步，是固定这类错误起点及现有评分，比较类别反馈与**仅来自公开运行的受控预期／实际地址关系**，检验模型是否改变相关地址逻辑并复验。它应当另行冻结，与本批分开，不顺手叠加新工具、预算或自动回退。

两条不同起点各一次仍是小样本，不估计稳定成功率、不与历史生成试次合并，也不声称已证明参数训练收益。当前证据支持的是：历史错误可以在保持评分独立的条件下成为可执行、可审计的修复交付；其后是否值得扩大采样，应由实际有效修复与成本决定。
