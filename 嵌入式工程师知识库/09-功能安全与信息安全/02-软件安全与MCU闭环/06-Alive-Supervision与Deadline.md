# 02-Alive-Supervision与Deadline

> 一句话定位：WdgM 的三监督分别从"次数、时长、顺序"三个角度证明程序"活对了"——Alive 抓停转和风暴、Deadline 抓阻塞和跳步、Logical 抓走错路，判定都基于 SE 本地/全局状态机，喂不喂狗由 WdgM 说了算。
> 等级：L2 ｜ 前置：[01-WdgM与Windowed-WDT](05-WdgM与Windowed-WDT.md)

## 原理

01 篇讲了"为什么要三监督"，本篇把三个监督机制拆开看：**被监控实体（SE, Supervised Entity）在 checkpoint 打卡，WdgM 周期性"对账"**，账对不上就推进本地/全局状态机，最终决定"这轮喂不喂狗"。

Alive Supervision 的核心交互（三监督中最常用，先看懂它）：

![Alive Supervision：活性指示与状态机判定（SWS_WdgM）](../_assets/svg/看门狗与监控-02-Alive-Supervision与Deadline-01.svg)

## 详解

### 1. Alive Supervision（活动监督）：公式与 10 ms 任务算例

**机制直觉**：约定"在一个参考监督窗口内你该打卡 $E$ 次"，多了少了都是病。AUTOSAR `SWS_WdgM` 为每个 Alive 监督实例独立配置以下核心参数：

| 参数（`SWS_WdgM`） | 含义 | 配错症状 |
|---|---|---|
| `WdgMSupervisionReferenceCycle`（$R$） | 该 Alive 实例的对账周期，单位为 **`WdgM_MainFunction` 周期数**（各 SE 独立配置，无需取全系统公倍数） | 与本 SE 周期不成整数倍 → 期望次数出现小数偏差；配得过长会推迟故障发现，受 FTTI 约束 |
| `WdgMExpectedAliveIndications`（$E$） | 在一个参考监督周期内期望收到的打卡次数 | 配高 → 误报"次数不足"；配低 → 误报"任务风暴" |
| `WdgMMinMargin` / `WdgMMaxMargin` | 允许实际次数 $N$ 低于/高于 $E$ 的容差次数 | 配 0 → 轻微调度抖动即进入 `FAILED` |
| `WdgMFailedAliveSupervisionRefCycleTol`（$K$） | 本地处于 `FAILED` 时允许连续失败的参考周期数 | 配大 → 故障防抖过长超 FTTI；配 0 → 单次超窗即转 `EXPIRED` |

#### 工程参数计算公式

1. **期望打卡次数**：
   $$E = \frac{R \times T_{\text{WdgM\_Main}}}{T_{\text{SE\_Task}}}$$
2. **合法打卡判定区间**（下界截断不小于 0）：
   $$\max(0,\; E - \text{WdgMMinMargin}) \le N \le E + \text{WdgMMaxMargin}$$
3. **持续卡死/风暴检出至 `LOCAL_EXPIRED` 的最坏耗时**：
   $$T_{\text{alive\_exp}} = (K + 1) \times R \times T_{\text{WdgM\_Main}}$$

#### 算例：10 ms 控制任务 / 100 ms 参考监督周期（`T_WdgM_Main = 10 ms`）

- 设被监控任务 `Task_TorqueCtrl_10ms` 周期 $T_{\text{SE}} = 10\text{ ms}$，`WdgM_MainFunction` 周期 $T_{\text{WdgM\_Main}} = 10\text{ ms}$，选取 `WdgMSupervisionReferenceCycle` $R = 10$（参考周期 = `100 ms`）。
- 理论期望打卡次数：$E = (10 \times 10\text{ ms}) / 10\text{ ms} = 10$。
- 台架满载（90% CPU 负荷 + 最高频 CAN/PWM 中断）实测最大相位抖动为 ±1 次/100 ms → 配置 `WdgMMinMargin = 1`，`WdgMMaxMargin = 1` → 合法区间 **`[9, 11]`**。
- 防抖容忍：`WdgMFailedAliveSupervisionRefCycleTol` $K = 1$：
  - 第 1 个 100 ms 窗口内若仅打卡 7 次（任务被抢占饿死）→ `N = 7 ∉ [9, 11]` → 本地进入 `LOCAL_FAILED`（防抖计数 `FailedCnt = 1 ≤ 1`，全局进 `FAILED` 但仍正常喂狗）；
  - 若第 2 个 100 ms 窗口恢复至 10 次 → `FailedCnt` 递减回 `0`，退回 `LOCAL_OK`；
  - 若第 2 个 100 ms 窗口依然异常（如 0 次）→ `FailedCnt = 2 > K(1)` → **在 200 ms 时刻进入 `LOCAL_EXPIRED`**，推动全局进 `EXPIRED → STOPPED` 停喂狗！

抓两类故障：**次数太少 = 任务停转/被饿死**（低优先级任务被高优先级长期抢占）；**次数太多 = 任务风暴/重复调度**（定时器配错、回调被重入）。

### 2. Deadline Supervision（期限监督）：起止配对、OS 计数器分辨率与卡死超时

**机制直觉**：不数次数，掐表——同一 SE 的**起步 Checkpoint（`WdgMDeadlineStartRef`）**到**结束 Checkpoint（`WdgMDeadlineStopRef`）**之间的真实耗时 $\Delta T$ 必须落在 `[WdgMDeadlineMin, WdgMDeadlineMax]`。

| 工程维度 | AUTOSAR `SWS_WdgM` 规范要点 | 工程整定与坑点 |
|---|---|---|
| **时间戳来源** | 调用 OS 接口 `GetCounterValue()` / `GetElapsedValue()` 读取硬件定时器驱动的 `OsCounter`（如 TC377 STM 1 MHz 或 S32K3 PIT） | **分辨率与回绕**：若 `OsCounter` 为 16-bit 1 ms 节拍（回绕 65.5 s）则微秒级快路径精度不够；须保证 `WdgMDeadlineMax < CounterMaxAllowedValue / 2` 防模运算混淆 |
| **正常判定时机** | **结束 CP 打卡瞬间**立即计算 $\Delta T = T_{\text{stop}} - T_{\text{start}}$ | $\Delta T < \text{Min}$ 抓**跳过工作/空分支**；$\Delta T > \text{Max}$ 抓**外设阻塞/高优先级长期抢占** |
| **关键细节：永远到不了结束 CP 怎么办？** | 依据 `[SWS_WdgM_00299]`，**`WdgM_MainFunction` 也会周期巡检所有"已过 Start CP 但尚未到达 Stop CP"的活跃 Deadline**，一旦当前已耗时 $> \text{WdgMDeadlineMax}$ 立即判违规！ | 解决了"任务死循环在 Start 与 Stop 之间、永远调不到 Stop CP"的盲区 |
| **状态机直达规则** | **无 `FAILED` 防抖态**！只要触发一次 Deadline 违规，SE 本地状态直接跳入 `LOCAL_EXPIRED` | 因此 `WdgMDeadlineMin` 须留足快路径实测下限（或若仅防超时直接设 `0`），`WdgMDeadlineMax` 须覆盖最坏 WCET + 抢占延迟 |

例：10 ms 控制任务中 `CP_SAMPLE_START` → `CP_CTRL_DONE` 正常实测执行时间为 `0.8～2.4 ms`，最坏抢占后 `3.6 ms`，则可配 `WdgMDeadlineMin = 0.3 ms`（抓采样/计算被跳过）、`WdgMDeadlineMax = 5.0 ms`（抓 SPI 读传感器卡死或算力过载）。

> [!TIP]
> **零防抖设计直觉**：Alive 允许通过 `WdgMFailedAliveSupervisionRefCycleTol` 吸收偶发调度抖动（先进 `FAILED`）；而 **Deadline 与 Logical 没有任何防抖态**，单次超窗或顺序错误立即将 SE 推入 `LOCAL_EXPIRED`。因此 `WdgMDeadlineMax` 绝不能按单任务裸跑 WCET 紧贴设定，必须叠加上游最高优先级 ISR 与高优任务的累计抢占延时。

### 3. Logical Supervision（逻辑监督）：内部图与外部跨 SE 图

**机制直觉**：给程序画一张有向合法路线图，打卡序列必须严格沿着图上的边走——**跳步、回跳、跳过安全校核节点、走未授权分支都立即判违规，且与 Deadline 一样无防抖直达 `LOCAL_EXPIRED`**。

![Logical Supervision：合法转移图（采样-决策-输出状态机）](../_assets/svg/看门狗与监控-02-Alive-Supervision与Deadline-02.svg)

AUTOSAR `SWS_WdgM` 将 Logical Supervision 分为两类图结构：

| 图类型 | 配置容器 | 覆盖范围与典型结构 | 状态追踪机制 |
|---|---|---|---|
| **内部逻辑图（Internal Graph）** | `WdgMInternalTransition`（挂在单个 SE 内） | 单任务/单状态机内部路径：`Initial CP` → `Branch A（正常控制）` 或 `Branch B（安全降级）` → `Final CP` | 维护该图 `ActivityFlag`（初始 `FALSE`）：踩到 `Initial CP` 置 `TRUE`；中间每次打卡查 `(LastCP → CurrCP)` 是否为合法边；踩到 `Final CP` 置 `FALSE` 闭环 |
| **外部逻辑图（External Graph）** | `WdgMExternalLogicalSupervision` + `WdgMExternalTransition` | **跨多个 SE 的端到端执行链**：`SE_Sensor:CP_DONE` → `SE_TorqueCalc:CP_START` → `SE_ActuatorOut:CP_END` | 证明多个独立任务/模块按严格先后顺序执行（如防止执行器任务在传感器校验尚未完成前抢先输出旧值） |

> [!WARNING]
> **逻辑图闭环与重入禁忌**：若图已处于活跃状态（`ActivityFlag == TRUE`），程序未经过 `Final CP` 又重新踩到 `Initial CP`（或跳过中间安全校验节点直奔输出节点），WdgM 立即判定控制流违规并转入 `LOCAL_EXPIRED`。此外，逻辑图支持按 WdgM 模式切换（如刷写模式与正常行驶模式绑定不同的转移图）。

### 4. 三监督对比一张表

| 对比项 | Alive Supervision | Deadline Supervision | Logical Supervision |
|---|---|---|---|
| 检查维度 | 监督周期内的到达**次数** | 两点之间的单次**时长** | 多点之间的有向**顺序** |
| 抓什么故障 | 任务停转/饿死、定时器风暴 | 外设阻塞超时、跳过关键计算 | 控制流跑偏、非法跳转、跳过安全核查 |
| 核心参数 | `RefCycle` / `Expected` / `Min&MaxMargin` / `FailedTol` | `StartCP` / `StopCP` / `DeadlineMin&Max` | `InitialCP` / 合法有向边集合 / `FinalCP` |
| 违规后本地态 | 先 `FAILED`（防抖），超容忍转 `EXPIRED` | **直接 `EXPIRED`（零防抖）** | **直接 `EXPIRED`（零防抖）** |
| 判定时机 | 参考监督周期到期（`WdgM_MainFunction`） | 到达 `StopCP` 瞬间 + `MainFunction` 超时巡检 | 每次 `WdgM_CheckpointReached` 打卡瞬间 |

### 5. 本地/全局状态机与失效反应（`SWS_WdgM`）

每个 SE 有**本地状态机**（`DEACTIVATED` / `OK` / `FAILED` / `EXPIRED`），WdgM 有**全局状态机**（`DEACTIVATED` / `OK` / `FAILED` / `EXPIRED` / `STOPPED`）。依据 AUTOSAR `SWS_WdgM`（`[SWS_WdgM_00222]`/`[SWS_WdgM_00223]`），全局状态推进与喂狗反应严格分层：

| 全局状态 | 进入条件与典型反应 |
|---|---|
| `WDGM_GLOBAL_STATUS_OK` | 所有激活 SE 均 `OK`；**正常喂狗**（调用 `WdgIf_SetTriggerCondition` 刷新非零触发条件） |
| `WDGM_GLOBAL_STATUS_FAILED` | 存在 SE 为 `FAILED` 且无 SE 为 `EXPIRED`；属于**防抖/容错态，仍正常喂狗**，可上报状态供应用/BswM 观测 |
| `WDGM_GLOBAL_STATUS_EXPIRED` | 任一 SE 进入 `EXPIRED`；在 `WdgMExpiredSupervisionCycleTol` 容忍周期内可继续维持触发条件以便记录 DEM / 执行降级，一旦超出容忍周期（或容忍为 0）即转入 `STOPPED` |
| `WDGM_GLOBAL_STATUS_STOPPED` | `EXPIRED` 超出容忍周期后进入；**停止喂狗**（将触发条件置为 `0` 或不再刷新），等待硬件 WDT 到期复位 MCU（若使能 `WdgMImmediateReset` 则立即请求 `Mcu_PerformReset`），并上报 DEM / 通知 BswM |

**WdgM 与外部看门狗的关系一句话**：WdgM 决定"喂不喂"（判定逻辑），WdgDrv/WDT 硬件决定"怎么喂"（窗口、问答机制见 [01 篇](05-WdgM与Windowed-WDT.md)）——决策与执行分离，是多点喂狗问题的根治方案。

### 6. C11 工程骨架：10 ms ASIL D 控制任务"三监督合一"埋点示例

下面给出一个完整的 C11 安全控制任务埋点骨架，在一个 10 ms ASIL D 扭矩控制任务中同时串联 **Alive（周期活性） + Deadline（执行窗口 0.3～5.0 ms） + Logical（初始节点 → 正常/降级双分支 → 汇聚终节点）**，并附带多核与中断抢占工程禁忌说明：

```c
#include <stdbool.h>
#include <stdint.h>

#ifndef AUTOSAR_WDGM_3IN1_TYPES_H
#define AUTOSAR_WDGM_3IN1_TYPES_H

typedef uint16_t WdgM_SeIdType;
typedef uint16_t WdgM_CpIdType;

#endif /* AUTOSAR_WDGM_3IN1_TYPES_H */

/* SE 与 Checkpoint ID 定义（须与 ARXML / Davinci / EB Tresos 生成头文件一致） */
#define SE_TORQUE_CTRL_10MS        ((WdgM_SeIdType)1U)

/* 内部逻辑图合法边：
 *   CP_INIT_ALIVE_DL_START (Initial + Alive + Deadline Start)
 *       ├──> CP_BRANCH_NORMAL_TORQUE   ──┐
 *       └──> CP_BRANCH_DEGRADED_SAFE   ──┴──> CP_FINAL_DL_STOP (Final + Deadline Stop)
 */
#define CP_INIT_ALIVE_DL_START     ((WdgM_CpIdType)0U)
#define CP_BRANCH_NORMAL_TORQUE    ((WdgM_CpIdType)1U)
#define CP_BRANCH_DEGRADED_SAFE    ((WdgM_CpIdType)2U)
#define CP_FINAL_DL_STOP           ((WdgM_CpIdType)3U)

/* 模拟逻辑图 + Alive + Deadline 轻量检查器（演示 WdgM 内部对账语义） */
typedef struct {
    uint16_t alive_cnt;
    uint32_t dl_start_us;
    bool     dl_active;
    bool     graph_active;
    WdgM_CpIdType last_cp;
    bool     local_expired;
} WdgM_SeMonitorSimType;

static WdgM_SeMonitorSimType g_se_torque_sim = {0U, 0U, false, false, 0U, false};

static uint32_t os_get_time_us_stub(void)
{
    static uint32_t sim_tick_us = 1000U;
    sim_tick_us += 1200U; /* 每次调用递进 1200 us，共 3 次采样：从 INIT 到 FINAL 跨度 2400 us = 2.4 ms，落在 [300, 5000] us 窗口内 */
    return sim_tick_us;
}

static void wdgm_checkpoint_reached_sim(WdgM_SeIdType se_id, WdgM_CpIdType cp_id)
{
    if (se_id != SE_TORQUE_CTRL_10MS) {
        return;
    }
    const uint32_t now_us = os_get_time_us_stub();

    if (cp_id == CP_INIT_ALIVE_DL_START) {
        /* 1. Alive 计数递增 */
        g_se_torque_sim.alive_cnt++;
        /* 2. Deadline 启动计时 */
        g_se_torque_sim.dl_start_us = now_us;
        g_se_torque_sim.dl_active   = true;
        /* 3. Logical：若上一轮未到达 Final CP 即重入 Initial，立即判 EXPIRED */
        if (g_se_torque_sim.graph_active) {
            g_se_torque_sim.local_expired = true;
        }
        g_se_torque_sim.graph_active = true;
        g_se_torque_sim.last_cp      = cp_id;
        return;
    }

    if ((cp_id == CP_BRANCH_NORMAL_TORQUE) || (cp_id == CP_BRANCH_DEGRADED_SAFE)) {
        if ((!g_se_torque_sim.graph_active) ||
            (g_se_torque_sim.last_cp != CP_INIT_ALIVE_DL_START)) {
            g_se_torque_sim.local_expired = true;
        }
        g_se_torque_sim.last_cp = cp_id;
        return;
    }

    if (cp_id == CP_FINAL_DL_STOP) {
        /* 1. Logical 合法汇聚检查 */
        const bool prev_ok = (g_se_torque_sim.last_cp == CP_BRANCH_NORMAL_TORQUE) ||
                             (g_se_torque_sim.last_cp == CP_BRANCH_DEGRADED_SAFE);
        if ((!g_se_torque_sim.graph_active) || (!prev_ok)) {
            g_se_torque_sim.local_expired = true;
        }
        g_se_torque_sim.graph_active = false;
        g_se_torque_sim.last_cp      = cp_id;

        /* 2. Deadline [300 us, 5000 us] 区间校验（无符号减法天然免疫 32-bit 回绕） */
        if (g_se_torque_sim.dl_active) {
            const uint32_t elapsed_us = now_us - g_se_torque_sim.dl_start_us;
            g_se_torque_sim.dl_active = false;
            if ((elapsed_us < 300U) || (elapsed_us > 5000U)) {
                g_se_torque_sim.local_expired = true;
            }
        }
    }
}

/* 10 ms ASIL D 扭矩控制任务：三监督统一埋点示范 */
static int16_t task_torque_ctrl_10ms(bool sensor_e2e_valid, int16_t req_torque_nm)
{
    int16_t out_torque_nm = 0;

    /* 入口唯一 Initial CP：同步触发 Alive + Deadline Start + Logical Start */
    wdgm_checkpoint_reached_sim(SE_TORQUE_CTRL_10MS, CP_INIT_ALIVE_DL_START);

    if (sensor_e2e_valid) {
        /* 正常控制分支：限幅计算 */
        out_torque_nm = (req_torque_nm > 250) ? 250 : ((req_torque_nm < -250) ? -250 : req_torque_nm);
        wdgm_checkpoint_reached_sim(SE_TORQUE_CTRL_10MS, CP_BRANCH_NORMAL_TORQUE);
    } else {
        /* 安全降级分支：强制归零扭矩 */
        out_torque_nm = 0;
        wdgm_checkpoint_reached_sim(SE_TORQUE_CTRL_10MS, CP_BRANCH_DEGRADED_SAFE);
    }

    /* 出口唯一 Final CP：闭环 Logical Graph 并校验 Deadline Stop */
    wdgm_checkpoint_reached_sim(SE_TORQUE_CTRL_10MS, CP_FINAL_DL_STOP);
    return out_torque_nm;
}
```

#### 多核（Multi-Core）与 ISR 抢占常见深坑

1. **多核分区（如 TC377 Core0/Core1/Core2 或 S32K3 双核）**：每个核上部署独立的 `WdgM` 分区实例（Master WdgM + Satellite WdgM），**严禁跨核直接写同一个 SE 的状态变量**（否则既违反 MPU 分区免于干涉 FFI，又会因缓存一致性/自旋锁死锁拖垮看门狗）；通常由 Master 核上的 WdgM 汇总各核心跳/状态后再统一经 WdgIf 喂外部 SBC。
2. **ISR 抢占与重入陷阱**：
   - **禁止把同一 SE 的 Logical/Deadline Checkpoint 既埋在 Task 又埋在可抢占该 Task 的 ISR 里**——ISR 在 `CP_INIT` 与 `CP_BRANCH` 之间打断并插队打卡，会直接破坏有向边顺序触发虚假 `LOCAL_EXPIRED`！
   - 若必须监控高频 ISR，应为该 ISR 单独建独立 SE（且仅配 Alive 监督，注意关中断临界区保护 `WdgM_CheckpointReached` 共享计数）。
   - 计算 `WdgMDeadlineMax` 时，必须把**可能打断本任务的更高优先级 ISR 与 Task 的最坏累计抢占耗时**计入预算，而不能只算本任务裸跑耗时。

> [!CAUTION]
> **多核隔离与重入红线**：绝对不要把同一个 SE 的 Deadline / Logical 检查点分散埋在 Task 和可抢占它的 ISR 中，也不要跨核直接写同一个 SE 状态表——前者会因异步插队打卡直接炸出虚假 `LOCAL_EXPIRED`，后者会破坏 MPU 免于干扰（FFI）并引入跨核缓存与自旋锁死锁风险。

### 7. 监控实体（SE）配置表结构

| SE 配置容器/参数 | 说明 |
|---|---|
| 监督机制容器 | 同一 SE 可按需挂载 `WdgMAliveSupervision`、`WdgMDeadlineSupervision`、`WdgMInternalTransition`（Logical） |
| `WdgMCheckpoint` | 打卡点列表，各带 Checkpoint ID 及对应的起止/转移关系 |
| 监督参数 | Alive：`WdgMSupervisionReferenceCycle` + `WdgMExpectedAliveIndications` + Min/Max Margin；Deadline：`WdgMDeadlineMin`/`Max`；Logical：合法转移图 |
| 本地/全局容忍参数 | `WdgMFailedAliveSupervisionRefCycleTol`（SE 本地防抖）、`WdgMExpiredSupervisionCycleTol`（全局 EXPIRED→STOPPED 容忍周期） |
| 失效反应配置 | 触发条件置 0 停喂狗 / `WdgMImmediateReset` / DEM 事件上报 / BswM 模式通知 |

## 实操/配置

配置顺序建议（打点先行，参数后调）：

| 步骤 | 做什么 | 注意 |
|---|---|---|
| 1. 圈 SE | 按安全分析圈出需要监控的程序单元（OS 任务/状态机） | 覆盖所有安全相关执行流，一个 SE 别跨任务/跨核 |
| 2. 埋 checkpoint | 在任务头尾、状态机关键节点插 `WdgM_CheckpointReached` | 保证入口唯一 Initial、出口唯一 Final；别把 ISR 与任务混在同 SE |
| 3. 定参数 | 为各 SE 独立配 `WdgMSupervisionReferenceCycle` 与 `WdgMExpectedAliveIndications`，margin 与 Deadline 按满载实测 | 用 Trace/示波器测最大负载抖动与 WCET，别拍脑袋 |
| 4. 配失效反应 | 配好本地 `FAILED` 防抖与全局 `EXPIRED → STOPPED`（停喂狗/复位）+ DEM 上报 | 慢速阶段（NvM 写入/刷写）联动 BswM 切 WdgM 模式 |
| 5. 故障注入验证 | 逐项注入：死循环（Alive/Deadline 超时）、跳过分支（Logical 违规）、重复重入（Alive 风暴），实测进入 `STOPPED` 且硬件复位耗时 `< FTTI` | ISO 26262-6 必审验证证据 |

## 易错点与陷阱

1. **现象：低优先级任务偶发 ALIVE 失败，高优先级正常。 原因：期望次数按标称周期算，没算高负载下低优先级任务的抢占延迟。 对策：margin 用最大负载实测抖动帧数定，或调 OS 调度保证该任务的执行预算。**
2. **现象：Deadline 的 min 违规天天报。 原因：`WdgMDeadlineMin` 配得过大，高于正常快路径（如命中缓存或空分支）的实际执行耗时（注：`min = 0` 时因执行耗时恒 ≥ 0，不可能触发 `< min` 违规）。 对策：实测快路径最短执行时间并留裕量后设置 `WdgMDeadlineMin`，若只需防阻塞超时可将 `min` 设为 0。**
3. **现象：Logical 模式切换后集体违规。 原因：新模式的转移图没配或 SE 打点没随模式改，或切换瞬间某个 SE 正停在半途（`ActivityFlag == TRUE`）。 对策：模式切换（含刷写/下电）与 WdgM 模式在任务边界同步切，BswM 里做联动。**
4. **现象：SE 进了 FAILED 狗却还在喂（或始终不复位）。 原因：一是误把 `FAILED` 当成停喂狗态（按 SWS_WdgM，`FAILED` 仍正常喂狗，必须超容忍进入 `EXPIRED → STOPPED` 才停喂）；二是容忍周期配太大或该 SE 被设为 `DEACTIVATED`。 对策：核对 `WdgMFailedAliveSupervisionRefCycleTol` 与 `WdgMExpiredSupervisionCycleTol`，并用故障注入实测"持续失效必进 STOPPED 复位"。**
5. **现象：某个 SE 的期望打卡次数算出小数，总在边界抖动。 原因：该 SE 的 `WdgMSupervisionReferenceCycle × T_WdgM_MainFunction` 与自身运行周期不成整数倍（注：SWS_WdgM 允许各 SE 独立配置参考周期，无需全系统取公倍数）。 对策：为该 SE 单独选取与自身周期成整数倍的 `WdgMSupervisionReferenceCycle`，或将微小数偏差吸收进 `WdgMMinMargin/WdgMMaxMargin`。**
6. **现象：把喂狗调用塞在某个 SE 里，该 SE 一死全系统复位。 原因：把"WdgM 判定"和"喂狗执行"混在一个被监控对象里。 对策：喂狗决策由 WdgM 主循环统一做（决策与执行分离），SE 里只打卡。**

## 面试高频题

**Q1：Alive Supervision 的判定逻辑和参数公式是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

被监控实体在 checkpoint 调 `WdgM_CheckpointReached` 打卡；每个 Alive 实例按独立配置的 `WdgMSupervisionReferenceCycle`（$R$ 个 `WdgM_MainFunction` 周期）统计打卡次数 $N$，期望值 $E = (R \times T_{\text{WdgM}}) / T_{\text{SE}}$，落在 $[E - \text{MinMargin},\; E + \text{MaxMargin}]$ 内才通过。次数偏少抓任务停转/饿死，偏多抓重复调度风暴；失败先使 SE 本地与全局进入 `FAILED`（防抖态，仍正常喂狗），连续失败超 `WdgMFailedAliveSupervisionRefCycleTol` 后转 `EXPIRED`，并在超 `WdgMExpiredSupervisionCycleTol` 后进入 `STOPPED` 才停喂狗/复位。

</details>

**Q2：Deadline 监督中，如果任务在 Start CP 之后直接死循环、永远到不了 Stop CP，Deadline 还能抓到吗？**

<details>
<summary>点击展开参考答案与解析</summary>

能。依据 AUTOSAR `SWS_WdgM`（`[SWS_WdgM_00299]`），Deadline 有两重检查：正常情况下在到达 Stop CP 瞬间检查 $\Delta T \in [\text{Min}, \text{Max}]$；若任务卡死永远未到达 Stop CP，`WdgM_MainFunction` 会周期巡检所有活跃中的 Deadline 时间戳，一旦当前已流逝时间超过 `WdgMDeadlineMax`，同样立即判定超时并直接进入 `LOCAL_EXPIRED`。

</details>

**Q3：Logical Supervision 的内部图和外部图有什么区别？违规后会进 `FAILED` 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

内部图（`WdgMInternalTransition`）监控单个 SE 内部从 `Initial CP` 经各合法分支到 `Final CP` 的控制流顺序；外部图（`WdgMExternalLogicalSupervision`）跨越多个 SE，监控"传感器采样 SE → 算法计算 SE → 执行器输出 SE"这样的端到端任务链路顺序。Logical 违规与 Deadline 违规一样**没有 `FAILED` 防抖态**，一旦检测到非法边或未闭环重入，立即跳入 `LOCAL_EXPIRED`。

</details>

**Q4：WdgM 和底层看门狗驱动是什么关系？多核 MCU 上怎么部署 WdgM？**

<details>
<summary>点击展开参考答案与解析</summary>

分工是"决策与执行分离"——WdgM 拥有判定权，聚合所有 SE 本地状态决定全局状态，并在 `OK`/`FAILED`/`EXPIRED`（容忍内）通过 WdgIf 刷新非零触发条件，进入 `STOPPED` 后将触发条件置 0 停喂狗；WdgDrv/外部 SBC 负责窗口与问答执行。在多核 MCU（如 TC377/S32K3）上，每个核运行独立的 WdgM 分区实例实现核内 SE 监督与 MPU 隔离，再由 Master 核汇集各核健康状态统一驱动外部 SBC。

</details>

## 延伸

- [01-WdgM与Windowed-WDT](05-WdgM与Windowed-WDT.md)——本篇前置：窗口/问答狗、全局状态机与 FTTI 时间预算；
- [E2E保护](03-E2E-profile与CRC.md)——外部 WdgM 打卡数据走总线时的链路保护；
- [SecOC配置要点](../03-信息安全与HSM/03-SecOC-配置要点.md)——同属"检测+响应"类安全机制的配置实操，横向对比配置粒度。
