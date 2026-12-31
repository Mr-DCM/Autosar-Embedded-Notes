# 02-PduR

> 一句话定位：栈内的邮政分拣中心——一张静态路由表决定每个 PDU 从哪来、到哪去，自己不产生也不修改数据；Com/CanTp/Dcm/CanIf 之间所有转接都查它，配漏一行就单向断流。
> 等级：L2 ｜ 前置：[01-Com](01-Com.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 如果说 `Com` 是把零散信号装进纸箱的打包车间，**`PduR` 就是整座通信栈里"只看快递单号、绝不拆箱看货"的铁路道岔枢纽**：在常规直通链路（`Com ↔ CanIf`）上，它不 `memcpy` 载荷数据，而是拿着 `SourcePduId` 做一次 **`O(1)` 静态数组查表**，把 `const PduInfoType *` 指针**零拷贝**甩给下一跳！
> 但排障时必须先避开第一大盲区：**诊断 Rx 帧从总线进 `CanIf` 后会直接调 `CanTp_RxIndication`，绕过 `PduR` 后再由 `CanTp` 送回 `PduR` 转给 `Dcm`**——千万别在配置表里傻找 `CanIf → PduR → CanTp` 路由！

---

## 一、先建工程直觉：为什么所有 PDU 都要过一次 `PduR`？

很多刚接触 AUTOSAR 通信栈的工程师会疑惑：如果我的 ECU 只有一路 CAN、只有一个 `Com` 和一个 `CanIf`，中间夹一层什么都不算、不改数据的 `PduR` 岂不是脱裤子放屁？

**恰恰相反，正是 `PduR` 把"谁发数据"与"走哪条路"彻底解耦，才让车规软件架构在多总线时代不至于爆炸**：
1. **总线无关性（统一收口）**：`Com` 与 `Dcm` 永远不知道自己底下接的是 CAN、CAN FD、LIN 还是 Ethernet/DoIP——底层换总线时，上层模块纹丝不动，只改 `PduR` 路由表与下层接口。
2. **零拷贝的 `O(1)` 静态路由**：在标准通信接口（IF）直通路径上，`PduR` 依靠编译期生成的一维数组索引查表，把源缓冲区的 `PduInfoType` 指针（含 `SduDataPtr` 与 `SduLength`）**零拷贝透传**到目标模块，时间确定性极高。
3. **天然支持 1 对 N 组播与跨网段网关**：把一帧网关报文从 CAN1 原样搬到 CAN2（IF-to-IF / TP-to-TP）、或者把一条诊断通道同时挂接 CAN 与 DoIP，只需在路由表里加行，无需写一行业务搬运代码。

先用一张全景图钉死 `PduR` 在通讯栈中承上启下的十字路口位置：

![PduR 路由全景：查表转发，不管内容](../../_assets/svg/通讯服务栈-02-PduR-01.svg)

记住这句话：**`PduR` 只做三件事——收、查表、发**。无论是下行的 `Transmit`、上行的 `RxIndication`，还是发送完成后的反向 `TxConfirmation` 与拉取数据的 `TriggerTransmit`，全都是查表换个目标句柄继续转发。

---

## 二、两条核心路径与四类路由模式全拆解

### 1. IF 直通路径 vs TP 传输路径（最易混淆的入口边界）

> [!IMPORTANT]
> **必须印在脑子里的架构分界线（SWS_PduR 核心事实）**：
> - **普通信号报文（IF 路径）**：`CanIf_RxIndication()` 携带源句柄调 **`PduR_CanIfRxIndication()`** → `PduR` 查表调 `Com_RxIndication()`（或 `IpduM_RxIndication`、跨网段 `CanIf_Transmit`）。
> - **诊断多帧等 TP 报文（TP 路径）**：在 `CanIf` 与 `CanTp` 之间**不经过 `PduR`**！`CanIf` 识别为诊断/TP 报文后**直接调用 `CanTp_RxIndication()`**；随后才由 `CanTp` 通过 `PduR_CanTpStartOfReception()` / `PduR_CanTpCopyRxData()` / `PduR_CanTpRxIndication()` 进入 `PduR`，再被路由给 `Dcm`（或另一路 TP 模块做多帧网关）。

下面两张工程实例图直观对照了普通 `Com` 通路与 `CanTp + PduR + CDD` 多帧通路在架构与跨 CAN1/CAN2 诊断网关中的实际走线：

![多帧应用报文路由配置实例：普通 Com 通路与 CanTp + CDD 通路的收发对照](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch03-12.svg)

> 图：对比普通单帧报文经 Com 打包/解包与多帧应用报文经 CanTp 分段+CDD 路由的 PduR 分拣差异（来源：[《AutoSAR CP开发学习资料》第3章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-3-章-CAN-通信栈配置)）

![双 CAN 多帧诊断报文路由拓扑架构（Tester ↔ Main Node ↔ Sub Node）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-1.png)

> 图：展示跨 CAN1/CAN2 网关场景中经 CanTp+PduR+CDD 透传多帧诊断请求、回 NRC 0x78 及回传响应的拓扑全貌（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

### 2. 静态路由表长什么样？（配置走查示例）

每条路由本质上是一个 **`PduRDestPdu`** 配置：由 `PduRDestPduId`（目标侧句柄，工具编译期自动编号）、`PduRSourcePduRef`（源 PDU 引用）和 `PduRDestPduRef`（目标 PDU 引用）组成：

| Source（谁给的 `PduRSourcePduRef`） | Dest（发给谁 `PduRDestPduRef`） | 路径类型与说明 |
|---|---|---|
| `ComTxPdu_EngData` | `CanIfTxPdu_EngData` | 信号报文下行：`Com → PduR → CanIf`（**零拷贝直通**） |
| `CanTpRxPdu_UDS` | `DcmRxPdu_UDS` | 诊断多帧上行：`CanTp → PduR → Dcm`（流式拷贝进 Dcm 缓冲） |
| `DcmTxPdu_UDS` | `CanTpTxPdu_UDS` | 诊断响应下行：`Dcm → PduR → CanTp`（由 `CanTp` 分段拉取发送） |
| `CanIfRxPdu_GW` | `CanIfTxPdu_GW`（另一路 CAN） | IF PDU 网关：跨网段整包搬运（不经 `Com`） |

### 3. 四大转发模式对比：零拷贝直通、TP、PDU 网关与信号网关

| 对比维度 | IF 零拷贝直通（`Com ↔ CanIf`） | TP 协同（`Dcm ↔ CanTp`） | PDU 网关（`CanIf ↔ CanIf` / `TP ↔ TP`） | 信号网关（`SigGW` / `RTE`） |
|---|---|---|---|---|
| **是否经过 `Com` 解包** | 上层为 `Com` 时经过 | 不经过 `Com` | **不经过 `Com`**（整包搬运） | **必须经过 `Com` 拆包重组** |
| **数据拷贝与 RAM 开销** | **零拷贝**（仅传递 `PduInfoType *` 指针） | 目标缓冲拷贝（`CopyRxData`/`CopyTxData`） | IF 可直通或配 FIFO 缓冲；TP 支持 **on-the-fly** 阈值流转 | 高（拆散到信号缓冲区再按新布局重打包） |
| **跨网段改布局能力** | 不改 | 仅传输层分段/重组 | 不改 PDU 内部信号布局（可换目标 `CanId`） | **可任意重排不同 ID 间的信号位置** |
| **典型延迟与适用场景** | 极低（微秒级查表），常规周期/事件信号 | 毫秒级多帧握手，UDS 诊断 / 刷写 | 极低～中等，整车网关透传与跨总线诊断路由 | 较高（依赖 `Com` 周期），异构矩阵信号翻译 |

**两个深度工程要点**：
1. **TP 网关的 on-the-fly 转发**：跨总线转发诊断大包（例如 4 KB 刷写数据）时，配置 **`PduRTpThreshold`** 后，`PduR` 不必等整包收完占满 4 KB RAM，只需缓冲够阈值字节就立即启动目标侧 `CanTp_Transmit`，实现边收边发的低 RAM 流水线转发；未开 on-the-fly 则需按最大诊断长度预留缓存。
2. **`PDUR_DIRECT` vs `PDUR_TRIGGERTRANSMIT` 与反向确认链**：正常 CAN 发送走 `DIRECT`（上层带数据指针往下送）；而像 **LIN 主节点调度（`LinIf`）或 CAN NM 携带业务 UserData** 时，下层要在硬件真正发送时刻才来拉取最新数据，此时需走 `PDUR_TRIGGERTRANSMIT`（`CanNm → PduR_CanNmTriggerTransmit → Com_TriggerTransmit`）。同时，无论哪种路径，**`TxConfirmation` 反向链（`CanIf_TxConfirmation → PduR_CanIfTxConfirmation → Com_TxConfirmation`）** 都是闭环基础！

![LinRouteHdlr 跨路 LIN 路由的函数调用链（RxIndication / TriggerTransmit / TxConfirmation）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-15.svg)

> 图：实证 PduR 在非 Com 通路中如何通过 Routing Path 串联 LinIf_RxIndication、TriggerTransmit 与 TxConfirmation 三个方向（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

---

## 三、配置层工程落位与关键开关

下面三张工程截图展示了最常漏配的三处配置：`PduRBswModules` 中上层模块能力使能（`TriggerTransmit` / `Transport Protocol` / `Upper Module`）以及目标侧 `PduRDestPduDataProvision` 模式选择：

![PduRBswModules 中 Com 使能 Triggertransmit 开关](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-47.png)

> 图：演示 NM User Data 触发式填充链（CanNm→PduR_CanNmTriggerTransmit→Com_TriggerTransmit）所需的 PduR 上层模块能力开关（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![PduRDestPdu 配置 TX NM 触发式路由（PDUR_TRIGGERTRANSMIT）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-48.png)

> 图：展示 Dest Pdu Data Provision 设为 PDUR_TRIGGERTRANSMIT 及使能 Transmission Confirmation 的工程配置（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![PduRBswModules 注册 Cdd 模块：必选 Transport Protocol 与 Upper Module](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-20.png)

> 图：将自定义 CDD 接入 TP 路由时，必须在 PduRBswModules 同时勾选 Transport Protocol 与 Upper Module（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

下表总结 `PduR` 配置插件中最关键的 6 类参数与审查要点：

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `PduRDestPduId` | 目标侧句柄（编译期表索引） | 工具自动生成 | 手写硬编码常量，增删 PDU 重排后全错位 |
| `PduRSourcePduRef` | 源 PDU 引用 | `Com` / `CanTp` / `Dcm` / `CanIf` 的 PDU | 源引用漏配→报文走到 `PduR` 被静默丢弃 |
| `PduRDestPduRef` | 目标 PDU 引用 | `CanIf` / `LinIf` / `Com` / `Dcm` 的 PDU | 绑错网段→报文发去另一路 CAN 引发仲裁冲突 |
| `PduRDestPduDataProvision` | 转发触发模式（`PDUR_DIRECT` / `PDUR_TRIGGERTRANSMIT`） | 常规 `DIRECT`；LIN / NM UserData 用 `TRIGGERTRANSMIT` | `PduRBswModules` 未开对应模块 `TriggerTransmit` 开关导致配置报错 |
| `PduRTpThreshold` / TP 缓冲池 | on-the-fly 转发启动阈值与路由 FIFO 缓冲 | 按 TP 多帧窗口长度设置 | 网关未开缓冲或阈值配错→多帧传输断流卡死 |
| `PduRConfigurationId` | 路由表配置版本号（用于 Post-Build 校验） | 随基线递增 | Post-Build 刷写时与其它模块配置版本不匹配 |

> [!WARNING]
> **新增 PDU 必查 Handle Id 重排与冲突（`ch16-62.png`）**：
> `ComIPdu` 拿到的 Tx PDU 句柄本质上是 `PduR` 生成表里的序号下标。每当在矩阵里增删一帧 PDU（或接入 `CddPduRUpperLayerTxPdu`），生成器可能重新编号整张路由表！**任何手写的 `switch-case` 或魔数 ID 常量都会导致"张冠李戴把 A 报文发成 B 报文"**。工程中必须全量使用工具生成的宏名（Symbolic Name），并在增删节点后核对 Handle Id 唯一性：

![CddPduRUpperLayerTxPdu 手动调整 PduR Upper Layer Handle Id](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-62.png)

> 图：实证新增 Tx PDU 时必须手动核对并调整 Handle Id，防止与已有上层 TxPdu 冲突导致路由错包（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

---

## 四、四步渐进式剖析（从断流踩坑到零拷贝与 TP 流式路由）

通过四段生成级/回调级代码轨迹，直观对比错误用法与 `PduR` 内部的真实运行机制：

```c
#include "PduR.h"
#include "PduR_Com.h"
#include "PduR_CanIf.h"
#include "PduR_CanTp.h"

/* ============================================================================
 * 第 1 步（反面教材）：硬编码数字 ID + 无意义的中间字节拷贝
 * ============================================================================ */
Std_ReturnType BadWrapper_ForwardToCan(const PduInfoType *srcPdu)
{
    uint8 tempBuf[64];
    PduInfoType copyPdu;

    /* 错 1：白白浪费 CPU 和栈做 memcpy，破坏 PduR 零拷贝优势 */
    for (PduLengthType i = 0u; i < srcPdu->SduLength; i++) {
        tempBuf[i] = srcPdu->SduDataPtr[i];
    }
    copyPdu.SduDataPtr = tempBuf;
    copyPdu.SduLength  = srcPdu->SduLength;

    /* 错 2：写死数字 ID 3u！下次有人删了一帧报文，3u 就发成了完全不相干的报文 */
    return PduR_ComTransmit(3u, &copyPdu);
}

/* ============================================================================
 * 第 2 步（标准 IF 零拷贝双向链）：O(1) 静态查表 + 指针透传 + 反向 TxConfirmation
 * ============================================================================ */
/* 下行发送：Com_MainFunctionTx -> PduR_ComTransmit -> CanIf_Transmit */
Std_ReturnType PduR_ComTransmit_TraceDemo(const PduInfoType *PduInfoPtr)
{
    /* 1. 全程使用工具生成的 Symbolic Name（PduRConf_...），严禁手写裸数字 */
    const PduIdType srcId = PduRConf_PduRSrcPdu_ComTxPdu_EngData;

    /* 2. PduR 内部本质：O(1) 查静态路由表 PduR_RoutingTxTable[srcId] 拿到目标模块函数与目标句柄，
     *    直接把 PduInfoPtr 原封不动透传给 CanIf_Transmit（零拷贝！不拆包！） */
    return PduR_ComTransmit(srcId, PduInfoPtr);
}

/* 上行确认：Can Tx 中断 -> CanIf_TxConfirmation -> PduR_CanIfTxConfirmation -> Com_TxConfirmation */
void PduR_CanIfTxConfirmation_TraceDemo(PduIdType RxTxPduId, Std_ReturnType result)
{
    /* 反向路由同样靠表驱动：若此确认路由断掉，Com 的 DIRECT 重发计数与 MDT 将永久停摆！ */
    (void)RxTxPduId;
    (void)result;
}

/* ============================================================================
 * 第 3 步（诊断 TP 多帧 4 步流式握手）：CanIf 直连 CanTp 后经 PduR 灌入 Dcm
 * ============================================================================ */
/* 注意顺序：CanIf -> CanTp_RxIndication（不经过 PduR！）-> CanTp 调下面三个 PduR 接口送进 Dcm： */
void TpRx_FlowDemo(const PduInfoType *firstFrameInfo, const PduInfoType *cfInfo, PduLengthType totalLen)
{
    PduLengthType availBuf = 0u;
    const PduIdType tpRxId = PduRConf_PduRSrcPdu_CanTpRxPdu_UdsPhys;

    /* 3.1 首帧/单帧到达，询问目标模块（Dcm）是否有足够缓冲接收 totalLen 字节 */
    if (PduR_CanTpStartOfReception(tpRxId, firstFrameInfo, totalLen, &availBuf) == BUFREQ_OK) {
        /* 3.2 逐帧拷贝连续帧（CF）有效载荷进 Dcm（PduR 查表映射到 Dcm_CopyRxData） */
        if (PduR_CanTpCopyRxData(tpRxId, cfInfo, &availBuf) == BUFREQ_OK) {
            /* 3.3 整包收齐，通知 Dcm 解析 UDS SID（映射到 Dcm_RxIndication） */
            PduR_CanTpRxIndication(tpRxId, E_OK);
        } else {
            PduR_CanTpRxIndication(tpRxId, E_NOT_OK);
        }
    }
}

/* ============================================================================
 * 第 4 步（TriggerTransmit 按需拉取模式）：硬件临发一刻才从 Com 抓最新字节
 * ============================================================================ */
Std_ReturnType NmOrLin_TriggerPullDemo(PduInfoType *txHardwareBuf)
{
    /* 例如 CanNm 发送携带用户数据的 NM 帧，PduRDestPduDataProvision 配为 PDUR_TRIGGERTRANSMIT：
     * CanNm -> PduR_CanNmTriggerTransmit() -> PduR 查表调 Com_TriggerTransmit() 现填 txHardwareBuf */
    return PduR_CanNmTriggerTransmit(PduRConf_PduRSrcPdu_CanNmUserData, txHardwareBuf);
}
```

> [!CAUTION]
> **一条漏配就能让整车厂路试抛锚的两大硬坑**：
> 1. **`TxConfirmation` 反向链没接通**：只配了 `Com → CanIf` 下行发送，却忘了打开 `CanIfTxPduConfirmation` 或漏配确认路由——结果普通周期帧貌似正常，但 `Com` 只要用 `DIRECT` 事件触发，发完第一帧后重发计数与 `MDT` 状态机就再也不释放，**后续所有状态突变报文全部哑火**！
> 2. **网关目标 `CanIfTxPduCfg` 错绑**：网关转发目标帧的 CanId 由 `PduRDestPduRef` 指向的下游 `CanIfTxPduCfg` 决定，一旦错绑到目的网段已有报文的 `CanIfTxPduCfg` 上，就会在总线引发严重 ID 仲裁冲突或数据串台。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 单向断流、编译零报错** | 路由表漏配该 PDU 的 `PduRDestPdu`；运行时 `PduR` 直接静默丢弃（仅开 `DevErrorDetect` 时报 DET），出现"Com 发了总线无帧"或"总线有帧应用收不到" | 用通讯矩阵工具自动生成路由表，生成后全局检索每个新增 PDU 的源/目标双向引用 |
| **2. 误配 `CanIf → PduR → CanTp` Rx 路径** | 把诊断帧入口当成普通 IF 帧去配 `PduR` 路由，找不到匹配项或冲突 | 牢记 SWS 规范：**`CanIf` 直接调 `CanTp_RxIndication`**；`PduR` 管的是 `CanTp ↔ Dcm` 或 `TP ↔ TP` |
| **3. 跨网段网关诊断多帧卡死** | TP 网关未配流控缓冲或 `PduRTpThreshold` / 目标侧 `CanTp` `N_BS`/`N_CR` 超时不匹配，单帧通但多帧卡在半途 | 核对网关路由 FIFO 缓冲容量、`PduRTpThreshold` 与两侧 `CanTp` 流控定时参数 |
| **4. `TxConfirmation` 断链导致事件报文停发** | `CanIf` 发送确认开关未使能或反向确认路由缺失，`Com` `DIRECT` 触发发一帧后永久卡死 | 抓 `Com_TxConfirmation` 断点自检全链路反向回调（见 [06-CanIf-LinIf](06-CanIf-LinIf.md)） |
| **5. 删改 PDU 后全车 ID 错位** | 手写数字常量当 `PduIdType` 传入，工程增删一帧后表下标全体顺移，发帧张冠李戴 | 严格使用工具生成的 `PduRConf_*` Symbolic Name 宏，禁止一切魔数常量 |
| **6. 开启 `TRIGGERTRANSMIT` 却忘开模块能力开关** | 只在 `PduRDestPdu` 选了 `PDUR_TRIGGERTRANSMIT`，漏勾 `PduRBswModules` 里的上层 `TriggerTransmit` 开关，生成或运行直接失效 | 在 `PduRBswModules` 与 `PduRDestPdu` 两处成对使能（参见 `ch06-47.png` 与 `ch06-48.png`） |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：为什么 AUTOSAR 里所有通信 PDU 都必须经过 `PduR`，哪怕车上只有一条 CAN 总线？**

<details>
<summary>点击展开参考答案与解析</summary>

核心价值是**统一收口与总线解耦**：① `Com`/`Dcm` 不需要绑定底层是 CAN、LIN 还是 DoIP/以太网，将来换总线或增设新网段时，上层模块配置与代码不动，只改 `PduR` 路由表与下层驱动；② 天然内建 1 对 N 组播（如报文镜像）与跨网段网关转发能力；③ 整车通信流向集中在静态路由表里，工具可全自动生成并在 Diff 中一图审全所有拓扑。

</details>

**Q2：当 `CanIf` 收到一帧报文后，IF 报文与 TP 诊断报文走过 `PduR` 的路径有何本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

必须严格区分两条链路：
1. **普通 IF 报文（如周期应用报文）**：`CanIf_RxIndication()` 携带源 `PduId` 调用 `PduR_CanIfRxIndication()` → `PduR` 查询静态路由表得一个或多个目标 → 逐个调用目标接口（如 `Com_RxIndication()`、`IpduM_RxIndication()`，或直接转发到另一网段的 `CanIf_Transmit()`）。
2. **诊断等 TP 多帧报文（ISO 15765-2）**：`CanIf` 识别出是 TP 报文后**直接调用 `CanTp_RxIndication()`（此边界不经过 `PduR`！）**；然后由 `CanTp` 处理流控与分段重组，通过 `PduR_CanTpStartOfReception()`、`PduR_CanTpCopyRxData()` 和 `PduR_CanTpRxIndication()` 上报 `PduR`，再由 `PduR` 路由交给 `Dcm`（或转发给网关另一侧 TP 模块）。

</details>

**Q3：PDU 网关（`PduR`）和信号网关（`SigGW` / `Com`）有什么区别？什么场景下必须上信号网关？**

<details>
<summary>点击展开参考答案与解析</summary>

- **PDU 网关**：工作在 `PduR` 层，以完整 PDU 为粒度在网段间整包搬运（支持 `CanIf ↔ CanIf` 透传或 `TP ↔ TP` on-the-fly 转发），**不经过 `Com` 解包也不改变内部信号 bit 布局**（仅在目的网段换用新的 `CanId`），延迟最低、CPU/RAM 开销最小；
- **信号网关**：必须经 `Com` 拆包还原为物理信号，再经 `SigGW` / RTE 路由规则重新打包进另一网段任意布局的目标报文中，开销大但**当源网段与目标网段的通讯矩阵完全不对齐（需要把 A 帧的信号 1 和 B 帧的信号 2 拼成 C 帧）时，只能用信号网关**。

</details>

**Q4：为什么发送完成回调 `TxConfirmation` 也要绕一圈经过 `PduR`？如果断了会怎样？**

<details>
<summary>点击展开参考答案与解析</summary>

因为底层 `CanIf` 只认识自己配置的 `CanIfTxPduCfg` 句柄，不知道这帧是谁发的（是 `Com`、`Dcm` 还是另一路网关转发来的）。因此必须由 `CanIf_TxConfirmation()` 调 `PduR_CanIfTxConfirmation()`，查反向路由表把句柄映射回源模块再调 `Com_TxConfirmation()`（或 `CanNm_TxConfirmation()`）。如果确认链断掉，`Com` 的 `DIRECT` 模式重发计数与 `MDT` 计时器无法闭合，会导致事件报文"发一次就彻底哑火"。

</details>

**Q5：`PduR` 在常规 IF 路径如何实现"零拷贝"？它与 `PDUR_TRIGGERTRANSMIT` 模式有何不同？**

<details>
<summary>点击展开参考答案与解析</summary>

- **IF 零拷贝原理**：在 `Com → PduR → CanIf` 路径（`PduRDestPduDataProvision = PDUR_DIRECT`）中，`Com` 拥有 I-PDU 字节缓冲区，调用 `PduR_ComTransmit(id, &pduInfo)` 时只传入 `PduInfoType` 指针（包含 `SduDataPtr` 和 `SduLength`）；`PduR` 查表替换成目标 `DestPduId` 后**直接把同一个指针传给 `CanIf_Transmit()`**，全程零字节拷贝。
- **`PDUR_TRIGGERTRANSMIT` 模式**：适用于发送时机由下层硬件调度决定（如 `LinIf` 调度表或 `CanNm` 定时发帧）的场景。此时上层不主动推送数据，而是等到下层发帧前夕主动回调 `PduR_<Lo>TriggerTransmit(id, &hwBuf)`，再由 `PduR` 路由到 `Com_TriggerTransmit()` 将最新信号现拷贝进 `hwBuf->SduDataPtr`。

</details>

---

## 七、延伸

- [01-Com](01-Com.md)：路由表上游的信号世界；
- [06-CanIf-LinIf](06-CanIf-LinIf.md)：路由表下游的接口层与确认链；
- [CanTp 分段 15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)：TP 转发涉及的分段与流控语义；
- [CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)：PduR 之后到硬件的最后一跳；
- [分层架构](../../1-L1基础/架构总览/01-分层架构.md)：为什么中间要留一层"纯转发"。
