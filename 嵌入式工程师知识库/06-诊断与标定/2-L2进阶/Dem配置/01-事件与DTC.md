# 01-事件与DTC

> 一句话定位：Dem 的记账模型——监控（Monitor）报"事件"，Dem 按 8 位状态位流转记账，confirmed 了的才叫 DTC； DemEventParameter 就是这本账的科目设置表。
> 等级：L2 ｜ 前置：[从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多初学者以为代码里写一句“电压超限”就是报了一个 DTC——其实中间隔着三道闸门！
> 把 Dem 想象成一家严密的**交通违章记账中心**：**Monitor（监控）**是路口摄像头（应用判断逻辑），**Event（事件）**是摄像头喊的一嗓子“疑似超速”（`PREFAILED`），**Debounce（去抖计数器，外部映射为 FDC `-128～127`）**决定“连续拍到多少次才算真违章”，而只有按确认策略正式落进 EventMemory 账本里的那一条，才配叫作可以被 `19 02` 读出的 **DTC（Diagnostic Trouble Code）**。

---

## 一、先建架构直觉：监控、事件、DTC 与事件存储器是怎么串起来的？

如果应用层每次读到一个瞬时电源毛刺就直接往 Flash 里写故障码，不仅 NvM 会被频繁擦写寿命耗尽，售后维修技师也会面对满屏幕的“假故障”。AUTOSAR Dem（Diagnostic Event Manager）因此把“发现异常”到“持久记账”切成了严格分工的四级流水线：

![监控、事件、DTC 与事件存储器的隶属关系](../../_assets/svg/Dem配置-01-事件与DTC-01.svg)

1. **Monitor（监控 / 哨兵）**：驻留在 SWC 或 BSW 里的诊断判断逻辑（例如“电池电压 `> 16.5 V`”或“某 CAN 帧超时”）。它自己**不维护历史账本**，只周期性通过 `Dem_SetEventStatus()` 向 Dem 吹哨。
2. **DemEventParameter（事件科目表）**：每个故障对应唯一的 `DemEventId`。一个 DTC 至少绑定一个事件（`DemDTCRef`），也可以多个底层事件（如左前轮速开路、短地）映射到同一个 3 字节 DTC 编号。
3. **Debounce 与状态字（滤抖与记账核心）**：在条件允许（`EnableCondition` 满足）时，Dem 先用内部计数器或计时器把瞬时毛刺滤掉（内部进度对诊断仪暴露为 **`-128～127` 的 FDC**），确认真失败后才更新 8 位 **`StatusOfDTC`** 字节。
4. **EventMemory（事件存储器 + NvM 落盘）**：只有跨过确认门槛（例如 `confirmedDTC` 置 `1`）的事件，才会在 `PrimaryMemory` 里真正分配一条带冻结帧和发生次数的永久记录，由 NvM 在适当时机刷入 DFlash。

---

## 二、撕开记账黑盒：8 位状态字（`StatusOfDTC`）与 Debounce / FDC 机制

### 1. 8 位状态字节逐位解剖（ISO 14229 / AUTOSAR 通用契约）

诊断仪发 `19 02 <StatusMask>` 读出的每个 DTC 后面都跟着 **1 字节状态字（`StatusOfDTC`）**，8 个 bit 各司其职，记录着“现在坏没坏、这趟车坏过没、立没立案、亮不亮灯”：

| Bit | 掩码 | 标准名称 | 置 `1` 含义 | 清零时机（典型） | 谁最关心这位 |
| :---: | :---: | --- | --- | --- | --- |
| **bit0** | `0x01` | `testFailed` | 当前实时测试失败（故障正在发生） | 本次测试通过（Debounce 判 `PASSED`）或 `0x14` 清码 | 售后技师判断“现在还坏着吗” |
| **bit1** | `0x02` | `testFailedThisOperationCycle` | **本操作循环**内至少失败过 1 次 | 新操作循环开始或结束时重置，或 `0x14` 清码 | 区分“本趟犯案”还是“历史旧账” |
| **bit2** | `0x04` | `pendingDTC` | 本循环首次 `testFailed` 即置 `1`，且**跨循环保持**至下一个**完整且无失败**的操作循环结束才清零 | 完整跑完一个无故障循环并完成测试，或 `0x14` 清码 | 2-trip 观察期、OBD 早期排障 |
| **bit3** | `0x08` | `confirmedDTC` | 已正式确认立案（满足确认循环阈值并落账） | **仅** `0x14` 清码或 **Aging 老化**满循环后清零 | `19 02` 默认掩码（`0x09`/`0x08`）核心过滤位 |
| **bit4** | `0x10` | `testNotCompletedSinceLastClear` | 自上次 `0x14` 清码以来，该项测试还没跑出明确结果 | 任意循环完成一次有效测试（`PASSED` 或 `FAILED`） | 判断修好清码后到底有没有真测过 |
| **bit5** | `0x20` | `testFailedSinceLastClear` | 自上次 `0x14` 清码以来曾经失败过 | **仅** `0x14` 清码（或部分配置下 Aging） | 清码后是否复发（OBD 常用） |
| **bit6** | `0x40` | `testNotCompletedThisOperationCycle` | 本操作循环内测试尚未完成（如使能条件未满足） | 本循环内至少完成一次完整 `PASSED`/`FAILED` 判定 | 验证测试用例条件到底进没进监控 |
| **bit7** | `0x80` | `warningIndicatorRequested` | 请求点亮仪表盘故障警告灯（MIL/WIR） | 满足 Healing 恢复阈值或 `0x14` 清码 | 仪表盘 / 告警管理 SWC 订阅 |

![Diagnostic Console 读取 19 06 返回状态字 0x26 验证 confirmedDTC 清零](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-42.png)

> 图：CANoe Diagnostic Console 解析 `59 06` 返回 `StatusOfDTC=0x26`（`PendingDTC=true`、`ConfirmedDTC=false`），实证事件被置换后的 8 位状态字变化（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

试着亲手解码上面实车截图里的 `0x26`（二进制 `0010 0110`）：
- `bit5 = 1`（`0x20`，清码后曾失败过） + `bit2 = 1`（`0x04`，`pendingDTC` 观察期保持） + `bit1 = 1`（`0x02`，本循环失败过）；
- 而 `bit0 = 0`（当前已恢复）、`bit3 = 0`（`confirmedDTC` 已被置换清零）。这就是为什么读懂 8 个 bit，抓包一眼就能还原现场经过！

### 2. 跨操作循环状态流转与 1-trip / 2-trip 确认

![事件状态机（Debounce 通过后跨操作循环视角）](../../_assets/svg/Dem配置-01-事件与DTC-02.svg)

用一句话串起三个核心状态：**`testFailed` 是“正在坏”，`pendingDTC` 是“坏过待观察”，`confirmedDTC` 是“正式立案”**。
- **1-trip（单循环确认，`DemEventFailureCycleCounterThreshold = 1`）**：严重硬故障（如执行器开路、传感器供电短路），本循环一确认失败就直接置位 `bit3 confirmedDTC` 并存冻结帧。
- **2-trip（两循环确认，`Threshold = 2`）**：通讯丢帧、偶发超限等非致命故障，第 1 个循环失败只置 `bit2 pendingDTC` 观察；只有连续（或累计）第 2 个操作循环再次失败，才由 `pending` 晋升为 `confirmedDTC`。

### 3. 四态上报与 Debounce 内部计数 → FDC（`-128～127`）映射

监控向 Dem 汇报的接口是 `Dem_SetEventStatus(EventId, EventStatus)`，标准四态（`Dem_EventStatusType`）各有严格语义：

| 上报枚举值 (`EventStatus`) | 对内部 Debounce 计数器的行为 | 对应 FDC（`-128～127`）变化 | 工程适用场景 |
| --- | --- | --- | --- |
| `DEM_EVENT_STATUS_PREFAILED` | 计数式：`+ IncrementStepSize`（或时间式启动失败计时器） | 向 **`+127`** 方向步进 / 线性逼近 | **常规周期监控首选**（留出滤抖裕度） |
| `DEM_EVENT_STATUS_PREPASSED` | 计数式：`- DecrementStepSize`（或时间式启动通过计时器） | 向 **`-128`** 方向步进 / 线性逼近 | **常规周期监控恢复期首选** |
| `DEM_EVENT_STATUS_FAILED` | **直接旁路步进**，强行把计数器跳置为 `FailedThreshold` | 立即跳变到 **`+127`**，当场判失败 | 硬件锁存故障 / 已在外层去抖的布尔异常 |
| `DEM_EVENT_STATUS_PASSED` | **直接旁路步进**，强行把计数器跳置为 `PassedThreshold` | 立即跳变到 **`-128`**，当场判通过 | 上电完成一次自检且确定无误的瞬间 |

> [!WARNING]
> **为什么把 `PREFAILED` / `PREPASSED` 当摆设是高频反模式？**
> 如果监控每次周期检测只简单粗暴地调用 `DEM_EVENT_STATUS_FAILED` / `PASSED`，就等于**亲手旁路了 Dem 的整个 Debounce 滤波器**——任何单周期电压毛刺都会当场触发 `FDC = +127` 置位 `testFailed`。正确做法是周期性地报 `PREFAILED` / `PREPASSED`，让 Dem 按配置好的步长与阈值去抖，最后通过 `Dem_GetFaultDetectionCounter(EventId, &fdc)` 即可向 UDS `19 14`（读 FDC）暴露标准的 **`sint8`（`-128～127`）** 故障置信度进度条！

#### 计数式 vs 时间式 Debounce 选型对比

| 对比维度 | 计数式（CounterBased） | 时间式（TimeBased） |
| --- | --- | --- |
| **核心参数** | `IncrementStepSize`、`DecrementStepSize`、`FailedThreshold`（常 `+127`）、`PassedThreshold`（常 `-128`）、`JumpUp`/`JumpDown` | `FailedThreshold`（持续失败时间，如 `500 ms`）、`PassedThreshold`（持续通过时间） |
| **FDC 换算规则** | 计数器按 `[-PassedThreshold .. +FailedThreshold]` 线性映射到 **`[-128 .. +127]`** | 内部定时器按当前累计时间占失败/通过总时间比例映射到 **`[0 .. +127]` / `[0 .. -128]`** |
| **关键实用开关** | 建议关注 `JumpUp`/`JumpDown`：例如计数器在 `-100`，突然报 `PREFAILED`，开 `JumpUp=TRUE` 且 `JumpUpValue=0` 可直接从 `0` 起算失败，防止被旧好感拖慢报警！ | 依赖 **`Dem_MainFunction()`** 固定周期推进，实际分辨率等于主函数周期 |
| **适用场景** | 事件触发型监控、调用周期可能漂移的 SWC | 周期极其稳定的监控，需求直接写死“持续满 X ms 报警” |

---

## 三、核心配置落表：使能条件（EnableCondition）与存储策略配置

在真实整车里，刚拧钥匙上电瞬间电压跌落、或者某路电源被 `0x85 ControlDTCSetting(OFF)` 冻结期间，监控照样跑但**不能记故障**——这就靠 **EnableCondition** 与 `PrimaryMemory` 存储配置控制：

![DemMaster_0 Service Ports 将 EnableCond 端口连接至 DtcHdlr](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-20.png)

> 图：Service Components 中将 `DemMaster_0` 的 `EnableCond_*` 服务端口连接至 `DtcHdlr`，打通 SWC 与 Dem 的使能条件链路（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

![DtcHdlr_10ms Runnable 添加 SetEnableCondition 同步调用点](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-19.png)

> 图：SWC 周期 Runnable（`DtcHdlr_10ms`）配置 `SetEnableCondition` 同步 C/S 调用点，按电压/BusOff/0x85/PNC 状态实时更新使能条件（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

![DemEnableConditionGroups 组合多个使能条件实例](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-15.png)

> 图：DaVinci `DemGeneral > DemEnableConditionGroups` 将电压、BusOff、0x85 与 PNC 等单条使能条件按组引用并供 `DemEventClass` 复用（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

![PrimaryMemory 配置 DEM_STORAGE_ON_CONFIRMED 与 20 条容量](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-43.png)

> 图：`DemEventMemorySet > PrimaryMemory` 配置 `Event Memory Entry Storage Trigger = DEM_STORAGE_ON_CONFIRMED` 与 `Max Number Event Entry Primary = 20`（来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

![DemEventClass 配置 Event FailureCycleCounter Threshold 为 0](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch08-44.png)

> 图：`DemEventClass` 将 `Event FailureCycleCounter Threshold` 设为 `0`，与 `DEM_STORAGE_ON_CONFIRMED` 配合实现“快确认即存储”（注：AUTOSAR 标准 `[ECUC_Dem_00772]` 定义该参数范围为 `1..255`，设为 `0` 属 Vector MICROSAR DaVinci 扩展语义；来源：[《AutoSAR CP开发学习资料》第8章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-8-章-诊断)）

### `DemEventParameter` 与存储核心配置项速查表

| 配置容器 / 参数 | 工程含义 | 典型值 | 高频错配陷阱 |
| --- | --- | --- | --- |
| `DemEventParameter > DemEventKind / DemEventId` | 事件归属（BSW/SWC）与全库唯一编号 | `1..N`（与 DTC 清单同源） | 多个开发小组各编各的 ID，集成合并时撞号 |
| `DemEventParameter > DemDTCRef` | 事件到 3 字节对外 DTC 编号的映射 | 按 OEM DTC 矩阵（如 `P0xxx`/`U0xxx`） | DTC 编号抄错位或大小端误解，诊断仪报错名牛头不对马嘴 |
| `DemEventMemoryEntryStorageTrigger` | 何时把事件放进 PrimaryMemory | `DEM_STORAGE_ON_CONFIRMED` / `DEM_STORAGE_ON_PENDING` / `DEM_STORAGE_ON_TEST_FAILED` | 配成 `TEST_FAILED` 导致未确认故障频繁挤占并写坏 NvM |
| `DemEventFailureCycleCounterThreshold` | 确认所需的失败循环次数 | 常规件 `2`（2-trip）；关键件 `1`（注：标准 `[ECUC_Dem_00772]` 为 `1～255`，DaVinci 配 `0` 属扩展） | 全库一刀切 `1`（或 `0`），偶发抖动直接把日志区刷满 |
| `DemDebounceCounterBased` / `TimeBased` | 计数步长+阈值 / 失败与通过持续时间 | 计数 `+1/-1` 至 `+127/-128`；时间 `500 ms` | 步长与调用周期不匹配（如 `10 ms` 调一次却设阈值 `10000` 等于 `100 s` 永不触发） |
| `DemEnableConditionGroupRef` | 使能条件组引用（电压、BusOff、KL15、`0x85`、PNC） | 电压 `9～16 V` 且允许建账 | 忘了在周期 Runnable 里调 `SetEnableCondition(..., TRUE)`，事件永远被静默丢弃 |
| `DemOperationCycleRef` | 事件绑定的操作循环（点火循环 / OBD 驾驶循环） | 点火循环（KL15） | 事件挂错循环，导致老化计数与确认周期完全失调 |
| `DemMaxNumberEventEntryPrimary` | PrimaryMemory 最大可存事件条目数 | 项目级（常见 `20～50`） | 容量小于整车高发 DTC 数且优先级未配，重要高压故障被低优先级故障挤掉 |

---

## 四、四步渐进式实战代码：Monitor SWC 如何正确向 Dem 报事件？

下面以一个“电池过压监控（`> 16.5 V` 持续 `500 ms` 报故障）”为例，对比新手踩坑写法与 AUTOSAR 级标准实践：

```c
#include "Rte_DtcHdlr.h"
#include "Dem.h"

/* ============================================================================
 * 第 1 步（反面教材）：毛刺直跳 FAILED + 不管使能条件
 * 后果：哪怕启动马达瞬间跳动 10ms 也立刻 FDC=+127 置 bit0，甚至在欠压期乱报通讯丢帧！
 * ============================================================================ */
void Bad_OverVoltageMonitor_10ms(uint16 battVolt_mV)
{
    if (battVolt_mV > 16500u) {
        /* 致命错误：直接 FAILED 会旁路 Dem 计数/时间去抖，毫无抗毛刺能力！ */
        (void)Rte_Call_Event_BattOverVolt_SetEventStatus(DEM_EVENT_STATUS_FAILED);
    } else {
        (void)Rte_Call_Event_BattOverVolt_SetEventStatus(DEM_EVENT_STATUS_PASSED);
    }
}

/* ============================================================================
 * 第 2 步（规范使能条件更新）：按供电窗口/0x85/BusOff 周期维护 EnableCondition
 * ============================================================================ */
void DtcHdlr_UpdateEnableConditions_10ms(uint16 battVolt_mV, boolean isBusOff, boolean isDtcSettingOn)
{
    /* 1. 供电正常窗口使能条件（9V～16V）：欠压期间禁止上报通讯丢帧类 DTC */
    boolean voltNormal = (battVolt_mV >= 9000u) && (battVolt_mV <= 16000u);
    (void)Rte_Call_EnableCond_VoltageNormal_SetEnableCondition(voltNormal);

    /* 2. 网络通讯类使能条件：BusOff 未发生且未收到 UDS 0x85 停止 DTC 记录 */
    boolean comDiagAllowed = (voltNormal != FALSE) && (isBusOff == FALSE) && (isDtcSettingOn != FALSE);
    (void)Rte_Call_EnableCond_ComDiag_SetEnableCondition(comDiagAllowed);
}

/* ============================================================================
 * 第 3 步（标准 Monitor 写法）：用 PREFAILED / PREPASSED 驱动 Debounce 渐进滤抖
 * 配置假设：10ms 调用一次，CounterBased IncrementStepSize = 1, FailedThreshold = 50 (500ms)
 * ============================================================================ */
void Safe_OverVoltageMonitor_10ms(uint16 battVolt_mV, boolean kl15Active)
{
    if (kl15Active == FALSE) {
        return; /* 未满足本地采样前提时不上报，让 bit6/bit4 保持真实未测试态 */
    }

    if (battVolt_mV > 16500u) {
        (void)Rte_Call_Event_BattOverVolt_SetEventStatus(DEM_EVENT_STATUS_PREFAILED);
    } else {
        (void)Rte_Call_Event_BattOverVolt_SetEventStatus(DEM_EVENT_STATUS_PREPASSED);
    }
}

/* ============================================================================
 * 第 4 步（诊断/标定侧联动查看 FDC）：读取 -128～127 置信度并警惕回调阻塞
 * ============================================================================ */
void Diag_CheckEventHealth(Dem_EventIdType eventId, sint8 *outFdc, Dem_UdsStatusByteType *outStatus)
{
    /* outFdc 范围固定为 -128 (完全通过) ～ +127 (确认失败)；0 为中性起点 */
    (void)Dem_GetFaultDetectionCounter(eventId, outFdc);
    (void)Dem_GetEventUdsStatus(eventId, outStatus);
}
```

> [!CAUTION]
> **Dem 状态变更回调（`DemCallbackEventStatusChanged`）禁止干重活！**
> 许多项目喜欢在 `DemCallbackEventStatusChanged` 回调函数里直接同步写复杂日志、循环发 CAN 或调耗时校验。注意该回调运行在 **`Dem_SetEventStatus()` 或 `Dem_MainFunction()` 上下文**，一旦回调执行耗时过长或触发重入锁，轻则拖慢其他事件的 Debounce 节拍，重则阻塞整条诊断/OS 任务链路；回调里只应**置轻量级标志位或更新轻量变量**，重处理放到独立周期 Runnable 中。

---

## 五、一图收束：故障发生后如何确认“为什么 19 02 读不到”？

实车注入故障后如果 `19 02` 读不到目标 DTC，不要盲目怀疑 Dcm，按 **Monitor → EnableCondition → Debounce(FDC) → 确认策略(1/2-trip) → EventMemory/NvM** 五步倒推：

1. 用调试器确认 `Dem_SetEventStatus()` 确实被周期调用了，且入参不是一直被条件跳过；
2. 读 `StatusOfDTC`：若 `bit6 = 1`（本循环未测试），十有八九是 **EnableCondition**（电压/BusOff/`0x85`/PNC）卡住了；
3. 读 `Dem_GetFaultDetectionCounter()`：如果 FDC 在 `0～+80` 之间晃悠没摸到 **`+127`**，说明 Debounce 阈值过大或监控条件本身在抖动；
4. 若 `bit0/bit1/bit2` 已是 `1` 但 `bit3 confirmedDTC = 0`，说明配置了 **2-trip 两循环确认**——再完整走一个操作循环复现即可变 `1`；
5. 若运行期间读得到、**断电重启后全丢**，则是 `PrimaryMemory` 未正确绑定 NvM Block 或下电流程未完成 `NvM_WriteAll()` 落盘。

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. 只报 `FAILED`/`PASSED` 不报 `PRE*`** | 电压或传感器偶发 1 帧毛刺就直接置位 `testFailed`（`FDC` 直跳 `+127`），导致大量假故障 | 周期监控一律上报 **`PREFAILED` / `PREPASSED`**；硬件锁存类故障才用 `FAILED` / `PASSED` |
| **2. 忘记调用 `SetEnableCondition`** | `DemEventClass` 绑定了使能条件组，但应用侧从未在初始化或周期里置 `TRUE`，事件永远不记账 | 上电初始化默认值 + 周期 Runnable（如 `10 ms`）按电压/BusOff/`0x85` 实时刷新 |
| **3. 步长与周期未对齐** | `100 ms` 调一次监控，却套用了 `10 ms` 任务算出来的 `FailedThreshold = 100`，变成 `10 s` 才报码 | 按 `期望去抖时间 = 调用周期 × (FailedThreshold / IncrementStepSize)` 严格换算 |
| **4. 掉电后已确认 DTC 消失** | 上电前用 `19 02` 明明读到了 `confirmedDTC=1`，休眠唤醒后账本空了 | 检查 `PrimaryMemory` 对应的 **NvM Block** 映射及下电 `BswM/EcuM` 中的 `NvM_WriteAll` 时序 |
| **5. 警告灯直接绑 `bit3 confirmed`** | 故障修复且 `testFailed=0` 后仪表灯依然常亮，直到跑满 40 个循环才灭灯 | 仪表灯必须订阅 **`bit7 warningIndicatorRequested`**，并正确配 Healing 熄灯策略 |
| **6. 混淆 `0` 与 `1～255` 循环阈值** | 按 AUTOSAR 手册搜 `DemEventFailureCycleCounterThreshold = 0` 在其他供应商工具报错 | 标准 `[ECUC_Dem_00772]` 范围为 **`1～255`**；设为 `0` 配合 `DEM_STORAGE_ON_CONFIRMED` 属 Vector DaVinci 扩展语义 |

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：Monitor、Event（事件）、DTC 与 EventMemory 四者是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **Monitor（监控）**：应用层或 BSW 中的故障检测逻辑，负责周期判断异常并通过 `Dem_SetEventStatus()` 上报；
2. **Event（事件）**：Dem 中的基本记账单元（`DemEventId` / `DemEventParameter`），负责挂接 Debounce 参数、使能条件、操作循环和 8 位状态字；
3. **DTC**：事件映射的对外部诊断编号（3 字节，通过 `DemDTCRef` 关联，支持多事件映射同一 DTC）；
4. **EventMemory（事件存储器）**：存储已达标（通常是 `confirmedDTC=1`）故障快照、扩展数据及持久化落盘（经 NvM）的账本。只有进账本的 DTC 才能在断电后保留并被 `19` 服务完整读取。

</details>

**Q2：DTC 8 位状态字节中的 `testFailed`（bit0）、`pendingDTC`（bit2）和 `confirmedDTC`（bit3）有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **`bit0 testFailed`（正在坏）**：反映当前实时监测状态，当前判定失败为 `1`，一旦本循环或后续恢复去抖通过即变为 `0`；
2. **`bit2 pendingDTC`（坏过待观察）**：本操作循环内首次出现 `testFailed=1` 即置 `1`，并且**跨操作循环保持**，直到出现下一个**完整且未发生任何失败**的操作循环结束才清零；它专门用来支撑两循环确认策略和早期排障；
3. **`bit3 confirmedDTC`（已立案）**：满足确认循环阈值（如连续 2 个操作循环失败）后正式置 `1` 并存入 EventMemory；即便后续故障修好（`bit0=0`），`bit3` 依然保持 `1`，只有通过 **`0x14` 清码** 或 **Aging 老化** 才会清零。

</details>

**Q3：为什么 `Dem_SetEventStatus()` 要同时设计 `PREFAILED`/`PREPASSED` 和 `FAILED`/`PASSED` 四种状态？它们和 FDC（`-128～127`）是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **渐进滤波 vs 旁路直跳**：`PREFAILED` / `PREPASSED` 用于驱动 Dem 内部 CounterBased 或 TimeBased Debounce 逐步向失败/通过方向累计，从而过滤瞬时毛刺；而直接上报 `FAILED` / `PASSED` 会**旁路步进/计时**，直接将内部计数器跳置到失败阈值或通过阈值。
2. **FDC 映射**：`Dem_GetFaultDetectionCounter()` 返回类型为 `sint8`，范围固定为 **`-128～127`**（`0` 为中性起点，`+127` 对应 `FAILED` 阈值，`-128` 对应 `PASSED` 阈值）。每次报 `PREFAILED`/`PREPASSED` 都会推动 FDC 线性逼近两端，而直接报 `FAILED`/`PASSED` 会让 FDC 瞬间跳到 `+127` / `-128`。

</details>

**Q4：计数式（CounterBased）和时间式（TimeBased）Debounce 该怎么选？什么场景需要开启 `JumpUp` / `JumpDown`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **选型原则**：如果监控运行在周期极其稳定的 OS 任务且需求直接按毫秒定义（如“连续超限 `500 ms` 报警”），优先用 **TimeBased**；如果监控由事件驱动或任务周期可能漂移、且更关心“连续出错次数”，则选 **CounterBased**。
2. **`JumpUp` / `JumpDown` 的作用**：假设此前设备长时间正常，CounterBased 计数器已一路减到 `-128`。此时如果故障突然爆发并不断报 `PREFAILED`，没开 `JumpUp` 就必须先从 `-128` 慢慢爬回 `0` 再爬到 `+127`，报警时间翻倍！开启 **`JumpUp = TRUE`**（且 `JumpUpValue = 0`）后，只要状态方向一反转，计数器直接从 `0` 开始向 `+127` 累加，极大缩短故障响应延迟。

</details>

**Q5：实车测试时已经注入了故障条件，但 `19 02` 始终读不到 DTC，最有可能卡在哪些环节？**

<details>
<summary>点击展开参考答案与解析</summary>

按优先级逐层排查：
1. **使能条件（EnableCondition）未满足**：如电压不在 `9～16 V`、处于 BusOff 或 UDS `0x85` 关闭了记录，或者应用根本忘了调 `Dem_SetEnableCondition(..., TRUE)`（此时常见 `bit6=1`）；
2. **Debounce 阈值未到**：`PREFAILED` 次数/时间不够，`FDC` 还未达到 `+127`；
3. **2-trip 两循环确认策略**：当前只是第 1 个循环失败，仅置了 `pendingDTC`（`bit2=1`），`confirmedDTC`（`bit3`）仍为 `0`，而 `19 02` 过滤掩码只查 `0x08` / `0x09`；
4. **操作循环未正常启动**：`Dem_SetOperationCycleState(START)` 未调用。

</details>

---

## 八、延伸

- [02-冻结帧](02-冻结帧.md)：confirmed 立案那一刻 Dem 顺手拍了哪些"现场照片"；
- [03-老化与操作循环](03-老化与操作循环.md)：confirmed 的自然消退路径与操作循环定义；
- [04-Dem与Dcm联动](04-Dem与Dcm联动.md)：19/14 如何把这本账读出来/清掉；
- [从诊断仪的一次连接说起](../../00-入门导读/01-从诊断仪的一次连接说起-诊断全景.md)：Dem 作为"内容提供者"的定位；
- [内存栈](../../../07-AUTOSAR架构/2-L2进阶/内存栈/README.md)：事件存储器的持久化靠 NvM 落盘。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
