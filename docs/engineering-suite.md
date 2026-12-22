# 从工程任务到可核对的评分

假设传感器输入在时钟边沿附近抖动。过滤器需要等到信号连续稳定几拍才上报变化。若中断发生时软件同时要求清除，中断会不会丢失？同一对象可交给设计者实现控制器，也可交给验证者检查输出。两种工作共享信号语义，交付物和判据不同。 [短控制逻辑和真实修复对](short-controls.md)提供独立的行为枚举、分词核验与分区消费入口。

[任务目录](../experiments/phase-v/catalog.jsonl)的每一行描述一种可执行**配置**。同一任务从空白模块、部分实现或带错实现开始，规格可以相同。请用 `task` 关联工程问题，用 `config` 精确匹配起点、反馈、资源和判据，用试次身份查询单次求解。共享参考逻辑、生成器和交付文件还会形成更大的来源组。

**同拍事件的评分边界**　[独立复核](../experiments/phase-v/README.md#复查公开通过和终评通过的两类风险)发现旧判据漏掉了帧重启和同拍读写错误。[串行帧复核](../experiments/phase-v/README.md#读出旧数据时能否开始新帧)还发现了接收控制信号误阻止读出的情况。用 `research.phase_v.catalog evaluate` 验收新交付。旧版轨迹保留原始奖励，选取示范前请使用修订台账。

## 先验证一份文件

在仓库根目录运行 Python 3.11 或更高版本。列举无需模型服务。本例需要 Icarus Verilog 工具前缀，指向包含 `bin/iverilog` 和 `bin/vvp` 的目录。为每次导出和评分指定新路径。

~~~sh
python3 -m research.phase_v.catalog list --view quick
python3 -m research.phase_v.catalog list --view comprehensive --family qualified_edge
python3 -m research.phase_v.catalog export --key v-5115592ac4c95a --out sensor --prefix "$PB_IV"
python3 -m research.phase_v.catalog evaluate --key v-5115592ac4c95a --src sensor/target.sv --out check-sensor --prefix "$PB_IV"
~~~

未经修改的初稿带有稳定时间判断错误。读 `sensor/spec.md`，修改 `target.sv` 后再用新目录评分。终局返回文件摘要、类别和严格奖励。0 表示确认失败，1 表示通过该版判据，空值不计为有效判定。评分端复核结果身份。工具故障或摘要错误应调查，不能代填失败。对不受信任的实现应使用隔离的执行环境。

## 按用途选择

| view | 内容与边界 |
|---|---|
| quick | 第二版标准面板中的 16 项，用于连通性和基础回归 |
| standard | 默认 122 项，其中 27 项继承旧版，95 项来自扩展集合。从[实测基线](../experiments/phase-v/README.md#五次独立启动的实测基线)查看全部启动和修订结果，按[冻结协议](../experiments/phase-v/README.md#跨阶段评测第二版)比较 |
| comprehensive | 1,091 个配置，229 个任务身份，31 个任务族。含历史面板和研究条件，未要求每行都有五次实测 |
| research | 1,064 个扩展配置，含有亲缘关系的起点和环境对照，部分也入选标准面板 |
| production | 加上 `--root` 和 `--sha256` 指定已核验的[联合台账](../experiments/phase-v/README.md#联合台账和单条轨迹)。仅列出面板外、至少三次完整开发交互、存在不与保留组或评测组相连的正例复审候选的配置 |

例如 620 个时钟逻辑配置只有 62 种任务族与行为模式组合，每种含两项不同工程角色，各有五个起点。文件名相同不代表模型承担的工作相同。目录不替代[历史清单和工业复验条件](../experiments/phase-iv6/consolidation.md)。生产筛选只给出复审线索，仍需检查输入、标签和行为重复。

## 接入 Agent

[标准面板接口](../research/phase_v/suite.py)的 `suite.roster(quick=True)` 返回快速面板，省略参数返回标准面板。对每个条目调用 `research.phase_v.reference.interact(item, out, send, prefix, channels=True)`，其中路径参数为 `pathlib.Path`。由操作者提供 `send(请求序号, 请求体, 超时秒数)`，返回兼容的模型响应字典，自行管理服务凭据和额度。只有请求体可发给求解者。工作目录、评分代码、轨迹和独立验证材料留在可信侧。各次独立求解使用新目录，避免写入旧回执。读取返回值或 `current.jsonl` 取得修订评分。底层 `suite.interact` 仅复现冻结旧判。

[实验记录和复算](../experiments/phase-v/README.md)说明如何按来源、活动和起点读取基线。比较模型时固定配置和重复数，分别核对提交、二值结果与成功。已有公开任务可能被见过，不能单凭通过率推断陌生工程上的表现。

### 诊断会话

[停止时机](../experiments/phase-v/probe-study/stopping/README.md)是一个短答案入口。使用 --stopping 或在 Python 接口选择 panel='stopping'，对同一份测试程序比较有无原始读数的影响。

[诊断入口](../research/phase_v/diagnostic.py)默认把九组共 374 个研究配置接入同一种回调。包括多周期修复、流控制、短控制器、测试生成与读回诊断。它与扩展目录有重叠，不改变 Standard 或 Quick。下面的命令从同初稿冲突面板取一份任务。运行环境与前面相同，使用新目录。最后一行故意给初稿评分。

查询[采样历史对照](../experiments/phase-v/sample-history/README.md)时使用 `--samples list`。其中设备和记分板交付 `target.sv`，测试程序交付 `stimulus.json`。`--common list` 只列公开反馈变体。按对应选项执行 start、score、first 和 audit，回调的 panel 取 samples 或 common。

查询[生产测试](../experiments/phase-v/production-test/study.md)的两个后续面板，用 `python3 -m research.phase_v.diagnostic --compact list` 查看缩短程序的 18 项，交付 `stimulus.json`。改为 `--support list` 可查 52 项带读数或分组的复测题，交付 `diagnosis.json`。在下列子命令前保留相应开关。Python 回调使用 `panel="compact"` 或 `panel="support"`，复核时分别传入 `compact=True` 或 `support=True`。

要分开测试生成指令和预测电路响应，可用 `--split list` 查询 18 个配置。`--scope list` 列出其中 12 个固定程序及其逐拍波形对照。对应的回调参数为 `panel="split"` 和 `panel="scope"`，交付文件均为 `stimulus.json`。参见[单条会话与台账复算](../experiments/phase-v/sample-history/study.md#隔离与复算)。

在同一个双路入队任务上比较三次与五次公开测试，可用 `python3 -m research.phase_v.diagnostic --queue-budget list` 查看[配对条件和实际交付](../experiments/phase-v/queue-budget/README.md)。调用 interact 时传入 `panel='queue-budget'`，复查轨迹时传入 `queue_budget=True`。

另有 32 个[自适应测试配置](../experiments/phase-v/adaptive/README.md)，可用 `python3 -m research.phase_v.diagnostic --adaptive list` 查询。在下面的 start、score、audit、first 等子命令前加 `--adaptive`，使用新面板的配置编号和交付文件 `policy.json`。Python 回调使用 `interact(..., panel="adaptive")`，复核使用 `audit(..., adaptive=True)` 和 `first_score(..., adaptive=True)`。默认面板与正式基准不变。

运行 `python3 -m research.phase_v.diagnostic --responses list` 可查看 [30 个响应与取消测试配置](../experiments/phase-v/response-probes/README.md)。追加 `--panel responses` 选合法设备规则，或 `--panel cancellation` 选来自历史错误的故障隔离。下列子命令前使用 `--responses`，交付文件为 `stimulus.json`。会话使用 `interact(..., panel="responses")`，复核使用 `audit(..., responses=True)` 和 `first_score(..., responses=True)`。这些控制与来源稿一起隔离。

```bash
python3 -m research.phase_v.diagnostic list --panel conflict > cases.jsonl
C=$(python3 -c 'import json; print(json.loads(open("cases.jsonl").readline())["config"])')
python3 -m research.phase_v.diagnostic start "$C" draft
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" score "$C" draft/target.sv
```

接入自己的模型时，操作者调用以下函数。将上面取得的配置摘要作为 config 传入。回调 send 与标准面板使用同一签名，响应要提供实际服务标识、唯一响应身份及用量。仅将请求体发送给隔离的求解器。面板清单、工作目录、答案、日志和独立评分均留在操作者一侧。使用标准面板的配置摘要时传入 panel="standard"，沿用修订边界检查和原会话格式。

```python
from pathlib import Path
from research.phase_v import diagnostic

def evaluate(config, send, prefix):
    out = Path("one-session")
    result = diagnostic.interact(config, out, send, Path(prefix))
    return result, diagnostic.first_score(config, out, Path(prefix),
                                          expected=result["evidence"])
```

诊断面板每个会话最多 16 个动作、16 次请求、3 次公开测试。调用前保存请求，异常时保留原目录，不自动重试。成功封存后，请单独保存返回的 evidence 摘要。用下列命令复验已结束的诊断会话。省略 --expected 时只能验证当前目录内部一致性。

```bash
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" audit "$C" one-session --expected "$PIN"
python3 -m research.phase_v.diagnostic --prefix "$PB_IV" first "$C" one-session --expected "$PIN"
```

first 在会话关闭后对首次编辑另行评分，记录此前是否已收到测试反馈。没有编辑时返回空值。终局和保留检查分列，只有终局决定原始奖励。[对照实验](../experiments/phase-v/session/README.md)解释为什么需要保留这些差别。

## 扩展目录和离线对照

`--extended` 在冻结的综合目录外纳入 34 个短控制条件。总计 [1,125 个运行配置](../experiments/phase-v/extended.jsonl)、254 个任务身份、35 个任务族。默认标准面板和快速面板不变。下面先导出一个编码器任务，原稿提交应得到 0。

~~~sh
python3 -m research.phase_v.catalog rebuild --extended --out inventory.jsonl
cmp inventory.jsonl experiments/phase-v/extended.jsonl
python3 -m research.phase_v.catalog export --extended --view comprehensive --key v-3d9c782279d0ff --prefix "$PB_IV" --out encoder-input
python3 -m research.phase_v.catalog evaluate --extended --view comprehensive --key v-3d9c782279d0ff --prefix "$PB_IV" --src encoder-input/target.sv --out encoder-result
python3 -m research.phase_v.release summary --axis family
~~~

[联合重建](../experiments/phase-v/channel-change/README.md#独立复算)完成后，可以查询符合初筛条件的生产配置。25 个结果仍待内容复审。按保守来源分组筛选后，时钟逻辑真实修复对暂时没有合格记录。先前的小批次结果不能沿用到新的分区。

~~~sh
P=$(shasum -a 256 experiments/phase-v/channel-change/current.jsonl | cut -d' ' -f1)
python3 -m research.phase_v.catalog list --extended --view production --root joint/revised --sha256 "$P"
python3 -m research.phase_v.replay offline --prefix "$PB_IV"
python3 -m research.phase_v.comparison offline/sessions compared.jsonl --model offline-replay --quick
cmp compared.jsonl experiments/phase-v/results/quick-replay.jsonl
~~~

最后三步在不调用模型的条件下，检查冻结回应能否重建原交互。要比较自己的 Agent，可用以下 Python 循环替代回放。回调应在每个新会话清空外部状态，不要让求解者跨题读取工作目录。

~~~python
from pathlib import Path
from research.phase_v import reference, suite

def evaluate_quick(send, prefix):
    for item, slot in suite.schedule(suite.roster(quick=True)):
        reference.interact(item, Path("sessions") / slot["trial"], send, Path(prefix), channels=True)
~~~

将比较命令中的目录改为 sessions，模型名改为实际服务标识，并加上 `--channels`。该选项要求全部会话使用[页接收和双声道的新边界检查](../experiments/phase-v/channel-change/README.md)。目录直接评分已启用新检查。复现上一版边界检查时分别改用 `boundaries=True` 和 `--boundaries`。复现更早的会话时同时省略这两个选项。附加 `--recheck fresh --prefix "$PB_IV"` 可在新目录重评提交。标准面板须同时去掉两处 Quick 选项。比较器要求完整位置清单，按配置、来源、任务族和活动等给出变化。

回调应保留响应中的唯一标识 `id` 和模型名 `model`。比较器重放记录，核对每一步请求和版本，拒绝在同一面板内复用响应标识或混用模型。不同求解交出同样的代码仍然有效。启用边界检查时，报告中的 `response_audit` 列出返回的模型名和响应数。`--model` 是操作者的实验标签，回执一致不能证明服务身份或权重相同。参阅[全量复验和只靠公开反馈选稿的结果](../experiments/phase-v/selection-review/README.md)。

[测试生成与读回诊断](../experiments/phase-v/production-test/README.md)提供固定测试程序、相同日志下的两种复测条件和批量评分。用 `python3 -m research.phase_v.production_entry retest list` 查询复测任务。

[公开测试选答对照](../experiments/phase-v/selection/README.md)把首选、试错后选择和仅测共有行为分开报告，并复核了 648 次历史求解的首次编辑与终稿。

[规格敏感性诊断](specification-pairs.md)另提供单拍逻辑和完整模块的配对测评。[已运行面板](../experiments/phase-v/paired/README.md)包括 192 次短控制和 36 次维护求解。随后[18 次复位规则求解](../experiments/phase-v/monitor/README.md)检验了修改是否同时保留原有功能。[构造区分两种行为的激励](../experiments/phase-v/contrast/README.md#独立复算)提供 54 次诊断交互及公开格式检查。[共用桥接器初稿](../experiments/phase-v/clocked/README.md#独立复算)提供六次交互及五个可导出的派生起点。[多周期配对增量](../experiments/phase-v/clock-wave/README.md)覆盖其余 61 对，每个问题求解三次。用 `python3 -m research.phase_v.clock_release summary` 查看该组及合并计数。这些诊断不影响标准面板分数。用 `python3 -m research.phase_v.snapshots channel-change summary --axis activity` 查询纳入边界复核的联合统计。[工业执行对账](../experiments/phase-v/channel-change/README.md#工业执行范围)另计编译、仿真和去重后的历史提交。
