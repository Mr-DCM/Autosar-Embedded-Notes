# 02-失效响应

> 一句话定位：监督违规不是"直接复位"一步走——WdgM 用本地/全局两级状态机收口失效（OK→FAILED→EXPIRED），失效反应按配置分级（本地恢复回调/全局上报/复位），参数算错和 checkpoint 漏埋是两类最高发的坑。
> 等级：L2 ｜ 前置：[01-监督实体与checkpoint](06-WdgM-监督实体与checkpoint.md)

## 原理

### 本地状态机：单个 SE 的病程发展

![SE 本地监督状态机（AUTOSAR SWS_WdgM）](../_assets/svg/系统服务栈-WdgM-02-失效响应-01.svg)

**两级收口**：每个 SE 有 Local Status（`WDGM_LOCAL_STATUS_OK` / `FAILED` / `EXPIRED` / `DEACTIVATED`）；WdgM 汇总出 Global Status（`OK` / `FAILED` / `EXPIRED` / `STOPPED` / `DEACTIVATED`）——任一 SE 进入 `EXPIRED` 即推升 Global 为 `EXPIRED`（不可逆锁存至复位），经 `WdgMExpiredSupervisionCycleTol` 个监督周期后进入 `STOPPED`，停止喂狗或触发立即复位。设计意图：**Alive 黄牌容忍抖动、EXPIRED 红牌确认失效**（注：Deadline 与 Logical 违规通常直接进入 `EXPIRED`），避免一次调度毛刺就让 ECU 复位。

> [!IMPORTANT]
> **分清两个容忍周期计数器（配置评审必核对）**：
> - **`WdgMFailedAliveSupervisionRefCycleTol`**（Local 层）：决定单个 SE 在 **Alive** 监督连续出错多少个参考周期后才从黄牌 `FAILED` 变成不可逆的红牌 `EXPIRED`；若后续参考周期打卡恢复正常，SE 可退回 `OK`（注意：**Deadline 与 Logical 违规没有黄牌缓冲，直接跳进 `EXPIRED`**）。
> - **`WdgMExpiredSupervisionCycleTol`**（Global 层）：全局已进入不可逆的 `EXPIRED` 后，还要多等几个 `WdgM_MainFunction` 周期才切到 `STOPPED` 停喂狗——这段宽限窗专门留给 `Dem` 记录故障快照、`BswM` 协调安全态或紧急写入 `NvM`。

### 失效反应的三个层级

| 层级 | 机制 | 配置形态 | 适用 |
|---|---|---|---|
| 状态通知/本地回调 | Local/Global 状态变迁经 RTE ModeSwitch 端口（`globalMode` / `individualMode`）或厂商状态回调通知应用/BswM | RTE `ModeSwitch` / `WdgMStatusReporting` | 可自愈降级记录或触发局部恢复 |
| 系统级上报与分区复位 | 全局 `EXPIRED` 上报 `Dem`（`WDGM_E_SUPERVISION`）并经 `BswM_WdgM_RequestPartitionReset` / RTE 通知系统协调 | `WdgMDemEventParameterRefs` + BswM 规则 | 需要系统级协调：记 DTC、进安全态或分区重启 |
| 复位兜底 | 全局进入 `STOPPED` 后停止 `WdgIf_SetTriggerCondition` 喂狗让硬件 WDT 到期复位（或使能 `WdgMImmediateReset` 直调 `Mcu_PerformReset`） | `WdgMExpiredSupervisionCycleTol` / `WdgMImmediateReset` | 安全完整性要求：直接复位重启 |

典型组合：RTE/回调通知记日志 + 报 Dem 事件 `WDGM_E_SUPERVISION` → BswM/分区协调安全态 → 全局 `STOPPED` 停喂（或立即复位）让硬件狗兜底。

## 详解

### Alive 监督参数计算实例

设：任务周期 10ms，WdgM 监督周期（`WdgM_MainFunction` 周期 × `WdgMSupervisionReferenceCycle`）= 1s，打卡点在循环末。

1. **期望到达次数（`WdgMExpectedAliveIndications`）**：1s / 10ms = **100 次**；
2. **容差（`WdgMMinMargin` / `WdgMMaxMargin`）**：考虑调度抖动与高优抢占，取 ±20%（即 `MinMargin = 20`、`MaxMargin = 20`）；
3. **合法窗口 `[Expected - MinMargin, Expected + MaxMargin]`**：**min = 100 − 20 = 80**，**max = 100 + 20 = 120**；
4. 收紧策略：量产数据回灌后先收 margin（±20%→±10%），**不要一上来就紧**；
5. 反向校验：任务若被错误地双倍激活（配置错成 5ms），max=120 会命中"狂转"违规——max 同时是"过速探测器"。

**边界容差的坑**：监督周期与任务周期不整除（如 1s 监督窗 vs 13ms 任务）时期望值非整数，取整方向要保守（min 向下取整、max 向上取整），并用实测分布复核。

> [!CAUTION]
> **开启 `WdgMImmediateReset = TRUE` 与下电模式切换的两条红线**：
> 1. 使能 `WdgMImmediateReset` 后，全局一旦进入 `STOPPED` 就会直接调 `Mcu_PerformReset()` 立刻硬复位——如果不把 `WdgMExpiredSupervisionCycleTol` 留出足够周期或先完成 `Dem`/`NvM` 落盘，现场失效数据会在复位瞬间全丢，导致售后只见复位却找不到DTC；
> 2. 进入下电/睡眠准备阶段前，必须由 EcuM/BswM 同步调用 `WdgM_SetMode` 切至 `SLOW`/`OFF`（停用高频任务 SE），否则慢下来的下电写 NvM 流程会被当成卡死而误复位。

### 监督失败的排障路径

按"从打卡到判定"链路逆推：

1. **checkpoint 漏埋**：违规 SE 的打卡计数一直为 0 → 查代码里 WdgM_CheckpointReached 调用与配置 CP ID 是否对得上（最高发）；
2. **周期漂移**：计数在期望值附近但偶发越界 → 用 OS trace/GPIO 打点量任务实际周期，常见根因：调度表改了没同步 WdgM 参数、高优任务新增抢走 CPU；
3. **引擎心跳错**：WdgM_MainFunction 任务没起/周期不符 → 全部 SE 集体违规，看引擎任务是否被激活；
4. **模式切换不同步**：只在特定阶段（下电/诊断会话）违规 → WdgM_SetMode 与 EcuM/BswM 的切换点没对齐，慢阶段仍在用 NORMAL 参数；
5. **回调自检**：在失效回调里只置标志+轻量记录，用调试器/DLT 拉出违规 SE 与计数，再定位上述 1～4。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `WdgMFailedAliveSupervisionRefCycleTol` | SE 从 `FAILED` 转 `EXPIRED` 的连续 Alive 违规容忍周期数 | 2～3 轮 | 配为 0：黄牌机制取消，单次 Alive 抖动直进 `EXPIRED` |
| `WdgMExpiredSupervisionCycleTol` / `WdgMImmediateReset` | 全局从 `EXPIRED` 到 `STOPPED`（停喂/立即复位）的周期门槛 | 0～3 轮 | 门槛过大延迟进安全态，或配了立即复位未留 Dem 落盘时间 |
| `WdgMDemEventParameterRefs` / BswM 联动 | 上报 `WDGM_E_SUPERVISION` 给 Dem 及通知 BswM | 启用 | 只复位不报 Dem：售后与台架无故障记录 |
| `WdgMAliveSupervision` 参数 | `[min, max]` 与期望次数、监督参考周期 | 按实例计算 ±20% | 监督周期改了参数没跟 |
| RTE `ModeSwitch` 端口 / 厂商状态回调 | 状态变迁通知（记 Dem/DLT+置标志） | 轻量标志位 | 回调里做重活：在判定上下文里拖时 |
| WdgMMode（含喂狗策略） | 各模式喂狗开/停 | NORMAL 喂 / OFF 停 | 停喂模式配置后无人负责最终复位 |
| WdgM_SetMode 调用点 | EcuM 生命周期切换 | 启动 SLOW→RUN NORMAL→下电 SLOW | 下电忘切：NvM 慢流程被误咬（见 [EcuM/02](02-EcuM-上下电时序.md)） |
| WdgMMainFunction 周期 | 引擎心跳 | 10～20ms | 与监督参数假定的周期不一致 |

## 易错点与陷阱

1. **拿 FAILED 当复位依据**：单次违规即复位/下电，正常抖动被放大成系统故障；复位动作只应挂在全局 EXPIRED（经连续违规门槛确认）。
2. **Alive 容差周期门槛配 0**：`WdgMFailedAliveSupervisionRefCycleTol = 0` 会让黄牌缓冲失效，单次调度毛刺直接进入不可逆 `EXPIRED`；默认建议 2～3 轮起步。
3. **失效回调里做重活**：在 WdgM 判定上下文里刷 NvM/长循环，拖垮引擎心跳；回调只置标志，善后交给任务。
4. **全局 EXPIRED 后忘了"现在谁负责复位"**：停喂配置下硬件狗会复位，但若该模式喂狗仍开——失效了还继续喂，监督形同虚设；失效路径要和喂狗策略一起评审。
5. **参数与实际周期脱钩**：调度表/任务周期调整后 Alive 参数没重算，投产后集中爆"越界"；把"改周期必查 WdgM 参数"写进变更检查单。
6. **复位风暴当崩溃查**：EXPIRED→复位→启动期又违规（初始化时序型故障）→再复位，现象是周期性重启；先在回调里留证据（复位原因寄存器+DLT）再谈修复。

## 面试高频题

**Q1：WdgM 本地状态机有哪几个状态？`FAILED` 和 `EXPIRED` 的本质区别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

本地状态包含 `DEACTIVATED`、`OK`、`FAILED`、`EXPIRED` 四个。`FAILED` 是 **Alive 监督专属的可逆黄牌缓冲态**（在 `WdgMFailedAliveSupervisionRefCycleTol` 容忍周期内若后续打卡恢复正常，可回到 `OK`）；而 `EXPIRED` 是**不可逆锁存红牌**（Deadline/Logical 违规直接进入，或 Alive 连续失败耗尽容忍周期进入），一旦进入只能维持到复位，无法通过 `WdgM_SetMode` 切模式退回 `OK`/`DEACTIVATED`，并将推动全局状态进入 `EXPIRED` 触发系统级故障反应。

</details>

**Q2：监督失效后，AUTOSAR 系统可以通过哪几个层级进行响应？**

<details>
<summary>点击展开参考答案与解析</summary>

分为三级收口：① **状态通知与局部降级**：通过 RTE `ModeSwitch` 端口（`globalMode` / `individualMode`）或厂商状态回调通知应用层与 BswM，执行功能降级或局部恢复；② **系统级上报与分区重置**：向 Dem 上报 `WDGM_E_SUPERVISION` 故障事件记录 DTC，并可由 BswM（`BswM_WdgM_RequestPartitionReset`）协调进入安全态或重启受影响的 OS-Application 分区；③ **复位兜底**：经过 `WdgMExpiredSupervisionCycleTol` 后全局转为 `STOPPED`，停止向 `WdgIf` 喂狗让硬件看门狗到期复位（或使能 `WdgMImmediateReset` 直接调用 `Mcu_PerformReset`）。

</details>

**Q3：10ms 周期任务、1s 监督参考周期，Alive 监督的几个核心配置参数怎么计算？**

<details>
<summary>点击展开参考答案与解析</summary>

若 `WdgM_MainFunction` 周期为 10ms，则 `WdgMSupervisionReferenceCycle = 100`（构成 1s 窗口）；期望次数 `WdgMExpectedAliveIndications = 1s / 10ms = 100`；按 ±20% 调度抖动裕量取 `WdgMMinMargin = 20`、`WdgMMaxMargin = 20`，得到合法允许区间 `[80, 120]`。若窗口与任务周期不整除，应采取保守取整（下界向下、上界向上），待量产统计实测分布稳定后再适度收紧 Margin。

</details>

**Q4：实车或台架偶发 WdgM 复位，现场如何一步步逆向定位根因？**

<details>
<summary>点击展开参考答案与解析</summary>

先保全证据（查看非易失内存中的 `Dem` `WDGM_E_SUPERVISION`、硬件复位原因寄存器与本地记录的违规 `SEID` 计数），然后沿着“打卡→调度→引擎→模式”四步逆推：① 若违规 SE 计数为 0，排查 `WdgM_CheckpointReached` 漏埋、任务未激活或 CP ID 配置失配；② 若计数在阈值边缘偶发越界，用 OS Trace/GPIO 打点量实际任务周期与抢占耗时；③ 若全系统所有 SE 集体同步违规，排查 `WdgM_MainFunction` 引擎任务自身是否卡死或周期错误；④ 若固定出现在唤醒或下电瞬间，核对 EcuM/BswM 与 `WdgM_SetMode` 的模式切换时序是否错位。

</details>

## 延伸

- [01-监督实体与checkpoint](06-WdgM-监督实体与checkpoint.md)：违规的判定来源；
- [04-WdgM联动](../../05-MCAL与外设驱动/08-Wdg/04-WdgM联动.md)：失效反应落到喂狗与复位端；
- [02-TC377-WDT](../../05-MCAL与外设驱动/08-Wdg/02-TC377-WDT.md)：TC377 侧复位出口（SMU）行为；
- [03-S32K-WDOG](../../05-MCAL与外设驱动/08-Wdg/03-S32K-WDOG.md)：S32K 侧 WDOG 复位行为；
- [EcuM 上下电时序](02-EcuM-上下电时序.md)：WdgM_SetMode 的生命周期切换点。
