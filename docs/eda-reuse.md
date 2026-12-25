# 从已有 RTL 发现下一道工程题

一份设计在功能测试中通过，综合工具仍可能发现它在某条分支上需要保持旧值。例如两个队列操作信号在复位分支没有赋值，组合逻辑就可能被实现成锁存器。新的问题可以要求工程师定位这些信号。原题的功能奖励不变，定位题按单独的证据评分。

这是研究入口。原有 Quick、Standard 与历史奖励继续使用各自的冻结版本。这里公开的轨迹与对照适合复核，已经暴露答案，不能作为未见评测。生成任务时只将 `adapter.bind` 产生的材料交给求解者。禁止把完整任务对象、评分目录或本仓库当作求解工作区。

## 从结果查到原件

在仓库根目录执行。离线核对不访问模型，也不需要安装商业工具。

```sh
python3 -m research.phase_vi.review
python3 -m unittest discover -s tests -p test_phase_vi.py
```

[逐次轨迹](../experiments/phase-vi/trials.ndjson)保留可见动作、反馈、文件内容、模型响应和终局。按 trial 关联[任务与准入对照](../experiments/phase-vi/controls.ndjson)和[批次](../experiments/phase-vi/batches.ndjson)。离线核对验证文件摘要、唯一试次、请求摘要、工具历史、版本、奖励和用量。完整请求和内部操作记录留在本地。样例取出一份第二代反例题，检查输入并实际评分。

```python
from research.phase_vi.review import rows, task
item = next(x for x in rows('controls') if x['trial'] == 'vi-recycle-00')
job = task(item)
print(job.spec())
print(job.grade('0'))
```

实际执行需要 IV 和 VL 指向 Icarus Verilog 和 Verilator 的安装前缀，YS 指向 Yosys 可执行文件。本次使用 Icarus 13、Verilator 5.054 与 Yosys 0.72。摘要绑定的运行条件发生改变时使用新目录。对不受信任的 RTL 必须先提供隔离计算环境、资源限额和无凭证账户。单文件筛选、临时目录和超时只适合受控输入，不能替代沙箱。

```sh
python3 -m research.phase_vi.review --rescore
mkdir -p work
python3 -m research.phase_vi.assets work/inventory.db
python3 -m research.phase_vi.batch --archive work/inventory.db work/intake
python3 -m research.phase_vi.batch --input work/intake/intake.ndjson work/intake
```

先创建空的 work 目录。归档抽样在 Phase V 的 target.sv 终稿中排除首轮 2,048 份编辑的文件摘要，按家族轮流取样。第二次调用展示同输入恢复。换成自己的逐行 JSON 文件时，每行提供非空字符串 id、source、family、lineage、task、spec。source 是完整源码。spec 使用稳定的规格身份，同一问题的多版保持一致，id 则每版唯一。lineage 表示共同来源。无法确认归属时不得拼接无关版本。按行顺序比较同来源、同契约、同任务和接口的相邻可判定版本。新输入不自动获得功能正确标签。

## 批处理做了哪些判断

[资产目录生成器](../research/phase_vi/assets.py)连接原始试次、文件版本、奖励和来源。[筛查器](../research/phase_vi/screen.py)只对单模块白名单实际调用工具。其余制品保留原身份，包含不能单独编译的片段。临时失败需要单独检查，在新目录重新运行。

| 工程问题 | 自动选题依据 | 独立检查与适用边界 |
|---|---|---|
| 等价改写 | 同题同接口有行为相同、单元数或深度更好的版本 | 二值输入最多 12 位，Icarus 全枚举加 Yosys SAT。硬门禁通过后检查布尔单元和最长门链 |
| 找反例 | 两版真值表不同，且存在相同响应 | SAT 复核差异，交付一个确实区分输出的输入向量 |
| 最短区分序列 | 同一会话的两版时序逻辑在四符号、三拍内可区分 | 84 个词全部检查。每个词新建独立仿真实例，验最短长度和两个输出值 |
| 翻转测试 | 单份源码，64 个三拍词中最多 16 个最优解 | 全字异或计数与逐引脚比较，按最优答案集合去重。未建模内部节点、负载、毛刺和能耗 |
| 推断锁存器定位 | 原功能成功、静态告警、综合推断相交 | 原始 RTL 工业综合标签、诊断副本 Yosys 和 Verilator 交叉检查。没有工业标签不能自动准入 |

时序入口仅处理支持的 target 模块、正沿时钟和高有效复位。两个复位周期后逐拍输入，下降沿后采样。它测量指定的数字引脚行为，不要求输入符合某项协议的所有合法事务。最短性仅在这个字母表中成立。不同测试台共用接口解析和字母表，仍可能有共同盲区。

研究用的四动作环境复用既有交互循环。每次公开测试和终评独立重算。动作上限 12，模型请求上限 12，公开测试 3 次，每次输出至多 3,500 Token。模型只看到公开类别。评分为 1、0 或空值，另存等价性、差异输入数、是否区分、是否最短、预测是否正确、翻转次数或遗漏信号等诊断。翻转任务可用达到的翻转数除以可达最大值比较合法候选，严格通过仍须达到最大值。禁止将这些不同量纲的指标直接相加。

## 完整历史重建

在上面生成的目录中继续。主档与千份接入实验有重叠，勿相加。仓库文件盘点要求本地 Git 历史保留原始提交。以下命令不启动模型。耗时与并发有关。

```sh
p=research.phase_vi
python3 -m $p.uart work/inventory.db
python3 -m $p.sources work/inventory.db work/repository
python3 -m $p.screen work/inventory.db work/tool1.db
python3 -m $p.pipeline analyze work/inventory.db work/tool1.db work/analysis
python3 -m $p.pipeline produce work/inventory.db work/analysis/finite work/tasks
python3 -m $p.clocked work/inventory.db work/allclock
python3 -m $p.sequences work/inventory.db work/allclock work/allpairs
python3 -m $p.diversity work/inventory.db work/allclock work/allpairs work/pair-index.json
python3 -m $p.activity work/inventory.db work/allclock work/activities
d=experiments/phase-vi
python3 -m $p.recycle $d/trials.ndjson $d/controls.ndjson work/rebuild2
python3 -m $p.recycle $d/trials.ndjson $d/controls.ndjson work/rebuild3 --batch recycle
```

最后两条命令从实际编辑中选择与原行为不同、错误输入最少且有负对照的版本。平局按编辑顺序选择。它们重建下一代任务，不增加真实试次。[逐对来源](../experiments/phase-vi/sequence-index.ndjson)把两个历史编辑、完整答案集合摘要、仅输入的解集摘要和保守连接分开记录。uart 命令从原始索引恢复两种帧格式的所有版本与对照，重跑开放测试并检查历史工业活动回执。工业复核须使用已授权工具和匹配的库。[结构检查脚本](../research/phase_vi/elaborate.tcl)由可信启动器绑定顶层和工艺库。报告仅提供可公开的证据摘要，无法用开放工具复建商业映射数据。

研究结果、成本和反例见[生产实测](../experiments/phase-vi/README.md)。
