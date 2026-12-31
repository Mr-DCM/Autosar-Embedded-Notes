# 01-S-R与C-S端口

> 一句话定位：SWC 对外只有两种嘴——S/R 端口"放数据等人取"，C/S 端口"喊一嗓子要回答"；写 SWC 前必须先分清这对孪生兄弟。
> 等级：L2（L3 带内可提前读——建模 SWC 前就该看） ｜ 前置：[分层架构](../../1-L1基础/架构总览/01-分层架构.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 刚写 AUTOSAR 应用层（SWC）的工程师最容易犯的错，就是像写裸机 C 一样直接写 `extern uint16 g_VehSpd;` 或跨文件调函数——一旦换核、换调度或跨 ECU，代码全得重写。
> AUTOSAR 强制规定**所有 SWC 之间零直连，全靠 Port（端口）过 RTE（运行时环境）**。选口只需记住一句话：**你需要的是“一份最新的状态数据”（车速、挡位），选 S/R（Sender/Receiver）；你需要的是“喊服务方干一件事并拿回结果”（写 EEPROM、读诊断），选 C/S（Client/Server）**。

---

## 一、先建架构直觉：为什么禁止 SWC 直连，而要拆分“端口—接口—数据元素”三层？

在传统裸机软件里，模块 A 想拿模块 B 算出来的车速，往往直接引用全局变量 `g_VehSpd` 或调 `GetVehSpd()`。这样做把两个组件死死焊在一起：如果明天项目要求把模块 A 挪到 Core1、模块 B 留在 Core0，甚至移到另一颗芯片上走 CAN 发送，A 和 B 的源码都得大动手术。

AUTOSAR 把 SWC 之间的交互抽象成了**“墙上的插座 + 工程图纸 + 插座里的电”**三层契约：

![端口 - 接口 - 数据元素三层关系（以 S/R 为例）](../../_assets/svg/RTE-01-S-R与C-S端口-01.svg)

1. **Port（端口实例，墙上的插座）**：归属于具体的某个 SWC（`P-PORT-PROTOTYPE` 提供方 / `R-PORT-PROTOTYPE` 需求方 / `PR-PORT-PROTOTYPE` 复合双向方），决定**数据或调用的方向**以及该端口专属的 **`ComSpec`（初值 `InitValue`、队列深度等）**。
2. **PortInterface（接口定义，工程图纸）**：独立存在于接口包中（`SENDER-RECEIVER-INTERFACE` 或 `CLIENT-SERVER-INTERFACE`），**只定义“长什么样”，不写方向也不写死 `InitValue`**——同一份接口图纸可以被 10 个不同的 SWC 端口共享复用。
3. **DataElement / Operation（传输内容，流过的电或服务动作）**：S/R 接口里面挂着 `VARIABLE-DATA-PROTOTYPE`（数据元素 + 类型）；C/S 接口里面挂着 `CLIENT-SERVER-OPERATION`（操作名 + 入出参数表 + 返回值 `Std_ReturnType`）。

### P 端口与 R 端口的方向迷阵（别搞反！）

- **S/R 看“数据流向”**：**`P-Port`（Provided）= 写方（Sender）**，往外放数据；**`R-Port`（Required）= 读方（Receiver）**，向内取数据。
- **C/S 看“谁服务谁”**：**`P-Port`（Provided）= 服务端（Server）**，挂着真正干活的 ServerRunnable；**`R-Port`（Required）= 客户端（Client）**，调 `Rte_Call` 发起请求。
- **双向需求用复合端口**：当同一组件既读又写同一 S/R 信号（如网关转发或本地状态回写）时，可建模为 **`PR-PORT-PROTOTYPE`（`ProvidedRequiredPortPrototype`）**。

---

## 二、撕开契约黑盒：S/R vs C/S 语义全景与 R4.x ARXML 黄金结构

### 1. S/R vs C/S：一张表完成建模选型

| 选型维度 | S/R（Sender / Receiver） | C/S（Client / Server） |
|---|---|---|
| **交互本质** | **数据流**：写方放数据即返回，读方按需来取 | **调用流**：客户端发起委托，服务端执行并返回结果 |
| **流向与关系** | 单向（P → R），支持 `1:1`、`1:N` 广播、`N:1` 汇总 | 请求-响应（C → S → C），支持 `N:1` 多客户端调同一服务端 |
| **耦合与同步性** | 异步高度解耦：双方不需要同时在跑 | 调用感强：支持同步等待（WaitPoint 让出）或异步 `Call + Result` |
| **核心配置语义** | `Non-Queued`（last-is-best）或 `Queued`（FIFO）；端口配 `InitValue` | `Operation`（`IN` / `OUT` / `INOUT`）+ `Std_ReturnType` + 可重入性 |
| **典型 RTE API** | `Rte_Read_*` / `Rte_Write_*` / `Rte_IRead_*` / `Rte_Send_*` | `Rte_Call_*`（同步/异步触发）+ `Rte_Result_*`（异步取结果） |
| **典型车载场景** | 周期状态量：车速、水温、踏板开度、档位开关 | 即时动作服务：读写 NvM 块、Dcm 诊断回调、IoHwAb 读 ADC、例程控制 |
| **选型一句口诀** | **“状态/数值，谁来取都行” → S/R** | **“做一件事并要执行结果” → C/S** |

### 2. S/R 内部四类读写语义速查表

在给 S/R 建模与写代码时，除了区分非队列与队列，还要搞懂 Explicit 与 Implicit 访问的本质差别：

| S/R 语义模式 | 对应 RTE API | 缓冲与覆盖行为 | 上电/无新值行为 | 工程推荐度与适用场合 |
|---|---|---|---|---|
| **Explicit Non-Queued（显式非队列）** | `Rte_Write_*` / `Rte_Read_*` | `last-is-best`（新值覆盖旧值），调用瞬间直接穿透读/写最新通道值 | 首个写方动笔前返回 **`ComSpec` `<INIT-VALUE>`** | **首选主力**：适合大多数信号，也可获取状态码与 E2E Transformer 错误出参 |
| **Implicit Non-Queued（隐式非队列）** | `Rte_IWrite_*` / `Rte_IRead_*` | RTE 在 Runnable 入口做数据快照读、出口统一写回——保证本次运行期间读值**纹丝不动** | 同上（受 `InitValue` 兜底） | 适合复杂控制算法 Runnable，防止运行中途信号被高优任务改写导致前后不一致 |
| **Queued（队列 FIFO 模式）** | `Rte_Send_*` / `Rte_Receive_*` | 每个值按 FIFO 排队，读一次消费一条，不覆盖；队满丢弃并报 `RTE_E_LIMIT` | 队空时返回 `RTE_E_NO_DATA` | **慎用**：工具链支持度与跨核代价较高，事件流优先用 **“计数器 + 状态位”** 走 Non-Queued |

### 3. C/S 语义关键点：同步等待 vs 异步结果与可重入

- **Operation 契约**：C/S 接口里不放数据元素，而是放 `Operation`。每个 `Operation` 可带若干 `IN` / `OUT` / `INOUT` 参数，并返回一个 `Std_ReturnType`（`E_OK` / `E_NOT_OK` / `1～63` 自定义应用错误码 / `RTE_E_TIMEOUT` 等底层错误）。
- **同步 vs 异步调用**：
  - **同步 `Rte_Call`**：同核且无阻塞时，RTE 可直接优化成函数直调进入 ServerRunnable；若 ServerRunnable 挂在其他 Task（或跨核），Client 所在 Extended Task 会在等待点（`WaitEvent`）让出 CPU 等待结果返回——**若服务端 Task 优先级极低，会直接把客户端卡死！**
  - **异步 `Rte_Call` + `Rte_Result`**：发起请求立即返回，稍后通过事件或周期轮询 `Rte_Result` 取结果，适合耗时较长（如写 Flash / 跨核请求）的解耦调用。
- **可重入约定（Reentrancy）**：一个 ServerRunnable 可能被多个客户端同时并发调用，建模时必须在 `RunnableEntity` 上明确声明 `canBeInvokedConcurrently`（并在工具层配置 `ExclusiveArea` 互斥保护共享状态）。

### 4. R4.x ARXML 黄金写法：`IMPLEMENTATION-DATA-TYPE` 与 `ComSpec` `<INIT-VALUE>`

> [!IMPORTANT]
> **R4.x 建模与手读 ARXML 必须认准的两个位置铁律**：
> 1. **类型引用升级**：在 AUTOSAR R4.x+ 中，`SENDER-RECEIVER-INTERFACE` 内的 `VARIABLE-DATA-PROTOTYPE` 直接引用 **`IMPLEMENTATION-DATA-TYPE`**（或经 `DataTypeMappingSet` 映射的 `APPLICATION-DATA-TYPE`）；
> 2. **初值下放至端口 `ComSpec`**：`<INIT-VALUE>` **绝对不能写在 `SENDER-RECEIVER-INTERFACE` 里**，而是写在具体 `P-PORT-PROTOTYPE` 的 `PROVIDED-COM-SPECS`（`NONQUEUED-SENDER-COM-SPEC`）和 `R-PORT-PROTOTYPE` 的 `REQUIRED-COM-SPECS`（`NONQUEUED-RECEIVER-COM-SPEC`）里——正因如此，同一接口图纸复用于左右轮速两个端口时，才能为左轮、右轮各自配出不同的安全兜底初值！

```xml
<!-- ① 接口：只定义 S/R 形状（R4.x+ 使用 IMPLEMENTATION-DATA-TYPE，接口内不写 INIT-VALUE） -->
<SENDER-RECEIVER-INTERFACE>
  <SHORT-NAME>IRawVehSpdIf</SHORT-NAME>
  <DATA-ELEMENTS>
    <VARIABLE-DATA-PROTOTYPE>
      <SHORT-NAME>VehSpd</SHORT-NAME>
      <TYPE-TREF DEST="IMPLEMENTATION-DATA-TYPE">/DataType/VehSpd_T</TYPE-TREF>
    </VARIABLE-DATA-PROTOTYPE>
  </DATA-ELEMENTS>
</SENDER-RECEIVER-INTERFACE>

<!-- ② 端口：方向与 ComSpec（含各自独立的 InitValue）在此处正式落地 -->
<P-PORT-PROTOTYPE>
  <SHORT-NAME>ppVehSpd</SHORT-NAME>
  <PROVIDED-COM-SPECS>
    <NONQUEUED-SENDER-COM-SPEC>
      <DATA-ELEMENT-REF DEST="VARIABLE-DATA-PROTOTYPE">/Interface/IRawVehSpdIf/VehSpd</DATA-ELEMENT-REF>
      <INIT-VALUE>
        <NUMERICAL-VALUE-SPECIFICATION><VALUE>0</VALUE></NUMERICAL-VALUE-SPECIFICATION>
      </INIT-VALUE>
    </NONQUEUED-SENDER-COM-SPEC>
  </PROVIDED-COM-SPECS>
  <PROVIDED-INTERFACE-TREF DEST="SENDER-RECEIVER-INTERFACE">/Interface/IRawVehSpdIf</PROVIDED-INTERFACE-TREF>
</P-PORT-PROTOTYPE>

<R-PORT-PROTOTYPE>
  <SHORT-NAME>rpVehSpd</SHORT-NAME>
  <REQUIRED-COM-SPECS>
    <NONQUEUED-RECEIVER-COM-SPEC>
      <DATA-ELEMENT-REF DEST="VARIABLE-DATA-PROTOTYPE">/Interface/IRawVehSpdIf/VehSpd</DATA-ELEMENT-REF>
      <INIT-VALUE>
        <NUMERICAL-VALUE-SPECIFICATION><VALUE>0</VALUE></NUMERICAL-VALUE-SPECIFICATION>
      </INIT-VALUE>  <!-- 缺配它 = 上电首帧收到前读出未定义/异常初值的高危隐患 -->
    </NONQUEUED-RECEIVER-COM-SPEC>
  </REQUIRED-COM-SPECS>
  <REQUIRED-INTERFACE-TREF DEST="SENDER-RECEIVER-INTERFACE">/Interface/IRawVehSpdIf</REQUIRED-INTERFACE-TREF>
</R-PORT-PROTOTYPE>
```

---

## 三、全链路透视与工程关联：位置透明性红利与 Transformer 拓展

### 1. SWC 组网闭环：写方与读方如何做到“互不知晓”？

![传感器 SWC → RTE → 控制 SWC：一个 S/R 通道的完整链路](../../_assets/svg/RTE-01-S-R与C-S端口-02.svg)

顺着上图看可移植性红利是怎么来的：`Swc_Sensor` 只管朝 `ppVehSpd` 调 `Rte_Write`；`Swc_Ctrl` 只管从 `rpVehSpd` 调 `Rte_Read`。至于两个组件是被部署到**同一个核（展开为共享 RAM 变量读写）**、被拆到**两个核（展开为 `IocWrite`/`IocRead` 核间通道）**、还是跨 ECU 经 **Com/CAN 总线转发**，完全由 RTE 生成器在编译期决定——**SWC 业务 C 代码一行不改**。

同样地，CDD（复杂设备驱动）与 BSW 服务模块（如 `NvM` 块读写、`Dem` 故障上报）也被包装成标准端口，使得 SWC 可以像调普通软件服务一样通过 C/S 端口访问底层硬件与系统服务。

### 2. 工程拓展：E2E / ComXf Transformer 对端口 API 的影响

在涉及功能安全信号（如带 E2E 保护的底盘信号）时，建模工具（DaVinci Developer / ISOLAR-Artist）不仅要配置 S/R 端口与 `ComSpec`，还要在端口属性里开启 Transformer 错误处理开关：

![勾选Transformer错误处理API Options](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-8.png)

> 图：DaVinci Developer 端口 Port API Options 页勾选 Transformation Error Handling，决定生成接口是否携带 `Std_TransformerError` 出参（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

一旦勾选该选项，生成的 Explicit `Rte_Read` 函数签名就会从单出参变成**数据 + `Std_TransformerError *` 双出参**，让 SWC 能够感知底层 E2E 校验失败（`STD_TRANSFORMER_SAFETY` 等）并立刻切入降级替代值。

> [!WARNING]
> **切勿拿两个 S/R 端口去“山寨”一个 C/S 握手！**
> 工程评审中最常打回的反模式就是：建一个 `CmdReq` S/R 端口 + 一个 `CmdAck` S/R 端口，然后自己写 `while` 或状态机等应答。这种做法不仅丢掉了 RTE 的函数级契约与时序原子性，在跨核/多周期调度下还极易出现“旧 Ack 误触发新 Cmd”的竞态死锁——只要语义是“命令+结果”，一律建 C/S 端口！

---

## 四、四步渐进式实战代码（从违背 RTE 契约到 AUTOSAR 标准 SWC 编码）

```c
#include "Rte_SwcCtrl.h"

/* ============================================================================
 * 第 1 步（反面教材）：绕开 RTE 直连全局 + 用 S/R 冒充 C/S 握手
 * ============================================================================ */
extern uint16 g_RawVehSpd;               /* 坑 1：直接引用对端全局变量，跨核部署直接撕裂/链接失败 */
extern void SwcDiag_ForceWriteEeprom(uint8 id); /* 坑 2：直接跨 SWC 调函数，彻底破坏部署位置透明性 */

void Bad_Ctrl_10ms(void)
{
    uint16 spd = g_RawVehSpd;
    if (spd > 100u) {
        SwcDiag_ForceWriteEeprom(1u);    /* 绕开 RTE 并发与核隔离保护，导致重入踩坏数据 */
    }
}

/* ============================================================================
 * 第 2 步（规范 S/R 读写）：Explicit Rte_Read 返回值检查 + InitValue 兜底意识
 * ============================================================================ */
void Step2_Ctrl_ReadVehSpd(void)
{
    uint16 vehSpd = 0u;
    Std_ReturnType status;

    /* Explicit 读取：即使写方尚未上电发送，RTE 也会返回 ComSpec 中配置的 <INIT-VALUE> */
    status = Rte_Read_rpVehSpd_VehSpd(&vehSpd);
    if (RTE_E_OK == status) {
        /* 正常通信路径：使用最新有效的车速信号 */
        App_UpdateVehicleSpeed(vehSpd);
    } else if (RTE_E_NEVER_RECEIVED == status) {
        /* 通信尚未建立（含 InitValue 阶段）：可显式采用初始化安全策略 */
        App_HoldInitMode(vehSpd);
    } else {
        /* 异常错误态（如数据超时或转换失效）：切入失效保护 */
        App_EnterSpeedFallback();
    }
}

/* ============================================================================
 * 第 3 步（规范 C/S 调用与服务端实现）：明确返回值与可重入契约
 * ============================================================================ */
/* 客户端：通过 R-Port 发起 C/S 委托 */
void Step3_Client_ReadDid(void)
{
    uint8 didBuf[4] = {0u};
    Std_ReturnType callSt;

    /* 同步委托：若跨 Task/跨核将涉及等待点，需确保服务端 Task 优先级不低于调用方预期 */
    callSt = Rte_Call_rpNvMService_ReadCalibrationBlock(0x01u, didBuf);
    if (E_OK != callSt) {
        App_HandleServiceError(callSt);
    }
}

/* 服务端（另一个 SWC）：挂载在 P-Port 上的 ServerRunnable */
FUNC(Std_ReturnType, SwcNvMProxy_CODE) SwcNvMProxy_ReadCalibrationBlock(
    uint8 blockIdx,
    P2VAR(uint8, AUTOMATIC, RTE_SWCNVMPROXY_APPL_VAR) dataOut)
{
    if ((NULL_PTR == dataOut) || (blockIdx >= MAX_CAL_BLOCKS)) {
        return 1u;                       /* 返回 AUTOSAR 应用错误码（范围 1～63） */
    }
    Rte_Enter_EA_CalCache();             /* 若配了多客户端并发（canBeInvokedConcurrently），加排他区保护 */
    App_CopyCalBlock(blockIdx, dataOut);
    Rte_Exit_EA_CalCache();
    return E_OK;
}

/* ============================================================================
 * 第 4 步（AUTOSAR 生产级 E2E 闭环）：Port API Options 启用双出参安全校验
 * ============================================================================ */
void Step4_Safe_ReadE2eSignal(void)
{
    uint16 safeTorqueReq = 0u;
    Std_TransformerError tfErr = {0u, STD_TRANSFORMER_NO_ERROR};
    Std_ReturnType st;

    /* Rte_Read 内部依次完成：Com_ReceiveSignalGroupArray -> E2EXf_Inv -> ComXf_Inv */
    st = Rte_Read_rpChassisTorque_TorqueReq(&safeTorqueReq, &tfErr);
    if ((RTE_E_OK == st) && (0u == tfErr.errorCode)) {
        App_ApplyTorqueTarget(safeTorqueReq);
    } else {
        /* E2E 校验失败（CRC/Counter 错或超时）：严格拒收，切安全零扭矩 */
        App_ApplyTorqueTarget(0u);
    }
}
```

> [!CAUTION]
> **两条工程高危红线**：
> 1. **禁止未配 `ComSpec` `<INIT-VALUE>` 上线**：只要有一个接收端在发送方或总线未就绪时调用 `Rte_Read`，缺配 `InitValue` 就会让控制算法在开机第一拍吃到未定义数据或默认零值误触发（例如误判车速为 `0 km/h` 解锁驻车机构！）；
> 2. **警惕同步 C/S 的优先级反转与跨核卡顿**：同步 `Rte_Call` 如果映射到一个低优先级或繁忙核上的 Task，调用方 Extended Task 会在 WaitPoint 上被挂起等待；时间敏感的高优控制任务（如 `1 ms` 电机控制环）**绝对禁止**同步 `Rte_Call` 低优或跨核耗时服务！

---

## 五、建模工具落地检查单（DaVinci / ISOLAR 标准三步曲）

在 DaVinci Developer / ISOLAR-Artist 中新建并集成端口时，严格遵循以下顺序与工程纪律：

1. **先建数据类型与接口（`IMPLEMENTATION-DATA-TYPE` → `PortInterface`）**：确认数据精度/范围或操作参数表，接口命名带版本与方向无关后缀；
2. **再给 SWC 开 `P-Port` / `R-Port` 并补齐 `ComSpec`**：每个 S/R 端口必须明确配置 `<INIT-VALUE>`；C/S 服务端必须确认 `canBeInvokedConcurrently` 可重入属性；
3. **最后连 `AssemblySwConnector` / `DelegationSwConnector`**：一旦某个共享接口被多个端口引用，修改接口定义属于**跨组件接口变更**（必须通知全部引用方评估兼容性，废弃旧字段推荐新增版本化接口）；生成 RTE 后对照本目录 [04-生成代码解读](04-生成代码解读.md) 走查生成的 `Rte_<Cmp>.h` 与 `Rte.c`。

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 拿 S/R 干 C/S 的活** | 用 `CmdSend` + `CmdAck` 两个 S/R 端口自己写握手状态机，跨核或丢拍时出现旧应答误匹配 | 凡涉及“请求+执行反馈”的动作调用，一律使用 C/S 端口 |
| **2. 忘记在 `ComSpec` 配 `InitValue`** | 上电第一周期总线报文尚未到来，控制端读到 `0` 或未定义值引发误动作 | 在配置检查工具中把 `Missing InitValue` 设为 Error 级强拦截 |
| **3. 滥用 Queued S/R 模式** | 不同工具链对 Queued 支持参差不齐，读方慢一拍或漏读导致队列溢满丢帧 | 普通状态信号用 `last-is-best`；事件型信号优先用“计数器 + 状态位”走 Non-Queued |
| **4. 盲信同步 C/S 无延迟** | 高优控制 Runnable 同步 `Rte_Call` 挂在低优 Task 或异核上的 ServerRunnable，被 WaitPoint 拖垮实时周期 | 高频任务禁止同步调低优/跨核 C/S；改异步 `Rte_Call + Rte_Result` 或同 Task 优化直调 |
| **5. P/R 方向建反** | 把“我要读数据”建成 `P-PORT-PROTOTYPE`，连线时报错“提供对提供”冲突 | 牢记 S/R 看数据流（写 P 读 R），C/S 看服务关系（客户端 R 服务端 P） |
| **6. 忽视跨核 S/R 的 IOC 隐形代价** | 建模时随意分核，把 `1 ms` 高频信号连跨了核，RTE 自动生成海量 IOC 通道烧掉互斥带宽 | 高频生产者与消费者尽量同核部署；跨核端口清单需在 [03-IOC](03-IOC.md) 视角专项评审 |

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：S/R 与 C/S 端口的本质区别是什么？各举两个车载工程应用场景。**

<details>
<summary>点击展开参考答案与解析</summary>

- **S/R（Sender/Receiver）**：本质是**异步数据流通信**。发送方调用 `Rte_Write` 后立即返回，接收方按 `last-is-best` 或队列语义读取最新/排队数据，收发双方不存在调用与执行委托关系。**车载场景**：周期性车速信号广播、开关/挡位状态上报。
- **C/S（Client/Server）**：本质是**请求-响应调用流语义**。客户端调用 `Rte_Call`（可配置为同步等待结果返回，或异步 `Rte_Call` + `Rte_Result`），由服务端对应的 ServerRunnable 执行运算后带回返回值与出参。**车载场景**：UDS 诊断读写 DID/例程控制回调、调用 NvM/IoHwAb 底层读写服务。

</details>

**Q2：在 AUTOSAR R4.x ARXML 中，`VARIABLE-DATA-PROTOTYPE` 引用什么数据类型？为什么 `<INIT-VALUE>` 配在端口的 `ComSpec` 里，而不是写在 `PortInterface` 内部？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **数据类型引用**：在 R4.x+ 规范中，`SENDER-RECEIVER-INTERFACE` 内的 `VARIABLE-DATA-PROTOTYPE` 通过 `TYPE-TREF` 引用 **`IMPLEMENTATION-DATA-TYPE`**（或者通过 `DataTypeMappingSet` 关联到具体的实现数据类型），而不在接口定义里写死初值。
2. **初值放在 `ComSpec` 的原因**：`PortInterface` 是可被多个 SWC 复用的“抽象图纸”（只定义信号形状与类型），而 `<INIT-VALUE>` 是具体通信端点上电/未收到新值前的安全兜底值。放在 `P-PORT-PROTOTYPE` / `R-PORT-PROTOTYPE` 各自的 `PROVIDED-COM-SPECS` / `REQUIRED-COM-SPECS` 中，使得共享同一个接口图纸的不同端口可以灵活配置各自独立的默认安全初值。

</details>

**Q3：S/R 的 `last-is-best` 与队列（Queued）模式的语义差异是什么？`InitValue` 到底在什么时候生效？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **语义差异**：`last-is-best`（`Non-Queued`）永远只保留最新写入的 1 份数据，写两次读一次时中间旧值被覆盖，适合周期状态量；`Queued` 按 FIFO 队列逐条缓存不覆盖，读一次消费一条，适合不可丢失的离散事件，但队列满时会报 `RTE_E_LIMIT` 溢出。
2. **`InitValue` 生效时机**：它**只在 RTE 启动后、通信通道尚未收到任何有效写入数据之前**作为兜底初值返回给读方（返回状态通常可区分未接收）。一旦第一个有效写操作或总线信号到达，缓冲区就会被新值覆盖——因此 `InitValue` **不是**“通信超时后的复位默认值”，通信丢失后的安全替代值应由应用层检测状态码或 E2E 状态自行接管。

</details>

**Q4：为什么 AUTOSAR 规定 SWC 之间绝对不允许直接函数调用或共享全局变量？**

<details>
<summary>点击展开参考答案与解析</summary>

直接调用或共享全局变量会造成**编译期地址耦合与硬件部署耦合**——只要组件从单核迁移到多核、调整调度任务、甚至拆分到不同 ECU 上，应用源码都必须大幅修改，彻底丧失复用性。通过强制经过 RTE 端口契约，组件只面对标准 `Rte_*` API，至于底层展开为同核内存直访、跨核 `IOC` 通道还是跨 ECU 的 `Com` 信号，全部由 RTE 生成器根据部署配置消化，做到**部署变更对 SWC 源码零侵入**。

</details>

**Q5：一个同步 C/S 调用从客户端到服务端的完整链路经过哪些角色？如果客户端和服务端被映射到不同核会怎样？**

<details>
<summary>点击展开参考答案与解析</summary>

客户端 Runnable 调用 `Rte_Call_*` → 进入 RTE 生成的端口代理代码：
- **同核优化直调场景**：若允许直接调度，RTE 可直接同步转调服务端 ServerRunnable 并原路返回结果；
- **跨 Task / 跨核场景**：客户端通过底层 `IOC` 排队通道投递请求参数并借助核间中断唤醒服务端所在核的 Task；客户端所属 Extended Task 在等待点（`WaitEvent`）阻塞让出 CPU，待服务端执行完毕后再经 `IOC` 与核间唤醒把出参与 `Std_ReturnType` 回传并恢复客户端运行。**核心工程代价**是跨核通信与自旋锁延迟，如果服务端 Task 优先级过低，会直接拖住客户端任务超时！

</details>

---

## 八、延伸

- [分层架构](../../1-L1基础/架构总览/01-分层架构.md)：RTE 作为隔离层的架构定位
- [02-Runnable映射](02-Runnable映射.md)：端口有了，读写它的 runnable 怎么跑起来
- [04-生成代码解读](04-生成代码解读.md)：`Rte_Read`/`Rte_Write`/`Rte_Call` 宏背后的生成物
- [ARXML手读](../../2-L2进阶/方法论与ARXML/03-ARXML手读.md)：亲手在 arxml 里找接口/端口定义
- [第一课-一座城的分区图](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：RTE 在全图中的位置回看
