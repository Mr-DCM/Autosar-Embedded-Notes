# 02-LinDrv接口契约

> 一句话定位：理清 LinDrv 的帧头/响应两段式世界、LinIf 的调度表确认回调，以及 M2A/A2M 报文方向——LIN 配置岗日常最易含糊的一页账。
> 等级：L2 ｜ 前置：[LIN主从与调度表](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/01-主从与调度表.md)、[MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

## 原理

LIN 是**主机调度型总线**：没有仲裁，主机（通常是网关 ECU）按"调度表"逐槽发帧头，从机只应答。一帧 = **帧头**（Break+Sync+PID，主机发）+ **响应段**（数据+校验，由"发布者"填）。发布者是谁，决定帧的类型：

| 类型 | 直觉 | 谁发帧头 | 谁发数据 |
|---|---|---|---|
| M2A（Master→Slave，主机发布） | 主机广播指令 | 主机 | 主机 |
| A2M（Slave→Master，从机发布） | 主机点名叫号 | 主机 | 被点名的从机 |
| 响应（应答段） | 上表里"数据+校验"那半截 | — | 发布者 |

**帧槽与调度表一句话**：帧槽=时刻表上的一格（本帧帧头+响应+空间的时间），调度表=一格接一格的列车时刻表，主机只按表开车，槽长算错整条线晚点。

![LinIf → LinDrv 发一帧 A2M：帧头发起与状态取回](../../_assets/svg/CanDrv与LinDrv-02-LinDrv接口契约-01.svg)

两段式是理解 LinDrv 的钥匙：**LinDrv 的核心职责是"把帧头发出去 + 把响应段收回来/送出去"**，业务含义（哪个信号、发给谁）全在上层 LinIf/Com。

在 **Slave 从机视角**，帧头由外部 Master 发出，LinDrv 收到 Header 后经 `LinIf_HeaderIndication` 由 LinIf 判定 `Drc`（发响应 / 收响应 / 忽略），再由驱动配置对应硬件动作；若是本节点发布响应，则通过 `TriggerTransmit` 从上层（或诊断 `sendResponseFlag` 门控）现场取数发送：

![LIN Slave 接收三阶段与 Drc 决策](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-22.svg)

> 图：Slave 节点收到 Header 后经 `LinIf_HeaderIndication` 进行 `Drc` 决策（发/收/忽略）并下发寄存器动作的三阶段链路（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

![LIN Slave 发送调用链与 TriggerTransmit 现取机制](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-23.svg)

> 图：Slave 判定 `Drc=TX` 后按诊断（`sendResponseFlag` 门控）或无条件帧（`PduR_LinIfTriggerTransmit` 现取缓冲）完成响应发送与确认（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

> [!TIP]
> **Master 与 Slave 两套交互模型的钥匙**：Master 节点由 `LinIf_MainFunction` 主动推进调度表，调用 `Lin_SendFrame` 发帧头并在下一时隙用 `Lin_GetStatus` 轮询取回状态与 A2M 数据；Slave 节点（AUTOSAR R4.4+）被动等帧头，由中断调用 `LinIf_HeaderIndication` 动态决策 `Drc`（注意：R4.2 枚举叫 `LIN_MASTER_RESPONSE`/`LIN_SLAVE_RESPONSE`/`LIN_SLAVE_TO_SLAVE`，R4.3+ 统一改名为 `LIN_FRAMERESPONSE_TX`/`LIN_FRAMERESPONSE_RX`/`LIN_FRAMERESPONSE_IGNORE`）。

## 双平台硬件单元对照

| 对照项 | TC377（ASCLIN-LIN） | S32K（LPUART-LIN） |
|---|---|---|
| LIN 支持 | ASCLIN LIN 模式，硬件 break 产生/检测 | LPUART LIN 模式（break/wake 支持） |
| 帧头产生 | 硬件序列（break+sync+PID） | break 硬件+帧头组合（部分版本软件拼） |
| 校验和 | 硬件 checksum（classic/enhanced 可选） | 硬件 checksum 支持 |
| 波特率 | 位时序参数拍数 | LPUART 波特率寄存器 |
| 主/从角色 | 硬件均支持 | 均支持 |
| 休眠唤醒 | 睡眠命令帧+硬件唤醒检测 | 同左，配置项分布不同 |

## MCAL 配置要点 / 接口契约

| API/配置 | 方向 | 签名/含义 | 易错点 |
|---|---|---|---|
| Lin_Init | 下行 | `Lin_Init(&Config)` | 波特率容差超限：从机全不应答 |
| Lin_SendFrame | 下行 | `Lin_SendFrame(Channel, &PduInfo)` | 只准备帧头与本机 TX 响应，数据方向看 `Drc` 配置 |
| Lin_GetStatus | 下行 | `Lin_GetStatus(Channel, &Lin_SduPtr)` | Master 模式下通过返回值（`LIN_RX_OK`/`LIN_TX_OK`/`LIN_RX_NO_RESPONSE` 等）取回状态与接收数据指针 |
| Lin_Wakeup / WakeupInternal | 下行 | 发唤醒脉冲 / 仅内部唤醒 | 总线恢复时间不足立即发帧，首帧丢 |
| Lin_GoToSleep | 下行 | 发睡眠命令帧后置内部休眠 | 没等确认就断外设时钟 |
| LinIf_HeaderIndication | 上行（Slave） | 从机收到帧头后请求 `Drc` 决策 | 在中断上下文执行，切忌阻塞 |
| LinIf_RxIndication | 上行（Slave） | 从机收到响应段数据 | 中断上下文，勿长处理 |
| LinIf_TxConfirmation | 上行（Slave） | 从机响应发送完成 | 与 Master `Lin_GetStatus` 轮询模型混淆 |
| LinIf_LinErrorIndication | 上行（Slave） | 从机检测到帧错/无响应超时 | 超时≠总线挂了，可能只是单帧干扰或主机停止发头 |
| LinSM_ScheduleRequestConfirmation | LinIf→LinSM | `LinIf` 调度表切换确认（非 LinDrv 回调） | 误以为由 LinDrv 直接管理调度表 |

## 代码示例

```c
/* Master 模式（AUTOSAR SWS_Lin 标准两段式）：LinIf_MainFunction 先查上一槽状态，再发下一槽帧头 */
void LinIf_MainFunction(void)
{
    uint8 *sduPtr = NULL_PTR;
    Lin_StatusType st = Lin_GetStatus(LIN_CTRL_0, &sduPtr);
    if ((LIN_RX_OK == st) && (sduPtr != NULL_PTR))
    {
        /* 将上一槽收到的 A2M 响应转交 PduR/Com（信号解析在任务层完成） */
        PduInfoType pduInfo = { .SduDataPtr = sduPtr, .SduLength = CurSlotLen };
        PduR_LinIfRxIndication(CurRxPduId, &pduInfo);
    }

    const LinIf_ScheduleTableEntryType *e = &CurTable->Entry[u8SlotIdx];
    Lin_PduType Pdu = { .Pid = e->Pid, .Drc = e->Direction /* R4.2: LIN_MASTER_RESPONSE/SLAVE_RESPONSE; R4.3+: LIN_FRAMERESPONSE_TX/RX */ };
    if (LIN_MASTER_RESPONSE == e->Direction) /* M2A：数据由主机填（R4.3+ 为 LIN_FRAMERESPONSE_TX） */
    {
        Pdu.Dl = e->Length;  Pdu.SduPtr = e->BufPtr;
    }
    (void)Lin_SendFrame(LIN_CTRL_0, &Pdu);  /* 发帧头；A2M 帧等下一槽 Lin_GetStatus 取响应 */
    /* 注：LinDrv 不感知调度表；整表切换确认由 LinIf 通知 LinSM_ScheduleRequestConfirmation */
}
```

> [!WARNING]
> **Checksum 错配与诊断帧特例**：LIN 2.x 普通无条件帧默认使用 **Enhanced Checksum**（校验范围含 PID + 数据），而主从诊断帧 **`0x3C` / `0x3D`** 按规范强制使用 **Classic Checksum**（仅校验数据段）。一旦主从或诊断帧校验类型配反，节点必报校验错或超时无响应。

## 易错点与陷阱

1. **发布者方向配反**：M2A 帧配成"等从机数据"，每槽超时、从机永远沉默；对策：按 LDF 逐帧核对 Direction 与发布节点。
2. **槽长按理想波特率算**：未算 LIN 时钟容差（LIN 2.2A 要求主机 ±0.5%、从机同步前 ±14%/同步后 ±1.5%）与帧空间，帧头迟到挤爆表尾；对策：用 LDF 工具算表，手工改表必须重算总时长。
3. **checksum 类型不一致**：主机 enhanced、从机 classic，帧校验必错被判超时；对策：LIN 2.x 默认 enhanced，老节点逐帧显式声明（注：诊断帧 `0x3C`/`0x3D` 强制 Classic Checksum）。
4. **唤醒后立即发帧**：从机振荡器未稳定（LIN 2.2A 规定从机须在 100 ms 内就绪），首帧无响应误判掉线；对策：唤醒后留总线稳定等待（典型 100 ms）再跑表。
5. **在回调里直接切调度表或改状态**：在中断/回调上下文改调度表状态易引发重入/竞态；对策：回调置标志，切表与调度推进统一在 `LinIf_MainFunction` 完成。
6. **把从机超时当总线故障**：单从机掉线频繁 TimeoutConfirmation，误触发整网重启；对策：超时计数按从机隔离，走各自恢复策略。
7. **休眠后无法被总线唤醒（ISR 覆盖唤醒中断掩码）**：从机在 RX 响应中断里处理完休眠指令（`Lin_GoToSleepInternal` 仅保留 `RXWAKE_SET`）后，若 `Lin_Isr_TxRx_Internal` 尾部未门控休眠态而无条件调用 `Lin_PrepareSlaveForHeaderRx_Internal`，会用 `SLAVE_RX_MASK` 覆盖掉唤醒掩码导致永远唤不醒；对策：在 ISR 尾部的 Header 接收准备前判断通道是否已进休眠态。

![LIN 休眠唤不醒 ISR 覆盖中断掩码根因链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-52.svg)

> 图：`Lin_GoToSleepInternal` 设置 `RXWAKE_SET` 后被 `Lin_Isr_TxRx_Internal` 尾部无条件重写 `INTR_MASK` 覆盖的故障根因链（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

> [!CAUTION]
> **休眠唤醒双防线**：① LIN 2.2A 规定从机唤醒后最长需 **100 ms** 才能就绪应答，主机发完唤醒脉冲后切忌立即跑调度表，否则首帧必丢；② 从机处理完休眠帧并置位 `RXWAKE_SET` 后，ISR 尾部恢复 Header 接收前必须门控休眠状态，严禁覆盖唤醒中断掩码。

## 面试高频题

**Q1：LIN 为什么必须有调度表，而 CAN 不用？**

<details>
<summary>点击展开参考答案与解析</summary>

LIN 是单主机、无仲裁总线，从机绝对禁止主动抢占总线发言，只能在被主机帧头点名的帧槽里应答；谁在什么时候说话全靠调度表确定性编排。CAN 采用 CSMA/CR 非破坏性逐位仲裁，节点随时可竞争总线，因此无需全局时间表。

</details>

**Q2：M2A/A2M 帧在驱动层有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

两者的帧头（Break+Sync+PID）都由主机发出；区别在于响应段发布者：M2A（`LIN_FRAMERESPONSE_TX`）由主机随帧头后立即送出数据+校验；A2M（`LIN_FRAMERESPONSE_RX`）主机只发帧头，随后切为接收态等待被点名从机回传响应段。驱动配置中的 `Drc`（方向）正是对此的声明。

</details>

**Q3：LinDrv 和 LinIf 的分工？**

<details>
<summary>点击展开参考答案与解析</summary>

**帧级 vs 表级**：`LinDrv` 只负责“单帧”的物理收发（产生 Break/Sync/PID、发/收响应段、硬件校验与休眠唤醒脉冲），完全不知道调度表的存在；`LinIf` 负责“整表”管理（调度表推进、切表确认 `LinSM_ScheduleRequestConfirmation`、超时/错帧策略、将帧映射为上下层 PDU）。

</details>

**Q4：Master 模式和 Slave 模式下，LinDrv 与 LinIf 的数据交互方式有什么不同？**

<details>
<summary>点击展开参考答案与解析</summary>

- **Master 模式**：`LinIf_MainFunction` 周期调用 `Lin_SendFrame` 发帧头，并在下一时隙调用 `Lin_GetStatus` 轮询获取上一帧状态（`LIN_RX_OK`/`LIN_TX_OK` 等）与 A2M 接收数据指针；
- **Slave 模式（AUTOSAR R4.4+）**：`LinDrv` 收到帧头或响应后直接在中断上下文回调 `LinIf_HeaderIndication`（询问 `Drc`）、`LinIf_RxIndication`、`LinIf_TxConfirmation` 与 `LinIf_LinErrorIndication`。

</details>

## 延伸

- [01-CanDrv接口契约](01-CanDrv接口契约.md)：同门兄弟 CAN 的契约对照；
- [03-与CanIf-LinIf集成](03-与CanIf-LinIf集成.md)：LinIf 调度表之上与 PduR/Com 的接线；
- [01-从一帧CAN报文说起-车载网络全景](../../../05-汽车网络通讯/00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)：车载网络全景里 LIN 的位置。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
