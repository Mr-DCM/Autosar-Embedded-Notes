# 01-AUTOSAR架构与工程搭建

> 一句话定位：从“两层供应商”分层边界出发，贯通 AUTOSAR CP 工具链、CAN 报文收发与特殊链路、ECU 供电唤醒硬件链、工程目录边界及从零建工程到上电启动的全景实战指南。
> 等级：L2 ｜ 前置：[01-分层架构](../../../07-AUTOSAR架构/1-L1基础/架构总览/01-分层架构.md)、[01-DaVinci-Configurator](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/01-DaVinci-Configurator.md)、[02-上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md) ｜ 来源：[《AutoSAR CP开发学习资料》第1章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-1-章-AUTOSAR-架构与开发环境总览)

## 1. 本章在项目中的位置

本章从全栈协同视角建立 AUTOSAR CP 工程全局观：厘清应用层、RTE、BSW 与 MCAL 的“两层供应商”边界，打通工具链、报文收发全链路、ECU 供电唤醒硬件链及从零建工程到上电启动主干。底层原理详见 [01-分层架构](../../../07-AUTOSAR架构/1-L1基础/架构总览/01-分层架构.md)、[01-DaVinci-Configurator](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/01-DaVinci-Configurator.md) 与 [02-上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)。

## 2. 实施步骤 / 配置流程

### 2.1 AUTOSAR CP 分层架构与“两层供应商”边界

AUTOSAR CP 通过**标准化分层 + 接口契约**解决应用与硬件强耦合、更换芯片或供应商即推倒重来的问题：

1. **应用与硬件解耦**：应用软件（SWC）不直接访问寄存器，通过标准化接口调用基础软件（BSW）服务；
2. **模块可替换**：BSW 模块接口标准化，理论上不同厂商驱动可互换，大幅降低迁移与学习成本；
3. **OEM 与 Tier1 契约化协作**：OEM 提供通信矩阵与诊断需求（DBC/CDD/ARXML），Tier1 在标准工具链上实现并交付可验证产物。

**架构边界关键理解**（三层总图与 BSW 模块地图见第 3 节 `ch01-1`、`ch01-2`）：
- **越往上离业务越近，越往下离芯片越近**：上层只认接口不认硬件，下层只认硬件不认业务；
- **RTE 是“总机”**：所有跨层通信经 RTE 转接，使 SWC 迁移与 BSW 替换互不影响；
- **“两层供应商”结构**：MCAL 采用芯片原厂包（如英飞凌 MC-ISAR：Adc/Port/Spi/Can 等），BSW 服务层采用协议栈包（如 Vector MICROSAR SIP），两者由 ECU 抽象层（CanIf/CanTrcv/IoHwAb/MemIf 等）衔接；CDD 复杂驱动用于非标外设直通或高速旁路。

### 2.2 工具链与标准开发流程

量产开发围绕“输入数据库 → 基础软件包 → 配置生成 → 编译调试 → 标定测试”形成工具链闭环（图见第 3 节 `ch01-3`）：

| 环节 | 工具 / 软件包 | 核心作用 |
| --- | --- | --- |
| **输入文件** | `CANdb++` / `CANdelaStudio` / `ARXML` | 编辑与审查 DBC（通信矩阵）、CDD（DID/DTC/诊断服务）及系统端口描述 |
| **基础软件包** | `Vector SIP` + `Infineon MCAL` | 提供 MICROSAR 静态代码与芯片底层驱动包 |
| **配置生成** | `DaVinci Configurator` / `DaVinci Developer` / `EB tresos` | 配置 BSW 与 MCAL 生成配置代码；设计 SWC 端口与 Runnable→Task 映射 |
| **编译 / 调试** | `HighTec` 编译器 + `Lauterbach Trace32` / `UDE` | 编译生成 Hex/ELF；JTAG 硬件断点、内存检查与 BMHD 改写 |
| **仿真 / 标定** | `CANoe` / `CANape` | 总线剩余仿真与诊断测试；基于 A2L + ELF 的 XCP 标定与 DAQ 测量 |

**以“新增一路 CAN 通信”为例的标准开发流程（8 步，图见第 3 节 `ch01-4`）**：
1. **需求输入**：收集通信矩阵/DBC、诊断需求（CDD）、ARXML 与网络管理需求；
2. **基础文件规范化**：按规范核对 DBC 属性并输出开发用 DBC，命名约定 `项目_节点_通道_日期`（如 `XXX_IBC_CHS1_260123`）；
3. **BSW 配置**：在 DaVinci Configurator 导入 DBC 自动生成 `Com`/`CanIf` 基础项，再按 `Can → CanIf → Com → PduR → ...` 补齐手工配置；
4. **代码生成**：工具生成配置 C 文件（`*_PBCfg.c` 等），与 SIP 静态代码合流；
5. **应用开发**：DaVinci Developer 设计 SWC、生成 RTE 并实现应用业务逻辑；
6. **集成编译**：通过编译脚本调用 HighTec 编译，解决链接与内存布局问题；
7. **联调测试**：CANoe 剩余总线仿真与诊断控制台验证、CANape 测量；
8. **交付评审**：输出并核对生成物清单（`hex` / `a2l` / `DBC` / 变更说明）。

> ⚠️ **禁止手改生成代码**：所有 `*_PBCfg.c`、EB 生成的 `*.c` 一律禁止手改，需改行为时必须回对应工具修改配置后重新生成。

### 2.3 报文的完整收发旅程与特殊报文差异

#### 1. 发送方向逐站职责（图见第 3 节 `ch01-5`）

1. **SWC / RTE**：应用只负责调用 `Rte_Write_<Port>_<Signal>` 把值写进端口，不关心何时发送与如何打包；RTE 生成代码完成数据复制与触发；
2. **Com**：信号→报文的“打包车间”，完成信号装入 I-PDU、按传输模式（周期 `PERIODIC` / 事件 `DIRECT` / `TRIGGERED` 混合）决策发送时机、并在接收侧执行超时监控。**发送的最小单位是 I-PDU 而不是信号**；
3. **PduR**：编译期生成的**静态路由表**。Com 仅传递 `PduId`，PduR 查表决定送往 `CanIf`、`CanTp` 或 `LinIf`（含网关路由），运行时零判断成本；
4. **CanTp**：传输层。**单帧有效容量上限：经典 CAN 7 字节（8B 扣 1B SF N_PCI）、CAN FD 62 字节（64B 扣 2B 扩展 SF N_PCI）**，超长才走多帧：首帧 `FF` 带总长 → 接收方回流控 `FC`（给出 `STmin` / 块大小 `BS`）→ 连续帧 `CF` 逐段发送并带 `SN` 序号防丢帧错序；
5. **CanIf**：CAN 硬件抽象层。向上统一 `CanIf_Transmit` 接口（屏蔽不同芯片控制器差异），管理发送邮箱池（`HTH`）、执行**软件滤波**（按 `CanIfRxPduCanId` 逐条匹配）并统一控制器模式切换（Start/Stop/Sleep）；
6. **Can（MCAL）**：直接操作 M_CAN 寄存器：写邮箱、配位时序、开关中断、检测 BusOff，并在接收侧 `HRH` 上完成**硬件滤波**。

#### 2. 接收方向两级滤波与高频坑（图见第 3 节 `ch01-6`）

- **两级滤波分工与排查口诀**：
  - **硬件滤波在 `Can`（MCAL）层**：`HRH` 上配置 `CanHwFilterCode` / `CanHwFilterMask`，纯为节省 CPU（不匹配的 ID 被硬件直接丢弃，**连 Can Rx ISR 都不会触发**）；
  - **软件滤波在 `CanIf` 层**：按 `CanIfRxPduCanId` 逐条匹配，决定报文归属哪个 `PduId` 与上层模块；
  - **排查口诀**：“收到报文但应用没数据” → 查 `CanIf` 软件滤波是否配了该 ID；“连 Rx 中断都没有” → 查 `CanHwFilter` 是否将其滤掉。
- **接收的两个高频坑**：
  - **polling vs 中断**：高负载下 polling 会 OverRun 丢帧（实测案例：总线 57% 负载时 polling 连丢诊断请求，改为中断接收 + 增强 Rx FIFO 后解决）；
  - **Full CAN vs Basic CAN 邮箱**：Full CAN 无 FIFO 缓冲，多帧连发时后帧覆盖前帧（诊断/刷写类连发请求高发）；Basic CAN + 深队列才能抗连发。

#### 3. 特殊报文链路差异与 NM `TriggerTransmit` 机制

| 报文类型 | 链路差异 |
| --- | --- |
| **应用单帧报文** | `Com → PduR → CanIf → Can`（最短路径） |
| **诊断报文** | `Dcm`（服务状态机）`→ PduR → CanTp`（分段）`→ CanIf` |
| **NM 网络管理报文** | `CanNm` 产生/消费，经 `PduR → CanIf`（**不走 Com 常规收发路径，也不经 CanTp**——一般为 8 字节单帧；user data 可借 Com 的 `TriggerTransmit` 填充；**网关节点也不转发 NM 报文**） |
| **XCP 报文** | `Xcp → CanXcp → PduR → CanIf`（DAQ 测量数据同路） |
| **跨总线路由** | `Com / Cdd → PduR → (CanTp) → 另一路 CanIf`（网关） |

**NM 报文与 Com 的关系**：
- NM PDU 的**调度权始终在 `CanNm`**（何时发、状态机迁移均由 `CanNm` 控制），Com 的 `MainFunctionTx` 周期打包路径不参与；
- NM PDU 中的 **user data 部分可配置为 Com 信号**，由应用 SWC 通过 RTE 写入（如 PNC 请求位）；
- 发送瞬间采用 **`TriggerTransmit` 机制**：`CanNm_TriggerTransmission` → `PduR_CanNmTriggerTransmit`（按 CanNm I-PDU handle 查路由转至上层 IF）→ `Com_TriggerTransmit` 将 user data **拷贝**进 `SduDataPtr` 缓冲（返回契约：`E_OK` = 已拷贝且 `SduLength` 有效；`E_NOT_OK` = 未拷贝，如 PduR 未初始化/句柄无效/缓冲过小）。
- 一句话：**NM 报文的“发车权”在 `CanNm`，“装货”（user data）在发送瞬间向 `Com` 现取**；且 **每个 PDU 只能有一条产生路径**，PduR 是所有 PDU 的唯一枢纽。

### 2.4 ECU 硬件架构常识

#### 1. 电源树与休眠唤醒硬件基础（图见第 3 节 `ch01-7`）

- **电源树三段供电链**：
  1. **收发器常电链**：`KL30` 常电直接给 CAN 收发器供电（示例 `TJA1145`）——即使 SBC 与 MCU 均断电，收发器仍保留供电以监听总线唤醒；
  2. **SBC 供电链**：收发器检测到活动拉高 `INH` 后，一方面使能开关电源输出 12V 给 SBC 供电（示例 `TLF35584`），另一方面拉高 SBC 的 `ENA` 引脚（上升沿有效）；`KL15` 本地唤醒源同样接入该唤醒输入；
  3. **MCU 供电链**：SBC 上电切至 `INIT` 后使能 `QUC` 输出 3V3 给 MCU（示例 `TC377`）——**SBC 供不供电决定 MCU 生死**。
- **两类唤醒与休眠反方向流程**：
  - **总线唤醒（被动唤醒）**：收发器在 `Sleep` 检测到总线扰动 → 切 `Standby` 并拉高 `INH` → 开关电源供 12V 且 `ENA` 上升沿触发 SBC 上电至 `INIT` → 使能 `QUC` 3V3 → MCU 上电并识别有效唤醒源（CAN 唤醒 / KL15）；
  - **本地唤醒**：`KL15` 点火信号拉高 SBC `ENA` → SBC 使能 `QUC` 供 MCU 上电 → MCU 识别 `KL15` 为本地唤醒源；
  - **休眠下电（反方向）**：MCU 确认无有效唤醒源并延时等待后：① CAN 收发器由 `Normal → Standby`，最后在 `EcuM_AL_SwitchOff` 中由 `Standby → Sleep`（`INH` 拉低）；② MCU 经 SPI 向 SBC 下发休眠指令，SBC 由 `Normal → Standby` 并关闭 `QUC` 输出 → MCU 断电，全车静默。

> ⚠️ 链路任一环异常即表现为“休眠电流大”或“唤醒异常”。真实教训：① SPI/DMA 中断未配置，导致 SBC 初始化失败、休眠指令发不出去；② TJA1145 唤醒标志未清除，收发器持续误报唤醒事件导致 MCU 反复复位不睡。

#### 2. TC3xx 硬件常识速查

| 项目 | 关键特性 |
| --- | --- |
| **内核** | `TC1.6.2P` 三核（含锁步核），TC377 主频约 200MHz |
| **Flash** | `PFlash`（程序区，32B 页编程，物理擦除态 **`0x00`**，带地址折叠 ECC，直接读已擦除未编程页会触发 ECC Trap）+ `DFlash0`（数据区，8B 页，物理擦除态 `0x00`） |
| **EVADC** | 增强型 ADC，支持多组 Group 硬件触发 |
| **GTM** | 通用定时器模块（TIM/TOM/ATOM 等），用于 ADC 触发与 PWM 生成 |
| **M_CAN** | 多路 CAN 控制器，硬件邮箱资源固定 |
| **BMHD** | Boot Mode Header 启动头，决定芯片从哪个 Bank 启动 |

#### 3. 收发器与 SBC 速览

- **TJA1145（NXP）**：高速 CAN 收发器，支持局部网络唤醒（PN）。芯片模式通过模式控制寄存器（`0x01`）切换，CAN 收发模式通过 CAN 控制寄存器（`0x20`）的 `CMC` 位域控制，总线唤醒使能通过 **`0x23`（Transceiver Event Enable，含 `CWE`）** 配置，唤醒状态标志位于 **`0x63`（Transceiver Event Status，`TES`/`CW`）**（注：`0x03` 实为只读 Main Status 寄存器）；注意与 `TCAN1145` 寄存器地址映射**不同**，驱动移植勿混用。
- **TLF35584（Infineon）**：集多路电源、安全监控与看门狗于一体的 SBC。核心设计原则：**“POR 默认值 ≠ 应用正确值，每个监控器必须回答谁去喂它”**（实测教训：`ERR` 监控使能后无人喂，芯片卡在 `INIT → NORMAL` 迁移不放行）。

### 2.5 从零搭建 ECU 工程与上电启动链

#### 1. 工程代码组成与只读边界（图见第 3 节 `ch01-8`）

| 目录 | 内容 | 维护属性 |
| --- | --- | --- |
| `01_ASW/` | 应用层 SWC 业务逻辑实现 | 手写代码 |
| `02_RTE/` | RTE 调度与端口转接代码 | 工具生成（**只读**） |
| `03_BSW/` | Vector SIP 静态代码 + DaVinci 生成配置代码 | 静态库 + 工具生成（**只读**） |
| `04_HWAB/` | 硬件抽象应用层（`IoHwAdc` / `IoHwDio` / `IoHwPwm`） | 手写代码 |
| `05_CDD/` | 复杂驱动模块代码 | 手写代码 |
| `06_MCAL/` | MCAL 静态代码 + EB / DaVinci 生成配置 | 静态库 + 工具生成（**只读**） |
| `06_SAFETPACK/` | 功能安全包（有功能安全需求项目配置） | 第三方包 |
| `07_PUBLIC/` / `08_MISC/` | 通用配置与杂项配置 | 配置 |
| `09_LINK/` | 链接脚本（内存分区映射） | 手写 / 配置 |

#### 2. 从零搭建 ECU 工程十步总览（图见第 3 节 `ch01-9`）

1. **环境对齐**：安装并对齐 Vector SIP + Infineon MCAL + 三方工具版本；
2. **新建工程**：在 DaVinci Configurator 中新建 ECU 工程；
3. **导入基础文件**：导入 DBC 与 CDD，自动生成基础通信和诊断协议栈配置；
4. **配置 MCAL**：确认 DaVinci Configurator 已导入 EB tresos 接口后，配置 MCAL 各外设模块；
5. **细化通信栈**：按 `Can → CanIf → Com → PduR → ComM → CanNm → CanSM` 逐模块细化邮箱、滤波与路由；
6. **配置诊断栈**：在 `Dcm` / `Dem` 中配置 UDS 服务、会话、安全与 DTC；
7. **配置系统栈**：配置 `EcuM` / `BswM` 的唤醒源与模式规则；
8. **配置 OS 与映射**：完成任务划分、周期、优先级及 DaVinci Developer 中的 `Runnable → Task` 映射；
9. **生成与编译**：全量生成代码 → 自写脚本调用 HighTec 编译 → 烧录至目标板；
10. **联调验收**：CANoe 剩余总线仿真逐项验证通信、NM 与诊断功能。

#### 3. 上电后软件启动流程（EcuM Flex，图见第 3 节 `ch01-10`）

1. **硬件复位（POR）→ BMHD 校验 → Startup 汇编**：校验 BMHD 决定启动 Bank，完成时钟、栈、向量表与 CSA 初始化；
2. **`main` → `EcuM_Init` → `StartOS`**：执行 `DriverInitListZero` / `One`（初始化 MCU、Port 等基础 MCAL）后启动 OS，自启动 `Default_Init_Task`；
3. **`InitTask` → `EcuM_StartupTwo`**：依次执行 `SchM_Start`、`SchM_Init` → `BswM_Init`（尾部 `INIT_AL_Initialize` ActionList 按序初始化：`WdgM → CanTrcv → Can → CanIf → Com → PduR → CanSM → CanNm → Nm → CanTp → Xcp → NvM_Init → NvM_ReadAll（callout 内轮询至完成）→ ComM → Dcm → Dem → Rte_Start`）→ `SchM_StartTiming` → `EcuM` 置 `RUN` → `TerminateTask`；
4. **应用任务与 `BswM` 周期调度**：应用任务首次运行先一次性执行各 SWC 的 `Init Runnable`，随后进入 `for(;;) WaitEvent` 事件循环响应 Alarm 触发周期 Runnable；`BswM_MainFunction` 周期仲裁驱动 `RUN` 态模式管理（ESH 状态机）。

## 3. 关键时序与图

### 1.1 AUTOSAR CP 分层架构

![AUTOSAR CP 分层架构总图](assets/ch01-1.svg)
> 图：总览 ASW、RTE、BSW 服务层、ECU 抽象层、MCAL 与硬件层职责，标示 CDD 旁路及 `Port`/`I-PDU`/`L-PDU` 层间接口契约。

![BSW 模块地图](assets/ch01-2.svg)
> 图：按通信、系统、诊断、存储、标定五大功能域聚类 BSW 核心模块职责，并明确 NM 报文不参与网关路由边界。

### 1.2 工具链与开发流程

![工具链全景图](assets/ch01-3.svg)
> 图：串联 DBC/CDD/ARXML 输入、Vector SIP + Infineon MCAL、DaVinci/EB 配置生成、HighTec/Trace32 编译调试及 CANoe/CANape 联调闭环。

![标准开发流程](assets/ch01-4.svg)
> 图：以新增 CAN 通信为例拆解需求输入、DBC 命名检查、BSW 配置、代码生成、应用开发、编译、联调到交付的八步主线。

### 1.3 一个报文的完整旅程

![发送方向](assets/ch01-5.svg)
> 图：追踪信号经 SWC/RTE、Com 打包 IPdu、PduR 静态路由、CanIf 申请 HTH 到 Can 写邮箱发送的完整路径及 TxConfirmation 回调链。

![接收方向](assets/ch01-6.svg)
> 图：展示 Can 层 `CanHwFilter` 硬件滤波与 CanIf 层 `CanIfRxPduCanId` 软件滤波的两级分工，并给出“无数据 vs 无中断”排查口诀。

### 1.4 ECU 硬件架构常识

![典型 ECU 硬件框图](assets/ch01-7.svg)
> 图：呈现 `KL30` 常电、`KL15` 唤醒、CAN 收发器（TJA1145）`INH` 控制开关电源、SBC（TLF35584）`ENA/QUC` 供电及 MCU（TC377）休眠下电硬件链。

### 1.5 从零搭建一个ECU 工程

![工程代码组成](assets/ch01-8.svg)
> 图：划分可编译 ECU 工程 `01_ASW` 到 `09_LINK` 目录边界，清晰区分手写代码、工具生成只读目录、配置文件与第三方安全包。

![搭建步骤总览](assets/ch01-9.svg)
> 图：总览从环境版本对齐、新建工程、导入 DBC/CDD、MCAL 与三栈配置、OS 映射到编译烧录及 CANoe 联调的十步流程。

![上电后软件启动流程](assets/ch01-10.svg)
> 图：展示 TC377 从 POR/BMHD、Startup 汇编、`EcuM_Init`、`StartOS`、`EcuM_StartupTwo` 到 `INIT_AL_Initialize` 模块初始化序及任务调度的全链。

## 4. 常见问题汇总

*注：原书第 1 章未单设常见问题汇总小节，以下 3 条排查案例从本章报文链路、硬件对接与工程搭建实录中提炼。*

### 4.1 CAN 报文收不到信号或连 Rx 中断都未触发

- **问题**：总线已可见报文发送，但应用 SWC 读不到信号更新，甚至完全进不去 Can Rx 中断。
- **现象**：CANoe Trace 显示报文正常出现在总线上，MCU 侧表现为两种形态：① `Can` Rx ISR 有触发但应用信号始终不刷新；② 断点挂在 Can Rx ISR 上完全不命中，或高负载下偶发漏收连续报文。
- **根因**：① 硬件滤波与软件滤波错配：`Can` 层 HRH 的 `CanHwFilterCode`/`CanHwFilterMask` 滤掉了目标 ID，导致硬件直接丢弃、连 Rx ISR 都不产生；或硬件放行但 `CanIf` 的 `CanIfRxPduCanId` 未匹配/路由未挂好，导致报文进不了 `Com`；② 高负载下（如 57% 总线负载）使用 polling 引发 OverRun 丢帧，或诊断连发帧使用了无 FIFO 的 Full CAN 邮箱导致后帧覆盖前帧。
- **解决**：按口诀分级定位：无 Rx 中断优先核对 HRH 的 `CanHwFilterCode`/`Mask`；有中断无数据核对 `CanIfRxPduCanId` 与 `PduR` 路由；高负载或连续帧场景改用**中断接收 + Basic CAN 深队列 / 增强 Rx FIFO**。
- **预防**：新建 CAN 通道时将两级滤波对照清单与邮箱选型（连发用 Basic CAN + FIFO）纳入联调准入检查。

### 4.2 休眠不下电、唤醒反复复位或 SBC 卡在 INIT→NORMAL

- **问题**：软件执行休眠下电后 ECU 未真正掉电、反复复位重启，或上电卡在 SBC 状态迁移。
- **现象**：停止发送 NM 与撤销 KL15 后 MCU 未断电或周期性复位重启；或者 SBC 上电后停在 `INIT` 状态无法进入 `NORMAL` 放行系统正常运行。
- **根因**：① 工程中未配置 SPI/DMA 中断，导致 SBC 驱动初始化失败，下电末尾通过 SPI 发送的休眠指令无法发出；② `TJA1145` 总线唤醒标志未清除，进入待机后收发器持续误报唤醒事件触发 MCU 反复复位；③ `TLF35584` 沿用 POR 默认监控配置（如使能了 `ERR` 监控但软件未喂狗/未响应），或移植时混用了 `TJA1145` 与 `TCAN1145` 的寄存器映射。
- **解决**：补全 SPI/DMA 中断配置确保 SBC 通信正常；在休眠前/初始化流程显式清除 TJA1145 唤醒标志；逐项核对 TLF35584 各已使能监控器与软件喂狗/ERR 引脚响应路径，确认收发器型号寄存器映射匹配。
- **预防**：牢记“POR 默认值 ≠ 应用正确值，每个监控器必须回答谁去喂它”，在硬件Bring-up阶段同步联调 SPI/DMA 中断、收发器清标志与 SBC 状态机。

### 4.3 手改生成代码被覆盖或 NM 报文配置冲突

- **问题**：调试时直接修改的驱动/配置代码在重新生成后失效，或新增 NM 报文无法按预期发送 user data。
- **现象**：前期临时修复的通信行为在工具重新生成代码后回退复现；或配置 NM 报文 user data 后出现编译/路由冲突、无法由 `CanNm` 正常触发发送。
- **根因**：① 直接修改了 `02_RTE/`、`03_BSW/`（`*_PBCfg.c`）、`06_MCAL/`（EB 生成 `*.c`）等只读生成目录；② 将 NM 报文误按普通应用报文配置到 `Com` 周期发送路径，或同一 PDU 挂接了多条产生路径，未正确配置 `CanNm → PduR → Com` 的 `TriggerTransmit` 路由。
- **解决**：严格回退只读生成目录的手工改动，回到 DaVinci Configurator / Developer / EB tresos 修改配置并重新生成；将 NM 报文发送调度归属 `CanNm`，若需填充 user data 则配置 `CanNm_TriggerTransmission → PduR_CanNmTriggerTransmit → Com_TriggerTransmit` 链路，并确保每个 PDU 在 `PduR` 中仅有唯一产生路径。
- **预防**：在版本库与团队规范中锁定生成目录只读权限或 CI 检查，禁止任何对 `*_PBCfg.c` 与生成 `*.c` 的手改提交。

## 5. 踩坑清单 / 经验法则

- [ ] **所有 Generated 目录禁手改**：`02_RTE/`、`03_BSW/` 配置、`06_MCAL/` 配置、`*_PBCfg.c`、EB 生成的 `*.c` 一律禁止手改，改行为必须回工具重新生成。
- [ ] **建工程前先对齐工具链版本**：Vector SIP、Infineon MCAL、DaVinci Configurator/Developer、EB tresos 与 HighTec 编译器版本必须在开干前锁定对齐。
- [ ] **DBC 按规范命名与检查**：开发用 DBC 按 `项目_节点_通道_日期` 命名并逐项核对属性；**每个 PDU 只能有一条产生路径**，`PduR` 是唯一枢纽。
- [ ] **两级滤波按口诀排障**：“连 Rx 中断都没有”查 `Can` HRH 的 `CanHwFilter`；“收到报文但应用没数据”查 `CanIf` 的 `CanIfRxPduCanId` 软件滤波。
- [ ] **高负载与连发报文不用 polling / Full CAN**：57%+ 高负载易致 polling OverRun，诊断/刷写连发帧必须配 Basic CAN + 足够深 FIFO（或增强 Rx FIFO）。
- [ ] **NM 报文不走 Com 周期发送、也不参与网关转发**：调度权归 `CanNm`，需要附带 user data 时通过 `TriggerTransmit` 在发送瞬间向 `Com` 现取。
- [ ] **休眠链联调必查 SPI/DMA 与唤醒标志**：确保 SBC 的 SPI/DMA 中断已配、TJA1145 唤醒标志已清除，否则会出现休眠失败或反复复位。
- [ ] **SBC 与收发器寄存器铁律**：TLF35584 牢记“POR 默认值 ≠ 应用正确值，每个监控器必须回答谁去喂它”；区分 TJA1145（`0x01` 模式控制 / `0x20` CMC / `0x23` 唤醒使能 `CWE` / `0x63` 唤醒状态 `TES/CW`，`0x03` 为只读 Main Status）与 TCAN1145 寄存器映射。

## 6. 关联概念卡

- 分层架构与方法论：[01-AUTOSAR第一课-一座城的分区图](../../../07-AUTOSAR架构/00-入门导读/01-AUTOSAR第一课-一座城的分区图.md) ｜ [01-分层架构](../../../07-AUTOSAR架构/1-L1基础/架构总览/01-分层架构.md) ｜ [01-MCAL分层位置](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/01-MCAL分层位置.md)
- 工具链与工程模板：[01-DaVinci-Configurator](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/01-DaVinci-Configurator.md) ｜ [02-EB-tresos](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/02-EB-tresos.md) ｜ [03-配置与生成流程](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/03-配置与生成流程.md) ｜ [01-模板说明](../../../12-项目实战/2-L2进阶/TC377工程模板/01-模板说明.md)
- 通信栈与报文链路：[01-Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) ｜ [02-PduR](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/02-PduR.md) ｜ [06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md) ｜ [05-CanNm-LinNm](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/05-CanNm-LinNm.md) ｜ [01-CanTp分段15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md) ｜ [01-CanDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)
- 硬件供电唤醒与芯片平台：[01-KL30-KL15供电](../../../03-硬件基础/2-L2进阶/ECU硬件常识/01-KL30-KL15供电.md) ｜ [02-唤醒电路](../../../03-硬件基础/2-L2进阶/ECU硬件常识/02-唤醒电路.md) ｜ [01-收发器选型TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md) ｜ [02-唤醒与休眠](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/02-唤醒与休眠.md) ｜ [04-SBC与PMIC](../../../02-芯片与体系结构/2-L2进阶/芯片行业版图/04-SBC与PMIC.md) ｜ [01-TC377-BMI与引导头](../../../02-芯片与体系结构/2-L2进阶/启动流程/01-TC377-BMI与引导头.md)
- 系统服务与启动调度：[02-上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md) ｜ [01-模式仲裁](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/BswM/01-模式仲裁.md) ｜ [01-S-R与C-S端口](../../../07-AUTOSAR架构/3-L3高级/RTE/01-S-R与C-S端口.md) ｜ [02-Runnable映射](../../../07-AUTOSAR架构/3-L3高级/RTE/02-Runnable映射.md)
