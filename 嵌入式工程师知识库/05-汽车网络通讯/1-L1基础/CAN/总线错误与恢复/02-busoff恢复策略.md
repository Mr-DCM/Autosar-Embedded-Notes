# 02-busoff恢复策略

> 一句话定位：Bus Off 硬件只负责"数够 128 次 11 个隐性位就放你回来"，但什么时候放、放几次、失败了怎么办——是 CanSM 的两级恢复与退避策略说了算，这一篇把软硬件两层恢复掰开对齐。
> 等级：L2 ｜ 前置：[01-错误计数器与状态](01-错误计数器与状态.md)

## 原理

Bus Off 后节点**完全静默**：不发送、不 ACK、不参与任何总线活动，唯一在做的事是数总线上连续 11 个隐性位的出现次数——**数满 128 次（128 × 11 = 1408 bit，约 2.816 ms @500kbps；1 Mbps 下约 1.408 ms）硬件即具备复位条件**。但"具备条件"不等于"直接放行"，芯片给了两条路：

| 恢复方式 | 机制 | 典型配置 |
|---|---|---|
| 自动恢复 | 控制器自己数满 128×11 隐性位，直接清 TEC/REC 回 Error Active | S32K FlexCAN：BOFFREC=0 |
| 软件恢复 | 控制器数满后停在 Bus Off 状态等指令，软件监控状态位（如 FlexCAN 的 BOFF 标志、TC377 MCAN 节点状态）后重启控制器 | FlexCAN BOFFREC=1；或 CanSM 主动 STOPPED→STARTED |

AUTOSAR 站软件侧：**CanSM 是 Bus Off 恢复的导演**，把"硬件能自动回"升级成"受控地回"——给总线喘息、给自己重启收发环境、给上层一个干净的模式切换：

![AUTOSAR CanSM BusOff 两级恢复流程（对齐 SWS_CanSM）](../../../_assets/svg/CAN-总线错误与恢复-02-busoff恢复策略-01.svg)

## 详解

- **为什么要等一等再回**：Bus Off 的常见根因（收发器损坏、TXD 卡显性、严重干扰）在毫秒级不会自愈。立即放开发送会立刻再 Bus Off，且每次回网都发一堆帧冲击总线——在 `CAN_CS_STARTED` + `CANIF_TX_OFFLINE` 下先静默等待 `BorTime`，是对全网的保护。
- **两级参数的分工**：L1（短间隔 `CanSMBorTimeL1`，持续 `CanSMBorCounterL1ToL2` 次）对付偶发干扰型 Bus Off，用户无感；达到阈值后切入 L2（长间隔 `CanSMBorTimeL2`）持续周期重试，对付持续性故障并避免高频冲击总线。注意 **AUTOSAR `SWS_CanSM` 不存在"L2 尝试次数上限后放弃进 `NO_COM`"**——标准 CanSM 会在 L2 持续重试，直至恢复成功或上层（ComM/BswM）显式请求 `NO_COM`；若整车需要故障超限降级/复位，由上层 BswM/Dem 结合错误状态策略实现。
- **恢复成功判据（`CanSMBorTimeTxEnsured` vs `CanSMBorTxConfirmationPolling`）**：切回 `CANIF_ONLINE` 后，默认方式是等待 `CanSMBorTimeTxEnsured` 观察窗内不再发生 BusOff 即判恢复成功；若启用 `CanSMBorTxConfirmationPolling = TRUE`，则同时检查驱动是否收到成功发送确认（意味着总线上有人 ACK、仲裁与 CRC 全链路走通），进一步杜绝"控制器放开了、总线还坏着"的假阳性。
- **指数退避是 OEM 定制**：AUTOSAR 标准参数是 L1/L2 两级固定时长；不少 OEM 规范要求重试间隔按 2^n 递增（如 10/20/40/80/160ms 封顶），需在集成层或定制 CanSM 内实现。**对接前必读 OEM 的 Bus Off 章节**，各家对"几次切 L2、间隔多长、何时报 DTC"几乎没有两份相同的规范。
- **与 Dem 的关联**：Bus Off 属于通信类 DTC（OEM 定义，如 `U1000 总线关闭`）。工程做法：进入 Bus Off（或升级至 L2）时挂 `Dem_SetEventStatus(EVENT_FAILED)`，恢复成功后置 `PASSED`。没有 Dem 上报的 Bus Off 恢复，在整车视角等于"悄悄掉线又悄悄回来"，售后查无实据。

一组典型标准参数算例（对齐 `SWS_CanSM`）：

| 标准参数名 | 示例值 | 含义 |
|---|---|---|
| `CanSMBorTimeL1` | 50 ms | L1 快恢复等待时长（`TX_OFFLINE` 静默期） |
| `CanSMBorCounterL1ToL2` | 3 | 连续 BusOff 达到该次数后从 L1 升级至 L2 |
| `CanSMBorTimeL2` | 1000 ms | L2 慢恢复周期等待时长（持续重试直至恢复或上层切 `NO_COM`） |
| `CanSMBorTimeTxEnsured` | 100 ms | 切回 `ONLINE` 后的恢复稳定确认观察窗 |
| `CanSMMainFunctionTimePeriod` | 10 ms | `CanSM_MainFunction` 调度与计时步进周期 |

按此算例核算时长：连续 3 轮 L1 失败升级到 L2 约需 `3 × (50 + 100) = 450 ms`，此后每轮 L2 周期重试耗时约 `1000 + 100 = 1100 ms`（累计 2 轮 L2 即达 **2.65 s**）——这个时间轴必须与网络管理 NM 超时（典型 2s）、EcuM RUN 保持窗口、应用降级策略对表：持续故障超过 2s 时，其他节点会先按 NM 超时判定本节点失联，而本节点 CanSM 仍在 L2 周期重试直至上层切 `NO_COM`。**参数不是拍脑袋：先算 L1 升级时长与 L2 周期，再对整车预算表**。

## 配置层/工程关联

- **CanSM 标准配置项（`SWS_CanSM`）**：`CanSMBorTimeL1` / `CanSMBorTimeL2`（两级等待时长）、`CanSMBorCounterL1ToL2`（L1→L2 切换阈值）、`CanSMBorTimeTxEnsured`（恢复确认观察窗）、`CanSMBorTxConfirmationPolling`（是否轮询发送确认）、`CanSMMainFunctionTimePeriod`（主函数轮询周期）——这些是 EB tresos / DaVinci 里 CanSM 模块的标准配置项。
- **CanIf/CanDrv**：BusOff 通知走标准回调链 `CanDrv 中断 → CanIf_ControllerBusOff → CanSM_ControllerBusOff`；错误计数与 Error Passive 状态监测由 CanDrv/硬件状态寄存器提供（见 [01-错误计数器与状态](01-错误计数器与状态.md)）。
- **芯片侧**：TC377 MCAN 节点状态机可查 BUSOFF 档位；S32K FlexCAN 的 `CTRL1.BOFFREC` 决定自动/手动恢复——**配置 CanSM 软件恢复时应置手动**，否则硬件抢先回网，CanSM 的 `STARTED + TX_OFFLINE → ONLINE` 序列与控制器实际状态错拍，模式指示会乱。
- **上层联动**：BusOff 期间 CanSM 通知 ComM/BswM 进入 `SILENT_COM`（或恢复中状态），BswM 可据此切 limp-home 报文集；Nm 停发会引发 NM 超时——注意 OEM 对"BusOff 恢复期间 NM 是否豁免"的规定。
- **EcuM/故障降级链**：标准 CanSM 在 L2 持续重试不会主动放弃切 `NO_COM`；若安全概念要求持续 BusOff 超过阈值后停网或复位，需由 BswM 监控 Dem DTC/L2 持续时间后主动请求 ComM `NO_COM` 或 EcuM 复位，确保满足功能安全失效反应时间。

![CanSM 快慢恢复与 TxEnsured 阶段二函数调用链](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch02-14.svg)

> 图：展示 `CanSM_MainFunction` 经两级门控（先切控制器 `STARTED` 并在 `TX_OFFLINE` 等待 `BorTimeL1/L2`，到期后再切 `CANIF_SET_ONLINE`）及 `BorTimeTxEnsured` 稳定观察窗到通知 `BswM/ComM` 恢复 FULL_COM 的完整调用链。注：图中 `CanHL_ModeTransition` 等内部函数属 **Vector MICROSAR 实现示例**，通用 AUTOSAR 标准接口为 `CanIf_SetControllerMode` / `CanIf_SetPduMode`（来源：[《AutoSAR CP开发学习资料》第2章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-2-章-CAN-物理层与总线基础)）

![BusOff 恢复后 E2E Counter 重置 0 的 CANoe Trace 实证](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-23.png)

> 图：实车 Trace 显示连续 Form Error（BusOff 故障风暴）后节点恢复发送，恢复首帧起 E2E Rolling Counter 重置为 0 并重新递增（来源：[《AutoSAR CP开发学习资料》第4章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

## 易错点与陷阱

1. **现象**：BusOff 后总线上看该节点"闪进闪出"，每几十毫秒一波错误帧。**原因**：恢复间隔配太短+根因未除。**对策**：L1 时长按 OEM 规范，且先用抓包确认根因类别再定恢复参数。
2. **现象**：CanSM 状态机卡在恢复中，控制器却已回网发帧。**原因**：芯片自动恢复（BOFFREC=0）与 CanSM 手动恢复叠加。**对策**：软件恢复方案下显式配手动恢复位。
3. **现象**：恢复成功但应用信号全是死值。**原因**：Com 层没收到模式切换通知，Rx deadline 监控未重启。**对策**：确认 CanSM→ComM→Com 的模式通知链完整。
4. **现象**：产线端检 BusOff DTC 大量误报。**原因**：把 Error Passive 也当 BusOff 上报。**对策**：DTC 只挂 BUSOFF 档位；Error Passive 另用统计量或不上报。
5. **现象**：BusOff 恢复期间被 NM 判掉网、引发全车级联告警。**原因**：NM 超时窗口小于 L1 升级及 L2 重试周期累计时长。**对策**：核算 `CanSMBorCounterL1ToL2 × (CanSMBorTimeL1 + CanSMBorTimeTxEnsured)` 及 L2 周期，与 NM 超时、EcuM 状态协同。
6. **现象**：CANoe 里节点明明已回网，CanSM 状态还停在"恢复中"。**原因**：启用了 `CanSMBorTxConfirmationPolling` 但观察窗内恰好没有该节点的发送任务，无帧可发就无确认可收。**对策**：启用轮询确认时安排一帧低频周期帧提供证据源，或按规范使用基于 `CanSMBorTimeTxEnsured` 的定时确认方式。

## 面试高频题

1. **问：Bus Off 的硬件恢复条件是什么？为什么还需要软件恢复流程？**
   答：检测到 128 次 11 个连续隐性位（500kbps 下约 2.816 ms）后 TEC/REC 清零回 Error Active。软件恢复的价值在于受控重启（先 `STARTED` + `TX_OFFLINE` 退避等待再放开 `ONLINE`）、保护全网、模式通知与 Dem 上报——硬件只保证"能回"，不保证"该回"。
2. **问：CanSM 两级恢复的关键参数与含义？**
   答：`CanSMBorTimeL1` 与 `CanSMBorCounterL1ToL2` 控制 L1 短间隔快恢复及升级阈值；达到阈值后切入 L2 按 `CanSMBorTimeL2` 持续周期重试直至恢复或上层请求 `NO_COM`（CanSM 不会主动放弃切 `NO_COM`）；`CanSMBorTimeTxEnsured`（及可选 `CanSMBorTxConfirmationPolling`）作为切回 `ONLINE` 后的恢复成功判据窗口；`CanSMMainFunctionTimePeriod` 为主函数计时周期。
3. **问：什么是指数退避？AUTOSAR 里怎么做？**
   答：重试间隔按 2^n 递增，避免故障节点高频冲击总线；标准 CanSM 只有 L1/L2 两级固定时长，指数退避多为 OEM 定制要求，在集成层实现。
4. **问：BusOff 应不应该报 DTC？**
   答：应报（OEM 通信类 DTC），且恢复成功要置 PASSED 区分"闪断"与"持续断"；若持续停留在 L2 无法恢复，需由上层 BswM/Dem 结合安全策略触发降级或复位。

## 延伸

- [01-错误计数器与状态](01-错误计数器与状态.md)——Bus Off 从哪来：TEC/REC 的记过簿
- [03-排障实录](03-排障实录.md)——三个真实 BusOff/Error Passive 案件的完整复盘
- [CanDrv接口契约](../../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)——BusOff 通知回调在驱动接口的形态
- [从一帧CAN报文说起-车载网络全景](../../../00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)——恢复策略在整个通讯栈里的位置
