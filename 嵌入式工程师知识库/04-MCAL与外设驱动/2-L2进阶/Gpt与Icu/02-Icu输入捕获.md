# 02-Icu输入捕获

> 一句话定位：Icu 是"秒表+计数器"的标准门面——硬件替你记下输入信号每个跳变的时刻/个数，软件只管取结果，转速、频率、按键长按从此不用中断里掐时间。
> 等级：L2 ｜ 前置：[01-Gpt定时器](01-Gpt定时器.md)

## 原理

### Icu 的四种模式

按 AUTOSAR `SWS_Icu_00294`（`Icu_MeasurementModeType`），Icu（Input Capture Unit，输入捕获单元）按用途分四种模式，配置时先选对模式，其余参数才有意义：

| 模式 | 干什么 | 结果怎么取 | 典型用途 |
|---|---|---|---|
| 边沿检测（`ICU_MODE_SIGNAL_EDGE_DETECT`） | 指定沿一到就通知（`Icu_EnableEdgeDetection`） | 回调通知 / `Icu_GetInputState` | 按键按下/长按检测、外部事件唤醒 |
| 边沿计数（`ICU_MODE_EDGE_COUNTER`） | 数指定沿的个数（`Icu_EnableEdgeCount`） | `Icu_GetEdgeNumbers` | 霍尔轮速计数、流量脉冲 |
| 信号测量（`ICU_MODE_SIGNAL_MEASUREMENT`） | 硬件量周期/高电平时间（`Icu_StartSignalMeasurement`） | `Icu_GetDutyCycleValues` / `Icu_GetTimeElapsed` | PWM 传感器解码（占空比=物理量）、频率测量 |
| 时间戳（`ICU_MODE_TIMESTAMP`） | 硬件按连续跳变时刻写入环形/线性时间戳缓冲（`Icu_StartTimestamp`） | `Icu_GetTimestampIndex` + 缓冲区读取 | 曲轴/凸轮轴齿信号序列、高频事件波形记录 |

关键认知：**测量模式下，"两个跳变之间的时间"由硬件定时器锁存**，软件不参与掐表——这就是输入捕获比"外部中断+读时钟"高级的地方：不丢沿、不抖、不吃 CPU。

> [!TIP]
> **区分两套易混淆的 `ICU_MODE_*` 枚举**：上表四项属于通道功能模式 `Icu_MeasurementModeType`（`SWS_Icu_00294`，配置期选定）；而全局低功耗接口 `Icu_SetMode()` 接收的则是功耗状态枚举 `Icu_ModeType`（`SWS_Icu_00277`：`ICU_MODE_NORMAL` 与 `ICU_MODE_SLEEP`）。写代码或排查唤醒时别把两者混为一谈。

### 激活条件：先说清楚等什么沿

`Icu_SetActivationCondition` 设定通道关心哪个沿：`ICU_RISING_EDGE`（上升沿）、`ICU_FALLING_EDGE`（下降沿）或 `ICU_BOTH_EDGES`（双沿）。它决定了硬件何时锁存/计数/通知，**没配置有效沿或未调用对应启动/使能 API，通道就永远不触发**。

### 一次信号测量的时序

![Icu 信号测量模式：占空比测量](../../_assets/svg/Gpt与Icu-02-Icu输入捕获-01.svg)

### 典型用途

- **转速测量**：霍尔/磁电传感器脉冲→边沿计数（累计圈数）或信号测量（周期→转速），1ms 周期由 [01-Gpt定时器](01-Gpt定时器.md) 提供；
- **按键长按/短按**：边沿检测通知起表，Gpt 超时判长按；
- **PWM 输出型传感器解码**：占空比或频率承载物理量（位置/温度），信号测量模式直读。

## 双平台硬件单元对照

| 通用概念 | TC377（AURIX TC3xx） | S32K |
|---|---|---|
| 输入捕获硬件 | GTM 的 TIM（Timer Input Module）通道，细化为边沿检测/电平/脉冲宽度等多种子模式 | S32K3xx：eMIOS 输入类模式（SAIC 单动作捕获、IPM 脉冲测量）；S32K1xx：FTM 输入捕获、LPTMR 脉冲计数 |
| 时间基准 | GTM 内部计数器（CMU 时钟驱动），见 [02-TOM与ATOM](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/02-TOM与ATOM.md) 同族时钟体系 | eMIOS 全局总线计数器（Master Bus，S32K3xx）/ FTM 计数器（S32K1xx） |
| 计数器位宽 | TIM 计数器宽度决定最长可测周期 | eMIOS / FTM 通道计数器位宽同理 |
| 中断路径 | GTM TIM 中断经 SRC 进 CPU | eMIOS/FTM 中断走 NVIC |
| 资源共享 | **TIM 与 TOM/ATOM 属于独立子模块**，Icu 与 Pwm/Gpt 在通道级不互斥（仅共享 CMU 时钟与外部 Port 引脚复用） | **eMIOS / FTM 统一通道互斥**：同一通道只能给 Pwm/Gpt/Icu 其一使用 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| IcuChannelMode | 四种模式选一 | 按用途选 | 测周期选成边沿计数，结果全是无意义整数 |
| IcuDefaultStartEdge | 默认激活沿 | ICU_RISING_EDGE | 忘了配默认沿或未调用启动/使能 API，通道永不触发 |
| IcuSignalMeasurementProperty | 量什么：周期/高电平/低电平/占空比 | DUTY_CYCLE | 参考沿理解错，ActiveTime 与 PeriodTime 对不上号 |
| IcuChannelClkSrc | 测量时间基准 | 高频（分辨率） | 频率低则短周期测不准；高则长周期溢出 |
| IcuNotification | 通知回调 | 新结果/新周期时进 | 高频信号通知风暴，宁可轮询 |
| Icu_SetActivationCondition（API） | 运行时设定激活沿 | 升/降/双沿 | 在未初始化/未停止时调用，行为未定义 |
| Icu_StartSignalMeasurement / StopSignalMeasurement（API） | 信号测量模式启停 | 用时开不用关 | 只初始化不 Start，读到的永远是旧值（注：EdgeDetect 用 `EnableEdgeDetection`，EdgeCount 用 `EnableEdgeCount`，AUTOSAR 无 `Icu_StartCapture`） |
| Icu_GetDutyCycleValues（API） | 取高电平时长+周期 | tick 单位 | 结果是 tick 不是 µs，要除以基准频率 |
| Icu_GetEdgeNumbers（API） | 取边沿计数 | 计数模式 | 读取时机不定时，差值算法才稳定 |

## 代码示例

```c
/* 典型用法：PWM 传感器占空比解码（信号测量模式） */
Icu_DutyCycleType duty;   /* ActiveTime / PeriodTime (tick) */

void App_IcuStart(void)
{
    Icu_Init(&Icu_Config);
    /* 关心上升沿启动测量：周期从上升沿到下一上升沿 */
    Icu_SetActivationCondition(IcuConf_IcuChannel_Sensor1, ICU_RISING_EDGE);
    Icu_StartSignalMeasurement(IcuConf_IcuChannel_Sensor1);
}

/* 周期性采样（如 10ms 任务里轮询，避开高频通知风暴） */
float App_ReadSensorDuty(void)
{
    uint32 period, active;
    Icu_GetDutyCycleValues(IcuConf_IcuChannel_Sensor1, &duty);
    period = (uint32)duty.PeriodTime;
    active = (uint32)duty.ActiveTime;

    if ((period == 0u) || (active > period))    /* 防除零与脏数据 */
    {
        return SENSOR_INVALID;                  /* 信号丢失/未起振，报无效 */
    }
    return (float)active / (float)period;       /* 0.0～1.0 占空比 */
}

/* 另一路：按键长按（边沿检测 + Gpt 超时） */
void IcuNotification_Key(void)
{
    KeyEdgeTimestamp = Gpt_GetTimeElapsed(GptConf_GptChannel_KeyTimer); /* 记沿时刻 */
}
```

> [!WARNING]
> **高频脉冲严禁开边沿检测通知风暴**：对 kHz 级 PWM 或高速轮速脉冲使用 `ICU_MODE_SIGNAL_EDGE_DETECT` 并开启中断通知，会导致 CPU 疲于进出 ISR 甚至拖垮通信任务。高频测量应改用 `ICU_MODE_SIGNAL_MEASUREMENT`（硬件锁存 + 任务周期轮询）或 `ICU_MODE_TIMESTAMP`（批量缓冲读取）。

## 易错点与陷阱

1. **通道永不触发**——现象：启动测量后读值恒 0/旧值。原因：未调用 `Icu_StartSignalMeasurement` / `Icu_EnableEdgeDetection` / `Icu_EnableEdgeCount`；或引脚没配成输入/复用没选对（Port 层问题）。对策：按 Port 复用→激活沿→启动 API 顺序排查。
2. **测量结果偶尔跳大数**——现象：占空比偶发 200%。原因：高频信号+低时间基准，计数器溢出回绕，高/低电平时长跨了溢出点。对策：提高基准频率并核对最长周期，或驱动/硬件支持链式计数时启用。
3. **读值抖动/丢沿**——现象：转速显示抖。原因：软件轮询间隔内多个沿只留最后值，或通道没进测量模式而在裸中断计数。对策：用测量模式硬件锁存；轮询周期对齐信号周期；必要时开 averaging/滤波（以实现能力为准）。
4. **通知风暴**——现象：高频输入时 CPU 全耗在 Icu 回调。原因：`ICU_MODE_SIGNAL_EDGE_DETECT` 模式对 kHz 级信号开通知。对策：改信号测量/边沿计数+低频轮询（或 `ICU_MODE_TIMESTAMP` 批量缓冲）；通知仅用于低频事件。
5. **双沿理解偏差**——现象：高电平时间读出来像周期。原因：激活条件与"高/低电平时长的参考沿"定义没对齐（SWS 对 RISING/FALLING/BOTH 下的测量语义有精确定义）。对策：拿示波器对一次真值，确认 ActiveTime/PeriodTime 语义再写换算。
6. **资源与引脚冲突**——现象：加 Icu 通道后某 Pwm 失效。原因：在 S32K（eMIOS/FTM）上同一统一通道在 Pwm/Gpt/Icu 间互斥；在 TC377 上虽 TIM（Icu）与 TOM/ATOM（Pwm/Gpt）独立不冲突，但共享外部 **Port 引脚复用**与 **CMU 时钟簇**。对策：全芯片定时器与引脚规划表统一分配。

> [!CAUTION]
> **计数器溢出回绕与通道资源互斥**：① 测量低频输入信号时，若基准时钟过快而计数器位宽有限（如 16 bit），单周期内计数器发生回绕会导致占空比突跳或算错；② S32K 的 `eMIOS`/`FTM` 通道在 `Pwm`/`Gpt`/`Icu` 间互斥占用，增删通道前必须核对全芯片资源分配表与 Port 引脚复用表。

## 面试高频题

**Q1：Icu 四种模式分别适用什么场景？**

<details>
<summary>点击展开参考答案与解析</summary>

按 `Icu_MeasurementModeType`（`SWS_Icu_00294`）分为四种：
- `ICU_MODE_SIGNAL_EDGE_DETECT`：边沿检测触发通知/查 `Icu_GetInputState()`，用于按键、唤醒等低频外部事件；
- `ICU_MODE_EDGE_COUNTER`：硬件累计脉冲沿数（`Icu_GetEdgeNumbers()`），用于轮速/流量脉冲统计；
- `ICU_MODE_SIGNAL_MEASUREMENT`：硬件锁存周期与高低电平时长（`Icu_GetDutyCycleValues()` / `Icu_GetTimeElapsed()`），用于 PWM 传感器解码；
- `ICU_MODE_TIMESTAMP`：将连续跳变时刻写入环形/线性时间戳缓冲（`Icu_StartTimestamp()`），用于曲轴齿信号与波形序列分析。

</details>

**Q2：用 Icu 测转速，轮询和通知怎么选？**

<details>
<summary>点击展开参考答案与解析</summary>

低频离散事件才用通知；高频转速/PWM 信号务必使用 `ICU_MODE_SIGNAL_MEASUREMENT` 配合周期任务轮询，或用 `ICU_MODE_EDGE_COUNTER` 在固定时间窗内作差算频，避免高频边沿中断打满 CPU。

</details>

**Q3：输入捕获比"外部中断里读定时器"好在哪？**

<details>
<summary>点击展开参考答案与解析</summary>

外部跳变到达的同一时钟拍由硬件直接锁存计数值，完全消除了中断响应延迟与抢占带来的软件掐表抖动；高频脉冲不丢沿、CPU 开销极低，且部分硬件可在低功耗模式下独立工作。

</details>

**Q4：占空比测量为什么要设激活沿？**

<details>
<summary>点击展开参考答案与解析</summary>

激活沿（`ICU_RISING_EDGE` / `ICU_FALLING_EDGE`）决定了测量周期的参考起点与有效电平（`ActiveTime`）定义；如果参考沿设反，硬件锁存的 `ActiveTime` 实际上可能是低电平时长，导致算出的占空比与物理量正好互补颠倒。

</details>

## 延伸

- [01-Gpt定时器](01-Gpt定时器.md)——本目录前置，节拍与超时；
- [01-GTM架构概览](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/01-GTM架构概览.md)、[03-与MCAL-Pwm的关系](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/03-与MCAL-Pwm的关系.md)——GTM 通道资源共享与互斥的底层原因；
- [01-外设速查表](../../../02-芯片与体系结构/1-L1基础/S32K平台/外设资源清单/01-外设速查表.md)——S32K 捕获类资源盘点；
- 关联模块：[Adc/01-原理与转换链路](../Adc/01-原理与转换链路.md)——传感器输入的"模拟另一半"。
