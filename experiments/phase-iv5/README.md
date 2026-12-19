# 如何判断任务是否值得补测

一次成功能说明模型在这个条件下交出过正确文件。要判断这一结果能否重复，还需要知道模型、任务、起点、反馈和预算是否相同。这里把同一求解中的编辑保留在同一次启动内，按配置另算重复次数。

## 从冻结证据生成矩阵

按[数据产品说明](../../docs/evaluation-dataset.md)生成 combined 和 study，再按[跨来源消费说明](../../docs/phase-iv-consumption.md)生成 released。使用 Python 3.11 以上版本，在仓库根运行下列命令。输出目录必须尚不存在。

~~~sh
python3 -m research.phase_iv5.report combined study released audit
cmp audit/summary.json experiments/phase-iv5/summary.json
cmp audit/nulls.jsonl experiments/phase-iv5/nulls.jsonl
~~~

[索引程序](../../research/phase_iv5/inventory.py)对三个包使用固定摘要，另读补测回执和早期交换索引。可用 `--exchange` 指定原始 v2 清单再逐行核对 399 条登记。4 条单列研究只有例外记录，统计中保留未知。早期记录缺少可比字段的地方留空，不能将未知当作零。跨代文件隔离只覆盖具备完整关联材料的 4,557 次，沿用历史关联组，并合并共同规格、初稿、编辑、交付和可追溯的父子关系。最大组含 2,445 次。其余 451 条不自动分配到独立评估集。共同文件可能是模板，组间分离也不能证明不存在语义重复。

| 输出 | 使用方法 |
|---|---|
| trials.jsonl | 按试次追溯记录，历史奖励与当前用途分开 |
| tasks、experiments | 按任务或配置分组，再区分模型与阶段 |
| activities、requirements、complexity、tools | 交叉查看工程领域、交付、能力和环境。能力来自工程契约，旧系列推断标为 family_inferred |
| delivery、failure、repair、intervention | 分析提交、评分分类、首测和反馈。首测失败不等于已完成修复 |
| cost、usage、lineage | 区分有报告的 Token 和评分耗时、用途与来源。评分耗时包含开放检查，不能作为商业工具用时 |
| configs、stability | 当前配置跨批覆盖与分阶段重复表现。pass_at 是从 n 次中无放回抽 k 次至少一次成功的比例，空奖励保留在分母内 |

除 lineage.json 和 summary.json 外，输出以 JSONL 保存。各维度只列观测到的组合。缺行可能是领域不适用或尚未研究。当前资格按冻结套件入口判断，历史资格不自动延续。

## 哪些结果仍然薄弱

[重算结果](summary.json)有 5,008 条记录和 4,930 条完整交互。Phase IV 当前可重建的 1,471 个配置中，1,348 个仅一次，123 个两次。723 个只见成功、631 个只见失败、3 个两种结果都出现、85 个有二值也有未判定，另有 [29 个只有未判定](nulls.jsonl)。这些计数不足以支持稳定性判断。

这 29 个配置涉及 38 次启动。37 次耗尽动作额度，另一次内存记分板提交含规格禁止的循环。对该稿重新运行语法门禁得到 construct。不能把这 38 次全部当成服务故障补跑。应通过独立预算对照研究模型是否能把最后一次编辑交付出去。

历史主实验按相同条件和重复序号配成 444 对。双方成功 218 对，双方失败 80 对，仅 DeepSeek 成功 28 对，仅 Qwen 成功 51 对，67 对缺至少一个二值。移除整个历史路由暂停族后依次为 215、79、26、44、65 对。按 88 个剩余基础对象等权，DeepSeek 减 Qwen 的全部启动成功率差为 −8.65 个百分点。逐次留掉一个对象后为 −9.13 至 −7.98 个百分点。这个范围衡量单个对象对摘要的影响，不是置信区间。原始成功仍含历史资格问题，候选用途另查 candidate。此处未新增 Qwen 调用，也不能推断现有服务权重上的比较结果。

### 首测一样多，最终为什么不同？

[配对复算](paired.json)核对每对的初稿、规格、预算、运行入口和评分器。两个模型均有 186/444 次首测通过，但只有 121 对同时首测通过。DeepSeek 首测失败后 51/227 次成功，Qwen 为 51/167。首测无效后分别为 15/30 与 48/81。两边进入这些分组的题目不同，不能把条件比例直接解释为修复能力差异。

| 原始 444 对 | 终局成功 | 公开测试总数 | 用满测试额度 | 空奖励 | 非完整交互 |
|---|---:|---:|---:|---:|---:|
| DeepSeek | 251 | 912 | 210 | 35 | 1 |
| Qwen | 285 | 896 | 176 | 35 | 16 |

17 次中断缺少反馈字段，不能当作确认收到相同反馈。排除暂停族后保留 429 对，再限制到双方交互完整时为 413 对。仅一方成功且另一方确认失败的方向因活动而异。排除暂停族后，完整实现为 DeepSeek 5 对、Qwen 24 对，故障区分为 10 对、3 对。将空奖励分别按对两侧最有利的情景代入，429 对上的成功率差落在 −14.69 到 +1.17 个百分点。这是缺失敏感性范围，不是置信区间。按保守来源组等权的差值另查 `group_equal_gap`，该分组会随新增的来源关系合并。

## 核对新增交互与修改行为

从[配对任务说明](../../docs/paired-engineering.md)进入设计和验证活动。下面的命令逐会话核对顺序、可见版本、工具调用和奖励，再对可枚举的测试任务分析每次修改。需要使用可信版本的本仓库作为清单来源。

~~~sh
python3 -m research.phase_iv5.study pilot matched-r1 controller capacity patterns cones
python3 -m research.phase_iv5.preservation patterns cones
~~~

六组共 554 次启动，553 条完整交互，438 份提交，148 次成功、281 次失败、125 次未判定。4,112 个模型请求报告 12,845,348 Token。28 条完整修复链与成功记录重叠。不同实验检验不同问题，合计只用于核账。

## 合并补测和历史来源

~~~sh
python3 -m research.phase_iv5.joint combined study released combined-audit --cohorts pilot matched-r1 controller patterns capacity cones repeat
python3 -m research.phase_iv5.effects repeat
~~~

`joint.json` 分列阶段新增、合并总计和原配置的新覆盖。`summary.json` 中的 current、starts 和 null_stops 专门保留原库存的基线。用 `revisit.jsonl` 比较相同配置的历史与新成绩。新批次单列，不假定服务别名跨时间对应同一权重。保守来源合并仍覆盖规格、初稿、编辑、提交和已知父子关系。共享空文件也会带来连接，不能把每个工程族视为一个可独立切分的统计样本。

## 复算版本提示对照与更新补测队列

~~~sh
python3 -m research.phase_iv5.effects workspace reserve
python3 -m research.phase_iv5.joint combined study released updated --cohorts pilot matched-r1 controller patterns capacity cones repeat workspace reserve
python3 -m research.phase_iv5.frontier updated/trials.jsonl proposals --tokens 3500000 --seconds 4000 --grade-seconds 800
~~~

从联合台账读入已运行条件，分别输出基准、研究及数据生产三种备选方案。三个方案独立使用给定预算，不能相加执行。每种只选同一设计的一种配置，默认每个保守隔离组最多两项。三个方案均跳过预留契约。数据生产方案还排除与预留契约同组的其他任务。研究与基准方案标出共享来源，不能用它们证明跨来源迁移。缺少求解耗时或 Token 计量的配置先补成本证据。按历史单项最高耗量乘以新增次数，分别核算报告 Token、求解秒数及评分秒数。求解时间已包含评分，二者不可相加。预测不保证封顶。

`review.jsonl` 区分需要审查奖励、调查中断、拆解持续失败、挑战持续成功和可估算补测的条件。已暂停、保留、缺少成本记录以及其他模型的条件均不自动排入补测。`choices.json` 绑定输入摘要、历史试次及方法版本，作为冻结新实验之前的建议，不授予模型调用权限。新增数据经复核后重新生成联合台账，再对新目录执行相同命令。

可用 `python3 -m research.phase_iv5.effects progress` 重算故障计数实验，用 `python3 -m research.phase_iv5.preservation patterns cones progress` 独立复核全部可比较的输入修改。逐位检查和有序删减的规格、条件及命令见[工程对照说明](../../docs/paired-engineering.md)。新增候选通过控制检验与真实模型交付分别计数。

## 如何隔离历史成功文件

`joint` 生成的 `eligibility.jsonl` 将原记录的候选标记与当前复审范围分列。只把当前入口、开放研究入口及新增试次中有完整审计、成功提交、原候选资格且无已知排除原因的记录列为待复审正例。上游历史标记按原样保存。该口径会排除 114 条已归档的正例标记，也保留了旧实验中可查的失败、未提交和未知结果。

如果用预留契约独立评价，选择 `outside_reserve` 时连同与预留契约同组的记录一起排除，随后仍须按 `joint` 整组划分，并检查语义相似性。没有可复核来源关系的旧记录不能据此划入独立集合。不同文件数按提交内容摘要计算，重复次数仍可用于行为研究。

`joint.json` 的 `eligibility.sensitivity` 从继承组开始，先沿显式父子关系合并，再加入长度超过三个字节的相同文件，最后加入所有字节碰撞。前两种仅用于诊断短初稿的影响，任何划分都必须保留最后一种关系。该检查不能拆开上游已经合并的组，也不能证明剩余组彼此独立。
