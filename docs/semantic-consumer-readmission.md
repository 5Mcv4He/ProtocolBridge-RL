# 复用功能证据，重新验证消费路径

任务入口的一个检查错误，不应迫使所有实例重新进行无关仿真，也不能靠更新旧收据的哈希恢复使用。本阶段将证据分成两层：**未变的功能判据逐份复核，改变的源码入口与原生交互路径重新实测**。二十二份 APB 寄存器契约现通过新 profile 恢复消费，当前任务池重新开放四十七份。旧 v2 质量暂停、原始奖励和已停止批次保持不变。

本轮还完成一条预声明的真实模型试次及 v16 交换。它首份编辑公开通过，提交同一源码，终局与独立保留均为 1；这证明新链路可以使用，不证明成功率或修复能力提升。新任务身份数为零。

[分层收据摘要](../experiments/task-space-v2/semantic-consumer-v3/readmission.json) · [当前池](../experiments/task-space-v2/semantic-consumer-v3/pool.json) · [原生资格](../experiments/task-space-v2/semantic-consumer-v3/qualification.json) · [真实试次](../experiments/task-space-v2/semantic-consumer-v3/model-summary.json)

## 为什么一部分证据可以复用

[前一阶段](register-source-gate-v3.md)修复了等价端口声明被按文本拒绝的问题。新入口接受相同名称、方向、位范围和符号属性的声明分组，仍将原始提交交给 VCS；功能检查器、激励和 Reward 分类没有改变。

因此，本轮的复用依据不是“上次 PASS”，而是完整依赖和实际证据仍匹配。每份旧收据都重新调用原验证器：核对材料、源码、工具配置、正反对照、归档与实际检查结果；同时核对全部控制源码也属于新接口语言范围。二十二份实例共关联 255 份合法或错误控制源码，本地重放约 5.94 秒，新增 EDA 执行为零。这是证据复核成本，不是把 255 次新仿真压缩到六秒。

| 证据层 | 本轮处理 | 不能据此推断什么 |
| --- | --- | --- |
| 任务 Spec、v2 功能判据、完整实例对照 | 原来源严格匹配后逐份重放 | 不能继承任何新候选或新模型的奖励 |
| 语义源码入口、Session 生命周期 | 引用前一阶段新版本的真实正反例及 17 项检查 | 不能替代原生 SDK 的实际交互 |
| 原生 SDK、候选身份、反馈、停止与独立评分 | 新 profile v4 实际运行并独立重放 | 不等于完整对抗性多租户隔离 |
| 最终模型交付 | 公开、终局、保留分别重新编译和仿真 | 不使用参考的 PASS、旧模型结果或保留结果选中间候选 |

新收据通过 [register_semantic_admission_v3](../environment/register_semantic_admission_v3.py)显式连接这些层次。旧版功能准入和新版消费资格仍分别存在；任一必要依赖或证据变化，新收据都失效。七份逐例编译资格与十五份共享控制集合资格可以走同一新消费入口，但各自完整的功能证据不能省略。

新提示明确披露有限 ANSI 端口语法和源码限制，不暗中要求模型模仿模板排版。这扩大了原文本检查接受的等价表达范围，仍不是任意 SystemVerilog 前端。原始功能 Spec、初始 RTL 和全部历史试次未修改。

## 真正经过原生工具的验收

确定性检查通过实际 DSH SDK 注册工具，执行 read → read → edit → test → submit，再尝试一次提交后编辑。等价声明参考实际得到公开、终局、保留 PASS；提交后编辑被拒绝，求解停止之后才开始独立评分。六次 SDK 调用对应五次动作、一次编辑、一次公开测试，零模型请求。

验收过程保留了两项未通过记录。一项在启动前失败，没有模型或 EDA 执行；另一项是验收驱动遗漏 `edit.file`，被严格控制器拒绝，因而实际评分的仍是失败模板。没有将这次失败计为 Agent 能力测量；修正的是单独冻结的确定性调用计划，没有放宽控制器。[完整尝试分母](../experiments/task-space-v2/semantic-consumer-v3/qualification-attempts.json)包含这两项。

一次正确 SDK 检查使用三次编译、三次仿真，约 50.9 秒和 14.2 秒。包含错误驱动的全部确定性执行共六次编译、六次仿真，约 101.8 秒和 31.3 秒；不能只报最终成功那次的成本。VCS O-2018.09-SP2、AMBA VIP R-2020.12、UVM-1.1d.Synopsys 与原功能资格一致。

### 记录审计也需要独立挑战

在真实 SDK 记录副本中，把结构化公开反馈的类别改为虚构值，初版资格检查未拒绝。它核对了 SDK 返回文本哈希，却未证明结构化 `observation` 与实际控制器行为一致。这是审计输入的检出缺口，不表示求解 Agent 修改过可信记录，也不表示原始 SDK 返回错误。

修正后，资格检查在临时工作区独立重放原控制器与 Session，使用已审计的公开结果核对候选哈希，再逐项比较动作、结构化反馈、执行状态和最终源码。相同字段变异被拒绝；另五项挑战覆盖候选、终局奖励、预算计数、错误驱动及旧资格来源。[前后证据](../experiments/task-space-v2/semantic-consumer-v3/qualification-challenges.json)和[初版检查器源码](../experiments/task-space-v2/semantic-consumer-v3/qualifier-before.py)保留。修正不重新运行或改写模型，也不改变功能评分。

## 一条真实求解说明了什么

[调用前设计](../experiments/task-space-v2/semantic-consumer-v3/study-plan.json)限定一个启动名额，使用 RW 与两个 RO、固定三等待周期的现有契约。模型为 deepseek-flash，reasoning off，DSH 0.2.2rc2；20 动作、20 请求、2 次公开测试，单请求最多 4096 输出 tokens。此前停止的六条计划没有续跑或补样。采样种子、温度数值与精确权重版本不可取得。

| 可观察行为 | 实际记录 |
| --- | --- |
| 文件与动作 | 阅读 Spec／模板，编辑一次，测试一次，提交；5 个有效原生调用，0 次格式拒绝 |
| 候选选择 | 首份编辑公开 PASS；实际反馈进入后续模型请求；提交相同 SHA-256，没有 PASS 后修改 |
| 独立结果 | 终局 Reward=1；保留评估单独为 1；未事后评分中间候选 |
| 成本 | 7,699 tokens；主控完成时间约 117.4 秒；三次编译约 51.4 秒、三次仿真约 19.2 秒 |
| 不能推断 | 未观察失败后修复、回归或多候选选择；不能估计稳定成功率或训练收益 |

模型实现了地址独立、只读保护、部分字节更新和规定的等待行为。它沿用了模板的端口分组，没有使用先前被误拒绝的重复限定词写法；该写法的接受证据来自独立源码与 SDK 正对照。因而本条模型结果不能作为“修复入口提高了成功率”的对照实验。SDK 模型步骤时间约 2.7 秒，不等同于服务端纯推理耗时；货币成本不可取得。

v16 [实际交换](../experiments/task-space-v2/semantic-consumer-v3/exchange/manifest.json)分开保存实际工具反馈、终局训练侧结果、独立保留评估及离线说明，额外携带源码门槛和接口解析器身份。四项重新封存的轨迹副本挑战均被拒绝；[已完成批次恢复](../experiments/task-space-v2/semantic-consumer-v3/resume-audit.json)没有新增模型或 EDA 调用。交换目录名不自动赋予训练用途，本条适合作为待复审的工程实现示范候选，不是多轮调试示范；保留结果不参与这一用途判断。

## 复用入口与下一项研究

任务索引为 `qualified-task-pool-index-v7`，现有入口保持各自冻结范围。操作者需要合法工具配置、完整私有证据及三角色输入；公开摘要不是运行资格的替代品。

```bash
# 先产生新的分层资格；不修改旧收据
python3 -m environment.register_semantic_admission_v3 qualify SOURCE_RUN SESSION_RUN PACKAGE CONFIG NEW_RUNTIME
python3 -m environment.register_semantic_admission_v3 admit OLD_ADMISSION NEW_RUNTIME CONFIG NEW_ADMISSION
# 实际 SDK exercise 完成后，产生新的消费资格
python3 -m environment.material_consumer_qualification_v4 PLAN EPISODE NEW_QUALIFICATION

# 当前稳定消费与数据入口
python3 -m environment.task_pool_v7 INDEX
python3 -m environment.task_consumer_v5 prepare INDEX TASK INPUT_PLAN PLAN TRIAL
python3 -m environment.native_tools.material_batch_v3 DESIGN RUNS --ask-sudo-password
python3 -m scripts.generated_exchange_v5 PLAN EPISODE NEW_EXPORT
python3 -m scripts.check_material_replay_v4 EPISODE --out NEW_AUDIT
```

48 项新旧本地测试、实际 SDK、来源挑战与真实模型审计承担不同验收范围。共享执行 UID 和网络命名空间的限制仍存在；新的实现任务消费资格也不自动恢复旧版修复视图。

当前最有价值的后续工作，是将已经确认的 AHB 地址偏移和字节通道错误，转成明确错误见证的修复材料并使用稳定消费路径采样。单个 RO 契约的首次通过记录不足以支持继续批量复制相似样本。更广协议关系、能力组合和生产分布仍是长期目标；本阶段恢复的是可靠采集基础，没有新增协议或功能契约。
