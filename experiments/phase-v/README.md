# 从已有实验查找工程缺口

一份能正确排队的电路和一个能检出队列错误的记分板，需要交付不同文件，也需要不同的证据。模型在其中一项成功，并不能填补另一项的空白。

[冻结清单](original.jsonl)保留 [IV.6 联合台账](../phase-iv6/consolidation.md)的 91 项工程要求。每行给出原判定条件、历史统计、当前入口证据和按需求编号登记的问题。同一要求可以同时缺第二个来源和另一种交付形式。32 项未观察到的需求也标有待建设标记，不能按标记数累计任务。

先按[原台账说明](../phase-iv6/README.md#一次重建全部已发布面板)得到 `latest`。在仓库根目录执行以下命令可验证起始分母。命令不会运行模型。

~~~sh
python3 -m research.phase_v.intake latest intake.jsonl
cmp intake.jsonl experiments/phase-v/original.jsonl
python3 -m unittest discover -s tests -p 'test_intake_v.py'
~~~

`binary_equal_group` 仅汇总具有二值观测且有来源关联的组，每组权重相等。`omit_one_group_range` 逐次去掉一组，用于判断对来源构成的敏感性。少于两组时不计算。工业证据链接包括复核和抽查，不能据此认定所有提交都接受了工业终评。
