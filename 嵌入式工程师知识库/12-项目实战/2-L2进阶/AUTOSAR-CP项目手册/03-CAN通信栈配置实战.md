# 03-CAN通信栈配置实战

> 一句话定位：从硬件原理图与芯片手册五步定参出发，完整落地 AUTOSAR CP 的 DBC 规范审查、Can/CanIf/Com/PduR 全链路配置、CANFD 位定时与 TDC 演算、多帧应用报文 CDD 路由及 OverRun 丢帧排查。
> 等级：L2 ｜ 前置：[01-CanDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)、[06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md)、[01-Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) ｜ 来源：[《AutoSAR CP开发学习资料》第3章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-3-章-CAN-通信栈配置)

## 1. 本章在项目中的位置

本章聚焦 AUTOSAR CP 项目 CAN 通信栈工程落地，衔接硬件原理图反查、DBC 规范化与 BSW 全链路参数配置。底层概念详见 [01-CanDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)、[06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md)、[01-Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) 与 [02-PduR](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/02-PduR.md)。

## 2. 实施步骤 / 配置流程

### 2.1 CAN 模块配置需求确认（五步法）

**配置 CAN 的第一个动作不是打开 DaVinci，而是打开硬件原理图**。DaVinci 里 Can 模块每个要填的值——M_CAN 号、Receive Input Selection、中断源——都必须能回答“这个值是从哪张图、哪张表查出来的”。答案全部来自硬件资料：原理图 + 芯片数据手册 + 用户手册 + MCAL 头文件。

以典型 3 路 CAN ECU 为例：**CAN1/CAN2 由两片 TJA1145 收发器直接挂在 TC377 上**，第三路由 BE13 ASIC 承载、不占用 TC377 的 M_CAN 控制器。

#### 第一步：硬件框图确认 CAN 路数与收发器型号

从硬件框图（图见第 3 节 `ch03-1`）读出三件事：
1. **MCU 型号**：TC377TP（3×TriCore，额定最高 300MHz、本项目配置 200MHz，BGA292）——决定查哪套芯片手册；
2. **几路 CAN、每路挂哪个收发器**：CAN1/CAN2 → 两片 TJA1145；第三路在 BE13 ASIC 上；
3. **收发器与 MCU 的交互方式**：TJA1145 的配置走 **SPI**（框图 SPI1/SPI2），不是普通 STB 引脚控制——决定后面 CanTrcv 配置形态（TJA1145 走 SPI 驱动 + PN 局部网络唤醒，普通收发器只需 STB 使能引脚）。

#### 第二步：CAN 电路原理图找每路 RXD/TXD 的网络名

根据收发器原理图（图见第 3 节 `ch03-2`），记录两路 RXD/TXD 及附属网络名：

| 路 | 收发器 | RXD 网络（→MCU 输入） | TXD 网络（←MCU 输出） | 附属信号 |
| --- | --- | --- | --- | --- |
| CAN1 | U101 TJA1145 | `I_D_RXD1_M1` | `O_D_TXD1_M1` | SPI：`O_S_CS/SDO/SCL/SDI_CAN1_M1`；唤醒指示 `I_A_CAN1_INH_SEN_M1` |
| CAN2 | U102 TJA1145 | `I_D_RXD2_M1` | `O_D_TXD2_M1` | SPI：`O_S_CS/SDO/SCL/SDI_CAN2_M1`；唤醒指示 `I_A_CAN2_INH_SEN_M1` |

#### 第三步：MCU 原理图定位 RXD 网络对应的引脚

拿着网络名到 MCU 原理图反查落脚引脚（图见第 3 节 `ch03-3`、`ch03-4`）：`I_D_RXD1_M1` 落在 `P15.1`，`I_D_RXD2_M1` 落在 `P22.5`。

**注意一个关键事实**：原理图引脚上**不会标注“CAN02_RXDA”这类复用功能名**——对原理图而言 P15.1 只是普通 GPIO 引脚。它能否当 CAN 接收用、对应**哪个 CAN 节点**，必须查芯片手册（第四步）。

#### 第四步：芯片手册确认复用功能与 RXSEL

分两个动作查手册：
- **动作 A（数据手册 Port 复用表）**：确认引脚可复用为哪个 CAN 节点的 RX（图见第 3 节 `ch03-5`、`ch03-6`）——P15.1 → `CAN02_RXDA`，P22.5 → `CAN13_RXDC`。
- **动作 B（用户手册 Table 356：MCMCAN I/O Control Selection and Setup）**：M_CAN 的 RXD 输入为**多路复用**，每个 CAN 节点有 RXDA～RXDH 多个候选通道，由寄存器 **NPCRx.RXSEL** 决定选择哪一路（图见第 3 节 `ch03-7`、`ch03-8`）。

**第四步结论**（落到 DaVinci Can 模块的两个下拉框）：

| 路 | RXD 引脚 | 复用功能（手册节点.通道） | **Basis Address Enum** | **Receive Input Selection** |
| --- | --- | --- | --- | --- |
| CAN1 | P15.1 | CAN02.**RXDA** | **M_CAN2** | **b_000** |
| CAN2 | P22.5 | CAN13.**RXDC** | **M_CAN7** | **b_010** |

> ⚠️ **Receive Input Selection 配错 = 信号进不来**。

#### 第五步：查询 Can 中断源

中断模式下，CAN 控制器通过对应 ISR 处理接收、发送确认、BusOff 与唤醒事件。应根据实际使用的 M_CAN 节点查询芯片手册或 `IfxSrc_reg.h` 中的中断源，并在 OS 配置中绑定到对应 ISR。

#### 五步法输出清单（DaVinci Can 模块输入需求）

| 配置项 | CAN1（示例） | CAN2（示例） |
| --- | --- | --- |
| 收发器型号 | TJA1145（SPI 配置 + PN 唤醒） | TJA1145（SPI 配置 + PN 唤醒） |
| TXD 引脚 / 网络名 | P15.0（`O_D_TXD1_M1`） | P22.4（`O_D_TXD2_M1`） |
| RXD 引脚 / 网络名 | P15.1（`I_D_RXD1_M1`） | P22.5（`I_D_RXD2_M1`） |
| 引脚复用功能 | `CAN02_RXDA` | `CAN13_RXDC` |
| **Basis Address Enum** | **M_CAN2** | **M_CAN7** |
| **Receive Input Selection** | **b_000** | **b_010** |
| 中断源（`IfxSrc_reg.h`） | `SRC_CAN_CAN0_INT2`，偏移 `0x5B8` → **1464**（`CanIsr_2`，优先级 10） | `SRC_CAN_CAN1_INT3`，偏移 `0x5FC` → **1532**（`CanIsr_7`，优先级 11） |

### 2.2 DBC 文件与报文属性

#### 1. DBC 命名规范

| 对象 | 格式 | 示例 |
| --- | --- | --- |
| DBC 文件 | 项目名 + 节点名 + CAN 通道 + 修改日期 | `PRJ_IBC_CHS1_260123`（PRJ=项目名缩写） |
| Network | 项目名 + 节点名 + 通道 | `PRJ_IBC_CHS1` |
| Node | 节点名 | `IBC` |
| 报文/信号 | 按客户通信矩阵 | — |

#### 2. DBC 检查流程

客户提供的 DBC **往往不标准**（多余属性/属性配错），按以下四步净化后再导入 DaVinci：
1. 以 Vector 文档 **《Rules for Legacy Communication Descriptions》**（`TechnicalReference_DbcRules`）为唯一标准：**所有该文档未定义的 Attribute 直接删除**；
2. 典型可删项：`Attributes for J1939`、`Attributes for OSEK Network Management (direct)`（AUTOSAR 项目用 ASR NM，不用 OSEK direct）；
3. 检查四类报文属性是否正确且**互不矛盾**（一个报文不能同时配成诊断报文和应用报文）；
4. 输出**开发用 DBC**（检查后的版本）再导入 DaVinci。

#### 3. 四类报文的属性配置

| 报文类别 | 核心属性与检查要点 | 易错点提醒 |
| --- | --- | --- |
| **① 诊断报文** | 确认是否同时兼容 CAN 与 CANFD 诊断：若兼容则报文配 CANFD 格式且 **`DiagFdOnly = No`**（CAN/FD 都收）；若只收 FD 配 `Yes`。逐项核对物理请求/功能请求/物理响应三组 `Diag` 相关 Attribute | `DiagFdOnly` 配错导致经典 CAN 诊断无响应 |
| **② 网络管理报文** | NM 三件套：`NmType`（= `NmAsr`）、`NmAsrNode` & `NmAsrNodeIdentifier`（节点号，决定源标识）、`NmAsrMessage`（绑定本节点 NM 报文）；信号级：`<SignalName>_CBV`（控制位向量）与 `<SignalName>_SNI`（源节点 ID） | `_CBV` / `_SNI` 缺失或配错，DaVinci 导入直接报错或 NM 行为异常 |
| **③ 应用报文（E2E 保护）** | 四件套：`GenMsgILSupport`、`E2EDataId`、`E2EDataLength`、`E2EProfile` | 四件套配齐才能在 Com 上自动生成 E2E 变体保护 |
| **④ XCP 报文** | **没有任何专属 Attribute**——未配前三类属性且**名字里含 `XCP` 或 `CCP`**，工具链即按 XCP 报文识别 | 误加诊断或应用属性导致识别冲突 |

#### 4. DBC 版本管理与 CDD 起步

- **DBC 版本管理**：DBC 同目录放一个 `.txt` 变更记录：`修改的 DBC 文件 + 修改日期 + 详细变更点`，每次交付/合并前更新。
- **CDD 起步**：无诊断需求时配一个**空 CDD Template + 诊断报文 CAN ID**；有诊断需求时完整配置 Supported Interfaces/Classes、DID、Security Access、Fault Memory、Session/NRC 矩阵。**每次更新 CDD 后必须跑 `Check Consistency`（Error/Warning 必须清零）**，并在 Revision History 记录变更。

### 2.3 Can 与 CanIf 配置

#### 1. 控制器参数：位定时与 TDC

**波特率与 Can bit timing 参数必须依据需求配置，不可凭经验自行设置采样点。**

配置动作：
1. 从需求表读取：仲裁段/数据段波特率、采样点（**典型值 80%**）、SJW、`f_CAN` 时钟；
2. 通过 **DaVinci Configurator** 计算与配置位定时参数组合；
3. 在 `CanControllerConfiguration` 中填入：**Basis Address Enum、位定时三件套（BRP/TSEG1/TSEG2，仲裁段+数据段各一套）、SJW、TDC/SSP**（CanFD 数据段位定时与 TDC 在同页配套配置）。

**演算示例（`f_CAN = 40 MHz`，采样点 80%）**（图见第 3 节 `ch03-9`、`ch03-10`）：
- **仲裁段（500 Kbps）**：位时间 2000 ns，按 80 Tq 设计得 Tq = 25 ns → `BRP = 1`；`0.80 × 80 = 1 + TSEG1` → `TSEG1 = 63 Tq`（DaVinci `Prop Seg = 47, Seg1 = 16`）、`TSEG2 = 16 Tq`、`SJW = 16`。
- **数据段（2000 Kbps）**：位时间 500 ns，按 20 Tq 设计得 Tq = 25 ns → `BRP = 1`；`0.80 × 20 = 1 + TSEG1` → `TSEG1 = 15 Tq`（DaVinci `Prop Seg = 0, Seg1 = 15`）、`TSEG2 = 4 Tq`、`SJW = 4`。

> ⚠️ **TDC 必须开启**：CANFD 数据段的高速位错误检测依赖第二采样点（SSP），**不开启 CAN 控制器 TDC（收发器延迟补偿）会因 SSP 引发错误帧**。TDC 参数（TDCO 偏移）按实际需求与收发器环路延迟配置。

#### 2. 邮箱（Hardware Object：HTH / HRH）

M_CAN 报文缓冲以**邮箱**为单元，DaVinci 中叫 **Hardware Object（HO）**：发送侧 `HTH`、接收侧 `HRH`。

| 对比维度 | **Basic CAN** | **Full CAN** |
| --- | --- | --- |
| 邮箱-报文关系 | 一组邮箱 + **硬件 FIFO**，按 ID 过滤进队 | **一个邮箱绑定一个 CanId** |
| 接收方式 | FIFO 排队，软件逐条取 | 精确匹配，直达 |
| 同 ID 连发 | FIFO 缓冲（深），不易丢 | **无缓冲——上一条没读走就被覆盖** |
| CPU 开销 | 需软件滤波分发 | 硬件精确匹配，开销小 |
| 适用场景 | 报文多、诊断（连发多帧）、负载重 | 固定高频周期报文、资源紧张 |

**选型铁律**：
- **诊断/刷写类**（连发、多帧、吞吐敏感）**必须 Basic CAN + 足够深的 FIFO**——Full CAN 无 FIFO，同 ID 连发时后帧覆盖前帧，多帧诊断（尤其 `BS=0 / STmin=0` 零间隔连续帧）会整段丢失；HO 类型、所属 Can Controller 及邮箱大小在 `CanHardwareObject` / `CanIfHthCfg` 中配置。
- 高负载总线接收一律考虑**增强 Rx FIFO（Enhanced Rx FIFO）**（见 2.7.2）。
- 按报文类型选型：**诊断报文与 NM 报文用 Basic CAN，XCP 报文用 Full CAN**；**应用报文在硬件资源充足时优先 Full CAN**，若配成 Basic CAN 则必须配对应 **CanHwFilter**（`CanHwFilterCode` + `CanHwFilterMask`），挡掉无关 ID 避免不必要的中断负载。

#### 3. 硬件滤波与软件滤波

- **硬件滤波**：配在 Can 模块 HRH 上（`CanHwFilter`：`CanHwFilterCode` + `CanHwFilterMask`）——ID 不匹配的报文硬件层直接丢弃、不产生中断，用于挡垃圾报文省 CPU；
- **软件滤波**：CanIf 的 `RxPduCfg` 里按 `CanIfRxPduCanId` 逐条匹配——决定报文归属哪个 `PduId`；
- **实践原则**：硬件滤波按“需要的 ID 范围”放行，软件滤波精确到每个 Pdu。

#### 4. 收发处理方式（polling vs interrupt）

| 处理方式 | Rx Processing | Tx Confirmation Processing |
| --- | --- | --- |
| **polling** | `Can_MainFunction_Read` 周期读取接收报文 | `Can_MainFunction_Write` 周期确认发送完成 |
| **interrupt** | 接收事件触发 CAN ISR | 发送确认事件触发 CAN ISR |

**结论**：低负载可采用 polling；高负载或低延迟要求选择 interrupt，并在 OS 中配置对应的 CAN ISR。

#### 5. CanIf 关键配置项速览

| 配置组 | 关键项 | 说明 |
| --- | --- | --- |
| `CanIfPublicCfg` | `Tx Buffering` / `Wakeup Check Validation` 等 | 公共开关 |
| `CanIfCtrlCfg` | `Ctrl` → `Can Controller` 映射 | 五步法结论填这里 |
| `CanIfHthCfg` / `HrhCfg` | HO 池 + `CanHwFilter` | 邮箱构型与硬件滤波 |
| `CanIfTxPduCfg` / `RxPduCfg` | `PduId` ↔ `HO/CanId` 映射 + 软件滤波 | DBC 导入自动生成 + 人工核对 |
| `CanIfTrcvCfg` | 收发器唤醒支持 | 休眠唤醒用 |

### 2.4 Com 配置

#### 1. 概念模型

- 信号有**起始位 / 长度 / 字节序 / 符号性**（从 DBC 导入）；信号组用于“整块数据原样搬运”（如 E2E 保护 payload）（图见第 3 节 `ch03-11`）。
- **Com 不认识 CanId**——它只操作 `PduId`；与总线的绑定全靠 PduR 路由表与 CanIf 配置。

#### 2. 传输模式（`ComTxModeMode`）

| 模式 | 触发条件 | 典型用途 |
| --- | --- | --- |
| **PERIODIC** | `ComTxModeTimePeriod` 周期时间到即发 | 周期状态报文 |
| **DIRECT** | 触发事件发生后的**下一次** `Com_MainFunctionTx()` 发出 | 事件/故障报文 |
| **MIXED** | CYCLIC（周期）与 DIRECT（事件）叠加：周期照发，事件到来额外插一帧 | 周期+事件混合报文 |
| **NONE** | Com 不发送，只能由下层通过 `Com_TriggerTransmit()` 取走 | 由下层主动拉取的 PDU |

**三条必配规则**：
- **除 `NONE` 外，所有模式均受最小发送间隔 `ComMinimumDelayTime`（MDT，R4.0 旧称 `ComTxIPduMinimumDelayTime`）约束**：触发密集时按 MDT 排队延后，避免连发刷爆总线；
- **`DIRECT / MIXED` 必须配置重复发送次数 `ComTxModeNumberOfRepetitions`**（`0` = 仅发送 1 次（不重发），`n > 0` = 首次发送后按 `ComTxModeRepetitionPeriod` 额外重发 n 次（共 n+1 次），且每次发送均受 MDT 下限约束）；
- **`NONE` 模式不允许配任何子属性**：`ComTxMode` 下不带 `TimePeriod`、`NumberOfRepetitions`，发送节奏完全由下层调用决定。

#### 3. 接收超时监控与 IPduGroup 控制

- **接收超时监控**：每个受监控信号配 **Rx Timeout 时间**（= 报文周期 × 容差系数，如 2.5 倍）——超时后 Com 置超时标志并回调 `ComTimeoutNotification` 通知应用做失效处理。
- **IPduGroup 通信控制**：Com 收发按组开关（`Com/IPduGroup`），CanSM 启停总线时 ComM 切换 IPduGroup Start/Stop——这是 BswM 通信规则“停发应用报文但 NM 仍在发”的实现基础。

#### 4. DLC 检查（`CANIF_DLC_CHECK` 局限与 Callout 方案）

- **需求**：接收的 Rx 报文 **DLC 无论比预期大还是小都不处理**（防异常报文/篡改）。
- **`CANIF_DLC_CHECK` 局限**：开启后收到 DLC **小于**配置值会丢弃，但 DLC **大于**配置值会**截断处理**，不满足“超长也丢弃”的需求。
- **解决方案**：在 DaVinci 勾选启用 Callout **`Appl_GenericPrecopy`** 做精确过滤：
  1. **报文格式过滤**：应用报文全 CANFD 时，在 DaVinci 手动将 Rx Pdu CanId Type 从 `STANDARD_CAN` 改为 **`STANDARD_FD_CAN`**（29-bit 用 `EXTENDED_FD_CAN`——**DBC 设了 CANFD Standard 也不会自动带过来**），挡掉经典 CAN 同 ID 同 DLC 报文；
  2. **DLC 精确比对 + 格式判断**：在 Callout 中检查实收 DLC 精确等于预期长度，且依据 AUTOSAR `Can_IdType` 编码中的 CAN FD 标志位校验帧格式（16-bit `uint16` 纯标准帧配置下为 Bit 14 即 `0x4000`；一旦工程启用 29-bit 扩展帧即 32-bit `uint32` `Can_IdType` 时，Bit 31 `0x80000000` 为扩展帧标志，CAN FD 标志位必须使用 **Bit 30 即 `0x40000000`**），不匹配则整帧丢弃。

### 2.5 CANFD 配置

#### 1. DLC 映射与 CanTp 的 `SF_DL / FF_DL`

CANFD 的 4-bit DLC 编码 `0~8` 直接映射、`9~15` 非线性映射到 `12 / 16 / 20 / 24 / 32 / 48 / 64` 字节——**CANFD 报文长度只能取这组离散值**。

**CanTp 两类长度区分**（诊断报文适用）：
- **DLC**：总线上帧的 Data Field 总长度（含 PCI 字节）；
- **`SF_DL / FF_DL`**：单帧/首帧里的**有效数据**长度。
- **实例**：诊断请求 `SF_DL = 0x22`（34 字节有效数据）→ 需 2 字节 PCI + 34 字节 Data + **12 字节 Padding** = 48 字节 Data Field → DLC 编码 **14**。

#### 2. ISO CANFD vs non-ISO CANFD

两种规范 CRC 场定义不同，**混用直接产生错误帧**：
- **DaVinci（节点侧）**：**必须勾选支持 ISO CANFD**；
- **CANoe（测试侧）**：在 `CAN Hardware Configuration` 中选对 ISO/non-ISO 模式并与节点一致；
- **症状识别**：物理层正常、ID 正确，但一收 FD 帧就报错误帧 → 先核对两侧 ISO 模式是否一致。

#### 3. 位速率切换与 TDC/SSP 配置

1. 数据段位定时（`DBTP`：`BRP/TSEG1/TSEG2/SJW`）独立于仲裁段配置；
2. **TDC 使能 + TDCO（SSP 偏移）**：在 DaVinci 中配置 `CanControllerSspOffset`，必须结合收发器环路延迟设定。

### 2.6 PduR 路由配置

#### 1. 概念与四类路径配置对照

PduR 是一张编译期生成的**静态路由表**（源模块 `PduId` → 目的模块 `PduId`），运行时零逻辑判断，**每个 PDU 只能有一条产生路径**。

| 路径 | PduR 配置项 |
| --- | --- |
| 应用：`Com ↔ CanIf` | `ComTxPdu→CanIfTxPdu` / `CanIfRxPdu→ComRxPdu`（DBC 导入自动生成） |
| 诊断：`Dcm ↔ CanTp ↔ CanIf` | `DcmRx/TxPdu ↔ CanTp NSdu ↔ CanIf`（CDD 导入自动生成） |
| 网关：`CanIf→CanIf` / `CanTp→CanTp` / 经 `Com` | 网关路由表（Gateway I-PDUs，手工配） |
| XCP：`Xcp→CanXcp→CanIf` | XCP PDU 与 `CanXcp` 绑定 |

#### 2. 多帧应用报文的路由配置实例（`CanTp + CDD`）

**场景**：Main Node（网关 ECU）将 Tester 的**多帧应用报文**请求从 CAN1 转发到 CAN2 的 Sub Node，并将响应送回——不走 Dcm，分段能力由 **CDD + CanTp** 承担（通路对照见第 3 节 `ch03-12`）：

| 方向 | CAN1 | CAN2 | 说明 |
| --- | --- | --- | --- |
| 请求（`Rx@CAN1 → Tx@CAN2`） | `Test_Req (0x7AA)` | `Route_Req (0x7AA)` | Tester→Main→Sub |
| 响应（`Rx@CAN2 → Tx@CAN1`） | `Test_Resp (0x7BB)` | `Route_Resp (0x7BB)` | Sub→Main→Tester |

**六阶段配置流程总览**：

| 阶段 | 工具 | 做什么 | 关键点 |
| --- | --- | --- | --- |
| ① CAN1 侧五层配置 | Configurator | `Ecuc` 新增 PDU → `CanIf`（HO/HRH/RxPdu/TxPdu）→ `CanTp`（Channel+NSdu）→ `Cdd`（PduR 贡献）→ `PduR`（BswModule+RoutingPath） | 每组报文**三个模块各持一份 PDU**（CanIf/CanTp/CDD）；CanTp 每方向**四件 NSdu** |
| ② CAN2 侧重复一套 | Configurator | `Route_Req/Route_Resp` 重复①全部动作 | 网关双侧各自独立通路 |
| ③ 新建 `CddTpHdlr` 组件 | Developer | Application Component → ECU Component 实例化 → Runnable（Init + 20ms 周期）→ 映射 Task | 路由主逻辑在 20ms Runnable |
| ④ 代码移植 | 手工 | 新增/修改文件按清单核对 | SWC Template `CddTpHdlr.c` 拷到 `src/05_CDD/` 后开发 |
| ⑤ 实现五回调 | 手工编码 | `Cdd_Cbk.h` 声明的五个 TP 回调 + 路由六步逻辑 | 发起发送调 `PduR_CddTransmit` |
| ⑥ 测试验证 | CANoe + 调试器 | 函数调用链逐跳断点核对 | 任一跳未到即定位该层配置问题 |

**三个必须理解的概念**：
- **三份 PDU**：`EcucPduCollection` 里每组报文配 3 个 PDU——CDD 名（应用缓冲）、PDU 名（CanIf 收发）、SDU 名（CanTp 分段），同名三层引用；
- **四件 NSdu**：CanTp 每个方向 = 数据 PDU + 流控 PDU——**Rx 方向带 `TxFcNPdu`（收首帧后回 FC）、Tx 方向带 `RxFcNPdu`（收对方 FC）**，流控双向，四件缺一不可；
- **五回调契约**：`Cdd_StartOfReception`（首帧/单帧，定 Rx 缓冲与 FC 窗口）/ `Cdd_CopyRxData`（逐段拷入）/ `Cdd_TpRxIndication`（收完置 `data_ready`）/ `Cdd_CopyTxData`（逐段拷出）/ `Cdd_TpTxConfirmation`（发完释放 Tx 缓冲）。

**20ms Runnable 路由六步**：①处理 CAN1 收到的 Tester 请求 → ②校验并生成 NRC `0x78` pending 响应 → ③CAN1 回 `0x78` 给 Tester → ④请求路由至 CAN2 发 Sub Node → ⑤接收 CAN2 上 Sub Node 响应 → ⑥响应路由回 CAN1 发 Tester。

**扩展（功能寻址 `0x7DF` 路由转发）**：配置侧新增 `Route_Req_FUNC_7DF` 一组 PDU/NSdu/路由（注意 **`Pdu Length` 配 `7` 而非 `8`**，且 `CddPduRUpperLayerTxPdu` 要**手动调整 `PduR Upper Layer Handle Id`**）；代码侧在 `ServiceRequestSupplierNotification_Indication` 中识别功能寻址请求并调 `PduR_CddTransmit` 转发，在 `Cdd_CopyTxData` 中补功能寻址填充逻辑。

#### 3. 路由失败策略

PduR 转发失败（目标队列满/模块未就绪）行为可配：丢弃 / 上报 DET / 通知上层。**必须在设计时显式决定**并记录（推荐默认丢弃 + DET 点亮，便于联调发现漏配路由）。

### 2.7 polling OverRun 丢帧分析

#### 1. 现象、根因与取证

- **现象**：Rx/Tx Confirmation 采用 polling 处理时，高负载/高频发送导致丢帧；若开启 DET，程序反复卡死在 `Det_ReportError`（系统“假死”）。
- **OverRun 机理（S32K FlexCAN 手册）**：接收报文按 ID 匹配逐个查找空闲 MB——前两帧依次占满可用 MB 后，**第三条同 ID 报文到达时已无 `free-to-receive` 的 MB → 直接覆盖最后匹配的 MB，并置其 `CODE = OVERRUN`**。即**缓冲不足且软件来不及取走导致新帧覆盖旧帧**。
- **取证**：核查对应接收邮箱的 **`CS[CODE] == 0b0110 (OVERRUN)`**（或 CanDrv/CanIf Overrun 回调与 DET `CAN_E_DATALOST`），Enhanced Rx FIFO 溢出核查 **`ERFSR[ERFOVF]`**（Bit 30）；注：**`ESR1[ERROVR]`**（Bit 21，偏移 `20h`，图见第 3 节 `ch03-13`）定义为 **Error Overrun**，仅指示总线协议错误标志未清前又检测到新总线错误，不能作为 Rx MB Overrun 的依据。

#### 2. 优化方案与验收

1. **Rx Processing / Tx Confirmation 改 `interrupt`**（DaVinci Can 模块直接切换并配置 OS ISR）；
2. **使能 Enhanced Rx FIFO**（S32K312 实配）：FlexCAN 的 Enhanced RX FIFO 最多缓存 **20 条 CAN FD Message**，CPU 从输出区 `0x2000h–0x204Fh` 读取；通过 `ERFCR[ERFEN] = 1` 使能。**注意 Legacy RX FIFO 与 Enhanced RX FIFO 互斥，不能同时使能**；
3. **验收标准**：高负载注入（如 57% 总线负载 + 连刷 1000 次）无丢帧、无接收溢出（MB `CS[CODE]` 无 `OVERRUN`、`ERFSR[ERFOVF]` 与 `ESR1[ERROVR]` 保持 `0`）。

#### 3. 调试期特殊处理与机理互证

- **调试期开关**：断点单步期间测试板仍持续发 NM 报文，必然触发 OverRun 进而卡死 DET；调试期可临时关闭 CanIf 的 **Overrun Notification** 开关。
- **与 Full CAN 丢帧互证**：Full CAN 邮箱无 FIFO 导致的连发覆盖，与 polling 消费不及时导致的 OverRun，本质同为“**缓冲不足时新帧覆盖旧帧**”；邮箱构型（2.3.2）决定“有没有缓冲”，处理方式（2.3.4）决定“是否来得及消费”，两者必须共同匹配真实总线负载。

## 3. 关键时序与图

### 3.1 CAN 模块配置需求确认

![两路 CAN 硬件框图：TC377TP + 两片 TJA1145 + BE13 ASIC](assets/ch03-1.png)
> 图：从 ECU 硬件框图识别 MCU 型号（TC377TP）、CAN 路数、TJA1145 收发器型号及其 SPI 交互方式，确定 CanTrcv 配置形态。

![CAN Communication 电路：两片 TJA1145AT/FD 对称两路](assets/ch03-2.png)
> 图：从 CAN 收发器原理图提取每路 RXD/TXD、SPI 及唤醒指示网络名，作为反查 MCU 引脚的检索依据。

![MCU 原理图 Port15：I_D_RXD1_M1 落在 P15.1](assets/ch03-3.png)
> 图：在 MCU 原理图 Port15 定位 CAN1 接收网络 `I_D_RXD1_M1` 落于引脚 `P15.1`。

![MCU 原理图 Port22：I_D_RXD2_M1 落在 P22.5](assets/ch03-4.png)
> 图：在 MCU 原理图 Port22 定位 CAN2 接收网络 `I_D_RXD2_M1` 落于引脚 `P22.5`。

![数据手册 P15.1 引脚复用功能表：CAN02_RXDA](assets/ch03-5.png)
> 图：查询 TC377 数据手册 Port 复用表，确认 `P15.1` 对应的 CAN 节点复用功能为 `CAN02_RXDA`。

![数据手册 P22.5 引脚复用功能表：CAN13_RXDC](assets/ch03-6.png)
> 图：查询 TC377 数据手册 Port 复用表，确认 `P22.5` 对应的 CAN 节点复用功能为 `CAN13_RXDC`。

![Table 356：CAN02 行——RXDA=P15.1，SEL=000B，对应 M_CAN2](assets/ch03-7.png)
> 图：查用户手册 Table 356 将 `CAN02_RXDA` 映射到 DaVinci 参数 `Basis Address Enum = M_CAN2`、`Receive Input Selection = b_000`。

![Table 356：CAN13 行——RXDC=P22.5，SEL=010B，对应 M_CAN7](assets/ch03-8.png)
> 图：查用户手册 Table 356 将 `CAN13_RXDC` 映射到 DaVinci 参数 `Basis Address Enum = M_CAN7`、`Receive Input Selection = b_010`。

### 3.3 Can 与 CanIf 配置

![仲裁段位定时推演：500 Kbps、80 Tq、BRP=1、TSEG1=63 Tq、TSEG2=16 Tq](assets/ch03-9.svg)
> 图：展示 `f_CAN = 40MHz`、500 Kbps、采样点 80% 下按 80 Tq 推演 `BRP=1`、`PropSeg=47`、`Seg1=16`、`Seg2=16` 的完整演算与 DaVinci 映射。

![CANFD 数据段位定时推演：2000 Kbps、20 Tq、BRP=1、TSEG1=15 Tq、TSEG2=4 Tq](assets/ch03-10.svg)
> 图：展示 CANFD 数据段 2000 Kbps、采样点 80% 下按 20 Tq 推演 `BRP=1`、`Seg1=15`、`Seg2=4` 的过程，并强调 SSP 偏移须按收发器环路延迟实配。

### 3.4 Com 配置

![Com 概念模型：信号、信号组、I-Pdu、PduR 与 CanIf 的收发关系](assets/ch03-11.svg)
> 图：Com 以 `I-Pdu` 为最小收发单位按位布局打包/解包信号与信号组，自身仅操作 `PduId`，`CanId` 绑定交由 PduR 与 CanIf 完成。

### 3.6 PduR 路由配置

![多帧应用报文路由配置实例：普通 Com 通路与 CanTp + CDD 通路的收发对照](assets/ch03-12.svg)
> 图：对照普通 Com 单帧通路与跨网段多帧应用报文通路，展示双侧 CanTp 分段重组与中间 `CddTpHdlr` 路由转接架构。

### 3.7 polling OverRun 丢帧分析

![ESR1 寄存器 ERROVR 位域定义（S32K 芯片手册）](assets/ch03-13.png)
> 图：S32K FlexCAN 手册中 `ESR1` 寄存器 Bit 21（`ERROVR`，偏移 `20h`）位域定义（指示总线协议错误溢出；实际核查 Rx MB Overrun 须查对应 MB 的 `CS[CODE] == 0b0110 (OVERRUN)`，Enhanced Rx FIFO 溢出须查 `ERFSR[ERFOVF]` Bit 30）。

## 4. 常见问题汇总

### 4.1 Full CAN 邮箱接收诊断请求丢帧

- **问题**：诊断测试中为何偶发“发请求无响应”，且重发一次即恢复？
- **现象**：总线 Trace 显示请求报文已发出，但 MCU 无任何反应（无 NRC、无 PENDING），高负载测试下出现频率显著上升。
- **根因**：诊断请求在 CanIf 侧挂在 **Full CAN 硬件对象**（一报文一专属邮箱），Full CAN **没有 FIFO 缓存**；同 ID 报文接连到达时后帧**直接覆盖**前帧。多帧诊断等待连续帧期间若 CanTp 尚未取走前帧，数据即丢失导致 SN 校验失败、Rx Connection 重置，请求未达 Dcm。
- **解决**：将诊断请求与响应的硬件对象改为 **Basic CAN + Rx FIFO**，缓存连续到达的帧。
- **预防**：邮箱构型评审严格执行选型铁律——凡多帧突发/诊断/刷写/NM 报文一律配 Basic CAN + 足够深 FIFO，禁止使用无缓冲的 Full CAN。

### 4.2 OTA 鲁棒性用例 BS=0/STmin=0 偶发 0x36 无响应：Full CAN 无 FIFO

- **问题**：OTA 自动化测试在 `BS=0 / STmin=0`（零间隔连续流控）压测下，为什么偶发某块 `0x36` 数据传输无响应？
- **现象**：单帧或低频诊断正常，一到连续流控零间隔刷写压测就随机丢帧并中断升级。
- **根因**：与 4.1 同机理在高强度 OTA 场景下的暴露——诊断请求配在 **Full CAN 邮箱**，DaVinci 下 **Full CAN 无法配置 FIFO**；`BS=0 / STmin=0` 下连续帧零间隔涌入，新帧直接覆盖未消费的旧帧，CanTp SN 校验失败并重置接收连接。
- **解决**：将诊断报文改配 **Basic CAN** 并使能 **Enhanced Rx FIFO**（FlexCAN 提供 20 条 CANFD 缓存），实测连刷 1000 次全数通过。
- **预防**：OTA 刷写准入前必须在 `BS=0 / STmin=0` + 高总线负载组合下做连续帧压力回归，并核查诊断 HRH 的 FIFO 深度与处理方式。

### 4.3 polling 收发高负载 OverRun 丢帧 + DET 卡死

- **问题**：S32K312 平台总线负载升高后为何出现丢帧，且开启 DET 后程序直接卡死？
- **现象**：高负载注入后报文丢失，调试器挂起发现程序反复停在 `Det_ReportError`，表现为系统“假死”。
- **根因**：Can 收发处理配置为 **polling**，高负载下软件来不及取走报文，FlexCAN 匹配算法找不到 `free-to-receive` 的 MB，新报文覆盖最后使用的 MB 并置 `CODE = OVERRUN`（核查对应 MB 的 `CS[CODE] == 0b0110 (OVERRUN)` 或 Enhanced Rx FIFO `ERFSR[ERFOVF]` Bit 30 确认；注：`ESR1[ERROVR]` Bit 21 仅指示总线协议错误溢出）；DET 开启时每次 OverRun 都上报 `Det_ReportError`，高频错误风暴将 DET 路径彻底堵死。
- **解决**：① 使能 **Enhanced Rx FIFO**（`ERFCR[ERFEN]=1`，最多存 20 条 CANFD 报文，注意与 Legacy FIFO 互斥不可同开）；② 将 Can Rx/Tx Processing 由 polling 切换为 **interrupt** 并按芯片手册配好 OS ISR 与中断源；③ 调试断点期可临时关闭 CanIf 的 **Overrun Notification** 防止 NM 报文触发误报卡死。
- **预防**：主力通信总线优先采用 interrupt + Enhanced Rx FIFO 组合，联调验收时以高负载压测并检查 MB `CS[CODE]` 无 `OVERRUN`、`ERFSR[ERFOVF]` 与 `ESR1[ERROVR]` 恒为 0。

### 4.4 CANIF_DLC_CHECK 对超长报文截断而非丢弃

- **问题**：CanIf 已开启 `CANIF_DLC_CHECK`，为何应用仍收到超过 I-Pdu 配置长度的异常报文且未整帧丢弃？
- **现象**：总线上注入比配置 DLC 更长的报文或经典 CAN 同 ID 报文时，超长字节被截断后交付上层，导致应用数据被静默破坏；DBC 设了 CANFD 后接收侧依然放行经典 CAN 帧。
- **根因**：`CANIF_DLC_CHECK` 仅保证“长度不小于配置值”（小于丢弃、**大于时截断交付**），不具备精确等长过滤能力；同时 DBC 中的 Message Type 或手工改 CanId **不会自动同步** CanIf 接收侧的 FD CanId 类型配置（`CanIfRxPduCanIdType` 仍可能停留在 `STANDARD_CAN`）。
- **解决**：在 DaVinci 启用 CanIf Rx Callout（`Appl_GenericPrecopy`），在回调中显式校验 **DLC 精确相等** 与 **帧格式匹配**，不满足则整帧过滤丢弃；对 FD-only 应用 PDU，手动将 `CanIfRxPduCanIdType` 改为 `STANDARD_FD_CAN`（29-bit FD 用 `EXTENDED_FD_CAN`），并利用软件层 `Can_IdType` 的 CAN FD 标志位加以区分（16-bit `uint16` 配置用 `0x4000`；32-bit `uint32` 支持扩展帧配置下必须用 `0x40000000`）。
- **预防**：DBC 导入后建立 `CanIfRxPduCanIdType` 人工复核项；若安全或客户规范要求“超长亦丢弃”，一律在 Callout 层实现精确 DLC + 格式双校验。

### 4.5 Receive Input Selection 配错导致 CAN 接收完全失效

- **问题**：eBooster vCan1 物理总线、收发器供电与控制器状态均正常，CANoe 可见报文，为何应用层始终收不到任何信号？
- **现象**：Can 控制器处于 STARTED，物理层波形正常，但 MCU 侧完全不触发接收中断、应用信号无更新。
- **根因**：TC377 引脚支持多路复用至不同 M_CAN 节点；实例中 `P13_0/P13_1` 实际对应 **CAN Module1 Node0**（DaVinci 中为 **`M_CAN4`**），且 `Receive Input Selection` 须选 **`011B`**。若仅核对到逻辑通道名而未按芯片手册 Table 356 逐一落到 `Basis Address Enum` 与 `RXSEL`，就会造成控制器基址与输入多路选择器不匹配，接收链路无法命中。
- **解决**：严格按“原理图网络名 → MCU 引脚 → 数据手册复用功能 → 用户手册 Table 356（M_CAN 节点 + RXSEL）→ 中断源”五步法逐项核对，将 vCan1 的 `Basis Address Enum` 修正为 **`M_CAN4`**、`Receive Input Selection` 修正为 **`011B`**，复测接收中断与报文链路恢复。
- **预防**：禁止凭经验或通道序号猜填 M_CAN 号与 RXSEL，所有 Can 控制器硬件映射必须保留五步法输出清单以供同行评审。

## 5. 踩坑清单 / 经验法则

- [ ] **配 CAN 先开原理图，执行五步法输出清单**：每路 CAN 的 `Basis Address Enum`、`Receive Input Selection`、`IfxSrc_reg.h` 中断源必须可追溯到原理图网络名、Port 复用表与 Table 356。
- [ ] **DBC 先按 Vector Legacy Rules 净化再导入**：删除 J1939/OSEK direct 等冗余 Attribute，确保四类报文属性互不冲突；NM 报文必须核对 `_CBV` 与 `_SNI` 信号。
- [ ] **每次更新 CDD 必跑 Check Consistency**：Error 与 Warning 必须清零后再生成 BSW 代码。
- [ ] **位定时按需求严格演算，CANFD ≥2Mbps 必开 TDC**：不可拍脑袋改采样点；TDC 的 TDCO/SSP 偏移需结合收发器环路延迟实配。
- [ ] **邮箱选型铁律（Basic vs Full CAN）**：诊断/刷写/NM 报文必用 Basic CAN + 足够深 FIFO（高负载用 Enhanced Rx FIFO）；XCP 用 Full CAN；应用报文若用 Basic CAN 必配 `CanHwFilter`。
- [ ] **Com 传输模式与 MDT 约束**：除 `NONE` 外所有模式均受 MDT 约束，`DIRECT/MIXED` 必配 `NumberOfRepetitions`，`NONE` 禁止配任何子属性。
- [ ] **防超长截断与经典 CAN 串入**：`CANIF_DLC_CHECK` 对超长报文截断不丢弃，严格等长需求必须通过 `Appl_GenericPrecopy` + 手动改 `STANDARD_FD_CAN` + 校验 `0x4000`（16-bit `Can_IdType`）/ `0x40000000`（32-bit `Can_IdType`）FD 标志兜底。
- [ ] **对齐 ISO CANFD 模式**：DaVinci 节点侧与 CANoe 测试侧必须同为 ISO CANFD，一收 FD 帧就报错误帧先查此项。
- [ ] **多帧应用报文路由（CanTp + CDD）核对三四五**：每组报文三份 PDU、CanTp 每方向四件 NSdu、CDD 五回调契约；`0x7DF` 功能寻址路由 `Pdu Length` 配 `7` 且手动调整 Handle Id。
- [ ] **高负载防 OverRun 丢帧与 DET 堵死**：主力通道切 `interrupt` + `Enhanced Rx FIFO`（与 Legacy 互斥），用对应 MB 的 `CS[CODE] == 0b0110 (OVERRUN)` 或 `ERFSR[ERFOVF]` Bit 30 取证（`ESR1[ERROVR]` Bit 21 仅反映协议错误溢出）；断点调试期可暂关 Overrun Notification。

## 6. 关联概念卡

- CAN 驱动与接口层：[01-CanDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md) ｜ [03-与CanIf-LinIf集成](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/03-与CanIf-LinIf集成.md) ｜ [04-中断与轮询模式](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/04-中断与轮询模式.md) ｜ [06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md)
- 通信服务栈与路由：[01-Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) ｜ [02-PduR](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/02-PduR.md) ｜ [03-CanSM](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/03-CanSM.md) ｜ [07-CanTrcv](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/07-CanTrcv.md) ｜ [01-CanTp分段15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)
- 位定时、CAN-FD 与数据库：[02-位时序与采样点](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/02-位时序与采样点.md) ｜ [01-FD帧与BRS](../../../05-汽车网络通讯/1-L1基础/CAN/CAN-FD/01-FD帧与BRS.md) ｜ [01-DBC](../../../05-汽车网络通讯/1-L1基础/通讯数据库/01-DBC.md) ｜ [02-CDD与CANdela](../../../06-诊断与标定/2-L2进阶/诊断数据库/02-CDD与CANdela.md)
- 硬件引脚、芯片手册与复杂驱动：[01-Port配置](../../../04-MCAL与外设驱动/1-L1基础/Port与Dio/01-Port配置.md) ｜ [01-收发器选型TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md) ｜ [01-CDD定位与边界](../../../04-MCAL与外设驱动/2-L2进阶/CDD设计方法论/01-CDD定位与边界.md) ｜ [01-TC377-UM](../../../13-标准与书籍笔记/7-阅读笔记/芯片手册/01-TC377-UM.md) ｜ [02-S32K-RM](../../../13-标准与书籍笔记/7-阅读笔记/芯片手册/02-S32K-RM.md)
