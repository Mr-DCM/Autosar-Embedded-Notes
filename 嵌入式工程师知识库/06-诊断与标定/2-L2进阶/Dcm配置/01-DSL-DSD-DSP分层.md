# 01-DSL-DSD-DSP分层

> 一句话定位：Dcm 内部的"总机—分机台—业务员"三层分工图——DSL 管收发与定时、DSD 管会话安全门与查表分发、DSP 管每个服务怎么干，配置工具里 90% 的 Dcm 参数都在给这三层填表。
> 等级：L2 ｜ 前置：[从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多初学者以为 AUTOSAR Dcm 是一个大号 `switch (sid)` 函数，结果一改 DID 就把 P2 超时、一加多帧就把缓冲踩爆。其实 Dcm 内部像一家**银行客服中心**——拆成职责绝不交叉的三层：
> **DSL（话务总机）**只管接电话、装完整报文、盯 `S3`/`P2`/`P2*` 秒表与自动回 `7F xx 78`；**DSD（分机台接线员）**只管核对“这个服务/子功能在当前会话让不让进、安不安全”，然后按 SID 分派；**DSP（柜台业务员）**才真正去查 `DcmDspDid`/`DcmDspRoutine` 表调应用接口或读写 NvM。

---

## 一、先建架构直觉：为什么要把 Dcm 硬拆成 DSL / DSD / DSP 三层？

如果把总线收发、多帧缓冲、P2 计时、`S3Server` 保活、安全延时惩罚、DID/RID 路由全揉进一个模块，只要换一种底层总线（比如从 CAN 换成 DoIP 以太网），或者新增一个诊断 DID，整套协议定时代码都得重写。

AUTOSAR 把“说 UDS”拆成三层“各扫门前雪”的流水线，各自只回答一个独立问题：**DSL 收齐了吗、DSD 让不让进、DSP 怎么干活**。

![Dcm 三层架构与配置表关系](../../_assets/svg/Dcm配置-01-DSL-DSD-DSP分层-01.svg)

| 分层 | 形象类比 | 核心职责（干什么） | 明确边界（不干什么） |
| --- | --- | --- | --- |
| **DSL**<br>*(Diagnostic Session Layer)* | 话务总机 | 从 PduR/CanTp 收请求入 `DslRxBuffer`、鉴定协议与物理/功能寻址、维护会话状态（`S3Server` 5000 ms 心跳）、`P2`/`P2*` 定时监督与 **`7F xx 78` RCRRP 自动发包**、安全访问延时惩罚、将响应经 `DslTxBuffer` 送回 PduR | 不认识任何 DID/RID 号，不解析业务载荷 |
| **DSD**<br>*(Diagnostic Service Dispatcher)* | 分机台接线员 | 查 `DcmDsdServiceTable` 判断 **SID 级与子功能级** 的会话门禁/安全门禁、生成服务/子功能级 NRC（`0x11` / `0x7F` / `0x12` / `0x7E` / SID 级 `0x33`）、按服务表分派至对应 DSP 处理函数 | 不查 DID/RID 表，不直接调 SWC/Dem 读写数据 |
| **DSP**<br>*(Diagnostic Service Processing)* | 柜台业务员 | 按 SID 执行语义：`22` 读 DID、`2E` 写 DID、`31` 例程、`19/14` 转手 Dem、`10/27` 服务处理（状态记账在 DSL）；**在 DSP 层查 `DcmDspDid` / `DcmDspRoutine` 表做 DID/RID 存在性与会话（`0x31`）、安全（`0x33`）及条件（`0x22`）校验** | 不管理底层 PduR 收发缓冲与 `P2`/`S3` 定时 |

> [!IMPORTANT]
> **一条最实用的排障分水岭（DSD vs DSP 责任切分）**：
> 抓包看到 `7F 22 7F` 时，问题在 **DSD**（`0x22` 整个服务在当前会话未放行；注意 `0x22` 无子功能，永不回 `0x7E`）；抓包看到 `7F 22 31` 或 `7F 22 33`（且 SID 级已放行）时，请求已经穿过 DSD 进入 **DSP**——问题落在 `DcmDspDid` 表里找不到该 DID、该 DID 未关联当前会话（回 `0x31`），或该 DID 关联的安全等级高于当前已解锁等级（回 `0x33`）。

---

## 二、撕开三层黑盒：从收到发 `22 F1 90` 的 13 步穿层路径与调度模型

### 1. 一个 `22 F1 90` 请求如何穿行三层？

顺着下面这幅 13 步闭环图，把底层 CanTp 回调、DSL 缓冲与 DSP 查表串成一条线：

![22 F1 90 从 CanTp 到应用 SWC 的三层穿越路径](../../_assets/svg/Dcm配置-01-DSL-DSD-DSP分层-02.svg)

需要重点看清图中的三个工程细节（依据项目手册第 8 章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）：

1. **接收端聚帧（步骤 2～4）**：CanTp 收到单帧或首帧时先调 `Dcm_StartOfReception()` 申请缓冲并停止 `S3Server` 计时；随后逐帧通过 `Dcm_CopyRxData()` 把字节搬进 **`DslRxBuffer`**；直到 `Dcm_TpRxIndication(E_OK)` 才宣告“请求完整”，交由 DSD 处理。
2. **发送端取数（步骤 11～13）**：DSP 将 `62 F1 90 + 17B VIN` 组织到发送缓冲后，DSL 通过 **`PduR_DcmTransmit() → CanTp_Transmit()`** 触发发送；若是多帧响应，CanTp 会在流控帧到达后多次回调 **`Dcm_CopyTxData()`** 分段搬运，**而不是**走 `IF` 模块的 `Dcm_TriggerTransmit()`。
3. **S3 计时窗的精确起止（`[SWS_Dcm_00141]`）**：`S3Server`（协议常量 `5000 ms`）并非在“请求处理期间”倒计时——从收到请求的 `StartOfReception` 那一刻 `S3Server` **立即停止**，直到最终响应（非 `0x78`）的 `Dcm_TpTxConfirmation()` 完成后才**重新清零启动**。

### 2. 两类缓冲与 `Dcm_MainFunction()` 周期量化模型

Dcm 没有独立线程，是一个**纯周期轮询状态机**：靠 OS 周期调用 `Dcm_MainFunction()`（典型周期 `5～10 ms`）推动 `IDLE → RX → PROCESSING → TX` 状态迁移。

- **DSL 缓冲（`DslRxBuffer` / `DslTxBuffer`）**：协议级整报文容器。`Rx` 必须装得下最长的请求（例如带块数据的 `36` 刷写帧或长 `2E`），`Tx` 必须装得下最长的多帧响应（例如 `19 04` 多组快照或大块 DID，UDS on CAN 最大 `4095 B`）。**DSL 缓冲不够，CanTp 首帧阶段就因 `BUFREQ_E_OVFL` 被直接拒收**。
- **DSP 缓冲 / 服务工作区**：DSP 组织多个 DID 连读（如 `22 F1 90 F1 91`）时逐段向发送区写入；若总响应长度超 `TxBuffer` 上限，在检查阶段直接回 NRC `0x14`（`responseTooLong`）。
- **为什么 `P2 = 50 ms` 实测总变成 `60～70 ms`？**：所有定时器（`P2`、`P2*`、`S3`、安全访问惩罚延时）都在 `Dcm_MainFunction()` 内部递减计数，时间分辨率等于主函数周期！若 `Dcm_MainFunction()` 配在 `20 ms` OS 任务里，请求的接收完成时刻与任务唤醒存在相位差，再加上调度执行开销，实际响应永远落在 `20 ms` 网格点上（例如 `60 ms`）。

![Dcm服务分发调用链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-2.svg)

> 图：展示 CanTp 收到请求后经 Dcm 三任务（Rx/Worker/Tx）与状态门禁分派至 Dcm_SvcXX 的完整调用链（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

### 3. `DCM_E_PENDING` 与 `7F xx 78`（RCRRP）的异步护航机制

当 DSP 需要擦 Flash、读写 NvM 或等待其他核数据时，**绝不能在 `Dcm_MainFunction()` 里 `while` 死等**（否则整个 OS 同优先级任务和 CAN 通信全卡死）。正确机制是状态机协作：

1. 首次进入 DSP 处理函数（`OpStatus = DCM_INITIAL`），启动异步 NvM/Fls 任务，立即返回 **`DCM_E_PENDING`**；
2. 随后每个 `Dcm_MainFunction()` 周期，Dcm 以 `OpStatus = DCM_PENDING` 再次轮询该函数；
3. 当距离请求收完的耗时接近 `P2ServerMax`（减去协议预留余量 `DcmTimStrP2ServerAdjust`）仍未完成时，**DSL 自动抢发一帧 `7F <SID> 78`（RCRRP）** 挂起诊断仪；
4. 挂起后定时器切换为 **`P2*ServerMax`**（典型 `5000 ms`），若操作特别漫长（如大块 Flash 擦除），DSL 每隔一个 `P2*` 周期前可再次补发 `7F <SID> 78` 续命，直到 DSP 返回 `E_OK` 或失败错误码。

---

## 三、核心配置落表：三张静态表与关键参数边界

Dcm 运行时不“理解”业务逻辑，它的所有智能都在配置期生成到三张静态表与全局参数容器中：

### 1. 三类静态核心配置表定位

| 静态表 | AUTOSAR 配置容器 | 核心回答的问题 | 查表责任层 |
| --- | --- | --- | --- |
| **协议表** | `DcmDslProtocolRow` | 用哪套协议（UDS on CAN / DoIP）、同一 `DcmDslConnection` 下挂哪些物理/功能寻址 `DcmDslProtocolRx`、绑定哪块 Rx/Tx Buffer、引用哪张 `DcmDsdServiceTable` | **DSL** |
| **会话表** | `DcmDspSessionRow` | 有哪些会话（`0x01`/`0x02`/`0x03`）及每会话的 `P2ServerMax` / `P2*ServerMax`；服务/子功能/DID 引用哪组会话 | **DSD / DSP** |
| **安全表** | `DcmDspSecurityRow` | 有哪些安全等级（`0x01`/`0x02`…）、Seed/Key 长度与回调接口、错误尝试次数上限（`NumAttDelay`）与惩罚延时（`DelayTime`） | **DSD / DSP / DSL** |

### 2. 高频配置项与踩坑红线速查表

| 配置路径 / 参数 | 工程含义 | 典型值 | 高频错配陷阱 |
| --- | --- | --- | --- |
| `DcmDslProtocolRow` / `DcmDslConnection` | 协议实例及其连接：物理与功能寻址 `DcmDslProtocolRx` 同挂一连接下共享 `DcmDslProtocolSIDTable` | 每协议 1 行；物理 + 功能 Rx 同挂 | 漏配功能寻址 `DcmDslProtocolRx`，或错拆为两个协议行且新行关联了漏配服务表，导致广播无响应 |
| `DcmDslProtocolRxBufferId` / `TxBufferId` | 协议绑定的收/发整报文缓冲 | `128～4095 B` | 把缓冲容量按“单帧 8 字节”估算，或小于最大多帧响应（如 `19 04`），FF 直接拒收 |
| `DcmDspSessionRow > DcmDspSessionP2ServerMax` | **按会话配置**的非扩展响应上限（注：`DcmDslProtocolRow` 仅含协议调整量 `DcmTimStrP2ServerAdjust`） | `50 ms`（常见 `25～100 ms`） | 配成 `10 ms` 却把 `Dcm_MainFunction` 挂在 `20 ms` 任务上，永远无法按期达标 |
| `DcmDspSessionRow > DcmDspSessionP2StarServerMax` | **按会话配置**的 `0x78` 后扩展等待窗（`DcmDslProtocolRow` 仅含 `DcmTimStrP2StarServerAdjust`） | `5000 ms` | 与 OEM 诊断规范/CDD 数值不一致，导致诊断仪先报 P2* 超时 |
| `S3Server`（ISO 14229-2 / SWS 常量） | 非默认会话空闲保活超时（DSL 监督；非 `DcmDslProtocolRow` 可配参数） | `5000 ms` 固定常量 | 两条诊断请求空闲间隔超过 `5 s` 且未发 `3E 80`，ECU 自动跌回默认会话 |
| `DcmDsdServiceTable` / `DcmDsdService` / `DcmDsdSubService` | 服务表：SID + 子服务 + 会话/安全引用 | `10/11/14/19/22/27/2E/31/3E` | 配了 `0x19` 却忘了挂 `0x02` 子服务：服务放行但 `19 02` 回 `0x12` |
| `DcmGeneral > DcmMainFunctionPeriod` | 告知 Dcm 自身被调度的周期（用于所有软件计数器步长） | `5 ms` 或 `10 ms` | 填 `10 ms` 却挂进 `20 ms` OS 任务，导致 `S3`/`P2`/安全惩罚全部翻倍慢一倍 |

> [!WARNING]
> **必须核对的“声明周期 vs 实际 OS 周期”陷阱**：
> `DcmMainFunctionPeriod` 只是写给配置代码看的**时间步长常数**，Dcm 不会自己查系统时钟！如果你在工具里把 `DcmMainFunctionPeriod` 配成 `5 ms`（于是 `5000 ms` 的 `S3Server` 会生成 `1000` 次计数值），而集成时把 `Dcm_MainFunction()` 放进了 `10 ms` 的 OS Runnable 里，那么真实世界的 `S3Server` 会悄悄膨胀成 **`10 s`**，`P2` 也会翻倍超时——集成评审时务必把 `OsTask` 与 `DcmMainFunctionPeriod` 当面核对！

### 3. 工程实证：功能寻址转发与网络状态静默拦截

实际整车项目里，Dcm 还会和网关路由、网络管理（ComM/Nm）深度咬合：

![Dcm功能寻址预处理转发](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-66.png)

> 图：代码实证在 ServiceRequestSupplierNotification_Indication 中识别功能寻址并调用 PduR_CddTransmit 转发至目标总线（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

![PBS下Dcm接收放行与响应拦截链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-23.svg)

> 图：代码级实证 ComM 处于 SILENT_COMMUNICATION（PBS）时 Dcm_NetStartOfReception 放行但 Dcm_NetTransmitUsdtResponse 因 TX_EN=0 拦截响应（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

- 当网络管理处于 **PBS（Prepare Bus-Sleep / `COMM_SILENT_COMMUNICATION`）** 阶段时，总线物理层面禁发允许接收（`TX_EN = 0`）：`Dcm_NetStartOfReception` 仍会接住诊断请求唤醒流程，但最终响应在 `Dcm_NetTransmitUsdtResponse` 处被拦截静默——若现场遇到“请求发过去了且抓包确认唤醒了，却迟迟不见第一帧响应”，务必联查 `ComM` 当前状态！

---

## 四、四步渐进式实战代码：DSP 异步服务回调函数怎么写才不卡死？

下面以一个真实的 **“2E 写 DID 到 NvM”** DSP 处理函数为例，演示从“死等卡死系统”到“符合 AUTOSAR `OpStatus` 规范且支持 `DCM_CANCEL` 取消”的四步演进：

```c
#include "Dcm.h"
#include "NvM.h"

/* ============================================================================
 * 第 1 步（反面教材）：在 DSP 回调里 while 死等 NvM 写完
 * 后果：阻塞 Dcm_MainFunction() 与整个 OS 同优先级任务，触发看门狗复位且发不出 0x78！
 * ============================================================================ */
Std_ReturnType Bad_WriteDid_F190(const uint8 *Data, Dcm_OpStatusType OpStatus,
                                 Dcm_NegativeResponseCodeType *ErrorCode)
{
    (void)OpStatus;
    (void)NvM_WriteBlock(NvMConf_NvMBlockDescriptor_VIN, Data);
    /* 致命错误：OS 调度被卡死，Dcm 没机会发 7F 2E 78，诊断仪直接 P2 超时断连！ */
    while (NvM_IsBusy()) { }
    *ErrorCode = DCM_E_POSITIVERESPONSE;
    return E_OK;
}

/* ============================================================================
 * 第 2 步（正确异步雏形）：利用 DCM_INITIAL / DCM_PENDING 非阻塞轮询
 * 缺口：缺少取消处理与写前/写后结果分流，若超时 DSL 取消请求可能留脏状态
 * ============================================================================ */
Std_ReturnType BasicAsync_WriteDid_F190(const uint8 *Data, Dcm_OpStatusType OpStatus,
                                        Dcm_NegativeResponseCodeType *ErrorCode)
{
    NvM_RequestResultType nvmResult = NVM_REQ_NOT_OK;

    if (OpStatus == DCM_INITIAL) {
        if (NvM_WriteBlock(NvMConf_NvMBlockDescriptor_VIN, Data) != E_OK) {
            *ErrorCode = DCM_E_CONDITIONSNOTCORRECT;
            return E_NOT_OK;
        }
        return DCM_E_PENDING;  /* 通知 DSL：先忙着，P2 快到前自动发 7F 2E 78 */
    }

    (void)NvM_GetErrorStatus(NvMConf_NvMBlockDescriptor_VIN, &nvmResult);
    if (nvmResult == NVM_REQ_PENDING) {
        return DCM_E_PENDING;
    }
    return (nvmResult == NVM_REQ_OK) ? E_OK : E_NOT_OK;
}

/* ============================================================================
 * 第 3 步（标准 AUTOSAR 级实现）：完整处理 INITIAL / PENDING / CANCEL + 精确 NRC
 * ============================================================================ */
Std_ReturnType Safe_WriteDid_F190(const uint8 *Data, Dcm_OpStatusType OpStatus,
                                  Dcm_NegativeResponseCodeType *ErrorCode)
{
    NvM_RequestResultType nvmResult = NVM_REQ_NOT_OK;
    Std_ReturnType ret = E_NOT_OK;

    switch (OpStatus) {
        case DCM_INITIAL:
            /* 第一时间触发非阻塞异步写，绝不拷贝完就谎称 E_OK */
            if (NvM_WriteBlock(NvMConf_NvMBlockDescriptor_VIN, Data) == E_OK) {
                ret = DCM_E_PENDING;
            } else {
                *ErrorCode = DCM_E_BUSYREPEATREQUEST; /* NvM 队列忙，回 NRC 0x21 */
                ret = E_NOT_OK;
            }
            break;

        case DCM_PENDING:
            if (NvM_GetErrorStatus(NvMConf_NvMBlockDescriptor_VIN, &nvmResult) == E_OK) {
                if (nvmResult == NVM_REQ_PENDING) {
                    ret = DCM_E_PENDING;              /* 继续等待，DSL 自动维系 0x78 */
                } else if (nvmResult == NVM_REQ_OK) {
                    ret = E_OK;                       /* 彻底落盘，DSL 发 6E F1 90 */
                } else {
                    *ErrorCode = DCM_E_GENERALPROGRAMMINGFAILURE; /* 写 Flash 失败，回 0x72 */
                    ret = E_NOT_OK;
                }
            } else {
                *ErrorCode = DCM_E_GENERALPROGRAMMINGFAILURE;
                ret = E_NOT_OK;
            }
            break;

        case DCM_CANCEL:
            /* 协议栈超时/新请求抢占取消：复位本地会话状态机，防止下次进入错乱 */
            ret = E_OK;
            break;

        default:
            *ErrorCode = DCM_E_GENERALREJECT;
            ret = E_NOT_OK;
            break;
    }
    return ret;
}
```

> [!CAUTION]
> **第 4 步工程红线——严禁在 `DCM_INITIAL` 里“假同步”直接回 `E_OK`**：
> 有的工程师为了省事，把数据塞给 `NvM_WriteBlock()` 发现返回 `E_OK`（只代表“**成功入队**”，根本没写进 Flash！），就直接向 Dcm 返回 `E_OK`。诊断仪收到 `6E F1 90` 立刻发 `11 01` 复位 ECU，结果 NvM 还没来得及在后台落盘就被重启切断电源，**导致下电重读 VIN 全空**！凡涉及 NvM/Fls 的写 DID 或刷写例程，必须等 `NvM_GetErrorStatus()` 真正变成 `NVM_REQ_OK` 后才能对 Dcm 返回 `E_OK`。

---

## 五、一图收束：三层排查定位顺序

现场遇到“发了请求没响应”或“响应码不对”时，按 **DSL → DSD → DSP** 顺流排查，一分钟定界责任归属：

1. **先查通信与 DSL**：总线唤醒了吗（`ComM` 是否处于 `SILENT_COMMUNICATION` / PBS）？物理/功能寻址 `DcmDslProtocolRx` 配全了吗？`DslRxBuffer` / `DslTxBuffer` 够不够装本条多帧报文？
2. **再查 DSD 门禁表**：`DcmDsdServiceTable` 里挂了这个 SID 和对应的 `DcmDsdSubService` 吗？当前会话（`0x01`/`0x02`/`0x03`）和 SID 级安全等级放行了吗？
3. **最后查 DSP 业务逻辑**：`DcmDspDid` / `DcmDspRoutine` 找得到吗？DID 级会话/安全放行了吗？`DCM_E_PENDING` 状态下异步状态机有没有死锁导致 `0x78` 无限挂起？

具体单表配置细节参见：[02-DID路由](02-DID路由.md)（DSP 三通道映射）与 [03-会话与安全配置](03-会话与安全配置.md)（会话/安全参数与时序展开）。

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. `DslRx/TxBuffer` 按 8 字节拍脑袋配** | 多帧请求（长 `2E`）在首帧阶段静默丢弃，或 `19 04` 多组快照直接回 `0x14` | 按本项目最大多帧请求与最大多帧响应核容（常见 `256～4095 B`），不同协议行别共用小缓冲 |
| **2. `P2` 实测大于配置值** | `DcmDspSessionP2ServerMax` 配 `50 ms`，CANoe 量到 `65 ms` 被判定超标 | 保证 `P2` 目标值 `≥ 2 × MainFunction` 周期，且 `DcmMainFunctionPeriod` 与实际 OS 任务周期严格相等 |
| **3. 功能寻址发 `22` 全车无响应** | 物理寻址正常，功能寻址石沉大海 | 核对物理与功能 `DcmDslProtocolRx` 是否同挂在一条 `DcmDslConnection` 下并共享同一 `DcmDsdServiceTable`，及 DID 是否允许功能寻址 |
| **4. 空闲超时误怪到长操作** | 扩展会话里做完一次长操作后，隔几秒再发 `2E` 回 `0x7F` | 依据 `[SWS_Dcm_00141]`，`S3Server` 在 `StartOfReception～TxConfirmation` 期间**停止计时**；真正掉会话是“上条响应结束后到下条请求前”空闲超 `5 s` 未发 `3E 80` |
| **5. `0x78` 一直挂起到诊断仪超时** | ECU 发了几轮 `7F xx 78` 后再无下文 | 检查 DSP 异步状态机（`DCM_PENDING` 分支），确保 NvM/Fls 完成或报错后能退出 `DCM_E_PENDING` 态；联调必测异步失败分支 |
| **6. 误把 `Dcm_TriggerTransmit` 当成多帧取数口** | 按 CanIf IF 模块习惯调试 Dcm 多帧发送回调始终断不到 | 诊断多帧走 CanTp TP 通道，CanTp 回调的是 **`Dcm_CopyTxData()`**，发送入口是 `PduR_DcmTransmit() → CanTp_Transmit()` |

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：AUTOSAR Dcm 中 DSL、DSD、DSP 三层各自的职责边界是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **DSL（诊断会话层）**：管协议与连接——管理 `DslRx/TxBuffer` 整报文收发、鉴定物理/功能寻址、维护会话切换状态与 `S3Server`（5000 ms）保活、监督 `P2`/`P2*` 并自动代发 `7F xx 78`（RCRRP）、管理安全访问失败延时惩罚；**不解析 DID/RID 语义**。
2. **DSD（诊断服务分发层）**：管门禁与派单——查 `DcmDsdServiceTable` 检查 SID 与子功能存在性、SID/子功能级会话支持与安全门禁、生成对应 NRC，并分发给 DSP；**不查 DID/RID 数据源**。
3. **DSP（诊断服务处理层）**：管业务实现——执行 `22/2E/31/19/14/10/27` 具体服务逻辑，查 `DcmDspDid` / `DcmDspRoutine` 表校验 DID/RID 存在性、DID 会话与安全权限及条件，并支持返回 `DCM_E_PENDING` 异步等待；**不管底层 PduR 缓冲与定时器**。

</details>

**Q2：一个 `22 F1 90` 请求若返回 NRC `0x7F`、`0x31`、`0x33`，分别产生在哪一层？规范里的 `0x7E` 和 `0x7F` 有何区别？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **跨层归属**：
   - **`0x7F`** 产生在 **DSD 层**：表示 `0x22` 整个服务在当前激活会话中被禁止；
   - **`0x31`** 产生在 **DSP 层**（`DcmDspDid` 查表）：表示 `0xF190` 未配置，或该 DID 在当前会话不可读；
   - **`0x33`** 可在 **DSD（若配置了 SID 级安全）** 或 **DSP（`DcmDspDid` 级安全）** 产生：表示安全等级未解锁或不足。
2. **`0x7E` 与 `0x7F` 区别**：`0x7F` 是**整个服务**在当前会话不支持（其他会话支持）；`0x7E` 是**子功能**在当前会话不支持（其他会话支持；全会话均不支持则分别回 `0x11` 和 `0x12`）。因 `0x22` 协议规定无子功能字节，所以 `0x22` 永远不会返回 `0x7E`。

</details>

**Q3：为什么 Dcm 必须是周期轮询模型？`P2` 响应精度与 `Dcm_MainFunction()` 周期是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **为什么轮询**：AUTOSAR 服务层模块约定不创建私有阻塞任务，统一由 OS 周期调度 `Dcm_MainFunction()` 推进内部状态机，以此降低内存栈开销并保持与同栈模块（CanTp/NvM/Dem）协作时的确定性。
2. **`P2` 精度关系**：DSL 内部定时器和状态切换均在 `Dcm_MainFunction()` 中推进，时间分辨率等于主函数周期（典型 `5～10 ms`）。因此实际响应时间 = 理论配置值向上取整对齐到 `MainFunction` 周期网格 + OS 任务调度抖动。配置时应保证 `DcmMainFunctionPeriod` 与实际 OS 任务周期严格一致，且 `P2ServerMax ≥ 2 × MainFunctionPeriod`。

</details>

**Q4：在 DSP 处理函数里直接 `while` 死等 Flash/NvM 写入会怎样？正确的 `DCM_E_PENDING` 协作流程是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **死等后果**：`Dcm_MainFunction()` 被卡死，OS 同/低优先级任务饿死、硬件看门狗可能复位，且 DSL 失去了调度机会无法发出 `7F xx 78`，诊断仪直接 `P2` 超时报错。
2. **正确流程**：首次调用（`OpStatus = DCM_INITIAL`）触发非阻塞异步请求后立即返回 `DCM_E_PENDING`；此后每个主函数周期 Dcm 携带 `DCM_PENDING` 再次查询状态；若接近 `P2ServerMax` 仍未结束，DSL 自动先回 `7F <SID> 78` 切入 `P2*` 扩展窗口；直到异步任务彻底完成（`NVM_REQ_OK`）再返回 `E_OK`，由 DSL 发送正响应。

</details>

**Q5：按照 ISO 14229-2 与 AUTOSAR `[SWS_Dcm_00141]`，在扩展会话下执行一次耗时 3 秒（期间发了多次 `7F xx 78`）的例程，期间 `S3Server`（5000 ms）会超时吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**不会超时**。依据 ISO 14229-2 与 `[SWS_Dcm_00141]`，当 Dcm 在 `StartOfReception` 开始接收任何诊断请求时，`S3Server` 定时器立即停止；在整个请求处理以及 DSL 发送 `0x78` RCRRP 挂起期间 `S3Server` 都处于停止状态；直到最终响应（正响应或非 `0x78` 负响应）发送完成触发 `TxConfirmation` 时，`S3Server` 才重新装填 `5000 ms` 开始倒计时。

</details>

---

## 八、延伸

- [02-DID路由](02-DID路由.md)：DSP 里最大的一摊——DID 到数据源的三通道映射；
- [03-会话与安全配置](03-会话与安全配置.md)：会话表/安全表逐项展开与 S3/P2/P2* 时序；
- [从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)：三层图在整个诊断链路里的位置；
- [01-CanTp分段15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)：DSL 收发缓冲的"另一头"——多帧搬运工；
- [通讯服务栈](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/README.md)：Dcm 在服务栈里与 PduR/Com 的邻居关系。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
