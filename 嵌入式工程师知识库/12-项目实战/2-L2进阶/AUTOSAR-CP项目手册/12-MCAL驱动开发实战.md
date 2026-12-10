# 12-MCAL驱动开发实战

> 一句话定位：以英飞凌 TC3xx 平台为例，讲透 MCAL 各底层驱动配置要点、EB tresos 与工程集成、GTM→EVADC→DMA 硬件触发采样全链路及七步寄存器级排障方法。
> 等级：L2 ｜ 前置：[01-MCAL分层位置](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/01-MCAL分层位置.md)、[03-配置与生成流程](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/03-配置与生成流程.md)、[02-EB-tresos](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/02-EB-tresos.md) ｜ 来源：[《AutoSAR CP开发学习资料》第12章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-12-章-MCAL-驱动开发)

## 1. 本章在项目中的位置

MCAL 位于 AUTOSAR CP 最底层，只操作芯片寄存器与引脚，为上层 BSW 与 IoHwAb 提供硬件抽象。本章沉淀 Port、Adc、Pwm/GTM、Dma 与中断路由的量产配置及排障流程；底层原理详见 [01-MCAL分层位置](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/01-MCAL分层位置.md) 与 [02-EB-tresos](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/02-EB-tresos.md)。

## 2. 实施步骤 / 配置流程

### 2.1 MCAL 总览与工具链工程集成

- **模块职责边界**：Port/Dio/Mcu/Adc/Pwm/Icu/Gpt/Spi/Dma 位于芯片抽象最底层，不认识 CAN 报文或诊断服务，只面向寄存器与引脚；上层 BSW 与复杂驱动均依赖这些底层模块（如 Can 依赖 Mcu 时钟与 Port 复用，SBC 依赖 Spi，模拟采集链路依赖 Adc + Dma）。
- **配置与集成流程**：MCAL 通常在 **EB tresos**（或通过 DaVinci 导入 EB tresos 接口）完成参数配置并生成 `*_PBcfg.c` 等静态配置代码；多核场景下需在每个执行 DMA 初始化的核上完成初始化校验，外设中断优先级与服务目标通过 `Irq<ModuleName>PrioConfig` 与 `Irq<ModuleName>TosConfig` 容器协同生成。

### 2.2 Port / Dio 配置要点

以输入引脚 `P00.7` 为例，Port 通用配置要点如下：

| 配置项 | 配置值 | 生成代码证据 |
| --- | --- | --- |
| P00.7 方向 / 模式 / 上下拉 | 输入 / GPIO / 无上下拉 | `Port_PBcfg.c`：Port0 Pin7 = `PORT_PIN_IN` + `PORT_PIN_IN_NO_PULL` |

- **GTM 输入路由特性**：GTM 通过 `TIMINSEL` 路由直接读取引脚输入线，Port 侧只需保证**输入模式**，无需配置复用功能——排查“测不到信号”时不要先怀疑 Port 复用未配。
- **悬空风险**：无上下拉输入在传感器未上电或复位期间引脚悬空，可能产生杂散测量值，工程上需按硬件电路评估是否开启上拉/下拉。

### 2.3 Adc 硬件触发采样链配置（GTM → EVADC → DMA）

典型硬件触发采样链路为：**GTM ATOM1_4 产生内部 PWM（不出引脚）→ EVADC G8 队列监听触发 → 13 通道自动转换 → 末结果寄存器事件 → Interrupt Router → DMA 整块搬运 → 应用 1ms 轮询读取**。

#### 1）七步硬件通路详解

1. **PWM 发生器 ATOM1_4**：`TimerId = 0x104`（Bit[15:8]=模块 1，Bit[7:0]=通道 4）；`CN0/CM0/SR0 = 10000 ticks`、`CM1/SR1 = 5000`（50% 占空比）；`CTRL = 0x80000002`（`MODE=SOMP` 即 Signal Output Mode PWM、时钟 `cmu_clk0 = 100MHz`）。
2. **GTM 内部路由（不出引脚）**：`GTM_ADCTRIG1OUT1 = 0x505`（ADC Trigger 1 Output Select，每 4 位一个 `SELx`，`SEL8=5 / SEL10=5` → G8/G10 的 Trigger1 源 = `ATOM1_4`）。**双证据证明不出引脚**：`TOUTSEL0~5` 全 0（出引脚必须经 TOUT 选择器）且 Port 无 GTM 复用配置——“内部信号”与“引脚”是两个独立并联选择器，波形照常产生但不引出。
3. **ADC 队列监听**：`G8QCTRL = 0x2900`（`XTSEL=9` 选 `GTM_TRIG1`、`XTMODE=0b01` 下降沿外部触发、`XTLVL=0` 为当前触发信号电平只读状态位；注：触发重叠时的 cancel-repeat 属于组仲裁抢占模式 `ADC_GROUP_REPL_ABORT_RESTART`，非 `XTMODE` 位域）；`G8QMR = 0x5`（`ENTR=1`）。13 通道中仅队首条目 `EXTR=1` 等待硬件触发，一次下降沿释放一次队列，13 通道按序串行转换；每条目 `RF=1` 转完自动回队尾。13 通道→结果寄存器映射 `{逻辑, 物理, RES}` 为 `(1,0,0)(2,4,1)(8,1,2)…(7,15,12)`。
4. **末结果寄存器完成事件**：触发 DMA 的是**末结果寄存器 `RES12` 的 Result Event**（`RCR[12].SRGEN=1`），此时 13 个结果已全部就绪，保证 DMA 数据一致性。事件经 `REVNP0/1 = 0x33333333` 路由到 `SR3`（每组 4 个服务请求节点，`SR3` 专用于 DMA 模式结果事件）。
5. **Interrupt Router 绑定 DMA**：`SRC_VADC_G8_SR3.B.TOS = 1`（目标=DMA）+ `SRPN = 4`（=DMA 通道号）+ `SRE = 1`。TC3xx 的 DMA 通道无软件可选请求源字段，外设与 DMA 通道绑定完全由 SRC 完成（`Dma_ChEnableHardwareTrigger` 只置 `TSR.ECH`）；同理 SPI2 RX/TX 配 `SRPN=7/6` 对应 DMA 通道 `7/6`。
6. **DMA 整块搬运**：`SADR = 0xF0022700`（G8 RES0 起始）→ `DADR = AdcBuff2`；`ADICR = 0x08306688`（源/目的自增 + 双侧循环缓冲 `CBLS/CBLD=6` 即 64B）；`CHCFGR = 0x005c0001`（`RROAT=1` 事务完成后复位硬件请求、`BLKM=4` 块模式、32 位宽）。Buffer 定义 `Ifx_EVADC_G_RES AdcBuff2[16] __attribute__((aligned(64)))` 与 64B 循环缓冲严格对齐。
7. **应用层读取**：`IoHwAdc_Cyclic1ms` 无锁读取 `AdcBuff2[n].B.RESULT`（DMA 写、CPU 只读，无需加锁）。

#### 2）软件触发组官方约束对照（`AdcGroupTriggSrc`）

| 参数 / 约束项 | `ADC_TRIGG_SRC_SW`（软件触发） | `ADC_TRIGG_SRC_HW`（硬件触发） |
| --- | --- | --- |
| 使能前提 | 仅在 `AdcEnableStartStopGroupApi` 使能时合法 | 需调用 `Adc_EnableHardwareTrigger` 布防 |
| `AdcHwExtTrigSelect` | **必须**为 `ADC_TRIG_NONE` | **不得**为 `ADC_TRIG_NONE` |
| `AdcHwExtGateSelect` | **必须**为 `ADC_GATE_NONE` | 按硬件门控需求配置 |
| 组抢占语义 | 高优先级组打断低优先级组按 `ADC_GROUP_REPL_ABORT_RESTART` 作废重启整轮，流式模式已写入缓冲的旧轮数据不受影响 | 同左 |

#### 3）序列时长校核与关键寄存器速查表

- **时序校核**：$f_{\text{ADC}} = 160\text{MHz}/(6+1) \approx 22.9\text{MHz}$（$t_{\text{ADCI}} \approx 43.75\text{ns}$）；采样相 `STC=10` → $t_S = (2+10)\times t_{\text{ADCI}} \approx 525\text{ns}$；单通道约 `27~28 tADCI ≈ 1.2µs`；13 通道总耗时约 `15~16µs ≪ 100µs`（占用 ～16%，余量 >6 倍）。
- **合理性评估与复核项**：时序余量充足、10kHz 采样与 1ms 读取匹配、CPU 零中断参与、`RROAT=1`+末寄存器触发保证一致性；工程复核需关注：G10 组半配置（`AdcBuff4` 恒 0 仍对外输出）、“孤儿”DMA 完成中断（每秒 2 万次无人处理的服务请求）、同轮通道间依次差 `1.2µs`（需同刻采样须开同步转换）、`MCU_SYSCLK_FREQ=20` 与实际 `fSRI≈100MHz` 不符。

| 寄存器 / 参数 | 配置值 | 关键解码 | 作用 |
| --- | --- | --- | --- |
| `Pwm TimerId` | `0x104` | 模块 1 通道 4 | `ATOM1_4` |
| `ATOM_CH_CTRL` | `0x80000002` | `MODE=2(SOMP)`, `CLK_SRC=0` | Signal Output Mode PWM，时钟=`cmu_clk0(100MHz)` |
| `CN0 / CM0 / SR0` | `10000 (0x2710)` | `10000 ticks @100MHz` | 周期 `100µs` |
| `CM1 / SR1` | `5000 (0x1388)` | `50%` | 下降沿每 `100µs` 一次 |
| `CCUCON0` | `0x17230113` | `GTMDIV=1`（选择 `2×fSPB`，`SPBDIV=3`） | `fSPB = 150MHz/3 = 50MHz → fGTM = 2×fSPB = 100MHz` |
| `GTM_CMU GCLK_NUM/DEN` | `1 / 1` | 不分频 | 全局 CMU 时钟=`fGTM` |
| `GTM_CMU_CLK_0~7_CTRL` | `0x0` | `CLK_CNT=0(÷1)` | `cmu_clk0..7 = 100MHz` |
| `GTM_CMU_CLK_EN` | `0x0080aaaa` | `CLK0~7 + FXCLK` 全使能 | 时钟门控打开 |
| `GTM_ADCTRIG1OUT1` | `0x505` | `SEL8=5`, `SEL10=5` | G8/G10 的 Trig1 源=`ATOM1_4` |
| `TOUTSEL0~5` | 全 `0` | 无引脚输出 | PWM 仅内部路由 |
| `G8QCTRL` | `0x2900` | `XTSEL=9(GTM_TRIG1)`, `XTMODE=0b01`, `XTLVL=0(只读)` | 下降沿外部触发（`XTLVL` 为当前触发信号电平只读状态位） |
| `G8QMR` | `0x5` | `ENTR=1`, `ENGT=01` | 外部触发使能、门常开 |
| 队列条目 | 首条 `EXTR=1`，全部 `RF=1`，末条 `ENSI=1` | — | 队首等触发、序列自动重填 |
| `SEVNP` | `0x210` | `RS0/1/2→SR0/1/2` | 源事件节点（CPU 中断备用） |
| `REVNP0 / 1` | `0x33333333` | 全部结果事件→`SR3` | `SR3`=DMA 请求节点 |
| `RCR[12]` | `SRGEN=1` | 仅末结果寄存器 | 每序列仅 1 次服务请求 |
| `SRC_VADC_G8_SR3` | `TOS=1, SRPN=4, SRE=1` | `TOS=DMA`, `SRPN=DMA通道号` | 路由到 DMA 通道 4 |
| `SRC_VADC_G10_SR3` | `TOS=1, SRPN=8` | 同上 | 路由到 DMA 通道 8 |
| `DMA ch4 SADR/DADR` | `0xF0022700 / AdcBuff2` | G8 RES0 起 64B | 源=结果寄存器，目的=自定义 buffer |
| `DMA ch4 ADICR` | `0x08306688` | `INCS/INCD=1`, `CBLS/CBLD=6(64B)`, `SCBE/DCBE=1`, `INTCT=0b10` | 双侧循环缓冲块搬运 |
| `DMA ch4 CHCFGR` | `0x005c0001` | `TREL=1`, `BLKM=4`, `RROAT=1`, `CHMODE=1`, `CHDW=32bit` | 块传输、事务后复位请求 |
| `DMA ch4 TSR` | `ECH=1` | 硬件触发使能 | 等待 ADC 服务请求 |
| `G8ANCFG` | 需核对芯片寄存器快照（注：`0x00300004` 二进制仅 3 个 `1` 位，其中 `DIVA[4:0]=4`，数学上不可能同时编码 `DIVA=6`, `RPE=1`, `ACSD=3`） | 若配置 `DIVA=6`（`0x06`） | `fADCI = 160/(6+1) ≈ 22.9MHz`（若 `DIVA=4` 则为 `160/5 = 32MHz`） |

#### 4）七步分层排查表与初始化顺序

软件仅在初始化时通过 `BswM 用户规则 → IoHwAdc_Setup_Init → Adc_EnableHardwareTrigger(组ID) → Adc_lStartHwConversion`（写 `QCTRL` → 循环压 13 条 `QINR` → 写 `QMR.ENTR=1`）完成“上膛”。排查“结果寄存器无值”时，先用 **`QSR.FILL` 是否循环变化** 一分为二（恒 13=触发链问题；循环变化=结果/DMA 侧问题）：

| 步 | 检查项 | 地址 / 寄存器 | 期望值 / 判据 | 不满足说明什么 |
| --- | --- | --- | --- | --- |
| ① | PWM 在跑吗 | `GTM_ATOM1_CH4_CN0 = 0xF01E8A18` | 值在 `0~10000` 循环变化 | 不动 → `Pwm_Init` 未执行或通道未初始化 |
| ② | GTM→ADC 路由生效吗 | `GTM_ADCTRIG1_OUT1 = 0xF019FE4C` | 读回 `== 0x00000505` | 为 0 → `Mcu_Init` 未跑或 GTM 时钟未开 |
| ③ | 组“布防”了吗 | `EVADC_G8_Q0_QMR = 0xF0022504` | `== 0x5`（`ENTR=1`） | `=0` → `Adc_EnableHardwareTrigger` 未调用 |
| ③' | 队列挂满了吗 | `EVADC_G8_Q0_QSR = 0xF0022508` | `FILL[3:0]=13`、`EMPTY[5]=0` | `FILL=0` → 队列未填充 |
| ④ | **触发到了吗（关键分界）** | `EVADC_G8_Q0_QSR`（同上） | `FILL` 在 `13↔0` 循环；`EV[8]=1` | 恒 13 → 查①②与 `QCTRL(0xF0022500)==0x2900` |
| ⑤ | 转换器在转吗 | `EVADC_G8_ARBCFG = 0xF0022480` | `ANONS[17:16]=0b11`；`BUSY/SAMPLE` 跳变 | `ANONS≠11` → 内核未上电或未校准 |
| ⑥ | 结果有效吗 | `RES0 = 0xF0022700` 起（`RES0..12`） | `bit31 VF=1`；`CHNR[24:20]`=末通道号 | `VF` 恒 0 → 转换未发生（回④⑤） |
| ⑦ | DMA 侧通了吗 | `SRC_VADC_G8_SR3 = 0xF00386FC`；`AdcBuff2` | `TOS=1/SRPN=4/SRE=1`；`AdcBuff2` 非 0 变化 | `RES` 有值但 `AdcBuff2` 空 → 问题在 DMA/SRC |

- **PWM 启动与初始化正确顺序**：`Pwm_17_GtmCcu6_Init` 内部按“复位 AGC 防毛刺 → 清中断 → 写通道参数 → `FUPD_CTRL + HOST_TRIGGER` 搬移影子寄存器 → 直接写 AGC `ENDIS_STAT/OUTEN_STAT`”五步点火，返回即输出 10kHz/50% 波形。系统初始化必须严格遵循：**`Mcu_Init`（时钟+路由）→ `Pwm_Init`（点火）→ `ADC 布防`**。

### 2.4 GTM 模块规划流程（Pwm / Icu / Gpt 通用）

GTM 包含 **TOM/ATOM**（PWM 输出与 ADC 触发）、**TIM**（Icu/Gpt 输入测量：`TPWM` 测周期占空比、`TPIC` 脉冲计数）、**CMU**（时钟分发）及 **TIMINSEL/TOUTSEL/ADCTRIG**（路由选择器）。配置顺序固定为：
1. **资源分配**：明确通道归属（如 `McuGtmTimChannelAllocationConf` 划分 Pwm/Icu/Gpt 与触发通道）；
2. **信号路由**：配置 `TIMINSEL`（输入到 TIM）、`TOUTSEL`（出引脚）或 `ADCTRIG`（内部触发 EVADC）；
3. **工作模式**：按需求设定 `TPWM` / `TPIC` / `SOMP` 等模式及对应时钟源。

### 2.5 Dma 与 SRC 中断路由配置

- **TC3xx DMA 三要素**：
  1. **绑定全靠 SRC**：DMA 通道无软件请求源字段，`SRC_<Module>_<Srn>` 的 `TOS=1(DMA) + SRPN=DMA通道号 + SRE=1` 即完整绑定（`Dma_ChEnableHardwareTrigger` 只置 `TSR.ECH`）；
  2. **`RROAT=1` 整块搬运**：事务完成后再复位硬件请求，单次请求完整搬完 64B，避免中途被打断；
  3. **循环缓冲对齐**：`CBLS/CBLD=6`（64B）对应 Buffer 必须 64 字节对齐（`__attribute__((aligned(64)))`），防止写穿相邻变量。
- **Dma UM 官方硬约束**：
  - **禁止 Polling 检测 DMA 事件**：通道事件与错误事件必须走中断（通道中断 + 资源分区中断 + `GPSR00` 错误中断，且 `GPSR00` 须调用 `Dma_MEInterruptDispatcher`）；
  - **`Dma_ChUpdate` 禁止态**：严禁对 `active / pending / halted` 状态通道更新 TCS 或写入保留/只读位；
  - **TRL 与访问保护**：开启 `DmaTcsInterruptTransactionLoss`（`ETRL` 位）监控事务丢失；安全相关通道须配置 `ACCEN` 访问保护；
  - **多核校验**：`Dma_InitCheck` 须在每个执行 DMA 初始化的核上各调用一次。
- **TOS/SRPN 配置映射**：MCAL 外设模块生成的 `Irq<ModuleName>PrioConfig`（`Irq<Module><SrnName>Prio` 取值 `0~255`，**每个 SRN 优先级必须唯一**）与 `Irq<ModuleName>TosConfig`（服务目标 CPU/DMA）参与宏生成，**禁止改容器名**。

## 3. 关键时序与图

### 12.3 Adc

![ADC 硬件触发采样链](assets/ch12-1.svg)
> 图：展示 `Pwm(ATOM1_4)` → `GTM_ADCTRIG1OUT1` 内部路由 → `EVADC G8` 13 通道队列转换 → `RES12` 末结果事件 → `SRC` → `DMA ch4` 64B 块搬运至 `AdcBuff2` 的零中断全硬件采样链路。

![GTM 到 ATOM 时钟树](assets/ch12-2.svg)
> 图：展示从 20MHz 晶振经 System PLL(150MHz)、`CCUCON0.GTMDIV=1`（按手册选择 `2×fSPB`，配合 `SPBDIV=3` 得 `fSPB=50MHz → fGTM=100MHz`）、`CMU_CLK0(÷1)` 到 `ATOM1_4`（100MHz / 10000 ticks = 100µs 触发周期）的时钟分频链路。

## 4. 常见问题汇总

### 4.1 休眠不掉电：SPI/DMA 中断未配置致 SBC 初始化失败

- **问题**：CANoe 停发网络管理报文且收发器已切 Sleep 后，为何 ECU 仍未掉电？
- **现象**：CANoe 停发 NM 报文后 MCU 未掉电、静态电流仍在；测量 INH 引脚通信时约 11V，准备下电（TJA1145 已切 Sleep）后仍为 2.1V（正常应为 0V），`VPRE` 仍被拉高，SBC 未进入休眠。
- **根因**：下电序列最后需 MCU 经 SPI 向 SBC 发送切休眠命令，但工程中 **SPI 与 DMA 的中断及中断初始化流程未配置/未添加**，且 OS 仅自动使能 timer ISR 源，导致 SBC 驱动初始化失败（对应 Spi UM `SPI_E_DMA_CHANNEL_NOT_CONFIGURED(0x67)`），切休眠 SPI 命令未能发出。
- **解决**：补全 SPI 与 DMA 的中断配置（含 `Irq*PrioConfig/TosConfig` 及中断源使能初始化流程），确保 SBC 驱动初始化通过后再验证下电时序。
- **预防**：凡依赖 Spi/Dma 等外设中断的模块（如 SBC、外部执行器），集成阶段必须对照外设 UM 初始化序列核对中断与时钟前置条件。

### 4.2 ADC 硬件触发链结果全 0：布防未执行与调试器清 VF

- **问题**：GTM 硬件触发 ADC 链路配置检查无误，但结果寄存器恒为 0 或永不刷新时如何定位？
- **现象**：`ATOM1_4` 触发源、G8 队列与 DMA 目标看似配置正确，但 `RES0..RES12` 恒 0 或不更新，且 `EVADC_G8_Q0_QSR.FILL` 恒等于 13（队列满）。
- **根因**：由两个独立原因单独或叠加导致：① **初始化顺序/布防错位**——`Adc_EnableHardwareTrigger` 布防执行在 `Pwm/GTM` 初始化之前，布防后无触发下降沿到来导致队列满停滞（`QSR.FILL` 恒 13 是典型指纹）；② **调试器读副作用**——CPU/调试器读取 `RES` 寄存器会自动清除 `VF`（Valid Flag），Memory 窗口开启自动刷新会导致程序与人眼均判“无新结果”。
- **解决**：① 严格按 **`Mcu_Init`（时钟+路由）→ `Pwm_Init`（点火）→ `ADC 布防`** 顺序初始化；② 调试期关闭调试器对 `RES` 寄存器区域的自动刷新，改为观察 DMA 搬运后的 RAM 变量 `AdcBuff2`；③ 将 `QSR.FILL` 恒 13 作为先查布防与触发链、后查 DMA 的固定判据。
- **预防**：在架构评审与下板调测清单中固化“先时钟路由、再触发源点火、最后 ADC 布防”时序铁律，并禁止在调试脚本/IDE 中常驻轮询外设带读清标志的寄存器。

## 5. 踩坑清单 / 经验法则

- [ ] **严格遵守初始化顺序**：必须先 `Mcu_Init`（开时钟与路由），再 `Pwm_Init`（ATOM 点火输出），最后执行 `Adc_EnableHardwareTrigger`（ADC 队列布防），否则首轮触发丢失且队列卡死在 `FILL=13`。
- [ ] **禁止调试器自动刷新 `RES` 寄存器**：读 EVADC `RES` 寄存器会清除 `VF` 标志，观察采样结果请直接查看 DMA 目标内存（如 `AdcBuff2`）。
- [ ] **先看 `QSR.FILL` 再查 DMA**：排查硬件触发 ADC 无数据时，读只读状态位 `QSR.FILL`——恒 13 查触发链，13↔0 跳变查结果与 DMA/SRC。
- [ ] **64 字节循环缓冲必须对齐**：使用 DMA 双侧循环缓冲（`CBLS/CBLD=6`）时，目标数组必须加 `__attribute__((aligned(64)))`，否则 DMA 会写穿相邻变量。
- [ ] **DMA 绑定看 SRC、禁 Polling**：TC3xx 外设绑定 DMA 唯一入口是 `SRC`（`TOS=1` + `SRPN=DMA通道号` + `SRE=1`）；DMA 事件严禁 Polling，必须配通道/分区/`GPSR00` 中断。
- [ ] **保持 `Irq*` 容器名与优先级唯一性**：`Irq<ModuleName>PrioConfig` 中每个 SRN 优先级 `0~255` 必须唯一，且容器名称参与宏生成严禁修改。
- [ ] **核对 SW/HW 触发组互斥参数**：软件触发组 `AdcHwExtTrigSelect` 和 `AdcHwExtGateSelect` 必须分别为 `ADC_TRIG_NONE` 与 `ADC_GATE_NONE`，硬件触发组则不得为 `ADC_TRIG_NONE`。
- [ ] **外设依赖模块核对中断前置**：使用 Spi+Dma（如 SBC）时，务必确认 Spi/Dma 中断源已在系统初始化时显式使能。

## 6. 关联概念卡

- [01-MCAL分层位置](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/01-MCAL分层位置.md)
- [03-配置与生成流程](../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/03-配置与生成流程.md)
- [01-Port配置](../../../04-MCAL与外设驱动/1-L1基础/Port与Dio/01-Port配置.md)
- [02-Dio接口](../../../04-MCAL与外设驱动/1-L1基础/Port与Dio/02-Dio接口.md)
- [01-时钟初始化](../../../04-MCAL与外设驱动/2-L2进阶/Mcu模块/01-时钟初始化.md)
- [02-TC377-EVADC](../../../04-MCAL与外设驱动/2-L2进阶/Adc/02-TC377-EVADC.md)
- [04-MCAL配置要点（Adc）](../../../04-MCAL与外设驱动/2-L2进阶/Adc/04-MCAL配置要点.md)
- [03-TC377-GTM](../../../04-MCAL与外设驱动/2-L2进阶/Pwm/03-TC377-GTM.md)
- [04-MCAL配置要点（Pwm）](../../../04-MCAL与外设驱动/2-L2进阶/Pwm/04-MCAL配置要点.md)
- [04-MCAL配置要点（Spi）](../../../04-MCAL与外设驱动/2-L2进阶/Spi/04-MCAL配置要点.md)
- [01-Gpt定时器](../../../04-MCAL与外设驱动/2-L2进阶/Gpt与Icu/01-Gpt定时器.md)
- [02-Icu输入捕获](../../../04-MCAL与外设驱动/2-L2进阶/Gpt与Icu/02-Icu输入捕获.md)
- [02-TC377-DMA](../../../04-MCAL与外设驱动/3-L3高级/DMA专题/02-TC377-DMA.md)
- [01-GTM架构概览](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/01-GTM架构概览.md)
- [02-TOM与ATOM](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/02-TOM与ATOM.md)
- [03-与MCAL-Pwm的关系](../../../02-芯片与体系结构/2-L2进阶/TC377平台/GTM/03-与MCAL-Pwm的关系.md)
- [01-SRC模块](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/01-SRC模块.md)
- [01-CCU与时钟树](../../../02-芯片与体系结构/2-L2进阶/TC377平台/时钟系统/01-CCU与时钟树.md)
- [02-EB-tresos](../../../10-工具链与工程化/2-L2进阶/AUTOSAR配置工具/02-EB-tresos.md)
