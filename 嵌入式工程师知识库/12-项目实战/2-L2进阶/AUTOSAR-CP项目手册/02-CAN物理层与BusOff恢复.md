# 02-CAN物理层与BusOff恢复

> 一句话定位：打通 CAN/CANFD 物理层（差分电平、终端电阻、收发器双电源与唤醒坑）、位定时与 TDC/SSP 算参、TEC/REC 错误机制及 CanSM BusOff 快慢恢复全链，配套万用表/示波器实操与六级通信排查树。
> 等级：L2 ｜ 前置：[01-帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)、[02-位时序与采样点](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/02-位时序与采样点.md)、[02-busoff恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md) ｜ 来源：[《AutoSAR CP开发学习资料》第2章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-2-章-CAN-物理层与总线基础)

## 1. 本章在项目中的位置

本章承接 [01-帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md)、[02-位时序与采样点](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/02-位时序与采样点.md)、[01-收发器选型TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md) 与 [02-busoff恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md) 的概念底座，落地 ECU 台架联调中的 M_CAN 位定时算参、收发器供电与模式验证、CanSM BusOff 快慢恢复以及六级通信排障流程。

## 2. 实施步骤 / 配置流程

### 2.1 CAN 物理层与接线基准

#### 2.1.1 差分电平与万用表快速判据

CAN 通过 **CAN_H 与 CAN_L 两根线的差分电压**（`Vdiff = H − L`）表示逻辑：

| 状态 | CAN_H | CAN_L | 差分电压 (Vdiff = H−L) | 逻辑含义 |
| --- | --- | --- | --- | --- |
| **显性（Dominant）** | 典型 3.5V | 典型 1.5V | **约 +2V** | 逻辑 **0** |
| **隐性（Recessive）** | 2.5V | 2.5V | **0V** | 逻辑 **1** |

三个物理特性决定协议行为：
1. **"0" 比 "1" 强（线与机制）**：多节点同时发时只要有一个发显性 0，总线即为 0——这是仲裁与 ACK 的物理基础；
2. **隐性 = 释放总线**：不发数据时收发器不驱动，两线靠终端电阻保持 2.5V 共模；
3. **共模抗干扰**：共模干扰同时叠加在 H/L 上，接收器做差后抵消。

**万用表直流电压快速判据**（实测经验值）：

| 测量场景 | CAN_H | CAN_L | 判定 |
| --- | --- | --- | --- |
| 总线有报文传输（正常） | ≈3.1V | ≈1.8V | 正常通信中 |
| 总线空闲（正常） | ≈2.5V | ≈2.5V | 隐性态 |
| H 和 L 都是 0V | 0V | 0V | **不一定异常**（先核查收发器模式） |

> **测到 0V 不一定是坏了**：若 MCU 侧使用 TJA1145 且处于 **Sleep 或 Standby 模式**，其总线引脚默认通过内部电阻**下拉到 0V**。一旦 CANoe 外发报文（差分信号超过唤醒阈值），TJA1145 自动切回正常偏置，共模回到 2.5V（通信中 H≈3.1V / L≈1.8V）。遇到 0V 先确认收发器模式并用示波器看波形，不要急着换板子。

#### 2.1.2 线性拓扑与 120Ω 终端电阻规则

CAN 采用**线性总线**（主干 + 短支线），所有节点挂在主干上。

> **终端电阻铁律**：无论总线上有多少个节点，整条 CAN 总线只需要**两个 120Ω 终端电阻**，且必须安装在总线物理线缆的两个最末端，以匹配特性阻抗、吸收端点反射能量。

**断电阻值判据**（表笔直接量 CAN_H 与 CAN_L）：

| 测量值 | 判定 |
| --- | --- |
| **55～65Ω** | 正常（两个 120Ω 并联 ≈ 60Ω） |
| ≈120Ω | 丢了一个终端电阻 |
| 很大/超量程 | 终端电阻全丢，或总线断开 |
| <10Ω | CAN_H 与 CAN_L 短路 |

实测 120Ω（单端）/60Ω（双端）/40Ω（三端）均能通信，但 60Ω 丢帧率最低；"多了不怕、少了要命"，规范做法永远是总线两端各一个。

#### 2.1.3 DB9 接口引脚定义

| DB9 引脚 | 信号 |
| --- | --- |
| **Pin 2** | CAN_L |
| **Pin 7** | CAN_H |
| Pin 3 | GND（常见约定） |

接台架前先对线序：公头（针脚）插母头（孔洞），H/L 接反会导致完全无通信且波形反相。

---

### 2.2 CAN 与 CANFD 报文帧结构

#### 2.2.1 经典 CAN 与 CANFD 控制位差异

经典 CAN 标准数据帧（11-bit ID）与 CANFD 基础/扩展帧字段结构见第 3 节 `ch02-1`、`ch02-2`，位流与物理波形对应关系见 `ch02-4`。CANFD 新增核心控制位如下：

| 控制位 | 全称 | 电平/位置 | 作用 |
| --- | --- | --- | --- |
| **FDF** | FD Format Flag | 基础帧占原 r0；扩展帧占原 r1 | **格式切换开关**：FDF=1 按 CANFD 解析；FDF=0 为经典 CAN 帧 |
| **BRS** | Bit Rate Switch | FDF/res 之后 1 位 | **速率切换开关**：BRS=1 在 BRS 采样点切到数据段高速；BRS=0 保持仲裁段速率 |
| **ESI** | Error State Indicator | BRS 之后 1 位 | **发送方错误状态**：ESI=0 表示 Error Active；ESI=1 表示 Error Passive |

其他结构差异（双速率切换时序见 `ch02-3`）：
- **RRS/SRR 替代 RTR**：CANFD 不支持远程帧（基础帧发 RRS=0，扩展帧发 SRR=1）；
- **CRC 增强**：经典 15 位 → CANFD 按数据长度用 **17 位（≤16 字节）/ 21 位（>16 字节）**，并含 Stuff Bit Counter 等保护；
- **ACK 恢复速率**：在 CRC Delimiter 采样点切回仲裁段速率，ACK Slot(1) + ACK Delimiter(1) 在低速下完成。

公共字段要点：
- **SOF**：1 个显性位，触发所有节点硬同步；
- **仲裁段**：11 位（标准）或 29 位（扩展）ID，**逐位回读比较，数值越小优先级越高**（显性 0 压过隐性 1，输者自动转接收并在总线空闲后重试，不丢报文）；
- **DLC（4 位）**：经典 0～8 直接编码；CANFD 9～15 映射 12～64 字节；
- **位填充规则**：SOF 至 CRC 序列之间（含仲裁段、控制段、数据段），**连续 5 个同电平位后自动插入 1 个反电平位**，强制产生跳变供接收方持续重同步；CRC Delimiter 至 EOF/Intermission、错误帧与过载帧**不填充**（读原始波形时必须手工剔除填充位）。
- **其他帧**：远程帧（RTR=1 请求数据，CANFD 不支持）与过载帧（请求延迟下一帧，极少见）。

#### 2.2.2 错误帧格式差异

错误帧由 **Error Flag + Error Delimiter（8 个连续隐性位）** 组成，均不参与位填充（位级格式见 `ch02-5`）：

| 节点状态 | Error Flag | 位级格式 | 对总线的影响 |
| --- | --- | --- | --- |
| **Error Active** | Active Error Flag | **6 个连续显性位（0）** | 强行覆盖当前帧，打断传输通知全网报错（多节点叠加可 >6 位） |
| **Error Passive** | Passive Error Flag | **6 个连续隐性位（1）** | 不能覆盖显性流，不能主动打断他人；结束后须等总线空闲才能再发 |

---

### 2.3 位定时、波特率与 TDC/SSP 配置

#### 2.3.1 位时间四段结构与采样点

一个位时间由若干时间量子 **Tq** 组成（结构见 `ch02-6`）。M_CAN 将 **PROP + PHASE1 合并为 TSEG1**，**PHASE2 对应 TSEG2**：

| 段 | 长度 | 作用 |
| --- | --- | --- |
| **SYNC 同步段** | 固定 1 Tq | 期望跳变沿落点 |
| **PROP 传播段** | 按往返延迟设置 | 补偿线缆与收发器物理往返传播延迟 |
| **PHASE1（PS1）** | 采样点前相位缓冲 | 重同步时可加长 |
| **PHASE2（PS2）** | 采样点后相位缓冲 | 重同步时可缩短 |

- **采样点** = `SYNC + PROP + PHASE1` 结束位置。项目典型值：**经典 CAN 500kbps 取 80%；CANFD 仲裁段 500kbps 取 80%、数据段 2Mbps 取 80%**。同一总线上所有节点采样点必须一致，错位会引发偶发 CRC/位错误。

#### 2.3.2 M_CAN 参数反推与寄存器演算

实际项目由客户给定通信速率、时钟与采样点反推 BRP 与各段 Tq 数（公式与演算见 `ch02-7`、`ch02-8`）。**关键寄存器换算**：`NBRP = BRP − 1`，`NTSEG1 = TSEG1 − 1`，`NTSEG2 = TSEG2 − 1`，切忌把概念分频比/段长直接写入寄存器。
- **算例验证**（500kbps、采样点 75%、`f_CAN = 40MHz`、总 Tq=16）：最终写入 **`NBRP=4`、`NTSEG1=10`、`NTSEG2=3`**，回算恰好得 500kbps、75% 采样点；`NSJW` 按同步容差与需求另定。

#### 2.3.3 同步机制与 SJW

- **硬同步**：总线空闲出现 SOF 下降沿，位时间计数器清零对齐（帧级对齐）；
- **重同步**：帧内跳变沿落在 SYNC 段外时，加长 PHASE1 或缩短 PHASE2，单次幅度上限为 **SJW（通常 1～4 Tq）**。SJW 太小跟不上晶振偏差，太大对毛刺敏感。

#### 2.3.4 CANFD 发送延迟补偿（TDC / SSP）

2Mbps 下 1 bit 仅 500ns，TXD→总线→RXD 的环路延迟可能跨过位边界导致采样点误采上一位：
- **TDC 实测机理**：控制器在每个发送的 CANFD 帧内，实测**从 FDF 位到 res 位的下降沿开始，直到该边沿回显到接收输入 RX 上为止**的延迟（AURIX UM 40.3.2.1.4 原文口径——**基准边沿是 FDF，不是 BRS**，分辨率 1 mtq）；
- **SSP（第二采样点）**：在实测发送延迟后再开第二采样点，通过 M_CAN `TDCR.TDCO`（DaVinci `CanControllerSspOffset`）配置偏移量，并由 `DBTPi.TDC` 使能。

#### 2.3.5 DLC 编码映射（CANFD）

0～8 直接表示字节数；9～15 映射如下（经典 CAN 中 9～15 视为 8）：

| DLC | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 数据字节 | 12 | 16 | 20 | 24 | 32 | 48 | 64 |

---

### 2.4 收发器选型与模式/唤醒坑

#### 2.4.1 收发器角色与回读机制

收发器在 MCU TXD/RXD 逻辑电平与 CAN_H/CAN_L 差分电平间双向转换，同时把总线电平回送到 RXD 供控制器"边发边收"比对（见 `ch02-9`）。TXD/RXD 引脚接反或配错将导致收发全部异常。

#### 2.4.2 TJA1145 模式、寄存器与唤醒标志坑

| 模式 | 总线行为 | 唤醒检测 | 典型用途 |
| --- | --- | --- | --- |
| Normal | 正常收发（CMC 可选 Active/Listen-only/Offline） | — | 通信中 |
| **Standby** | 停正常收发，低功耗监测总线（Offline Bias） | 总线差分唤醒（INH 拉高） | 休眠时"哨兵" |
| **Sleep** | 最低功耗，检测使能唤醒源 | 总线差分唤醒（INH 高阻） | 深度休眠 |

- **模式寄存器**：`0x01`（模式控制寄存器 MC 位域 001/100/111 切 Sleep/Standby/Normal）。
- **TES 唤醒标志坑**：Standby 下若未清除 `TES（0x63，Transceiver Event Status）` 寄存器的 `CW` 唤醒标志，`CanTrcv_MainFunction` 会持续上报 `Wakeup By Bus` → EcuM `PendingWakeupSources` 常驻 → 下电改判为 Reset 导致 MCU 反复复位。解法：配置 CanIf `Check & Clear Trcv Wake Flag` 或在 `EcuM_OnGoOffOne` 清除。

#### 2.4.3 其他收发器控制方式与排查入口

| 型号 | 控制方式 | 排查入口 |
| --- | --- | --- |
| TLE9351（Infineon） | **STB 引脚电平**（拉低=Normal） | 量 STB 电压 / 查 Port 方向寄存器 |
| TCAN1044（TI） | STB 引脚 | 量 STB 电压 / 查双电源 Vio+Vcc |
| SBC 内置收发器 | 经 SBC 状态机控制 | 查 SBC 状态机与 SPI 寄存器 |
| TJA1145 / TCAN1145 | SPI 控制 | 看驱动变量 `CanTrcv_30_*_Prob` 或读 SPI |

---

### 2.5 错误处理机制与无终端案例

#### 2.5.1 五种错误类型与 TEC/REC 规则

| 错误类型 | 检测者 | 触发条件 |
| --- | --- | --- |
| **位错误（Bit Error）** | 发送者 | 回读电平 ≠ 发送电平（仲裁段/ACK 槽读到显性除外） |
| **填充错误（Stuff Error）** | 接收者 | 第 6 位出现同电平（应填充而未填充） |
| **CRC 错误** | 接收者 | CRC 校验不匹配 |
| **ACK 错误** | 发送者 | ACK 槽一直为隐性（无人应答） |
| **格式错误（Form Error）** | 发送者与接收者 | 固定格式位域（CRC 界定符、ACK 界定符、EOF、Error/Overload 界定符）出现非法显性位（注：ISO 11898-1 规定 Intermission 前两位出现显性位触发 **Overload Frame** 而非 Form Error，且发送方同样检测固定格式位错误） |

TEC/REC 计数与三状态迁移（状态机见 `ch02-10`）：

| 事件 | 计数变化 |
| --- | --- |
| 接收方检出错误 | **REC +1** |
| **发送方检出错误（含位错误、ACK 错误等，发错误帧后）** | **TEC +8** |
| 报文成功发送（有 ACK 无错误） | TEC −1 |
| 报文成功接收 | REC −1（Error Passive 且 REC>127 可直接置 119～127） |
| TEC 达到 256 | **进入 Bus Off** |

- **Error Active**（TEC<128 且 REC<128）：正常通信，发显性错误帧；
- **Error Passive**（TEC≥128 或 REC≥128，且 TEC<256）：仍可通信，发隐性错误帧；**Passive→Active** 只需 TEC/REC 回落至 128 以下；
- **Bus Off**（**TEC≥256**）：控制器脱离总线；**Bus Off→Active** 需硬件检测 **128 次"11 个连续隐性位"** 后由软件重启。

#### 2.5.2 位错误 vs ACK 错误辨析（无终端 BusOff 根因链）

单节点不接 CANoe 上电即 BusOff、接上只监听的 CANoe 后变为 Error Passive（根因链见 `ch02-11`），核心辨析如下：

| 对比维度 | ACK 错误 | 位错误 |
| --- | --- | --- |
| 发生位置 | 仅发生在 ACK Slot | 帧内多个严格回读比对位 |
| 触发条件 | 没人应答 | 回读电平与发送不符（如阻抗失配振铃/反射） |
| 累积速度 | 每帧最多 1 次（较慢） | **一帧内可连续多次**（32 次发送错 TEC+8 即破 255 进 BusOff） |

接上带 120Ω 的 CANoe 后反射消除（位错误消失）；若 CANoe 处于 listen-only 不回 ACK，则仅按 ACK 错误慢速累积至 Error Passive。

---

### 2.6 BusOff 恢复全流程与调试

#### 2.6.1 参与者与中断/恢复调用链

AUTOSAR BusOff 恢复由 **CanDrv → CanIf → CanSM → BswM/ComM** 协同完成（总链见 `ch02-12`，中断处理与恢复链见 `ch02-13`、`ch02-14`）：
1. **中断通知**：`CanHL_ErrorHandling`（Vector MICROSAR CanDrv 内部错误处理函数）检出 BusOff → `CanIf_ControllerBusOff` → `CanSM_ControllerBusOff`；
2. **ComM 转 Silent**：恢复期间总线状态未确认，ComM 切 `SILENT_COMMUNICATION`（只听不说），防止"半恢复"状态发包再撞车；
3. **两级门控恢复与 TxEnsured**：`CanSM_MainFunction` 按快/慢恢复间隔重启控制器并先开 RX 再逐步放行 TX，收到 `TxConfirmation` 确认总线通信恢复（TxEnsured）才回归正常通信。

#### 2.6.2 快慢恢复参数表与调试要点

| 恢复级 | 参数 | 含义 |
| --- | --- | --- |
| **快恢复** | `CanSMBorTimeL1` | 快恢复重试时间间隔 |
| **慢恢复** | `CanSMBorTimeL2` | 慢恢复重试时间间隔 |
| **切换阈值** | `CanSMBorCounterL1ToL2` | 连续 BusOff 次数超过该阈值后从快恢复切入慢恢复 |

**调试监控手段**：
- Watch `CanIf_CtrlStates`（Vector MICROSAR 内部状态变量）：BusOff 循环时可见 `CANIF_GET_RX_ONLINE ↔ CANIF_GET_ONLINE` 反复切换；
- 在 `CanHL_ErrorHandling`（Vector MICROSAR CanDrv 内部函数）设断点：每次命中代表一次 BusOff 中断，可用于统计发生频率；
- 挂接 BswM `CANSM_BSWM_BUS_OFF` 状态回调，由应用层记录恢复事件。

---

### 2.7 仪器使用基础（万用表与示波器读位）

#### 2.7.1 万用表操作流程

- **电阻挡（务必断电）**：① 确认 MCU 断电；② 选 Ω 挡（200Ω～2kΩ）；③ 红插 V/Ω、黑插 COM；④ 接触 CAN_H 与 CAN_L（DB9 pin7/pin2，见 `ch02-15`）；⑤ 对照 2.1.2 四档判据。注意：MCU 侧与 CANoe 侧测点不同可能受各自分支端接影响。
- **直流电压挡（带电第一手段）**：黑笔接 GND，红笔分别量 CAN_H 与 CAN_L，对照 2.1.1 三态判读。

#### 2.7.2 示波器七步捕捉与逐位解码（`0x102` 实录）

示波器七步实操见第 3 节 `ch02-16` ～ `ch02-22`：① 开机 → ② 双探头接地夹接电源负极 → ③ 探头接 CAN_H / CAN_L（或 TxD/RxD）→ ④ 点击 Run/Stop 开始采波 → ⑤ 再次点击 Run/Stop 冻结分析 → ⑥ 平移与缩放时基 → ⑦ 定位 SOF 并逐位读 ID。

**无解码器人工读位四步**（`ch02-23`）：
1. **算 bit 宽度**：500kbps → `2µs/bit`；CANFD 2Mbps 数据段 → `500ns/bit`；
2. **找 SOF**：总线空闲（隐性）后的第一个显性位（下降沿）；
3. **逐位读电平**：按 bit 宽度读出原始位流 `0 0 0 1 0 0 0 0 0 1 0 1 0`；
4. **剔除填充位**：第 1 个 `0` 为 SOF，`001` 之后连续 5 个 `0` 后的第 6 位 `1` 是填充位，删除后得 11 位 ID `00100000010b` = **`0x102`**。

---

### 2.8 六级通信问题排查链

按决策树（第 3 节 `ch02-24`）从软件到硬件逐级排查：

1. **① ComM 通信是否使能**：断点 `ComM_GetState` 确认是否到达 `COMM_FULL_COMMUNICATION`；若 `CanIf_CtrlStates` 为 `CANIF_CS_STOPPED`，核查 `ComMCommunicationAllowed` 是否为 TRUE 及 `ComM_RequestComMode` 请求源；
2. **② I-PDU Group Tx 是否激活**：用 `Com_GetIPduGroupState` / 断点 `Com_SetIPduGroupState` 排查是否停在 `COM_INACTIVE_IPDUGROUPSTATE`；另核查 TX I-PDU Tx Mode 与 Signal Group Transfer Property；
3. **③ 控制器与收发器状态 + 双电源陷阱**：
   - 查 `CanIf_CtrlStates` PduMode（跳变则转 2.6 BusOff）；查 SPI 变量或量 STB 脚电压；
   - **双电源陷阱**：TCAN1044v/TCAN1145 需 **Vio（3.3V 逻辑）与 Vcc（总线驱动）同时供电**。仅 Vio 有电时寄存器/状态看似全正常但总线死寂，必须示波器测 **TxD 波形**并量 Vcc；同步排查电源芯片使能脚（如拉高 `O_S_V5_VCAN_CTRL_M` 使能 `LDQ40PURY` VOUT）；
4. **④ 万用表测量与 H/L 反接**：断电测电阻（60Ω），带电测电压；若状态正常、TxD 波形正常、CAN_H/L 波形有形状却全线 **No ACK**，核查 DB9 焊接是否把 H/L 焊反（差分变 **−2V** 极性反转，无自动极性校正的收发器恒判隐性）；
5. **⑤ Port/引脚配置核对（寄存器级取证）**：无 TP 点引脚直接调试器读 Port 寄存器（如 TC3xx `Pn_IOCR0/4/8/12` 每 5 位位域 PC0～PC3）。实录：TLE9351 的 STB 脚 `P34_3` 配成 `0x02`（Input pull-up），改为 `0x10`（Push-pull GP output）+ `P34_OUT.P3=0` 拉低后恢复（`ch02-25`、`ch02-26`）；
6. **⑥ 引脚映射核对清单**：

| 核对项 | 示例 | 配错后果 |
| --- | --- | --- |
| **原理图引脚** | TXD=P13_0、RXD=P13_1 | — |
| **Can node 映射** | P13_0/P13_1 → CAN Module1 Node0 → DaVinci 选 **M_CAN4** | 信号未到达对应控制器 |
| **Receive Input Selection** | 配置为 **011B** | RxD 信号无法进入控制器 |
| **Port 方向与模式** | RxD：`PORT_PIN_IN`+GPIO；TxD：`PORT_PIN_OUT`（按手册设 Initial Mode） | 方向错误导致静默 |
| **CAN ISR 中断源** | M_CAN4 中断线在 Irq/OS 中使能且优先级正确 | 收发确认与错误中断不触发 |

## 3. 关键时序与图

### 3.1 CAN 报文帧结构（2.2 CAN 报文帧结构）

![经典 CAN 数据帧：标准格式 11-bit ID 的完整字段结构](assets/ch02-1.svg)
> 图：展示经典 CAN 标准数据帧从 SOF、11-bit 仲裁段、控制段、0～8 字节数据段、15 位 CRC 到 ACK/EOF 的完整位域结构。

![CANFD 数据帧：基础帧与扩展帧的字段结构](assets/ch02-2.svg)
> 图：对比 CANFD 基础帧（11-bit ID）与扩展帧（29-bit ID）字段布局，标出 FDF/BRS/ESI 控制位及 17/21 位 CRC 与填充计数保护。

![CANFD 双速率切换时序：仲裁段、数据段与 CRC Delimiter 速率恢复](assets/ch02-3.svg)
> 图：揭示 CANFD 一帧双速机制——仲裁段 500kbps，在 BRS 采样点切入 2Mbps 数据段，至 CRC Delimiter 采样点切回 500kbps。

![CAN 位流与物理波形关系：CAN bitstream、CAN RX、CAN_H、CAN_L](assets/ch02-4.svg)
> 图：串联逻辑位流、RXD 电平、CAN_H/CAN_L 电压与差分电压 Vdiff 四层波形，直观呈现显性 0（+2V）与隐性 1（0V）物理对应。

![CAN 错误帧：Error Active 与 Error Passive 的位级格式](assets/ch02-5.svg)
> 图：对比 Error Active（6 位显性标志）与 Error Passive（6 位隐性标志）错误帧位级构成及共用 8 位隐性 Error Delimiter。

### 3.2 位定时与波特率（2.3 位定时与波特率）

![CAN 位时间四段结构与采样点：SYNC、PROP、PHASE1、PHASE2](assets/ch02-6.svg)
> 图：展示单个位时间的四段 Tq 划分与 M_CAN TSEG1/TSEG2 映射关系，明确采样点位于 PHASE1 末尾。

![M_CAN 位定时公式：由波特率、CAN 时钟和采样点反推 BRP/TSEG 并回算验证](assets/ch02-7.svg)
> 图：给出由波特率、f_CAN 和采样点反推 BRP 与 TSEG1/TSEG2、减 1 写入寄存器并回算校核的标准计算流。

![M_CAN 参数配置演算：500kbps、75% 采样点、40MHz 时钟](assets/ch02-8.svg)
> 图：以 500kbps、75% 采样点、40MHz 时钟为例完整演算得到 NBRP=4、NTSEG1=10、NTSEG2=3 并回算验证。

### 3.3 收发器（2.4 收发器）

![CAN 收发器角色：MCU TXD/RXD 与 CAN_H/CAN_L 的转换和回读关系](assets/ch02-9.svg)
> 图：说明收发器如何将 MCU TXD 转为总线差分电平，并同步经 RXD 回送总线电平供控制器逐位比对。

### 3.4 错误处理机制（2.5 错误处理机制）

![CAN 错误状态迁移：Error Active、Error Passive 与 Bus Off](assets/ch02-10.svg)
> 图：刻画 TEC/REC 跨越 128 与 256 门槛驱动 Error Active、Error Passive、Bus Off 三态迁移及 128×11 隐性位恢复条件。

![无正确终端电阻导致 Bus Off 的根因链](assets/ch02-11.svg)
> 图：还原缺终端电阻→阻抗失配反射→波形畸变→回读位错误→TEC 每次 +8 累计 32 次即进 Bus Off 的完整因果链。

### 3.5 BusOff 恢复全流程（2.6 BusOff 恢复全流程）

![BusOff 恢复参与者与函数调用总链：Can、CanIf、CanSM、BswM/ComM](assets/ch02-12.svg)
> 图：总览 CanDrv、CanIf、CanSM 与 BswM/ComM 在 BusOff 检测、模式切换与恢复放行中的职责分工与调用链。

![BusOff 中断处理函数调用链：CanHL_ErrorHandling 到 CanSM_ControllerBusOff](assets/ch02-13.svg)
> 图：追踪硬件 BusOff 中断经 CanHL_ErrorHandling 上报至 CanSM_ControllerBusOff 并驱动 ComM 切入 Silent 模式的调用路径。

![BusOff 恢复函数调用链：CanSM_MainFunction、CanIf、Can、两级门控与 TxEnsured](assets/ch02-14.svg)
> 图：展示 CanSM_MainFunction 按快慢恢复定时器重启控制器、两级收发门控放行及收到 TxConfirmation 确认恢复的调用链。

### 3.6 仪器使用基础（2.7 仪器使用基础）

![万用表操作：红黑表笔接法与测量点](assets/ch02-15.png)
> 图：实拍示范万用表断电测 CAN 总线终端电阻时的挡位选择、红黑表笔插孔与 CAN_H/CAN_L 测点接法。

![打开示波器](assets/ch02-16.png)
> 图：示波器操作第一步实拍——确认电源连接并按下开关按键启动示波器。

![探头接地线连接电源负极](assets/ch02-17.png)
> 图：示波器操作第二步实拍——将两路探头接地夹可靠连接至被测系统电源负极（GND）。

![两个探头连接 CAN_H/CAN_L](assets/ch02-18.png)
> 图：示波器操作第三步实拍——将两路探头分别钩接总线 CAN_H 与 CAN_L 测试点。

![Run/Stop 开始捕捉波形](assets/ch02-19.png)
> 图：示波器操作第四步实拍——按下 Run/Stop 按键启动实时波形采集。

![Run/Stop 停止捕捉，分析波形](assets/ch02-20.png)
> 图：示波器操作第五步实拍——再次按下 Run/Stop 冻结当前总线波形以便测量分析。

![示波器平移和缩放波形实拍](assets/ch02-21.png)
> 图：示波器操作第六步实拍——调节水平位移与时基缩放旋钮展开目标 CAN 帧细节。

![由波形确定 SOF 和 CAN ID](assets/ch02-22.png)
> 图：示波器操作第七步实拍——依据仲裁段 2µs bit 宽度定位 SOF 下降沿并划分出各 bit 边界。

![示波器读 CAN ID：逐位电平判读（0x102 示例）](assets/ch02-23.png)
> 图：逐位判读实拍波形 `0 0 0 1 0 0 0 0 0 1 0 1 0`，剔除连续 5 个 0 后的填充位 1，人工解码出 CAN ID `0x102`。

### 3.7 问题排查链（2.8 问题排查链）

![CAN 通信问题排查决策树：软件使能、I-PDU Group、控制器与收发器、波形、电阻电压、Port 引脚六级检查](assets/ch02-24.svg)
> 图：建立从 ComM 使能、I-PDU Group 激活、控制器/收发器状态到硬件波形、阻值电压与 Port 引脚的六级排查决策树。

![取证现场：DaVinci Port 配置与寄存器读值（PC3=0x02，输入上拉）](assets/ch02-25.png)
> 图：调试器读取 TC3xx 寄存器发现收发器 STB 引脚 P34_IOCR0.PC3=0x02（输入上拉），定位无法正常使能根因。

![修复验证：寄存器复测（PC3=0x10 推挽输出 + P34_OUT.P3=0 输出低）](assets/ch02-26.png)
> 图：修改 DaVinci Port 配置后寄存器复测显示 P34_IOCR0.PC3=0x10（推挽输出）且 P34_OUT.P3=0，闭环验证修复。

## 4. 常见问题汇总

### 4.1 A02 板三路 CAN 终端电阻配置错误引发 BusOff 链

- **问题**：单节点上电不接 CANoe 时为什么反复 BusOff，接上仅监听的 CANoe 后反而只停留在 Error Passive？
- **现象**：A02 板三路 CAN（CHS1/CHS2/CHS3）中，CHS1/CHS3 在不接 CANoe 时上电即反复 BusOff；接上 CANoe 后不再 BusOff，但停留在 Error Passive。万用表断电测得三路总线电阻分别为 **120Ω / 60Ω / 120Ω**。
- **根因**：CHS1/CHS3 缺少终端电阻，单节点上电时信号在总线末端严重反射叠加造成波形畸变，发送节点回读触发**位错误（Bit Error）**；一帧内可多次触发，**TEC 每次 +8**，仅 32 次发送错误即可超过 255 进 BusOff。接上带 120Ω 终端的 CANoe 后反射消失、位错误消除，但 CANoe 默认 listen-only 不回 ACK，触发每帧最多 1 次的 **ACK 错误**（慢于位错误连发节奏），仅累积至 Error Passive。
- **解决**：按线性总线规范在每路总线物理线缆的两个最末端各配置一个 **120Ω** 终端电阻（并联实测约 **60Ω**，丢帧率最低），修复后逐路复测波形与 TEC/REC。
- **预防**：新板回板后先断电普测每路 CAN 的 CAN_H/CAN_L 终端电阻（55～65Ω），严禁多通道照搬漏装，也不得在节点旁随意并联多余电阻。

### 4.2 TJA1145 误报唤醒事件：TES（0x63）唤醒标志未清

- **问题**：CANoe 停发 NM 报文、MCU 进入 Bus Sleep 后，为什么系统不掉电反而反复复位？
- **现象**：CANoe 停发 NM、MCU 切入休眠后，调试器观测到 TJA1145 持续上报 `WakeupReason = Wakeup By bus`，导致 `PendingWakeupSources` 常驻，`EcuM_Shutdown` 按 `localShutdownTarget` 选择 **`EcuM_AL_Reset` 而非 `AL_SwitchOff`**，下电行为错乱。
- **根因**：CanSM 将 Controller/Trcv 切至 Sleep/Standby 后，**未清除收发器 `TES（0x63，Transceiver Event Status）` 寄存器中的历史 Can Wakeup Event（`CW` 位）**。随后 `CanTrcv_30_TJA1145_MainFunction` 巡检看到 Standby + CW=1 即判定发生总线唤醒并持续上报，阻塞正常下电。
- **解决**：二选一落盘：① 在 Callout `EcuM_OnGoOffOne` 中显式清除 `PendingWakeupSources`；② 配置 CanIf 的 **Check & Clear Trcv Wake Flag**（CanTrcv 侧执行 `ClearTrcvW`）；注意 PN 场景下 `CanSM_StartWakeupSources/StopWakeupSources` 对 PN 收发器不生效，须改挂 EcuM 接口。
- **预防**：在休眠唤醒架构设计中显式定义唤醒标志清除时机，并在下电验收测试时监控 `PendingWakeupSources` 与 `EcuM_Shutdown` 实际跳转分支。

### 4.3 收发器 STB 使能引脚 Port 方向配错：状态正常却 No ACK

- **问题**：vCAN2 无应用报文外发且 CANoe 发送报文全报 No ACK，但控制器与收发器驱动状态看似正常，原因是什么？
- **现象**：BusOff 恢复链（Vector MICROSAR 下 `CanHL_ErrorHandling` 断点命中、`CanIf_CtrlStates` 在 `RX_ONLINE ↔ ONLINE` 跳变）正常触发，驱动状态看似一切正常，但对端 CANoe 发出的报文始终显示 **No ACK 错误帧**。
- **根因**：关键矛盾在于 BusOff 恢复期间 ComM 为 Silent（只收不发），控制器在总线上对有效报文**仍应回复 ACK**；连 ACK 都没有说明问题在收发器未进入 Normal 模式。该路 TLE9351BVSJ 需拉低 STB 引脚进 Normal，该脚无 TP 点，调试器读 TC3xx 寄存器发现 `P34_IOCR0.PC3 = 0x02`（**Input pull-up**，见 `ch02-25`），导致 STB 悬高使收发器一直待机。
- **解决**：修正 DaVinci Port 配置，将 `P34_3` 改为**推挽输出低**，寄存器复测确认 `P34_IOCR0.PC3 = 0x10` 且 `P34_OUT.P3 = 0`（见 `ch02-26`）后通信立即恢复。
- **预防**：出现"该 ACK 却 No ACK"的矛盾现象时直接跨过控制器查收发器使能脚；无测试点引脚用调试器读 Port 寄存器核查方向与输出电平，修改后必须做寄存器级前后对照复测。

### 4.4 polling 收发高负载 OverRun 丢帧 + DET 卡死

- **问题**：S32K312 平台总线负载升高时为什么出现丢帧，且开启 DET 后程序直接卡死？
- **现象**：高总线负载下应用报文丢帧；使能 DET 调试时程序卡死在 `Det_ReportError` 内无法继续运行。
- **根因**：Can 收发配置为 **polling 轮询模式**，高负载下软件轮询来不及取走报文，FlexCAN 匹配算法找不到空闲接收邮箱（free-to-receive MB），新报文覆盖最后使用的 MB 并置位 **`CS[CODE] = 0b0110 (OVERRUN)`**（核查接收 MB 的 `CS[CODE] == 0b0110` 即可确证；若使用 Enhanced Rx FIFO 则查 **`ERFSR[ERFOVF]`**；注意 `ESR1[ERROVR]` 为总线协议错误溢出标志，不用于判断 Rx MB Overrun）。开启 DET 后每次 Overrun 均高频调用 `Det_ReportError`，最终把 DET 路径本身堵死。
- **解决**：组合三件套修复：① 使能 **Enhanced Rx FIFO**（`ERFCR[ERFEN]`，FlexCAN 最多缓存 20 条 CANFD 报文，注意与 Legacy FIFO 互斥不可同开）；② 将 Can Rx/Tx Processing 改配为 **Interrupt 中断模式**并按手册配置 OS ISR 与中断源；③ 调试期可临时关闭 Overrun Notification，避免断点暂停时 NM 报文引发 Overrun 干扰排查。
- **预防**：高负载 CAN/CANFD 通道禁止仅依赖低频 polling 接收，工程立项即启用 Enhanced Rx FIFO + 中断模式并核对邮箱深度余量。

### 4.5 CAN H/L 在 DB9 上焊反：四级排查全"正常"却 No ACK

- **问题**：控制器状态、TxD/RxD 波形及总线波形"看起来都正常"，为什么就是没有任何报文且全线 No ACK？
- **现象**：调试 MPU 私 CAN 时，CANoe Trace 显示 MPU 无任何报文外发，且 CANoe 外发报文全呈 **No ACK 错误帧**；但调试器看 CanController/CanTrcv 状态正常，示波器看 TxD/RxD 与 CAN_H/CAN_L 都有波形。
- **根因**：检查 DB9 插头焊接发现 **CAN_H 错焊到 pin2、CAN_L 错焊到 pin7**（标准为 `CAN_L=pin2`、`CAN_H=pin7`）。反接后显性位差分电压由 `+2V` 反转为 **`−2V`**；不支持自动极性校正的收发器将负差分电压误判为隐性位，认为总线恒处于 Inactive 状态，既不发也不应答 ACK。因肉眼看单线波形仍有跳变，极易漏看极性关系。
- **解决**：重新按标准线序焊接 DB9（`pin2=CAN_L`、`pin7=CAN_H`）后通信立即恢复。
- **预防**：用示波器看 CAN 总线波形必须带极性意识——**显性位时 CAN_H 电压必须高于 CAN_L**；当软件状态与数字侧波形全正常却 No ACK 时，最后必须物理核查线序与接插件焊接。

### 4.6 收发器 Vio 供电而 Vcc 未供电：状态"一切正常"却死寂

- **问题**：Can Controller 和 Can Transceiver 寄存器与引脚状态查起来全部正常，为什么报文就是发不出去？
- **现象**：ESC CAN 通道调试中，驱动及收发器模式变量、STB 状态读取均正常，但总线上一帧报文也发不出。
- **根因**：TCAN1145/TCAN1044v 等收发器为**双电源芯片**，逻辑接口电源 **Vio（接 MCU 3.3V）** 与总线驱动电源 **Vcc** 必须同时正常供电。本例 Vio 有电而 Vcc 掉电，导致逻辑侧仍能响应寄存器/引脚读取，使状态检查全部失真，而总线驱动侧无电；示波器实测 **TxD 无高低电平变化**方定位问题。同类姊妹陷阱是收发器电源芯片（如 `LDQ40PURY`）受控于 MCU IO 使能脚（`O_S_V5_VCAN_CTRL_M`），软件漏配输出使能导致整体无电。
- **解决**：查清原理图供电链路并补上 Vcc 供电（或正确驱动电源使能引脚 `O_S_V5_VCAN_CTRL_M` 拉高）后，CAN 报文正常外发。
- **预防**：排查"状态全正常但不发波"的故障时，严禁只信寄存器回读，必须**实测收发器 Vio 与 Vcc 双电源引脚电压、核对电源使能脚驱动，并用示波器看 TxD 实际波形**。

## 5. 踩坑清单 / 经验法则

- [ ] **上电前先断电测终端电阻**：CAN_H/CAN_L 间应在 **55～65Ω**（两端各 120Ω），120Ω 说明少一端，>kΩ 说明全丢或开路，<10Ω 说明短路。
- [ ] **测到总线 0V 别急着换板**：TJA1145 在 Sleep/Standby 模式内部下拉总线到 0V 属正常设计，先发唤醒报文再用示波器看波形。
- [ ] **全网节点采样点必须严格一致**：经典/FD 仲裁与数据段典型取 80%（或规范指定 75%），算例写入 M_CAN 寄存器前务必执行 **NBRP = BRP − 1、NTSEG = TSEG − 1** 换算。
- [ ] **CANFD TDC 基准边沿是 FDF 而非 BRS**：2Mbps 以上数据段开启 `DBTPi.TDC` 并配置 `TDCR.TDCO`/`CanControllerSspOffset`，防止环路延迟跨位误采。
- [ ] **单节点无终端极易触发位错误快速 BusOff**：位错误每帧可多次触发且 TEC +8，32 次即破 255；区分位错误（物理层反射）与 ACK 错误（无人应答）。
- [ ] **BusOff 恢复期 ComM 处于 Silent 仍应回 ACK**：若此时对端发包仍 No ACK，重点越过控制器直查收发器模式与 STB 引脚。
- [ ] **TJA1145 休眠前必清 `TES（0x63）` 唤醒标志（CW）**：否则 Standby 下持续上报唤醒事件导致 EcuM 误判 Reset、反复重启不睡觉。
- [ ] **双电源收发器必查 Vio + Vcc 与使能脚**：仅 Vio 有电会让寄存器/STB 状态读起来"全正常"，必须量双电源并上示波器看 TxD 波形。
- [ ] **看波形带极性意识、核对 DB9 线序**：显性位必须 `CAN_H > CAN_L`（`pin7=CAN_H`、`pin2=CAN_L`），H/L 反接变 −2V 会导致全线 No ACK。
- [ ] **无 TP 点引脚用寄存器取证与复测**：调试器直读 `Pn_IOCR` 与 `Pn_OUT` 确认方向与电平（如 `0x02→0x10`），修复后必须做寄存器级复测闭环。
- [ ] **高负载 S32K 禁用低频 polling 接收**：启用 Enhanced Rx FIFO（与 Legacy FIFO 互斥）并切为中断模式，防 FlexCAN Overrun 堵死 DET。

## 6. 关联概念卡

- CAN 协议与 CANFD 基础：[01-帧格式](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/01-帧格式.md) ｜ [02-位时序与采样点](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/02-位时序与采样点.md) ｜ [03-仲裁与填充](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/03-仲裁与填充.md) ｜ [04-错误帧](../../../05-汽车网络通讯/1-L1基础/CAN/协议原理/04-错误帧.md) ｜ [01-FD帧与BRS](../../../05-汽车网络通讯/1-L1基础/CAN/CAN-FD/01-FD帧与BRS.md) ｜ [03-收发器要求](../../../05-汽车网络通讯/1-L1基础/CAN/CAN-FD/03-收发器要求.md)
- 收发器、拓扑与错误恢复：[01-收发器选型TJA1145](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/01-收发器选型TJA1145.md) ｜ [02-唤醒与休眠](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/02-唤醒与休眠.md) ｜ [03-终端电阻与拓扑](../../../05-汽车网络通讯/1-L1基础/CAN/收发器与物理层/03-终端电阻与拓扑.md) ｜ [01-错误计数器与状态](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/01-错误计数器与状态.md) ｜ [02-busoff恢复策略](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/02-busoff恢复策略.md) ｜ [03-排障实录](../../../05-汽车网络通讯/1-L1基础/CAN/总线错误与恢复/03-排障实录.md)
- AUTOSAR 通信栈与 MCAL：[03-CanSM](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/03-CanSM.md) ｜ [06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md) ｜ [07-CanTrcv](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/07-CanTrcv.md) ｜ [01-CanDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md) ｜ [03-与CanIf-LinIf集成](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/03-与CanIf-LinIf集成.md) ｜ [04-中断与轮询模式](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/04-中断与轮询模式.md) ｜ [01-Port配置](../../../04-MCAL与外设驱动/1-L1基础/Port与Dio/01-Port配置.md)
- 排障方法论：[03-busoff排查](../../../09-调试与测试/3-L3高级/调试方法论/03-busoff排查.md)
