# 03-Alarm与ScheduleTable

> 一句话定位：OS 里所有"按时间干活"的活儿都由 Counter 驱动——Alarm 是单点定时器，ScheduleTable 是带相位的时序脚本，RTE 的周期采样、任务激活全靠它们。
> 等级：L2 ｜ 前置：[01-任务与调度](01-任务与调度.md)

## 原理

### 共同的地基：Counter

Counter 是 OS 的"心跳计数器"（软 Counter 由 OS tick 递增，或硬件 Counter 由 GPT 驱动）。Alarm 和 ScheduleTable 都是**挂在某个 Counter 上的到期机制**——先有 tick，再有定时。

![1ms tick硬件到任务调度链](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch15-2.svg)

> 图：TriCore STM 通道每 1ms 触发 Os_TimerPfrtIsr，经 Os_CounterWorkJobs 到期动作与 SetEvent（或跨核 X-Signal）驱动任务调度（来源：[《AutoSAR CP开发学习资料》第15章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-15-章-OS-调度)）

### Alarm：单点闹钟

![Alarm 生命周期与到期动作](../../../_assets/svg/系统服务栈-Os-03-Alarm与ScheduleTable-01.svg)

- **绝对/相对设置**：`SetAbsAlarm`（到绝对计数值）/ `SetRelAlarm`（过 N tick）；
- **循环**：配了 `OsAlarmAutostart(cycle>0)` 或 SetRelAlarm 带 cycle 参数，到期自动重置（递增重置）；cycle=0 则单次；
- **到期动作四选一**：ActivateTask / SetEvent / IncrementCounter / 回调函数。

### ScheduleTable：带相位的时序脚本

一个 ScheduleTable 在**一个 duration（总长）**内定义一串 **expiry point**，每个点带独立偏移和自己的动作集（可同时激活多个任务/置多个事件，且同一到期点内先执行 `ActivateTask` 再执行 `SetEvent`）；点与点之间不定义任何动作，仅等待底层 Counter 推进到下一个偏移点：

![ScheduleTable：duration=100 tick，5 个 expiry point 相位错峰](../../../_assets/svg/系统服务栈-Os-03-Alarm与ScheduleTable-02.svg)

文字版相位表（duration=100 tick，tick=1ms）：

| expiry point | 偏移 | 动作 |
|---|---|---|
| EP_Fast | 5 | ActivateTask(Task_5ms) |
| EP_Com  | 25 | ActivateTask(Task_20ms_A) |
| EP_App  | 45 | ActivateTask(Task_20ms_B) |
| EP_Diag | 65 | SetEvent(Task_Rx, EV_DIAG) |
| EP_Slow | 95 | ActivateTask(Task_100ms) |

核心价值：**相位可控**——20ms_A 在 25、20ms_B 在 45，错峰跑，CPU 峰值被摊平；Alarm 各自独立计数，想精确错峰只能人肉凑偏移，还受各自累计误差影响。

> [!IMPORTANT]
> **ScheduleTable 动作与边界规范（`SWS_OS` 必考口径）**：
> - **无“默认动作”（`[SWS_Os_00407]`）**：每个 expiry point 必须显式配置至少一个 `ActivateTask` 或 `SetEvent`（或执行预算补给），点与点之间没有任何默认动作；且 ScheduleTable 不支持 `ALARMCALLBACK` 或 `INCREMENTCOUNTER`。
> - **偏移唯一与首点约束（`[SWS_Os_00442]` / `[SWS_Os_00443]`）**：同表内各点偏移必须唯一；首点偏移（Initial Offset）必须为 `0` 或落在 `[OsCounterMinCycle, OsCounterMaxAllowedValue]`。
> - **单次表 vs 周期表末点偏移（`[SWS_Os_00427]` vs `[SWS_Os_00444]`）**：设 `Final Delay = duration - last_offset`。**单次表**（`OsScheduleTableRepeating = FALSE`，`[SWS_Os_00427]`）允许 `Final Delay` 在 `0..OsCounterMaxAllowedValue`（末点可压在 `offset == duration` 上）；**周期/重复表**（`OsScheduleTableRepeating = TRUE`，`[SWS_Os_00444]`）强制 `Final Delay` 在 `OsCounterMinCycle..OsCounterMaxAllowedValue`（因此末点必须满足 `last_offset <= duration - OsCounterMinCycle < duration`，例如上表 `duration=100`、`EP_Slow=95` 留出了 `Final Delay = 5` 的回卷裕量）。

### 显式 vs 隐式同步

| 同步方式 | 谁提供相位 | 机制 | 适用 |
|---|---|---|---|
| 隐式（`IMPLICIT`） | 跟随所挂 Counter 自身 | 表与 Counter 严格同周期回卷（`[SWS_Os_00440]` 要求 **`OsScheduleTableDuration == OsCounterMaxAllowedValue + 1`**） | ECU 内部时序 |
| 显式（`EXPLICIT`） | 外部持续校准 | `SyncScheduleTable` 不断喂"绝对相位"，表在精度窗口内自动拉扯补偿 | 与外部主时钟对齐：FlexRay 全局时间、与网关 ECU 同拍 |

显式同步没喂或漂移超限时，表从 `SCHEDULETABLE_RUNNING_AND_SYNCHRONOUS` 降回 `SCHEDULETABLE_RUNNING`（失步运行），expiry point 与外部相位对齐失去保证。（注：若无需与 Counter 回卷点或外部时钟对齐而仅用任意 `duration` 周期跑表，应将同步策略配为 `NONE` 并开启 `OsScheduleTableRepeating`）。

### Alarm vs ScheduleTable 选型

| 维度 | Alarm | ScheduleTable |
|---|---|---|
| 触发点 | 单点（循环则等间隔） | 多点、任意偏移、单 duration 内编排 |
| 相位控制 | 无（各自独立累计） | 强（点间相位固定、错峰） |
| 与外部同步 | 无 | 显式同步（FlexRay 等） |
| 配置复杂度 | 低，三五行 | 高，要设计 duration 与点集 |
| 典型场景 | 单个周期任务、超时看护 | RTE 周期采样表、多任务错峰编排、FlexRay 通信调度 |

选型直觉：**一个点的事找 Alarm，一串带相位的事找 ScheduleTable**。EB tresos 工程里 SchM 常见 ScheduleTable；Vector MICROSAR 工程中 RTE/SchM 的周期调度既可用 ScheduleTable，也常由 `Rte_Start`/`SchM_StartTimingCoreN` 通过 `SetRelAlarm` 挂载 `Os_AlarmActionSetEvent` 驱动（依据：项目手册第15章，[来源](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-15-章-OS-调度)）。

> [!WARNING]
> **`SetRelAlarm(id, 0, cycle)` 传 `0` 必报错（`[SWS_Os_00304]`）**：在 AUTOSAR OS 中，调用 `SetRelAlarm()` 时若相对偏移参数 `increment == 0`，无论 Standard 还是 Extended 状态都会直接返回 **`E_OS_VALUE`**（而非立刻触发）；需要立即运行一次应直接调 `ActivateTask` / `SetEvent`，或配 `increment >= 1`（且满足 `<= OsCounterMaxAllowedValue`）。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| OsCounterMaxAllowedValue | 计数回卷上限 | tick=1ms、回卷 0xFFFF | Alarm 绝对值超上限，设置失败 |
| OsCounterTicksPerBase | 每单位 tick 数 | 1 | 影响 Alarm 参数单位换算 |
| OsAlarmAutostart | 上电自动启动（alarmtime/cycle） | alarmtime=相位偏移，cycle=周期 | 相对/绝对语义弄混，首个周期错位 |
| `OsAlarmAction` | 到期动作 | `ACTIVATETASK` 居多 | `ALARMCALLBACK` 仅 SC1 可用且跑在中断上下文，不能调阻塞 API |
| `OsScheduleTableDuration` | 表总长（tick） | 如 100 tick（`NONE` 同步可自由配周期） | **`IMPLICIT` 同步必须等于 `OsCounterMaxAllowedValue + 1`** |
| `OsScheduleTableExpiryPoint` | 各点偏移+动作 | 5/25/45/65/95 错峰 | 所有点都堆在偏移 0，相位编排白做 |
| `OsScheduleTableSyncStrategy` | `NONE`/`IMPLICIT`/`EXPLICIT` | 内部固定周期常用 `NONE`，同回卷用 `IMPLICIT` | 配 `EXPLICIT` 却没人调 `SyncScheduleTable`，始终处于异步 `RUNNING` |
| `OsScheduleTableRepeating` | 到期后是否重启 | 周期表设为 `TRUE` | 配成单次（`FALSE`）后跑完一轮即停止 |

## 易错点与陷阱

1. **Alarm 单位换算错**：配置里的"tick"≠毫秒，忘了乘 OsCounterTicksPerBase 或换算 GPT 频率，实际周期差若干倍；改配置后必用 GPIO 翻转+示波器（或 OS trace）核一次。
2. **Autostart 的 alarmtime 用了绝对语义**：StartOS 后 Counter 已走了几 tick，绝对值立刻过期或迟到；一般用相对偏移。
3. **IMPLICIT 同步下 Duration 与 Counter 上限不匹配**：按 `[SWS_Os_00440]`，`IMPLICIT` 同步表的 `OsScheduleTableDuration` 必须严格等于 `OsCounterMaxAllowedValue + 1`，不等会导致配置校验报错；若只需自定义短周期（如 100ms）且 Counter 回卷值很大（如 `0xFFFF`），应使用 `NONE` 同步策略 + `OsScheduleTableRepeating = TRUE`（同时满足 `[SWS_Os_00444]` 末点留出 `>= OsCounterMinCycle` 的 Final Delay）。
4. **expiry point 全挤在 0/1 偏移**：等于把错峰编排退化为同拍爆发，CPU 峰值超标、低优任务被挤丢；点集设计要画时序条带图。
5. **显式同步没人喂**：FlexRay 时间主丢失/上层没调 SyncScheduleTable，表精度退化；要配同步丢失的处理策略（重启表/切隐式）。
6. **CancelAlarm 后当单次**：带 cycle 的 Alarm 到期自动续，不 Cancel 就一直响；单次需求 cycle=0。

## 面试高频题

**Q1：Alarm 和 ScheduleTable 都是周期机制，本质区别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

Alarm 是挂在 Counter 上的一只“单点闹钟”（可配置 `cycle` 循环触发，到期动作四选一，无表级动作概念）；ScheduleTable 是以一个 `duration` 为周期的“相位化动作脚本”，可把多个任务/事件按固定 tick 偏移排在一张时间轴上错峰运行（仅支持 `ActivateTask` / `SetEvent`，点间无默认动作），并支持与外部主时钟显式同步。

</details>

**Q2：为什么周期性（`Repeating = TRUE`）ScheduleTable 不能把最后一个到期点放在 `offset == duration`？与单次表有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

依据 AUTOSAR OS 规范，单次表（Single-Shot）遵循 **`[SWS_Os_00427]`**，允许 `Final Delay` 为 `0..OsCounterMaxAllowedValue`，因此末点可以恰好落在 `offset == duration`（`Final Delay = 0`）；而周期重复表（Cyclic/Repeating）遵循 **`[SWS_Os_00444]`**，要求 `Final Delay` 必须落在 **`OsCounterMinCycle..OsCounterMaxAllowedValue`** 之间（否则下一轮偏移 `0` 的首点与上轮末点间隔小于 Counter 最小周期），故末点必须满足 `last_offset <= duration - OsCounterMinCycle < duration`。

</details>

**Q3：怎么把多个 10ms / 20ms / 50ms 任务排得 CPU 负载不冲顶？**

<details>
<summary>点击展开参考答案与解析</summary>

用 ScheduleTable 的 expiry point 做**时间轴错峰**：`duration` 取各周期最小公倍数（如 100ms），同周期或不同周期的任务分摊到不同的 tick 偏移点（如 `5 / 25 / 45 / 65 / 95`），避免所有到期点扎堆在 `offset = 0` 同时激活；短周期、高实时任务摆在靠前偏移位，慢速后台任务摆在低负载点。

</details>

**Q4：`NONE`、`IMPLICIT` 和 `EXPLICIT` 同步策略分别在什么场景下使用？**

<details>
<summary>点击展开参考答案与解析</summary>

`NONE` 用于 ECU 内部独立周期调度（`duration` 按业务公倍数自由设定，配合 `OsScheduleTableRepeating = TRUE`）；`IMPLICIT` 用于与所挂硬件 Counter 回卷点天然锁定同拍的场景（`[SWS_Os_00440]` 强制 `OsScheduleTableDuration == OsCounterMaxAllowedValue + 1`）；`EXPLICIT` 用于与外部全局时钟对拍（如 FlexRay 通信周期），需在运行期持续调用 `SyncScheduleTable()` 喂入同步相位以维持 `SCHEDULETABLE_RUNNING_AND_SYNCHRONOUS`。

</details>

**Q5：RTE 的周期 Runnable 是谁在底层驱动的？**

<details>
<summary>点击展开参考答案与解析</summary>

RTE 本身没有独立的硬件定时器：配置工具在代码生成阶段把同触发周期的 Runnable 打包映射到对应 OS 任务体中（`Task_10ms` 等），再由 OS 层的 `ScheduleTable` 或 `Alarm`（如 `SetRelAlarm` 置事件 / 激活任务）按 Counter tick 周期唤醒该 OS 任务——也就是说，RTE 负责“搬运编排 Runnable”，真正的心跳驱动来自 OS 定时机制。

</details>

## 延伸

- [01-任务与调度](01-任务与调度.md)：被激活任务的状态流转；
- [02-事件与资源](02-事件与资源.md)：expiry point 的另一动作 SetEvent 消费端；
- [04-Hook](04-Hook.md)：PreTask 打点验证各 expiry point 实际相位；
- [SchM与调度目录](../../SchM与调度/README.md)：RTE/BSW 调度表生成侧的全景；
- [05-多核OS](05-多核OS.md)：多核下 Counter/表按核独立配置。
