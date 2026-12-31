# 01-时钟初始化

> 一句话定位：Mcu 模块的第一职责——把芯片从"上电默认的低频内部时钟"拉到"工程目标频率"，并在 PLL 锁定后把高频时钟分发出去；后面每个外设 MCAL（Gpt/Pwm/Adc/Can…）能不能干活，都取决于这一步有没有做对。
> 等级：L2 ｜ 前置：[MCAL第一课](../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

## 原理

### Mcu 在时钟这件事上管什么

Mcu 模块管三件事：时钟、RAM（见 [02-RAM初始化](02-Mcu-RAM初始化.md)）、复位（见 [03-复位管理](03-Mcu-复位管理.md)）。时钟部分拆开就是四步：

1. **选源**：从外部晶振 / 内部 RC 里选出基准（精度、起振时间、功耗的权衡）；
2. **倍频**：用 PLL 把基准抬到内核需要的频率（晶振不可能直接给出 200MHz）；
3. **分频分发**：按域切出内核/总线/外设时钟（fCPU 快、fSPB 慢，各取所需）；
4. **门控**：给每个外设一个时钟开关——不用的时候关省电，这也意味着**用之前必须先开**。

### 时钟初始化的标准节奏

![Mcu 时钟初始化节奏（AUTOSAR SWS_Mcu 标准流程）](../_assets/svg/Mcu模块-01-时钟初始化-01.svg)

**为什么必须等锁定再分发**：未锁定的 PLL 输出频率不确定，此时切换系统时钟，轻则 CAN 波特率、定时周期全错，重则总线访问超时直接异常。"先确认锁定、再切换"是这条流程的核心纪律。

**为什么时钟初始化必须排在所有外设 MCAL 之前**：外设初始化（如 `Adc_Init`）要写外设寄存器，而写寄存器的前提是该外设时钟已使能、且驱动按"参考点频率"算出的分频系数已生效。时钟没就绪就初始化外设，等于在没通电的房间里按开关。

> [!CAUTION]
> **未返回 `MCU_PLL_LOCKED` 严禁分发时钟**：PLL 失锁状态下的输出频率不稳定甚至可能短暂超频，此时调用 `Mcu_DistributePllClock()` 切换系统时钟，轻则导致波特率/定时器全偏，重则因 Flash 等待周期（Wait State）失配直接引发总线取指异常。

### 参考点频率：上层模块的"公尺"

Mcu 配置里有一个 **McuClockReferencePointFrequency（时钟参考点频率）**：Gpt/Pwm/Icu/Adc 的 tick 频率都以它为基准换算。Mcu 频率一改，这个参考点变了，所有依赖它的外设参数都要联动重算——这是"改一处、查全链"的典型场景。

![EB tresos 配置 McuClockReferencePoint（CLK_LIN1）](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch07-46.png)

> 图：EB tresos 中配置 `McuClockReferencePoint`（`CLK_LIN1` 绑定 `MCU_PCLK_LIN0_CLOCK_CH_EN1`、参考频率约 `307.69 kHz`），供下游 LIN 外设据此换算 19231 bps 波特率（来源：[《AutoSAR CP开发学习资料》第7章](../../22-项目实战/03-AUTOSAR-CP项目手册/07-LIN通信实战.md)）

> [!TIP]
> **“改一处时钟、查全链”原则**：`McuClockReferencePointFrequency` 是全工程外设驱动的基准“公尺”。一旦调整 `McuPLLSettingConfig` 或外设域分频系数，务必联动重算并重新生成 CAN/LIN 波特率、GPT tick、PWM 周期及 ADC 采样时钟配置。

## 双平台硬件单元对照

| 通用概念 | TC377（AURIX TC3xx） | S32K |
|---|---|---|
| 时钟管理单元 | CCU（Central Clock Unit），见 [02-CCU与时钟树](../../02-芯片与体系结构/05-TC377平台/04-时钟-CCU与时钟树.md) | S32K1xx：`SCG` + `PCC`，见 [01-SCG与PCC](../../02-芯片与体系结构/03-S32K平台/03-时钟-SCG与PCC.md)；S32K3xx：`MC_CGM` + `MC_ME` |
| 主倍频器 | 系统锁相环：fOSC（典型 20MHz）→ fPLL（200MHz 级） | S32K1xx `SPLL`（SOSC 8MHz→80MHz 级，FLL 已弃用）；S32K3xx `PLL`（FXOSC→`PLL_PHIx`） |
| 上电默认时钟 | 内部 RC 先跑；SSW（启动软件）阶段按引导头先把 PLL 配好再跳应用 | 复位后跑 FIRC；`SystemInit` / Mcu_InitClock 再升频 |
| 时钟域 | fCPU0/1/2（内核）、fSPB（外设总线）、fGTM 等 | K1：`CORE_CLK` / `BUS_CLK` / `SLOW_CLK` / `FLASH_CLK`；K3：`CORE_CLK` / `AIPS_PLAT_CLK` / `AIPS_SLOW_CLK` |
| 外设时钟门控 | CCUCON0..8 寄存器，每模块一位开关，见 [03-外设时钟门控](../../02-芯片与体系结构/05-TC377平台/06-时钟-外设时钟门控.md) | S32K1xx：`PCC` 每外设一位兼选时钟源；S32K3xx：`MC_ME` 分区时钟门控 + `MC_CGM` 选源 |
| 时钟失效兜底 | 后备时钟：检测到晶振/PLL 失效自动切换维持运行 | 时钟丢失/失锁检测可直接触发复位，原因记录在 K1 `RCM` / K3 `MC_RGM`（见 [03-复位管理](03-Mcu-复位管理.md)） |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| McuClockSettingConfig | 一套完整时钟树参数（源/PLL/各域分频），可配多套用于切换 | 一套目标频率 | 改了 PLL 频率却没同步各域分频，下游全部偏频 |
| McuPLLSettingConfig | PLL 倍频/分频参数 | 20MHz→200MHz 级 | 参数组合超出芯片合法范围，启动卡死在等锁定 |
| McuClockReferencePointFrequency | 时钟参考点，供 Gpt/Pwm/Adc 换算 tick | 与目标频率一致 | 改了频率没改参考点，外设周期整体偏差 |
| 外设时钟使能（厂商参数） | 各外设模块时钟开关（TC377 `CCUCON`、K1 `PCC`、K3 `MC_ME`） | 用到的外设全开 | **外设时钟没开=外设寄存器写不进**（见易错点 1） |
| Mcu_GetPllStatus（API） | 查询 PLL 锁定状态 | 必须返回 LOCKED 才分发 | 轮询没配超时，晶振不起振就死等 |
| Mcu_DistributePllClock（API） | 把系统时钟切换到 PLL | 锁定后调用一次 | 未锁定就调用，或重复调用（以 SWS 语义为准） |
| 通知机制 | Mcu 本身无通知回调 | — | 时钟失效靠硬件兜底/错误钩子，别指望 Mcu 给你回调 |

## 代码示例

```c
/* EcuM 启动一阶段里的时钟初始化骨架（通用写法，厂商实现细节以 SWS 文档为准） */
void EcuM_InitClock(void)
{
    /* 1. 加载时钟/RAM 复位相关配置，并调用 Mcu_InitClock 启动 PLL */
    Mcu_Init(&Mcu_Config);
    (void)Mcu_InitClock(McuConf_McuClockSettingConfig_0);

    /* 2. 轮询等待 PLL 锁定（SWS_Mcu_00250：标准枚举为 MCU_PLL_LOCKED；务必带超时防晶振异常死等） */
    uint32 timeout = MCU_PLL_LOCK_TIMEOUT;
    while ((Mcu_GetPllStatus() != MCU_PLL_LOCKED) && (timeout > 0u))
    {
        timeout--;
    }
    if (timeout == 0u)
    {
        /* PLL 迟迟不锁定：先报错误，再按项目策略走降级时钟，严禁在未锁定时继续分发！
           标准做法：经 Det_ReportError 或所用 EcuM 的默认错误钩子上报 */
        (void)Det_ReportError(0u, 0u, 0u, 0u);  /* 占位：按项目 EcuM/Det 配置填写 */
        return;
    }

    /* 3. 锁定后把系统时钟正式切到 PLL，fCPU/fSPB/外设时钟全部生效 */
    (void)Mcu_DistributePllClock();

    /* 4. 之后才能初始化 Port/Gpt/Adc 等外设 MCAL（外设时钟在各驱动 Init 内部或此处使能） */
}
```

## 易错点与陷阱

1. **写外设寄存器没反应/直接总线错误**——现象：`Pwm_Init`、`Adc_Init` 之后读寄存器全 0 或触发 Trap/HardFault。原因：该外设时钟没使能，寄存器根本没有供电时钟，写入被忽略或总线无应答。对策：初始化顺序上先使能外设时钟再碰寄存器；TC377 查 `CCUCON` 各位，S32K1xx 查 `PCC`，S32K3xx 查 `MC_ME`/`MC_CGM`。
2. **未锁定就分发**——现象：切换后系统"跑飞"或通信全乱。原因：`Mcu_DistributePllClock` 在 PLL UNLOCKED 状态下调用。对策：严格按"锁定→分发"顺序，加状态检查。
3. **改 PLL 频率后下游全错**——现象：CAN 波特率、Gpt 周期、Adc 采样时间集体偏移。原因：时钟树是联动的，参考点频率、各域分频、外设分频没联动改。对策：把频率改动当成一次小型重新配置评审，从 PLL 到每个用 tick 的模块查一遍。
4. **以为 Mcu_Init 会自己等锁定**——现象：初始化流程里没查状态就分发。原因：把"装载配置"和"时钟生效"混为一谈。对策：显式调用状态查询+分发，写进启动 checklist。
5. **上电偶发起振慢**——现象：低温下偶发起不来。原因：晶振起振时间随温度变长，超时阈值太紧。对策：锁定超时按 DS 最坏情况留裕量，并对超时路径做可观测（记录、可诊断）。

> [!WARNING]
> **排查“写外设寄存器死机”与“低温起振超时”**：① 若 `Pwm_Init`/`Adc_Init` 读回全 0 或直接进 Trap/HardFault，优先检查该外设门控时钟是否开启（TC377 查 `CCUCON`，S32K1 查 `PCC`，S32K3 查 `MC_ME`）；② `-40°C` 低温下外部晶振起振显著变慢，`Mcu_GetPllStatus()` 轮询必须按器件手册最坏起振时间留够超时计数并配置安全降级分支，严禁死等阻塞启动。

## 面试高频题

**Q1：Mcu_DistributePllClock 为什么单独存在，不合并进 Mcu_Init？**

<details>
<summary>点击展开参考答案与解析</summary>

`Mcu_Init` 只负责装载驱动全局配置；`Mcu_InitClock` 启动外部晶振/PLL 起振过程；而 `Mcu_DistributePllClock` 是把全局系统时钟源正式切换至 PLL 的不可逆切换点。拆开设计让集成者可以在切时钟之前插入超时监控、供电稳定性检查以及外设就绪准备。

</details>

**Q2：为什么时钟初始化必须在所有外设 MCAL 之前？**

<details>
<summary>点击展开参考答案与解析</summary>

一方面，未开启时钟门控的外设寄存器无法响应读写甚至直接触发总线错误（Trap/HardFault）；另一方面，CAN/LIN/Gpt/Pwm/Adc 等模块初始化时会依据 `McuClockReferencePointFrequency` 计算分频系数，时钟频率未定则外设参数全部失效。

</details>

**Q3：PLL 一直不锁定怎么排查？**

<details>
<summary>点击展开参考答案与解析</summary>

硬件侧用示波器确认外部晶振是否起振、供电纹波及匹配负载电容是否合规；配置侧核对 `McuPLLSettingConfig` 的 P/N/K 分频倍频值是否超出芯片 VCO 允许频率区间；软件侧确认 `Mcu_GetPllStatus()` 超时计数器足够覆盖低温最坏起振时间并正确走降级路径。

</details>

**Q4：外设时钟门控为什么要存在？**

<details>
<summary>点击展开参考答案与解析</summary>

核心目的是**降低动态与静态功耗**（满足车规 ECU 休眠与运行电流预算）。不用的外设关闭门控时钟以节省功耗，代价就是“任何外设在配置寄存器之前必须先在 `Mcu` 或驱动内部打开对应时钟开关”。

</details>

## 延伸

- [02-CCU与时钟树](../../02-芯片与体系结构/05-TC377平台/04-时钟-CCU与时钟树.md)、[02-PLL配置](../../02-芯片与体系结构/05-TC377平台/05-时钟-PLL配置.md)、[03-外设时钟门控](../../02-芯片与体系结构/05-TC377平台/06-时钟-外设时钟门控.md)——TC377 时钟深水区；
- [01-SCG与PCC](../../02-芯片与体系结构/03-S32K平台/03-时钟-SCG与PCC.md)——S32K 侧时钟与外设时钟控制；
- 本目录续篇：[02-RAM初始化](02-Mcu-RAM初始化.md)、[03-复位管理](03-Mcu-复位管理.md)；
- 下游应用：[Gpt定时器](../03-Gpt-Icu与Pwm/01-Gpt定时器.md)——tick 频率怎么从参考点算出来。
