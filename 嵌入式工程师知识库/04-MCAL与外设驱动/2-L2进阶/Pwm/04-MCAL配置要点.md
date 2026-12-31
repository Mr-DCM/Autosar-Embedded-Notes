# 04-MCAL配置要点

> 一句话定位：把 [02-S32K-eMIOS-FTM](02-S32K-eMIOS-FTM.md) 和 [03-TC377-GTM](03-TC377-GTM.md) 两个平台篇收拢到标准接口层——通道类别的"能不能改"、IdleState 的安全语义、通知用法、"改占空比何时生效"，是 Pwm 集成评审的四件套。
> 等级：L2 ｜ 前置：[02-S32K-eMIOS-FTM](02-S32K-eMIOS-FTM.md)、[03-TC377-GTM](03-TC377-GTM.md)

## 原理

### PwmChannelConfigSet：配置期的一切从这开始

EB tresos 里 Pwm 模块的主容器叫 **PwmChannelConfigSet**——所有通道定义（周期/占空比/极性/空闲态/类别/通知）都挂在这个容器下，Generate 后变成 `Pwm_Cfg.c` 里的通道表。它回答的是**配置期**问题："这路 PWM 生来是什么样"。**运行期想改占空比/周期，唯一合法路径是标准 API**（Pwm_SetDutyCycle / Pwm_SetPeriodAndDuty），直接改生成表或寄存器都是歪路（下次 Generate 会被覆盖，且绕过影子寄存器会出毛刺）。

### 通道类别：能不能改周期是生下来决定的

| PwmChannelClass | 周期可变？ | 语义直觉 |
|---|---|---|
| PWM_FIXED_PERIOD（+ACTIVE_HIGH/LOW 变体） | 否 | 周期定死，只能改占空比——绝大多数负载（灯/风扇）够用 |
| PWM_VARIABLE_PERIOD（+变体） | 是 | 允许 Pwm_SetPeriodAndDuty 运行时换频率——变频率需求（如谐振控制）才用 |

为什么标准要这样分：可变周期通道的底层实现要支持周期+占空比原子更新（双影子），资源与风险都更高；把"不需要的"锁死在固定类，是在配置期消灭一类误用。

### 占空比/周期修改的合法路径与时序

![运行期改占空比：立即生效 vs 周期边界生效](../../_assets/svg/Pwm-04-MCAL配置要点-01.svg)

**"何时生效"没有放之四海的答案**：SWS 对相关条款的要求与各驱动实现（TC377 GTM 影子装载策略、S32K eMIOS 通道更新策略）存在细节差异——工程上以**两点收敛**：① 假设默认在周期边界生效（安全预期）；② 关键路径用示波器实测一次"改值→波形变化"延迟，写进集成记录。对"本周期必须生效"的强需求，去驱动文档里找立即更新选项，找不到就别硬扛。

> [!TIP]
> **占空比刻度与并发单写者原则**：AUTOSAR `Pwm_SetDutyCycle(Ch, Duty)` 的 `Duty` 固定采用 **`0x0000`（0%）～`0x8000`（100%）** 定标，与周期 tick 数值完全解耦——直接传 `50` 当 50% 只会输出 `0.15%` 占空比！此外同一通道严禁多任务/中断并发写入，务必保持“单 Owner”写入或加临界区保护。

### IdleState 与通知

- **IdleState**：`Pwm_SetOutputToIdle` 后引脚进入的电平，以及未启动时的默认输出。它的语义是**安全态**——停机、故障、DeInit 都落到这里。配错方向=停机时执行器反而全开（见易错点）。
- **通知类（Notification）**：`Pwm_EnableNotification(Ch, PWM_RISING_EDGE / PWM_FALLING_EDGE / PWM_BOTH_EDGES)`（AUTOSAR `Pwm_EdgeNotificationType` 仅定义这三种边沿枚举，无 `PWM_PERIOD`）——到沿回调。典型用途：辅助边沿事件同步（注意电机电流同步采样首选硬件触发链直达 Adc，见 [Adc/03-S32K-ADC-BCTU](../Adc/03-S32K-ADC-BCTU.md)）。与 [Gpt](../Gpt与Icu/01-Gpt定时器.md) 一样：Enable 是独立开关，且通知在中断上下文执行。

> [!CAUTION]
> **安全停机禁令**：停机或故障保护路径**严禁用 `Pwm_SetDutyCycle(Ch, 0u)` 替代 `Pwm_SetOutputToIdle(Ch)`**！前者仍停留在运行态并受影子装载延迟影响，后者才是确定性切入 `PwmIdleState` 安全电平的接口；同时务必把 `PwmPolarity`、`PwmDutycycleDefault` 与 `PwmIdleState` 三列并排联审，配反极性会导致上电瞬间或停机后执行器反而全速打开。

## 双平台硬件单元对照

| 通用概念 | TC377（GTM 路线） | S32K（eMIOS/FTM 路线） |
|---|---|---|
| 更新装载机制 | TOM/ATOM 影子寄存器，周期边界装载为主 | eMIOS 缓冲通道下周期生效；FTM 装载点可选 |
| 周期边界同步 | 多通道可共享时基，边界天然对齐 | 同 Master Bus 通道边界对齐 |
| 立即更新能力 | 以驱动/GTM 更新位为准 | 以通道模式/装载配置为准 |
| 通知中断路径 | GTM 中断节点→SRC→CPU | eMIOS/FTM→NVIC |
| 空闲态实现 | 通道强制输出配置电平 | 通道强制输出配置电平 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| PwmChannelClass | 固定/可变周期（决定运行期能力） | 默认 FIXED | 评审默认全 FIXED，临时要变频的通道没配 VARIABLE，功能砍半 |
| PwmPeriod | 周期（tick） | 按 tick 频率换算 | VARIABLE 通道运行时上限=计数器位宽 |
| PwmDutycycleDefault | 初始占空比 | 0（安全） | 非 0 初值，上电执行器瞬间动作 |
| PwmIdleState | 空闲电平 | 执行器关断侧 | 与极性联动想清楚，两处都要审 |
| PwmNotification | 通知类型+回调 | `PWM_RISING_EDGE` / `PWM_BOTH_EDGES` | 只配了回调没写 Enable 逻辑，通知静默（注意无 `PWM_PERIOD` 枚举） |
| Pwm_SetDutyCycle（API） | 改占空比（0～0x8000） | 运行时 | 单位不是百分比；并发上下文调用要加锁策略 |
| Pwm_SetPeriodAndDuty（API） | 改周期+占空比 | 仅 VARIABLE 类 | 对 FIXED 通道调用=配置错误（DEV_ERROR） |
| Pwm_SetOutputToIdle（API） | 切空闲态 | 故障/停机路径 | 用"设 0 占空比"替代它——慢一步且不改变状态语义 |

## 代码示例

```c
/* 一段覆盖四件套的典型应用：变频风扇（可变周期通道）+ 安全停机 */
void App_FanSet(uint16 freqHz, uint8 dutyPercent)
{
    uint16 period; uint16 duty;
    if ((freqHz == 0u) || (dutyPercent > 100u)) { return; }

    /* 周期 tick = 通道 tick 频率 / 目标频率（假设 tick=1MHz） */
    period = (uint16)(1000000u / freqHz);
    /* AUTOSAR Pwm 占空比固定为 0x0000(0%)～0x8000(100%)，与 Period 数值解耦 */
    duty   = (uint16)(((uint32)dutyPercent * 0x8000u) / 100u);

    Pwm_SetPeriodAndDuty(PwmConf_PwmChannel_FanVar, period, duty); /* 合法：该通道配了 VARIABLE_PERIOD */
}

void App_FanStopSafe(void)
{
    Pwm_SetOutputToIdle(PwmConf_PwmChannel_FanVar);   /* 直接落空闲态（配置成关断电平） */
}

/* 边沿通知：与 PWM 同步的轻量钩子 */
void PwmNotification_FanVar(void)
{
    FanSync_Flag = 1u;    /* 只做标记，重活回任务层 */
}
```

> [!WARNING]
> **通知静默与类别错误高发点**：配置里填了回调函数名却从不触发，十有八九是忘了在初始化流程显式调用 `Pwm_EnableNotification()`；对配置为 `PWM_FIXED_PERIOD` 的通道调用 `Pwm_SetPeriodAndDuty()` 则会触发 `DET` 错误或静默失效。

## 易错点与陷阱

1. **改占空比"不生效"/半周期生效**——现象：设值后波形下个周期才变（或当场跳变有毛刺）。原因：实现采用影子装载（周期边界生效）或立即装载策略，与预期不符。对策：预期按"周期边界生效"管理；强需求查驱动立即更新选项；实测记录延迟。
2. **FIXED 通道调 SetPeriodAndDuty**——现象：开发期报参数/开发错误或干脆无效。原因：通道类别没配 VARIABLE_PERIOD。对策：需求评审时就把"哪些通道要变频"定下来，配置一次到位。
3. **用 SetDutyCycle(0) 当停机**——现象：故障停机路径偶发半拍延迟或电平不确定。原因：占空比 0 仍处于"运行态"，不是安全态语义。对策：停机/故障统一走 `Pwm_SetOutputToIdle`。
4. **IdleState 配成"开"**——现象：停机后风扇满转/灯全亮。原因：空闲电平与极性组合想反了。对策：空闲态选执行器关断侧；评审表格里"极性+空闲态"两列一起看。
5. **多上下文并发 SetDutyCycle**——现象：占空比偶发跳变。原因：任务与中断同时改同一通道。对策：单 owner 原则——一个通道只有一个写入者（或经同一互斥层）。
6. **通知永远不进**——现象：回调函数在配置里指了名，运行时从不进。原因：没调 `Pwm_EnableNotification`（Pwm 没有"Init 即开通知"的默认）。对策：启动流程里显式 Enable，与 [Gpt 的坑](../Gpt与Icu/01-Gpt定时器.md)同源同解。

## 评审清单（Pwm 集成四件套）

1. 每路通道：类别（FIXED/VARIABLE）与运行期需求是否匹配？周期/默认占空比/极性/空闲态四项有人逐路签字？
2. 变频通道：是否用到 SetPeriodAndDuty？周期上限（位宽×分辨率）有没有核算？
3. 停机/故障路径：是否统一走 SetOutputToIdle？空闲电平是否=执行器安全侧？
4. 通知：Enable 调用点明确？回调是否只做轻量标记？通道写入者是否唯一？

## 面试高频题

**Q1：PwmChannelClass 的 FIXED_PERIOD 与 VARIABLE_PERIOD 有什么区别？为什么标准要分两类？**

<details>
<summary>点击展开参考答案与解析</summary>

`FIXED_PERIOD` 通道的周期在配置期固定，运行期只能用 `Pwm_SetDutyCycle` 改占空比（绝大多数灯光/风扇负载够用）；`VARIABLE_PERIOD` 才允许运行期调用 `Pwm_SetPeriodAndDuty` 动态变频。分开的原因在于可变周期通道底层往往需要周期+占空比双影子原子更新机制，资源与毛刺风险更高——把不需要变频的通道在配置期锁死为固定类，能提前消灭误用（对固定周期通道调 `Pwm_SetPeriodAndDuty` 会触发开发错误）。

</details>

**Q2：运行期改占空比什么时候生效？为什么有时看到毛刺？**

<details>
<summary>点击展开参考答案与解析</summary>

取决于驱动配置的装载策略：常见默认方式是写影子寄存器并在周期边界装载——本周期完整跑完、下周期无缝切换新占空比；若驱动/硬件配成了立即装载，在半个周期处切换就会产生毛刺或脉冲截断风险。工程收敛两点：默认按“周期边界生效”管理预期，关键路径用示波器实测一次“改值→波形变化”延迟写进集成记录；确需本周期立即生效时再核查驱动立即更新配置项。

</details>

**Q3：为什么故障停机要用 `Pwm_SetOutputToIdle` 而不是 `Pwm_SetDutyCycle(Ch, 0)`？**

<details>
<summary>点击展开参考答案与解析</summary>

占空比设为 `0` 仍处于“运行态”语义——经影子装载路径可能滞后至下周期才生效，且停机电平逻辑语义模糊；`Pwm_SetOutputToIdle` 是显式的安全态切换，使停机、故障及 `DeInit` 一致落到 `PwmIdleState`。审核时须将 `PwmIdleState` 与 `PwmPolarity` 联动检查，确保对应外部执行器的物理关断侧。

</details>

**Q4：配了 Pwm 通知回调却从不进，先查什么？**

<details>
<summary>点击展开参考答案与解析</summary>

1. 先查启动路径是否显式调用了 `Pwm_EnableNotification(Ch, EdgeType)`（Pwm 没有“Init 即开启通知”的默认行为，且仅支持 `PWM_RISING_EDGE`、`PWM_FALLING_EDGE`、`PWM_BOTH_EDGES` 三种边沿枚举）；
2. 再查底层 GTM/eMIOS/FTM 中断路由与优先级是否使能；
3. 同时确认回调只做轻量标记（运行于中断上下文），通道写入遵循单 Owner 原则；若用于电机电流同步采样，更推荐走硬件触发链直达 `Adc`（如 S32K3 eMIOS `OPWMT` → `BCTU`）。

</details>

## 延伸

- 本目录他篇：[01-PWM原理](01-PWM原理.md)、[02-S32K-eMIOS-FTM](02-S32K-eMIOS-FTM.md)、[03-TC377-GTM](03-TC377-GTM.md)；
- 更新机制的硬件根基：[02-TOM与ATOM](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/02-TOM与ATOM.md)、[03-与MCAL-Pwm的关系](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/03-与MCAL-Pwm的关系.md)；
- 通知的近亲：[Gpt/01-Gpt定时器](../Gpt与Icu/01-Gpt定时器.md)（Enable/Start 配对习惯）；
- 触发链下游：[Adc/03-S32K-ADC-BCTU](../Adc/03-S32K-ADC-BCTU.md)——PWM 通知之外，硬件触发直达采样的正解。
