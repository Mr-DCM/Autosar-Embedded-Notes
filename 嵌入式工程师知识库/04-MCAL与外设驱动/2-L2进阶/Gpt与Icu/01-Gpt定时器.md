# 01-Gpt定时器

> 一句话定位：Gpt 是 AUTOSAR 给"周期性到点叫我一声"这件事定的标准门面——底层不管用哪个硬件定时器，上层只管 StartTimer/EnableNotification，1ms 任务节拍、超时计数都从这来。
> 等级：L2 ｜ 前置：[Mcu/01-时钟初始化](../Mcu模块/01-时钟初始化.md)

## 原理

### Gpt 是什么、不是什么

Gpt（General Purpose Timer，通用定时器抽象）= **纯时间相关的定时器服务**：到点触发通知（Notification），可选单次（one-shot）或连续（continuous）。它刻意不做另外两件事：

- 不输出波形 → 那是 [Pwm](../Pwm/01-PWM原理.md) 的活；
- 不测量输入信号 → 那是 [02-Icu输入捕获](02-Icu输入捕获.md) 的活。

三个模块在标准上分开，是因为它们的上层用户不同：Gpt 喂 Os/EcuM/BswM 当节拍，Pwm 面向执行器输出，Icu 面向传感器输入。分清"我要的是节拍、是波形、还是测量"，是选模块的第一判断。

### 通道模型：tick 频率 + 计数值 = 周期

每个 Gpt 通道的核心参数是 **tick 频率**（每秒计数多少下）和 **周期 tick 数**。`Gpt_StartTimer(Channel, Period)` 里的 Period 就是 tick 数：

```text
实际周期时间 = Period(tick) ÷ GptChannelTickFrequency(Hz)
例：tick=1MHz，Period=1000 → 1ms 周期
```

tick 频率来自 Mcu 的时钟参考点经预分频（见 [Mcu/01-时钟初始化](../Mcu模块/01-时钟初始化.md)）。**周期上限 `GptChannelTickValueMax`**（常简称为 `TickPeriodMax`）由计数器位宽（16/24/32 bit）决定——同一个周期，tick 频率越高分辨率越好、但可表达的最大周期越小，这是一对天生矛盾。

> [!TIP]
> **分辨率与最大周期的数学折中**：`最长可定时 = GptChannelTickValueMax ÷ GptChannelTickFrequency`。例如 16 位计数器（上限 `65535`）配 `1 MHz` tick，单次最长仅 `65.535 ms`；需要秒级长定时时应降低 `GptChannelTickFrequency` 或在 `GptNotification` 中软件二次计数。对于极短的 `ONE_SHOT` 延时，建议**先调用 `Gpt_EnableNotification()` 再调用 `Gpt_StartTimer()`**，防止定时器瞬间到期时中断尚处于关闭窗口。

### 一次周期通知的时序

![Gpt 通道生命周期：启动 → 到点 → 通知 →（连续模式自动重装）](../../_assets/svg/Gpt与Icu-01-Gpt定时器-01.svg)

### 典型用途

- **1ms/5ms 任务节拍**：通知里置事件标志或激活 Os 计数器，任务在调度器里跑（别在回调里干重活）；
- **超时计数**：如 LIN/CAN 应答超时、传感器有效性计时；
- **去抖/延时**：按键去抖、上电延时等待（one-shot 模式顺手）。

## 双平台硬件单元对照

| 通用概念 | TC377（AURIX TC3xx） | S32K |
|---|---|---|
| 通用定时器资源 | GTM 的 TOM/ATOM 通道（MCAL Gpt 映射到 GTM），另 STM 常作系统 tick | S32K3xx：eMIOS 统一通道 / PIT / STM；S32K1xx：FTM / LPIT / LPTMR（低功耗） |
| 时钟来源 | GTM CMU 输出的固定频率时钟簇（见 [01-GTM架构概览](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/01-GTM架构概览.md)） | S32K1xx `SCG`/`PCC` 选源；S32K3xx `MC_CGM`/`MC_ME` 分频门控 |
| 低功耗域 | GTM 在特定睡眠模式下可保持运行 | LPTMR（K1）/ RTC·RTI（K3）可在低功耗模式运行 |
| 中断路径 | GTM 中断经 SRC 节点进 CPU（见 [01-SRC模块](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/01-SRC模块.md)） | eMIOS/FTM/PIT 中断走 NVIC |
| 资源冲突 | **与 Pwm 共享 GTM TOM/ATOM 通道**（Icu 独立占用 TIM，仅共享 CMU/引脚） | eMIOS 通道（K3）/ FTM（K1）在 Pwm/Gpt/Icu 间互斥分配 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| GptChannelTickFrequency | 通道 tick 频率 | 1MHz（1µs 分辨率） | 频率太高导致最大周期不够用；太低则周期不准 |
| GptChannelTickValueMax | 该通道可设最大 tick 数 | 65535（16bit） | 大周期需求没核对位宽，StartTimer 参数超限被 DET 拦截或截断 |
| GptChannelClkSrc | tick 时钟源选择（预分频/直接） | 与 tick 频率配套 | 源与频率不匹配，实际周期偏 N 倍 |
| GptChannelMode | 连续/单次 | 1ms 节拍=连续；延时=单次 | 单次模式忘了"只响一次"，逻辑漏触发 |
| GptNotification | 到点回调函数 | 置标志/发事件 | 回调里跑长任务，阻塞所有低优先级中断 |
| Gpt_EnableNotification（API） | 打开通道通知 | StartTimer 之后调用 | **先 Enable 后 Start 顺序问题见易错点 1** |
| Gpt_StartTimer / StopTimer（API） | 装周期并启动/停止 | — | 重复 Start 行为以 SWS 为准，别依赖 |
| Gpt_GetTimeElapsed（API） | 查已过时间 | 运行时测量 | 返回 tick 数不是 µs，要自己换算 |

## 代码示例

```c
/* 典型用法：1ms 系统节拍（连续模式 + 通知），任务放调度器不在回调里做 */
volatile uint8 Flag_1ms = 0;

/* 配置工具生成回调入口（GptNotification 指向的函数） */
void GptNotification_Tick1ms(void)
{
    Flag_1ms = 1;              /* 只做标记，重活交给主循环 */
}

void App_TimerStart(void)
{
    Gpt_Init(&Gpt_Config);                      /* 实际多在 EcuM 阶段统一 Init */
    Gpt_StartTimer(GptConf_GptChannel_Tick1ms,  /* 通道 */
                   1000u);                      /* 周期：tick 频率 1MHz → 1ms */
    Gpt_EnableNotification(GptConf_GptChannel_Tick1ms);  /* 开通知，缺它永远静默 */
}

int main(void)   /* 主循环消费节拍 */
{
    App_TimerStart();
    for (;;)
    {
        if (Flag_1ms != 0)
        {
            Flag_1ms = 0;
            Task_1ms();        /* 1ms 任务体 */
        }
        /* ... 其他任务 */
    }
}
```

> [!WARNING]
> **通知回调运行在硬件中断（ISR）上下文**：`GptNotification` 回调里严禁执行长循环、阻塞等待或耗时通信，只需置标志或驱动 OS `IncrementCounter()`/`SetEvent()`，否则会直接拉高系统中断延迟并引发低优先级 ISR 丢帧。

## 易错点与陷阱

1. **通知永远不来**——现象：`Gpt_EnableNotification` 配了回调却一次不进。原因：忘了 `Gpt_StartTimer`——通知使能只是"开门"，定时器没启动就没有到点事件（或通道从未进入运行态）。对策：成对检查 Start+Enable；反过来只 Start 不 Enable 同样静默。
2. **周期差一倍/不整数倍**——现象：示波器量任务节拍是 2ms 而不是 1ms。原因：tick 频率理解错（以为填 µs 其实填 tick 数；或时钟源选错档）。对策：用 `实际周期 = Period ÷ TickFrequency` 现场换算验证。
3. **想要长周期溢出**——现象：StartTimer 参数大就异常。原因：超出 GptChannelTickPeriodMax（计数器位数限制）。对策：降 tick 频率或软件分频（通知里计数 N 次=1 次）。
4. **one-shot 只触发一次就没了**——现象：延时功能偶尔失灵。原因：单次模式到期即停，下次用要重新 StartTimer。对策：单次通道封装"先 Start 再等通知"的使用函数，不假设它自动重来。
5. **回调里干重活**——现象：系统偶发抖动、低优先级中断丢失。原因：Gpt 通知在中断上下文执行，里面做了长循环/阻塞调用。对策：回调只置标志/发 Os 事件，任务体回调度层。
6. **通道资源撞车**——现象：Gpt 加通道后 Pwm 不出波形。原因：双平台底层同源（GTM/eMIOS 通道），Gpt 占掉了 Pwm 的硬件通道。对策：资源规划表统一分配，配置工具的资源检查别忽略告警。

> [!CAUTION]
> **硬件通道互斥与 `GPT_CH_MODE_ONESHOT` 复用陷阱**：① TC377 的 GTM `TOM/ATOM` 与 S32K 的 `eMIOS/FTM` 均在 Gpt 与 Pwm 间共享通道池，配置分配冲突会互相踩踏输出；② `GPT_CH_MODE_ONESHOT` 到期后自动停止且停止触发后续通知，再次使用前必须重新调用 `Gpt_StartTimer()`。

## 面试高频题

**Q1：Gpt/Pwm/Icu 三个定时器模块怎么分工？**

<details>
<summary>点击展开参考答案与解析</summary>

`Gpt` 提供纯时间服务（周期节拍/超时通知，不直接连引脚）；`Pwm` 面向执行器输出可调周期/占空比波形；`Icu` 面向传感器输入做边沿检测、脉冲计数与脉宽/占空比捕获。三者在底层可能共用同一批硬件定时器通道，AUTOSAR 按用途拆分为独立标准驱动。

</details>

**Q2：Gpt 通知和 Os 的 Counter/Alarm 什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

`Gpt`（或专用 `STM` 硬件定时器）是底层周期节拍的**时间源**，其中断周期性触发 `Os` 的硬件/软件 `Counter` 递增；`Os` 的 `Alarm` 或 `ScheduleTable` 挂在该 `Counter` 上实现任务的周期激活与事件调度。

</details>

**Q3：tick 频率怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

这是**时间分辨率**（`1 / TickFrequency`）与**最大可定时周期**（`GptChannelTickValueMax / TickFrequency`）之间的折中。应先确认最长单次定时需求与硬件计数器位宽（16/24/32 bit），再在满足精度要求的前提下选定不溢出的分频档位。

</details>

**Q4：为什么 EnableNotification 和 StartTimer 是两个 API？**

<details>
<summary>点击展开参考答案与解析</summary>

分离设计支持“先开中断门控再同步启动计数”、“静默计时仅用 `Gpt_GetTimeElapsed()` 轮询读取而无需中断开销”以及“运行时按需关停通知但保持后台计数”等场景；同时也提醒开发者：**只开 `EnableNotification` 不 `StartTimer` 不会有任何超时事件产生**。

</details>

## 延伸

- [02-Icu输入捕获](02-Icu输入捕获.md)——输入侧的另一半；
- [01-GTM架构概览](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/01-GTM架构概览.md)、[01-SRC模块](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/01-SRC模块.md)——TC377 底层定时器与中断路径；
- [01-SCG与PCC](../../../02-芯片与体系结构/1-L1基础/S32K平台/时钟系统/01-SCG与PCC.md)、[01-外设速查表](../../../02-芯片与体系结构/1-L1基础/S32K平台/外设资源清单/01-外设速查表.md)——S32K 定时器资源与时钟选源；
- 关联模块：[Pwm/01-PWM原理](../Pwm/01-PWM原理.md)、[Wdg](../Wdg/README.md)——同为"定时"家族。
