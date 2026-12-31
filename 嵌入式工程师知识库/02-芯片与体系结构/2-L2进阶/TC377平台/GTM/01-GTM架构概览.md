# GTM 架构概览

> 一句话定位：GTM（Generic Timer Module，通用定时器模块）是 TC377 内部的"定时器矩阵"IP，把时钟生成、时间基准、PWM 输出、输入捕获、数据路由做成一组可自由拼接的积木——在 EB tresos 里配的每一个 MCAL Pwm 通道，硬件本体最终都落在这里。
> 等级：L3 ｜ 前置：[01-CCU与时钟树](../时钟系统/01-CCU与时钟树.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 别把 GTM 当成一个“带几个输出引脚的普通定时器”——把它想象成一座**“定时器乐高工厂”**：**CMU** 是统一分频供电站，**TOM/ATOM** 是按工单出波形的输出工位（自带 `SR0/SR1` 影子暂存区保证改占空比不出毛刺），**MAP** 决定把哪个工位的成品送到哪根物理引脚，而 **ARU** 是连接输入测量（**TIM**）、数字锁相环（**DPLL**）与内部协处理器（**MCS**）的传送带。
> **核心规律**：在 GTM 上配置一路 PWM，不是“填周期和占空比就完事”，而是先沿 **“通道 → 子模块 → CMU 时钟源 → 输出映射 → Port 引脚”** 做资源规划；其中 **`GTM_CLC`/`CMU`/`OUTEN` 漏开一环，物理引脚就会恒定死静**。

---

## 一、先建硬件直觉：为什么 AURIX 要把“定时器”拆成一座矩阵城市？

用惯了传统 MCU（如 S32K1 的 FTM）的工程师刚切到 TC377 时往往会疑惑：一个定时器搞这么十几个子模块、上千个寄存器干什么？原因在于**动力总成与电机逆变器的物理硬约束，把“单计数器架构”逼到了极限**：

1. **多路强相位协同**：三相逆变器六桥臂互补 PWM + 死区 + ADC 中心采样触发，要求多路通道不仅**同频**，还要精确维持**相位差与硬件同步清零**，单一计数器硬连线很难满足复杂拓扑。
2. **运行中无毛刺动态刷新**：电机控制每个控制周期（如 50～100 µs）都在改写占空比与周期。如果 CPU 直接修改正在与计数器 `CN0` 比对的 `CM0/CM1`，一旦新值恰好小于当前 `CN0`，就会丢掉本次比较匹配导致**整周期丢脉冲或直通炸管**——必须引入**影子寄存器（`SR0/SR1`）**在周期边界自动一次性同步装入。
3. **亚微秒级输入输出硬件闭环**：发动机喷油/点火提前角需要实时跟踪曲轴齿信号（`TIM` 捕获齿沿时间戳 → `DPLL` 倍频追踪瞬时转速与角度 → `MCS` 算脉宽 → `ATOM` 输出喷油/点火脉冲）。如果每齿都进 CPU 中断算一次，高转速下 CPU 会被中断打满且存在调度抖动；GTM 通过 **ARU（高级路由单元）** 让子模块直接流式交换数据，**全程不经过 CPU 干预**。

因此，GTM 放弃了“一个计数器绑定固定引脚”的传统做法，而是将**时钟、时基、输入捕获、输出引擎、死区插入、片上路由、引脚映射**彻底解耦成可任意拼装的积木矩阵：

![GTM 顶层结构与一次 PWM 输出的数据通路](../../../_assets/svg/TC377平台-GTM-01-GTM架构概览-01.svg)

从上图中沿着“一次 PWM 输出的数据通路”自左向右看，硬件上固定经过四个环节：
1. **CMU（Clock Management Unit）**：从 GTM 主时钟分频出多路全局时钟（`CMU_CLK0～7`）与固定时钟（`CMU_FXCLK0～4`），分别供 ATOM/TIM/TOM 选用。
2. **TOM / ATOM**：通道内部“计数 `CN0` + 比较 `CM0/CM1` + 影子 `SR0/SR1`”生成方波（内部工作原理详见 [02-TOM与ATOM](02-TOM与ATOM.md)）。
3. **输出映射（MAP / TOUTSEL）**：把某条 TOM/ATOM 通道的输出路由到特定的 GTM 内部输出线（`TOUTx`），通道与物理引脚**并非一一写死对应**。
4. **Port 引脚复用**：物理引脚必须在 `Port` 模块把 `IOCR` 复用功能选择为对应的 GTM `TOUT` 通道，波形才能出现在焊盘上。

---

## 二、撕开 GTM 黑盒：核心子模块矩阵与五步心智模型

### 1. GTM 13 个核心子模块速览

虽然 GTM 寄存器数量以千计，但按职责拆开，其实只有下面这张“积木清单”（具体通道数与寄存器偏移一律查目标芯片 UM 的 GTM 章节）：

| 子模块缩写 | 英文全称 | 核心职责（硬件级分工） |
|---|---|---|
| **CMU** | Clock Management Unit | 分频生成全局可配时钟（`CMU_CLK0～7`）与固定分频时钟（`FXCLK`），供各子模块消费 |
| **TBU** | Time Base Unit | 提供全芯片级共享时间基准（多路全局递增时间戳，供 `ATOM`/`TIM`/`DPLL` 对齐） |
| **TOM** | Timer Output Module | 基础 PWM 输出引擎（**16 位**计数器，每模块 16 通道，分 `TGC0`/`TGC1` 两组控制） |
| **ATOM** | Advanced Timer Output Module | 增强型输出引擎（**24 位**计数器，每模块 8 通道，支持更灵活影子策略并可直接挂接 **ARU**） |
| **TIM** | Timer Input Module | 输入捕获引擎：精准测量脉冲周期、占空比、脉宽、边沿计数并打时间戳 |
| **ARU** | Advanced Routing Unit | GTM 内部片上高速数据交换总线：按读/写端口地址在 `TIM`/`DPLL`/`MCS`/`ATOM` 间流式传数 |
| **DPLL** | Digital Phase Locked Loop | 数字锁相环：对输入齿圈/位置信号倍频、锁相、预测角度与转速 |
| **MCS** | Multi Channel Sequencer | GTM 内置可编程多通道定序器（微型协处理器），可自主读写 ARU 计算复杂时序 |
| **SPE** | Sensor Pattern Evaluation | 传感器模式评估：专用于无刷直流电机（BLDC）霍尔信号模式识别与硬件换相 |
| **DTM** | Dead Time Module | 硬件死区与互补输出插入模块（每 4 路构成 CDTM 单元，配合 TOM/ATOM 输出带死区互补波） |
| **MAP** | Output Mapping（`TOUTSEL`） | 子模块通道输出 → GTM 对外物理引脚槽位（`TOUT`）的路由选择层 |
| **MON** | Monitor Submodule | 对关键输出电平、死区合法性等执行硬件实时监控（功能安全相关） |
| **BRC** | Broadcast | 挂接在 ARU 上的数据广播单元，把一份测量值同时分发给多个消费通道 |

> [!TIP]
> **抓住主干、按需展开**：入门 GTM 只需先吃透 **CMU + TOM/ATOM + MAP + TIM + DTM** 五块；**ARU / DPLL / MCS** 是发动机点火与复杂电机闭环的高级数据流武器，常规车身/底盘 PWM 工程可以先把它当成“免 CPU 内部数据总线”。

### 2. 配置一路 PWM 的“五步心智模型”与时钟树算例

不管你是在写裸机 iLLD 还是在 EB tresos 里点选 MCAL Pwm 界面，底层配置顺序永远锁定以下五步（**顺序乱了或漏掉一环就会无波形**）：

| 步骤 | 要回答的工程问题 | 典型翻车姿势 |
|---|---|---|
| **1. 选通道** | 用哪个 `TOM/ATOM` 的哪一条物理通道？ | 该通道已被 MCAL `Pwm`/`Gpt` 占用却重复分配 |
| **2. 定引擎** | 用基础 `TOM`（16 位）还是增强 `ATOM`（24 位）？时钟跟哪个全局计数器？ | 需要 24 位分辨率或 ARU 联动却误选 `TOM` |
| **3. 配时钟** | `GTM_CLC` 开了吗？`CMU` 哪路时钟、分频是多少、精度够吗？ | `CMU_CLK_EN` 忘使能，计数器停摆、引脚恒为空闲电平 |
| **4. 接映射** | 通道输出使能（`OUTEN`）及 `TOUTSEL` 路由打开了吗？ | 内部 `CN0` 在欢快计数翻转，但物理引脚一片死寂 |
| **5. 切复用** | `Port` 模块把目标焊盘复用为 GTM 输出了吗？ | 被 `Port_Init()` 或后续手写 `GPIO` 初始化代码覆盖回普通 IO |

以量产工程中最典型的 **“GTM `ATOM1_4` 内部产生 100 µs（10 kHz）触发周期”** 为例，第 3 步时钟源的完整分频计算链如下（`fOSC 20MHz → PLL 150MHz → CCUCON0.GTMDIV=1(÷1.5) → fGTM 100MHz → CMU_CLK0(÷1) → ATOM1_4`）：

![GTM 到 ATOM 时钟树与 100us 触发周期计算链](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch12-2.svg)

> 图：20 MHz 晶振经 PLL / `CCUCON0` / `CMU` 分频至 `ATOM1_4` 输出 100 µs（10 kHz）触发周期的完整时钟链（来源：[《AutoSAR CP开发学习资料》第12章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-12-章-MCAL-驱动开发)）

### 3. 关键控制节点速查表

排查 GTM 问题时，优先沿下面 6 个控制开关逐级向下检查（具体位号一律查 UM GTM 章节）：

| 控制点 | 所在层级 | 核心作用 | 工程排查第一直觉 |
|---|---|---|---|
| **GTM 全局时钟与开关** | `GTM_CLC`（`DISR`/`DISS`） | 模块总门控（受 ENDINIT 保护） | 不开则所有 GTM 寄存器读写异常或全盘无声 |
| **CMU 通道时钟使能** | `CMU_CLK_EN` | 独立使能 `CLK0～7` 与 `FXCLK` | 忘开则 `CN0` 不走数，输出死锁在初始电平 |
| **TGC/AGC 通道使能** | `ENDIS` 类控制位 | 启停对应 8 路通道组计数器 | 通道配好了但计数器没跑 |
| **TGC/AGC 输出使能** | `OUTEN` 类控制位 | 决定通道输出信号是否送往引脚映射 | **“通道在计数但引脚无声”头号元凶** |
| **比较与影子寄存器** | `CM0/CM1` + `SR0/SR1` | 周期/占空比值及其周期边界双缓冲 | 改 `CM0/CM1` 不走 `SR` 必出窄脉冲毛刺 |
| **SRC 服务请求节点** | `SRC_GTMTOMx` / `ATOMx` | GTM 事件送往 CPU/DMA 的中断路由与优先级 | 波形出了但中断回调不进（核查 `TOS`/`SRE`/`SRPN`） |

---

## 三、核心权衡与双平台对照：GTM vs S32K eMIOS/FTM

从 NXP S32K 平台切到 Infineon AURIX TC377，最大的心智跃迁在于：**FTM 是“配一个外设”，而 GTM 是“在一颗定时器片上系统（SoC）里规划全局资源池”**。

| 对比维度 | TC377 GTM | S32K3 eMIOS | S32K1 FTM |
|---|---|---|---|
| **架构定位** | “定时器小系统”（带专用总线/锁相环/协处理器） | 增强型模块化通用定时器 | 传统集中式定时器 |
| **PWM 输出单元** | `TOM`（16 位） / `ATOM`（24 位） | 统一通道 `UC`（Unified Channel） | `FTM` 通道（绑定同模块计数器） |
| **共享时基机制** | 通道独立计数器 + `TRIG` 级联 + 全局 `TBU` + `CMU` 时钟 | `counter bus A/B/C/D` 共享时基 | 每 FTM 模块共享一个 16 位主计数器 |
| **输入输出闭环路由** | **ARU**（流式片上互联，支持无 CPU 闭环） | 无等价硬件路由总线 | 无 |
| **复杂波形与死区** | `ATOM` + `DPLL`/`SPE` + 硬件 `DTM` | 依赖通道模式组合（OPWMCB 等） | 组合模式硬件互补 + 死区 |
| **学习与排障曲线** | **陡峭**（子模块多、映射间接层次深） | 中等 | 平缓 |
| **典型主场应用** | 发动机喷油点火、高动态多相电机、多路精密同步 | 通用车身/动力 PWM 与捕获 | 通用 PWM、编码器与基础捕获 |

> [!WARNING]
> **从 S32K 迁过来的资源互斥认知偏差**：
> 在 S32K 的 FTM/eMIOS 里，`Pwm`、`Gpt` 和 `Icu` 争夺的是同一池“统一通道”；但在 TC377 GTM 中，**输出（`TOM/ATOM`，供 MCAL `Pwm`/`Gpt` 使用）** 与 **输入捕获（`TIM`，供 MCAL `Icu` 使用）** 是物理分离的两组子模块！真正会发生定时器通道级冲突的是 **`Pwm` 与 `Gpt` 争抢同一 `TOM/ATOM` 通道**，而 `Icu` 与 `Pwm` 仅在 **外部 Port 引脚复用** 或 **CMU 全局时钟规划** 层面共享约束（详见 [03-与MCAL-Pwm的关系](03-与MCAL-Pwm的关系.md)）。

---

## 四、渐进式实战代码（从踩坑写法到 AUTOSAR/iLLD 安全实践）

下面按“**① 为什么引脚不动 → ② iLLD 规范五步法 → ③ AUTOSAR MCAL+CDD 共存纪律**”三步展示工程代码写法（注：iLLD 具体成员名与签名以工程随附的 `IfxGtm_Tom_Pwm.h` / `IfxGtm_Cmu.h` 为准）：

```c
/* ============================================================================
 * 第 1 步（反面教材）：直接硬配 TOM 通道比较值，漏掉全局时钟、CMU 与映射使能
 * ============================================================================ */
void Bad_GtmPwmInit(void)
{
    /* 坑 ①：未调 IfxGtm_enable(&MODULE_GTM) 开启 GTM_CLC，模块处于掉电/关钟状态，
     *        直接写 TOM 寄存器可能无效甚至触发 Bus Error Trap（Class 4）！ */
    /* 坑 ②：即使开了 GTM_CLC，未使能 CMU_FXCLK / CMU_CLK0，计数器 CN0 恒停在 0！ */
    /* 坑 ③：只配了比较值 SR0/SR1 与通道 ENDIS，忘了开 OUTEN 与 Port 复用，引脚恒静音！ */
    MODULE_GTM.TOM[0].CH0.SR0.U = 10000U;
    MODULE_GTM.TOM[0].CH0.SR1.U = 5000U;
}

/* ============================================================================
 * 第 2 步（裸驱/原型开发标准姿势）：沿“五步心智模型”用 iLLD 安全初始化
 * ============================================================================ */
void Safe_IlldTomPwmInit(IfxGtm_Tom_Pwm_Driver *pDrv, IfxGtm_Tom_Pwm_Config *pCfg)
{
    /* 0. 开启 GTM 模块总时钟（内部自动处理 ENDINIT 保护、清 DISR 并等待 DISS==0） */
    IfxGtm_enable(&MODULE_GTM);

    /* 1. 先初始化默认配置结构体，避免栈上随机垃圾值污染极性/触发/中断字段 */
    IfxGtm_Tom_Pwm_initConfig(pCfg, &MODULE_GTM);

    /* 2. 使能 CMU 时钟源（具体时钟频率按 CCUCON0.GTMDIV 与 CMU 分频核对） */
    IfxGtm_Cmu_enableClocks(&MODULE_GTM, IFXGTM_CMU_CLKEN_FXCLK);

    /* 3. 指定子模块通道、周期/占空比（基于影子 SR0/SR1）、输出使能与物理引脚映射 */
    pCfg->tom                      = IfxGtm_Tom_0;
    pCfg->tomChannel               = IfxGtm_Tom_Ch_0;
    pCfg->period                   = 10000U;      /* 对应目标频率 ticks */
    pCfg->dutyCycle                = 5000U;       /* 50% 占空比 */
    pCfg->synchronousUpdateEnabled = TRUE;        /* 启用影子边界同步更新，杜绝毛刺 */
    pCfg->pin.outputPin            = &IfxGtm_TOM0_0_TOUT0_P02_0_OUT; /* 以 PinMap 头文件为准 */
    pCfg->pin.outputMode           = IfxPort_OutputMode_pushPull;

    /* 4/5. 一次性完成通道配置、OUTEN 输出使能及 Port 引脚复用初始化 */
    IfxGtm_Tom_Pwm_init(pDrv, pCfg);
    IfxGtm_Tom_Pwm_start(pDrv, TRUE);
}

/* ============================================================================
 * 第 3 步（AUTOSAR MCAL + CDD 生产共存实践）：严守“只管私有通道”边界
 * ============================================================================ */
void Cdd_PrivateGtmChannelInit(void)
{
    /* 在 EB tresos 工程中：Mcu_Init() 与 Pwm_Init() 已完成 GTM_CLC 与 CMU 全局配置！
     * 1. CDD 严禁再次调用全局复位或重配 CMU_CLK0 分频（否则冲毁所有 MCAL Pwm 频率）！
     * 2. CDD 仅针对已在资源表登记为“CDD 独占”的通道（如 TOM1_CH3）做局部配置。
     * 3. Port 复用统一由 MCAL Port_Init() 完成，避免 CDD 二次覆写 IOCR。
     */
    /* Safe_CddTomChannelOnlyInit(); */
}
```

> [!CAUTION]
> **量产工程 GTM 三大红线**：
> 1. **严禁绕过影子寄存器（`SR0/SR1`）直接热更新 `CM0/CM1`**：在 PWM 运行期间直接写 `CM0`/`CM1` 会破坏比较窗口完整性，轻则输出窄脉冲毛刺，重则引发逆变器上下管直通或电机过流；
> 2. **严禁 CDD 与 MCAL 双头重配 CMU / GTM 总开关**：EB tresos 工程里由 `Mcu` / `Pwm` 统一管辖 `GTM_CLC` 与 `CMU` 时钟，CDD 在 `Mcu_Init()` 之后才允许初始化自己独占的通道；
> 3. **严禁按引脚序号“盲猜”通道号**：`TOMx_CHy` 到 `TOUTz` 经过输出映射层（`MAP`），必须查目标料号 DataSheet Pinout 与 `IfxGtm_PinMap.h`，否则改完配置波形永远出不来。

---

## 五、易错点与排障速查清单

遇到“MCAL/iLLD 配置编译全过、物理引脚却没波形或频率不对”时，按此表自上而下逐级排查：

| 常见故障现象 | 幕后真实原因 | 现场排障动作（TRACE32 / 示波器） |
|---|---|---|
| **1. 读 GTM 寄存器报 Bus Trap 或全零** | `GTM_CLC` 未使能，或 `CCUCON0` 未给 GTM 供钟 | 查 `SCU_CCUCON0.GTMDIV` 非 0，且 `GTM_CLC.B.DISS == 0` |
| **2. 计数器 `CN0` 纹丝不动，输出死电平** | 对应 `CMU_CLKx` 或 `CMU_FXCLK` 忘记置位使能 | 读 `GTM_CMU_CLK_EN` 确认目标时钟组已亮绿灯（`EN` 状态） |
| **3. 内部 `CN0` 在跳变，物理引脚却没波形** | 通道 `ENDIS` 开了但 `OUTEN` 未开，或 `TOUTSEL` 映射未选通 | 查 `TOM/ATOM` 对应 `TGC/AGC` 的 `OUTEN_STAT` 与 `GTM_TOUTSELx` |
| **4. 映射也开了，引脚仍恒高/恒低** | `Port` 复用未选到 GTM，或被后续模块 `Dio`/`Port` 覆写 | 查 `Pxx_IOCRz` 的 `PCx` ALT 复用位是否被别的初始化代码改写 |
| **5. 频率刚好差 1.5 倍/2 倍，或占空比反相** | `CCUCON0.GTMDIV` 算错、`CMU` 分频算错，或 `SL` 极性/空闲态配反 | 用实算时钟链逐级反推；核对 MCAL `0x8000 = 100%` 占空比定义 |
| **6. 动态调占空比时示波器偶发毛刺** | 未开启影子更新，或直接改写了生效寄存器 `CM0/CM1` | 确认 `SR0/SR1` 影子传输使能且仅在周期边界触发更新 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：GTM 是什么？为什么 AURIX 要设计一个如此复杂的模块，而不是沿用传统 FTM 定时器？**

<details>
<summary>点击展开参考答案与解析</summary>

GTM（Generic Timer Module）是 TC377 内部解耦化的“通用定时器矩阵 IP”。传统定时器把计数器和固定通道绑死，难以应对发动机喷油/点火或高动态电机控制的三大诉求：① 数十路 PWM 的精确同频同步；② 运行中靠影子寄存器无毛刺更新参数；③ 输入信号（如曲轴齿）经 **TIM → ARU → DPLL → MCS → ATOM** 的**无 CPU 干预硬件闭环**。把时钟、输出、输入、路由拆成积木矩阵，才能用路由灵活拼出这些能力。

</details>

**Q2：配置一路 GTM PWM 需要走哪五步心智模型？哪一步最容易出现“通道在计数但引脚没波形”？**

<details>
<summary>点击展开参考答案与解析</summary>

五步心智模型为：**① 选物理通道（`TOM/ATOM`） → ② 定子模块引擎与同步基准 → ③ 配 `GTM_CLC` 与 `CMU` 时钟源 → ④ 开输出使能（`OUTEN`）与 `TOUTSEL` 输出映射 → ⑤ 配 `Port` 引脚复用**。
出现“内部计数器 `CN0` 在翻转、物理引脚却没波形”时，最常见元凶是第 4 步的 **`TGC/AGC OUTEN` 输出使能或 `TOUTSEL` 映射未开**，其次是第 5 步 `Port` 的 `IOCR` 复用位被其他代码覆盖。

</details>

**Q3：ARU 在 GTM 矩阵里起什么作用？**

<details>
<summary>点击展开参考答案与解析</summary>

ARU（Advanced Routing Unit，高级路由单元）是 GTM 内部的片上高速数据交换总线。参与路由的子模块（`TIM`、`DPLL`、`MCS`、`ATOM`、`BRC` 等）各自占用读/写端口地址，通过 ARU 流式收发时间戳、比较值与状态字，从而实现“输入捕获 → 锁相计算 → 输出调整”的硬件闭环，全程无需 CPU 进中断搬运数据。

</details>

**Q4：TOM 和 ATOM 的核心区别是什么？工程上怎么选型？**

<details>
<summary>点击展开参考答案与解析</summary>

- **TOM**：**16 位**计数器与比较器，每模块 **16 通道**，提供基础 `SR0/SR1` 影子缓冲和 `TRIG` 级联同步，适合常规周期性 PWM、开关电源或普通驱动输出；
- **ATOM**：**24 位**计数器与比较器，每模块 **8 通道**，具备更精细的影子更新策略（立即/边界/事件触发）、可挂接 **ARU** 数据流并支持复杂序列/单次脉冲模式，适合发动机喷油点火、高分辨率 PWM 或与 DPLL/MCS 联动的场景。

</details>

**Q5：在 TC377 GTM 上，`Pwm`、`Gpt` 和 `Icu` 三个 MCAL 模块之间会发生什么资源冲突？**

<details>
<summary>点击展开参考答案与解析</summary>

与 S32K 统一通道不同，TC377 GTM 的输出引擎（`TOM/ATOM`）和输入捕获引擎（`TIM`）在硬件上是**独立子模块**。因此 **`Pwm` 与 `Gpt` 会发生 `TOM/ATOM` 定时器通道级互斥争用**；而 **`Pwm` 与 `Icu` 并不争抢同一种定时器通道**，它们仅需要在外部 `Port` 引脚复用（避免同一焊盘重复分配）以及 `CMU` 全局时钟分频规划上做好隔离。

</details>

**Q6：为什么在 EB tresos 里把 MCAL `Pwm` 配完且编译通过，实测引脚却没有输出？排查顺序是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

MCAL `Pwm` 只是 AUTOSAR 标准接口层，最终全部落到 GTM 硬件寄存器上。标准排查链条为（与 [03-与MCAL-Pwm的关系](03-与MCAL-Pwm的关系.md) 决策树一致）：
1. 查 `Mcu` 是否开启 `GTM_CLC` 与 `CCUCON0.GTMDIV` 时钟；
2. 查 `CMU_CLK_EN` 对应时钟源是否使能；
3. 查逻辑 `PwmChannelId` 映射到的物理 `TOM/ATOM` 通道是否初始化、`ENDIS`/`OUTEN` 是否置位；
4. 查 `TOUTSEL` 映射与 `Port` `IOCR` 引脚复用是否被覆盖；
5. 最后核对极性、空闲态（Idle State）与占空比换算（`0x8000 = 100%`）。

</details>

---

## 七、延伸

- [TOM与ATOM](02-TOM与ATOM.md)：深入 `CN0`/`CM0`/`CM1`/`SR0`/`SR1` 锯齿计数、死区 `DTM` 与波形原理
- [与MCAL-Pwm的关系](03-与MCAL-Pwm的关系.md)：EB tresos 配置如何落到 GTM 与“PWM 无输出”排查决策树
- [TC377平台](../README.md) ｜ [时钟系统](../时钟系统/README.md) ｜ [中断系统](../中断系统/README.md)
- [MCAL 总览](../../../../04-MCAL与外设驱动/1-L1基础/MCAL总览/README.md) ｜ [MCAL Pwm](../../../../04-MCAL与外设驱动/2-L2进阶/Pwm/README.md)
- [图表规范与模板](../../../../00-总览/图表规范与模板.md)
- 工程深入场景：量产项目里“MCAL Pwm 配置全过、引脚却无波形”，集成阶段就要沿“GTM 使能 → CMU 时钟 → 通道/输出使能 → 输出映射 → Port 复用”这条链路逐级确认——本篇的五步模型就是排查时的检查单。
