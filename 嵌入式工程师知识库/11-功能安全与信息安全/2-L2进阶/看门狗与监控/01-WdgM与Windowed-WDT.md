# 01-WdgM与Windowed-WDT

> 一句话定位：喂狗从"别太晚"升级为"必须在窗口内、还得答对题"——窗口看门狗抓"喂早=跑飞、喂晚=卡死"，问答式抓"瞎猫碰上死耗子"，WdgM 三监督（Alive/Deadline/Logical）把"活着"升级为"活对了"，SBC 与 MCU 互相看则把监控做到芯片之外。
> 等级：L2 ｜ 前置：[从一个刹车失灵的故事说起-功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)、[ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)

## 核心概念

### 为什么必须是"窗口式"

普通看门狗只判一件事：**到期前有没有喂**。它抓得住"卡死"（喂晚了），抓不住"跑飞"——程序跑飞后高速乱转，完全可能提前撞进喂狗代码，把狗喂得比谁都准时。窗口式看门狗再加一条：**喂早了（早于开窗时刻）也算失效，立即复位**。于是"喂狗"从一个宽泛的"还在动"，收紧成"以正常节奏在动"：

![窗口看门狗（Windowed WDT）：早、晚与合法窗口](../../_assets/svg/看门狗与监控-01-WdgM与Windowed-WDT-01.svg)

窗口宽度是设计出来的：太窄（T_open 贴着理想周期）正常抖动就"喂早"，太宽（T_close 太远）卡死发现得慢、超 FTTI。典型做法：喂狗统一收口在 WdgM 主循环里，窗口按"最坏调度延迟 × 裕量"定。

### 为什么还要"问答式"（Challenge-Response）

窗口式仍有一个洞：喂狗动作本身是"写一个固定魔数"。跑飞的程序如果跳到喂狗函数、或喂狗调用散落多处（谁都能喂），照样续命。**问答式喂狗**把喂狗变成解题：看门狗硬件（或外部 SBC）出一道随机 challenge，软件按约定算法算出 response 写回——**答案取决于题目，题目每次不同**。跑飞的程序不会解题，瞎写必然答错，答错立即复位。它同时消灭了"多点喂狗"的可能：答案只有按正确流程算得出。

三监督 + 窗口 + 问答，构成一个层层收紧的漏斗：

![监控漏斗：从活着到活对了再到答对了](../../_assets/svg/看门狗与监控-01-WdgM与Windowed-WDT-02.svg)

### WdgM 三监督：一眼分清

| 监督 | 检查什么 | 违规长什么样 | 适合对象 |
|---|---|---|---|
| Alive 活监督 | 周期内某 checkpoint 到达**次数** ∈ [min,max] | 次数太少=停转；太多=狂转/风暴 | 周期任务（10ms 控制、100ms 监控） |
| Deadline 期限监督 | 两个 checkpoint **之间**时长 ∈ [min,max] | 太慢=阻塞；太快=跳过了工作 | 初始化、阶段流程（等传感器应答） |
| Logical 逻辑监督 | checkpoint 到达**顺序**符合预定义合法图 | 跳步、回跳、走非法分支 | 有模式/分支的状态机 |

细节（SE/checkpoint 埋点、参数计算、失效反应配置）在 [07 区 WdgM 监督实体与checkpoint](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/WdgM/01-监督实体与checkpoint.md)——**本区讲"为什么要三层"，07 区讲"每层怎么配"**。

## 详解

### 1. AUTOSAR 全链路架构：WdgM → WdgIf → Wdg → 外部 SBC 窗口看门狗

在 AUTOSAR CP R22-11 中，看门狗软件栈严格遵循**"决策与执行分离"**原则：应用任务/SWC 只能上报打卡，绝不接触硬件；WdgM 统一聚合全体 SE 状态并仲裁是否允许续命；WdgIf 抽象多颗看门狗设备（如片上 WDT + 外部 SBC TLF35584）；底层 Wdg 驱动按当前模式的窗口节奏通过寄存器/SPI 执行实际喂狗。

![AUTOSAR WdgM 全局状态机与外部 SBC 窗口看门狗联动架构](../../_assets/svg/看门狗与监控-01-WdgM与Windowed-WDT-04.svg)

#### 本地状态机（`WdgM_LocalStatusType`）与全局状态机（`WdgM_GlobalStatusType`）

| 状态层级 | 枚举值（`SWS_WdgM`） | 进入条件 | 喂狗与系统动作 |
|---|---|---|---|
| **SE 本地态** | `WDGM_LOCAL_STATUS_DEACTIVATED` | 当前 WdgM 模式下该 SE 未激活 | 不参与全局聚合 |
| **SE 本地态** | `WDGM_LOCAL_STATUS_OK` | Alive / Deadline / Logical 全部通过 | 正常 |
| **SE 本地态** | `WDGM_LOCAL_STATUS_FAILED` | **仅 Alive 失败**且连续失败周期数 `≤ WdgMFailedAliveSupervisionRefCycleTol` | 防抖态，仍可恢复到 `OK` |
| **SE 本地态** | `WDGM_LOCAL_STATUS_EXPIRED` | Alive 失败超容忍，或 **Deadline / Logical 任意一次违规**（无防抖直达！） | 不可自动恢复，立即拉动全局进入 `EXPIRED` |
| **全局态** | `WDGM_GLOBAL_STATUS_DEACTIVATED` | `WdgM_Init()` 之前或 `WdgM_DeInit()` 后 | 未接管看门狗 |
| **全局态** | `WDGM_GLOBAL_STATUS_OK` | 所有激活 SE 均为 `LOCAL_OK` | `WdgIf_SetTriggerCondition(DevId, TriggerCond > 0)` 正常续命 |
| **全局态** | `WDGM_GLOBAL_STATUS_FAILED` | 存在 SE 为 `LOCAL_FAILED` 且无 SE 为 `LOCAL_EXPIRED` | **防抖容错，仍正常喂狗**，通知 BswM/应用观测 |
| **全局态** | `WDGM_GLOBAL_STATUS_EXPIRED` | 任一 SE 进入 `LOCAL_EXPIRED` | 在 `WdgMExpiredSupervisionCycleTol` 周期内继续保持 `TriggerCond > 0`，留出窗口执行安全关断钩子/写 DEM 冻结帧 |
| **全局态** | `WDGM_GLOBAL_STATUS_STOPPED` | `EXPIRED` 持续超过 `WdgMExpiredSupervisionCycleTol`（或容忍为 `0`） | 调用 `WdgIf_SetTriggerCondition(DevId, 0U)` **立即停喂**（若开启 `WdgMImmediateReset` 则直接 `Mcu_PerformReset()`），上报 `WDGM_E_SUPERVISION` 给 DEM |

#### `WdgMExpiredSupervisionCycleTol` 与 FTTI 时间预算计算

`WdgMExpiredSupervisionCycleTol` 不是拍脑袋填的缓冲值，必须和 Alive 检测延迟、外部 SBC 窗口超时时间相加并严格小于安全目标的 **FTTI**：

$$T_{\text{total}} = T_{\text{detect\_max}} + \text{ExpiredSupervisionCycleTol} \times T_{\text{WdgM\_Main}} + T_{\text{SBC\_WDT\_Expire}} + T_{\text{Actuator\_Safe}} < \text{FTTI}$$

**工程算例（ASIL D 逆变器/EPS，`FTTI = 100 ms`，`T_WdgM_MainFunction = 10 ms`）**：

| 预算分段 | 参数配置 | 最坏耗时 | 工程说明 |
|---|---|---|---|
| 1. 故障检出至 `EXPIRED` | Alive `RefCycle = 2`（20 ms），`FailedAliveTol = 1` | `≤ 40 ms` | 连续 2 个参考周期异常触发 `LOCAL_EXPIRED`（Deadline/Logical 违规更快） |
| 2. `EXPIRED` 宽限期 | `WdgMExpiredSupervisionCycleTol = 1` | `10 ms` | 给安全关断钩子关断 IGBT/PWM 并落盘关键 DEM 状态；若置 0 则 0 ms 直转 `STOPPED` |
| 3. 硬件看门狗超时 | 外部 SBC（TLF35584）窗口 WDT：`CW = 15 ms`, `OW = 25 ms` | `≤ 40 ms` | WdgM 下发 `TriggerCondition = 0` 后，SBC 在当前窗口结束时计数超限并拉低 `SS1/SS2` 与 `ROT` |
| **合计与裕量** | **`40 + 10 + 40 = 90 ms`** | **裕量 `10 ms`** | **满足 `90 ms < FTTI (100 ms)`** |

#### 模式切换（`FAST / SLOW / OFF`）与 Trigger Condition 计算

AUTOSAR 通过 `WdgM_SetMode(Mode)` 联动底层 `WdgIf_SetMode(DeviceIndex, WdgMode)`，适配 ECU 全生命周期的不同节奏：

| WdgM / WdgIf 模式 | 适用工况 | 典型窗口配置（例：TLF35584） | Trigger Condition 计算原则 |
|---|---|---|---|
| **`WDGIF_FAST_MODE`** | 正常行驶控制（RUN 模式） | `CW = 15 ms, OW = 25 ms`（喂狗周期 `20～30 ms`） | `WdgMTriggerConditionValue` 须略大于两次 `WdgM_MainFunction` 正常触发间隔（如 `Main=10 ms` 时配 `40～50 ms`），并小于硬件最大允许超时 `WdgMaxTimeout` |
| **`WDGIF_SLOW_MODE`** | 上电初始化、下电 NvM 写盘、UDS 刷写擦除 PFlash | `CW = 50 ms, OW = 450 ms`（喂狗周期 `100～300 ms`） | 放宽 `TriggerConditionValue`（如 `500 ms`），防止慢速 Flash 擦写阻塞导致误复位 |
| **`WDGIF_OFF_MODE`** | 仅限台架调试或允许关狗的非安全休眠前阶段 | 禁用看门狗 | **ASIL B～D 量产配置中须将 `WdgDisableAllowed = FALSE`**，防止跑飞程序调用 `SetMode(OFF)` 关闭看门狗！ |

> [!IMPORTANT]
> **区分 `TriggerCondition` 与硬件窗口 `[CW, OW]`**：`WdgMTriggerConditionValue` 是 WdgM 交给 `Wdg` 驱动的**软件允许续命倒计时**（如 `40 ms`），而非 SBC 的物理闭窗时间；一旦 WdgM 进入 `STOPPED` 并下发 `TriggerCondition = 0`，`Wdg` 驱动会立刻停止向硬件发喂狗脉冲，之后硬件将在剩余的 `CW + OW` 窗口内到期复位。

### 2. 外部监控式：SBC + MCU 互相看

MCU 内部看门狗再强，也和被监控对象共生死：时钟挂了、内核锁步对死了、电源塌了，内部狗可能跟着一起哑。所以安全设计常用 **SBC（系统基础芯片）从外部看住 MCU**，且是双向互看：

![SBC 与 MCU 互相看（双向心跳）](../../_assets/svg/看门狗与监控-01-WdgM与Windowed-WDT-03.svg)

- **正向**：SBC 的窗口+问答狗监督 MCU。MCU 软件卡死/跑飞 → 答错或超窗 → SBC 复位 MCU，复位无效则直接切断安全相关负载供电（SBC 握有 `SS1/SS2` 安全路径开关与电源开关，这是它比内部狗硬气的地方）。
- **反向**：MCU 周期性读 SBC 的状态/错误标志（如 TLF35584 的 `MONSF`/`SYSSF`/`WWDSTAT`），SBC 自身失效（如内部时钟漂了或错误计数异常）→ MCU 主动进自己的安全状态。只做正向是常见设计缺陷。
- **附带收益**：SBC 天然集成欠压/过压、过温监控，构成 MCU 内部监控之外的**独立监控通道**（多样性），直接支撑 ISO 26262-5 的诊断覆盖率（SPFM/LFM）计算。

> [!CAUTION]
> **两个高频安全审核否决项**：① **单向看门狗缺陷**——只配 SBC 喂狗而不做 MCU 周期性读回 SBC 故障状态（`MONSF`/`WWDSTAT`），会导致 SBC 自身时钟漂移或潜伏失效无法检出，拉低 LFM；② **量产开启 `WdgDisableAllowed = TRUE`**——允许运行时切至 `WDGIF_OFF_MODE` 等于给跑飞代码留了关狗后门，ASIL B～D 量产工程必须强制设为 `FALSE`。

### 3. C11 工程骨架：WdgM 模式切换、打卡与 `EXPIRED` 预关断钩子

下面给出符合 AUTOSAR `SWS_WdgM` 接口语义的 C11 集成骨架，展示安全任务打卡、生命周期模式切换（`RUN ↔ NVM_SHUTDOWN`）、全局状态轮询，以及进入 `WDGM_GLOBAL_STATUS_EXPIRED` 宽限期时的安全预关断动作（关断执行器 + 通知 WdgIf 停喂）：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef AUTOSAR_WDGM_DEMO_TYPES_H
#define AUTOSAR_WDGM_DEMO_TYPES_H

typedef uint8_t  Std_ReturnType;
typedef uint16_t WdgM_SupervisedEntityIdType;
typedef uint16_t WdgM_CheckpointIdType;
typedef uint8_t  WdgM_ModeType;

#define E_OK     ((Std_ReturnType)0x00U)
#define E_NOT_OK ((Std_ReturnType)0x01U)

typedef enum {
    WDGM_GLOBAL_STATUS_OK = 0U,
    WDGM_GLOBAL_STATUS_FAILED,
    WDGM_GLOBAL_STATUS_EXPIRED,
    WDGM_GLOBAL_STATUS_STOPPED,
    WDGM_GLOBAL_STATUS_DEACTIVATED
} WdgM_GlobalStatusType;

typedef enum {
    WDGIF_OFF_MODE = 0U,
    WDGIF_SLOW_MODE,
    WDGIF_FAST_MODE
} WdgIf_ModeType;

#endif /* AUTOSAR_WDGM_DEMO_TYPES_H */

#define WDGM_MODE_RUN_FAST        ((WdgM_ModeType)0U)
#define WDGM_MODE_SHUTDOWN_SLOW   ((WdgM_ModeType)1U)
#define WDGM_SE_ID_SAFETY_CTRL    ((WdgM_SupervisedEntityIdType)0U)
#define WDGM_CP_CTRL_ALIVE        ((WdgM_CheckpointIdType)0U)
#define WDGIF_DEV_EXT_SBC_TLF35584 ((uint8_t)0U)

typedef struct {
    WdgM_ModeType         current_mode;
    WdgM_GlobalStatusType global_status;
    uint16_t              expired_cycle_cnt;
    uint16_t              expired_cycle_tol;
    uint16_t              trigger_cond_ms;
    bool                  safe_state_latched;
} WdgM_RuntimeCtxType;

static WdgM_RuntimeCtxType g_wdgm_ctx = {
    WDGM_MODE_RUN_FAST,
    WDGM_GLOBAL_STATUS_OK,
    0U,
    1U,   /* ExpiredSupervisionCycleTol = 1 (10 ms 宽限) */
    40U,  /* FAST 模式下 TriggerCondition = 40 ms */
    false
};

/* 模拟底层 WdgIf 与安全关断接口（实际工程由 BSW/CDD 提供） */
static void wdgif_set_trigger_condition_stub(uint8_t dev_id, uint16_t timeout_ms)
{
    (void)dev_id;
    g_wdgm_ctx.trigger_cond_ms = timeout_ms;
}

static Std_ReturnType wdgif_set_mode_stub(uint8_t dev_id, WdgIf_ModeType mode)
{
    (void)dev_id;
    if (mode == WDGIF_OFF_MODE) {
        /* ASIL D 量产禁止通过软件关闭看门狗 */
        return E_NOT_OK;
    }
    return E_OK;
}

static void safety_pre_shutdown_hook(void)
{
    /* 在 EXPIRED 宽限周期内执行：关断 PWM/安全继电器、锁存安全标志、记录 DEM 冻结帧 */
    g_wdgm_ctx.safe_state_latched = true;
}

/* 应用侧标准模式切换封装（如 BswM 在进入 NvM 写盘前切至 SLOW 模式） */
static Std_ReturnType app_wdgm_switch_mode(WdgM_ModeType target_mode)
{
    const WdgIf_ModeType hw_mode =
        (target_mode == WDGM_MODE_SHUTDOWN_SLOW) ? WDGIF_SLOW_MODE : WDGIF_FAST_MODE;

    if (wdgif_set_mode_stub(WDGIF_DEV_EXT_SBC_TLF35584, hw_mode) != E_OK) {
        return E_NOT_OK;
    }
    g_wdgm_ctx.current_mode = target_mode;
    g_wdgm_ctx.trigger_cond_ms =
        (target_mode == WDGM_MODE_SHUTDOWN_SLOW) ? 500U : 40U;
    return E_OK;
}

/* WdgM_MainFunction (10 ms 周期) 核心仲裁与 EXPIRED 预关断逻辑示意 */
static void wdgm_main_arbitrate_step(bool any_se_expired, bool any_se_failed)
{
    if (g_wdgm_ctx.global_status == WDGM_GLOBAL_STATUS_STOPPED) {
        wdgif_set_trigger_condition_stub(WDGIF_DEV_EXT_SBC_TLF35584, 0U);
        return;
    }

    if (any_se_expired || (g_wdgm_ctx.global_status == WDGM_GLOBAL_STATUS_EXPIRED)) {
        if (g_wdgm_ctx.global_status != WDGM_GLOBAL_STATUS_EXPIRED) {
            g_wdgm_ctx.global_status     = WDGM_GLOBAL_STATUS_EXPIRED;
            g_wdgm_ctx.expired_cycle_cnt = 0U;
            safety_pre_shutdown_hook();
        } else {
            g_wdgm_ctx.expired_cycle_cnt++;
        }

        if (g_wdgm_ctx.expired_cycle_cnt >= g_wdgm_ctx.expired_cycle_tol) {
            g_wdgm_ctx.global_status = WDGM_GLOBAL_STATUS_STOPPED;
            /* TriggerCondition 置 0：停止向外部 SBC 续命，等待窗口超时复位 */
            wdgif_set_trigger_condition_stub(WDGIF_DEV_EXT_SBC_TLF35584, 0U);
        } else {
            /* 宽限周期内继续维持触发条件，确保安全关断与 DEM 落盘完成 */
            wdgif_set_trigger_condition_stub(WDGIF_DEV_EXT_SBC_TLF35584,
                                             g_wdgm_ctx.trigger_cond_ms);
        }
        return;
    }

    g_wdgm_ctx.global_status =
        any_se_failed ? WDGM_GLOBAL_STATUS_FAILED : WDGM_GLOBAL_STATUS_OK;
    wdgif_set_trigger_condition_stub(WDGIF_DEV_EXT_SBC_TLF35584,
                                     g_wdgm_ctx.trigger_cond_ms);
}
```

### 4. 跨 ECU 外部监控（系统级扩展设计）

> [!NOTE]
> **标准边界说明**：标准 AUTOSAR `SWS_WdgM` 的 SE 打卡与状态机聚合默认运行在**本 ECU 内部**；下文所述的跨 ECU 外部监控属于**系统级扩展架构设计**（由外部监控节点/区域控制器/SBC 配合自定义心跳或监控报文实现），并非 `SWS_WdgM` 的默认内建机制。

在系统架构扩展下，可将"判定+喂狗决策"放到独立芯片上：被监控 ECU 将关键状态/打卡摘要经总线发往外部监控节点（如区域控制器/网关或主控 MCU），由外部判定后再决定是否继续向 SBC 续命或触发系统级降级。架构意义：**判定者与被判定者物理分离**，被监控 ECU 整个瘫掉，外部照样能发现并处置。代价是跨芯片传输的监控数据本身要走受保护的链路（又回到 [E2E保护](../E2E保护/01-profile与CRC.md)）。

### 5. 双平台落点（硬件层各叫什么名）

- **TC377（AURIX）**：内部 WDT（Safety WDT / CPUx WDT）采用**密码访问（Password Access）+ Time-Check**（超时与最小操作间隔保护）机制，操作需按约定密码序列修改，乱写即触发保护/报警，到期或违规经 **SMU** 集中响应（复位/中断/引脚，可配）；注意它并非经典开窗/问答式寄存器，真正满足 ASIL D 的硬件窗口 + 问答式（Challenge-Response）看门狗通常由外部 SBC（如 **TLF35584**）承担（[04 区 TC377-WDT](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/02-TC377-WDT.md)）。
- **S32K**：S32K1 的 WDOG 靠解锁序列（0xC520/0xD928）防误写、LPO 独立时钟；S32K3 升级为 **SWT（Software Watchdog Timer）**：支持窗口模式与 **Keyed Service Sequence**（基于伪随机密钥递推的服务序列，防固定魔数误喂，区别于外部 SBC 的随机出题 QA 问答），与 **FCCU**（故障集中收集响应）、**CMU**（时钟监控）联动（[04 区 S32K-WDOG](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/03-S32K-WDOG.md)）。
- 共同点：**喂狗时钟独立于系统时钟**（狗不能跟着系统时钟一起死），这是硬件选型的底线检查项。驱动层细节见 [04 区 看门狗原理](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/01-看门狗原理.md)。

### 6. 与 07 区的分工（读哪儿）

本区回答"为什么窗口/为什么问答/为什么三监督/为什么互看"；落到工程配置——SE 与 checkpoint 怎么建、Alive 容差怎么算、失效反应怎么接 EcuM/BswM——全部在 07 区：[监督实体与checkpoint](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/WdgM/01-监督实体与checkpoint.md)、[失效响应](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/WdgM/02-失效响应.md)、[WdgM 联动](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/04-WdgM联动.md)。

## 工程排障矩阵：Windowed WDT / WdgM 典型 6 类复位故障

台架联调与路试中遇到"不明原因看门狗复位"时，优先读 MCU 复位源寄存器（TC377 `SCU_RSTSTAT` / S32K3 `MC_RGM_DES`）与外部 SBC 故障状态字（TLF35584 `WWDSTAT` / `FWDSTAT` / `INITERR`），再对照下表快速定位：

| 序号 | 故障现象 | 根因定位 | 排查抓手 | 工程解决对策 |
|---|---|---|---|---|
| 1 | **高负载下偶发复位，SBC 报 Closed-Window Violation** | `T_open` 贴近理想喂狗周期，或前一次喂狗因 OS 延迟推后、下一次喂狗准时到来，导致两次实际喂狗间隔 `< CW`（喂早了） | 用示波器/逻辑分析仪抓 WDI/SPI 喂狗脉冲间隔，核对最小值 vs `CW` | 降低 `CW` 占空比（如 `CW ≤ 40%` 周期），且 Wdg 驱动用**相对上一次真实喂狗时刻**的硬件定时器触发，而非依赖抖动的 OS Task |
| 2 | **擦写 Flash / NvM 下电写盘时必然复位** | 擦写 PFlash/DFlash 期间关中断或总线停顿数十毫秒，阻塞 `WdgM_MainFunction` 或 Wdg 定时 ISR | 对比擦除单扇区最大耗时（如 TC377/S32K3 几十 ms）与当前 `FAST` 窗口上限 | 下电/刷写前由 BswM 调用 `WdgM_SetMode(SLOW)` 切宽窗口，并在 Bootloader 擦除循环中按规范单点节流喂狗 |
| 3 | **调用 `WdgM_SetMode` 切换模式瞬间触发复位** | 切模式后新旧窗口周期不匹配（如从 `SLOW` 切 `FAST` 时新 `CW` 未同步重启计数，导致下一次喂狗立即落入新闭窗） | 检查 `Wdg_SetMode` 写入 SBC 寄存器前后的状态机时序与 SPI 事务顺序 | 遵循 SBC 手册顺序：先发一次合法喂狗使窗口复位 → 在合法窗口内解锁并写入新窗口配置 → 同步调整 Wdg 定时器重装值 |
| 4 | **仿真器打断点/单步调试几秒内 MCU 反复重启** | MCU 调试暂停核时，外部 SBC（独立硬件时钟）未收到喂狗照常倒计时并拉低 `ROT` 复位引脚 | 测量 `ROT` 复位引脚周期是否精确等于 SBC `WDT` 周期 | 仅在**研发调试硬件/编译宏**下通过 SBC 调试引脚或初始化命令关闭/拉长 SBC 狗，并在量产发布门禁检查中强制校验关闭调试宏 |
| 5 | **冷启动/上电阶段偶尔进不了 `main` 就被 SBC 复位** | `StartUp` 内存清零、LBIST/MBIST 自检、时钟 PLL 锁定总耗时超过了 SBC 上电默认的首个 `INIT` 窗口（如 TLF35584 `INIT` 超时约 `600 ms`） | 示波器同时抓 `QUC 3V3` 上电沿、`ROT` 释放沿与首次 SPI 喂狗沿 | 精简 RAM 零初始化（仅清零 `.bss` 而非全 RAM）、将耗时自检移至切入 `NORMAL` 后的安全自检槽，或在上电早期插一次合法预喂狗 |
| 6 | **多外设共享 SPI 总线时偶发 SBC 问答（Q&A）超时** | Wdg 驱动与外部 EEPROM/旋变/栅驱共用同一路 SPI，高并发时 SPI 队列排队导致 Q&A 4 字节应答晚于 `OW` 关窗 | 统计 SPI 通道最大排队延迟与 DMA/ISR 优先级 | 为外部 SBC 分配独立 SPI 外设或最高 SPI Job 优先级（可抢占其他低优先级 SPI 序列），严禁与低速诊断/日志外设共用无抢占队列 |

## 易错点与陷阱

1. **窗口贴着理想周期配满**：现象——负载高峰期偶发复位，日志只有"喂狗过早"；原因——T_open 太贴近理想周期，调度抖动就成了"跑飞"；对策——窗口下限按最坏调度延迟加裕量定，喂狗统一收口单一函数，别让多处各喂各的。
2. **中断里到处喂狗**：现象——某任务死循环系统照样活；原因——喂狗点分散，任何一个活着的执行流都能续命；对策——只有 WdgM 判定全体 SE 健康后才喂（决策与执行分离），多点喂狗一律清掉。
3. **下电/刷写阶段没切监督模式**：现象——写 NvM/Flash 慢任务跑一半被复位，配置偶尔写坏；原因——正常模式的 Deadline/窗口参数不适配慢阶段；对策——按 EcuM 生命周期切换 WdgM 模式（SLOW，见 [07 区 EcuM 上下电时序](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)）。
4. **问答式的"算法/答案表"放在 RAM**：现象——RAM 被踩后狗照样被喂活；原因——challenge-response 计算依赖的数据可被失控程序篡改或碰巧匹配；对策——算法与查表常量放 Flash（`const` 只读段）/由硬件（SBC）生成 challenge，软件只做计算。
5. **SBC 互看只做正向**：现象——SBC 自身失效时 MCU 无感知，整机停在半死状态；原因——设计只考虑"MCU 坏了 SBC 兜底"，忘了反向；对策——MCU 周期读 SBC 状态标志+超时判定，双向各有安全状态定义。
6. **量产配置打开 `WdgDisableAllowed = TRUE`**：现象——评审被安全评估师一票否决；原因——允许软件切 `WDGIF_OFF_MODE` 意味着跑飞代码或恶意注入可一键禁用安全监控；对策——量产工程固定 `WdgDisableAllowed = FALSE`，仅研发台架通过受控构建宏开启。

## 面试高频题

**Q1：为什么安全相关的看门狗必须是窗口式的？**

<details>
<summary>点击展开参考答案与解析</summary>

普通看门狗只判"喂晚了"（卡死），判不出"喂早了"——程序跑飞后高速乱转完全可能提前撞进喂狗代码，狗反而喂得更准时。窗口式规定必须在 `[T_open, T_close]` 内喂：早于开窗说明节奏异常（跑飞/提前跳转），立即复位；晚于关窗才复位。窗口把监控对象从"活着"收紧为"以正常节奏活着"。

</details>

**Q2：问答式（Challenge-Response）喂狗解决什么问题？**

<details>
<summary>点击展开参考答案与解析</summary>

固定魔数喂狗挡不住两类情况：跑飞程序碰巧跳到喂狗代码、喂狗调用散落多处谁都能喂。问答式由外部看门狗/SBC（如 TLF35584、FS85）每次出随机题，软件按约定算法算出答案——答案依赖题目且只有正确流程算得出，答错立即复位，天然消灭多点喂狗。片上类似防误喂思路还有 S32K3 SWT 的 Keyed Service Sequence（密钥递推服务序列）与 TC377 内部 WDT 的密码+Time-Check 保护。

</details>

**Q3：`WdgMExpiredSupervisionCycleTol` 有什么用？是不是必须配成 0？**

<details>
<summary>点击展开参考答案与解析</summary>

它规定全局状态进入 `EXPIRED` 后、转入 `STOPPED`（停喂狗/复位）前宽限多少个 `WdgM_MainFunction` 周期。不必一刀切配 0：配 `1～2` 个周期能让安全关断钩子完成温和断扭矩、记录 DEM 冻结帧与 NVM 关键故障快照，方便售后复现；前提是总响应时间 `T_detect + ExpiredTol × T_WdgM + T_WDT_Timeout + T_SafeState` 必须严格小于 FTTI。若 FTTI 极紧则配 0 并开启 `WdgMImmediateReset`。

</details>

**Q4：WdgM 的三种监督分别抓什么故障？**

<details>
<summary>点击展开参考答案与解析</summary>

Alive 查监督周期内 checkpoint 到达次数（太少=任务停转，太多=风暴），适合周期任务；Deadline 查两个 checkpoint 之间的时长（太慢=阻塞，太快=跳过了工作），适合初始化等阶段流程；Logical 查 checkpoint 到达顺序是否符合预定义合法转移图（跳步/回跳=控制流跑偏），适合有分支的状态机。注意在 `SWS_WdgM` 中，只有 Alive 有 `FAILED` 防抖态，Deadline 和 Logical 违规会直接进入 `EXPIRED`。

</details>

**Q5：为什么外部 SBC 看门狗比 MCU 内部看门狗更可靠？两者如何配合？**

<details>
<summary>点击展开参考答案与解析</summary>

内部狗与被监控对象共生死——时钟/电源/内核整体失效时内部狗可能一起哑。SBC 独立供电独立时钟，MCU 失控时能复位它甚至直接通过 `SS1/SS2` 切断安全负载供电，构成异构冗余。配合是双向的：SBC 用窗口+问答监督 MCU（正向），MCU 周期读 SBC 状态做反向监督，任一方单独失效另一方都能把系统推进安全状态。

</details>

## 延伸

- [07 区 监督实体与checkpoint](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/WdgM/01-监督实体与checkpoint.md)：三监督的 SE/checkpoint 建模与参数直觉（本区的配置续集）；
- [07 区 WdgM 失效响应](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/WdgM/02-失效响应.md)：违规后本地/全局状态机与失效反应；
- [04 区 看门狗原理](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/01-看门狗原理.md)、[TC377-WDT](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/02-TC377-WDT.md)、[S32K-WDOG](../../../04-MCAL与外设驱动/2-L2进阶/Wdg/03-S32K-WDOG.md)：硬件狗机制与双平台驱动层；
- [02 区 Lockstep 安全机制](../../../02-芯片与体系结构/3-L3高级/TriCore架构/05-Lockstep安全机制.md)：与"互相看"同哲学的硬件层实现，对照理解异构 vs 同构冗余；
- [E2E保护](../E2E保护/01-profile与CRC.md)：外部 WdgM 的打卡数据走总线时，链路完整性靠它兜底。
