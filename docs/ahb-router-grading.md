# 多目标桥如何独立评分

[多目标控制实验](ahb-router-controls.md)能说明固定错误实现会被识别。实际求解时，Agent 可以写出生成器从未产生的 RTL。评分器需要回答另一个问题。**本次运行确实编译了提交的那份源码吗？它通过了哪一组输入？**

这次分别在双目标和三目标契约上用确定性动作验收四动作 Session。Session 是负责读取、编辑、公开测试与提交的控制器。用已知合法实现替换初始模板，可以检查提交和验证流程。动作由验收程序发出，未向模型发送任何观察，也不计入模型试次。

## 一份提交，三种输入

[适配器](../environment/ahb_router_backend_v1.py)核对完整任务材料、角色、输入和源码，独立部署一份候选。每次只编译该文件和可信测试台，不链接控制集合。调用者只能得到有限的公开状态、类别、候选哈希与剩余测试次数。提交会冻结当前文件并关闭编辑，调用者必须先确认求解端已停止，控制器才接受终局评分。

[输入生成器](../task_families/ahb_router_v1/roles.py)保留逐目标定向检查，并给每个角色使用不同种子。公开测试追加 8 组写入及同址读回，终局与保留评估各追加 20 组。写入数据、内部地址、等待和注错会变化。每个目标各自维护存储，失败写入不改状态。三组覆盖相同的关键义务，公开测试通过仍需执行终局检查。保留评估单独记录。

## 哪些结果对应同一份源码

[实际记录](../experiments/task-space-v2/ahb-router-grading-v1/session.json)中的合法候选是寄存写数据的参考结构。第二次公开测试、终局与保留评估均绑定同一 SHA-256，分别重新编译。每次完整评分运行普通、流水和两个目标各三次复位，共八个场景。

| 运行 | 候选 | 已执行场景 | 结果 |
| --- | --- | ---: | --- |
| 第一次公开测试 | 初始模板 | 1 | 完成 AHB 响应时缺少应有的 APB 完成，提前终止 |
| 第二次公开测试 | 编辑后版本 | 8 | PASS |
| 终局评分 | 冻结提交 | 8 | Reward = 1 |
| 保留评估 | 同一提交 | 8 | 通过，独立记录 |

普通场景从公开的 92 笔请求变为终局的 116 笔。终局两个目标各完成 56 笔 APB 访问，剩下 4 笔无需外部访问。全程 319.80 秒，含 4 次编译共 139.39 秒、25 次仿真共 130.65 秒，其余包括控制、传输和归档。与固定控制集合不同，独立评分里的编译仍是重要成本。没有跨角色复用二进制或评分。

[七份故意改动的会话副本](../experiments/task-space-v2/ahb-router-grading-v1/challenges.json)全部被拒绝，涉及错误的公开候选身份、添加私有反馈、关闭后追加动作、预算记录不全、跨角色替换、删除复位结果和修改奖励。这些证据支持本次记录的一致性，不构成防篡改证明。

## 加入第三个目标后，怎样识别出错的环节

[三目标会话](../experiments/task-space-v2/ahb-router-qualification-v1/three-session.json)沿用同一套评分路径。多出的目标增加了三次复位检查。初始模板在普通场景被拒绝，合法版本的公开、终局、保留三组各通过 11 个场景。终局普通场景有 117 笔请求，三个 APB 目标各完成 34、36、36 笔，另 11 笔未产生 APB 访问。整轮 434.34 秒，含四次编译 139.59 秒、34 次仿真 248.56 秒。[另七份改动副本](../experiments/task-space-v2/ahb-router-qualification-v1/three-challenges.json)均未通过审计。

一次测试失败可能发生在提交、构建或实际执行阶段。[分类验收](../environment/ahb_router_classification_v1.py)固定同一份公开输入，用单独的候选编译路径区分这些原因。独立检查会重读原始日志，要求功能负例编译成功、仿真正常退出并出现对应的具体违例。

[六项真实结果](../experiments/task-space-v2/ahb-router-qualification-v1/classification.json)中，空文件与缺失环境入口分别产生无效提交和环境错误，两者都没有启动仿真，奖励为空。语法错误归入编译错误，奖励为 0。另三个控制均成功编译，随后才被功能或时序检查拒绝。

| 缺陷 | 首个失败场景 | 实际观察 |
| --- | --- | --- |
| 返回另一个目标的读数据 | 普通访问 | AHB 读数据与该目标存储不符 |
| 取错响应来源 | 普通访问 | APB Access 未保持连续或稳定 |
| 复位后重发已提交的写入 | 第五个场景 | APB 已完成而 AHB 尚未退休时复位，接口状态未取消 |

第三个错误通过了普通、流水、Setup 复位和等待中复位。仅记录“跑过复位测试”会漏掉这个阶段。这里的判断依据是复位后出现了不允许的接口活动，未据此推断所有实现内部的状态编码。

## 证据能排除哪些解释

[两份归档的离线复核](../experiments/task-space-v2/ahb-router-grading-v1/comparison.json)把 57 个已有场景的日志交给新分类器。逐场景奖励、类别和通过场景的活动账目一致。这检验了分类器与已有记录的兼容性。三目标另有独立运行证据。

[会话审计](../environment/ahb_router_session_audit_v1.py)重建读写、测试与提交记录，逐份重放评分归档。独立检查还覆盖第三次公开测试拒绝、总动作上限、禁止读取可信侧文件、提交后拒绝编辑以及无效源码在部署前被拒绝。会话中 `observation_delivered=false` 如实保留。此路径没有启动原生 DSH 求解进程，无法凭此证明真实进程停止或跨试次隔离。

[源码预检](../task_families/ahb_router_v1/policy.py)支持模板的有序 ANSI 接口、等价分组以及同文件内有限子模块。顶层 bridge 必须排在首位，最多八个模块，PRDATA 保留目标和数据两维。拒绝系统调用、宏、层级访问及超出限定语法的提交。源码筛选不能代替操作系统隔离。该路径的[原生运行资格](material-task-consumer.md)另行验收。

## 怎样复核

先按[控制实验说明](ahb-router-controls.md)分别完成双目标和三目标作业。以下命令使用同一可信配置。首条会启动新工业验收，应传入全新目录。后面三条离线读取原记录，不调用商业工具。

```bash
python3 -m environment.ahb_router_acceptance_v1 .local/example-run "$CONFIG" .local/session
python3 -m environment.ahb_router_session_audit_v1 .local/session "$CONFIG"
python3 -m scripts.challenge_routed_session .local/session "$CONFIG"
python3 -m scripts.compare_routed_verdicts .local/example-run "$CONFIG"
```

中断时保留原目录，根据 `calls.json` 和已有部署句柄核对执行状态。[Backend.collect](../environment/ahb_router_backend_v1.py)可以收集同一评分作业。整段会话尚不支持自动续跑。

三目标会话完成后，可以独立运行分类验收。末尾不加 `--execute` 时只复核已有记录。运行前应预留四次编译和最多 44 次仿真的资源，实际在首个失败处停止，本轮共执行七次仿真。

```bash
python3 -m environment.ahb_router_classification_v1 .local/three-session "$CONFIG" .local/classification --execute
```
