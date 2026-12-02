# 从 AHB 请求生成 APB 转换候选

这个生成域研究一种新的协议关系：把 **AHB-Lite 的地址／数据阶段**转换成 **APB4 的 Setup／Access 阶段**。已有 X2P 的地址与写数据通过独立 AXI 通道握手；AHB 则把地址和下一拍的数据联系起来，还允许上一笔完成与下一笔接受发生在同一时钟边沿。新增主端角色因此带来了新的状态与身份要求，不能只替换接口名称。

当前实现能够从新契约生成规格、初始 RTL、两种合法参考、适用错误对照、独立激励预期与工业执行材料。**两份候选完成了固定功能对照，并在独立评分义务下另行完成 40 次控制运行和来源匹配实例准入；任务池消费入口及两条真实 Agent 失败试次已另行交付，当前可从共用入口采样。** 旧版固定错误地址的漏检已通过响应解耦和同源码复验得到修正；新的独立评分已实际执行公开、终局及保留输入；分层准入与复现见[独立评分说明](../../docs/ahb-independent-grading.md)。结果与限制见[阶段研究](../../docs/ahb-conversion-production.md)。

## 支持怎样的工程契约

[contract.py](contract.py)只接受单时钟、32 位、单 Master 的有限 AHB-Lite→APB4 关系。契约指定一个不回绕、按字对齐的地址窗口，以及“只支持字访问”或“支持字节、半字、字访问”。只处理对齐的 SINGLE 请求；不生成 Burst、多 Master、异步时钟或多执行器组合。

不同访问宽度不是单纯换一个参数。只支持字访问的任务需要拒绝合法 AHB 窄访问，且不能发起 APB；支持窄访问的任务需要按字节通道生成 PSTRB、保留未写字节，并处理 AHB 未使用数据位与 APB 数据有效性要求之间的关系。[生成的规格](generate.py)还定义错误响应、等待、复位取消和完成上界。

例如下面的窗口从 `0x100c` 开始，长度 4100 字节，跨过页边界。局部地址需要减去完整基址；不能只截取低位。

```json
{
  "task_id": "a2p_example_v1",
  "base": 4108,
  "size": 4100,
  "transfer_bytes": [1, 2, 4],
  "delivery": "rtl_implementation"
}
```

窗口范围为 16–65536 字节。有限域要求至少四个字位置，以支持不同地址的存储身份与边界检查。成功与错误响应在同一地址独立注入，不是桥应硬编码的地址属性。

## 怎样生成并执行功能对照

先把契约保存到私有工作目录。在已合法配置 VCS 与 AHB/APB VIP 的 Linux 主机上执行：

```bash
python3 -m task_families.ahb_to_apb_v1.generate \
  --contract .local/a2p-contract.json --out .local/a2p-candidate
python3 -c "from task_families.ahb_to_apb_v1.control_bank import materialize; materialize('.local/a2p-candidate', '.local/a2p-bank')"
python3 -m task_families.ahb_to_apb_v1.campaign \
  --package .local/a2p-bank --config .local/a2p-tools.json \
  --out .local/a2p-controls
python3 -m unittest tests.test_ahb_conversion_contract tests.test_ahb_conversion_results -v
```

当前材料 schema 为 `ahb-apb-candidate-v3`，控制银行为 v3，运行结果为 v5；旧版材料及结果按其历史提交复现，不由新代码自动继承。

三个输出目录均须尚不存在。私有工具 JSON 只包含 `eda_env_script`、`ahb`、`apb`；后两者分别指向具有 `include/sverilog` 与 `src/sverilog/vcs` 的外部 VIP 包。商业内容与个人路径不进入任务契约。

生成器按当前生产依赖绑定材料。控制集合必须完整，不能通过删掉清单条目跳过检查；只支持字访问时，丢失窄写使能与未处理窄写未知位两个变异不适用，因此排除。受控构建把整组已审查的正反对照编进同一个二进制，逐次选择并核对实际选择身份。每个实例重新编译；这不是跨机器缓存，也不是任意 Agent 候选的编译复用。

合法结构另执行外部写入已完成、AHB 尚未退休时的复位：复位后直接读回，检查已完成写入不被重放或丢失。此场景与 Setup／等待阶段取消分别记录，不将它们合并为一个“复位通过”。

结果逐次落盘并记录源码、输入、二进制、日志与耗时。`all_controls_expected=true` 仅说明这组对照符合预期，**不能替代完整任务准入**。`admitted=false` 保持明确；本控制入口不承担 Agent 终局评分。另用 [独立候选评分](../../docs/ahb-independent-grading.md)重新编译提交、分别执行三种用途的输入，并审计真实日志；不从控制银行继承候选奖励。
