# 01-CanDrv接口契约

> 一句话定位：把 CanDrv 与 CanIf 之间"服务下行、回调上行"的双向契约列成账本，讲透 Hth/Hoh 硬件对象与 CAN_BUSY 的来龙去脉——CAN 配置岗位的日常语言。
> 等级：L2 ｜ 前置：[CAN帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)、[MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

## 原理

CanDrv 是 AUTOSAR 通讯栈里**唯一直接摸 CAN 控制器**的一层：上面 CanIf 只认"Controller/Hth/Pdu"这些抽象，CanDrv 负责把它们翻译成 MCAN/FlexCAN 的邮箱与中断。契约是**双向**的：

![CanIf ↔ CanDrv 双向契约：服务下行与通知上行](../../_assets/svg/CanDrv与LinDrv-01-CanDrv接口契约-01.svg)

记住方向感：**CanIf 调它控制收发，它调 CanIf 汇报结果**——所有 `CanIf_*Indication/Confirmation` 都是 CanDrv（在中断或 MainFunction 上下文）回调上去的。

### 硬件对象：Hoh 与 Hth

CAN 控制器的发送资源本质是**一组硬件邮箱**，AUTOSAR 把每个邮箱抽象成 Hardware Object（HOH=Hardware Object Handler，一组同类硬件对象），其中：

- **Hth（Hardware Transmit Handle）**：发送硬件对象句柄——CanIf 靠它把"某个 CanTxPduId"路由到具体邮箱组；
- **Hrh（Hardware Receive Handle）**：接收硬件对象句柄——配合滤波决定哪些 ID 进哪个接收对象。

关键理解：**Hth 数量决定"同时能压着几帧等发"**。AUTOSAR 里每个 HOH 还可配为 **FullCAN**（1 个 PDU 独占 1 个专用邮箱，无同组竞争、硬件滤波直达）或 **BasicCAN**（多 PDU 共享一组邮箱/FIFO，省邮箱资源但高负载易彼此阻塞）。配 1 个 Hth 而 CanIf 里挂 10 个 TX PDU，总线一忙就全在排队——这就是 `CAN_BUSY` 的舞台。

### Can_Write 返回值语义

| 返回（R4.2 / R4.3+） | 含义 | CanIf 该干什么 |
|---|---|---|
| `CAN_OK` / `E_OK` | 已受理（写入硬件邮箱或驱动发送队列） | 等 `CanIf_TxConfirmation` 回调 |
| `CAN_NOT_OK` / `E_NOT_OK` | 参数错、数据超 DLC 或控制器未 `STARTED` | 丢弃并按配置报 DET |
| **`CAN_BUSY`**（值 `2`） | 该 Hth 关联的发送硬件对象全部被占满 | 暂存重发或按策略丢弃（由上层 `Com`/`CanIf` Tx 缓冲兜底） |

> [!TIP]
> **R4.2 vs R4.3+ 返回值与 `CAN_BUSY` 本质**：AUTOSAR R4.2 中 `Can_Write()` 返回专用枚举 `Can_ReturnType`；R4.3+ 将签名统一为 `Std_ReturnType`，同时通过 `Can_GeneralTypes.h` 保留 **`CAN_BUSY`（`0x02`）** 作为背压返回值。记住：**`CAN_BUSY` 不是故障，而是硬件发送队列满的背压信号**，常见于高总线负载或低优先级 ID 持续丢失仲裁时。

## 双平台硬件单元对照

| 对照项 | TC377（`MCMCAN`） | S32K（`FlexCAN`） |
|---|---|---|
| 硬件对象形态 | 每个 Node 一组报文缓冲+列表 | 每个 Mailbox（MB）一个硬件对象 |
| 节点/实例 | 多 Node 共享报文 RAM | 多实例（CAN0～CANn），每实例典型 32～64 个 8B MB（FD 按 64B 切分） |
| 发送队列 | 列表/专用 Basic/FullCAN 缓冲 | MB 逐个填，或 TX FIFO |
| 接收 | 每列表滤波链 | RX FIFO + ID 过滤表 |
| CAN FD | 原生支持 | FlexCAN FD 支持（数据长度到 64B） |
| MCAL 描述 | EB tresos 英飞凌 Can 包 | EB tresos NXP Can 包 |

## MCAL 配置要点 / 接口契约

| API/配置 | 方向 | 签名/含义 | 易错点 |
|---|---|---|---|
| Can_Init | 下行 | `Can_Init(&Can_ConfigType)` | 未 Init 先 Write，静默失败 |
| Can_SetControllerMode | 下行 | `Can_SetControllerMode(Ctrl, STARTED/STOPPED/SLEEP)` | 未 STARTED 就发帧，全数失败 |
| Can_Write | 下行 | `Can_Write(Hth, &PduInfo)` | Hth 与 CanIf 配置不一致→帧发到别的对象 |
| Can_GetControllerErrorState | 下行 | 查 ERROR_ACTIVE/PASSIVE/BUSOFF | 轮询过频占 CPU，一般配状态变化通知 |
| Can_MainFunction_Write/Read | 下行 | 轮询模式的心跳 | 中断模式下仍需按配置调用（空转） |
| `CanIf_ControllerModeIndication` | 上行 | 模式切换完成结果回调 | 假定 `Can_SetControllerMode` 同步生效→状态机卡住 |
| `CanIf_TxConfirmation` | 上行 | 发送完成确认（带 `swPduHandle`） | 运行在中断上下文，禁止耗时逻辑 |
| `CanIf_RxIndication` | 上行 | 收到帧（`Mailbox` + `PduInfoPtr`） | 回调里直接长处理，阻塞中断与总线吞吐 |
| `CanIf_ControllerBusOff` | 上行 | BusOff 通知 | 依赖 `CanSM` 恢复序列，CanDrv 只报不治 |

> [!WARNING]
> **模式切换不是“调完即生效”**：硬件控制器进出 Freeze/Init 模式需要同步总线时钟周期，调用 `Can_SetControllerMode(Ctrl, CAN_CS_STARTED)` 返回 `E_OK` 仅表示请求被受理，控制器真正切入目标状态以 CanDrv 上行回调 **`CanIf_ControllerModeIndication()`** 为准。

## 代码示例

```c
/* CanIf→CanDrv 发送与回调链示意（伪码骨架，去掉防御性细节） */
Std_ReturnType CanIf_Transmit(PduIdType CanTxPduId, const PduInfoType *PduInfoPtr)
{
    /* 1. 查配置表：PduId → Hth（CanIfTxPduBufferRef→Hoh 映射，工具生成） */
    Can_HwHandleType Hth = CanIf_CfgTxPdu[CanTxPduId].HthRef;
    Can_PduType CanPdu = { .id = CanIf_CfgTxPdu[CanTxPduId].CanId,
                           .swPduHandle = CanTxPduId,
                           .length = PduInfoPtr->SduLength,
                           .sdu = PduInfoPtr->SduDataPtr };
    /* 2. 交给 CanDrv：R4.2 返回 Can_ReturnType（CAN_OK/CAN_BUSY），R4.3+ 统一为 Std_ReturnType + CAN_BUSY */
    Can_ReturnType ret = Can_Write(Hth, &CanPdu);
    if (CAN_BUSY == ret) { /* 发送对象满：交由上层重试策略 */ }
    return (CAN_OK == ret) ? E_OK : E_NOT_OK;
}

/* CanDrv 内部（中断模式）：TX 完成中断里回调 CanIf */
ISR(Can_TxIsr)
{
    /* 读硬件对象状态，取出 swPduHandle（即当初传入的 PduId） */
    PduIdType confirmedId = CanHw_PopTxObject();
    CanIf_TxConfirmation(confirmedId);   /* 一路向上：PduR→Com 通知发送成功 */
}
```

## 易错点与陷阱

1. **Hth 数量配不够**：现象是高负载时大量 CAN_BUSY、偶发帧延迟百 ms 级；对策：按"同时待发帧数"配硬件对象数，或启用控制器 TX FIFO。
2. **Hth 映射错位**：CanIf 的 PduId 指到错误的 Hoh，帧从另一个控制器/错误 ID 发出；对策：CanIf 与 Can 两份配置联动评审，交叉核对 Hoh 引用。
3. **把 CAN_BUSY 当错误复位系统**：负载波动引发"自愈式重启"；对策：`CAN_BUSY` 是背压，按 Com 层重发策略处理，加计数监控而非直接升级。
4. **回调里做重活**：TxConfirmation/RxIndication 里跑长逻辑，中断延迟暴涨反噬总线吞吐；对策：回调只搬运+置事件，处理回任务。
5. **ID 类型/范围填错**：标准帧 ID 填了 >0x7FF 或 IDE 位与 ID 不匹配，Can_Write 返回 NOT_OK 或帧异常；对策：配置里 id 范围校验开到最严。
6. **模式未 STARTED 就发送**：Can_Init 后直接 Can_Write，全部失败且无显式报错；对策：初始化顺序固化 Can_Init→CanIf_Init→Can_SetControllerMode(STARTED)（详见 [03-与CanIf-LinIf集成](03-与CanIf-LinIf集成.md)）。

> [!CAUTION]
> **两条通讯栈集成红线**：① `CanIf_TxConfirmation` / `CanIf_RxIndication` 在中断模式下运行于 **ISR 上下文**，严禁在回调内打印日志、死等信号量或做长循环运算；② **严禁把 `CAN_BUSY` 当硬件错误触发系统复位**，高频偶发 `CAN_BUSY` 应通过扩充 `Hth` 邮箱数或调整 `CanIf` 发送缓冲/周期排班来消化。

## 面试高频题

**Q1：Can_Write 返回 CAN_BUSY 说明什么？上层怎么处理？**

<details>
<summary>点击展开参考答案与解析</summary>

说明该 `Hth` 关联的发送硬件对象全部被占满（总线忙或低优先级 ID 持续仲裁失败，上一帧尚未退出邮箱）。它是正常的**背压信号**而非硬件故障；上层应由 `CanIf` 发送缓冲（若启用）暂存或向 `PduR`/`Com` 返回发送失败，由应用周期重发与监控兜底。

</details>

**Q2：Hth/Hoh 是什么？为什么要这层抽象？**

<details>
<summary>点击展开参考答案与解析</summary>

HOH（Hardware Object Handler）把一组同类硬件报文邮箱抽象为标准对象，其中 `Hth` 是发送硬件句柄、`Hrh` 是接收硬件句柄。`CanIf` 只认 `Hth/Hrh` 路由 PDU，不关心底层是 NXP FlexCAN 的 MB 还是 Infineon MCMCAN 的 Tx Buffer/FIFO——跨芯片移植时只需重配映射表，上层通信栈代码零改动。

</details>

**Q3：CanDrv 和 CanIf 的契约是单向还是双向？各有什么函数？**

<details>
<summary>点击展开参考答案与解析</summary>

**双向契约**：
- **下行（CanIf → CanDrv）**：`Can_Init`、`Can_SetControllerMode`、`Can_Write`、`Can_GetControllerErrorState`、`Can_MainFunction_Write/Read/BusOff`；
- **上行（CanDrv → CanIf）**：`CanIf_TxConfirmation`、`CanIf_RxIndication`、`CanIf_ControllerModeIndication`、`CanIf_ControllerBusOff`。

</details>

**Q4：发送完成的确认为什么走回调而不是 Can_Write 同步返回？**

<details>
<summary>点击展开参考答案与解析</summary>

`Can_Write` 返回 `E_OK`/`CAN_OK` 仅代表报文已装入硬件邮箱，而真正“发上总线并被 ACK 确认”取决于仲裁胜出与帧传输耗时，可能滞后数百微秒到数毫秒。因此确认必须由硬件 TX 完成事件异步触发 `CanIf_TxConfirmation` 回调通知上层推进发送队列与 `Com` 发送超时定时器。

</details>

## 延伸

- [03-与CanIf-LinIf集成](03-与CanIf-LinIf集成.md)：一条帧从 PduR 到总线的完整时序；
- [04-中断与轮询模式](04-中断与轮询模式.md)：MainFunction 与中断两条搬运路径的取舍；
- [01-从一帧CAN报文说起-车载网络全景](../../../05-汽车网络通讯/00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)：帧在总线侧的样子；
- [01-SRC模块](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/01-SRC模块.md)：TX/RX 中断优先级的硬件基础。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
