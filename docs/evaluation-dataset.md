# 离线交付与独立消费

想研究模型收到哪条反馈后修改了哪个文件，可以直接使用公开轨迹。若要重新判断硬件是否符合协议，则要另行运行验证器。这里交付的是前一种能力。

## 读取主实验和本阶段全部增量

这个版本包含主实验及[九批后续求解](revision-study.md)，覆盖 **163 个条件、1,012 次启动**。项目更早的研究、派生试验与检查器复测保留在[研究档案](README.md)。下列命令按固定顺序构建，使用当前路由暂停规则。请在仓库根目录选择不存在的输出目录。

~~~sh
python3 -m research.phase_ii.dataset combined --include pilot --include block1 --include block2 \
  --include spool --include repeat --include pin --include hold --include focus --include trim
pin=0f1de6791185d52989be4677ad03a2f0f28b412f665431e1d88bdafcaf325085
python3 -IS combined/consumer.py combined --sha256 "$pin"
python3 -IS combined/consumer.py combined --sha256 "$pin" --view trajectories --filter trial=trim-02
~~~

在仓库外清空环境并禁用第三方包，独立读出 tasks 163 行、evaluation 1,012 行、trajectories 993 行、solutions 569 行、failures 426 行。核对了单条轨迹查询及错误摘要拒绝。成功示范候选为主实验 519 份加本阶段 50 份。失败视图包括 341 条原始零奖励和 85 条空奖励。另有 17 条原始成功被排除出示范，仍可在评估视图中查到。五种视图有交集，不能相加。

## 只复核主实验与先导

在仓库根目录执行导出。目标目录必须尚不存在。默认只导出主队列，以下命令另加 [8 次预算先导](revision-study.md)。导出方从公开版本读取材料和回执，不需要模型密钥或商业工具。

```sh
python3 -m research.phase_ii.dataset delivery --include pilot
```

下方 pin 是此组合的清单摘要。应通过可信渠道向使用者提供摘要。交付目录内只有清单、任务表、记录表和标准库读取器。使用者从已核验的版本取得读取器，在执行前检查其来源。命令中的摘要核对目录内容，不能防止未经信任的程序冒充读取器。

```sh
pin=659781efe5d424a367aea164bfd28605c07ae9d934eb2a7eaea96603165471ea
python3 -IS delivery/consumer.py delivery --sha256 "$pin"
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view tasks --filter requirements=capacity
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view trajectories --filter trial=pilot-03-01
python3 -IS delivery/consumer.py delivery --sha256 "$pin" --view evaluation --filter provider=deepseek --filter tests_allowed=2
```

已在临时目录清空环境变量、禁用用户路径与第三方包后读取五个视图，另测摘要不符时拒绝。每种视图按行输出 JSON。条件键 condition 连接任务与求解，trial 唯一标识一次启动，cohort 分开主队列与先导。请求保存输入摘要和实际响应。trace 列出可见动作、是否执行、返回值与反馈是否送达。submission 是实际冻结的内容。用 receipt 对照公开源文件，按 source 核对终稿。读取器逐步恢复编辑、核对公开测试字节、终局、送达与用量。核对完整请求还可运行[原始审计](phase-ii-evidence.md)。

| 视图 | 行数 | 可以回答什么 |
| --- | ---: | --- |
| tasks | 150 | 主队列 148 个条件和 2 个先导起点，含可见规格、初始文件、工程义务、父关系与来源组 |
| evaluation | 896 | 每次启动的结果、预算、限制和排除原因。主队列 888 次与先导 8 次独立报告 |
| trajectories | 879 | 871 条主队列完整轨迹与 8 条先导轨迹，包含未提交和无效交付 |
| solutions | 524 | 主队列 519 份和先导 5 份成功示范候选，允许重复文件，尚未人工逐份复核 |
| failures | 355 | 285 条二值失败及 70 条空奖励，须按 category 和 reviewed 区分原因 |

主队列 536 条成功中，启动计数偏差影响的条件有一份成功，另因[路由复核](../experiments/phase-ii/README.md)排除五份同族任务的 16 份成功稿，剩 519 份。被排除的成功仍保留在评估表，不能从失败表反推全部排除数。17 条中断只提供已有的部分证据。保留评估、私有测试、商业工具日志和可信参考不进入交付目录。

## 用途和边界

- **示范与过程研究**。先按候选标记筛选，再审查最终文件、重复实现及[独立复验覆盖](../experiments/phase-ii/README.md)。repair 要求收到实际失败反馈、后来请求改变内容、最终版本重新公开通过并送达、提交和终局通过。仅有首次编辑成功也可作为正确交付候选。
- **偏好研究**。只比较任务、起点、验证器和工具配置均匹配的可信结果。空奖励、未提交和环境异常不能直接作为负例。按 keep_together 整组隔离学习与评估，新增派生条件继承父关系。公开任务仍有预训练污染风险。
- **在线交互**。可执行环境需另行配置受控工作区、已准入评分入口及工具授权。离线记录未提供精确权重版本、行为概率或采样 Token ID，不能直接用于要求这些信息的在线策略更新。本项目没有据此验证参数训练收益。

[导出实现](../research/phase_ii/dataset.py)和[独立读取器](../research/phase_ii/consumer.py)可用下方命令增加 32 次分组干预。新增 31 条完整轨迹、12 份正确交付候选和 1 次公开测试中断。为复算旧摘要，以下命令特意使用历史策略。当前选数请移除 `--archived` 并使用导出的新摘要。

```sh
python3 -m research.phase_ii.dataset extended --archived --include pilot --include block1
pin=6152c4cdf75eeb349e1fbba8920c91c26f7adaa35eece8a7d3b44ab150042308
python3 -IS extended/consumer.py extended --sha256 "$pin" --filter cohort=block1
```

在上述扩展命令后增加 `--include spool` 可再加入[八次串口组合求解](uart-spool.md)。同一发送器来源并入历史 UART 发送任务关联组，不按帧格式拆分训练与评估。

其他历史实验按[研究档案](README.md)单独访问。
