# 06-CanIf-LinIf

> 一句话定位：通讯栈的"硬件抽象收口层"——把 CanDrv/LinDrv 的多控制器、多硬件对象差异抹平，向上提供统一的 PDU 收发与确认接口；Hoh/Hth 映射、Tx Confirmation 断链这类"配置即死活"的问题都发生在这一层。
> 等级：L2 ｜ 前置：[01-Com](01-Com.md)、[CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)

## 原理

### CanIf 在栈中的位置与收发流

![CanIf 收发流总览](../../_assets/svg/通讯服务栈-06-CanIf-LinIf-01.svg)

![发送流 + Tx Confirmation 链（三段式）](../../_assets/svg/通讯服务栈-06-CanIf-LinIf-02.svg)

接收流是镜像：CanDrv 收到帧（中断）→ `CanIf_RxIndication(Mailbox, PduInfoPtr)`（R4.0～R4.2 为 `(Hrh, CanId, CanDlc, CanSduPtr)`）→ CanIf 按 CanId 查 `CanIfRxPduCfg` 得 RxPduId → `PduR_CanIfRxIndication` → `Com_RxIndication`。

### HOH / Hth / Hrh：与 CanDrv 契约的衔接

CanDrv 暴露的是**硬件对象**（HOH，对应硬件邮箱组），CanIf 用 Hth（发送句柄）/Hrh（接收句柄）引用它们——这正是 [CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md) 里"驱动层认句柄不认语义"的落点。CanIf 维护两级映射：

- **发送**：`SwTxPduId（Com/PduR 视角）→ Hth + CanId + DLC`（CanIfTxPduCfg）
- **接收**：`CanId（+Hrh）→ SwRxPduId`（CanIfRxPduCfg），软件过滤在 HOH 硬件滤波之后再兜一层

![CAN报文接收链路与两级滤波分工](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch01-6.svg)

> 图：拆解 Can（MCAL）HRH 硬件滤波与 CanIf 软件滤波的两级分工，并附两级滤波排查口诀（来源：[《AutoSAR CP开发学习资料》第1章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-1-章-AUTOSAR-架构与开发环境总览)）

### CanIf 与控制器/收发器的对应

每个 CanIfCtrlCfg 条目把一个"逻辑控制器"钉死三方：CanDrv 的 CtrlId（驱动实例）、可选的 CanTrcv 通道（经 CanTrcvRef，详见 [07-CanTrcv](07-CanTrcv.md)）、以及该控制器上的 HOH 集合。CanSM 的模式操作（SetControllerMode/SetPduMode）经 CanIf 落到对应驱动；唤醒检查由 `EcuM_CheckWakeup` → `CanIf_CheckWakeup` → CanTrcv/CanDrv 上报 `EcuM_SetWakeupEvent`，经 `EcuM_StartWakeupSources` 启动链路后，按 AUTOSAR SWS 标准由 `CanIf_RxIndication` 记录有效报文并配合 `EcuM_CheckValidation` → `CanIf_CheckValidation` 完成验证（在 Vector MICROSAR 实现中，接收侧由内部函数 `CanIf_HlIndication` 承接并置位验证标志）（依据：项目手册第6章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）。

![CanIfCtrlCfg关联CanTrcv引用配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-20.png)

> 图：DaVinci 中 CanIfCtrlCfg 的 Controller Transceiver Cfg Ref 引用配置，漏配将导致唤醒源启停控制失效（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

### LinIf：同一岗位在 LIN 侧的形态

LinIf 收口 LinDrv，但多了**主机侧调度职责**：按 LinSM 请求的调度表逐槽发帧头、收集从机应答上抛（详见 [04-LinSM](04-LinSM.md)）；从机节点上 LinIf 则只做"应答帧头"。发送/确认/指示三段式与 CanIf 同构（LinIf_Transmit/LinIf_TxConfirmation/LinIf_RxIndication），上层同样经 PduR 对接 Com/LinTp。

![LinIf无条件帧与诊断报文收发总图](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-24.svg)

> 图：全景对照 LinIf 接收四分支（无条件帧/0x3C休眠指令/B服务/UDS诊断）与发送两分支及 TriggerTransmit 现取机制（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

## 详解

**发送满邮箱返回 `CAN_BUSY` 与可选 Tx 缓冲**：依据 `[SWS_Can_00214]`，底层硬件邮箱满时 `Can_Write` 返回的是 **`CAN_BUSY`**（而非 `E_NOT_OK`）。`CanIf` 行为取决于配置项 **`CanIfPublicTxBuffering`**：默认关闭时，`CanIf` 作为"直通门"直接将 `CAN_BUSY` 转为 `E_NOT_OK` 返回给上层，把重试/节流交给 Com（MDT/重发）或 CanTp（STmin）；若开启 `CanIfPublicTxBuffering` 并配置了 `CanIfBufferCfg`（常用于 BasicCAN 共享 HTH 场景），`CanIf` 会在收到 `CAN_BUSY` 时将 PDU 暂存进发送缓冲并向上返回 `E_OK`，待后续 `CanIf_TxConfirmation` 到来时再刷出（仅当缓冲关闭或已满无法入队时才返回 `E_NOT_OK`）。把"发送失败=CanIf 有 bug"的直觉丢掉，先查缓冲开关与上层是否处理了 `E_NOT_OK`。

| 场景 | `Can_Write` 返回值 | `CanIfPublicTxBuffering = FALSE` | `CanIfPublicTxBuffering = TRUE` |
|---|---|---|---|
| 硬件邮箱空闲 | `CAN_OK` | `CanIf_Transmit` 返回 `E_OK` | `CanIf_Transmit` 返回 `E_OK` |
| 硬件邮箱满 | `CAN_BUSY` | 直返 `E_NOT_OK`（交 Com/CanTp 重试） | 暂存 `CanIfBufferCfg` 返 `E_OK`（缓冲满才返 `E_NOT_OK`） |
| 通道 `TX_OFFLINE` | 未调用驱动 | 直接拒绝并返回 `E_NOT_OK` | 直接拒绝并返回 `E_NOT_OK` |

> [!WARNING]
> **切勿混淆两层返回值契约**：底层 `Can_Write` 邮箱满时返回 **`CAN_BUSY`**，但依据 `[SWS_CANIF_00005]`，`CanIf_Transmit` 向上层**绝不返回 `CAN_BUSY`**——关闭 `CanIfPublicTxBuffering`（或缓冲已满）时统一转化为 **`E_NOT_OK`**。

**Confirmation 是资源释放信号**：Com 的发送缓冲要等 Com_TxConfirmation 才认为"这帧真出去了"——确认链断（CanDrv 中断没挂、CanIf 映射缺）表现为：第一帧能发、之后永远发不出（Com 缓冲占死），这是经典排障指纹。

> [!TIP]
> **"只发得出一帧"排障指纹**：首帧成功发出、后续全部卡死，九成是 `TxConfirmation` 链断开。按顺序查三处：`CanDrv` 发送完成中断是否挂接 → `CanIfTxPduUserTxConfirmationUL`（如 `COM`/`CAN_TP`）是否配置 → `PduR` 路由确认回调是否闭合。

**PduMode 是闸门**：`CanIf_SetPduMode(CANIF_TX_OFFLINE)` 时 `CanIf_Transmit` 直接拒绝，控制器可能完全正常——"控制器好的但就是发不出"先查 CanSM 有没有把 Pdu 模式切到 `CANIF_ONLINE`。

**软件 ID 与驱动 ID 是两个世界**：SwTxPduId 是 ECU 配置内的全局编号（生成工具保证 Com/PduR/CanIf 三处一致）；Hoh/Hth 是驱动内部的句柄。两层 ID 任一处错位，现象分别是"数据源错帧"（上层错位）与"写不进邮箱"（驱动错位）。

![CanIf_HlIndication仅NM报文唤醒验证源码](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-28.png)

> 图：Vector MICROSAR 内部函数 CanIf_HlIndication 库源码实证——配置仅 NM 报文验证时，仅当 CANIF_ISCANNMRXPDU 命中才置位 WUVALIDATION_DETECTED（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![PNC增强唤醒验证Callout代码CanIf_CheckValidation_PNC](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-116.png)

> 图：自定义 CanIf_CheckValidation_PNC 在 NM 验证状态之外额外校验 gPNCInNM，防止非本簇 NM 报文误唤醒（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| CanIfCtrlCfg | 控制器三元绑定：CtrlId↔CanDrv 实例↔CanTrcvRef | 每路 CAN 一条 | 三方任一错位→操作落空、指示不来 |
| CanIfHthCfg（HOH 引用+优先级） | 发送硬件对象选择 | 每 HOH 一条 | 引用不存在的驱动 HOH→链接期/运行期错误 |
| CanIfTxPduCfg | SwTxPduId→(CanId, DLC, Hth) | 每发送 PDU 一条 | CanId/DLC 与矩阵不符→总线上帧错 |
| CanIfRxPduCfg | CanId(+Hrh)→SwRxPduId | 每接收 PDU 一条 | CanId 打错一位→静默丢帧 |
| 接收 DLC 检查（长度校验开关） | 实收 DLC<配置是否丢弃 | 按 OEM（常 true） | 关掉→Com 读到未初始化尾字节 |
| `CanIfTxPduUserTxConfirmationUL` / `Name` | 是否及如何上抛 TxConfirmation | `COM` / `CAN_TP` 等 | 漏配→Com 缓冲占死只发一帧 |
| `CanIfCtrlWakeupSupport` / `CanIfTrcvWakeupSupport` | 控制器/收发器唤醒支持与路由 | 有唤醒需求必配 | 漏配→唤醒了但 EcuM 不启动验证 |
| LinIfScheduleTable / LinIfFrame | LIN 调度表与帧定义 | 与 LDF 一致 | 与 LDF 不同步→帧头/槽位错乱 |

![CanIfPublicCfg唤醒验证公共开关配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-18.png)

> 图：DaVinci 中 CanIfPublicCfg 开启 Wakeup Check Validation Support、By NM 与 PN 收发器支持开关（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanIfTrcvDrvCfg关联CanTrcv驱动配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-59.png)

> 图：CanIfTrcvDrvCfg 中绑定 CanTrcvChannel 并勾选 Transceiver Wakeup Support 的驱动分发配置（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanIfDispatchCfg上层回调与PN状态分发配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-101.png)

> 图：CanIfDispatchCfg 中 CanSM 唤醒旗标/PN 可用性及 EcuM_ValidateWakeupEvent 回调分发配置（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanIfTxPduCfg配置与上层TxConfirmation设为CAN_TP](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-8.png)

> 图：CanIfTxPduCfg 实例展示 Tx Pdu Ref 绑定与 Tx Pdu User Tx Confirmation UL 设为 CAN_TP 的关键配置（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

## 易错点与陷阱

1. **Tx Confirmation 链断，只发得出第一帧**：现象是首帧正常、后续 Com 不再发；原因是 CanDrv 发送完成中断未挂或 `CanIfTxPduCfg` 未配 `TxConfirmation` 上层回调；对策：示波/计数确认驱动层完成事件，逐级核对 CanIf→PduR→Com 确认回调挂接。
2. **Hth 引用与驱动 HOH 配置漂移**：现象是 Can_Write 返回错误或帧从另一路 CAN 发出；原因是 CanDrv 侧重配 HOH 后 CanIf 引用没同步；对策：CanIf 与 CanDrv 配置一次生成、diff 必查 HOH 清单（契约细节见 [CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)）。
3. **接收静默丢帧**：现象是某 CanId 永远收不到、其他正常；原因是硬件滤波（HOH 范围）没盖住该 ID 或 CanIfRxPduCfg 的 CanId 写错；对策：用回环/调试钩子在 CanIf_RxIndication 入口计数，先判"驱动没收到"还是"CanIf 没路由"。
4. **PduMode 闸门当硬件故障修**：现象是控制器 STARTED、总线正常、就是发不出；原因是 CanSM 序列里 `CanIf_SetPduMode(CANIF_ONLINE)` 没执行或被 NOCOM 切回 `CANIF_OFFLINE`；对策：查 CanSM 状态机日志，确认 PDU 模式与控制器模式都到位。
5. **DLC 尾巴脏数据**：现象是接收信号偶发跳变到非法值；原因是实收帧比配置短而长度检查关闭，Com 读了未初始化字节；对策：开启接收 DLC 检查，信号层加范围校验（见 [01-Com](01-Com.md) 失效值机制）。
6. **多控制器 ID 体系混用**：把 SwTxPduId 当 Hoh 句柄、或反之，现象是随机帧内容错乱；对策：认死两层命名——上层 PDU ID 配置态全局唯一，驱动句柄只在 CanIf↔CanDrv 边界出现。

> [!CAUTION]
> **接收 DLC 校验关闭的隐蔽风险**：若关闭接收 DLC 长度检查且对端发来短帧，`Com` 会直接读取接收缓冲末尾未初始化的脏字节，引发信号偶发跳变到非法值；量产工程默认开启接收 DLC 检查，并配合 `Com` 信号失效值兜底。

## 面试高频题

**Q1：完整描述一次 CAN 发送链路。**

<details>
<summary>点击展开参考答案与解析</summary>

Com 触发 → PduR 路由 → `CanIf_Transmit(CanTxPduId, PduInfo)`：查 `CanIfTxPduCfg` 得 Hth/CanId/DLC → `Can_Write(Hth, PduInfo)` 写硬件对象（邮箱满时 `Can_Write` 返回 `CAN_BUSY`：若关闭 `CanIfPublicTxBuffering` 则 `CanIf_Transmit` 直返 `E_NOT_OK`；若开启且 `CanIfBufferCfg` 有余量则暂存缓冲待 `TxConfirmation` 后补发）→ 总线发送成功后驱动发完成中断 → `CanIf_TxConfirmation(CanTxPduId)` → `PduR_CanIfTxConfirmation` → `Com_TxConfirmation` 释放缓冲。

</details>

**Q2：CanIf 可以做发送排队吗？为什么很多项目选择关闭？**

<details>
<summary>点击展开参考答案与解析</summary>

AUTOSAR 标准提供可选的 `CanIfPublicTxBuffering`（配 `CanIfBufferCfg`），用于在 BasicCAN 多 PDU 共享 HTH 发生 `CAN_BUSY` 时按配置缓存待发帧并在 `TxConfirmation` 时刷出；但在 FullCAN 或内存受限项目中常关闭直返 `E_NOT_OK`，避免缓冲隐藏上层流量控制语义（Com 的 MDT/重发、CanTp 的 STmin）并节省每 PDU 缓冲 RAM。

</details>

**Q3：Tx Confirmation 断了会怎样？为什么第一帧能发？**

<details>
<summary>点击展开参考答案与解析</summary>

第一帧写入邮箱时 Com 缓冲还没被"确认占用"，发送本身不经确认链；之后 Com 等 Com_TxConfirmation 释放/推进缓冲，确认不来则状态机卡死，表现为只发一帧。排障从驱动完成中断往上层逐级查。

</details>

**Q4：CanIf 和 LinIf 的同与不同？**

<details>
<summary>点击展开参考答案与解析</summary>

同：收发确认三段式、PDU 级抽象、经 PduR 对接上层；不同：LinIf 在主机侧还要执行调度表（逐槽发帧头、管理从机应答），CanIf 则面对多控制器/收发器绑定与硬件滤波路由。

</details>

## 延伸

- [CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)：HOH/Hth 的驱动侧定义；
- [与 CanIf-LinIf 集成](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/03-与CanIf-LinIf集成.md)：驱动与抽象层的集成走查；
- [07-CanTrcv](07-CanTrcv.md)：CtrlCfg 三方绑定中收发器那一环；
- [03-CanSM](03-CanSM.md)：谁在拨 CanIf 的模式闸门；
- [02-PduR](02-PduR.md)：CanIf 之上、Com 之下的路由层。
