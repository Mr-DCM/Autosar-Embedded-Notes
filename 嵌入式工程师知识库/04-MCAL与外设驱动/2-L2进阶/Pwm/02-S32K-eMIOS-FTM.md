# 02-S32K-eMIOS-FTM

> 一句话定位：理清 S32K 两代平台各自专属的 PWM 定时器底座——**S32K1xx 用 FTM**（SCG/PCC 时钟，硬件死区内建），**S32K3xx 用 eMIOS**（MC_CGM/MC_ME 时钟，统一通道 + 模式菜单）——两者都是 [01-PWM原理](01-PWM原理.md) 那套"计数器+比较值"骨架的包装，**不会在同一颗 MCU 上并存**。
> 等级：L2 ｜ 前置：[01-PWM原理](01-PWM原理.md)

## 原理

### eMIOS：统一通道 + 模式菜单

eMIOS（Enhanced Modular Input Output Subsystem）的核心概念是 **UC（Unified Channel，统一通道）**：硬件通道本体一样，靠选"模式"决定它当 PWM、输入捕获还是计数器用。和 PWM 相关的模式要认这几个：

| eMIOS 模式 | 全称直觉 | 干什么 |
|---|---|---|
| OPWMB | 输出脉宽调制（缓冲） | **边沿对齐 PWM 主力**：内部 MCB 计数器 + A/B 两个比较值定占空比，带影子寄存器（下周期无缝更新） |
| OPWMCB | 中心对齐 PWM（缓冲） | 三角波计数，边沿对称，电机友好 |
| OPWMT | 带触发输出的 PWM（缓冲） | 在 OPWMB 基础上增加可编程**触发输出**（Trigger Output），用于在周期内精准时刻触发 **BCTU / SAR_ADC** 同步采样 |
| MC(MCB) | 模计数器（缓冲） | 当"总线时间基准"，给别的通道共用计数器 |
| SAIC / IPM | 单动作捕获 / 脉冲测量 | 输入侧（Icu 用，见 [Gpt/02-Icu输入捕获](../Gpt与Icu/02-Icu输入捕获.md)） |

**Master Bus 机制**是 eMIOS 的省资源设计：只有固定编号的通道才能运行在 `MC/MCB` 模式充当"公共时间基准"，其余 `OPWMB`/`OPWMCB` 通道挂在同一条 Master Bus 上共享计数器——每路只需存自己的比较值。MCAL 配置工具会替你分配谁当 Master、谁挂总线，但**通道模式与物理通道号共同决定它能挂在哪条总线**，理解这点才能看懂工具报的冲突。

> [!TIP]
> **eMIOS Master Bus 同频同相 vs 独立变频取舍**：挂载到同一条 Master Bus 的输出通道共享同一个模计数器与周期，天然**同频同相**，但也意味着它们**无法各自独立变频**；需要不同频率的通道必须分配到不同的 Master Bus 上。

### FTM：S32K1xx 专属，死区内建

FTM（FlexTimer）是 **S32K1xx** 家族专属的经典定时器（**S32K1xx 无 eMIOS，而 S32K3xx 只有 eMIOS、无 FTM**），PWM 能力同样齐全，**电机场景的最大卖点是硬件死区插入（Deadtime Insertion，`FTM_DEADTIME` 寄存器）**：

- 互补通道对（如 CH0/CH1 互为反相）+ 硬件死区插入器，两路切换间隙自动留白；
- 中心对齐、故障保护输入（FAULT 引脚拉低硬件立即封波，不等软件）；
- **平台路线完全分代**：在 S32K1xx 上无论 AUTOSAR MCAL 还是 S32 SDK 均基于 **FTM**；在 S32K3xx 上 RTD/MCAL 则完全基于 **eMIOS**（可配 `OPWMCB` 带死区中心对齐或 `OPWMT` 触发 BCTU/ADC）。同一颗 MCU 上不存在混用 FTM 与 eMIOS 的问题。

![S32K3xx 上 MCAL Pwm 通道到 eMIOS 硬件的映射](../../_assets/svg/Pwm-02-S32K-eMIOS-FTM-01.svg)

### 时钟来源与分辨率

- **S32K1xx（FTM）**：tick 来自 [S32K1xx 时钟系统](../../../02-芯片与体系结构/1-L1基础/S32K平台/时钟系统/01-SCG与PCC.md)（`SCG` 产生系统/外设时钟，经 `PCC` 门控与选源，典型 SPLL_DIV1 / FIRC_DIV1）；
- **S32K3xx（eMIOS）**：tick 由 `MC_CGM` / `MC_ME` 分频门控供给（S32K3xx 无 `SCG`/`PCC`）。

tick 越快，同周期下比较值越大、分辨率越细；但计数器 16bit 有上限——20kHz PWM 在 80MHz tick 下周期计数值 4000，占空比分辨率约 1/4000，够用；若要 100Hz 低频+高分辨率，一条通道就顶不住了（可挂预分频或换思路）。

## 双平台硬件单元对照

| 通用概念 | TC377（对照，详见 [03-TC377-GTM](03-TC377-GTM.md)） | S32K1xx（FTM） / S32K3xx（eMIOS） |
|---|---|---|
| PWM 主力 | GTM TOM/ATOM | S32K3xx：eMIOS UC（`OPWMB`/`OPWMCB`/`OPWMT`）；S32K1xx：FTM |
| 公共时间基准 | CMU 时钟簇 + TOM 子模块内计数器 | eMIOS：Master Bus（MC/MCB 模式通道）；FTM：单模块共享计数器 |
| 死区 | GTM DTM（Dead Time Module）/ CCU6 | FTM 内建硬件死区（`FTM_DEADTIME`）；eMIOS `OPWMCB` 支持可编程死区 |
| 互补输出 | ATOM/TOM + DTM 通道对 | FTM 互补通道对原生支持；eMIOS 可配互补/双通道 |
| 通道-引脚关系 | GTM 输出映射可选性强 | 引脚复用对应固定，少数可重映射（K1 查 Port `PCR`，K3 查 `SIUL2`） |
| 故障封波 | GTM/CCU6 外部截断输入 | FTM `FAULT` 引脚硬件封波；eMIOS 常结合 TRGMUX / LCU 封波 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| Pwm 通道→硬件通道映射 | MCAL 逻辑通道绑定哪个 eMIOS(K3) / FTM(K1) 通道 | 按引脚反查 | 选了引脚不支持的通道，编译过、波形无 |
| eMIOS 模式选择（K3） | 对齐方式/是否带触发输出 | `OPWMB`/`OPWMCB`/`OPWMT` | 中心对齐需求配成边沿对齐，或用 `OPWMT` 触发 BCTU/ADC 时相位算反 |
| Master Bus 分配（K3） | 公共计数器给谁用 | 少量通道当 MC/MCB | 多通道各起各的计数器，同频不同相；或 Master 被占用冲突 |
| PwmPeriod（tick） | 周期计数 | 20kHz 对应值 | tick 频率与周期换算错（频率意识要有） |
| 时钟源配置 | K1 查 `SCG`/`PCC`，K3 查 `MC_CGM`/`MC_ME` | SPLL / PLL_PHI 分频 | 改时钟后没回头核对 PWM 频率 |
| 互补/死区 | 通道对+死区长度 | 按管子开关时间 | 死区太小仍直通冒烟；太大输出波形畸变、力矩损失 |
| 通知 | 边沿中断（`Pwm_EnableNotification`） | 仅做辅助事件 | 注意 AUTOSAR 无 `PWM_PERIOD` 枚举；电流采样应优先用硬件触发 |

## 代码示例

```c
/* MCAL 标准接口（硬件差异被映射层吃掉，应用看不到 eMIOS/FTM 字样） */
void App_MotorPwmStart(void)
{
    /* 50% 占空比 = 0x4000（0x8000 满量程的一半），中心对齐下即"零电压" */
    Pwm_SetDutyCycle(PwmConf_PwmChannel_MotorU, 0x4000u);
    Pwm_SetDutyCycle(PwmConf_PwmChannel_MotorV, 0x4000u);
    Pwm_SetDutyCycle(PwmConf_PwmChannel_MotorW, 0x4000u);

    /* 边沿通知：AUTOSAR Pwm_EdgeNotificationType 仅支持 RISING / FALLING / BOTH_EDGES（不存在 PWM_PERIOD） */
    /* 注：电机相电流同步采样工程上首选硬件触发（S32K3 eMIOS OPWMT->BCTU->ADC；S32K1 FTM->PDB->ADC） */
    Pwm_EnableNotification(PwmConf_PwmChannel_MotorU, PWM_RISING_EDGE);
}

void PwmNotification_MotorU(void)
{
    /* 周期边界：此回调里触发 Adc 组转换（硬件触发更佳，见 Adc 篇） */
    CurrentSample_Trigger();
}
```

> [!WARNING]
> **占空比满量程与同步采样红线**：AUTOSAR `Pwm_SetDutyCycle()` 以 `0x8000` 表示 100%（而非 `0xFFFF` 或 `100`）；底层是 eMIOS 还是 FTM 由配置映射层消化，应用代码完全一致。另外电机相电流采样切勿依赖软件边沿回调触发 ADC，优先采用硬件触发链路（S32K3xx 用 `OPWMT → BCTU → SAR_ADC`，S32K1xx 用 `FTM → PDB → ADC`）。

## 易错点与陷阱

1. **配置通过但引脚无波形**——现象：万用表量引脚恒定电平。原因：通道与引脚复用没对上（通道-引脚多为固定对应）；或 Port 复用模式没选对；或外设时钟门控未开（S32K1xx 查 `PCC`，S32K3xx 查 `MC_ME`/`MC_CGM`，见 [Mcu/01-时钟初始化](../Mcu模块/01-时钟初始化.md)）。对策：按"时钟→Port 复用→通道映射→周期/占空比"四步排。
2. **同频不同相**——现象：三路 PWM 相位对不齐，电机电流异常。原因：各通道用了不同 Master Bus 或各自计数。对策：同组通道挂同一条 Master Bus、由同一触发同步。
3. **死区配小了**——现象：半桥管子发烫甚至炸管。原因：死区长度小于管子实际关断时间（低温/老化更慢）。对策：按管子数据手册最坏开关时间+裕量设定；示波器双通道实测切换间隙。
4. **分辨率不够还不自知**——现象：占空比小步进没反应。原因：tick 低+周期短，比较值只剩几个台阶。对策：算一遍"每 1% 占空比对应几个 tick"，低于 10 就升 tick 或改周期。
5. **MCAL 与 CDD 争抢同一 FTM/eMIOS 实例或时基**——现象：MCAL Pwm 波形突然变周期或失相。原因：S32K3xx 上 CDD 改写了 MCAL 所用的 eMIOS Master Bus（`MC/MCB`）计数基准，或 S32K1xx 上 CDD 操作同一 FTM 实例的全局分频/写保护寄存器。对策：建立项目级外设/通道/Master Bus 资源规划表，一实例或一通道一个 owner。

> [!CAUTION]
> **量产死区与外设归属红线**：死区长度必须按功率管数据手册的**最坏关断时间（低温/老化）+ 驱动器延迟裕量**计算并在示波器上实测双管关断间隙；同芯片上 S32K1xx 仅有 `FTM`、S32K3xx 仅有 `eMIOS`，同一实例的全局时基/写保护寄存器严禁由 MCAL 与 CDD 双头写入。

## 面试高频题

1. **eMIOS 的 Master Bus 是干嘛的？**

<details>
<summary>点击展开参考答案与解析</summary>

只有特定物理通道支持以 `MC/MCB` 模式充当公共时间基准，多个输出通道共享同一个计数器，既节省寄存器资源又天然同频同相；但挂在同一条 Master Bus 上的通道周期被强制绑定，需要独立变频时必须拆到不同总线。

</details>

2. **OPWMB、OPWMCB 和 OPWMT 差异？**

<details>
<summary>点击展开参考答案与解析</summary>

`OPWMB` 为边沿对齐（带影子缓冲），`OPWMCB` 为中心对齐（对称三角波且支持可编程死区，电机谐波友好），`OPWMT` 则在周期内可编程时刻产生触发输出，用于同步触发 `BCTU / SAR_ADC` 采样。

</details>

3. **FTM 死区怎么工作？要配多长？**

<details>
<summary>点击展开参考答案与解析</summary>

S32K1xx FTM 通过 `FTM_DEADTIME` 硬件死区插入器在互补通道切换时强制双关断一段可配时长；长度必须大于功率管最坏关断时间与门极驱动延时的总和并留足裕量。

</details>

4. **为什么 MCAL 下应用代码感知不到 FTM（S32K1xx）或 eMIOS（S32K3xx）？**

<details>
<summary>点击展开参考答案与解析</summary>

通道映射、时钟源（K1 `SCG/PCC`、K3 `MC_CGM/MC_ME`）与外设模式差异全部封装在 MCAL 配置层，标准 API（如 `Pwm_SetDutyCycle`、`Pwm_SetPeriodAndDuty`）只操作逻辑通道；跨平台移植时只需重新配置 MCAL，无需修改上层应用代码。

</details>

## 延伸

- 本目录：[01-PWM原理](01-PWM原理.md)、[03-TC377-GTM](03-TC377-GTM.md)、[04-MCAL配置要点](04-MCAL配置要点.md)；
- [01-SCG与PCC](../../../02-芯片与体系结构/1-L1基础/S32K平台/时钟系统/01-SCG与PCC.md)——eMIOS 时钟从哪来；
- [01-外设速查表](../../../02-芯片与体系结构/1-L1基础/S32K平台/外设资源清单/01-外设速查表.md)——S32K 定时器通道家底；
- 输入侧姊妹篇：[Gpt/02-Icu输入捕获](../Gpt与Icu/02-Icu输入捕获.md)（SAIC/IPM 模式在此展开）。
