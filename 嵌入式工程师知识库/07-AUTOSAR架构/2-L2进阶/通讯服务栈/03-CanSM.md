# 03-CanSM

> 一句话定位：CAN 通道的模式大管家——把 ComM 的通信模式请求翻译成对 CanIf（控制器）和 CanTrcv（收发器）的操作，并独扛 BusOff 恢复序列；"这条通道为什么不发了"的排障，从它的状态机开始。
> 等级：L2 ｜ 前置：[01-Com](01-Com.md)

## 原理

### CAN 通道状态机（每控制器一份）

![CanSM 单通道状态机（核心态）](../../_assets/svg/通讯服务栈-03-CanSM-01.svg)

### ComM 请求链：模式请求如何落地

![ComM→CanSM→CanIf/CanTrcv 请求链与指示回传](../../_assets/svg/通讯服务栈-03-CanSM-02.svg)

| ComM 请求模式 | CanTrcv 目标模式 | CanIf 控制器模式 | CanIf PDU 模式 | 通信行为 |
|---|---|---|---|---|
| `COMM_NO_COMMUNICATION` | `CANTRCV_TRCVMODE_STANDBY`（若有 Trcv） | `CAN_CS_STOPPED` | `CANIF_OFFLINE` | 收发全关，待低功耗/休眠 |
| `COMM_SILENT_COMMUNICATION` | 保持 `CANTRCV_TRCVMODE_NORMAL` | 保持 `CAN_CS_STARTED` | `CANIF_TX_OFFLINE` | **只收不发**（Rx 在线，Tx 拦截） |
| `COMM_FULL_COMMUNICATION` | `CANTRCV_TRCVMODE_NORMAL` | `CAN_CS_STARTED` | `CANIF_ONLINE` | 正常全双工收发 |

> [!IMPORTANT]
> **两个最常被问晕的底层边界**：
> 1. **`CanIf_Transmit` 在 BusOff 期间绝不返回 `CAN_BUSY`**：依据 **`[SWS_CANIF_00005]`**，CanSM 在 BusOff 或 `SILENT` 下把通道切为 `CANIF_TX_OFFLINE` 后，所有上层发送请求均被 `CanIf_Transmit` 拒收并统一返回 **`E_NOT_OK`**（`CAN_BUSY` 只属于底层 MCAL `Can_Write` 硬件邮箱满的返回码）；
> 2. **`CanSM` 转 `NO_COM` 只切收发器到 `STANDBY`**：撤回通信模式时 CanSM 通过 `CanIf_SetTrcvMode` 将收发器切至 `CANTRCV_TRCVMODE_STANDBY`，真正的系统级 `SLEEP`（如断掉 `INH` 供电保持）通常由 EcuM 下电序列或 PN 关断流程统筹。

### BusOff 恢复序列（与协议侧对照）

协议侧发生了什么（详见 [busoff 恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md)）：`TEC > 255`（即达到 256）→ 控制器进 BusOff（总线关闭，不再收发）。

AUTOSAR 侧 CanSM 的恢复序列：

1. CanDrv 检测到 BusOff → CanIf 回调 `CanSM_ControllerBusOff` 通知 CanSM，状态转 S_BUSOFF；
2. CanSM 做**恢复重启**：先 SetControllerMode(STOPPED) 再 STARTED（清错误计数、重新上线），期间该通道 PDU 离线；
3. 分段恢复与确认计时：按 **CanSMBorTimeL1**（快恢复间隔）重启，连续失败达 **CanSMBorCounterL1ToL2** 次后转入 **CanSMBorTimeL2**（慢恢复间隔）；重启后以 **CanSMBorTimeTxEnsured**（恢复确认观察窗，或开启 `CanSMBorTxConfirmationPolling` 凭发送确认）确认总线恢复正常；
4. 恢复成功 → 回 S_FULLCOM、PDU 重新上线；失败 → 通过 BusOff 处理通知 ComM/BswM（模式 CANSM_BUSOFF），由策略层决定复位、降级还是继续重试。

![BusOff 恢复参与者与函数调用总链（M_CAN / Can / CanIf / CanSM / BswM / ComM）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch02-12.svg)

> 图：完整呈现 BusOff 触发后硬件中断经 Can、CanIf 到 CanSM 状态机，再经 BswM/ComM 扩散状态的分层调用全景（来源：[《AutoSAR CP开发学习资料》第2章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-2-章-CAN-物理层与总线基础)）

![BusOff 阶段一：中断处理到 CanSM 通知链（CanHL_ErrorHandling → CanSM_ControllerBusOff）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch02-13.svg)

> 图：细化展示从 CanHL_ErrorHandling 停控制器、CanIf 置 TX_OFFLINE 到 CanSM_FullComToRestartController 通知 ComM 转 SILENT 的十步链路（来源：[《AutoSAR CP开发学习资料》第2章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-2-章-CAN-物理层与总线基础)）

## 详解

**CanSM 管模式，CanIf 管操作**：CanSM 不知道邮箱/Hth 这些硬件概念，它只会对 CanIf 说"这个控制器 START/STOP、PDU 上/下线"；同理收发器只认 CanTrcv 的三档模式。分层记忆：**ComM 表达意图，CanSM 编排动作，CanIf/CanTrcv 执行**。

**BusOff 期间谁背锅**：BusOff 期间 CanSM 会令 CanIf 将该通道置为 `CANIF_TX_OFFLINE`，所有发送请求均被 `CanIf_Transmit` 拒绝并向上层返回 **`E_NOT_OK`**（依据 `[SWS_CANIF_00005]`，`CanIf_Transmit` 仅返回 `E_OK`/`E_NOT_OK`，绝不向上层返回 `CAN_BUSY`），Com 的事件 PDU 全部丢弃——如果应用依赖事件帧，恢复后必须有能力重发（Com 的 repetitions 是有限的，应用层要有状态重同步机制）。

**静默模式的真实用途**：SILENT 让本节点只收不发——诊断"在线监听不干扰"（如产线 EOL 抓包节点）与部分网络场景下"保持监听"靠它。

**多通道独立性**：每个 CAN 控制器一份状态机，A 路 BusOff 不影响 B 路；ComM 的用户-通道映射决定"哪些通道跟着哪个用户起停"。

> [!WARNING]
> **BusOff 恢复会重置控制器并清空纯事件帧**：CanSM 执行 `STOPPED → STARTED` 重启会清除硬件错误计数器及尚未发出的硬件 Tx 邮箱；重启期间及 `CANIF_TX_OFFLINE` 阶段，Com 的纯事件触发 PDU（`TRIGGERED`）只要耗尽重发次数就会直接丢弃。关键信号（如档位、故障状态）务必配置为 **`MIXED`**（事件 + 周期重传），确保总线恢复后能自动重同步。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| CanSMCanControllerId↔CanIf 控制器映射 | 通道绑定 | 0～n | 映射错→操作落到另一路 CAN |
| `CanSMTransceiverId`（绑定 CanIf 收发器索引） | 是否经 CanIf 控制 CanTrcv | 有 Trcv 芯片时必配 | 不配→Trcv 永远停在 Standby，发不出帧 |
| CanSMBorTimeTxEnsured | BusOff 恢复确认观察窗（仅 `CanSMBorTxConfirmationPolling=FALSE` 生效） | 依 OEM 规范常取数百 ms～数 s（如某项目配 5000ms） | 过短→尚未充分验证正常发送便过早清恢复计数器，误判恢复成功（依据：项目手册第6章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)） |
| CanSMBorTimeL1 / CanSMBorTimeL2 / CanSMBorCounterL1ToL2 | 快/慢恢复等待间隔与 L1→L2 切换次数阈值 | L1 数十～数百 ms、L2 秒级（如某项目 1000ms/3000ms），阈值 5～10 次 | 间隔配得过短→总线物理故障未消时高频重启并触发频繁报错 |
| `CanSMBorCounterL1ToL2` / 恢复计时 | 规范内建 BusOff 恢复机制（无关闭开关，仅配间隔与重试上限） | 按 OEM 整定 L1/L2 | 未联调策略层降级：持续 BusOff 时行为失控 |
| CanSMDevErrorDetect | 开发错误追踪 | Debug 版 true | 量产忘关→CPU 开销 |
| CanSMMainFunctionPeriod | 状态推进粒度 | 10ms | 太长→模式切换与计时都变粗 |

![CanSMManagerNetworks 引用 Transceiver Id 及 BusOff 恢复计时实配示例](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-60.png)

> 图：展示 CanSM 管理网络绑定 CanIf 收发器索引（Transceiver Id）建立模式控制链，以及 L1/L2/TxEnsured 工程典型取值（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

## 易错点与陷阱

1. **BusOff 恢复后 Com 不再发事件帧**：恢复序列期间 PDU 离线，事件 PDU 全被丢弃且 Com 的 repetitions 早耗尽；对策：应用对关键状态做周期重同步（关键信号配 MIXED 模式），不要指望纯事件帧扛过 BusOff。
2. **L1/L2 恢复间隔与报错策略不匹配**：快/慢恢复间隔配得过短，或上层收到 BusOff 通知即直接复位 ECU，总线物理故障未消时会出现反复重启/复位循环；对策：按 OEM 规范整定 `CanSMBorTimeL1`/`L2` 与 `CanSMBorCounterL1ToL2`，区分瞬时干扰与持续故障。
3. **通道-控制器-收发器三方映射不一致**：CanSM 通道绑了 CanIf 控制器 0，但该控制器的 CanIfCtrlCfg 指向 Trcv 通道 1——现象是"控制器 STARTED 了但总线上没有电平"或模式指示永远不来；对策：三方映射一次配置、生成后统一 diff。
4. **NOCOM 判定不等收发器真睡**：CanSM 请求 NOCOM 后立即认为可睡，但 CanTrcv 还在 Standby——整机电流超标；对策：确认 CanSM 经 `CanIf_SetTrcvMode` 切至 `STANDBY`/`SLEEP`（或由下电序列控制 `SLEEP`），电流测试覆盖睡眠态。
5. **Silent 模式下诊断不通**：SILENT 只收不发，Dcm 的响应发不出去；对策：诊断用户在 ComM 用 FULL 请求覆盖（用户优先级），或切换场景前回 FULL。
6. **BusOff 只盯 CanSM 忘了协议层原因**：恢复序列能拉回控制器，但根因可能是波特率错/终端电阻坏/某节点疯狂重发；对策：结合 [busoff 恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md) 从错误计数器与物理层排起。

## 面试高频题

**Q1：完整描述一次 CAN BusOff 从硬件检测到 CanSM 恢复的全链路。**

<details>
<summary>点击展开参考答案与解析</summary>

底层 CAN 控制器发送错误计数器 `TEC > 255`（达到 256）进入 BusOff 并停发 → CanDrv 中断/轮询检出后经 `CanIf_ControllerBusOff` 回调通知 `CanSM_ControllerBusOff` → CanSM 切入 BusOff 恢复分支，令 CanIf 将通道 PDU 置为 `CANIF_TX_OFFLINE` 并通知 ComM/BswM（`CANSM_BSWM_BUS_OFF`）→ CanSM 按快恢复间隔 `CanSMBorTimeL1`（连续失败达 `CanSMBorCounterL1ToL2` 次后降频至慢恢复间隔 `CanSMBorTimeL2`）执行控制器 `CAN_CS_STOPPED → CAN_CS_STARTED` 重启清零错误计数并重新开放发包 → 在 `CanSMBorTimeTxEnsured` 观察窗内（或开启 `CanSMBorTxConfirmationPolling` 收到成功发送确认）无新 BusOff，则切回 `FULL_COMMUNICATION` 并清零恢复计数器；若故障持续则保持慢恢复并上报 Dem/BswM 裁决降级。

</details>

**Q2：CanSM 和 CanIf 的职责边界怎么划分？**

<details>
<summary>点击展开参考答案与解析</summary>

**CanSM 是模式与恢复策略层**（维护单通道 `NO_COM` / `SILENT_COM` / `FULL_COM` 状态机、编排收发器/控制器/PDU 切换顺序以及 L1/L2 BusOff 恢复计时）；**CanIf 是统一硬件执行抽象层**（不知道通信模式策略和 BusOff 恢复计数器，只按 CanSM 指令调用底层 `Can_SetControllerMode` / `CanTrcv_SetOpMode`、维护软件发送缓冲区与 `CANIF_ONLINE`/`OFFLINE` 开关，并把模式变更指示回调回 CanSM）。

</details>

**Q3：ComM 请求 `COMM_FULL_COMMUNICATION` 后，CanSM 底层依次做了哪些动作？**

<details>
<summary>点击展开参考答案与解析</summary>

ComM 调用 `CanSM_RequestComMode(NetworkHandle, COMM_FULL_COMMUNICATION)` → 若配置了收发器，CanSM 先调 `CanIf_SetTrcvMode(CANTRCV_TRCVMODE_NORMAL)` 并等待 `CanSM_TransceiverModeIndication` → 再调 `CanIf_SetControllerMode(CAN_CS_STARTED)` 并等待 `CanSM_ControllerModeIndication` → 然后调 `CanIf_SetPduMode(CANIF_ONLINE)` 打通收发数据路径 → 最后经 `ComM_BusSM_ModeIndication` 与 `BswM_CanSM_CurrentState` 通知上层建网完成，Com 开始正常收发报文。

</details>

**Q4：`SILENT_COMMUNICATION` 静默模式到底“静”在哪里？工程上有什么实际用途？**

<details>
<summary>点击展开参考答案与解析</summary>

`SILENT` 模式下控制器依然保持 `CAN_CS_STARTED`、收发器保持 `NORMAL`，仅通过 `CanIf_SetPduMode(CANIF_TX_OFFLINE)` 把**发送通路关闭、接收通路保持打开**（即“只收不发”）。常见用途包括：部分网络或 Nm 进入 `PrepareBusSleep` 阶段停止发送应用报文但持续监听总线唤醒/NM 帧、产线 EOL 静默抓包分析，以及故障隔离期禁止节点向总线注入干扰帧。

</details>

## 延伸

- [01-Com](01-Com.md)：CanSM 放行之后 Com 的发送行为；
- [07-CanTrcv](07-CanTrcv.md)：模式序列里收发器那一环；
- [busoff 恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md)：协议侧的错误计数与恢复语义；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：NOCOM/SLEEP 与下电序列的衔接；
- [BswM 模式仲裁](../系统服务栈/BswM/01-模式仲裁.md)：谁在替应用调 ComM。
