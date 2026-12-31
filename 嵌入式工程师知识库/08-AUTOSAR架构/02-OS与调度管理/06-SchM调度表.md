# 01-调度表

> 一句话定位：讲透 AUTOSAR OS 的 ScheduleTable——一张在时间轴上摆好 expiry point 的"节目单"：duration 与周期、expiry point 如何联动 Task/Event、隐式/显式同步一句话级，最后回答"毫秒级周期任务到底用 ST 还是 Alarm"。
> 等级：L2 ｜ 前置：[分层架构](../01-架构总览与方法论/01-分层架构.md)

服务层的 Os 里，让任务"每 10ms 跑一次"有两条路：Alarm（到点发一枪）和 ScheduleTable（整张节目单按表走）。国内项目（尤其 EB tresos + Infineon/NXP Os）近年几乎清一色用 ScheduleTable，因为它天生解决"多个周期任务的相位关系"问题——本篇讲清它为什么香、怎么配、哪里坑。

## 原理

### ScheduleTable 的机制：时间轴上的节目单

一个 ScheduleTable = 一条有限长度的时间轴（duration，tick 为单位）+ 轴上若干 **expiry point（到期点）**。表跑起来后从 0 走到 duration，每到 expiry point 就"放一次事先配好的动作"（激活任务/置事件），到头按配置重复（REPEATING）或停（ONESHOT）：

![AUTOSAR OS ScheduleTable 时间轴与多周期相位排布](../_assets/svg/SchM与调度-01-调度表-01.svg)

要点四条：

1. **duration 建议配成周期的整数倍/最小公倍数**：一张表管理多个周期任务，表长=各周期的最小公倍数（10ms+5ms→10ms 即可；10ms+20ms→20ms）；
2. **动作两类**：expiry point 里配 `ActivateTask` 或 `SetEvent`（注意：ScheduleTable 到期点**仅支持**这两种动作，不同于 Alarm 还可以配 `AlarmCallback` 或 `IncrementCounter`）；
3. **start 点**：表启动（`StartScheduleTableAbs/Rel`，常由 EcuM/BswM 或启动任务调）后按绝对/相对对齐计数器；
4. **表由 counter 驱动**：counter 是 Os 的"表针"（绑定硬件定时器，如 STM/GPT），表的 tick 换算由 counter 的 ticks per base 与表的前置分频决定。

### ScheduleTable vs Alarm：选型对照

| 维度 | ScheduleTable（调度表） | Alarm（闹钟） |
|---|---|---|
| 心智模型 | 一张节目单，多个动作有固定相位 | 独立闹钟，各自到点各自响 |
| 多周期管理 | 一张表统一管（10ms/20ms/100ms 共表） | 每个周期配一个 Alarm，互不知相位 |
| 相位/抖动 | 显式控制：expiry point 精确摆位，周期任务相位稳定 | 各 Alarm 独立计数，启动顺序/重装误差会漂 |
| 配置量 | 集中一张表，动作在点上挂 | Alarm 数=任务数，散 |
| 灵活动态性 | 运行中较少动态调整 | 可随时 SetRelAlarm/CancelAlarm，动态增删方便 |
| 典型用途 | BSW 周期 MainFunction 派发、 runnable 的周期调度 | 看门狗喂狗、超时计时、一次性延时 |
| 工程直觉 | 周期性"正事"用 ST | 计时器类"杂事"用 Alarm |

一句话：**ST 管"节奏"，Alarm 管"计时"**。别用一堆 Alarm 拼出 5/10/20ms 周期体系——相位漂移和配置爆炸都会来找你。

> [!TIP]
> **动作选型快速判据**：`SetEvent` 只能发给调用 `WaitEvent` 的 `EXTENDED` 任务（零激活开销、省 CPU）；`BASIC` 任务不支持事件，只能配 `ActivateTask`（并留意 `OsTaskActivation` 队列上限，防止执行超时丢激活）。

### expiry point 与 Task/Event 的联动

expiry point 放动作，动作把 Os 对象唤醒，被唤醒的 Task 里再跑 SchM 派发出来的各模块 MainFunction：

```
expiry point（10ms 点）
  → SetEvent(TaskEt_10ms, Ev_10ms)
      → TaskEt_10ms 被置位等待→转为就绪→（优先级足够时）抢占运行
          → OsTaskExecution 体内依次调用：
             SchM_Com_MainFunctionRx/Tx()、CanSM_MainFunction()、...（按 SchM 生成的顺序）
```

两种动作的选择：任务平时阻塞在 `WaitEvent` 上时用 **SetEvent**（省 CPU，周期任务的教科书姿势）；任务本身就是"到点全跑一遍"且无其他等待点，可用 **ActivateTask**（简单但注意 activation 排队上限）。BswM/EcuM 这类非严格周期的，则常直接由各自 MainFunction 链处理。

### 同步：NONE / IMPLICIT / EXPLICIT（一句话级）

ScheduleTable 可按 `OsScheduleTblSyncStrategy` 配置为 `NONE`、`IMPLICIT` 或 `EXPLICIT`，用于与外部同步源（如 FlexRay 周期或全局时间）对齐：

| 策略 (`OsScheduleTblSyncStrategy`) | 驱动 Counter 来源 | 表长 (`Duration`) 约束 | 运行期控制与精度参数 | 典型适用场景 |
|---|---|---|---|---|
| `NONE` | 本地 Counter | 按周期最小公倍数自定 | 无需 `SyncScheduleTable()` | 单 ECU 常规周期调度（默认首选） |
| `IMPLICIT` | 已同步硬件 Counter | 严格等于 `OsCounterMaxAllowedValue + 1` | 硬件 Counter 天生锁定，无需调用同步 API | FlexRay 等硬件同步总线周期对拍 |
| `EXPLICIT` | 本地 Counter | 按需自定 | 调 `SyncScheduleTable()`；`MaxAdvance` / `MaxRetard` / `ExplicitPrecision` | 跨核/跨 ECU 时间敏感分布式调度 |

- **隐式同步（`IMPLICIT`）**：调度表直接由已同步的硬件 Counter 驱动，且表长严格等于 `OsCounterMaxAllowedValue + 1`（如 FlexRay 通信周期）——表天生锁定同步周期，无需运行期调用 `SyncScheduleTable()`；
- **显式同步（`EXPLICIT`）**：调度表由本地 Counter 驱动，运行期通过调用 `SyncScheduleTable(ScheduleTableID, Value)` 提供同步计数，OS 在 `OsScheduleTblMaxAdvance` / `OsScheduleTblMaxRetard` 限度内拉伸或压缩到期点间隔，直到偏差落入精度阈值 `OsScheduleTblExplicitPrecision`；
- 工程直觉：单 ECU 内部周期调度一般选 `NONE`（不同步=不折腾）；需要同步的场景典型是 FlexRay 通信（表与 FR 通信周期对拍）和跨核/跨 ECU 时间敏感的分布式功能。

> [!WARNING]
> **SWS 口径澄清**：AUTOSAR OS 规范中**不存在**所谓的 `GLOBAL` / `LOCAL` 同步精度策略，仅定义 `NONE` / `IMPLICIT` / `EXPLICIT` 三种 `OsScheduleTblSyncStrategy`。此外，多核芯片（如 TC377）上每个核拥有独立的 OS 实例与本地调度表，跨核同拍需由主核/全局时间（StbM）驱动。

## 详解

### 配置一瞥（tresos/Os 容器直觉）

![EB tresos / AUTOSAR Os 调度表 ECUC 容器层级与引用关系](../_assets/svg/SchM与调度-01-调度表-02.svg)

读配置先看三处：表挂哪个 counter、duration 与各 expiry point 偏移（算出各任务周期与相位）、动作指向哪个 Task/Event（对照 [容器与参数](../01-架构总览与方法论/06-容器与参数.md) 的 def-ref 知识即可裸读）。

### 常见排布模板（拿走即用）

- 单表小系统：`SchTbl_10ms`，点上挂 SetEvent(10ms) 与 ActivateTask(5ms 的点两个)——够跑 Com/CanSM/NvM 全家；
- 多周期分层：5ms 表 + 20ms 表 + 100ms 表各自独立（counter 共用），语义比一张 100ms 大表直白，团队评审友好——两种都合法，项目内统一即可；
- 启动时机：表由 `StartScheduleTableAbs`（对齐绝对 tick）启动，调用点常在 EcuM 启动任务或 BswM 规则里——评审时确认"谁在什么模式启动了表"。

## 配置层/工程关联

- tresos 的 Os 插件里配 counter/task/schedule table；SchM 的 `SchM_<Mod>_MainFunction` 挂载其实由各模块 SchM 配置（见 [Runnable到Task映射](07-Runnable到Task映射.md)）与 Os 任务体共同决定；
- 抖动排查抓手：counter 的 tick 粒度决定理论抖动下限；任务优先级与同 Task 内 MainFunction 顺序决定实际抖动——测量用 OS trace（如 tresos 的 OS trace / Infineon MCDS）而不是 printf；
- 多核（TC377 三核）注意：ScheduleTable 属于核内 Os 实例，跨核各有各的表；跨核同拍要么靠主核广播同步（SpinLock/IOC 传节拍），要么上全局时间（StbM/GPT）；
- 与 EcuM/BswM 的关系：睡眠流程前通常 `StopScheduleTable`，唤醒后重新启动——忘了停表是"睡不下去"的经典原因（表在跑，Os 不允许休眠）。

## 易错点与陷阱

1. **duration 不是任务周期**：duration 是表长（绕回周期），任务周期由 expiry point 的偏移差决定——把 duration 配成 5ms 却想要 10ms 任务，表绕两圈才触发一次该点是不行的（点只配在 10ms 处时一周期只出现一次）。
2. **expiry point 偏移越界**：按 AUTOSAR OS 规范，单次表（Single-Shot）依据 `[SWS_Os_00427]` 允许 `Final Delay >= 0`（末点 `offset <= duration`）；重复/周期表（Repeating）依据 `[SWS_Os_00444]` 要求 `Final Delay >= OsCounterMinCycle`（故末点必须满足 `offset <= duration - OsCounterMinCycle < duration`，不可把点放在 `duration` 上；`[SWS_Os_00443]` 约束的是首点 `Initial Offset` 为 `0` 或 `>= OsCounterMinCycle`）。配置校验会拦，但手改 arxml 时容易漏（校验习惯见 [04-diff-review技巧](../01-架构总览与方法论/08-diff-review技巧.md)）。
3. **SetEvent 给了从不 WaitEvent 的任务**：事件堆着不消费（EXTENDED 任务才可用事件，BASIC 任务只能 ActivateTask），周期一长事件位语义混乱。
4. **一张表塞满所有动作导致某点过载**：一个 expiry point 挂太多动作→该点触发风暴，后面动作被推迟；应把重活按相位摊到不同点上。
5. **忘记 StopScheduleTable 就想休眠**：Os 活动未停，EcuM 的睡眠校验过不去，卡在 PrepareSleep——排查"睡不下去"先看表与报警器是否停干净。
6. **counter 粒度配错**：tick 太粗（如 1ms）想要 200us 周期，表点摆不出来；太细又吃中断——粒度按最小周期的 1/5～1/10 取。

> [!CAUTION]
> **两条 SWS 与休眠硬红线**：
> 1. **重复表末点不可踩在 `duration` 上**：按 `[SWS_Os_00444]`，Repeating ScheduleTable 必须满足 `Final Delay >= OsCounterMinCycle`（即末点 `offset <= duration - OsCounterMinCycle < duration`），只有 Single-Shot 表（`[SWS_Os_00427]`）允许 `Final Delay >= 0`；
> 2. **下电必停表**：进入睡眠序列前必须显式 `StopScheduleTable()`，否则 OS 活动状态未清空会导致 EcuM 卡死在 `PrepareSleep`。

## 面试高频题

1. **ScheduleTable 与 Alarm 的区别？什么时候选哪个？**

<details>
<summary>点击展开参考答案与解析</summary>

ST 是时间轴上摆好 expiry point 的一张节目单，多周期任务共表、相位显式可控；Alarm 是独立闹钟，各自到点各自响、可动态增删。周期性"正事"（BSW MainFunction 派发、runnable 周期调度）用 ST；计时器类"杂事"（喂狗、超时、一次性延时）用 Alarm。

</details>

2. **一个 expiry point 能做什么？SetEvent 与 ActivateTask 两种动作怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

到期点仅支持 `ActivateTask` 与 `SetEvent`（不像 Alarm 还可以配 `AlarmCallback` 或 `IncrementCounter`）。任务平时阻塞在 `WaitEvent` 上等周期唤醒的用 `SetEvent`（省 CPU，周期任务教科书姿势）；任务"到点全跑一遍"且无等待点可用 `ActivateTask`（注意 activation 排队上限与 `BASIC`/`EXTENDED` 任务限制——`BASIC` 任务只能 `ActivateTask`）。

</details>

3. **duration、expiry point offset、counter 三者什么关系？如何用一张表同时调度 5ms 和 20ms 任务？**

<details>
<summary>点击展开参考答案与解析</summary>

counter 是驱动表的"表针"（绑硬件定时器，tick 粒度决定抖动下限）；duration 是表长（绕回周期），offset 是点在表上的 tick 位置（单次表依 `[SWS_Os_00427]` 须 `<= duration`，重复表依 `[SWS_Os_00444]` 须 `<= duration - OsCounterMinCycle < duration`），任务周期由点的偏移差决定。5ms+20ms 共表（重复表）：duration 取最小公倍数 20ms，5ms 任务的点摆 0/5/10/15ms 四处，20ms 任务可错峰摆在 2ms（或 15ms 等低负载点，而非 20ms 边界），相位即摆位。

</details>

4. **ScheduleTable 的隐式/显式同步是什么？什么场景才需要（FlexRay/跨核同拍）？**

<details>
<summary>点击展开参考答案与解析</summary>

隐式同步（`IMPLICIT`）指表直接由同步 Counter 驱动且 `duration = MaxAllowedValue + 1`，天生锁定周期（如 FlexRay 周期）；显式同步（`EXPLICIT`）指运行期调用 `SyncScheduleTable()`，Os 在 `MaxAdvance`/`MaxRetard` 限度内拉伸/压缩到期点步长对齐外部计数，直到偏差满足 `ExplicitPrecision`。单 ECU 内部周期调度一般用 `NONE`（不同步）；需要与 FlexRay 通信周期对拍、跨核/跨 ECU 时间敏感的分布式功能时才开启同步。

</details>

## 延伸

- [Runnable到Task映射](07-Runnable到Task映射.md)：表把 Task 唤醒之后，Task 里的 Runnable 顺序从哪来
- [分层架构](../01-架构总览与方法论/01-分层架构.md)：Os 在服务层的位置与"BSW 谁被谁调度"的全景
- [ARXML手读](../01-架构总览与方法论/07-ARXML手读.md)：Os 的 counter/task/scheduleTable 容器树实战走读
- [容器与参数](../01-架构总览与方法论/06-容器与参数.md)：Os 配置的 def-ref 语法基础
- [系统服务栈](../README.md)：EcuM/BswM 与调度表的启停联动
