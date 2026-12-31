# 04-LinSM

> 一句话定位：LIN 网络的模式与调度表管家——由 ComM 通过 `LinSM_RequestComMode` 驱动休眠与唤醒，同时向 BswM/应用提供 `LinSM_ScheduleRequest` 切表接口；LIN 网络"不轮询了/睡不下去"的排障从它查起。
> 等级：L2 ｜ 前置：[03-CanSM](03-CanSM.md)

## 原理

### LinSM 调度表切换 sequence（本篇核心图）

![LinSM_ScheduleRequest：请求→安全边界切换→Confirmation 通知](../../_assets/svg/通讯服务栈-04-LinSM-01.svg)

要点（依据 `AUTOSAR_SWS_LINStateManager` 与 `AUTOSAR_SWS_LINInterface`）：
- 切换不是立即生效——LIN 主机要把当前帧/槽位跑完到达安全边界才切表，完成切换后由 LinIf 回调 **`LinSM_ScheduleRequestConfirmation(network, schedule)`**，LinSM 再通过 **`BswM_LinSM_CurrentSchedule(network, schedule)`** 通知上层（**不存在** `LinSM_GetState` 轮询接口）；
- 对 `RUN_CONTINUOUS`（连续运行）调度表，`LinIf` 对挂起但未生效的新请求采用**直接覆盖**语义（不存在可配深度队列满就拒收）；对 `RUN_ONCE`（单次运行）调度表，`LinIf` 内部队列深度由该通道配置的 `RUN_ONCE` 表数量隐式决定；
- **`LinSM_ScheduleRequest` 返回 `E_NOT_OK`** 的条件是：通道当前不处于 `LINSM_FULL_COM`，或上一条请求的确认超时定时器（`LinSMConfirmationTimeout`）尚未结束（`LinSM` 自身同时只允许存在 1 个待确认的请求）。

> [!TIP]
> **单在途确认铁律**：`LinSM` 同时只守一个待确认请求窗口。连续调用 `LinSM_ScheduleRequest` 时，务必等上一条触发 `BswM_LinSM_CurrentSchedule` 回调后再发下一条，否则新请求直接返回 `E_NOT_OK`。

### LinSM 状态机（每 LIN 通道一份）

![LinSM 通道状态机（AUTOSAR SWS_LinSM 标准口径）](../../_assets/svg/通讯服务栈-04-LinSM-02.svg)

### 睡眠/唤醒与 `NULL_SCHEDULE` 规则

1. **初始化与唤醒后默认为 `NULL_SCHEDULE`**：按 `[SWS_LinIf_00233]` / `[SWS_LinIf_00439]`，无论刚完成 `LinSM_Init` 还是刚从睡眠唤醒进入 `LINSM_FULL_COM`（`LINIF_CHANNEL_OPERATIONAL`），`LinIf` 必须处于 **`NULL_SCHEDULE`（索引 0，总线不发送任何帧头）**——绝不会自动起跑 LDF 里的第一张业务表！必须由 BswM 响应 `BswM_LinSM_CurrentState(LINSM_FULL_COM)` 后显式调用 `LinSM_ScheduleRequest(network, targetSchedule)` 才会开始轮询。
2. **睡眠序列（无 `LinSM_GotoSleep` API）**：`ComM_RequestComMode(channel, COMM_NO_COMMUNICATION)` 调用 **`LinSM_RequestComMode(network, COMM_NO_COMMUNICATION)`**（或从机/总线空闲超时触发 `LinSM_GotoSleepIndication`），LinSM 在主态 `LINSM_FULL_COM` 下切入子状态 **`LINSM_GOTOSLEEP`** 并调用 `LinIf_GotoSleep()`。主机在总线上广播 **goto-sleep 命令帧**（PID `0x3C`，数据域 **8 字节**：`0x00 FF FF FF FF FF FF FF`，即 `0x00` + 7 个 `0xFF`），从机收到后各自休眠；主机随后停发帧头、LinDrv 进 SLEEP 模式。完成后 LinIf 回调 `LinSM_GotoSleepConfirmation(network, TRUE)`，LinSM 进入 **`LINSM_NO_COM`** 并通知 `ComM_BusSM_ModeIndication` 与 `BswM_LinSM_CurrentState`（依据：项目手册第7章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）。
3. **唤醒序列（无 `LinSM_WakeUp` API）**：`ComM_RequestComMode(channel, COMM_FULL_COMMUNICATION)` 调用 **`LinSM_RequestComMode(network, COMM_FULL_COMMUNICATION)`**，LinSM 调用 `LinIf_Wakeup()` 让 LinDrv 发唤醒脉冲（典型 250µs～5ms 显性电平），或总线上任一节点拉低总线触发被动唤醒；唤醒确认经 `LinSM_WakeupConfirmation(network, TRUE)` 返回后，LinSM 进入 **`LINSM_FULL_COM`**（子状态 `LINSM_RUN_COMMUNICATION`），再由 BswM 调度表请求接管。协议细节见 [主从与调度表](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/01-主从与调度表.md)。

![LIN 休眠双触发源完整调用链](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-21.svg)

> 图：休眠指令（NAD=0x00）与 bus idle（如 4s）超时两条路径汇入 `LinSM_GotoSleepIndication` 后经 `Lin_GoToSleepInternal` 进 Sleep（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

> [!WARNING]
> **唤醒默认 `NULL_SCHEDULE`**：不论是冷启动初始化还是睡眠唤醒，进入 `LINSM_FULL_COM` 后 `LinIf` 必定停在 `0` 号 `NULL_SCHEDULE`（不发任何帧头）。若不在 BswM 配置“收到 `LINSM_FULL_COM` 即调用 `LinSM_ScheduleRequest`”的规则，总线将保持静默。

### 与 ComM / BswM 的接口分工

- **ComM ↔ LinSM**：`ComM` 调用 **`LinSM_RequestComMode(network, COMM_FULL_COMMUNICATION / COMM_NO_COMMUNICATION)`**（注：LIN 无只听不发模式，传 `COMM_SILENT_COMMUNICATION` 会返回 `E_NOT_OK`），LinSM 通过 `ComM_BusSM_ModeIndication` 汇报实际模式，可通过 `LinSM_GetCurrentComMode(network, &mode)` 查询当前通信模式。
- **BswM ↔ LinSM**：ComM 不管调度表；调度表切换由 BswM/应用调用 **`LinSM_ScheduleRequest(network, schedule)`**，并通过 **`BswM_LinSM_CurrentState`** 与 **`BswM_LinSM_CurrentSchedule`** 联动业务状态机。

## 详解

**LinSM 与 CanSM 的差异**——同一个"SM"岗位，两个网络的脾气不同：

| 维度 | CanSM | LinSM |
|---|---|---|
| 标准状态 | `CANSM_UNINIT` / `NO_COMMUNICATION` / `SILENT_COMMUNICATION` / `FULL_COMMUNICATION` | `LINSM_UNINIT` / `LINSM_NO_COM` / `LINSM_FULL_COM`（主节点含 `LINSM_RUN_COMMUNICATION` 与 `LINSM_GOTOSLEEP` 子状态；无 SILENT） |
| 调度表 | 无（CSMA 仲裁，谁有数据谁发） | 有（单主轮询，唤醒后默认 `NULL_SCHEDULE`，必须由 BswM 调 `LinSM_ScheduleRequest` 切表） |
| BusOff | 有恢复序列（快/慢恢复两段计时） | 无（单主网络不存在仲裁失败） |
| 收发器 | 经 CanTrcv 管模式 | 多数 LinDrv 直管，部分带独立 LinTrcv（经 LinIf 控制） |
| 睡眠机制 | NOCOM 序列（静默+停控制器+Trcv Standby/Sleep） | 广播 `0x3C` goto-sleep 帧（`0x00` + `0xFF`×7）或从机 bus idle 超时 |

**为什么调度表切换不立即生效**：LIN 从机的应答有超时窗口（帧超时见 [LIN 帧超时排障](../../../05-汽车网络通讯/1-L1基础/LIN/排障/01-帧超时.md)），主机若在帧中间硬切表，从机会丢响应；LinIf 保证在安全边界（当前帧或槽位结束）切换并回调 `LinSM_ScheduleRequestConfirmation`，代价是切换延迟——最快的切换也要等当前槽位结束，最慢要等当前表跑完一轮（具体取决于 `LinIfResumePosition` 配置）。

**从机节点没有调度表（AUTOSAR 从机仍可用 LinSM 管理休眠唤醒）**：LinIf 的调度逻辑（`LinIfScheduleTable`）只存在于主机；从机节点（多为智能执行器）无需调度表、只需按帧头决定收发或忽略，但在完整 AUTOSAR BSW 栈中从机仍可通过 LinIf+LinSM 响应 goto-sleep（NAD=0）和 bus idle 超时进休眠（依据：项目手册第7章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `LinSMComMNetworkHandleRef` | `LinSMChannel` 绑到 `ComMChannel` | 每 LIN 通道一条 | 绑错网络→模式请求打到另一条 LIN |
| `LinSMScheduleIndex` / `LinSMScheduleIndexRef` | 调度表索引及对应 `LinIfScheduleTable` 引用 | `0` 固定为 `NULL_SCHEDULE`，业务表从 `1` 起 | 增删表导致手动索引错位，应引用生成符号宏 |
| `LinSMConfirmationTimeout` | Wakeup / GotoSleep / ScheduleRequest 等待 LinIf 确认的超时时间 | 100～1000ms（需大于最长调度槽/唤醒时序） | 配太小→未等 LinIf 切表/唤醒完成就超时判定失败 |
| `LinSMModeRequestRepetitionMax` | 确认超时后 `LinSM` 重试次数 | 0～3 | 配 0 且偶发超时→直接回退或卡死 |
| `LinSMMainFunctionPeriod` | `LinSM_MainFunction` 调度周期（推进确认超时计数器） | 10ms | 太长→超时检测粒度变粗 |
| `LinSMDevErrorDetect` | 开发错误追踪 | Debug 版 `true` | 量产忘关→DET 检查开销 |

## 易错点与陷阱

1. **调度表索引错位**：现象是请求"切到诊断表"却轮询了别的表；原因是 `LinIfScheduleTable` 顺序变了而应用仍用写死的数字；对策：统一用生成头文件的调度表索引符号宏（如 `LinConf_LinSMSchedule_*`），禁止手写魔法数字。
2. **ScheduleRequest 在确认窗口未完成前连发返回 `E_NOT_OK`**：现象是连续切换调度表时后一次请求被拒；原因是前一条请求仍在等待 `LinSM_ScheduleRequestConfirmation`（`LinSMConfirmationTimeout` 运行中），`LinSM` 仅支持单条在途确认；对策：在 `BswM_LinSM_CurrentSchedule` 回调确认后再发下一次请求，或由 BswM 仲裁条件防重入。
3. **请求 `COMM_NO_COMMUNICATION` 后不等 `LinSM_NO_COM` 就断外设**：现象是从机节点没进睡眠、整机电流超标；原因是调完 `ComM_RequestComMode(NOCOM)` 就立刻关时钟/停任务，`0x3C` goto-sleep 帧还没发完；对策：下电序列里等待 `BswM_LinSM_CurrentState == LINSM_NO_COM`（即收到 `LinSM_GotoSleepConfirmation`）再推进下电，见 [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)。
4. **唤醒后停在 `NULL_SCHEDULE` 总线静默**：现象是节点进入 `LINSM_FULL_COM` 但总线上没有任何帧头；原因是唤醒后 `LinIf` 默认运行 `0` 号 `NULL_SCHEDULE`；对策：在 BswM 中配置规则——当 `BswM_LinSM_CurrentState == LINSM_FULL_COM` 且通道未跑目标表时自动调用 `LinSM_ScheduleRequest` 切入默认业务调度表。
5. **主机从机角色配置反了**：现象是总线上没人发帧头（双从机）或帧头无人应答（双主机）；原因是 `LinIf` 的 master/slave 角色与实际节点不符；对策：按 LDF 逐节点核对角色，LDF 是唯一事实源（见 [LinDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/02-LinDrv接口契约.md)）。
6. **把 LIN 的帧超时当 BusOff 排**：现象是某从机应答丢失、应用以为是网络状态机问题；原因 LIN 无 BusOff 概念，错误处理在 `LinIf`/`LinDrv` 的帧超时与校验和层；对策：走 [LIN 帧超时](../../../05-汽车网络通讯/1-L1基础/LIN/排障/01-帧超时.md) 的排障路径。

> [!CAUTION]
> **下电断电红线**：调用 `ComM_RequestComMode(COMM_NO_COMMUNICATION)` 后绝不能立即切断 MCU 或 LIN 收发器供电，必须等待 `BswM_LinSM_CurrentState == LINSM_NO_COM`（收到 `LinSM_GotoSleepConfirmation`）再推进下电；否则 `0x3C` goto-sleep 帧未发完即被掐电，从机全部滞留唤醒态导致整机休眠电流超标。

## 面试高频题

**Q1：`LinSM_ScheduleRequest` 的完整流程是什么？如何得知切换完成？**

<details>
<summary>点击展开参考答案与解析</summary>

BswM/应用调 `LinSM_ScheduleRequest(network, schedule)` → 若当前处于 `LINSM_FULL_COM` 且无在途待确认请求，`LinSM` 转发 `LinIf_ScheduleRequest` 并启动 `LinSMConfirmationTimeout` → `LinIf` 在安全边界（当前帧/槽位结束）切表后回调 `LinSM_ScheduleRequestConfirmation` → `LinSM` 通过 `BswM_LinSM_CurrentSchedule` 通知上层切换完成（非同步生效，也无 `LinSM_GetState` 轮询）。

</details>

**Q2：LIN 网络怎么进睡眠和唤醒？唤醒后会自动跑 LDF 第一张表吗？**

<details>
<summary>点击展开参考答案与解析</summary>

睡眠：`ComM_RequestComMode(NOCOM)` → `LinSM_RequestComMode(COMM_NO_COMMUNICATION)` → `LinSM` 进入 `LINSM_GOTOSLEEP` 并调 `LinIf_GotoSleep`，主机广播 `0x3C` goto-sleep 帧（`0x00` + `0xFF`×7），待 `LinSM_GotoSleepConfirmation` 后转入 `LINSM_NO_COM`。唤醒：`LinSM_RequestComMode(COMM_FULL_COMMUNICATION)` → `LinIf_Wakeup` 发唤醒脉冲，待 `LinSM_WakeupConfirmation` 后进入 `LINSM_FULL_COM`。**不会**自动跑业务表：初始化和唤醒后 `LinIf` 默认处于 **`NULL_SCHEDULE`（0 号空表）**，必须由 BswM 显式调用 `LinSM_ScheduleRequest` 才开始发帧头。

</details>

**Q3：LinSM 和 CanSM 的核心差异？**

<details>
<summary>点击展开参考答案与解析</summary>

三点——LinSM 有调度表切换（单主轮询网络的固有需求）、无 `SILENT_COMMUNICATION` 模式与 BusOff 恢复（单主无仲裁冲突）、睡眠靠 `0x3C` goto-sleep 命令帧显式广播（CAN 靠 NM 报文停发后各自休眠）。

</details>

**Q4：为什么调度表切换不能立即生效？**

<details>
<summary>点击展开参考答案与解析</summary>

LIN 主机按表逐槽发帧头，从机按帧头应答；若帧中间硬切表会打断从机应答造成帧超时。`LinIf` 必须等到当前帧/槽位边界才切换新表，因此请求与 `Confirmation` 之间必然存在延迟。

</details>

## 延伸

- [03-CanSM](03-CanSM.md)：同一岗位在 CAN 网络的形态（对照记忆）；
- [主从与调度表](../../../05-汽车网络通讯/1-L1基础/LIN/协议原理/01-主从与调度表.md)：调度表与 goto-sleep 的协议侧原理；
- [LinDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/02-LinDrv接口契约.md)：LinSM/LinIf 之下驱动层的接口边界；
- [EcuM 上下电时序](../系统服务栈/EcuM/02-上下电时序.md)：`LINSM_NO_COM` 在下电序列中的等待点；
- [LIN 帧超时](../../../05-汽车网络通讯/1-L1基础/LIN/排障/01-帧超时.md)：LIN 侧排障从帧级错误入手。
