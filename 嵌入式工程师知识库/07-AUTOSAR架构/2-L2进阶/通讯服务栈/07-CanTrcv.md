# 07-CanTrcv

> 一句话定位：CAN 收发器芯片的管理层——把 TJA1145 这类"带 SPI 控制接口和状态机的外设"抽象成 Normal/Standby/Sleep 三档模式与一条唤醒事件上报链；睡眠电流超标、整机唤不醒这两类故障的最后一环通常在这里。
> 等级：L2 ｜ 前置：[06-CanIf-LinIf](06-CanIf-LinIf.md)

## 原理

### 收发器模式状态（CanTrcv 视角）

![CanTrcv 三档模式与切换触发者](../../_assets/svg/通讯服务栈-07-CanTrcv-01.svg)

谁在拨模式：CanSM 在 NOCOM/下电序列里通过 `CanIf_SetTrcvMode` 调用 `CanTrcv_SetOpMode(STANDBY/SLEEP)`，唤醒后切回 `NORMAL`——收发器自己只被动执行，模式编排权在 CanSM（见 [03-CanSM](03-CanSM.md)）。

### 唤醒事件传播 sequence

![CAN被动唤醒与验证完整链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-17.svg)

> 图：四阶段被动唤醒完整链路（阶段 1 硬件唤醒检出 → 阶段 2 `EcuM_CheckWakeup` 上报事件 → 阶段 3 `StartWakeupSources` 切 NORMAL/STARTED 并做 NM/PNC 有效性验证 → 阶段 4 验证通过通网或超时回退休眠；注：图中 `CanIf_HlIndication` 属 Vector MICROSAR 内部函数、`CanIf_CheckValidation_PNC` 属项目实践自定义 Callout，AUTOSAR SWS 标准对应 `CanIf_RxIndication`/`CanIf_CheckValidation`）（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

关键点：**驱动只上报，验证归 EcuM**——CanTrcv 收到物理唤醒事件后经 CanIf 转成 EcuM 唤醒源事件，由 EcuM 决定"这次唤醒算不算数"（假醒过滤），验证通过才让 ComM/CanSM 拉起通信。整条链在 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md) 的唤醒段有完整位置。

> [!TIP]
> **职责切分锚点**：`CanTrcv` 驱动只负责通过 SPI 读出硬件唤醒原因并上抛 `EcuM_SetWakeupEvent`；真假唤醒裁决权完全在 `EcuM`（通过 `StartWakeupSources` 与 `CheckValidation` 收帧确认），驱动层不做“猜唤醒”。

### TJA1145 硬件对照

TJA1145 是典型的"SPI 可控 + 唤醒管理"收发器（硬件细节见 [收发器选型 TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md)）：模式经 SPI 寄存器切换；Sleep 态释放 INH 脚（可顺带关外部稳压）、保留总线唤醒与本地唤醒脚；**支持按 CAN ID 过滤的帧唤醒（PN 硬件基础）**。CanTrcv 层的工作就是把这些芯片差异藏进统一的三档模式 API 与唤醒上报回调。

### PN 支持一句

部分网络场景下，CanTrcv（配 TJA1145/1146 类芯片）可在 Sleep 态按 CAN ID/PNC 数据掩码硬件过滤唤醒帧——不匹配的报文不产生唤醒事件，只匹配的才拉醒 ECU；过滤表的配置与 PN 协议栈联动，详见 [部分网络](../../../05-汽车网络通讯/2-L2进阶/网络管理/04-部分网络.md)。

![CanTrcv选择性唤醒PN配置总览](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-85.png)

> 图：CanTrcvChannel 开启 Enable PNMD 与 Hw Pn Support 的选择性唤醒配置总览（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanTrcvPartialNetwork局部网络ID掩码配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-88.png)

> 图：CanTrcvPartialNetwork 配置 Pn Enabled 与唤醒帧 Pn Frame Can Id / Mask（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanTrcvPnFrameDataMaskSpecs唤醒帧数据掩码配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-89.png)

> 图：CanTrcvPnFrameDataMaskSpecs 按字节配置数据掩码，使硬件在 Sleep 态匹配 NM UserData 的 PNC 位（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

## 详解

**为什么收发器要单独一层抽象**：收发器种类多（Dio 使能脚的 1051、SPI 全控制的 1145、带 PN 的 1146），但 CanSM 只想问三件事：切模式、查唤醒原因、（PN 场景）配过滤。CanTrcv 把 SPI 序列、寄存器布局、起振等待这些芯片方言翻译成统一接口，CanSM/CanIf 不感知芯片型号。

**Standby 与 Sleep 的本质区别（以 TJA1145 为例）**：TJA1145 **没有外部晶振**（使用内部低功耗 RC 振荡器），芯片本身的 $I_{BAT}$ 静态电流在 Standby 与 Sleep 下均在 **µA 级**（非 Standby 即 mA 级）；两者的核心差异在于 **`INH` 引脚对外部供电系统的控制**——Standby 态保持 `INH` 为高电平，外部稳压器/MCU 持续上电（整板电流取决于外部电源与 MCU 低功耗态），SPI 可即时访问且切回 Normal 极快；Sleep 态释放 `INH`（高阻），关断外部稳压器以切断 MCU 及外围电源，从而达成整机 µA 级静态电流，但唤醒后需经历外部电源爬升与 MCU 冷启动流程，首帧发送天然有毫秒级延迟。整车睡眠电流目标定了，选哪档就不是自由的。

| CanTrcv 模式 | 收发能力 | TJA1145 `INH` 引脚 | 芯片 / 整板功耗特征 | 典型使用场景 |
|---|---|---|---|---|
| `CANTRCV_TRCVMODE_NORMAL` | 正常收发 | 高电平（外部稳压器供电） | 芯片 mA 级，整板正常功耗 | 正常总线通信 |
| `CANTRCV_TRCVMODE_STANDBY` | 停发、保留唤醒检测 | 高电平（外部稳压器仍开启） | 芯片本身 **µA 级**（内部 RC 无外晶振），整板视 MCU 功耗而定 | 静默守候、快速热唤醒（SPI 立即可用） |
| `CANTRCV_TRCVMODE_SLEEP` | 停收发、支持总线/本地/PN 帧唤醒 | 释放高阻（关断外部稳压器） | 芯片与整机均达 **µA 级**静态电流 | 整车深度休眠（唤醒后冷启动） |

> [!WARNING]
> **睡眠电流超标先量 `INH`**：TJA1145 本身在 Standby 和 Sleep 下都是 µA 级；若整机静态电流卡在 mA 级，多半是 SPI Sleep 命令未发出或唤醒标志未清除导致芯片滞留 Standby，`INH` 仍拉着外部稳压器供电。

**上下电时序中的位置**：下电段在 CanSM NOCOM 序列末尾（控制器 STOP 之后收发器才 SLEEP——顺序反了会有一段时间总线被收发器拖在显性位）；上电段相反：先 NORMAL 再起控制器。完整序位见 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)。

**唤醒原因要读不要猜**：总线上任何显性位都会触发唤醒事件（包括别的 ECU 干活），EcuM 唤醒验证就是为此存在；驱动侧应把"远程唤醒/本地唤醒/状态异常"从芯片状态寄存器读全再上报，别一律当真唤醒。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `CanIfTrcvCfg` (`CanIfTrcvCanTrcvRef`) ↔ `CanTrcvChannel` | 收发器与控制器/CanIf 通道绑定 | 每路 CAN 一条 | 绑错→CanSM/CanIf 操作打到别的收发器 |
| `CanTrcvAccess`（`CanTrcvSpiAccess` / `DioAccess`）与驱动变体 | 指向具体芯片驱动及硬件访问方式 | TJA1145 等 | 型号与实际芯片不符→寄存器操作全错 |
| `CanTrcvWakeupSourceRef` | 注册为 EcuM 唤醒源 | 每收发器一个 ID | 漏配→唤醒了但 EcuM 验证流程不启动 |
| `CanTrcvWakeupByBusUsed` / `CanTrcvPnEnabled` | 唤醒判定方式（总线/按 PNC 帧过滤） | 无 PN：by bus | PN 过滤表配错→该醒不醒或乱醒 |
| CAN FD 支持 | 数据相位收发能力 | FD 网络选支持 | 不支持 FD 的收发器混入 FD 网络→数据段错误帧 |
| CanTrcvDevErrorDetect | 开发错误追踪 | Debug 版 true | 量产忘关→CPU 开销 |
| CanTrcvMainFunctionPeriod | 模式推进/SPI 轮询粒度 | 10～20ms | 太长→模式切换确认慢 |
| Sleep 进入前的 SPI 命令序列 | 芯片专用命令链 | 按芯片手册 | 序列不全→芯片没真睡，电流超标 |

![CanTrcvChannels总线唤醒与FD容忍配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-21.png)

> 图：CanTrcvChannel 中 Wakeup By Bus Used、Fd Tolerance 与 Wakeup Source Ref 关键参数配置（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanTrcvSpiSequence同步SPI访问序列配置](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-49.png)

> 图：TJA1145 收发器 CanTrcvSpiSequence 配置 SeqRWData 同步访问序列（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![CanTrcv主函数映射到OS周期任务](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-54.png)

> 图：DaVinci Task Mapping 中将 CanTrcv_30_Tja1145_MainFunction 映射到 OS 周期任务以轮询/推进状态（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

## 易错点与陷阱

1. **整机睡眠电流超标**：现象是 CAN 网络全睡、MCU 也睡、整板电流仍 mA 级；原因是收发器只进了 Standby 没进 Sleep（SPI 命令没发出或序列不全，导致 `INH` 仍保持高电平、外部稳压器与外围电路未关断），或仍有未清零的唤醒标志阻止进入 Sleep；对策：分段量电流——测 `INH` 引脚电平并对比拔掉外围供电后的电流，SPI 逻辑分析仪抓下电前最后一条命令。
2. **唤醒后通信不通（首帧丢失后恢复）**：现象是唤醒中断正常、总线首帧超时；原因是 Sleep 唤醒后 `INH` 刚拉起外部供电，在 $V_{CC}/V_{IO}$ 未稳定或收发器尚未完成 Normal 模式切换前就急于访问 SPI/发帧；对策：等待电源稳定与驱动模式切换确认（`CanTrcv_SetOpMode(NORMAL)` 完成）后再放行发送。
3. **唤醒源没在 EcuM 注册**：现象是收发器 INH 拉高、MCU 复位脚也动了，但软件不启动唤醒验证；原因是 CanTrcvWakeupSourceRef→EcuM 唤醒源链漏配；对策：从收发器中断→CanIf_CheckWakeup→EcuM_CheckWakeup 全链挂调试计数验证。
4. **下电顺序颠倒烧时序**：先让收发器 SLEEP 再停控制器（或反之），会出现收发器 TX 悬空/总线显性拖尾，被全网视为错误帧甚至假唤醒源；对策：严格 CanSM NOCOM 序列——PDU 下线→控制器 STOP→收发器 SLEEP。
5. **PN 过滤"该醒不醒"**：现象是带 PN 的 ECU 收到目标帧不唤醒、非目标帧反而醒；原因是 PNC 过滤表/CanId 过滤配置与整车 PN 矩阵不一致；对策：过滤表与 PN 配置同源生成，台架用帧发生器逐 ID 扫描验证（见 [部分网络](../../../05-汽车网络通讯/2-L2进阶/网络管理/04-部分网络.md)）。
6. **FD 网络混入非 FD 收发器**：现象是数据段随机错误、仲裁段正常；原因是收发器数据相位翻转速率不支持 FD；对策：选型核对（[收发器选型](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md)），改板前先用软件降速验证。

> [!CAUTION]
> **上下电顺序不可颠倒**：下电必须严格遵守 **PDU 下线 → CAN 控制器 `STOPPED` → 收发器 `SLEEP`**；先让收发器休眠再停控制器会导致 TX 悬空与总线显性拖尾，既触发总线错误帧，又可能反过来引发假唤醒。

## 面试高频题

**Q1：从总线出现唤醒电平到 ComM 恢复通信，完整链路？**

<details>
<summary>点击展开参考答案与解析</summary>

收发器检测唤醒（INH/中断）→ `EcuM_CheckWakeup` → `CanIf_CheckWakeup` → CanTrcv 驱动经 SPI 读唤醒原因并调 `EcuM_SetWakeupEvent` → `EcuM_StartWakeupSources` 先将收发器切 NORMAL、控制器置 STARTED → 接收 NM/PNC 报文后经 SWS 标准 `CanIf_RxIndication`（Vector MICROSAR 内部函数为 `CanIf_HlIndication`）置位验证状态，`EcuM_CheckValidation` 经 `CanIf_CheckValidation` 确认通过后上报 `EcuM_ValidateWakeupEvent` → 被动唤醒经 **`ComM_EcuM_WakeUpIndication`** 通知 ComM → ComM 驱动 CanSM 恢复 FULL_COM 通信（依据：项目手册第6章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）。

</details>

**Q2：CanTrcv 的三档模式各用在什么场景？**

<details>
<summary>点击展开参考答案与解析</summary>

NORMAL 全功能收发（正常通信）；STANDBY 低功耗守候态（TJA1145 芯片本身为 µA 级电流但 `INH` 保持高电平维持外部稳压器/MCU 供电，用于静默监听、快速恢复）；SLEEP 深度休眠（释放 `INH` 关断外部电源实现整机 µA 级电流，同时保留总线/本地唤醒检测）。模式编排者是 CanSM（经 `CanIf_SetTrcvMode` 调度），CanTrcv 只执行与上报。

</details>

**Q3：为什么唤醒验证放在 EcuM 而不是 CanTrcv？**

<details>
<summary>点击展开参考答案与解析</summary>

收发器只能报告"物理上出现了唤醒事件"，无法判断是否有效（可能是瞬时干扰或别网流量）；唤醒的有效性判定属于 ECU 级策略，由 EcuM 按唤醒源配置执行验证协议，避免假醒（详见 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)）。

</details>

**Q4：TJA1145 做 PN 收发器时 CanTrcv 层要额外做什么？**

<details>
<summary>点击展开参考答案与解析</summary>

配置并下发 CAN ID/PNC 数据掩码过滤表到芯片、在 Sleep 态依赖芯片做硬件帧过滤唤醒、唤醒后读回匹配信息辅助 EcuM 验证；这使"不相关报文不唤醒"由硬件完成，MCU 保持深睡。

</details>

## 延伸

- [收发器选型 TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md)：寄存器、时序与硬件细节；
- [03-CanSM](03-CanSM.md)：模式编排者与 NOCOM 序列；
- [06-CanIf-LinIf](06-CanIf-LinIf.md)：CtrlCfg 三方绑定中收发器引用的来源；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：唤醒验证与下电序列的完整框架；
- [部分网络](../../../05-汽车网络通讯/2-L2进阶/网络管理/04-部分网络.md)：PN 过滤唤醒的系统级机制。
