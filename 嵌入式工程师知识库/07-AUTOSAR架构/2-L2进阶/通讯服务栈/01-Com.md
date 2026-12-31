# 01-Com

> 一句话定位：通讯栈里唯一懂"信号"的一层——应用只管 Com_SendSignal / Com_ReceiveSignal，打包进 I-PDU、按发送模式调度、接收超时监控全归 Com；总线行为"对不对"，十有八九先查 Com 配置。
> 等级：L2 ｜ 前置：[07 区导读](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 一帧 8 字节 CAN 报文里可能塞着来自 3 个不同 SWC 的 10 个物理信号——有 12 bit 跨字节大端转速、4 bit 档位状态，还有带 E2E CRC 的力矩信号。如果让应用自己用 `packed` 结构体拼字节并直接调下层发送，只要两个任务同时改不同信号就会撕裂报文、事件风暴还会瞬间刷爆总线。
> **`Com` 就是通讯栈里的"信号打包员 + 发车调度员"**：在 `Com` 之上大家只聊物理信号（`EngineSpeed`），在 `Com` 之下 `PduR`/`CanIf` 只认整块字节包（`I-PDU`）；而且调用 `Com_SendSignal()` **只是把数据放进发件箱**，真正何时发车，由 `Com_MainFunctionTx()` 盯着周期、`MDT` 防洪闸门与 `TMS` 模式来统一拍板。

---

## 一、先建工程直觉：为什么 `Com` 要把"写信号"和"发报文"拆成两步？

先看一张边界图，把信号世界与 PDU 世界的分界线钉死：

![Com 信号与信号组及 I-Pdu 收发模型](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch03-11.svg)

> 图：双排清晰展示发送/接收方向从 Signal/SignalGroup→I-Pdu→PduR→CanIf→Can 的收发路径，以及 Com 只操作 PduId 的边界分工（来源：[《AutoSAR CP开发学习资料》第3章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-3-章-CAN-通信栈配置)）

**为什么不能调 `Com_SendSignal()` 时当场往 CAN 控制器写邮箱？** 从 ECU 物理运行机制看有三个硬原因：
1. **一包多主（拼车发车）**：同一帧 I-PDU 里往往装着不同周期 Task 更新的多个信号，只有交给周期性运行的 `Com_MainFunctionTx()` 统一合并发车，才能避免每改一个信号就发一整帧、把总线负载打满。
2. **总线防洪（MDT 总闸）**：车门开关、按键抖动等事件信号在毫秒内连变几次，必须由 `ComMinimumDelayTime`（MDT）卡住最小发帧间隔，防止单节点刷瘫整车 CAN。
3. **跨字节打包与平台解耦**：`Com` 直接按配置的位偏移和掩码对 `uint8` I-PDU 缓冲做位运算序列化，完全不依赖有对齐和字节序陷阱的 C `packed` 结构体/位域——把处理好的 `PduInfoType` 指针交给下层 `PduR` 做零拷贝转发。

---

## 二、核心机制拆解：位布局、发送调度、TMS 与超时监控

### 1. I-PDU 打包布局：信号就是精确的位偏移

以一个 8 字节周期 I-PDU 为例，看 `Com` 如何把信号塞进字节数组：

| 信号名 | `ComSignalType` | 实际位宽（`ComBitSize`） | `ComSignalBitPosition` | 落在 I-PDU 哪几位 | 字节序（`ComSignalEndianess`） |
|---|---|---:|---:|---|---|
| `EngineSpeed` | `UINT16` | 16 | 0 | `byte0～1`（低位字节在前） | `LITTLE` |
| `EngTemp` | `UINT8` | 8 | 16 | `byte2`（`bit16～23`） | 单字节无字节序 |
| `EngState` | `UINT8`（`ComBitSize=4`） | 4 | 24 | `byte3` 低 4 位（`bit24～27`） | — |

> [!WARNING]
> **两个最常被手抄配置坑死的位布局铁律**：
> 1. **SWS 里没有 `UINT4`**：按 `AUTOSAR_SWS_COM`（`ECUC_Com_00159`），`ComSignalType` 中**不存在 `UINT4`**；所有小于 8 bit 的无符号信号类型均配置为 `UINT8`，再通过 `ComBitSize = 4` 指定真实位宽。
> 2. **位编号口径与 DBC Motorola 不通用**：AUTOSAR 位编号在字节内从 `LSB=0` 起数、跨字节连续累加，与 DBC 中 Motorola 大端信号的起始位口径不同——工具导入 DBC 会自动换算，**人工核对配置时千万别直接抄 DBC 里的 StartBit 数字**！多字节信号 `ComSignalEndianess`（`LITTLE` / `BIG` / `OPAQUE`）配错一个，对端解出来的就是"温度 12 ℃ 变成 4608 ℃"。

### 2. 发送模式：`ComTxMode` 四选一与 MDT 总闸

| 发送模式 | 触发条件与调度节奏 | 典型应用场景 |
|---|---|---|
| `PERIODIC` | `Com_MainFunctionTx` 周期检查，`ComTxModeTimePeriod` 到点就发当前缓冲 | 发动机转速、水温等状态周期广播 |
| `DIRECT` | `Com_SendSignal` 写入信号（需信号 `Transfer Property` 为 `TRIGGERED`）后，在下一拍 `Com_MainFunctionTx` 发出（可另配 `ComTxModeNumberOfRepetitions` 次额外重发） | 状态突变快报、E2E 按需/周期外触发保护 |
| `MIXED` | **周期 + 事件叠加**（同一 PDU 既按固定周期发，事件触发又可提前发） | 绝大多数车身控制报文 |
| `NONE` | 不自动发送（常用于 `ComTxModeFalse` 静音分支，或仅由外部 `Com_TriggerIPDUSend` 按需触发） | TMS 静音切换、局部网络停发保护 |

**`MDT`（`ComMinimumDelayTime`，归属 `ComTxIPdu`）是整条 PDU 的发帧总闸**：无论 `PERIODIC` 还是 `DIRECT` 触发，两帧之间的间隔都不得小于 `MDT`。下面两张 SWS 官方时序图精确展示了 `PERIODIC` 的纯周期异步解耦，以及 `DIRECT` 模式下受 `MDT` 节流合并导致 **lost signal（窗口内中间值被后值覆盖）** 的真实行为：

![Com PERIODIC 发送模式时序图](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-17.png)

> 图：AUTOSAR COM 官方 PERIODIC 发送模式时序图，直观说明纯时间周期触发与 Com_SendSignal 异步写值机制（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

![Com DIRECT 发送模式时序与 MDT 约束](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-18.png)

> 图：AUTOSAR COM 官方 DIRECT 发送模式时序图，展示写即触发与 MDT 最小间隔内信号合并导致的 lost signal 现象（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

进一步看 `AUTOSAR COM SWS §2.1.6` 原文与下层确认回调链：`Com_SendSignal` 仅更新信号缓冲并返回 **`E_OK`**（注意：**标准 SWS 中不存在 `COM_OK`**）、`COM_BUSY`（如 TP 传输锁定缓冲）或 `COM_SERVICE_NOT_AVAILABLE`（所属 `ComIPduGroup` 未启动）。真正把帧交给 `PduR_ComTransmit` 的决策发生在绑定的 `Com_MainFunctionTx` 中；发送完成后，必须由底层中断一路经 `CanIf_TxConfirmation → PduR → Com_TxConfirmation` 回传，才能闭合下一次重复计数与 `MDT` 计时：

![AUTOSAR COM SWS §2.1.6 信号发送解耦原文](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-16.png)

> 图：AUTOSAR COM SWS §2.1.6 原文，阐明每个 Tx I-PDU 必须绑定一个 Com_MainFunctionTx，下层实际发送请求始终与上层 Com_SendSignal 解耦（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

![CAN 报文发送全链路与确认回调](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch01-5.svg)

> 图：从 SWC→RTE→Com→PduR→CanIf→Can 硬件发送的完整发送链路，含 CanTp 旁路站及 Can Tx ISR→Com_TxConfirmation 中断回调链（来源：[《AutoSAR CP开发学习资料》第1章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-1-章-AUTOSAR-架构与开发环境总览)）

### 3. True/False 发送模式切换（TMS）与 `IPduGroup` 总闸门

> [!IMPORTANT]
> **切勿混淆 `TMS` 模式切换与 `Com_IpduGroupStop`！**
> - **TMS（传输模式选择，SWS_COM §7.3.6）**：每个 `ComTxIPdu` 可成对配置 `ComTxModeTrue` 与 `ComTxModeFalse`。切哪套由该 PDU 内信号的 **`ComFilter` 评估结果**驱动——只要**任一**配了过滤器的信号评估为 `TRUE`，TMS 就选 `ComTxModeTrue`；全部为 `FALSE` 时切到 `ComTxModeFalse`（比如无请求时切慢周期或 `NONE`，有请求时切快周期）；若未配滤波器则恒走 `ComTxModeTrue`。
> - **`Com_IpduGroupStart(group, initialize)` / `Com_IpduGroupStop(group)`**：由 `BswM` 在进 RUN、睡眠切换或诊断关闭通讯（`0x28`）时统一启停整组 Tx/Rx PDU；`Stop` 会直接关闭该组 PDU 收发（`SendSignal` 直接返回 `COM_SERVICE_NOT_AVAILABLE`），**并不会切换到 `ComTxModeFalse`**；`Start` 时若 `initialize = TRUE`，还会把 Tx/Rx 信号缓冲刷回 `ComSignalInitValue`，防止重启瞬间读到上一轮的陈旧残留值。

### 4. 接收方向：Deadline Monitor 超时监控 vs 失效值

| 机制维度 | 接收超时监控（Deadline Monitor） | 信号失效值（Data Invalid Value） |
|---|---|---|
| **语义归属** | **接收方本地超时兜底**（总线没来帧 / 节点掉线） | **发送方主动声明"当前传感器数据无效"**（帧还在正常发） |
| **判定方式** | `Com_MainFunctionRx` 监控最后接收时间：`ComFirstTimeout` 仅宽容首帧，之后按 `ComTimeout` 周期判死 | `Com_RxIndication` 解包发现信号值等于 `ComSignalDataInvalidValue`（如 `0xFF` / `0xFFF`） |
| **处理动作** | 按配置将信号替换（`REPLACE`）为 `ComTimeoutSubstitutionValue` 并触发 `ComTimeoutNotification` | 触发 `ComInvalidNotification`（或按策略保留原值/替换值） |
| **工程职责** | 应用据此报节点丢失（`Dem` U 码）并切入故障降级值 | 应用据此区分"节点正常但传感器开路/未初始化" |

---

## 三、配置层工程落位与工具实例

先通过 DaVinci Configurator 的两条典型配置截图看清参数落位：`ComTxModeTrue` 的模式选择与 `Signal Group` 的 `Transfer Property = TRIGGERED` 是事件报文能否发出去的双重开关：

![DaVinci Configurator 中配置 TxMode = DIRECT](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-19.png)

> 图：DaVinci Configurator 中将 E2E 报文 ComTxModeTrue 配为 DIRECT（NumberOfRepetitions=0）的工程实例与官方模式释义（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

![DaVinci Configurator 中配置信号组 TRIGGERED 属性](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-20.png)

> 图：DaVinci Configurator 中将 Signal Group Transfer Property 设为 TRIGGERED 的工程配置与组信号覆盖规则官方释义（来源：[《AutoSAR CP开发学习资料》第4章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

下表汇总量产项目审查 `Com` 插件配置必盯的 11 项参数：

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `EcuC PduLength`（`EcucPduCollection`） | I-PDU 长度（字节，由 Com 引用） | `8`（经典 CAN）/ `64`（CAN FD） | 与矩阵/`CanIf` DLC 不一致→帧长错（长度定义在 `EcuC`，非 `ComIPduLength`） |
| `ComTxModeMode` | 发送模式（`True`/`False` 分支） | `MIXED` / `PERIODIC` / `DIRECT` | `DIRECT` 下信号 `Transfer Property` 仍为 `PENDING`（忘配 `TRIGGERED`）→写信号不发帧 |
| `ComTxModeTimePeriod` | 发送周期 / 重复间隔（Com tick） | `10～1000 ms` | 非 `Com_MainFunctionTx` 周期整数倍→实际周期漂移（如 10 ms 任务配不出 15 ms） |
| `ComTxModeNumberOfRepetitions` | 事件触发后的**额外**重发次数（`0` = 发 1 次不重发） | `0～3` | 误以为 `0` 代表一帧都不发，或设太大导致单次事件狂刷总线 |
| `ComMinimumDelayTime` | 最小帧间隔防洪闸（归属 `ComTxIPdu`） | ≤ 最小周期 / 事件间隔 | 配得比 `TimePeriod` 还大会把周期发帧生生拖慢 |
| `ComSignalBitPosition` / `Endianess` | 位偏移 / 字节序 | 按矩阵换算 | 直接抄 DBC Motorola 起始位→解析错位或差 256 倍量级 |
| `ComSignalInitValue` / `DataInvalidValue` | 上电初值 / 失效保留值 | `0` / `0xFF`（按矩阵） | 初值漏配→启动首帧全 `0` 触发下游误动作 |
| `ComFirstTimeout` / `ComTimeout` | 首帧 / 周期接收超时 | 首超时 `2～3×` 周期 | 给纯事件型报文配 `ComTimeout`→静默期一到就误报超时 |
| `ComTimeoutSubstitutionValue` | 超时替代值 | 协议无效值或安全降级值 | 配成合法业务值（如 `0 ℃`），应用分不清真假值 |
| `ComIPduGroup`（Tx/Rx 分组） | `BswM` 启停控制的最小单位 | 按 RUN / 诊断场景分组 | 新建报文忘记拉进任何 `IPduGroup`→上电全程静默 |
| `ComMainFunctionRx` / `Tx` 周期 | 调度节拍粒度 | `5～10 ms` | 周期大于超时/发送周期公约数→抖动严重 |

---

## 四、四步渐进式实战代码（从手写错漏到 AUTOSAR 安全收发）

按"**① 误用与常见错觉 → ② 检查返回值与启停组 → ③ SignalGroup 原子防撕裂（E2E 标配） → ④ 接收端超时与失效回调闭环**"四步走通实战写法：

```c
#include "Com.h"

/* ============================================================================
 * 第 1 步（反面教材）：自建 packed 结构体硬拼报文 + 写死错误返回码 + 忽略组状态
 * ============================================================================ */
void App_BadSendDemo(uint16 engSpeed, uint8 state4bit)
{
    /* 错 1：AUTOSAR Com 不需要也不建议应用用 packed 结构体拼字节 */
    /* 错 2：标准 SWS 中根本没有 COM_OK！正确成功返回码是 E_OK */
    /* 错 3：未区分 COM_SERVICE_NOT_AVAILABLE（IPduGroup 未启动）并忽略返回状态 */
    (void)Com_SendSignal(ComConf_ComSignal_EngineSpeed, &engSpeed);
    (void)Com_SendSignal(ComConf_ComSignal_EngState, &state4bit);
    /* 错 4：以为返回就等于已经发上总线——实际上此时只写进了影子缓冲，等 MainFunctionTx 才发 */
}

/* ============================================================================
 * 第 2 步（BswM 启停闸门 + 合规单信号发送）：用对 E_OK 与初始化刷新
 * ============================================================================ */
void BswM_Action_EnableAppCom(void)
{
    /* initialize = TRUE：启动瞬间把 Tx/Rx 信号刷回 ComSignalInitValue，清掉休眠前旧值 */
    Com_IpduGroupStart(ComConf_ComIPduGroup_AppTxGroup, TRUE);
    Com_IpduGroupStart(ComConf_ComIPduGroup_AppRxGroup, TRUE);
}

Std_ReturnType App_SendSingleTempSafe(uint8 engTemp)
{
    uint8 ret = Com_SendSignal(ComConf_ComSignal_EngTemp, &engTemp);

    if (ret == E_OK) {
        return E_OK;
    } else if (ret == COM_SERVICE_NOT_AVAILABLE) {
        /* 对应 IPduGroup 处于 Stop 状态（如 0x28 关通信或休眠中），属正常模式静默，无需报硬故障 */
        return E_NOT_OK;
    } else {
        /* COM_BUSY：通常发生在 TP 类大报文正在发送锁住缓冲区时 */
        return E_NOT_OK;
    }
}

/* ============================================================================
 * 第 3 步（SignalGroup 原子提交）：E2E CRC + AliveCounter + 业务扭矩防撕裂
 * 原理：多个强关联信号必须先逐一写入 Shadow Buffer，再调 Com_SendSignalGroup 一次拍入 I-PDU！
 * 否则 Com_MainFunctionTx 若恰好在写入一半时抢占发帧，接收端 E2E 校验必挂！
 * ============================================================================ */
void App_SendE2ETorqueGroup(uint16 reqTorq, uint8 aliveCnt, uint8 crc8)
{
    /* 3.1 依次将组内信号写入组影子缓冲（仅更新影子区，不会半途露出到 Tx I-PDU） */
    (void)Com_SendSignal(ComConf_ComGroupSignal_ReqTorq, &reqTorq);
    (void)Com_SendSignal(ComConf_ComGroupSignal_AliveCnt, &aliveCnt);
    (void)Com_SendSignal(ComConf_ComGroupSignal_Crc8, &crc8);

    /* 3.2 原子提交整个信号组到 I-PDU（若组属性为 TRIGGERED 且模式为 DIRECT/MIXED，同时置位发帧触发） */
    (void)Com_SendSignalGroup(ComConf_ComSignalGroup_TorqE2EGrp);
}

/* ============================================================================
 * 第 4 步（接收端闭环）：超时替代 / 失效回调 + 组信号原子读取
 * ============================================================================ */
static volatile boolean App_EngTempTimeoutFlag = FALSE;
static volatile boolean App_EngTempInvalidFlag = FALSE;

/* 由 Com_MainFunctionRx 在 ComTimeout 到达时自动回调 */
void Com_RxTimeout_EngTemp(void)
{
    App_EngTempTimeoutFlag = TRUE;
    /* 可在此置位降级标志或通知 SWC 上报节点丢失 DTC */
}

/* 由 Com_RxIndication 检测到信号 == ComSignalDataInvalidValue 时回调 */
void Com_RxInvalid_EngTemp(void)
{
    App_EngTempInvalidFlag = TRUE;
}

void App_ReadE2EGroupSafe(uint16 *pReqTorq, uint8 *pAliveCnt)
{
    /* 先调 Com_ReceiveSignalGroup 把 I-PDU 快照原子拷入 Rx Shadow Buffer，再逐个取出 */
    if (Com_ReceiveSignalGroup(ComConf_ComSignalGroup_RxTorqE2EGrp) == E_OK) {
        (void)Com_ReceiveSignal(ComConf_ComGroupSignal_RxReqTorq, pReqTorq);
        (void)Com_ReceiveSignal(ComConf_ComGroupSignal_RxAliveCnt, pAliveCnt);
    }
}
```

> [!CAUTION]
> **两项极易引发线上安全事故的隐蔽陷阱**：
> 1. **把 `ComTimeoutSubstitutionValue` 配成正常物理值（例如 `0`）**：一旦上游节点掉线超时，应用调 `Com_ReceiveSignal` 还会拿到合法的 `0 ℃` 或 `0 km/h`，导致热管理或车速控制按假值继续运行！替代值必须用协议保留无效值，**且应用层必须配合 `ComTimeoutNotification` 显式进入安全降级态**。
> 2. **`Com_TxConfirmation` 回调链被剪断**：若 `CanIf` 或 `PduR` 漏配反向确认链路，`Com` 的发送确认永远不到，导致 `DIRECT` 模式的重发计数与 `MDT` 状态机卡死，出现"上电事件帧发一帧就再也不发"的灵异故障。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 事件帧写信号后总线没波形** | `ComTxModeMode = DIRECT` 但信号 `Transfer Property` 仍为 `PENDING`（忘设 `TRIGGERED`），或 `MDT` 比事件间隔还大导致更新被合并（lost signal） | 核对信号/信号组为 `TRIGGERED`（`Repetitions=0` 即触发发 1 帧）、`MDT` ≤ 最小事件间隔，并确认 `IPduGroup` 已 Start |
| **2. 多字节信号解出来差 256 倍** | `ComSignalEndianess` 配反或人工手抄 DBC Motorola `StartBit` 填进 `ComSignalBitPosition` | 用矩阵工具统一导入生成，Diff 审查矩阵 ↔ `Com` ↔ `CanIf` 三处位布局与字节序 |
| **3. 误配 `UINT4` 编译报错** | 手改 ARXML 试图给 4 bit 信号写 `ComSignalType = UINT4`，生成器直接拒绝 | 遵循 `ECUC_Com_00159`：配 `UINT8` + `ComBitSize = 4` |
| **4. 事件报文频繁误报接收超时** | 发送方是状态变化才发的纯事件报文，接收方却习惯性配了 `ComTimeout` | 纯事件报文不配 `ComTimeout`，或设大于最大静默期；上电首帧窗口靠 `ComFirstTimeout` 兜底 |
| **5. 混淆 TMS 切换与 `IpduGroupStop`** | 以为调 `Com_IpduGroupStop` 会切到 `ComTxModeFalse` 慢发，结果报文直接彻底静默 | `ComTxModeFalse` 靠信号 `ComFilter` 评估切换；`IpduGroupStop` 是整组停发/停收 |
| **6. 周期漂移（10 ms 任务配 15 ms 帧）** | `ComTxModeTimePeriod` 单位是 `Com_MainFunctionTx` 的 tick，非整数倍时实测变成 10 ms/20 ms 跳变 | 所有报文周期必须是 `Com_MainFunctionTx` 周期的整数倍 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：`Com` 和 `PduR` 的职责边界如何划分？为什么 `Com` 打包信号不用 `packed` 结构体？**

<details>
<summary>点击展开参考答案与解析</summary>

- **分工边界**：`Com` 是通讯栈里唯一理解"信号"的一层，负责信号到 I-PDU 的位级打包/解包、发送模式调度（`PERIODIC/DIRECT/MIXED/NONE`、`MDT`、`TMS`）以及接收超时/失效监控；`PduR` 则完全不懂信号语义，只依据静态路由表把 I-PDU 按 `PduId` 做 `O(1)` 选路与零拷贝转发。
- **不用 `packed` 结构体的原因**：`packed` 结构体无法解决大小端反转（Motorola 大端与小端 MCU）、跨越任意 bit 边界打包（如 12 bit 信号跨字节）以及多任务并发写同一帧不同信号的撕裂问题；`Com` 直接对 `uint8` I-PDU 缓冲做位掩码与移位，在任何 MCU 平台 100% 可移植且零对齐异常风险。

</details>

**Q2：`ComTxMode` 四种发送模式有何区别？`MDT`（`ComMinimumDelayTime`）起什么作用？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`PERIODIC`**：由 `Com_MainFunctionTx` 按 `ComTxModeTimePeriod` 周期检查并发送当前缓冲；
- **`DIRECT`**：当 `Transfer Property` 为 `TRIGGERED` 的信号被 `Com_SendSignal` 更新时触发，在下一个 `Com_MainFunctionTx` 发送 1 帧，若配了 `ComTxModeNumberOfRepetitions > 0` 则按间隔额外重发对应次数；
- **`MIXED`**：周期发送与事件触发叠加共存（最常用于车身控制报文）；
- **`NONE`**：不自动触发发送，常用于 `ComTxModeFalse` 静音分支或配合 `Com_TriggerIPDUSend` 外部触发。

**`MDT` 作用**：归属于 `ComTxIPdu` 的最小发帧间隔总闸门——无论哪种模式触发，相邻两帧实发间隔都不得小于 `MDT`，用以防止事件信号高频抖动打满整车总线。

</details>

**Q3：为什么 `Com_SendSignal()` 返回 `E_OK` 并不代表报文已经发上了 CAN 总线？**

<details>
<summary>点击展开参考答案与解析</summary>

按 `AUTOSAR COM SWS §2.1.6`，`Com_SendSignal`（标准成功返回值为 `E_OK`，无 `COM_OK`）仅完成**把信号位打包进本地 Tx 信号/I-PDU 缓冲并置位触发标志**，下层真正调 `PduR_ComTransmit` 发帧的操作解耦在绑定任务 `Com_MainFunctionTx` 中执行——后者还需综合检查 `ComIPduGroup` 是否启动、`ComTxMode` 条件与 `MDT` 计时器。因此调用返回后必须等至少一个 `MainFunctionTx` 节拍及硬件邮箱发送完成才会上总线。

</details>

**Q4：接收端 `ComTimeoutSubstitutionValue`（超时替代值）与 `ComSignalDataInvalidValue`（失效值）有什么本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **失效值（`ComSignalDataInvalidValue`）** 是**发送方主动声明**的协议语义：总线报文还在正常周期到达，但发送方因传感器开路/初始化未完成等原因，把该信号填入协议保留的无效码（如 `0xFF`），接收端 `Com_RxIndication` 解包命中后触发 `ComInvalidNotification`。
2. **超时替代值（`ComTimeoutSubstitutionValue`）** 是**接收方本地超时兜底**的监控语义：发送方停发或总线断连，超过 `ComFirstTimeout`（首帧）或 `ComTimeout`（周期）未收到报文，由 `Com_MainFunctionRx` 触发 `ComTimeoutNotification` 并用预设安全值替换信号。

</details>

**Q5：为什么带 E2E 保护或强耦合的多信号不能连续调多次 `Com_SendSignal()` 了事，而必须使用 `SignalGroup`？**

<details>
<summary>点击展开参考答案与解析</summary>

如果把扭矩、AliveCounter、CRC 拆成三个独立信号调用 `Com_SendSignal()`，当写完前两个信号、还没来得及写 CRC 时，恰好发生高优先级任务抢占并执行 `Com_MainFunctionTx()`，就会把**"新扭矩 + 旧 CRC"** 的撕裂帧发到总线上，导致接收端 E2E 校验失败甚至误判故障！

使用 **`SignalGroup`** 后，应用先通过 `Com_SendSignal()` 把组内各成员写进与 Tx I-PDU 隔离的 **Shadow Buffer（影子缓冲）**，最后调用一次 **`Com_SendSignalGroup()`** 由 `Com` 在临界区保护下将整组信号一次性原子提交进 I-PDU，彻底杜绝半包撕裂。

</details>

---

## 七、延伸

- [02-PduR](02-PduR.md)：打包好的 I-PDU 出门第一站；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：IPduGroup 启停在启动序列里的位置；
- [Os 任务与调度](../系统服务栈/Os/01-任务与调度.md)：Com_MainFunctionTx/Rx 挂在哪个任务、什么周期；
- [DBC](../../../05-汽车网络通讯/1-L1基础/通讯数据库/01-DBC.md)：位偏移与字节序的源头口径；
- [07 区导读](../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：Com 在整座城里的位置。
