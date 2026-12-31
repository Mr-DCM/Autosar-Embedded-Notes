# 03-S32K-WDOG

> 一句话定位：以 S32K1xx 的 `WDOG_CS`/`TOVAL`/`WIN` 寄存器吃透 **128 kHz LPO_CLK**、128 总线时钟解锁窗口及 `CMD32EN`/`CLK` 坑点，同时厘清 **S32K3xx 使用的是 `SWT`（而非 WWDT）** 及其 `SIRC` 时钟与 `ITR` 双级超时机制。
> 等级：L2 ｜ 前置：[01-看门狗原理](01-看门狗原理.md)

## 原理

### S32K1xx WDOG：寄存器地图与 128 kHz LPO_CLK

S32K1xx 的 WDOG（32 位看门狗模块）围绕 4 个核心寄存器工作：**`WDOG->CS`**（控制/状态）、**`WDOG->CNT`**（计数器 / 解锁与喂狗入口）、**`WDOG->TOVAL`**（16 位超时阈值）和 **`WDOG->WIN`**（16 位可编程窗口阈值）。

> [!WARNING]
> **关键时钟纠偏（`LPO_CLK = 128 kHz`，绝非 `1 kHz`）**：当 `WDOG_CS[CLK] = 0b01`（默认独立低功耗时钟）时，输入时钟是 **`LPO_CLK = 128 kHz`**（1 tick = **7.8125 µs**），**绝非 1 kHz**！开启预分频 **`WDOG_CS[PRES] = 1`** 时执行固定 **`÷256`** 分频，得到 `128 kHz / 256 = 500 Hz`（即 **2 ms/tick**，16 位 `TOVAL` 最大可配约 131 s；若未开 `PRES`，`TOVAL = 1000` 仅 **7.81 ms**，极易瞬间循环复位）。

`WDOG_CS` 关键位域：

| 位 | 含义 | 量产典型值与注意事项 |
|---|---|---|
| `EN` | 看门狗总开关 | 1（启动早期使能） |
| `CLK` | 时钟源选择（`0b01` = `LPO_CLK` 128 kHz） | `0b01`（重配写 `CS` 时**切勿误清为 `0b00` Bus Clock**） |
| `PRES` | 固定 `÷256` 预分频（128 kHz → 500 Hz = **2 ms/tick**） | 长超时场景置 1 |
| `CMD32EN` | 使能 32 位解锁/喂狗写序列 | **必须置 1**，否则 32 位写 `0xB480A602` 喂狗失效 |
| `WIN` | 使能窗口模式：仅当 `CNT > WIN` 且 `< TOVAL` 才合法 | 1（窗口阈值由可编程 **`WDOG->WIN`** 设定） |
| `INT` | 超时先触发中断，**128 个总线时钟后仍强制硬件复位** | 0（若置 1，ISR 仅用于抢存故障现场，**无法取消复位**） |
| `UPDATE` | 是否允许后续重配（`=0` 后锁定至复位） | 开发 1 / 量产按安全策略锁定 |
| `DBG` | 调试器挂起时暂停计数 | 调试 1 / 量产 0 |
| `STOP`/`WAIT` | 低功耗模式下是否继续计数 | 按休眠策略设定 |
| `ULK` / `RCS` | 只读状态位：已解锁标志 / 重配生效完成标志 | 重配流程必须轮询这两位 |

### S32K3xx `SWT`：软件看门狗（并非 WWDT）

S32K3xx 上的看门狗模块名为 **`SWT`（Software Watchdog Timer**，`SWT_0`、`SWT_1`…，**不存在 `WWDT` 模块**，也不存在 `LPO` 时钟）：

- **时钟源**：由 `SIRC`（32 kHz 慢速内部 RC）或 `FIRC` 供给；
- **解锁与喂狗（均写 `SWT->SR`，无独立 `UNLOCK` 寄存器）**：
  - 解除软锁（`SWT_CR[SLK]`）：向 `SWT->SR` 连续写入 `0xC520`、`0xD928`；
  - 固定序列喂狗：向 `SWT->SR` 连续写入 `0xA602`、`0xB480`（亦可选 Keyed Service 伪随机序列）；
- **窗口与双级超时**：
  - 窗口模式（`SWT_CR[WND] = 1`）：32 位向下计数器在低于可编程窗口寄存器 **`SWT->WN`** 时才允许喂狗；
  - **`SWT_CR[ITR]`（Interrupt Then Reset）**：首次超时仅触发中断（并重装载计数器），若在**第二次连续超时**前仍未喂狗才触发硬件复位——它是"首次超时中断 + 二次超时复位"机制，并非"窗口前预警中断"。

> [!TIP]
> **S32K1xx vs S32K3xx 跨代速记**：K1 用 **`WDOG`**（`128 kHz LPO_CLK`，对 `WDOG->CNT` 写 32 位魔数）；K3 用 **`SWT`**（`32 kHz SIRC` / `FIRC`，对 `SWT->SR` 连写两个 16 位魔数，无 `WWDT` 与 `LPO`）。上层 AUTOSAR MCAL `Wdg_SetTriggerCondition(timeout)` 统一以 **毫秒（ms）** 为单位封装差异。

### S32K1xx 重配解锁序列：128 个总线时钟窗口

S32K1xx WDOG32 解锁后必须在 **`128` 个总线时钟**内完成寄存器写入（注：老旧 Kinetis K6x 才是 20 个时钟），标准重配必须关全局中断并配合 `ULK` / `RCS` 握手：

![S32K1xx WDOG 重配与喂狗两种序列](../../_assets/svg/Wdg-03-S32K-WDOG-01.svg)

注意：**解锁魔数（`0xD928C520`）≠ 喂狗魔数（`0xB480A602`）**，写反会立即触发错误复位。

## 双平台硬件单元对照

| 对照项 | S32K1xx（`WDOG`） | S32K3xx（`SWT`） | TC377（`MODULE_SCU` WDT） |
|---|---|---|---|
| 模块数量 | 1 条 `WDOG` | 多路 `SWT`（`SWT_0`..） | 4 条（`WDTCPU0..2` + `WDTS`） |
| 窗口配置 | `WDOG_CS[WIN]` + 可编程 **`WDOG->WIN`** | `SWT_CR[WND]` + 可编程 `SWT->WN` | 硬件无窗口寄存器，靠 WdgM / SBC |
| 超时与中断 | `INT=1` 先中断，**128 总线时钟后仍强制复位** | `SWT_CR[ITR]=1` 首超时中断、二次超时复位 | 统一汇入 SMU 按 `SMU_AGxCF` 裁决 |
| 解锁方式 | `WDOG->CNT = 0xD928C520`（128 拍窗口） | `SWT->SR` 连写 `0xC520`、`0xD928` | Password + Modify 两步序列 |
| 喂狗方式 | `WDOG->CNT = 0xB480A602`（`CMD32EN=1`） | `SWT->SR` 连写 `0xA602`、`0xB480` | `IfxScuWdt_serviceCpuWatchdog(pwd)` |
| 时钟源 | **`LPO_CLK = 128 kHz`**（`PRES` ÷256 → 2 ms/tick） | **`SIRC`（32 kHz）** / `FIRC` | **`fSPB`** 经 `CON1.IRx` 分频 |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| WdgHwUnit | 选择硬件实例 | K1 唯一 `WDOG`；K3 按核选 `SWT_x` | 多路 `SWT` 喂错实例，复位照旧 |
| WdgTimeoutPeriod | 超时周期换算 | 500～2000 ms | K1 误把 `LPO_CLK` 当 1 kHz 算，超时缩水 128 倍 |
| WdgWindowPeriod | 窗口开窗阈值 | `WDOG->WIN` / `SWT->WN` | 开了 `WIN` 却没配 `WDOG->WIN` 值，或早于窗口喂狗 |
| WdgClockReference | 时钟源 | K1 `LPO_CLK`(128 kHz)；K3 `SIRC`(32 kHz) | 重配 `WDOG->CS` 时意外把 `CLK` 清 0 切到 Bus Clock |
| WdgDebuggerEnable | 调试挂起暂停 | 调试 1 / 量产 0 | 量产忘关，调试口挂起可旁路安全监控 |
| WdgSettingMode（休眠） | `STOP`/`WAIT` 策略 | 按休眠唤醒节拍定 | 低功耗期间未同步切换模式或喂狗唤醒节拍 |

## 代码示例

```c
/* S32K1xx：安全重配 WDOG（128 总线时钟解锁窗口，LPO 128kHz + PRES÷256 = 2ms/tick） */
void Wdog_Reconfig(uint16 u16TimeoutMs, uint16 u16WindowMs)
{
    uint16 tovalTicks = (uint16)(u16TimeoutMs / 2u); /* 2 ms/tick */
    uint16 winTicks   = (uint16)(u16WindowMs / 2u);

    DisableInterrupts();                             /* 防止中断打断 128 总线时钟窗口 */
    WDOG->CNT = (uint32)0xD928C520u;                 /* 1. 解锁魔数 */
    while ((WDOG->CS & WDOG_CS_ULK_MASK) == 0u) {}   /* 2. 等 ULK==1 */

    WDOG->TOVAL = tovalTicks;                        /* 3. 配超时与窗口阈值 */
    WDOG->WIN   = winTicks;
    WDOG->CS    = WDOG_CS_EN(1u)      |              /* 使能 */
                  WDOG_CS_CLK(1u)     |              /* 必选 128kHz LPO_CLK，勿清 0！ */
                  WDOG_CS_PRES(1u)    |              /* ÷256 预分频 → 2ms/tick */
                  WDOG_CS_CMD32EN(1u) |              /* 必开 32 位命令，否则喂狗无效！ */
                  WDOG_CS_WIN(1u)     |              /* 启用可编程窗口 WDOG->WIN */
                  WDOG_CS_UPDATE(1u)  |              /* 允许后续重配（量产可清 0 锁定） */
                  WDOG_CS_DBG(1u);                   /* 仅调试构建置 1，量产置 0 */
    while ((WDOG->CS & WDOG_CS_RCS_MASK) == 0u) {}   /* 4. 等 RCS==1 配置生效 */
    EnableInterrupts();
}

/* 运行期喂狗：32 位服务魔数（要求 CS.CMD32EN == 1） */
void Wdog_Feed(void)
{
    WDOG->CNT = (uint32)0xB480A602u;
}
```

## 易错点与陷阱

1. **误把 S32K1xx `LPO_CLK` 当 1 kHz 算**：直接把 `TOVAL` 写成毫秒数（如 `1000`）却不开 `PRES`，实际超时只有 `1000 / 128 kHz = 7.81 ms`，上电即循环复位；对策：牢记 `LPO_CLK = 128 kHz`，开 `PRES=1` 后按 `2 ms/tick` 换算。
2. **写 `WDOG->CS` 漏设 `CMD32EN(1)` 和 `CLK(1)`**：漏了 `CMD32EN` 会让 32 位喂狗 `0xB480A602` 立即失效/复位；漏了 `CLK(1)` 会把时钟切到几十 MHz 的 Bus Clock，几十微秒内即超时复位！对策：构造 `CS` 时显式保留 `CMD32EN(1)` 与 `CLK(1)`，并用 `ULK`/`RCS` 握手。
3. **误以为 `WDOG_CS[INT]` 能"救活"不复位**：在 S32K1xx 上置位 `INT=1` 后，超时虽先进入 ISR，但硬件在 **128 个总线时钟后仍会强制复位**；对策：仅在需要把故障快照写进保留 RAM/NVM 时开 `INT`，切勿指望在 ISR 里喂狗续命。
4. **把 S32K3xx `SWT` 当成 `WWDT` 或直接套用 S32K1xx 代码**：S32K3xx `SWT` 用 `SWT->SR` 分两步写 16 位魔数解锁（`0xC520`→`0xD928`）和喂狗（`0xA602`→`0xB480`），时钟来自 `SIRC`/`FIRC`；对策：分平台封装或使用 RTD `Wdg` 驱动。
5. **开了 `WIN` 却未配置 `WDOG->WIN` 或在任务开头喂狗**：喂狗早于窗口阈值立即触发复位；对策：合理设置 `WIN < 喂狗时间 < TOVAL`，并把喂狗点放在任务周期末端。

> [!CAUTION]
> **S32K1xx 重配 `WDOG->CS` 与 `INT` 位两条硬红线**：① 构造 `WDOG->CS` 时必须显式置位 **`CMD32EN(1)`**（否则 32 位喂狗 `0xB480A602` 失效）与 **`CLK(1)`**（否则切回高速 Bus Clock 瞬间超时复位）；② S32K1xx `WDOG_CS[INT]=1` 仅留 **128 个总线时钟**抢存现场，之后**硬件必然强制复位**，绝不可企图在 ISR 中喂狗续命。

## 面试高频题

1. **S32K1xx `WDOG_CS[INT]` 位和 S32K3xx `SWT_CR[ITR]` 有什么本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

S32K1xx 的 `INT=1` 是"超时先发中断，但 **128 个总线时钟后硬件依然强制复位**"，ISR 只能把故障快照抢存到保留 RAM；S32K3xx 的 `SWT_CR[ITR]=1` 是"**首次超时只发中断**并重装载计数器，若到**第二次连续超时**仍未喂狗才触发硬件复位"。

</details>

2. **S32K1xx 重配 `WDOG` 为什么强调关中断、等 `ULK`/`RCS`，并保留 `CMD32EN` 与 `CLK`？**

<details>
<summary>点击展开参考答案与解析</summary>

解锁后硬件仅开放 `128` 个总线时钟的写配置窗口，必须关中断防止被打断并轮询 `ULK==1` 解锁、写完后再轮询 `RCS==1` 生效；写 `CS` 若漏置 `CMD32EN=1` 会使 32 位喂狗命令失效，漏置 `CLK=1` 会切到几十 MHz 的 Bus Clock 导致微秒级循环复位。

</details>

3. **S32K1xx WDOG 使用 128 kHz `LPO_CLK` 时，如何算出 1 秒超时？**

<details>
<summary>点击展开参考答案与解析</summary>

开启 `WDOG_CS[PRES] = 1`（÷256）后计数频率为 `128 kHz / 256 = 500 Hz`（2 ms/tick），1 秒对应 `TOVAL = 500`；若未开 `PRES`（7.8125 µs/tick），16 位 `TOVAL` 最大仅约 `512 ms`，根本设不到 1 秒。

</details>

4. **S32K3xx 的看门狗模块叫什么？怎么解锁和喂狗？**

<details>
<summary>点击展开参考答案与解析</summary>

模块名为 `SWT`（Software Watchdog Timer，时钟为 `SIRC` 32 kHz / `FIRC`），无独立 `UNLOCK` 寄存器——解除软锁向 `SWT->SR` 依次写 `0xC520`、`0xD928`，固定序列喂狗依次写 `0xA602`、`0xB480`。

</details>

## 延伸

- [01-看门狗原理](01-看门狗原理.md)：窗口/独立时钟的通用地基；
- [04-WdgM联动](04-WdgM联动.md)：喂狗决策上收到 WdgM 之后的变化；
- [01-内核与资源对比](../../../02-芯片与体系结构/1-L1基础/S32K平台/S32K1与S32K3对比/01-内核与资源对比.md)：两代 S32K 的安全外设差异；
- [02-S32K复位流程](../../../02-芯片与体系结构/2-L2进阶/启动流程/02-S32K复位流程.md)：狗咬后从复位向量重新爬起的全过程；
- [01-SCG与PCC](../../../02-芯片与体系结构/1-L1基础/S32K平台/时钟系统/01-SCG与PCC.md)：`LPO_CLK` 在 S32K1xx 时钟系统里的位置。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
