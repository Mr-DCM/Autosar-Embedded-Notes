# 与 MCAL Pwm 的关系：从 EB tresos 到 GTM 硬件

> 一句话定位：EB tresos 里配的每个 Pwm 通道，最终由英飞凌 MCAL Pwm 驱动落到某个 GTM TOM/ATOM 通道 + CMU 时钟 + 输出映射 + 引脚复用上；看懂这条落点链路，"配置没报错但不出波形"才有得排查。
> 等级：L3 ｜ 前置：[02-TOM与ATOM](02-TOM与ATOM.md)、[02-iLLD与MCAL的关系](../资源与iLLD/02-iLLD与MCAL的关系.md)

## 太长不看

- **人话直觉**：MCAL Pwm 是遥控器，GTM 是电视机——EB 配置最终变成 GTM 寄存器。
- **本篇解决**：EB tresos 里的一个 Pwm 通道，经过哪条链路落到 GTM 哪个寄存器？不出波形按什么顺序查？
- **赶时间记住 3 条**：
  1. 通道号 → TOM/ATOM 的映射在配置工具里定，不是引脚固定的；
  2. 影子更新 = 占空比无缝切换；
  3. 无波形先查时钟树，再查通道映射。

## 原理

### 调用链：标准 API 到硬件

AUTOSAR MCAL 的 Pwm 模块只规定**标准接口**（`Pwm_Init`、`Pwm_SetDutyCycle`、`Pwm_SetPeriodAndDuty`、`Pwm_SetOutputToIdle` 等）与配置语义（通道、周期、极性、空闲态、通知）。芯片相关的"怎么落到硬件"由供应商驱动实现。在 TC377 上，这个实现的目标就是 GTM：

![Pwm_SetDutyCycle 从标准 API 到 GTM 的调用链](../../../_assets/svg/TC377平台-GTM-03-与MCAL-Pwm的关系-01.svg)

### 配置项如何落到 GTM

- **通道分配**：EB tresos 里的 PwmChannel 背后是"某个 TOM/ATOM 的某个通道"，由配置/映射表决定（具体分配规则查驱动手册）；
- **时钟与周期**：Pwm 周期参数 + 时钟设置决定 CMU 分频与通道比较值（分辨率受时钟约束）；
- **极性/空闲态**：落到输出模式与空闲电平配置；
- **通知（Notification）**：边沿/周期事件走 GTM 的 SRC 中断节点进入 CPU；
- **资源共享与互斥边界**：在 TC377 GTM 中，**TOM/ATOM（输出，供 `Pwm` 与 `Gpt` 使用）** 与 **TIM（输入捕获，供 `Icu` 使用）** 是彼此独立的硬件子模块，因此 **不存在 `Pwm` 与 `Icu` 争抢同一条 GTM 定时器通道的情况**（那是 S32K FTM/eMIOS 统一通道的特征）。真正存在通道级互斥的是 **`Pwm` 与 `Gpt` 共争 TOM/ATOM 通道**；而 `Pwm` 与 `Icu` 仅在**外部 Port 引脚复用或 CMU 时钟源规划**层面存在共享约束，配置工具会做资源检查（检查粒度以工具与驱动版本为准）。

> [!TIP]
> **破除 S32K 惯性思维：TC377 上 `Pwm` 只和 `Gpt` 抢通道，不和 `Icu` 抢通道**
> 硬件架构决定了：**`TOM`/`ATOM` = 输出资源池（`Pwm` 与 `Gpt` 互斥分配）**；**`TIM` = 独立输入捕获资源池（专供 `Icu`）**。因此在 EB tresos 做冲突检查时，重点防 `Pwm` 和 `Gpt` 撞上同一物理 TOM/ATOM 通道，而 `Pwm` 与 `Icu` 只需避开 Port 引脚撞车与 CMU 分频规划冲突。

### MCAL 生成代码与 iLLD 的关系

- EB tresos 生成的是**配置代码**（`Pwm_Cfg.c`/`Pwm_PBcfg.c` 一类）+ 标准接口的静态代码骨架；
- 接口实现来自**英飞凌 MCAL 驱动包**，其内部直接操作底层（与 iLLD 同厂同思路，但不等于"MCAL 调 iLLD"——对应关系以驱动包文档/源码为准）；
- iLLD 是另一条独立路线：不走标准接口，直接驱动硬件，常用于 CDD（Complex Device Driver，复杂设备驱动）与快速原型。两者并存的坑见 [iLLD与MCAL的关系](../资源与iLLD/02-iLLD与MCAL的关系.md)。

### "PWM 不输出"排查决策树

配置能过编译、就是不出波形——按链路从源头往引脚走：

![“PWM 不输出”排查决策树](../../../_assets/svg/TC377平台-GTM-03-与MCAL-Pwm的关系-02.svg)

## 寄存器与位表

MCAL 配置语义 → GTM 落点对照（具体 SFR 位定义查 UM GTM 章节，通道分配表查驱动手册）：

| MCAL 配置项 | GTM 侧落点 | 排查抓手 |
|---|---|---|
| PwmChannelId / 通道分配 | 某 TOM/ATOM 物理通道 | 逻辑号≠物理通道号，查映射表 |
| PwmPeriod / 时钟设置 | CMU 分频 + 周期比较值 | 算一遍实际分辨率与周期上限 |
| 极性（高/低有效） | 输出模式/极性控制 | 波形反相先查这里 |
| 空闲状态（Idle State） | 通道强制输出态 | `Pwm_SetOutputToIdle` 验证 |
| 通知（边沿/周期） | 通道事件 → SRC 中断节点 | 中断优先级与 ISR 挂接 |
| Pwm 与 Gpt 通道 | 共享 TOM/ATOM 资源池，互斥分配 | 配置期通道冲突检查（Icu 另用独立 TIM 子模块） |

`Pwm_SetDutyCycle` 的占空比按 AUTOSAR 规范以 0x8000 表示 100%（16 位表示法，具体以所采用规范的 SWS 定义为准）——换算错误会出现"占空比只有一半"的经典现象。

> [!WARNING]
> **AUTOSAR `Pwm_SetDutyCycle()` 经典的 `0x8000` 占空比误区**
> `DutyCycle` 参数范围不是 `0～100` 也不是 `0～0xFFFF`，而是 **`0x0000`（0%）到 `0x8000`（100%）**！常见翻车：以为 `0xFFFF` 是 100% 于是传入 `0x8000` 期望得到 50%，结果直接输出 100% 满占空；或传入百分比 `50`，实际只得到 `0.15%` 窄脉冲。

## 双平台对照

| 维度 | TC377：MCAL Pwm + GTM | S32K：MCAL Pwm + eMIOS/FTM |
|---|---|---|
| 底层外设 | GTM TOM/ATOM（经 CMU/MAP） | eMIOS 统一通道或 FTM |
| 通道分配 | EB tresos 配置，驱动内映射 | EB tresos 配置，驱动内映射 |
| 配置面 | 大：时钟树/映射/资源池 | 小：通道+时基为主 |
| 输入捕获与定时器争用 | Pwm/Gpt 共用 TOM/ATOM；Icu 独立用 TIM（仅共享 Port/CMU） | Icu 与 Pwm 同落 eMIOS/FTM 统一通道，通道直接互斥 |
| 无输出排查深度 | 需下探到 CMU/输出映射/引脚复用 | 一般到通道/复用层 |

## 代码/实操

EB tresos 侧的配置次序（概念流程）：

1. **Mcu**：时钟配置（含 GTM 相关时钟/使能）；
2. **Port**：目标引脚复用为 GTM 输出；
3. **Pwm**：General（时钟/分频相关）→ PwmChannel（通道、周期、极性、空闲态、通知）→ PwmChannelClass 归类；
4. 生成代码，集成层在启动序列调用 `Pwm_Init`；运行期用标准接口控制。

```c
/* 概念示例：AUTOSAR 应用侧只看得到标准接口 */
Pwm_Init(&Pwm_Config);                 /* 初始化（EB tresos 生成的配置） */
Pwm_SetDutyCycle(PwmChannel_0, 0x4000U); /* 50% 占空（0x8000=100%） */
Pwm_SetOutputToIdle(PwmChannel_0);     /* 输出回空闲态 */
```

若同一工程里 CDD 又用 iLLD 碰 GTM：**初始化次序与通道/时钟归属要在集成设计里写死**（谁拥有 GTM 全局配置、谁只碰自己的通道），否则相互冲掉。

> [!CAUTION]
> **MCAL 与 iLLD/CDD 共用 GTM 的集成红线**
> 严禁在 CDD 中绕过 `Pwm` MCAL 直接改写已归属 MCAL 通道的 `CM0`/`CM1` 或 `CMU` 全局分频寄存器！一旦两边同时初始化 `GTM`/`CMU`，后执行的初始化会直接抹掉先前的通道使能与时钟设置；跨路线共存必须在架构文档中按子模块/通道物理切分所有权。

## 易错点与陷阱

- **逻辑通道号 ≠ GTM 物理通道号**：排查时先查分配表，别按界面序号猜硬件通道。
- Mcu 阶段没把 GTM 时钟/使能配齐：Pwm 配置全对也无输出（决策树第一关）。
- **Pwm 与 Gpt 抢同一 TOM/ATOM 通道（以及与 Icu 冲突的误区）**：`Pwm` 与 `Gpt` 真正共争 TOM/ATOM 通道，`Icu` 则使用独立的 TIM 子模块（仅在 Port 引脚或 CMU 时钟层面关联）——资源冲突检查要在配置期跑通。
- Port 复用被覆盖：Port MCAL 配置与手写/iLLD 的引脚初始化打架，后者把复用改成 GPIO。
- 空闲态/极性配反：不是"没输出"，是"电平不合预期"，先看空闲态再看周期参数。
- 占空比换算错：0x8000=100% 的 16 位表示法没对齐，导致输出比例不对。
- 通知中断没挂好：波形正常但功能异常（丢边沿、统计错）——查 SRC 优先级与 ISR。
- 在 CDD 里直接改 GTM 寄存器"帮"MCAL 调参数：绕过影子机制，出毛刺甚至直通风险。

## 面试高频题

1. **MCAL Pwm 底层落到哪里？画出链路。**

<details>
<summary>点击展开参考答案与解析</summary>

应用/RTE → `Pwm` 标准接口 → 英飞凌 Pwm 驱动（逻辑→物理通道映射）→ GTM（CMU 时钟、TOM/ATOM 比较值、输出映射）→ Port 引脚。

</details>

2. **Pwm 和 Gpt / Icu 在 GTM 上会如何冲突？**

<details>
<summary>点击展开参考答案与解析</summary>

在 TC377 GTM 中，TOM/ATOM（输出）与 TIM（输入捕获）是独立子模块：`Pwm` 与 `Gpt` 会通道级互斥争抢同一 TOM/ATOM 通道；而 `Pwm` 与 `Icu` 各自用 TOM/ATOM 与 TIM，不抢定时器通道，仅需避开外部 Port 引脚复用冲突并规划好 CMU 时钟。

</details>

3. **PWM 不输出，你的排查顺序？**

<details>
<summary>点击展开参考答案与解析</summary>

GTM 使能/时钟（`Mcu`）→ 通道初始化与映射 → CMU 时钟源 → 通道/输出使能（`ENDIS`/`OUTEN`）→ 引脚复用与覆盖（`Port`）→ 空闲/安全态，最后回周期/占空比参数层。

</details>

4. **Pwm_SetDutyCycle 的参数含义？**

<details>
<summary>点击展开参考答案与解析</summary>

AUTOSAR 用 16 位定点比例表示占空比，`0x0000` 对应 0%，`0x8000` 对应 100%（以所依据 SWS 为准）；驱动内部按当前周期换算成通道比较值并写入影子寄存器。

</details>

5. **EB tresos 生成的代码和 iLLD 是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

tresos 生成 MCAL 配置（`Pwm_Cfg.c`/`Pwm_PBcfg.c`）与标准接口集成层；iLLD 是独立厂商底层库。MCAL 驱动实现与 iLLD 同厂同思路但相互独立，共存时必须在集成设计中划清资源与时钟初始化归属。

</details>

## 延伸

- [GTM架构概览](01-GTM架构概览.md) | [TOM与ATOM](02-TOM与ATOM.md)
- [iLLD与MCAL的关系](../资源与iLLD/02-iLLD与MCAL的关系.md)
- [MCAL Pwm](../../../../04-MCAL与外设驱动/2-L2进阶/Pwm/README.md) | [MCAL 总览](../../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/README.md) | [Gpt与Icu](../../../../04-MCAL与外设驱动/2-L2进阶/Gpt与Icu/README.md)
- [TC377平台](../README.md)
- 工程深入场景：SOP 前整机联调"PWM 无输出"是高频事故——按本篇决策树从 Mcu 时钟层一路查到 Port 复用；另外 CDD 用 iLLD 与 MCAL Pwm 共存时，GTM 通道/时钟归属必须在集成设计文档里写死，否则互相冲掉配置。
