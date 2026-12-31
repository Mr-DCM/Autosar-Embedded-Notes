# 01-DMA原理

> 一句话定位：DMA 是挂在总线上的专职搬运工——外设一句"东西好了"它就自己搬，CPU 只在搬完时被打扰一下，本篇建立直觉与地图，寄存器细节留给工程篇。
> 等级：L2→L3 ｜ 前置：[MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多初写驱动的工程师以为数据从 ADC/串口进到 RAM“必须经过 CPU 读寄存器再存进数组”；而在高速采样或 `1 Mbps` 串口下，每来一个数据就进出一次中断，CPU 光现场压栈/出栈就被吃掉一大半算力。
> **DMA 的本质是在总线上多请了一位“专职搬运工（Bus Master）”**：CPU 只需提前把**“从哪搬、搬到哪、每次几字节、搬多少次”**写进工单（TCS/描述符），之后外设每次喊一嗓子（触发请求），DMA 直接走总线把数据从外设搬进内存（不经过 CPU 寄存器），攒够整批才敲一次 CPU 的门善后——CPU 开销从 **`O(N)` 降为 `O(1)`**。

---

## 一、先建硬件直觉：为什么需要另一位“总线主人”？

### 1. 总线主从视角：CPU 和 DMA 平起平坐

在芯片内部的系统总线矩阵（Bus Matrix）上，所有角色只分两类：

- **总线主（Bus Master）**：能主动在地址总线上喊“我要读/写这个地址”的发起者——传统只有 **CPU**，加上 DMA 后就多了一个 **DMA 控制器**；
- **总线从（Bus Slave）**：只能被动应答读写请求的外设寄存器（`EVADC`、`LPUART`、`LPSPI`）与内存（`SRAM`/`DSPR`）。

如果没有 DMA，每次搬运都必须经历 **`外设寄存器 → CPU 通用寄存器 → 内存`** 两趟倒手，外加中断进出保存/恢复十几个通用寄存器的额外耗时；有了 DMA 之后，DMA 控制器直接作为主设备发起 **`外设寄存器 → 内存`** 直达传输，**完全不占 CPU 内核与通用寄存器**，两路并发时仅通过总线仲裁器分时共享带宽。

### 2. 共享时间轴对照：CPU 逐次中断 vs DMA 硬件自治

把一次 `N` 次 ADC 采样进 RAM 的全过程拉到同一条时间轴上看，两者的差距一目了然：

![DMA 一次 ADC→RAM 搬运回合](../../_assets/svg/DMA专题-01-DMA原理-01.svg)

顺着图里的共享时间轴抓牢三个核心锚点：

1. **触发驱动（外设叫号，DMA 不盲跑）**：DMA 不会自己凭空瞎搬，必须由外设的服务请求（TC377 语境叫服务请求 `SR`，S32K 语境叫 `DMA Request`）按物理节奏敲门触发，来一拍搬一拍。
2. **规则先行（工单决定动作）**：源地址、目的地址、单次宽度、地址步进、搬运次数以及下一跳规则由 CPU 在初始化时提前写好——S32K 把这张表格叫做 **TCD（Transfer Control Descriptor）**，TC377 则存放在每通道独立的 **TCS（Transaction Control Set）** 寄存器组里；高级模式还支持把多个工单串成链表（Scatter-Gather / Channel Link），搬完一块自动切到下一块。
3. **完成才敲门（`O(1)` 善后）**：从第 `1` 拍到第 `N-1` 拍，CPU 一直在无缝运行主任务（图中方式 B 绿色长条）；只有第 `N` 拍计数归零时，DMA 才发出 **1 次完成中断**通知 CPU 交接双缓冲。

---

## 二、算清三笔账与双平台地图：什么时候上 DMA？底层长啥样？

### 1. 为什么用 DMA：三笔实打实的工程账

| 搬运方式 | CPU 开销复杂度 | 实时性抖动来源 | 适用典型场景与决策阈值 |
|---|---|---|---|
| **① CPU 轮询等待** | 极高（忙等占死 100% 核） | 阻塞其它同级/低级任务 | 仅限启动早期（OS/中断未就绪）读器件 ID 等一次性极短操作 |
| **② CPU 逐次中断** | `O(N)`（每字节/每次采样进出 ISR） | 频繁上下文压栈/出栈，高波特率易丢帧 | 低频离散事件（如 `1 ms` 以上单次按键、低速控制命令） |
| **③ DMA 硬件自治** | **`O(1)`（1 次配置 + 1 次整批善后）** | 搬运窗口内由硬件直接落盘，不随软件负载抖动 | **高频连续数据流**：ADC 连续采样、高速 UART/SPI/QSPI 大块吞吐、音频/传感器流 |

### 2. 双平台 DMA 硬件模型与软件生态对照

虽然概念相通，车规两大主力平台在“外设请求怎么连到通道”和“通道数量/生态”上有明显差异：

| 对照维度 | TC377（AURIX TC3xx） | S32K（K14x / K3xx） |
|---|---|---|
| **DMA 引擎规模** | **1 个 `MODULE_DMA` 模块、64 条通道（`CH0～CH63`）、2 个搬运引擎（`ME0`/`ME1`）**（注：TC38x/TC39x 为 128 通道；全系无 `DMA0`/`DMA1`） | 1 个 eDMA（**S32K14x 为 16 通道**，S32K11x 仅 4 通道，**S32K3xx 为 32 通道**）+ 前级 **DMAMUX** 请求路由器 |
| **请求接入路径** | 外设服务请求经中断路由器 IR 动态配置（`SRC_x.B.TOS=1(DMA)` + `SRPN=通道号`） | 外设请求先经过 **DMAMUX** 排线器，再路由分配给指定 eDMA 通道 |
| **搬运规则载体** | 每通道独立寄存器组 / TCS 事务控制集（`SADR/DADR/ADICR/CHCR` 等） | TCD 传输控制描述符（每通道一张，含 minor/major 循环与步进等字段） |
| **链式与双缓冲** | 支持通道链接（Chaining）与硬件阴影地址双缓冲（Linked List） | 支持 TCD 链表 / Scatter-Gather，Major 循环完成自动加载下一 TCD |
| **通道仲裁优先级** | 通道号硬件固定优先级（`CH63` 最高、`CH0` 最低）+ `ME0`/`ME1` 双引擎并发 | 支持固定优先级或轮转（Round-Robin）仲裁配置 |
| **AUTOSAR 软件生态** | iLLD（`IfxDma`）封装；AUTOSAR 下常以 **CDD** 或厂商扩展 `Dma` 接入 | S32K1 SDK（`EDMA_DRV_*` + `PCC`）/ S32K3 RTD（`Dma_Ip_*` + `Mcl`，无 `PCC`），常以 **CDD** 接入 |

一句话记住核心差异：**TC377 靠中断路由器 `SRC_xxx` 直接把服务请求投递给单 `MODULE_DMA` 的 64 条通道之一（`TOS=1, SRPN=ChId`）；S32K 则把这层接线拆成独立外设 `DMAMUX`，排线后再交给 `eDMA` 照 TCD 工单执行。**

> [!WARNING]
> **有 D-Cache 平台（如 S32K3 Cortex-M7 / TriCore 缓存段）的隐形杀手——Cache 一致性！**
> DMA 是直接读写物理 SRAM 的总线主，**根本不会去更新 CPU 内核的 D-Cache**。如果把接收缓冲放进开了 Cache 的默认 RAM 区，CPU 读到的可能是 Cache 里残留的旧数据（或者 CPU 脏缓存线回写把 DMA 刚搬进来的新采样覆盖掉）。
> **两条工程根治法**：① 优先通过链接脚本/MPU 把 DMA 缓冲区放进 **Non-Cacheable 专属内存段**；② 若必须走带缓存区，收向搬运完读数据前执行 **D-Cache Invalidate**、发向搬运启动前执行 **D-Cache Clean**，且缓冲区起止地址与大小必须按 Cache Line（如 Cortex-M7 为 32 B）对齐（详见 [Cache与MPU](../../../02-芯片与体系结构/2-L2进阶/体系结构通用/03-Cache与MPU.md)）。

---

## 三、配置路径与四步渐进式实战代码（从读撕裂到工业级双缓冲）

在工程里配通一条 DMA 通道，无论 TC377 还是 S32K 都遵循同一套四步动作：
1. **接通请求线**：确定“谁触发搬运”（S32K 配 `DMAMUX`，TC377 配 `SRC_xxx` 的 `TOS=1` 与 `SRPN`）；
2. **写满搬运工单**：源地址/目的地址、单次宽度、地址步进（外设寄存器地址不动 `STEP=0`，RAM 地址按宽度递增）、总次数；
3. **定好善后中断**：仅在整批/半批完成时触发 1 次 CPU 中断；
4. **收束到 AUTOSAR CDD 边界**：DMA 不属于 AUTOSAR 标准基础 MCAL，通常封装为 CDD 向上服务（接口规范见 [CDD定位与边界](../../2-L2进阶/CDD设计方法论/01-CDD定位与边界.md)）。

下面按“**① 踩坑反面教材 → ② 结构化配置工单 → ③ 双缓冲乒乓接力 + Cache 边界防护**”递进演示：

```c
#include "Std_Types.h"

#define ADC_BATCH_SAMPLES    (64u)

/* ============================================================================
 * 第 1 步（反面教材）：单缓冲无握手 + 换指针不重挂硬件 + 未对齐 Cache/步进
 * ============================================================================ */
static uint16 g_badAdcBuf[ADC_BATCH_SAMPLES];
static volatile boolean g_badReady = FALSE;

void Bad_Dma_InitAndConsume(void)
{
    /* 错①：DMA 一直在循环往 g_badAdcBuf 里覆盖写，而任务层直接去读同一块内存，
     * 极易读出“前一半是新采样、后一半是上一轮旧采样”的撕裂批数据！ */
    /* 错②：如果按 16-bit 宽度搬运却误配了 dstStep = 1 字节，数组元素全数错位踩踏！ */
    /* 错③：只修改软件指针 pBuf = nextBuf 而没有重编程硬件 DADR/TCD，DMA 仍写老地址！ */
}

/* ============================================================================
 * 第 2 步（规范工单抽象）：把平台差异挡在配置结构体与驱动适配器之后
 * ============================================================================ */
typedef struct
{
    volatile const uint32 *srcAddr;   /* 源：ADC 结果寄存器（外设侧只读且地址固定） */
    uint16                *dstAddr;   /* 目的：RAM 缓冲（每次按 2 B 递增） */
    uint16                 count;     /* 搬运总次数：攒够 N 个采样才通知一次 */
    uint8                  trigger;   /* 触发源编号（DMAMUX Source 或 SRC 源） */
    uint8                  ch;        /* 分配到的唯一 DMA 通道号（查工程总表） */
} DmaXferCfg_t;

void Dma_AdcToRam_Setup(const DmaXferCfg_t *pCfg)
{
    if ((pCfg == NULL_PTR) || (pCfg->dstAddr == NULL_PTR) || (pCfg->count == 0u))
    {
        return;
    }
    Dma_ConnectTrigger(pCfg->ch, pCfg->trigger);       /* 1. 路由触发源（先停通道再接线） */
    Dma_SetSource(pCfg->ch, (uint32)pCfg->srcAddr,     /* 2. 外设地址固定不步进 */
                  DMA_WIDTH_16B, DMA_STEP_0);
    Dma_SetDest(pCfg->ch, (uint32)pCfg->dstAddr,       /* 3. RAM 按 16-bit 等步长递增 */
                DMA_WIDTH_16B, DMA_STEP_2B);
    Dma_SetCount(pCfg->ch, pCfg->count);               /* 4. 搬够 count 次置完成标志 */
    Dma_EnableDoneIrq(pCfg->ch);                       /* 5. 开完成中断：CPU 只在这时出场 */
    Dma_Start(pCfg->ch);                               /* 6. 使能通道待命（外设触发源最后开） */
}

/* ============================================================================
 * 第 3 步（工业级防撕裂闭环）：乒乓双缓冲 + Cache 一致性维护 + 硬件重挂
 * ============================================================================ */
/* 若平台启用 D-Cache，建议直接通过 MemMap 将双缓冲放入 Non-Cacheable 且 32B 对齐区 */
static uint16 g_adcPingPong[2u][ADC_BATCH_SAMPLES] __attribute__((aligned(32)));
static volatile uint8   g_dmaActiveBank = 0u;          /* 0 或 1：当前归 DMA 写的半区 */
static volatile uint8   g_cpuReadyBank  = 0u;          /* 刚写完、交接给 CPU 消费的半区 */
static volatile boolean g_bBatchReady   = FALSE;

void Cdd_DmaAdc_Start(void)
{
    DmaXferCfg_t cfg = {
        .srcAddr = &HW_ADC_RESULT_REG,
        .dstAddr = &g_adcPingPong[0u][0u],
        .count   = ADC_BATCH_SAMPLES,
        .trigger = DMA_TRIG_ADC_G0,
        .ch      = DMA_CH_ADC_STREAM
    };
    g_dmaActiveBank = 0u;
    g_bBatchReady   = FALSE;
    Dma_AdcToRam_Setup(&cfg);
}

/* ISR(Cdd_DmaCh0Handler)：仅做清标志、切换乒乓半区、重挂硬件目的地址、激活任务 */
void Cdd_DmaCh0_IsrHandler(void)
{
    uint8 finishedBank;
    uint8 nextBank;

    if (Dma_IsDone(DMA_CH_ADC_STREAM) != FALSE)
    {
        Dma_ClearDone(DMA_CH_ADC_STREAM);

        finishedBank    = g_dmaActiveBank;
        nextBank        = (uint8)(finishedBank ^ 1u);
        g_dmaActiveBank = nextBank;

        /* 关键：必须显式重编程硬件目的地址寄存器/TCD 并重启（若用链表/阴影地址则由硬件自动切） */
        Dma_SetDestAddr(DMA_CH_ADC_STREAM, (uint32)&g_adcPingPong[nextBank][0u]);
        Dma_Start(DMA_CH_ADC_STREAM);

        g_cpuReadyBank = finishedBank;
        g_bBatchReady  = TRUE;
        /* 若有任务等待，此处仅发事件/ActivateTask，绝不在 ISR 内做滤波/浮点运算 */
    }
}

/* 任务层消费：绝不与 DMA 写指针碰同一半区 */
void Task_AdcProcess_10ms(void)
{
    if (g_bBatchReady != FALSE)
    {
        uint8 bank = g_cpuReadyBank;
        g_bBatchReady = FALSE;

        /* 若缓冲区处于 Cacheable RAM，读取前必须按 Cache Line 失效对应区间 */
        Dma_CacheInvalidateRange((uint32)&g_adcPingPong[bank][0u], sizeof(g_adcPingPong[bank]));
        App_FilterAdcBatch(&g_adcPingPong[bank][0u], ADC_BATCH_SAMPLES);
    }
}
```

> [!CAUTION]
> **三条硬件配置红线（踩中一条就是量产疑难杂症）**：
> 1. **宽度、步进、计数三单位必须严丝合缝**：例如 `16-bit` 宽度搬运却配成 `1 B` 步进会覆写半字；`count` 是“单次请求搬运次数”还是“总字节数”务必对照芯片手册核对（TC377 `TREL` 计数传输拍数 vs S32K `NBYTES` + `CITER/BITER`）。
> 2. **初始化时序严禁倒置**：务必先把 DMA 通道与请求路由配完并使能，**最后一步再打开外设的触发请求输出**；否则外设发出的第一拍脉冲会被悬空丢弃，导致整批报文永远少第一个采样。
> 3. **多通道并存必须做优先级与带宽预算**：高实时数据流（丢一拍就丢数据，如高速串口 RX / EVADC）优先级必须压过低紧急度大块搬运（在 TC377 上即分配更大的通道号），防止低通道长时间占住总线导致高实时通道溢出。

---

## 四、易错点与排障速查表

| 常见故障现象 | 真实触发原因 | 正确排查与避坑做法 |
|---|---|---|
| **1. DMA “搬了个寂寞”（缓冲全 0 或全 0xFF）** | 触发源路由未接通（忘了配 DMAMUX 或 `SRC_xxx.TOS/SRPN`）、外设侧未开 DMA 输出、或通道使能未置位 | 先用 CPU 轮询确认外设真在产生数据，再回读请求路由寄存器与通道使能位 |
| **2. 偶发半批旧数据、半批新数据（读撕裂）** | 单缓冲无交接协议：CPU 任务正在读缓冲时，DMA 已经开始覆盖下一轮 | 改用乒乓双缓冲（或半满/全满中断 + 硬件链接链表），确保读写半区物理隔离 |
| **3. 改了软件缓冲指针但数据仍写老地址** | 只改了 C 语言变量指针，未重编程硬件目的地址寄存器 / TCD 描述符 | 切换缓冲必须走“更新硬件 `DADR`/`TCD` → 重启通道”，或采用硬件阴影地址/链表 |
| **4. 开了 Cache 后偶发读到陈旧数据** | DMA 绕过 CPU Cache 直写物理内存，CPU 仍命中缓存里的旧副本 | 缓冲区放进 MPU 非缓存区，或在消费前执行 D-Cache `Invalidate`（发送前执行 `Clean`） |
| **5. 搬运总长度错位或覆盖相邻变量** | 源/目的数据宽度与地址步进（Step）不匹配，或 `minor/major` 计数单位搞反 | 核对“宽度 = 步进”以及计数单元定义，关键结构加编译器对齐修饰（按 32 B 对齐防 Cache 误伤） |
| **6. 低优先级通道偶发饿死/丢数据** | 高频高优先级通道持续霸占 Move Engine 或总线带宽，未做仲裁规划 | 按“数据丢失代价”排序分配通道优先级，大块搬运拆分适当突发长度或错峰调度 |

---

## 五、面试高频题（先独立思考，再点开核对解析）

**Q1：用 DMA 搬运和用 CPU 中断方式搬数据有什么本质区别？各自的开销落点在哪里？**

<details>
<summary>点击展开参考答案与解析</summary>

- **CPU 中断方式**：每收到 1 字节或 1 个采样就触发一次中断，CPU 需要保存现场、读外设寄存器、写入 RAM、恢复现场，总开销为 **`O(N)`**；数据速率一旦上去（如 `1 Mbps` UART 或高速多通道 ADC），CPU 会被大量碎片中断淹没。
- **DMA 方式**：CPU 仅在开始前写一次搬运工单（`TCS`/`TCD`），搬运过程由 DMA 控制器作为总线主直接在“外设 ↔ 内存”间完成，整批 `N` 次传输结束才触发 **1 次完成中断**通知 CPU 善后，总开销降为 **`O(1)`**。

</details>

**Q2：DMA 在后台搬运数据时，CPU 在干什么？两者访问同一块内存总线会冲突吗？**

<details>
<summary>点击展开参考答案与解析</summary>

- **CPU 在并行跑业务任务**，搬运期完全不需要软件干预，也不占用 CPU 通用寄存器。
- **总线访问不会发生逻辑错乱，但会竞争总线带宽**：CPU 和 DMA 都是总线主设备，芯片内部的总线矩阵仲裁器（Bus Arbiter）会按总线周期优先级进行分时仲裁——极端高带宽 DMA 突发搬运时会轻微拖慢 CPU 访存（即产生 Bus Contention），因此在系统设计时需估算总线带宽预算，并把高频 DMA 缓冲放到独立总线路径的 SRAM（如 TC377 本地 DSPR 或专用 RAM 分区）。

</details>

**Q3：什么是 DMA 描述符（如 S32K 的 TCD）？为什么有了它就能实现链式自动搬运？**

<details>
<summary>点击展开参考答案与解析</summary>

描述符（如 S32K eDMA 的 **TCD**，对应 TC377 的通道 **TCS** 事务控制集）是把一次搬运所需的全部硬件规则（源地址、目的地址、单次宽度、源/目的步进、循环次数、完成中断以及下一跳地址）打包成的结构化表格。
- 因为规则已经数据结构化，硬件可以在当前描述符执行完（Major Loop 归零）时，自动按“下一跳指针”加载下一张描述符继续搬运（Scatter-Gather / Channel Link），无需 CPU 介入就能实现乒乓缓冲自动翻面或复杂分散内存聚合。

</details>

**Q4：什么样的场景最适合上 DMA？什么场景反而没必要用 DMA？**

<details>
<summary>点击展开参考答案与解析</summary>

- **最划算的场景**：① **高频连续流**：多通道连续 ADC 采样、高速 SPI/QSPI 刷写、高速 UART/LIN 大块收发；② **硬实时低抖动窗口**：不允许被软件/OS 调度延迟打断的采集任务（判据：逐字节中断开销明显挤占 CPU 算力或造成丢数）。
- **没必要用 DMA 的场景**：① 启动早期读几字节器件 ID（一次性、配置 DMA 的代码和开销比直接轮询还重）；② 极低频单字节事件（如几百毫秒一次按键/单字节状态查询）。

</details>

**Q5：为什么上了 DMA 之后，在带 D-Cache 的 MCU（如 S32K3 Cortex-M7）上容易出现“DMA 明明搬完了，CPU 读出来的还是旧值”？怎么解决？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 DMA 控制器直接访问物理 SRAM，不经过 CPU 内核的 D-Cache；如果目标缓冲区位于开启了 Cache 的内存区域，CPU 之前读过该地址并在 D-Cache 里留有旧缓存行（Cache Line），随后去读时就会直接命中旧缓存而非 SRAM 里的新数据。
- **标准解法二选一**：① 工程首选通过链接脚本和 MPU 将 DMA 缓冲区划入 **Non-Cacheable 内存段**；② 若保留 Cache 属性，则必须在 DMA 写完后、`CPU` 读取前调用 **D-Cache Invalidate**（发送方向则在启动 DMA 前调用 **D-Cache Clean**），并保证缓冲区首地址和长度按 Cache Line（如 `32 B`）严格对齐。

</details>

---

## 六、延伸

- [02-TC377-DMA](02-TC377-DMA.md)｜[03-S32K-eDMA-DMAMUX](03-S32K-eDMA-DMAMUX.md)：本篇概念落到双平台的配置路径；
- [总线与DMA](../../../02-芯片与体系结构/2-L2进阶/体系结构通用/04-总线与DMA.md)：总线主从、仲裁与带宽的体系结构视角；
- [Cache与MPU](../../../02-芯片与体系结构/2-L2进阶/体系结构通用/03-Cache与MPU.md)：DMA 与 Cache 一致性问题的底层原理；
- [CDD定位与边界](../../2-L2进阶/CDD设计方法论/01-CDD定位与边界.md)：DMA 作为典型非标模块接入 AUTOSAR 的形态；
- [MCAL第一课-从点灯到分层驱动](../../00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)：DMA 在 MCAL 家族速览表中的位置。
- 工程深入场景：多通道 ADC 连续采样进双缓冲 + CAN 报文 DMA 收发并存时的通道优先级规划。
