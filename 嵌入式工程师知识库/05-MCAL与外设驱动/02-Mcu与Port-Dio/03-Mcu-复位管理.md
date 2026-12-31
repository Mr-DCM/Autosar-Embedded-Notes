# 03-复位管理

> 一句话定位：复位不是"重新开机"一个词，而是十来种入口不同的硬件行为——读对上次复位的原因（软件复位还是看门狗咬的），EcuM/诊断/售后才知道该走哪条路；必要时再由软件主动触发一次受控复位。
> 等级：L2 ｜ 前置：[01-时钟初始化](01-Mcu-时钟初始化.md)

## 原理

### 复位类型速查（通用概念）

| 通用类型 | 触发者 | 典型场景 | 复位后 RAM |
|---|---|---|---|
| 上电复位 POR | 电源监测 | KL30 上电、电压跌落 | 不保证 |
| 外部复位引脚 | ESR/PORST 引脚 | 板级复位按钮、电源管理芯片拉低 | 通常保留 |
| 看门狗复位 | WDT 超时 | 程序跑飞/喂狗逻辑死锁 | 通常保留 |
| 软件复位 | 代码主动请求（Mcu_PerformReset / 芯片复位寄存器） | 刷写后重启、故障恢复策略 | 通常保留 |
| 调试复位 | 调试器 | 下载、重启调试 | 取决于工具 |
| 应用/核级复位（部分芯片区分） | 仅复位应用域/单核 | 模块级故障恢复 | 保留范围更大 |

完整链路见 02 区 [04-复位启动初识](../../02-芯片与体系结构/00-入门导读/04-复位启动初识-第一条指令从哪来.md)。

### 复位原因的生命周期

![复位原因的读取与消费（软件视角）](../_assets/svg/Mcu模块-03-复位管理-01.svg)

要点：**复位原因标志是"一次性情报"**——不少平台的标志位读后清除或需要显式清除，必须在启动早期由一个owner 读走保存（如 EcuM），后面谁想用都去问它，避免重复读取拿到已清的状态。

> [!IMPORTANT]
> **“唯一 Owner 早期抢救”原则**：部分平台 MCAL 的 `Mcu_Init` 或清复位标志逻辑会重置硬件复位寄存器。务必在 `EcuM` 启动最早阶段只由一处统一读取 `Mcu_GetResetReason()` 与 `Mcu_GetResetRawValue()` 并缓存至全局变量，供后续 `BswM`/`Dem`/`Dcm` 复用，切忌各模块各自反复调用。

### 复位原因有什么用

- **EcuM**：区分冷/热启动，决定走完整初始化还是快速唤醒路径；
- **诊断/售后**：车厂常用厂商自定义 DID（多落在 0xF180～0xF1FF 段）读"上次复位原因+复位计数"，现场车"夜里自己重启了"就是靠它定位的（看门狗复位多≠偶发软件问题，就是跑飞实锤）；
- **安全机制**：看门狗/时钟失效复位次数超阈值，可触发降级模式（见 [Wdg](../08-Wdg/README.md)）。

### "复位后要不要重配时钟？"

判断依据只有一条：**这次复位有没有波及时钟域、启动软件有没有重跑**。

- 波及 CCU/SCG 的系统级复位：时钟回默认（PLL 关/默认源），必须重新走 [01-时钟初始化](01-Mcu-时钟初始化.md) 的流程——好在正常工程里这就是启动路径的一部分；
- 仅内核/应用域复位：时钟域没动，理论上仍在跑目标频率，但要确认启动代码有没有"顺手"重配一遍（重配也无害，前提是外设跟着重新初始化）；
- **真正的坑在 bootloader→App 跳转**：App 入口若不再跑时钟初始化，而 bootloader 又改过时钟，App 里的外设参数全错。对策：跳转前把时钟恢复默认，或 App 里老老实实重新配。

> [!WARNING]
> **Bootloader → App 软跳转的时钟与复位状态暗坑**：若 Bootloader 已启用 PLL 并改了时钟树后直接软跳转 App，而 App 的 `Mcu_InitClock` 假定芯片处于默认低频时钟且未先切回后备源（或先 `DeInit` PLL），极易因重配运行中的 PLL 导致锁死或波特率翻倍。工程上最稳妥的做法是跳转前将外设与时钟复位到默认态，或直接通过受控软复位经启动流程进入 App。

## 双平台硬件单元对照

| 通用概念 | TC377（AURIX TC3xx） | S32K |
|---|---|---|
| 复位状态记录 | `SCU_RSTSTAT`（只读）：PORST/外部/看门狗/软件/调试复位分类记录 | S32K1xx `RCM_SRS`（只读，黏滞位在 `RCM_SSRS`）；S32K3xx `MC_RGM`（`DES` 破坏性复位 / `FES` 功能性复位） |
| 主动复位 | 软件复位寄存器（`SCU_SWRSTCON`），可区分应用复位/系统复位档位 | 软件复位（Cortex-M System Reset Request），K1xx 记在 `RCM_SRS[SW]`（bit 10）；K3xx 记在 `MC_RGM` |
| 看门狗复位 | CPU WDT/安全 WDT，见 [Wdg](../08-Wdg/README.md) | WDOG（或带窗 WDOG），超时置位 `RCM_SRS[WDOG]` / `MC_RGM` |
| 复位分级 | 应用复位（范围小）vs 系统复位（波及时钟/外设域） | K1xx 核复位 vs 系统复位；K3xx 破坏性复位（`DES`）vs 功能性复位（`FES`） |
| 读清特性 | `SCU_RSTSTAT` 为只读寄存器，须写 **`SCU_RSTCON2.B.CLRC = 1`** 清除 | K1xx `RCM_SSRS` 与 K3xx `MC_RGM` 状态位均为写 1 清除（W1C），启动早期一次读全 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| McuResetSettingConfig | 复位相关配置（复位模式映射） | 软件复位走系统复位档 | 复位档位选错：想小范围复位却把时钟/外设全拍了 |
| Mcu_GetResetReason（API） | 取"翻译好"的复位原因（POR/SW/WD/外部/未定义） | EcuM 启动早期调用一次 | 多处重复调用，标志已被清/被前一次读走 |
| Mcu_GetResetRawValue（API） | 取原始寄存器值（多位可能同时置位） | 与上条配套用 | 只看翻译值丢失组合信息（如 POR+WD 同时有效） |
| Mcu_PerformReset（API） | 主动复位（按配置的复位模式） | 刷写后/恢复策略 | 复位前外设没按流程关停（通信没冲刷完），复位成"事故" |
| 通知机制 | Mcu 无复位通知回调；复位前钩子靠 EcuM 走 SHUTDOWN 流程 | — | 在任意上下文裸调 PerformReset，丢了关停动作 |

## 代码示例

```c
/* EcuM 启动阶段：一次性读走复位原因（后续都用这个变量） */
static Mcu_ResetType App_ResetReason = MCU_RESET_UNDEFINED;

/* 注：App_StoreResetReasonForDid / App_SelectStartupPath 为工程自定义业务伪代码，非标准 AUTOSAR API */
void App_EcuMReadResetReason(void)
{
    /* 标准值 + 原始值各取一份：原始值类型为 Mcu_RawResetType（供组合分析），标准值用于分支判断 */
    Mcu_ResetType    reason   = Mcu_GetResetReason();
    Mcu_RawResetType rawValue = Mcu_GetResetRawValue();

    App_ResetReason = reason;
    App_StoreResetReasonForDid(reason, rawValue); /* 工程自定义伪代码：缓存供 DID F1xx 段诊断读取 */

    if (reason == MCU_POWER_ON_RESET)
    {
        /* 冷启动：全量初始化路径 */
        App_SelectStartupPath(APP_STARTUP_COLD);  /* 工程自定义伪代码 */
    }
    else if (reason == MCU_WATCHDOG_RESET)
    {
        /* 热启动+看门狗原因：通过标准 Dem API 上报故障事件，必要时进安全降级 */
        (void)Dem_SetEventStatus(DemConf_DemEventParameter_WDG_RESET, DEM_EVENT_STATUS_FAILED);
        App_SelectStartupPath(APP_STARTUP_WARM);  /* 工程自定义伪代码 */
    }
    else
    {
        App_SelectStartupPath(APP_STARTUP_WARM);  /* 工程自定义伪代码 */
    }
}

/* 刷写完成/恢复策略：受控复位前先走关停流程 */
void App_RequestControlledReset(void)
{
    /* 这里应已完成通信冲刷、NvM 写回等关停动作（EcuM SHUTDOWN） */
    Mcu_PerformReset();   /* 不会返回 */
}
```

## 易错点与陷阱

1. **复位原因读出来总是"未定义"**——现象：所有复位后 `Mcu_GetResetReason` 都返回 UNDEFINED。原因：标志被启动早期某处代码（或上一次读取/清除动作）清掉了。对策：约定唯一 owner（EcuM）启动第一时间读走保存。
2. **软件复位后外设行为诡异**——现象：`Mcu_PerformReset` 后偶发通信错帧。原因：复位前外设没关停（CAN 还在发、NvM 没写完），复位瞬间留下半截状态，且对端没预期。对策：复位必须挂在 EcuM 关停流程之后，不能在中断里裸调。
3. **以为复位都保 RAM**——现象：热启动后变量偶发变值。原因：复位类型不同 RAM 保留策略不同，且启动代码可能重刷 RAM（见 [02-RAM初始化](02-Mcu-RAM初始化.md)）。对策：跨复位要存的数据放 NoInit 段并确认该复位类型真的保留它。
4. **看门狗复位被当软件复位处理**——现象：车厂复盘"非预期重启"时定位错方向。原因：原因码翻译/保存链路有 bug，或 WD 复位走了普通热启动路径。对策：WD 复位单独分支：记录+计数+超阈值降级。
5. **复位档位不区分**——现象：只想复位应用域，结果时钟域也被拍了，"热启动"变"冷启动"。对策：配置里明确软件复位模式对应的档位（应用/系统级），评审时核对。

> [!CAUTION]
> **严禁在中断或普通业务里裸调 `Mcu_PerformReset()`**：未经收尾直接复位会打断正在进行的 Flash/EEPROM 擦写（导致 NvM 块撕裂损坏）和 CAN/LIN 报文发送（导致总线错误帧）。所有受控软复位必须经 `EcuM` 走完 `SHUTDOWN` 关停流程（通信冲刷 + `NvM_WriteAll` 落盘 + 外设停机）后再触发。

## 面试高频题

**Q1：Mcu_GetResetReason 和 Mcu_GetResetRawValue 的区别？**

<details>
<summary>点击展开参考答案与解析</summary>

`Mcu_GetResetReason()` 返回 AUTOSAR 标准化枚举 `Mcu_ResetType`（如 `MCU_POWER_ON_RESET`、`MCU_WATCHDOG_RESET`、`MCU_SW_RESET`），跨平台通用、适合分支逻辑；`Mcu_GetResetRawValue()` 返回底层芯片复位状态寄存器的原始位图（`Mcu_RawResetType`），保留多源并发置位与芯片厂商特有细分信息，适合 DID 售后追溯留档。

</details>

**Q2：复位原因在 EcuM 和诊断里分别怎么用？**

<details>
<summary>点击展开参考答案与解析</summary>

`EcuM` 启动早期读取复位原因以区分冷启动（POR 全量初始化）与热启动（快速唤醒或故障记录恢复），若为看门狗复位则经 `Dem_SetEventStatus` 上报异常；诊断侧通过厂商自定义 DID（典型位于 `0xF180～0xF1FF`）暴露上次复位原因与统计计数，用于售后排查非预期重启。

</details>

**Q3：软件复位前要做什么？**

<details>
<summary>点击展开参考答案与解析</summary>

必须走完 `EcuM` 关停流程：停止上层通信调度并冲刷收发缓冲、调用 `NvM_WriteAll()` 确保标定/故障信息落盘、关停外设及外部看门狗/电源监控喂狗交互后，最后才在受控收尾节点调用 `Mcu_PerformReset()`。

</details>

**Q4：哪些复位之后必须重配时钟？**

<details>
<summary>点击展开参考答案与解析</summary>

凡波及时钟域的复位（POR 上电复位、系统级复位、看门狗/时钟丢失触发的系统复位）均会将时钟切回内部低频默认源（FIRC/后备时钟），必须重新执行 `Mcu_InitClock()` + 等 `MCU_PLL_LOCKED` + `Mcu_DistributePllClock()`；仅核级/应用级局部复位虽然时钟域可能仍在跑，但仍须核对启动路径（尤其 Bootloader→App 跳转）与外设状态一致性。

</details>

## 延伸

- [04-复位启动初识](../../02-芯片与体系结构/00-入门导读/04-复位启动初识-第一条指令从哪来.md)——复位类型与启动链路全景；
- [01-TC377-BMI与引导头](../../02-芯片与体系结构/01-体系结构通用与启动/06-TC377-BMI与引导头.md)、[02-S32K复位流程](../../02-芯片与体系结构/01-体系结构通用与启动/07-S32K复位流程.md)、[03-向量表与复位](../../02-芯片与体系结构/02-ARM-Cortex-M/03-向量表与复位.md)——双平台复位细节；
- 本目录他篇：[01-时钟初始化](01-Mcu-时钟初始化.md)、[02-RAM初始化](02-Mcu-RAM初始化.md)；
- 关联模块：[Wdg](../08-Wdg/README.md)——看门狗复位的生产者。
