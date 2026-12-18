# 从任务包到可核查的轨迹交付

[公开观察研究](../experiments/phase-iii/README.md)另存四动作请求摘要、公开反馈、候选和独立终局回执。按研究入口重放，未包含保留输出。

[主队列和派生任务的来源索引](../experiments/cross-model-v1/paired-study/sweeps-0888.json)累计 **1,339 条研究记录、1,277 条公开可复核工具轨迹**。统计以已封存的批次为界。另有[一次首个请求被拒](../experiments/cross-model-v1/paired-study/checker-retest/continuation.json)，没有模型回复，未计入研究记录和轨迹。20 次中断和一条[组合桥覆盖不足记录](../experiments/rollout-calibration-v1/reset-review.json)独立保留。[四次先导、首批正式试次和派生试验](../experiments/cross-model-v1/README.md)单独核对请求与回执，保留原有 v9 交换。[先导前逐条件覆盖](../experiments/cross-model-v1/coverage.csv)和[用途索引](../experiments/cross-model-v1/pilot-uses.json)分别记录实验缺口与可审查材料。前轮 E00 一条已审计失败的原始调用含工作区路径，仅保留公开摘要与清单哈希，计入研究记录，未计入公开交换。实际交互按运行条件保留原格式，重新导出不增加试次。

在划分训练与评估候选前，先把旧的同组标识按[父对象映射](../experiments/cross-model-v1/historical-groups.json)合并。它保留历史关联，还能识别规格文字和起始文件都变过的修复题。[恢复依据与本地复核方法](../experiments/cross-model-v1/README.md#为什么恢复了起点还要重新分组)说明哪些关系可从公开材料复核。

[活动研究第四轮的 30 条交付](../experiments/activity-v4/replay.json)均可重放。读回逻辑、缩减激励、桥修复和板级约束分别在原始交付文件上评分。PrimeTime 用时单列在[逐次研究表](../experiments/activity-v4/results/trials.json)，不能把时序分析时长算作仿真。后续[增量修复](../experiments/activity-v4/patch-sdk)使用实际失败终稿构造起点。原生工具的确定性检查没有模型请求，不增加交换库存。

[诊断与接收覆盖](../experiments/activity-v2/README.md)的十个历史会话仍用 v9。按计划中的反馈条件、起点与目标区分试次，不能只看交换版本。[当时的统一复核](../scripts/activity_pool_v2.py)在原生回放后重算公开与独立作业，再核对[导出哈希](../experiments/activity-v2/replay.json)。

[首轮诊断激励](../experiments/activity-v1/README.md)沿用 v9 交换，另行[复核原始测试台与事件记录](../scripts/diagnostic_replay_v1.py)。生成域 v10–v19 统一入口为 `python3 -m scripts.generated_exchange_v8 STUDY_PLAN EPISODE_OR_RUNS OUT`。

第二轮使用 v19 库存串接既有轨迹格式，逐批绑定前驱清单和新交付的摘要。已审查轨迹可以包含未提交和空奖励。见[两轮分母与修复证据](rollout-calibration-round2.md)、[提交对照](../experiments/rollout-calibration-v2/README.md)与[源码预检误拒](../experiments/rollout-calibration-v2/bridge-local.md)。

[首轮交付](rollout-calibration-report.md)中，62 条新试次有 61 条通过完整交换审计。[行为表](../experiments/rollout-calibration-v1/results/behavior.json)只投影已审查的模型交互，保留判定不参与数据用途选择。

相同的任务名称不足以确定一条轨迹的含义：Spec、验证器、公开工具和反馈版本都可能不同。统一导出入口先确认**产生轨迹的源码与所提供的任务包一致**，再使用该包自己的审计逻辑，核对模型当时真正收到的反馈。

```bash
python3 scripts/export_task_rollouts.py \
  --package SOURCE_MATCHED_PACKAGE \
  --experiment COMPLETE_RAW_COHORT \
  --out NEW_EXCHANGE_DIRECTORY
```

这里只接受受信任的项目任务包，不是加载任意第三方插件的安全边界。需要完整本地原始证据；已经筛选过的 GitHub 摘要通常不足以重新执行完整轨迹审计。

入口检查包清单、Task ID 和执行依赖哈希。v5 输出使用统一的任务及事件记录，同时保留原审计器、源实验、导出器和任务包的哈希。生成包内记录的 Git commit 可能是生成时建立的本地身份，并非公开仓库中的可直接检出提交；复现应使用公开生产器、固定基础提交和完整包清单核对源码。[重建核对](../experiments/composed-stage-v1/reproduction.json)检查的是这些文件与生产器哈希。旧 v1–v4 交付不被重写。将同一条历史轨迹转换为 v5 不会增加模型试次数。

| 输出 | 内容与用途 |
| --- | --- |
| `training/rollouts.jsonl` | 实际工具动作、送达标记、允许的反馈、最终提交和终局 Reward |
| `evaluation/heldout.jsonl` | 独立保留评估；不能替换或回流为训练奖励 |
| `analysis/offline.jsonl` | 事后首候选测量及包含评估开销的整条运行成本 |
| `artifacts/` | 按内容哈希引用的 Prompt、可见文件内容和候选源码 |
| `source-binding.json` | 实际执行、任务包、审计器与导出清单之间的来源绑定 |

综合工具轨迹还保留候选版本绑定、compile/inspect/synth/experiment/observe 次数及可取得的工具耗时。没有取得的 API 费用、Token IDs、行为 log probability 和模型权重版本继续标记为不可用；这些记录不是无损的 on-policy 训练样本，也没有据此进行模型参数训练。

“研究中存在一条试次”“原始证据足以审计”“已经形成交换记录”与“适合具体训练算法”是四个不同判断。不能将轨迹导出成功直接表述为已经得到有效训练收益。

实现：[统一入口](../scripts/export_task_rollouts.py) · [v5 导出器](../scripts/rollout_exchange_v5.py)。Task 的执行与准入继续使用[任务目录入口](task-catalog.md)。

[预算研究时的交换库存](../experiments/verification-budget-v1/exchange-inventory.json)引用并保留历史清单：107 条研究记录中 67 条具备完整工具轨迹。预算研究新增 12 条真实试次，全部经源包审计后导出，不新增交换 Schema，也不重写历史 v1–v5。

本轮有三条未 submit 的完整交互轨迹，终局记录为 `agent_incomplete`、Reward=null，保留评估未运行；没有用最后一次编辑伪造提交或补评 0。`candidate-decisions.json` 是另外的离线版本关系分析，`tool-summary.json` 是供人阅读的实际事件投影，均不冒充模型收到的新反馈。核查模型实际可见内容应回到 v5 工具事件、送达标记和源码制品。[预算研究](verification-budget-study.md)进一步解释实际测试、最终版本和事后测量的区别。

## 有限工程交付的 v6 适配

UART RTL、结构化测试事务和独立参考修复使用 [v6 导出器](../scripts/artifact_exchange.py)。它重放原始模型响应的单动作解析与 Session，核对实际送达反馈、候选内容、预算、提交冻结及来源计划，再导出相同的 training / evaluation / analysis / artifacts 职责分区。无效动作完整保留，不自动拆分或补写编辑。

[四个审计负例](../experiments/verification-resources-v1/audit-negative-checks-v2.json)实际篡改了反馈字段、送达内容、提交源码及停止确认，均被拒绝。这里的审计只验证记录一致性与信息边界，不为有缺陷的验证器背书：UART 旧版漏检对应的轨迹仍保留，当前用途状态由[研究库存](../experiments/verification-resources-v1/exchange-inventory.json)另外标明。

```bash
python3 -m scripts.artifact_exchange NEW_EXCHANGE RAW_TRIAL_1 RAW_TRIAL_2
python3 -m scripts.analyze_artifact_study NEW_ANALYSIS.json RAW_TRIAL_1 RAW_TRIAL_2
```

需要原始本地交互记录，公开摘要不能代替重放输入。v6 中的公开制品不是原始采样数据，仍缺 Token IDs、行为概率和精确模型权重；终局奖励与独立评估分离，事后测量不写回模型观察。各版本保留历史用途，不能自动把所有导出记录当成当前训练候选。

对于在可信分类器故障后中断的试次，v6 保留实际动作和已送达反馈，明确 `solver_stop_confirmed=false`、未执行终局与保留评分。审计不把未知的停止状态改为成功；只有确认没有越界评分后，才允许作为不完整研究记录导出。

## Checker 与状态寄存器的 v7 记录

[Checker／状态寄存器阶段导出器](../scripts/artifact_exchange_v2.py)识别新运行器，保持单动作重放、实际反馈曝光、候选绑定和停止后评分的职责。Checker 的首份导出使用 `68e6d97` 中的导出器；当前版本另识别状态寄存器运行器，旧 manifest 的导出器哈希与文件保持不变。

```bash
python3 -m scripts.artifact_exchange_v2 NEW_EXCHANGE RAW_TRIAL_1 RAW_TRIAL_2
python3 -m scripts.check_artifact_audit_v2 RAW_SUBMITTED_TRIAL NEW_AUDIT.json
```

[该阶段新增四条记录](../experiments/task-production-v2/exchange-inventory.json)使研究库存达到 125 条、可审计工具轨迹达到 85 条。成功、已知错误原样提交、实际修复分别解释，不以导出成功授予训练价值。终局奖励、独立评估和源码事后解释仍分开；未取得的 Token IDs、行为概率与权重版本保持缺失。UART 旧验证器存在已确认边界漏检，其历史记录保留，但不能自动继承当前训练用途状态。


## I²C 继续使用 v7 分区，运行器来源单独绑定

[导出器修订 3](../scripts/artifact_exchange_v3.py)支持 runner v9 / Session v3，同时保留旧入口；没有改写此前的 exporter 哈希或轨迹。除逐动作重放之外，它拒绝不同目录下相同计划／试次 ID 的重复记录。[实际篡改与重复身份检查](../experiments/i2c-sink-v1/README.md)均通过。

```bash
python3 -m scripts.artifact_exchange_v3 NEW_EXCHANGE RAW_TRIAL_1 RAW_TRIAL_2
python3 -m scripts.analyze_artifact_study_v2 NEW_RESULTS.json RAW_TRIAL_1 RAW_TRIAL_2
```

这两条记录使当时的[阶段库存](../experiments/i2c-sink-v1/exchange-inventory.json)达到 **127 条研究记录、87 条已审查工具轨迹**。字节试次的最后候选未公开测试却终局通过；组字试次提交同一已失败源码。分析另报候选身份、实际曝光、编译／仿真耗时，详见[行为证据](../experiments/i2c-sink-v1/behavior-cases.json)。可信侧离线诊断不补入模型实际观察；保留评估仍不用于选择训练记录。

## 多验证资源的 v8 记录

[导出器修订 4](../scripts/artifact_exchange_v4.py)为 runner v10／Session v4 增加明确版本，同时保留旧导出器及冻结结果。原始回复仍在可信本地重放；公开记录保存实际动作、送达反馈、候选内容、提交及终局奖励，保留评估放在独立分区。新审计还核对控制器结果与实际评分结果文件，拒绝仅修改最终奖励的记录。

综合任务的 `synthesis_error` 是明确结构条件未满足；它与编译错误、功能不一致和基础设施失败分别记录。成本分析单列 DC、独立参考 Formality 和自身网表 Formality，避免将几个不同判断揉成一个“形式通过”。首批四条真实记录已完成审计；[导出器修订 5](../scripts/artifact_exchange_v5.py)兼容 runner v11／Session v5，另交付一条动作拒绝提示改进试次。后者没有提交，保留 null，未执行终局或保留评估；末次公开检查没有送达下一轮模型请求，不能算作模型观察。两个版本不混合计算效果。该阶段[库存](../experiments/task-production-v3/exchange-inventory.json)为 132 条研究记录、92 条已审查工具轨迹，详见[阶段报告](task-production-stage-v3.md)。

```bash
python3 -m scripts.artifact_exchange_v5 NEW_EXCHANGE RAW_TRIAL_1 RAW_TRIAL_2
python3 -m scripts.analyze_artifact_study_v4 NEW_ANALYSIS_JSON RAW_TRIAL_1 RAW_TRIAL_2
```

这仍是工具交互数据，不提供 Token IDs、行为概率或精确权重版本。首编辑表现只取该版本实际接受的公开检查；未执行事后测试时保持未知。独立保留评估不用于替换最终交付或挑选训练样本。

## 原生调用的 v9 记录

原生工具把参数放进模型工具调用块，不再依赖从正文中解析单动作 JSON。但生成、执行和接收反馈仍是不同事件：[v9 导出器](../scripts/native_exchange.py)保存原始参数制品、被拒绝的提案、实际执行、候选、SDK 结果哈希及携带反馈的后续请求。只有该请求获得模型响应才确认曝光；同一回复内的批量调用不能互相使用尚未获得的反馈。

五条实际任务记录分别进入 [native v2](../experiments/task-production-v4/native-v2-exchange/manifest.json)和[固定文件名 v3](../experiments/task-production-v4/native-v3-exchange/manifest.json)。三条没有提交，保留 null 且不执行终局／保留评估。该批库存为137条记录、97条已审查轨迹，四条简单接口探针不计入任务分母。完整结果见[交付研究](native-tool-delivery-evaluation.md)。

```bash
python3 -m scripts.check_native_replay RAW_TRIAL --out NEW_AUDIT.json
python3 -m scripts.native_exchange FROZEN_PLAN.json RAW_RUNS NEW_EXCHANGE
```

前者重放原始事件和 Session、比对保存的实际公开结果，不进行新评分；后者再核对 SDK 生成与送达关系并导出。使用原始证据需要可信本地输入，公开摘要不能替代。模型消息和原始参数可核查，Token IDs、行为概率和精确权重仍不可取得。training、evaluation 与离线分析分别保存，未做的事后测试明确标记未执行。

[数据用途分析](trajectory-data-uses.md)是另外一层判断，目前只绑定132条历史库存，不自动将v9新轨迹或所有Reward=1记录纳入训练材料。

寄存器检查器随后增加[两条v9记录](../experiments/register-checker-v1/exchange/manifest.json)，该阶段库存为139条研究记录、99条已审查工具轨迹。rollout v4增加新任务分派和明确提交说明，底层工具契约仍是native v3；[重放审计v2](../scripts/check_native_replay_v2.py)识别该执行版本。两条均为首编辑通过并提交，不能标作多轮修复成功，旧132条数据用途集合也不自动扩大。

[SWD后续一条v9记录](../experiments/swd-read-v1/exchange/manifest.json)由[重放v3](../scripts/check_native_replay_v3.py)识别run_v5，工具契约和反馈格式未改变。SWD阶段库存为140条研究记录、100条已审查轨迹；8次编辑、4次实际FAIL反馈及失败提交全部保留。未测试的中间源码不补造评分，具体[数据用途判断](../experiments/swd-read-v1/behavior-analysis.json)只使用训练侧证据。

[结构优化新增一条v9记录](../experiments/bitfold-optimization-v1/exchange/manifest.json)，该阶段库存为141／101。[重放v4](../scripts/check_native_replay_v4.py)识别run_v6与Session v6；公开工具观察保留实际送达的结构数量，完整评分与成本另有来源绑定的研究摘要。训练终局奖励与独立保留仍分区，未测中间版本不评分。新9条原生记录的[用途审查](trajectory-data-uses.md#原生轨迹的独立用途审查)不改写旧132条清单。

## 生成任务包的 v10 记录

当任务由契约生成时，仅记录 Task ID 不足以重现一次求解。同一个名称可能对应不同的验证器修订；因此新入口同时绑定任务包清单、当前准入凭据、求解运行器及实际输入。历史准入仍可作为研究证据，但不能授权已变化的执行源码。

[v10 导出器](../scripts/package_exchange.py)与[当前运行器重放](../scripts/check_package_replay_v2.py)沿用原生调用的三个层次：模型生成了什么、控制器执行了什么、哪些工具结果实际进入下一次有响应的模型请求。源码制品按内容哈希保存，公开测试与终局提交分别绑定当时的候选。旧反馈不会因后续编辑而变成新候选的测试结果。

```sh
python3 -m scripts.check_package_replay_v2 PRIVATE_TRIAL_DIRECTORY
python3 -m scripts.package_exchange PRIVATE_STUDY_PLAN PRIVATE_RUNS NEW_EXPORT_DIRECTORY
```

这两个入口需要可信侧原始记录及匹配来源，公开摘要不能代替。它们核对已有运行，不额外调用模型或 EDA，也不使用保留结果选择候选。[实际两条完整轨迹](../experiments/task-space-v1/calibration-v2/exchange-v10/manifest.json)包含失败与成功提交；[研究报告](generated-task-calibration.md)解释一条局部回归和一条失败反馈后的有效修复。该集合不能与不同验证器版本的历史结果合成成功率。

还须区分“启动记录”“审计完成”和“训练用途”。较早的一条试次在可信分类异常后停止，没有提交；原始导出记录保留未通过当时导出审计的状态，后续专门重放只确认其为可追溯的中断研究记录。它不因此获得终局奖励，也不自动进入训练目录。对完整试次，导出成功同样不证明训练价值。

`training` 保存真实工具交互与终局奖励，`evaluation` 保存独立保留结果，`analysis` 记录离线测量范围。[候选行为分析器](../scripts/package_behavior.py)按相同源码、相同公开输入及实际送达反馈分析修改与复验；未测试的中间候选保持未测。Token IDs、行为概率及精确权重版本继续标为不可取得。本阶段是固定模型采样，尚未进行参数训练。

后续[字对齐契约的一条 v10 记录](../experiments/task-space-v1/calibration-word-v1/exchange-v10/manifest.json)独立冻结和导出，保留首候选未测试、第二候选公开 PASS 后原样提交的实际过程。该阶段合计 145 条研究记录、104 条交付工具轨迹及 1 条单独审计中断记录；不同批次不因此合并为成功率。


## 寄存器任务的 v11 记录

[v11 导出器](../scripts/register_exchange.py)沿用模型提案、实际执行与反馈曝光的三个层次，增加有限寄存器任务的来源及实际评分审计。[一条真实记录](../experiments/task-space-v1/calibration-register-v1/exchange-v11/manifest.json)包含首编辑公开 PASS 后原样提交，终局奖励与保留评估分别保存，没有事后中间候选测量。

```bash
python3 -m scripts.check_register_replay RAW_TRIAL --out NEW_AUDIT.json
python3 -m scripts.register_exchange FROZEN_PLAN RAW_RUNS NEW_EXCHANGE
```

重放过程不调用模型或 EDA；它核对原生参数、Session 状态、候选源码、实际送达反馈、评分输入和日志支持的判定。编译与仿真实际子进程耗时分开记录，保留评估开销不混入训练侧成本。缺失的 Token IDs、行为概率、精确模型权重和货币费用仍标为不可取得。

[追加库存](../experiments/task-space-v1/exchange-inventory-v2.json)保留前版哈希，截至该轮为 **146 条研究记录、105 条完整交付工具轨迹，另有 1 条单独审计的中断研究记录**。模型调用前的一次启动检查失败不计为模型试次；完整试次均保留，不因成功与否筛选。[研究说明](register-family-runtime.md)解释这条记录为何可用于实现行为研究，却不能证明调试收益或稳定成功率。


## 组合任务的 v12 与统一导出

[v12](../scripts/composed_exchange.py)交付一条真实组合任务失败轨迹：9 动作、4 编辑、2 次实际 FAIL，最终提交未公开测试，独立终局与保留分别为 0。它先验证封存文件，再重放原生动作与反馈，逐条核对实际输入、编译身份及场景判定；三项轨迹篡改挑战被拒绝。[证据与候选分析](../experiments/task-space-v1/calibration-composed-v1/manifest.json)不包含私有向量或部署日志。

统一入口 `python3 -m scripts.generated_exchange STUDY_PLAN RUNS OUT` 按冻结研究配置选择 v10／v11／v12 专用审计器，不根据 Task ID 导入任意代码。路由和寄存器历史记录通过该入口重新导出，清单哈希与已发布版本完全一致；这不是新增试次或重新评分。

[本轮追加库存](../experiments/task-space-v1/exchange-inventory-v3.json)为 **147 条研究记录、106 条完整工具轨迹，另有 1 条单独审计的中断研究记录**；之前库存保持不变。[数据用途规则](../research/generated_trajectory_uses.py)对本阶段五条完整记录核对真实反馈曝光、候选与终局，另记原始中断分母。它输出需要人工复核的研究用途，不宣称训练价值已经得到证明，也不使用保留奖励筛选训练材料。


## 共用消费入口的 v13 与质量用途分离

[新导出器](../scripts/material_exchange_v1.py)与[重放审计](../scripts/check_material_replay.py)支持 AHB 转换和 APB 寄存器两个域的共用原生执行结果。三条冻结模型试次分别导出，原始调用、实际执行、送达反馈、全部候选及最终提交保持可核查；独立评分仍按专业域审计日志与输入。统一入口 v2 继续调用历史导出器处理旧 profile，没有重写旧交换。

```bash
python3 -m scripts.check_material_replay PRIVATE_EPISODE --out NEW_AUDIT.json
python3 -m scripts.generated_exchange_v2 FROZEN_PLAN PRIVATE_EPISODE NEW_EXCHANGE
```

[本轮三条记录](../experiments/task-space-v2/material-calibration-v1/manifest.json)均通过运行轨迹审计，但其中寄存器评分被后续独立质量挑战确认存在合法结构误拒绝。该记录保留原始 Reward=0，同时附带 `quality_review.active_holds` 和 `training_selection_allowed=false`；不能因文件位于 training 分区就把奖励当作可用训练依据。其他两条也未自动获准训练使用。实际用途规则只使用训练侧行为及质量审查，不用保留结果筛选候选。

四项临时副本挑战拒绝了实际反馈、候选、奖励及完成清单的篡改；没有重新运行模型或 EDA。该冻结阶段库存为150条研究记录、109条完整工具轨迹及1条单独审计中断记录（包含在研究总数内）。运行审计数、可靠奖励数、训练选择数是不同口径。完整行为与成本见[研究报告](material-calibration-quality.md)。

## 修正版寄存器与跨域采样的 v14

[三条预声明跨域试次](cross-domain-calibration.md)全部完成原生交互、独立评分与离线审计：寄存器修正版使用 v14，AHB 保留 v13。[新增导出入口](../scripts/generated_exchange_v3.py)按冻结计划版本分派，不重写历史交换。实际 SDK 生成、执行与送达继续分别记录，终局与保留评估分目录保存。

[真实记录副本挑战](../experiments/task-space-v2/crossdomain-calibration-r1/v14-model-challenges.json)拒绝反馈、最终源码、奖励和完成清单的篡改；[批次恢复](../experiments/task-space-v2/crossdomain-calibration-r1/resume-audit.json)没有新模型或 EDA 调用。零模型机制验收不能伪装为模型轨迹。

[该阶段库存](../experiments/task-space-v2/exchange-inventory-v5.json)追加三条，累计153条研究记录、112条完整工具轨迹；一条单独审计的中断记录仍包含在研究总数内。新记录分别呈现首候选通过、持续功能失败、公开失败后的实际修复，不按 Reward 筛除失败，也不使用保留评估选择训练记录。Token IDs、行为概率及精确权重仍不可取得。

修复起点的[新增 SDK 验收](repair-material-consumption.md)是零模型的确定性机制记录，不进入 v14 模型交换或上述 153／112 库存。后续真实修复试次需要单独冻结研究条件，并为原功能契约、修复身份和起始源码补充对应审计；不能把现有模型导出器的成功当作新 profile 已获验收。


共享构建消费 profile v3 新增[离线重放适配](../scripts/check_material_replay_v3.py)，已核对实际确定性 SDK 记录及四类评分记录篡改；[证据](../experiments/task-space-v2/banked-backlog-v1/consumer-replay-v3.json)明确 `training_eligible=false`。该阶段尚无对应真实模型轨迹验收，不构成新交换版本，也不增加当时的 153／112 库存；批量实例准入与消费计划准备同样不计作模型轨迹。


## 共享构建准入消费的 v15 与质量复审

[新预声明批次](banked-task-calibration.md)启动四条、审计四条后按质量规则停止，另两条未启动。寄存器 profile v3 的三条记录使用 v15；AHB 的一条保持 v13。[统一导出 v4](../scripts/generated_exchange_v4.py)按冻结计划分派，终局奖励、独立保留评估和离线行为分析继续分开。实际结果为 1／0／null／1，不将 null 合并为功能失败。

试次中的 INVALID 暴露了等价端口写法误拒绝；独立正对照确认后，该阶段寄存器 v2 暂停新消费。原始交换在质量登记更新前生成，[事后质量覆盖说明](../experiments/task-space-v2/banked-calibration-v1/review-overlay.json)限制新的自动用途判断，不回填奖励或重新选取候选。审计一致性不能替代评分规则正确性。

[该阶段库存](../experiments/task-space-v2/exchange-inventory-v6.json)为 157 条研究记录／116 条完整已审查工具轨迹；仍有一条独立中断审查计入研究分母。四条本批轨迹均保留，未追加或替换样本；没有中间候选事后仿真。


## 语义提交入口与 v16

[新消费资格与一条真实模型校准](semantic-consumer-readmission.md)使用 profile v4，保持原任务功能与旧记录不变。v16 在既有分区之外明确绑定源码入口、端口解析器与包装层身份；它不将旧 v15 的 INVALID 改成成功，也不续跑质量停止的批次。

[完整交换](../experiments/task-space-v2/semantic-consumer-v3/exchange/manifest.json)记录五次有效动作、一次编辑、一次公开 PASS 及同源码提交。终局 Reward=1；保留评估单独保存。7,699 tokens 与三次独立编译／仿真成本可追溯，没有中间候选事后测量。该轨迹能支持工程实现示范复核，尚不能支持失败后修复或训练收益判断。

原生资格检查曾漏检结构化反馈副本变异，已通过独立 Controller／Session 重放修正，前后记录保留。模型记录另经[四项篡改挑战](../experiments/task-space-v2/semantic-consumer-v3/model-challenges.json)及已完成批次恢复检查；审计不重新执行模型或 EDA。使用 `scripts.check_material_replay_v4` 核对原始本地记录，`scripts.generated_exchange_v5` 按冻结 profile 导出。Token IDs、行为概率、温度数值和精确权重版本仍不可用。


## 历史错误修复与 v17

[两条预声明的真实 AHB 修复试次](history-repair-calibration.md)复用原功能判据，以实际历史错误作为初始材料。v17 显式区分 `task_id`（修复身份）与 `base_task_id`（功能契约），绑定原源码哈希、起点清单与公开错误见证；不把修复起点计为新功能契约。

[`generated_exchange_v6`](../scripts/generated_exchange_v6.py)增加该 profile 的显式分派，保留原有 v10–v16 入口。新[重放审计](../scripts/check_history_repair_replay_v1.py)核对来源、SDK 收据、控制器状态、候选字节与独立评分归档，再由[导出器](../scripts/history_repair_exchange_v1.py)输出实际模型消息、参数和反馈。`training/` 保留终局结果，`evaluation/` 单列保留结果，`analysis/` 明确没有中间候选补测；离线公开日志解释另存，不能加入模型当时的反馈。

两条都有效提交且 Reward=0，全部保留。一条最终源码未公开测试，另一条与已 FAIL 的旧版本完全相同，说明仅统计编辑动作不足以判断候选是否获得验证。[五类篡改及完成恢复检查](../experiments/task-space-v2/history-repair-calibration-v1/manifest.json)实际执行且没有新增模型或仿真。该版库存追加两条至 160 条研究记录／119 条已审查工具轨迹；这不是训练效果或成功率结论。


## 单目标与多目标 AHB 的 v18 交换

[消费分派](../scripts/generated_exchange_v7.py)为共享构建的单目标 profile v5 和多目标 profile v6 选择[对应重放器](../scripts/check_material_replay_v6.py)，旧 profile 保持原有导出版本。[首六条普查](../experiments/rollout-calibration-v1/README.md)含五条 v18 和一条寄存器 v16。未提交的记录也能完整重放，奖励仍为 null。复核工具行为时，[分析入口](../research/rollout_census.py)按动作序号和源码摘要关联实际测试，并单独检查送达。识别修复还需审查错误与修改的工程关系。

## 单目标 AHB 新资格与 v19 轨迹

[导出器](../scripts/generated_exchange_v8.py)先核对 v13 的新消费资格、计划和执行封存，再重放受控动作、实际送达和每次公开评分。[两条路径](../experiments/activity-v1/H-review.json)都取得了模型动作和真实仿真证据。两条轨迹均未提交，终局保持空值。旧计划仍由旧适配器处理，不能仅凭控制器版本相同沿用新资格。

### 多工程活动的同版重放

[六个批次](../experiments/activity-v3/replay.json)都使用 v9，清单还固定了导出程序的文件哈希。前四组使用[原导出入口](../scripts/native_exchange.py)，R 和 X 使用[可记录嵌套编译的版本](../scripts/native_exchange_nested_v1.py)。X 组的 001 提交先做引脚检查再跑原套件，每个通过的角色实际编译两次。用新版重建早期清单会因程序哈希不同而失败。[批量复核](../scripts/activity_audit_v3.py)按冻结批次选择版本，重新执行轨迹和证据核对，重建的 54 份清单与各自原件逐字节一致。没有改写旧清单。

[002 至 004 的受限修复](../experiments/activity-v3/README.md#把完整工程收窄到可以逐项验收的修复)只在终局引脚检查通过后继续运行完整套件。三条交付验收和[六条序列验收](../experiments/activity-v3/sequence-sdk-plan.json)都没有调用模型。做跨批次拆分时，还需核对[初始文件和中间编辑](../experiments/activity-v3/ancestry.json)。只比较终稿会遗漏从历史失败派生的同源任务。

[后续 30 条原生交互](../experiments/activity-v4/replay.json)均完成重放和独立评价核对。[新的准入清单](../experiments/activity-v4/admissions.json)另列模型窗口关闭后通过的入口。它们的工具验收不会增加模型分母。002 的原件在新格式条件下重跑完整套件，003 重跑中间文件，两者均只进入[独立复核](../experiments/activity-v4/README.md#失败后还有删行解吗)，不改变交换中的原奖励。

复用轨迹做难度分析时，应将原条件摘要与实际运行入口、起点、规格和反馈共同匹配。[分组程序](../research/activity_strata_v4.py)用原批次计划核对反馈。按文件选示范时还应检查最后一次修改后是否实际复验，见[去重后的两种取法](../experiments/activity-v4/README.md#同一份正确文件保留哪次求解)。
