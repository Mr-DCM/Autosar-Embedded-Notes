# 07-LIN通信实战

> 一句话定位：从 LIN 主从协议与 PID/调度表出发，打通跨路 CDD 报文路由、Controller/Transceiver 休眠唤醒与自持供电、Slave 收发 Drc 机制与 B 服务/UDS 诊断分流、CANoe 错误注入及 MCAL 唤醒掩码缺陷排查。
> 等级：L2 ｜ 前置：[01-主从与调度表](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/01-主从与调度表.md)、[02-LinDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/02-LinDrv接口契约.md)、[04-LinSM](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/04-LinSM.md) ｜ 来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)

## 1. 本章在项目中的位置

本章聚焦 AUTOSAR CP 项目 LIN 总线工程落地，覆盖主从协议、多路 LIN CDD 路由、休眠唤醒与电源自持、Slave 收发/诊断分岔及 CANoe 测试排查。底层概念见 [02-帧结构](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/02-帧结构.md)、[06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md)、[02-LinTp](../../../05-汽车网络通讯/2-L2进阶/传输层/02-LinTp.md) 与 [03-唤醒源](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/03-唤醒源.md)。

## 2. 实施步骤 / 配置流程

### 2.1 LIN 协议基础（主从、帧结构、PID 与调度表）

1. **单主多从架构**（图见第 3 节 `ch07-1`）：全网唯一 **Master** 按 **Schedule Table（调度表）** 轮询发送报文头（Header）；**Slave** 不主动说话，仅在收到相关 Header 时应答（Response）或接收数据。总线为单根线（12V 上拉，隐性高电平，典型 9600/19200 bps），无需终端电阻阵列，Slave 靠 Synch 场自同步可不带晶振，广泛用于水泵、风扇、雨刮、座椅电机等。
2. **帧结构与 PID 计算**（图见第 3 节 `ch07-2`、`ch07-3`）：一帧 = 主节点 **Header**（Break：Master 发送 ≥13 位显性 + ≥1 位隐性 Break Delimiter，Slave 检测阈值 ≥11 位显性 + Synch 固定 `0x55` + PID）+ 发布者 **Response**（1～8 字节 Data + 8 位带进位累加取反校验和 Checksum，Classic 仅数据字节 / Enhanced 含 PID+数据）。**`PID ≠ Frame ID`**：`PID` 由 6 位 Frame ID 与 2 位奇偶校验位（`P0 = ID0^ID1^ID2^ID4`、`P1 = ~(ID1^ID3^ID4^ID5)`）组装而成。
3. **帧类型**：

| 类型 | 特点 |
| --- | --- |
| **无条件帧** | Schedule Table 中固定轮询，收发无条件执行 |
| **事件触发帧** | 多个从节点共用一个帧槽，靠数据内容区分（冲突由 Master 用关联无条件帧兜底） |
| **诊断帧** | 固定 ID：60（`0x3C`）请求 / 61（`0x3D`）响应，负载固定 8 字节（NAD + PCI + SID + 数据，未用字节填 `0xFF`） |
| **保留帧** | 协议保留 |

4. **调度表与波特率**：调度表是 Master 侧概念（定义发哪个 Header 及帧间距）；**Slave 侧没有调度表**，核心逻辑是在收到 Header 后按 PID 执行 **Drc** 决策（收 / 发 / 忽略）。常用波特率 19200 bps，上位机与 MCU 口径必须一致，否则波形位宽偏差导致从机测量 Synch 失败并报 `SyncError`。

### 2.2 LIN 报文路由（多路网关 CDD 方案）

**场景**：MCU 在多路 LIN BUS 上作为 Slave 接收整车侧水泵请求报文并转发至 Master 路下发，同时将 Master 路水泵状态报文路由回 Slave 路上报。因默认路径 `Lin Driver → LinIf → PduR → Com → Appl` 进 Com 后即止，无法直接转发到另一路 LIN，故引入 **CDD（SWC `LinRouteHdlr`）** 旁路转发（图见第 3 节 `ch07-4`、`ch07-15`）。

**七步配置流程**（对应第 3 节 `ch07-5`～`ch07-14`）：
1. **删除 LDF 中水泵相关报文和信号**：防止导入 LDF 时自动进入 Com 模块；
2. **DaVinci Configurator 新增 CDD 模块**：勾选 `CddPduRUpperLayerContribution`（CDD 上挂 PduR 的贡献容器）；
3. **EcuC 模块手动添加路由 PDU**：LDF 删除后需手建收发 PDU（各一，命名带 `Route/CDD` 后缀）；
4. **LinIf 模块添加 `LinIfFrame`**：引用第 3 步手建的 EcuC PDU 完成帧定义绑定；
5. **CDD 模块添加对应 `RxPDU`**：引用同一 EcuC PDU 作为收向入口；
6. **PduR 模块添加 Routing Path**：配置 Rx 向（`LinIf → CDD`）与 Tx 向（`CDD → LinIf`，TriggerTransmit）；
7. **新建 SWC `LinRouteHdlr`**：维护收发映射表 `RxToTxMap` 与 8 字节缓冲（LIN 单帧无分段），实现 `Cdd_RxIndication`、`Cdd_TxConfirmation`、`Cdd_TriggerTransmit` 三个回调接口。

### 2.3 LIN 休眠唤醒与电源保持

#### 1. 两种唤醒检测方案对比与互斥约束

| 特性 | 方案 A：LIN Controller 检测 | 方案 B：LIN Transceiver 检测 |
| --- | --- | --- |
| 检测机制 | Sleep 态仅开唤醒中断（CYT2B98：`INTR_MASK = LIN_REG_INTR_MASK_RXWAKE_SET`，仅使能 `RX_WAKEUP_DONE`），总线 250µs～5ms 显性脉冲置 `RX_W_DONE` | 收发器（如 TLE7259）内部 Wake and Bus Comparator 切 Standby 并越过 Receiver 直接拉低 RxD / 拉高 TxD，软件轮询引脚电平 |
| 唤醒上报时机 | `Lin_Isr_TxRx_Internal` 中立刻上报 | 周期函数轮询发现后上报 |
| 实时性 | 高（硬件中断触发，独立于协议引擎，无需配波特率） | 中等（取决于函数调度周期） |
| 对收发器依赖 | 收发器需在 RxD 上产生下降沿 | 收发器需支持唤醒检测 |
| 适用场景 | 需要快速响应的系统 | 实时性要求不高 / 需精确区分唤醒源 |

> ⚠️ **互斥约束**：两种方案**二选一**。若选 **Controller 方案**，`LinIf_CheckWakeup` 走 `Lin_CheckWakeup` 分支、不走 LinTrcv——必须在 DaVinci 中**关闭 Lin Transceiver 的 Wake Up Support**。

#### 2. 唤醒链与三处配套配置

唤醒完整调用链（`Lin_Isr_TxRx_Internal` → `Lin_EcuMCheckWakeupWrapper` → `EcuM_CheckWakeup` → `LinIf_CheckWakeup` → `Lin_CheckWakeup` → `EcuM_SetWakeupEvent` → ComM/LinSM，图见第 3 节 `ch07-16`）需核对三处配置（图见第 3 节 `ch07-17`～`ch07-20`）：
1. **`EcuMWakeupSources`**：LIN 唤醒源**只配 Check Wakeup Timeout，不配 Validation Timeout**（由 `Lin_CheckWakeup` 直接确认）；
2. **`LinChannelWakeupSupport`**：逐通道开启唤醒支持；
3. **`LinChannelEcuMWakeupSource`**：四路 LIN 掩码分别为 **`32 / 64 / 128 / 256`（bit5～bit8）**。若旧版工具生成器未放开界面，需手动修改这两个参数并核查生成代码是否被保留。

#### 3. 休眠链与回睡负向测试

休眠由两个触发源汇入共同后链（图见第 3 节 `ch07-21`）：
- **触发源 A（休眠指令）**：Master 发送 `NAD=0`、其余字节 `0xFF` 的诊断帧 → `LinIf_RxIndication_DiagRequest` → `LinSM_GotoSleepIndication`；
- **触发源 B（空闲超时）**：总线无活动 → bus idle timer **4s** 超时进入 Sleep。
- **验收规则**：必须执行**回睡负向测试**——“唤醒能通、回睡也能通”，该路 LIN 的 ComM 通道才算真正配通。

#### 4. 电源保持与 TLE7259 自持引脚设计

- **上电链**：TLE7259 检测到唤醒 → 切 Standby 并拉高 `INH`（网络名 `O_LM5148_EN`）→ 经光耦拉高 `O_S_DCDCEn` → SBC 上电 → MCU 启动后主动拉高 **`O_S_DCDCEn_M` 自持**；此后即使 LIN 回 Sleep、`INH` 变 Floating，MCU 也不会掉电。
- **休眠链**：进 Sleep 后 INH 变 Floating；MCU 走完 `PostRun → WaitForNvM → Shutdown` 后拉高 `O_S_SleepMode_M` → `O_S_DCDCEn` 拉低 → SBC 断电。

| 对比项 | CAN 收发器（TCAN1145） | LIN 收发器（TLE7259） |
| --- | --- | --- |
| 通信停止时 SM 动作 | Normal → **Standby 即停** | Normal → 只能**拉低 EN 直入 Sleep**（无法软件切 Standby） |
| 此时 INH 状态 | **保持高**（SBC 持续供电） | **Floating**（无法维持供电） |
| 架构结论 | MCU 可稳走完下电序列 | 一进 Sleep 供电即断 → **必须加 MCU 自持引脚** |

### 2.4 Slave 报文收发与诊断分流

1. **接收三阶段与 Drc 决策**（图见第 3 节 `ch07-22`）：
   - **Header 到达**：`RX_H_DONE` → `Lin_HandleRxHeaderSlave_Internal` 读 `PID_CHECKSUM` → `Lin_LinIfHeaderIndicationWrapper` → `LinIf_HeaderIndication`；
   - **Drc 决策**：LinIf 按 PID/帧配置判定本帧为 **RX（收） / TX（发） / IGNORE（忽略）**，驱动据结果写硬件命令寄存器；
   - **Response 到达**：`RX_R_DONE` → `Lin_HandleRxResponseSlave_Internal` 读 `DATA0/DATA1` → `Lin_LinIfRxIndicationWrapper` → `LinIf_RxIndication` 分流。
2. **发送调用链**（图见第 3 节 `ch07-23`、`ch07-24`）：Header 到达判定 `Drc = TX` 后：
   - **诊断响应（PID `0x7D` / Frame ID `0x3D`）**：`LinIf_HeaderIndication_DiagTx` 检查 **`sendResponseFlag`**，响应未准备好时置 `0` 不发（宁可等下一轮调度也不发半成品）；
   - **无条件帧**：`LinIf_HeaderIndication_Unconditional` → `PduR_LinIfTriggerTransmit` → `Com_TriggerTransmit`（应用报文）或 `Cdd_TriggerTransmit`（路由报文）现取缓冲写 `DATA0/DATA1` 并置 TX 命令 → `TX_R_DONE` 上报 `TxConfirmation`。
   - **与 CAN 关键差异**：LIN Slave 发送是被动的、瞬时的（Header 到达瞬间从缓冲直取），因此 **LIN 信号更新必须领先调度表至少一个槽位**。
3. **B 服务与 UDS 诊断分岔**（图见第 3 节 `ch07-25`）：代码分岔点在 `LinIf_RxIndication_DiagRequest`——先判 `LinSduPtr[0] == 0x00`（休眠帧）；再试 **B 服务**（命中即截胡处理并顺手关 TP 连接）；不命中才转入 **LinTp → PduR → Dcm**：

| 对比维度 | **B 服务（节点配置服务）** | **UDS 诊断服务** |
| --- | --- | --- |
| 服务 ID | `0xB0~0xB7`（如 `0xB2` ReadByIdentifier、`0xB6` SaveConfiguration、`0xB7` AssignFrameIdRange 等 `LinIf_NcRxIndication_*` 族） | `0x10 / 0x22 / 0x2E / 0x31`…（Dcm 全集） |
| 帧形态 | **全部单帧**（一个 `0x3C` 帧内完成，不走 LinTp） | 请求/响应可多帧 → **走 LinTp**（SF/CF 分段重组） |
| 处理者 | **LinIf 内置**（`LinIf_NcRxIndication_Main`，无需 Dcm 参与） | **LinTp → PduR → Dcm** |
| 用途 | NAD/帧 ID 分配、波特率配置、读写标识符 | 常规车辆诊断 |

### 2.5 LIN CANoe 工程与测试

1. **错误注入验证容错**（图见第 3 节 `ch07-26`～`ch07-35`）：在 CANoe 建 **Test Module**，添加 **LIN Stress IG** 与 **LIN Disturbance Block**，对应验证从机错误处理路径 `Lin_ReportSlaveError_Internal`：
   - 干扰 Response Checksum 字节 → **`CSError (Invalid checksum)`**；
   - 干扰 Response 数据字节 D1 → **`RcvError (Invalid response)`**；
   - 干扰 Header Sync 场 → **`SyncError (Invalid Sync Byte)`**；
   - Stress IG 注入 Header Error Frame（亦支持总线短路、休眠唤醒扰动）。
2. **LDF 预定义命令与 Slave Node 仿真**（图见第 3 节 `ch07-36`～`ch07-39`）：利用 CANoe **Predefined Commands** 执行 `AssignNAD`、`Assign Frame-ID`；调试 ECU Master 路时在 Simulation Setup 挂接 LIN Slave 仿真节点并绑定 LDF 应答轮询。

### 2.6 Slave 通信异常七步排查流程

针对“CANoe 观察不到 Rx Response”的典型故障，按硬件→驱动→时钟→BSW→仿真环境顺序排查（图见第 3 节 `ch07-40`～`ch07-50`）：
1. 示波器量 LIN 收发器 **EN 引脚**（低电平即未使能）；
2. 通过 DIO 拉高 EN 后复测 TP 点（仍为低则排查 DIO/Port 配置）；
3. 核查 EB Port 引脚驱动能力：`PortPinOutputDriver` 须配为 **`PORT_PIN_OUT_MODE_STRONG`**（强驱）；
4. 核对 MCU 与 CANoe 波特率口径（如 CANoe `19231` bps vs MCU `20000` bps），并核查 EB `McuClockReferencePoint`（`CLK_LIN1`）；
5. 同步调整 CANoe 侧 LIN 波特率一致；
6. 确认 LIN BUS 的 **`IpduGroup` 已激活**（可在 BswM 的 `WakeToRun` ActionList 中直接激活）；
7. 接真实 ECU 联调时，在 CANoe LIN Simulation Setup 中将仿真 **Slave Node 与 Master Node 设为 `Inactive`**。

## 3. 关键时序与图

### 3.1 LIN 协议基础

![LIN 主从架构](assets/ch07-1.svg)
> 图：展示 LIN 单主多从拓扑、Master 按调度表发 Header 与 Slave 靠 Synch 场自同步的被动应答关系。

![LIN 帧结构](assets/ch07-2.svg)
> 图：拆解 LIN 报文 Header（Break/Synch/PID）与 Response（Data + 8 位带进位累加取反 Checksum）各字段位宽及 Classic/Enhanced 校验差异。

![PID 计算规则](assets/ch07-3.svg)
> 图：图解 6 位 Frame ID 叠加 P0 偶校验与 P1 奇校验组装成总线 8 位 PID 的位运算规则。

### 3.2 LIN 报文路由

![LIN 路由需求与思路](assets/ch07-4.svg)
> 图：对比默认进 Com 通路与跨路 LIN 网关需求，引出用 CDD（`LinRouteHdlr`）承接路由报文的解法。

![第 1 步：删除 LDF 文件中水泵相关的报文和信号](assets/ch07-5.png)
> 图：在 LDF 编辑器中删除待路由的水泵报文与信号，避免导入 DaVinci 时被自动分配到 Com。

![第 2 步：CDD 模块的 CddPduRUpperLayerContribution](assets/ch07-6.png)
> 图：在 DaVinci 新增 CDD 模块时勾选 `CddPduRUpperLayerContribution`，打通 CDD 与 PduR 的上层贡献容器。

![第 3 步：EcuC 模块手动添加对应的 PDU](assets/ch07-7.png)
> 图：在 EcuC 手动建立收发路由 PDU（带 Route/CDD 后缀），供 LinIf、CDD 与 PduR 共同引用。

![第 4 步：LinIf 模块添加相应的 LinIfFrame](assets/ch07-8.png)
> 图：在 LinIf 模块新增 `LinIfFrame` 容器，用于承接从 LDF 剥离出来的待路由 LIN 帧。

![第 4 步（续）：LinIfFrame 配置细节](assets/ch07-9.png)
> 图：将新建 `LinIfFrame` 与第 3 步手建的 EcuC PDU 绑定，确定帧类型与收发方向。

![第 5 步：CDD 模块添加对应的 RxPDU](assets/ch07-10.png)
> 图：在 CDD 模块配置 `RxPDU` 并引用同一 EcuC PDU，建立路由报文的接收入口。

![第 6 步：PduR 模块添加相应的 Routing Path](assets/ch07-11.png)
> 图：在 PduR 模块中创建路由路径表项，衔接 LinIf 与 CDD 两侧的 PDU 转发通道。

![第 6 步（续）：Routing Path 配置 2](assets/ch07-12.png)
> 图：配置 PduR 中 `LinIf → CDD` 的接收向路由映射细节，确保接收报文送达 `Cdd_RxIndication`。

![第 6 步（续）：Routing Path 配置 3](assets/ch07-13.png)
> 图：配置 PduR 中 `CDD → LinIf` 的发送向路由与 TriggerTransmit 通路，用于向目标 LIN 路发包。

![第 7 步：LinRouteHdlr 模块](assets/ch07-14.png)
> 图：在 DaVinci 中创建 SWC `LinRouteHdlr`，承接路由映射表维护与三个 CDD 回调接口实现。

![路由的函数调用链](assets/ch07-15.svg)
> 图：完整串联 `Lin_Isr_TxRx_Internal` 经 `LinIf/PduR/Cdd_RxIndication` 查 `RxToTxMap` 缓存并由目标路 `Cdd_TriggerTransmit` 发出的调用链。

### 3.3 LIN 休眠唤醒

![唤醒侧完整调用链](assets/ch07-16.svg)
> 图：展示 LIN 总线唤醒脉冲触发 `RX_W_DONE` 后经 `EcuM_CheckWakeup`、`LinIf_CheckWakeup` 直达 ComM/LinSM 状态切换的全链路。

![EcuM：Check Wakeup Timeout 配置](assets/ch07-17.png)
> 图：DaVinci `EcuMWakeupSources` 配置界面，LIN 唤醒源仅配置 Check Wakeup Timeout 而省略 Validation Timeout。

![LinChannelEcuMWakeupSource / LinChannelWakeupSupport 配置](assets/ch07-18.png)
> 图：MCAL Lin 模块中通道唤醒支持与 EcuM 唤醒源引用参数总览（旧版工具须确认手改值未被覆盖）。

![LinChannelWakeupSupport（逐通道）](assets/ch07-19.png)
> 图：逐通道开启四路 LIN 的 `LinChannelWakeupSupport` 布尔使能开关。

![LinChannelEcuMWakeupSource（逐通道掩码）](assets/ch07-20.png)
> 图：配置四路 LIN 对应的 EcuM 唤醒源掩码 `32 / 64 / 128 / 256`（对应 bit5～bit8）。

![休眠完整调用链](assets/ch07-21.svg)
> 图：展示休眠指令（`NAD=0` 帧）与 bus idle 4s 超时两条路径汇入 `LinSM_TriggerGotoSleep` → `Lin_GoToSleepInternal` 的完整序列。

### 3.4 报文收发逻辑

![接收三阶段与 Drc 决策](assets/ch07-22.svg)
> 图：拆解 Slave 接收 Header 后经 `LinIf_HeaderIndication` 执行 Drc（收/发/忽略）决策并写寄存器触发后续硬件动作的三阶段流程。

![Slave 发送调用链](assets/ch07-23.svg)
> 图：展示 `Drc=TX` 后诊断响应靠 `sendResponseFlag` 门控、无条件帧靠 `TriggerTransmit` 瞬时从 Com/CDD 缓冲取数发送的调用链。

![收发调用链总图](assets/ch07-24.svg)
> 图：全景对照 Slave 接收四分支（无条件帧/休眠指令/B 服务/UDS）与发送两分支（无条件帧/诊断响应）的 BSW 调用路径。

![诊断请求分岔](assets/ch07-25.svg)
> 图：展示 `LinIf_RxIndication_DiagRequest` 先判 `NAD==0x00` 休眠帧、再尝试 `0xB0~0xB7` B 服务就地截胡、最后转 `LinTp` 的分支逻辑。

### 3.5 LIN CANoe 工程与测试

![Test Module 创建（添加 LIN Stress IG 与 LIN Disturbance Block）](assets/ch07-26.png)
> 图：在 CANoe 中创建 Test Module 并挂载 LIN Stress IG 与 LIN Disturbance Block 用于总线容错注入测试。

![LIN Disturbance Block 配置](assets/ch07-27.png)
> 图：LIN Disturbance Block 干扰参数配置界面，用于精准定位要破坏的帧字段（Sync/Data/Checksum）。

![干扰 Response Byte CS（校验和字节）](assets/ch07-28.png)
> 图：配置 Disturbance Block 针对 LIN Response 最后一个校验和字节（CS）实施位翻转干扰。

![干扰结果：CSError (Invalid checksum)](assets/ch07-29.png)
> 图：CANoe Trace 实测截图，校验和字节被破坏后立即触发并记录 `CSError (Invalid checksum)`。

![干扰 Response Byte D1（数据字节）](assets/ch07-30.png)
> 图：配置 Disturbance Block 对 LIN Response 数据场 D1 字节注入总线干扰。

![干扰 Header Sync Byte（同步场）](assets/ch07-31.png)
> 图：配置 Disturbance Block 对 Header 中的 `0x55` Synch 同步场注入干扰，测试从机波特率同步容错。

![干扰结果：RcvError (Invalid response)](assets/ch07-32.png)
> 图：CANoe Trace 实测截图，干扰 Response 数据场后报出 `RcvError (Invalid response)` 错误。

![干扰结果：SyncError (Invalid Sync Byte)](assets/ch07-33.png)
> 图：CANoe Trace 实测截图，破坏同步场后导致从机位时间测量失败并触发 `SyncError (Invalid Sync Byte)`。

![LIN Stress IG：发送 Header Error Frame](assets/ch07-34.png)
> 图：在 LIN Stress IG 中勾选构造并主动发送 Header 错误帧（亦支持总线短路与休眠扰动注入）。

![发送 Header Error Frame 结果](assets/ch07-35.png)
> 图：CANoe Trace 实测显示总线上已成功注入并捕获到异常 Header Error Frame。

![AssignNAD（分配初始 NAD）](assets/ch07-36.png)
> 图：CANoe LDF Predefined Commands 界面发送 `AssignNAD` 节点配置服务命令，用于从节点 NAD 分配。

![Assign Frame-ID（分配帧 ID）](assets/ch07-37.png)
> 图：CANoe LDF Predefined Commands 界面发送 `Assign Frame-ID` 命令，动态配置或重映射从节点帧 ID。

![CANoe 作为 Slave Node 配置（一）](assets/ch07-38.png)
> 图：在 CANoe Simulation Setup 中为待测 Master 路添加 LIN Slave 仿真节点（配置步骤一）。

![CANoe 作为 Slave Node 配置（二）](assets/ch07-39.png)
> 图：为 CANoe LIN Slave 仿真节点绑定对应 LDF 文件，使其在真实 ECU Master 轮询时按表应答（步骤二）。

### 3.6 常见问题汇总

![第 1 步：LIN Transceiver EN 引脚](assets/ch07-40.png)
> 图：示波器实测 LIN 收发器 EN 使能引脚处于低电平，定位收发器尚未使能进入正常工作态。

![第 2 步：通过 DIO 拉高该引脚](assets/ch07-41.png)
> 图：软件执行 DIO 拉高后示波器量 TP 点仍为低电平，表明 Port 引脚输出配置或驱动能力异常。

![第 3 步：PortPinOutputDriver 配置为 STRONG](assets/ch07-42.png)
> 图：EB tresos 中将 EN 对应引脚的 `PortPinOutputDriver` 改为 `PORT_PIN_OUT_MODE_STRONG` 强驱以解决拉不高问题。

![第 4 步：MCU 波特率配置](assets/ch07-43.png)
> 图：EB tresos 中将 MCU 侧 LIN 通道波特率由 `20000` 修正为与上位机一致的 `19231`（步骤一）。

![第 4 步（续）：波特率配置细节](assets/ch07-44.png)
> 图：EB tresos LIN 模块波特率分频及通道参数匹配细节（步骤二）。

![第 4 步（续）：波特率配置细节 3](assets/ch07-45.png)
> 图：EB tresos LIN 通道时钟分频与采样配置核对细节（步骤三）。

![第 4 步（续）：EB 配置 McuClockReferencePoint（CLK_LIN1，LIN 时钟参考点）](assets/ch07-46.png)
> 图：EB 中核对 `McuClockReferencePoint`（`CLK_LIN1`）时钟参考点频率，保证硬件波特率分频基准确认无误。

![第 5 步：CANoe 修改 LIN 波特率](assets/ch07-47.png)
> 图：CANoe LIN 通道属性中同步核对并修改波特率，保证上下位机速率口径完全对齐。

![第 6 步：LIN BUS 的 IpduGroup 需要激活](assets/ch07-48.png)
> 图：在 BswM 的 `WakeToRun` ActionList 中补充激活 LIN BUS 对应的 Com `IpduGroup`（配置一）。

![第 6 步（续）：激活配置](assets/ch07-49.png)
> 图：确认 BswM Action 中 LIN 收发 `IpduGroup` 均置为 Start 状态，解除通信组静默拦截（配置二）。

![第 7 步：Simulation Setup 节点设为 Inactive](assets/ch07-50.png)
> 图：接入真实 ECU Slave 测试时，在 CANoe Simulation Setup 中将仿真 Slave/Master Node 设为 `Inactive` 避免总线冲突。

![休眠唤醒异常现场（VSCode 调试）](assets/ch07-51.png)
> 图：VSCode 断点调试 `Lin_Isr_TxRx_Internal` 现场，捕捉到休眠后中断掩码被重写的缺陷位置。

![休眠唤不醒根因链](assets/ch07-52.svg)
> 图：完整还原旧版 MCAL 在 `Lin_Isr_TxRx_Internal` 尾部无条件调 `Lin_PrepareSlaveForHeaderRx_Internal` 覆盖 `RXWAKE_SET` 掩码的根因链。

## 4. 常见问题汇总

### 4.1 LIN Slave Node 通信异常（无 Rx Response）

- **问题**：接入真实 ECU 作为 LIN Slave Node 调试时，为何 CANoe 上始终观察不到 Rx Response？
- **现象**：CANoe 侧发出调度表 Header，但总线无从机应答、通信调不通。
- **根因**：多因素叠加阻塞收发链路——① 收发器 EN 引脚未拉高，且 Port 输出驱动模式未配为强驱（`PORT_PIN_OUT_MODE_STRONG`）导致 DIO 拉高失败；② MCU 波特率（20000）与 CANoe（19231）不一致或 `CLK_LIN1` 时钟参考点偏差；③ BswM `WakeToRun` 未激活 LIN `IpduGroup`；④ CANoe Simulation Setup 仿真 Slave/Master 节点未设 `Inactive` 抢占总线。
- **解决**：① 示波器核查 EN 引脚并调 DIO 拉高，在 EB 将 `PortPinOutputDriver` 配为 **`PORT_PIN_OUT_MODE_STRONG`**；② 统一 MCU 与 CANoe 波特率并核对 EB `McuClockReferencePoint`（`CLK_LIN1`）；③ 在 BswM `WakeToRun` ActionList 中激活 LIN BUS `IpduGroup`；④ 在 CANoe Simulation Setup 将仿真 Slave/Master 设为 **`Inactive`**（见 `ch07-40`～`ch07-50`）。
- **预防**：LIN 首轮台架调通前建立“EN 引脚强驱 + 波特率/`CLK_LIN1` 一致性 + BswM `IpduGroup` 激活 + CANoe 仿真节点退位”四项联调准入检查。

### 4.2 LIN 收到休眠指令后无法总线唤醒

- **问题**：上位机发送休眠指令（`NAD=0`、其余 `0xFF`）使 LIN 通道切到 Sleep 后，为何后续再用 CANoe 发 LIN 报文再也无法唤醒该路 LIN？
- **现象**：休眠指令生效、通道正常由 `Operational` 切入 `Sleep`，但随后总线发送任意报文/唤醒脉冲均无法唤起。
- **根因**：旧版 MCAL 代码存在 ISR 中断掩码时序缺陷（见 `ch07-51`、`ch07-52`）——`Lin_Isr_TxRx_Internal` 在 Slave 分支内调用 `LinIf_RxIndication` → `Lin_GoToSleepInternal` 刚将 `INTR_MASK` 设为“只开唤醒中断（`RXWAKE_SET`）”，但同一 ISR 尾部**无条件**调用 `Lin_PrepareSlaveForHeaderRx_Internal` 准备收下一帧 Header，立即覆盖掉了刚设好的唤醒中断掩码。
- **解决**：采用 FAE 修复版 `Lin_Common_Li.c`（`171/195/207/219` 行四处同款），在 `Lin_Isr_TxRx_Internal` 各 Slave 分支调用 `Lin_PrepareSlaveForHeaderRx_Internal` 前增加通道状态门控：
  ```c
  if (Lin_VarChGet(ChannelIndex)->Lin_ch_stimulation
      != LIN_INTERNAL_GOTOSLEEPINTERNAL_API) {
    Lin_PrepareSlaveForHeaderRx_Internal( ChannelIndex );
  }
  ```
  通道处于休眠状态时跳过准备收 Header，保留 `RXWAKE_SET` 掩码，使下次唤醒脉冲正确触发 `RX_W_DONE` → `Lin_EcuMCheckWakeupWrapper`。
- **预防**：凡新集成或升级 LIN MCAL，必测“发送 `NAD=0` 休眠指令入睡 → 再发总线唤醒脉冲”闭环用例（回睡与唤醒组合回归）。

### 4.3 唤醒检测方案互斥或 TLE7259 无自持导致下电异常

- **问题**：为何配置了 Controller 唤醒中断却发生唤醒分支冲突，或 LIN 休眠瞬间 MCU 直接断电走不完 Shutdown？
- **现象**：`LinIf_CheckWakeup` 误入 LinTrcv 分支导致检查失败；或者 LIN 一切入 Sleep，MCU 未等 `NvM_WriteAll` 完成即被 SBC 断电复位。
- **根因**：① 唤醒检测未遵守二选一互斥约束，选了 LIN Controller 方案却未关闭 Lin Transceiver 的 `Wake Up Support`；② TLE7259 无法软件驻留 Standby，拉低 EN 直入 Sleep 后 `INH` 变为 `Floating`，若无 MCU 自持引脚维持 `O_S_DCDCEn`，SBC 供电瞬间消失。
- **解决**：① 选用 Controller 唤醒检测时，在 DaVinci 中明确关闭 Lin Transceiver 的 `Wake Up Support`；② 硬件与启动代码加入 **`O_S_DCDCEn_M` MCU 自持引脚**上电自锁，直至 `PostRun → WaitForNvM → Shutdown` 走完再拉高 `O_S_SleepMode_M` 主动断电。
- **预防**：设计阶段对照收发器模式机（Standby 是否维持 `INH` 高电平）评审下电自持电路，并将 `LinIf_CheckWakeup` 分支路径与 4s bus idle 回睡纳入台架必测项。

## 5. 踩坑清单 / 经验法则

- [ ] **PID ≠ Frame ID**：总线上收发与寄存器识别的是含 P0/P1 校验位的 8 位 PID，配置前按公式核验（如诊断请求 `0x3C` / 响应 `0x3D`）。
- [ ] **跨路 LIN 报文路由改走 CDD**：待路由报文先从 LDF 删除防进 Com，再按 `EcuC → LinIfFrame → CDD RxPDU → PduR Routing Path → LinRouteHdlr` 七步打通。
- [ ] **LIN 信号更新必须领先调度表至少 1 个槽位**：Slave 发送在 Header 到达瞬间通过 `TriggerTransmit` 直取缓冲，诊断响应未就绪时用 `sendResponseFlag = 0` 屏蔽半成品回复。
- [ ] **B 服务与 UDS 分岔先试 `0xB0~0xB7`**：`LinIf_RxIndication_DiagRequest` 先判 `NAD=0` 休眠、再截胡 B 服务单帧（并关 TP）、不命中才交给 `LinTp → Dcm`。
- [ ] **Controller 与 Transceiver 唤醒检测二选一**：选 Controller 中断唤醒必须关闭 LinTrcv `Wake Up Support`；EcuM LIN 源只配 Check Wakeup Timeout，四路掩码 `32/64/128/256` 改后核对生成代码。
- [ ] **TLE7259 必加 MCU 电源自持脚**：TLE7259 进 Sleep 后 `INH` 变 Floating，MCU 必须拉高 `O_S_DCDCEn_M` 自持，待 `WaitForNvM → Shutdown` 完成后再撤电。
- [ ] **唤醒能通、回睡也能通才算配通**：除唤醒测试外，必测 4s bus idle 超时回睡及“`NAD=0` 休眠后再次总线唤醒”（核查 `Lin_Common_Li.c` ISR 掩码门控）。
- [ ] **Slave 通信异常先查四件套**：EN 引脚 `PORT_PIN_OUT_MODE_STRONG`、MCU/CANoe 波特率与 `CLK_LIN1` 口径、BswM `WakeToRun` 激活 `IpduGroup`、CANoe 仿真节点设 `Inactive`。

## 6. 关联概念卡

- LIN 协议与数据库：[01-主从与调度表](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/01-主从与调度表.md) ｜ [02-帧结构](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/02-帧结构.md) ｜ [03-波特率与同步](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/03-波特率与同步.md) ｜ [01-LDF结构](../../../05-汽车网络通讯/1-L1基础/LIN/LDF与配置/01-LDF结构.md) ｜ [02-LDF](../../../05-汽车网络通讯/1-L1基础/通讯数据库/02-LDF.md)
- LIN 驱动、服务栈与传输层：[02-LinDrv接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/02-LinDrv接口契约.md) ｜ [03-与CanIf-LinIf集成](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/03-与CanIf-LinIf集成.md) ｜ [04-LinSM](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/04-LinSM.md) ｜ [06-CanIf-LinIf](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/06-CanIf-LinIf.md) ｜ [02-LinTp](../../../05-汽车网络通讯/2-L2进阶/传输层/02-LinTp.md)
- 路由、唤醒与底层配置：[01-CDD定位与边界](../../../04-MCAL与外设驱动/2-L2进阶/CDD设计方法论/01-CDD定位与边界.md) ｜ [02-PduR](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/02-PduR.md) ｜ [01-Com](../../../07-AUTOSAR架构/2-L2进阶/通讯服务栈/01-Com.md) ｜ [03-唤醒源](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/03-唤醒源.md) ｜ [02-规则配置](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/BswM/02-规则配置.md) ｜ [01-Port配置](../../../04-MCAL与外设驱动/1-L1基础/Port与Dio/01-Port配置.md) ｜ [01-时钟初始化](../../../04-MCAL与外设驱动/2-L2进阶/Mcu模块/01-时钟初始化.md)
- 测试工具与排障实录：[01-CANoe](../../../09-调试与测试/2-L2进阶/总线工具/01-CANoe.md) ｜ [02-checksum类型](../../../05-汽车网络通讯/1-L1基础/LIN/排障/02-checksum类型.md) ｜ [03-排障实录](../../../05-汽车网络通讯/1-L1基础/LIN/排障/03-排障实录.md) ｜ [01-DaVinci-Configurator](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/01-DaVinci-Configurator.md) ｜ [02-EB-tresos](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/02-EB-tresos.md)
