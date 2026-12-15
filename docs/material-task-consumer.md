# 从准入任务到实际求解：共用消费入口

一个任务通过功能对照，还不能直接成为模型可用的环境。采样器还需要确认：它读取的是哪份规格、修改的是哪份文件，公开反馈属于哪个候选，提交后是否真的停止求解，以及哪个独立评分器负责最终奖励。

当前 AHB→APB 与 APB 寄存器通过按工程域分派的原生工具入口消费，不为每个 Task ID 编写执行分支。来源匹配池有 **53 份实例**。其中 22 份单目标 AHB 在[端口分组误拒](../experiments/rollout-calibration-v2/bridge-local.md)后仅通过[新语义入口](../experiments/semantic-calibration-v1/ahb.md)恢复。另有 24 份共用原有分派、5 份走历史路由入口、2 份走组合桥入口。两份路由与队列组合桥[重新准入](../experiments/rollout-calibration-v2/reset-observation.md)后仅开放新版。[当前池快照](../experiments/semantic-calibration-v1/pool-v13.json)与[目录](task-catalog.md)分别提供身份和工程含义。

[首批真实模型试次](../experiments/rollout-calibration-v1/README.md)已核对共享构建单目标桥、双目标桥和寄存器的原生交互、提交状态与交换。

单目标 AHB 的原 profile v1 和[共享构建 profile v5](ahb-banked-production.md)保留为历史依据。新入口复用其功能对照，分开验证两种准入来源。多目标桥使用 profile v6。寄存器使用[语义接口 profile v4](semantic-consumer-readmission.md)，通过新 SDK 资格与分层收据连接未变的完整功能对照。它同时支持原逐项编译与共享构建的证据来源。原 profile v2／v3 以及旧寄存器评分的质量暂停保留，新资格不改写历史结果。下文早期机制表保留当时的运行结果，不能作为最新任务总数。

新增的 [21 份准入条目](banked-crossdomain-production.md)已逐份通过同一 `task_consumer_v4.prepare` 准备计划，来源和输入身份匹配，未调用模型；计划准备不是新的运行轨迹。

## 共享生命周期，保留专业判断

研究者先从任务池选择已准入的任务，再冻结输入、模型条件、提示与预算。求解期间只有 read、edit、test、submit 四个原生工具；当前配置最多 20 次动作、20 次模型请求、2 次公开测试。工具并不直接调用一个“万能验证器”：AHB 转换需要核对地址／数据相位和两周期错误响应，寄存器任务需要核对访问属性与字节更新，两者仍由各自独立后端判断。

例如，模型编辑 `bridge.sv` 后调用 test，结果绑定这份源码的 SHA-256。之后再次编辑，旧 PASS 仍属于旧文件。submit 冻结最终文件，确认求解停止之后才执行终局与保留评分；这两类评分的具体反馈不会返回求解模型。

新入口采用两项独立资格：**实例准入**证明具体契约的功能对照与依赖；**消费入口资格**证明该版本的 SDK、控制器和域适配器实际能完成上述生命周期。任务池同时检查两者，文件或依赖不匹配时拒绝。增加同域实例无需增加 Task ID 分支，但仍须取得该实例自己的工业证据。

实现关系可从[当前任务池](../environment/task_pool_v13.py)、[消费分派](../environment/task_consumer_v7.py)、[新准入域注册](../environment/material_domains_v6.py)和[原生运行控制器](../environment/native_tools/run_material_v6.py)逐层核查；旧 profile 保留原模块。评分器分别见 [AHB 独立评分](ahb-independent-grading.md)和[寄存器运行闭环](register-family-runtime.md)。

## 怎样把一个新拓扑接入任务池

以双目标和三目标桥为例。两者共享工具权限与反馈格式，但每个目标都有独立存储和响应。即使桥在一个目标上工作正常，也可能在另一个目标等待时提前结束传输。因此每份实例需要自己的[目标选择与复位对照](ahb-router-controls.md)、[公开、终局和保留评分](ahb-router-grading.md)。[实例门禁](../environment/ahb_router_admission_v1.py)重新核对原始归档，只在控制器与权限机制完全匹配时复用历史运行证明。分类检查以三目标契约为共同挑战。

[原生 SDK 验收](../experiments/rollout-calibration-v2/pool-v11.json)另外使用双目标桥。控制器实际接收六次工具请求，完成两次读取、一次编辑、一次公开测试和提交，拒绝了提交后的编辑。编辑使用直接传输写数据的合法参考，将时钟和复位从一组端口声明拆开。这项变化用于挑战曾经误拒绝等价端口写法的源码预检。公开、终局和保留各八个场景都通过，三份评分使用同一源码并分别编译。试次由脚本驱动 SDK，没有模型推理，不能用于估计求解能力。

任务池逐项检查[SDK 收据与原始证据](../environment/material_consumer_qualification_v6.py)。同一个 profile 的其他合格实例可复用这项证明。模型侧仍只有四个工具可见。隔离进程使用临时工作目录，运行身份和网络命名空间仍有共享，不能据此声称能抵御任意恶意代码。

<details>
<summary>复核多目标资格与准备一次新的受控验收</summary>

先按[独立评分说明](ahb-router-grading.md)建立双目标、三目标会话及分类记录。下例中的 `RUNTIME` 是同一执行配置下已有的原生权限与预算资格。控制器读取它绑定的本地文件，公开摘要无法代替它。各输出目录应为空或尚未创建。

```bash
for shape in two three; do
  python3 -m environment.ahb_router_admission_v1 \
    ".local/$shape-session" .local/three-session .local/classification \
    "$RUNTIME" "$CONFIG" ".local/$shape-admission.json"
done
python3 -m environment.ahb_router_sdk_v1 .local/two-admission.json "$CONFIG" .local/sdk
python3 -m environment.native_tools.run_material_v6 .local/sdk/plan.json mechanism .local/sdk/episode
python3 -m environment.material_consumer_qualification_v6 .local/sdk/plan.json .local/sdk/episode .local/sdk/qualification.json
```

SDK 准备命令冻结输入和动作，运行控制器会真正启动 SDK 并调用商业仿真。可在授权环境中按需使用交互认证选项。索引顶层为 `{"schema":"qualified-task-pool-index-v9","entries":[...]}`。新增条目分别填写实例收据路径、可信配置路径和 SDK 资格路径。历史查询 v12 沿用 v9 索引格式，先应用 v10 的[组合桥暂停](../verification_components/composed-reset-hold-v1.json)，再按[重新准入清单](../experiments/rollout-calibration-v2/reset-release.json)逐一比对新包，最后隔离受旧版端口预检影响的单目标 AHB。只从 tasks 选取新试次，不能直接运行冻结的旧入口来绕开 withheld。

</details>

## 早期双域机制验收与后续边界

机制验收通过真实 DSH SDK 注册工具，确定性地读取规格、读取 RTL、编辑为已审查合法结构、执行公开测试、提交，并尝试提交后编辑。参考内容只用于零推理的机制条件；模型条件拒绝注入这种预编排动作。它不是让模型看答案，也不能计作模型成功解题。

| 同一消费代码的实际执行 | AHB→APB | APB 寄存器 |
| --- | --- | --- |
| SDK 调用 / 实际动作 | 6 / 5 | 6 / 5 |
| 公开 / 终局 / 保留奖励 | 1 / 1 / 1 | 1 / 1 / 1 |
| 提交后编辑 | 拒绝 | 拒绝 |
| 实际编译 / 仿真 | 3 / 15 | 3 / 3 |
| 执行与评分总耗时 | 210.0 秒 | 107.6 秒 |
| 模型请求 | 0 | 0 |

两个域工作量不同，时间不能用于比较模型难度或计算编译加速比。评分收集重放也确认没有再启动编译或模型请求。既有权限与预算证据只在来源严格相同的作用域内复用；没有据此省略新域的实际执行。

首次预检另有一次基础设施失败，发生在模型及 EDA 启动之前，原始记录保留。修正预检证据落盘后重新冻结两域验收；该失败没有计为 RTL 错误，也没有被伪装为一次模型试次。零模型 SDK 调用不计入研究轨迹库存。

该次历史任务池查询得到 11 份唯一身份。重复 Task ID、缺少消费资格、缺失必要源码依赖均被拒绝；从池中选择新 AHB 实例能够生成冻结求解计划，无需增加任务专用运行代码。[公开验收摘要、成本与来源](../experiments/task-space-v2/material-consumer-v1/manifest.json)保留可核查身份；原始日志、私有输入和部署配置留在可信研究存储。

## 怎样使用

单目标 AHB 需要在原索引外显式提供端口检查修正后的[原生资格和功能反例档案](../experiments/semantic-calibration-v1/ahb.md)。使用 `environment.task_pool_v13.prepare` 冻结一个模型计划，交给 `environment.ahb_consumer_v3.run`。两类计划都已检查输入替换拒绝。[两次真实模型运行](../experiments/activity-v1/H/results.json)都未提交，公开测试和调用链已用 [v19 重放与导出](../scripts/generated_exchange_v8.py)核对。旧版 `task_consumer_v7` 直接读取旧索引，不能代替新准入检查。

前提是已经在合法 EDA 环境中完成相应实例与消费入口验收。公共摘要不能代替可信本地的原始资格文件。当前私有索引 v9 的每个新入口条目提供 `admission`、`config` 和 `consumer_qualification` 三个路径；旧入口条目仍可使用前两个字段。源码变化后需重新判断资格，不能手工更新哈希继承旧证据。

```bash
# 仅返回来源匹配、资格完整的条目；不启动 EDA 或模型。
python3 -m environment.task_pool_v13 PRIVATE_POOL_INDEX PRIVATE_PROFILES.json

# 以下两个命令只适用于当前池明确列为原共用分派的条目，例如多目标桥。
python3 -m environment.task_consumer_v7 prepare \
  .local/pool-v9.json TASK_ID .local/role-input-plan.json \
  .local/episode-plan.json trial-001

# 新工作区和模型会话；凭据通过已有私有环境提供。
python3 -m environment.task_consumer_v7 run \
  .local/episode-plan.json .local/episode-001
```

执行目录必须不存在；已经启动的目录不会被自动覆盖或重新调用模型。预检失败同样落盘为不可判定结果。中断后应先检查进程与已保存作业，再恢复取回同一个评分结果；本入口不自动重启不完整模型会话。

当前隔离有实际启动探针：独立工作目录、受限文件权限、无额外工具、宿主工程与可信评分文件不可见。固定 UID 与网络命名空间仍共享，不能声称已完成全面对抗式 OS 隔离。当前共用入口也不包含旧九动作实验环境，不改变其历史条件。

后续已完成预声明三条真实模型试次与 v13 交换；[实际结果及质量暂停](material-calibration-quality.md)单独说明。两域共享执行成功支持接口复用，不证明任意工程域无需专用判据，也不证明训练收益。
