# 02-上下电时序

> 一句话定位：把"上电到 RUN"和"RUN 到断电/睡眠"两段序列背下来——上电五步（`EcuM_Init` → `StartOS` → Startup II（阶段二初始化）→ 唤醒检查 → 交棒 BswM），下电三目标（`RESET / SLEEP / OFF`），再对照 Vector MICROSAR Flexible EcuM + ESH 七态实战图，排障时序问题就有了清晰坐标系。
> 等级：L2 ｜ 前置：[01-flex-vs-fixed](01-EcuM-flex-vs-fixed.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 上电复位后，芯片看门狗（MCU 内置 WDT 或外置 SBC 如 TLF35584）就已经开始滴答倒计时了，但此时 OS 还没启动、中断和 `NvM` 都跑不起来；下电时，DFlash 还没刷完不能直接断电源芯片，半路突然来了 CAN 唤醒脉冲也不能直接睡死丢帧。
> **所以 `EcuM` 干的活就是"把上电和下电切两段、把机制与策略分离"**：上电拆成 `StartOS` 前保命用的 **阶段一（`EcuM_Init`）** 和 `StartOS` 后干重活的 **阶段二（`EcuM_StartupTwo`）**；下电先过 **`GO_OFF_ONE`** 关 BSW/查唤醒竞争，再 `ShutdownOS()` 进 **`GO_OFF_TWO`** 断电或复位；而保留 RAM 的 **`SLEEP`** 则压根不关 OS，只冻结调度让 CPU 原地停机待命！

---

## 一、先建硬件与状态机直觉：通用 AUTOSAR SWS 架构视角（Fixed / Flex）

> 先掌握 AUTOSAR `SWS_ECUStateManager` 定义的通用骨架（Fixed 状态机与 Flex 核心时序），下一节再切换到 Vector MICROSAR（Flexible EcuM + ESH 七态 + SBC）的项目实战图谱，避免把标准规范和具体厂商模板混为一谈。

### 1. 上电为什么要切成"阶段一"和"Startup II"？（五步上电骨架）

![上电时序：从复位到 RUN（SWS EcuM 通用骨架参考）](../_assets/svg/系统服务栈-EcuM-02-上下电时序-01.svg)

记住五个里程碑：**复位入口 → `EcuM_Init`（阶段一）→ `StartOS`（OS 接管）→ Startup II（`EcuM_StartupTwo` / `NvM_ReadAll` / 各栈初始化）→ 唤醒校验后进 RUN 交棒 `BswM`**。为什么不能一把全部初始化完再起 OS？

| 启动阶段 | 执行上下文 | 允许放入的初始化内容 | 硬件物理与实时约束 |
|---|---|---|---|
| **阶段一（Startup I）** | `StartOS()` 之前，单核裸跑、**无 OS 调度与中断服务** | `DriverInitListZero` / `One`：仅放活命必需件——`Mcu` 时钟与锁相环、`Port`/`Dio` 关键引脚、`Wdg` 初始化 | **必须极短**！看门狗已开始计数但周期喂狗任务还没启动，塞慢操作必复位重启 |
| **阶段二（Startup II）** | `StartOS()` 之后，在 `InitTask` / `Default_Init_Task` 中跑 | `EcuM_StartupTwo()` → `BswM_Init`、`NvM_ReadAll()`、通信栈/诊断栈（`Com`/`CanIf`/`Dcm`/`Dem`）初始化 | **需要 OS 节拍、调度与中断支持**（`Fee`/`Fls` 读写与多核握手均耗时且依赖异步任务） |

### 2. 下电三目标与 `ShutdownOS` 红线（`EcuM_ShutdownTargetType`）

按 `AUTOSAR_SWS_ECUStateManager`，标准下电三目标是 **`RESET / SLEEP / OFF`**（注：规范中**不存在 `HIBERNATE`** 下电目标；部分芯片手册中称深度掉电态为 Hibernate，在 AUTOSAR EcuM 语义下统一映射到 `OFF`）：

| 目标（Target） | 语义与 RAM 状态 | 关键执行路径与收尾动作 | 典型应用场景 |
|---|---|---|---|
| **`RESET`** | 复位重启（冷/热复位） | `EcuM_GoDown` → `ShutdownOS()` → `ShutdownHook` → `EcuM_Shutdown` → `EcuM_AL_Reset` / `Mcu_PerformReset` | 软复位、刷写跳 Boot、下电窗口检测到唤醒竞争改走复位 |
| **`SLEEP`** | 浅/深睡眠（**RAM 保持**，唤醒原地续跑） | `EcuM_GoHalt` / `EcuM_GoPoll` → **锁调度/关中断（严禁调 `ShutdownOS`）** → `Mcu_SetMode(低功耗)` + 开唤醒源；唤醒后原地恢复继续跑 | KL15 OFF 后低功耗待机、要求数十毫秒内快速唤醒恢复总线 |
| **`OFF`** | 关机断电（**RAM 不保持**，下次上电冷启动） | `EcuM_GoDown` → `ShutdownOS()` → `ShutdownHook` → `EcuM_Shutdown` → `EcuM_AL_SwitchOff`（关 SBC / 切断外围供电） | 长时间停车彻底断电（整车主流下电目标） |

![GO_SLEEP 序列（EcuM_GoHalt / GoPoll）：严禁调用 ShutdownOS](../_assets/svg/系统服务栈-EcuM-02-上下电时序-02.svg)

> [!CAUTION]
> **红线铁律：`SLEEP` 路径绝不可调用 `ShutdownOS()`！**
> 只有目标为 **`OFF` / `RESET`** 的 `EcuM_GoDown` 路径才会调用 `ShutdownOS()` 彻底终止操作系统；**`SLEEP` 路径（`EcuM_GoHalt` / `EcuM_GoPoll`）严禁调用 `ShutdownOS()`**，否则 OS 上下文永久销毁、唤醒后无法恢复现场！`SLEEP` 仅通过锁调度/关中断 + `Mcu_SetMode` 挂起 CPU，待有效唤醒触发后在原现场恢复调度续跑。

### 3. EcuM Fixed 状态机全景与 `BswM` 交接边界

![EcuM Fixed 状态机（AUTOSAR SWS 核心状态）](../_assets/svg/系统服务栈-EcuM-02-上下电时序-03.svg)

在 **EcuM 与 BswM 的分工** 上，记住两个方向、两个接口，绝不混淆：
- **上电交接（指示）**：EcuM 完成启动进 RUN → 模式指示给 `BswM` → `BswM` 首轮仲裁（起不起总线、开不开通信组、放不放行应用全由规则决定）；
- **下电交接（请求）**：`BswM` 汇总网络管理（NM）、KL15 与诊断保持条件裁决"该睡/该关机了" → 撤销 RUN 请求（Fixed）或直接调度 `EcuM_GoDown` / `EcuM_GoHalt`（Flex）→ `EcuM` 执行机制序列（停 OS/断电或进 MCU 低功耗）。
一句话：**`EcuM` 汇报状态、执行机制动作；`BswM` 发号施令做策略仲裁**（详见 [BswM/01-模式仲裁](04-BswM-模式仲裁.md)）。

---

## 二、工程实战视角：Vector MICROSAR（Flexible EcuM + ESH 七态 + SBC）

> [!NOTE]
> **厂商限定说明**：本节 10 张实战项目图来自 **TC377 + Vector MICROSAR（Flexible EcuM + BswM ESH 模板 + TLF35584 SBC）** 量产工程。其中 **ESH（ECU State Handling）七态模型** 是 Vector DaVinci BswM 提供的专有状态机模板，用以替代传统 EcuM Fixed 内置状态机；其他厂商工具链（如 EB tresos）在 Flex 模式下也会由 `BswM` 自定义类似规则，但状态名与细节不同。

### 1. 上电与 Startup II 初始化链（Flex + ESH）

在 Vector MICROSAR Flexible EcuM 工程中，上电按 `POR/BMHD → startup → EcuM_Init(DriverInitListZero/One) → StartOS → Default_Init_Task → EcuM_StartupTwo → BswM_Init(INIT_AL_Initialize) → Rte_Start` 推进，各 BSW 模块（`WdgM`/`CanTrcv`/`Can`/`CanIf`/`Com`/`CanSM`/`CanNm`/`NvM_ReadAll`/`ComM`/`Dcm`/`Dem`）均挂在 `BswM_Init` 尾部 ActionList 内按序初始化：

![启动流程](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch01-10.svg)

> 图（Vector MICROSAR 工程示例）：TC377 工程从硬件复位经 BMHD、`EcuM_Init`、`InitTask` 到 `BswM_Init` 尾部模块初始化清单及应用任务首跑全链（来源：[《AutoSAR CP开发学习资料》第1章](../../22-项目实战/03-AUTOSAR-CP项目手册/01-AUTOSAR架构与工程搭建.md)）

![Startup Sequence：从 InitTask 到 RUN 的初始化链](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-4.svg)

> 图（Vector MICROSAR 工程示例）：Flexible EcuM 形态下 `Default_Init_Task` 经 `EcuM_StartupTwo`、`BswM_Init`（含主/从分区同步与 `NvM_ReadAll`）至 `ECUM_STATE_RUN` 的精细初始化时序（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

### 2. BswM ESH 七态模型与全生命周期交接

在 Vector MICROSAR Flexible EcuM 工程中，整车上下电策略由 BswM 的 **ESH 七态** 承担：`ESH_INIT → ESH_WAKEUP → ESH_RUN → ESH_POST_RUN → ESH_PREP_SHUTDOWN → ESH_WAIT_FOR_NVM → ESH_SHUTDOWN`，并包含 `POST_RUN → RUN`、`WAIT_FOR_NVM → WAKEUP` 两条唤醒反悔回边：

![ESH 状态迁移](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-2.svg)

> 图（Vector MICROSAR BswM ESH 专有模板）：Flexible EcuM 下 ESH 七态整车上下电状态迁移全图，展示主干推进、两条可反悔回边及 WAKEUP 超时绕行规则（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![ESH 状态周期时序图](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-3.svg)

> 图（Vector MICROSAR 工程示例）：按 ESH / BswM / EcuM / ComM-Nm-NvM 四列全景展开的完整生命周期时序与状态交接点（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

### 3. 下电唤醒竞争与终位 Callout 链路（`GO_OFF_ONE` → `GO_OFF_TWO`）

同一个唤醒事件（KL15 本地唤醒或 NM 被动唤醒）落在 ESH 的 `RUN / POST_RUN / PREP_SHUTDOWN / WAIT_FOR_NVM / SHUTDOWN` 五个阶段时结局迥异——`PREP_SHUTDOWN` 是只等模式回写的单向门（事件攒到 `WAIT_FOR_NVM` 再取消 `NvM_WriteAll` 回 `WAKEUP`），而进入 `SHUTDOWN` 后只能靠 `EcuM_GoDown` 检测 Pending Wakeups 并改写 Target 为 `RESET` 走复位，防止刚切完断电指令又错过刚刚进门的唤醒报文：

![同一唤醒事件落在不同状态的结局](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-7.svg)

> 图（Vector MICROSAR ESH 实战）：KL15 与 NM 唤醒事件落在 ESH 五个状态下的仲裁反应与最终落点对照（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

下电由 `EcuM_GoDown` 置 **`GO_OFF_ONE`** 起步，经 `EcuM_OnGoOffOne` 与 `BswM_Deinit`/`SchM_Deinit`、最后检查 Pending Wakeups 后调用 `ShutdownOS`（不返回），由 OS `ShutdownHook` 进入 `EcuM_Shutdown`（**`GO_OFF_TWO`**）分流至终位 Callout `EcuM_AL_Reset` 或 `EcuM_AL_SwitchOff`（两者按契约均不得返回）：

![Shutdown Sequence：GO_OFF_ONE 到终位 Callout](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-5.svg)

> 图（Vector MICROSAR 工程示例）：Flexible EcuM 从 `EcuM_GoDown`（`GO_OFF_ONE`）经 `ShutdownOS`、`ShutdownHook` 到 `GO_OFF_TWO` 终位 Callout 的完整下电链路（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![Shutdown Target 与终位分流](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-9.svg)

> 图（Vector MICROSAR 工程示例）：`EcuM_GoDown` 在关闭 OS 前若检测到 `COMBINEDWAKEUPS != NONE`，会将下电目标从 `OFF` 改写为 `RESET`（带 `ECUM_RESET_WAKEUP`）走复位重启以防丢帧睡死（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

### 4. `EcuM_AL_SwitchOff` 中的 SBC 两步断电实战（TLF35584）

在 Vector SBC 驱动配 Infineon TLF35584 场景下，`Sbc_SetMode(STANDBY)` 仅切辅助轨、芯片仍为 `NORMAL` 且 VUC 持续供电，而驱动的 `CanSetMode` 真值表又禁止 `NORMAL → SLEEP` 跨级跳转，因此在收发器切 `SLEEP` 后必须连续调用 `Sbc_SetMode(STANDBY)` 再 `Sbc_SetMode(SLEEP)` 才能真正切断 VUC 供电：

![下电修复：两步连调的最小改法](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch13-1.svg)

> 图（Vector SBC + TLF35584 工程示例）：`EcuM_AL_SwitchOff` 内 `Sbc_SetMode(STANDBY→SLEEP)` 两步连调最小改法、三条调用纪律与 DaVinci 辅助轨配置（来源：[《AutoSAR CP开发学习资料》第13章](../../22-项目实战/03-AUTOSAR-CP项目手册/13-SBC应用设计.md)）

![完整下电时序（五步）](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch13-2.svg)

> 图（Vector SBC + TLF35584 工程示例）：从 BswM 关机请求经收发器切 Sleep、SBC 两步切态到 `while(1)` 等 VUC 掉零的五步完整下电时序（来源：[《AutoSAR CP开发学习资料》第13章](../../22-项目实战/03-AUTOSAR-CP项目手册/13-SBC应用设计.md)）

---

## 三、RUN 请求保持与标准配置参数速查表

**RUN 请求保持与排障坐标系**：在 EcuM Fixed 中，RUN 由多方经 `EcuM_RequestRUN` / `EcuM_ReleaseRUN` 维护请求计数（`>0` 留在 RUN，归零降 `POST_RUN`）；在 EcuM Flex 中，同样由 `BswM` 汇总 `ComM` 通信请求、本地 KL15、诊断/标定等保持条件做仲裁。排障"下不了电"时先查卡在哪一态——卡 `POST_RUN` / `WAIT_FOR_NVM` = 还有模块没收尾（如 `NvM_WriteAll` 未完）；卡 `SHUTDOWN` 前 = 某总线未进 `NO_COM`；反复重启 = 目标配成 `RESET` 或下电窗口被唤醒源打断改写为 `RESET`。

| 配置项（AUTOSAR SWS_EcuM） | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `EcuMDriverInitListZero` / `One` | 阶段一（`StartOS` 前）驱动初始化列表 | `Mcu`/时钟 → `Port`/`Dio` → `Wdg` | 顺序错：先开 Wdg 后配时钟，或塞入慢初始化导致喂不上狗 |
| `EcuMDriverInitListTwo` / `Three`（Fixed）；Flex 由 `BswM_Init` ActionList 编排 | Startup II 后的 BSW 栈与 `NvM_ReadAll` 初始化 | 只在启动期同步读必要 NvM 块 | 全量块强等读取：上电到首帧 CAN 超整车时限 |
| `EcuMSleepMode`（含 `McuModeRef`、`WakeupSourceMask`） | `SLEEP` 目标对应的 MCU 低功耗档位与允许唤醒源掩码 | 按 MCU 档位配置并勾选有效唤醒源 | 漏勾唤醒源掩码→进入 `SLEEP` 后彻底睡死 |
| `EcuMWakeupSource`（含 `EcuMValidationTimeout`，见 03 篇） | 唤醒源定义、轮询/中断与校验超时 | CAN `500 ms～2 s`，本地硬线可短配 | `SLEEP` 前未使能或校验超时过短→丢真唤醒 |
| `EcuMDefaultShutdownTarget` | 默认下电目标（`ECUM_STATE_OFF` / `SLEEP` / `RESET`） | `OFF`（断电）或 `SLEEP`（保持 RAM） | 目标错配 `RESET` 但业务想下电：整机无限重启 |
| `EcuMMainFunctionPeriod` | `EcuM_MainFunction` 调度周期 | `10～20 ms` | 周期过长→唤醒校验超时与状态推进粒度太粗 |
| `EcuMGoDownAllowedUsers`（Flex） | 允许调用 `EcuM_GoDown` 触发下电的合法调用者列表 | 授权给 `BswM` | 调用者未登记→`EcuM_GoDown` 直接被拒绝 |

---

## 四、四步渐进式实战代码（从卡死踩坑到终位 Callout 兜底）

按"**① 三类致命反面教材 → ② 上电两阶段分界骨架 → ③ 下电两阶段 `GO_OFF_ONE` / `GO_OFF_TWO` 联动 → ④ 终位 Callout 两步断电与永不返回契约**"四步对比：

```c
#include "EcuM.h"
#include "BswM.h"
#include "NvM.h"
#include "Mcu.h"

/* ============================================================================
 * 第 1 步（反面教材）：三类高发上下电事故写法
 * ============================================================================ */
void EcuM_AL_DriverInitOne_Bad(void)
{
    Mcu_Init(&Mcu_Config);
    Wdg_Init(&Wdg_Config);
    /* 错 1：StartOS 还没跑就在阶段一调 NvM_ReadAll() + 死等！
     * 既没有 OS/MainFunction 周期调度推进底层，又会瞬间撑爆刚打开的看门狗窗口！ */
    NvM_ReadAll();
}

void EcuM_AL_Reset_Bad(EcuM_ResetType resetMode)
{
    /* 错 2：留成空桩或只做个标记就 return！
     * 函数一旦返回到 EcuM_Shutdown() 再退回 OS ShutdownHook，直接触发 Os_PanicHook 死机！ */
    (void)resetMode;
}

/* ============================================================================
 * 第 2 步（上电两阶段合拍骨架）：阶段一保命，Startup II 干重活
 * ============================================================================ */
int main(void)
{
    /* 2.1 执行 DriverInitListZero/One（MCU/时钟/基础 IO/Wdg），随后内部调用 StartOS(AppMode) */
    EcuM_Init();
    return 0; /* 正常情况下 StartOS 不返回 */
}

TASK(Default_Init_Task)
{
    /* 2.2 进入 Startup II：内部初始化 Os-dependent BSW 与各栈，并拉起 BswM_Init() */
    EcuM_StartupTwo();

    /* 2.3 BswM_Init 尾部 ActionList 按序完成 NvM_ReadAll、ComM/CanSM/Dcm 初始化并启动 RTE */
    (void)TerminateTask();
}

/* ============================================================================
 * 第 3 步（下电两阶段触发）：BswM 裁决发起 GO_OFF_ONE，ShutdownHook 进 GO_OFF_TWO
 * ============================================================================ */
void BswM_Action_TriggerPowerOff(void)
{
    /* 3.1 选定下电目标为 OFF（由 EcuMGoDownAllowedUsers 授权的 BswM 调用） */
    (void)EcuM_SelectShutdownTarget(ECUM_STATE_OFF, 0u);

    /* 3.2 进入 GO_OFF_ONE：
     *     EcuM_OnGoOffOne() -> BswM_Deinit() / SchM_Deinit() -> 检查 COMBINEDWAKEUPS：
     *     若此时突发唤醒，EcuM 自动改写目标为 RESET，再调 ShutdownOS(E_OK)！ */
    (void)EcuM_GoDown(ECUM_USER_BSWM);
}

void ShutdownHook(StatusType Error)
{
    (void)Error;
    /* 3.3 进入 GO_OFF_TWO：保存 LastShutdownTarget 并分流至 AL_Reset 或 AL_SwitchOff；
     *     注意：此处 OS 已停止调度，严禁调用 ActivateTask / SetEvent 等任何任务类 API！ */
    EcuM_Shutdown();
}

/* ============================================================================
 * 第 4 步（终位 Callout 合规实现）：TLF35584 两步断电 + 永不返回兜底（参照 ch13-1/ch06-5）
 * ============================================================================ */
void EcuM_AL_SwitchOff(void)
{
    /* 4.1 确认收发器均已切入 SLEEP 并清理外设负载 */
    /* CanTrcv_SetOpMode(..., CANTRCV_TRCVMODE_SLEEP); */

    /* 4.2 Vector SBC + TLF35584 必须两步连调：
     *     第一步切辅助轨（芯片仍 NORMAL，VUC 继续供电），让驱动状态机进入 STANDBY */
    (void)Sbc_SetMode(SBC_SBC_ID_0, SBC_SYS_MODE_STANDBY);
    /*     第二步从 STANDBY 切 SLEEP 才被 CanSetMode 放行，真正切断 VUC 与全轨供电 */
    (void)Sbc_SetMode(SBC_SBC_ID_0, SBC_SYS_MODE_SLEEP);

    /* 4.3 契约铁律：严禁再访问 SBC（含 Sbc_GetStatus，SPI 已死）且绝对不允许函数返回！
     *     原地死循环等待 VUC 掉零断电（若极端下电竞争未能断电，可设超时兜底走复位） */
    for (;;) {
        /* wait for power rail drop */
    }
}

void EcuM_AL_Reset(EcuM_ResetType resetMode)
{
    (void)resetMode;
    Mcu_PerformReset();

    /* 契约兜底：复位发出到芯片硬件重启之间有微小延时，绝对不可返回到 ShutdownHook！ */
    for (;;) {
        /* wait for MCU reset */
    }
}
```

> [!WARNING]
> **工程实战中两个极其隐蔽的下电死机/假活坑**：
> 1. **`EcuM_AL_SwitchOff` 漏调两步或未清唤醒源导致返回 `Os_PanicHook`**：如果 `AL_Reset` 留成空桩，或 `AL_SwitchOff` 仅发了 `STANDBY` 没切 `SLEEP` 就退出函数，OS 会在 `ShutdownHook` 返回后无条件触发 `Os_PanicHook` 卡死（详见下方压测复盘图 `ch06-135.svg`）！
> 2. **下电前忘切 `WdgM` 模式或停喂外置看门狗**：下电慢流程（等待 `NvM_WriteAll`）期间把喂狗任务停早了或模式没切换，会被看门狗咬复位当成故障报。下电序列必须与 `WdgM` 状态同步切换（见 [WdgM/02-失效响应](07-WdgM-失效响应.md)）。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 阶段一塞慢初始化** | `NvM_ReadAll`/外设长活拖在 `StartOS` 前，看门狗窗口内没人喂→无限复位循环 | 阶段一只留"活命必需件"（`Mcu`/时钟/基础 IO/`Wdg`），其余放 `Startup II` |
| **2. 上电到首帧 CAN 超时** | `NvM_ReadAll` 块太多或强等全量读取，突破整车厂上电 X ms 发首帧指标 | 启动期只读通信与安防必选块，其余非关键块按需懒加载 |
| **3. RUN 保持条件泄漏** | 诊断会话、ComM 用户或应用某处 RUN 请求没撤销，ECU "假活"耗光蓄电池 | 下电卡 `POST_RUN` 先核查 `ComM` 通道状态与全部 RUN 持有者列表 |
| **4. 下电目标错配** | 本想 `OFF` 或 `SLEEP` 却错配成 `RESET`，现象是断 KL15 后 ECU 无限重启 | 核对 `EcuMDefaultShutdownTarget` 与 `BswM` 最终写入的目标参数 |
| **5. `SLEEP` 误调 `ShutdownOS` 或 Hook 越权** | `SLEEP` 调了 `ShutdownOS` 导致唤醒丢 OS 现场；或 `ShutdownHook` 里调任务 API 报 `E_OS_CALLEVEL` | `SLEEP` 只用 `GoHalt`/`GoPoll`；`ShutdownHook` 内仅做无任务调度副作用的收尾（见 [Os/04-Hook](../02-OS与调度管理/04-OS-Hook.md)） |
| **6. 终位 Callout 返回引爆 `Os_PanicHook`** | 下电窗口唤醒竞争命中 `AL_Reset` 空桩，或 `AL_SwitchOff` 断电失败后函数直接返回 | 两终位 Callout 尾部必须加 `for(;;){}` 兜底且做好 TLF35584 两步断电与重试复位防线 |

![Ford 域控压测卡死：两条终位路径都回到了 ShutdownHook](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-135.svg)

> 图（Vector MICROSAR 压测复盘）：下电窗口唤醒竞争命中 `AL_Reset` 空桩或 `AL_SwitchOff` 断电失败返回，经 `ShutdownHook` 触发 OS Panic 的证据链与三层对策（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：请完整描述 AUTOSAR ECU 从上电复位到进入 `RUN` 状态的核心时序，以及阶段一和 Startup II 的划分原则。**

<details>
<summary>点击展开参考答案与解析</summary>

完整五步骨架：**硬件复位 → 入口初始化 → `EcuM_Init`（阶段一 `DriverInitListZero/One`）→ `StartOS`（执行 `StartupHook` 与 Autostart 任务）→ Startup II（`InitTask` 调 `EcuM_StartupTwo`，在 Flex 下经 `BswM_Init` 编排 `NvM_ReadAll` 与各 BSW 栈初始化）→ 唤醒源有效性检查 → 进 `RUN` 交棒 `BswM` 首轮仲裁**。

**划分原则**：阶段一处于 `StartOS` 之前，没有 OS 调度与中断支持且硬件看门狗已开始计时，因此**只放保命必需件**（`Mcu` 时钟、基本 `Port/Dio`、`Wdg` 配置）；凡是耗时较长或依赖任务调度/中断推进的模块（`NvM_ReadAll`、`Can`/`Com`/`Dcm`），必须放到 OS 跑起来后的 **Startup II**。

</details>

**Q2：AUTOSAR SWS 定义的下电三目标 `RESET / SLEEP / OFF` 有何本质区别？`SLEEP` 会调用 `ShutdownOS()` 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`RESET`**：走 `EcuM_GoDown` → `ShutdownOS()` → `ShutdownHook` → `EcuM_Shutdown` → `EcuM_AL_Reset()`（触发 `Mcu_PerformReset()` 复位重启）；
- **`OFF`**：走 `EcuM_GoDown` → `ShutdownOS()` → `ShutdownHook` → `EcuM_Shutdown` → `EcuM_AL_SwitchOff()`（关外设与 SBC 电源，RAM 不保持，下次上电冷启动；注：SWS 中无 `HIBERNATE` 目标，芯片深度掉电均映射为 `OFF`）；
- **`SLEEP`**：走 `EcuM_GoHalt` / `EcuM_GoPoll` 保持 RAM 进 MCU 低功耗待机，**严禁调用 `ShutdownOS()`**！它仅锁调度器/关中断并调 `Mcu_SetMode` 挂起 CPU，待唤醒源触发后在原现场直接恢复调度与任务上下文继续运行。

</details>

**Q3：`EcuM` 和 `BswM` 在上下电生命周期中是如何分工配合的？**

<details>
<summary>点击展开参考答案与解析</summary>

核心分工原则：**`EcuM` 管硬件状态机制与执行、`BswM` 管整车策略仲裁**：
- **上电阶段**：`EcuM` 负责跑完硬件启动骨架（`EcuM_Init` → `StartOS` → `EcuM_StartupTwo`），在 Flex 模式下初始化 `BswM` 并上报当前模式指示，由 `BswM` 执行首轮规则仲裁开启通信与业务；
- **下电阶段**：`BswM` 综合评估 `ComM` 通信状态、KL15 硬线、诊断会话与 `NvM_WriteAll` 完成情况，裁决下电时机后撤销 RUN 请求（Fixed）或直接调用 `EcuM_GoDown`/`EcuM_GoHalt`（Flex），交由 `EcuM` 执行实际的关 OS、断电或低功耗休眠序列。

</details>

**Q4：为什么 `RUN` 状态设计成"请求驱动（多方保持）"？下不了电时如何快速定位卡点？**

<details>
<summary>点击展开参考答案与解析</summary>

因为一辆车上同时有多方模块依赖系统保持供电——比如 `ComM`（总线 NM 仍在通信）、`Dcm`（正在诊断刷写）、本地 KL15 硬线或应用算法（电机散热风扇延时）。只有采用"请求计数 / 多方仲裁"机制，**所有保持请求全部释放后才允许离开 RUN**，才能从架构上杜绝单方误判把正在写 Flash 或正在诊断的业务强行断电。

**排障坐标系**：卡 `POST_RUN`/`WAIT_FOR_NVM` 多为 `NvM_WriteAll` 或模块收尾未完；卡进不了 `POST_RUN` 重点查是谁还捏着 RUN 请求或 `ComM` 未归 `NO_COM`；断电变无限重启则检查 `EcuMDefaultShutdownTarget` 是否误配为 `RESET`，或下电窗口是否触发了唤醒竞争改写了目标。

</details>

**Q5：为什么 Vector MICROSAR 下 `EcuM_GoDown` 必须在 `ShutdownOS()` 前检查 Pending Wakeups？`EcuM_AL_SwitchOff` 为什么不能返回？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **防丢唤醒睡死**：如果软件已一路走到下电终点准备调 `ShutdownOS()` 关电源芯片，此时总线或硬线刚好进来一个有效唤醒事件（`COMBINEDWAKEUPS != NONE`），如果强行执行 `OFF` 断电就会吞掉这次唤醒导致车辆无响应。因此 `EcuM_GoDown` 在关闭 OS 前最后检查 Pending Wakeups，一旦发现竞争立即把下电目标从 `OFF` 改写为 **`RESET`**（带 `ECUM_RESET_WAKEUP`），让 MCU 干净重启响应唤醒。
2. **终位 Callout 契约铁律**：进入 `ShutdownOS() → ShutdownHook → EcuM_Shutdown() (GO_OFF_TWO)` 时，OS 内核与调度栈已经处于销毁停机状态，**没有可返回继续运行的任务环境**。按规范 `EcuM_AL_Reset` 与 `EcuM_AL_SwitchOff` 均不得返回，尾部必须用 `for(;;){}` 等死循环兜底等待复位或掉电——一旦不小心返回回退到 `ShutdownHook` 出口，OS 会直接触发 `Os_PanicHook` 永久卡死。

</details>

---

## 七、延伸

- [01-flex-vs-fixed](01-EcuM-flex-vs-fixed.md)：状态机主人是谁的骨架差异；
- [03-唤醒源](03-EcuM-唤醒源.md)：`SLEEP` 之后的故事与假醒处理；
- [BswM 模式仲裁](04-BswM-模式仲裁.md)：交棒后的策略世界；
- [Hook](../02-OS与调度管理/04-OS-Hook.md)：`StartupHook` / `ShutdownHook` 在序列中的位置；
- [04-WdgM联动](../../05-MCAL与外设驱动/08-Wdg/04-WdgM联动.md)：上下电各阶段的喂狗节奏。
