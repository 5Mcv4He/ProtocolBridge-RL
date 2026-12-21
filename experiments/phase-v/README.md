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

## 谁拥有正在等待的响应

当队列已满，读走一条旧数据的同一拍还能接收新数据吗？[队列契约](../../task_families/transaction_paths/design.py)要求可以，并且先返回旧队头。换成两个客户共享的下游设备，还必须保存每个请求的客户和标签。即使请求引脚已改变，停顿的回复仍属于原客户。

两个对象都用三项缓存。队列分别支持空队列直通和先存后取，共享设备分别采用固定优先和轮转仲裁。每份契约都可交付实际电路或逐拍记分板。记分板要根据输入独立推算正确状态，即使被观察电路给出了错误的握手信号。每种交付有空模块、带存储部件的骨架、两种单错稿和一份双错稿，共 40 个研究配置。四份契约共享生成器和存储部件，不能作为四个独立来源。

在仓库根目录用 Python 3.11 以上版本列出配置和生成起点。在 PATH 提供 Icarus Verilog 13 及 vvp，或为仿真命令加上指向安装根目录的 `--prefix`。先对错误起点运行，预期看到首个引脚反例。修改文件后可再次评分。

~~~sh
python3 -m research.phase_v.channels list
python3 -m research.phase_v.channels start --task queue_stored_design_v1 --origin accept --out work
python3 -m research.phase_v.channels evaluate --task queue_stored_design_v1 --origin accept --src work/target.sv
python3 -m research.phase_v.channels controls
~~~

[开放检查](paths-open.jsonl)覆盖公开、终局与保留三组输入。每组分别验证环形存储和移位存储，并挑战满时拒收、回绕丢序、两者叠加，以及记分板始终报警或从不报警。[工业对照](paths-vcs.jsonl)记录 VCS 对相同 48 个终局用例的观测。重建命令重新执行 144 次开放仿真，按源码、向量和测试台摘要核对工业回执。独立功能判断来自[软件队列模型](../../task_families/transaction_paths/score.py)，跨工具一致仅说明这些输入下的执行一致。

仅向求解器提供生成的两个文件和公开测试反馈。终局有限向量全通过记 1，编译错误或引脚反例记 0，源文件超出约定子集或未提交时无二值结果。基础设施异常中止并复核。该检查不能证明任意长序列正确或保证可综合性。保留测试不参与反馈。这里的工业数据只覆盖对照稿。
