# 总线与 DMA

> 一句话定位：核与外设之间的"道路规则"——总线层级、AMBA 家族、仲裁与优先级、带宽与延迟的取舍，以及 DMA 靠"突发 + 免 CPU"把搬运活干得又快又省的机制。
> 等级：L2→L3 ｜ 前置：[02-流水线与性能](02-流水线与性能.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 写 `for (i = 0; i < 1024; i++) dst[i] = src[i];` 看似只是搬 1024 个数，在 CPU 眼里却是一场“高油耗笨重加班”——每搬 1 个字都要**取指 → 译码 → 读源 → 写目的 → 指针加一 → 计数减一 → 条件跳转**，算力和取指带宽全消耗在搬砖上。
> **DMA（直接内存访问）的本质**，就是把“源地址自增 + 目的地址自增 + 计数器 + 突发传输”焊死在纯硬件状态机里：CPU 只在开局写一张“货运提单（TCD/TCS）”，剩下的千字节数据直接由 DMA 走**多通道交叉开关（Crossbar）**用 **Burst 突发成串**搬完，发个完成中断叫醒 CPU 验收即可。

---

## 一、先建硬件直觉：片上总线道路规则、仲裁与 DMA 提效机制

把一颗车规 SoC（S32K 或 TC377）想象成一座高并发物流园区：

1. **为什么跨“桥（Bridge）”天然会变慢？**
   园区内部路网分三层：核内私家车道（与 CPU 同频，直达 `DSPR`/`PSPR`/`TCM`）、主干高架桥（系统总线矩阵/交叉开关 `Crossbar`，连接 CPU、DMA、Flash、共享 SRAM）、以及经过降速立交桥（`AHB→APB` 或 `SRI→SPB` 桥）才能到达的外设老城区（`ADC`/`LPUART`/`CAN` 寄存器）。**主控每跨过一道桥，就要经历协议转换与时钟域同步等待**——这就是为什么读写一个外设寄存器的延迟远高于读写一次内部 SRAM。
2. **多主抢道与周期窃取（Cycle Stealing）**：
   过去单一总线上谁都要排队；现代车规 MCU 用**多路交叉开关（Crossbar）**让不冲突的道路并发跑（例如 CPU 在从 PFlash 取指的同时，DMA 正在往另一块独立银行 SRAM_U 写 ADC 数据，两者互不干扰）。**但只要 CPU 和 DMA 同时伸手去抢同一个从设备端口（同一块共享 SRAM 或同一个外设桥），总线仲裁器（Arbiter）就必须分高下**——被排在后面的主控被迫插入等待周期，这就是高负载 DMA 引发“CPU 莫名偶发卡顿/任务抖动变大”的硬件真凶！
3. **突发传输（Burst）为什么让 DMA 吞吐碾压 CPU？**
   普通单拍（Single Transfer）读写每次只搬 1 个字，每次都要经历“申请总线 → 仲裁 → 发地址 → 等数据”；而 DMA 发动 **Burst（如 INCR4/INCR8 突发传输）** 时，只需要**申领 1 次路权、报 1 次首地址，就能连续拍出 4～8 个数据节拍**，把仲裁和地址握手的开销摊薄到整串数据上。

下面这张时序图展示了 S32K 经典组合 **eDMA + DMAMUX** 从“开机预配提单 → 外设脉冲触发 → 突发搬运 → 中断通知验收”的完整硬软协作流程：

![S32K 风格 eDMA + DMAMUX 一次搬运的协作](../../_assets/svg/体系结构通用-04-总线与DMA-01.svg)

---

## 二、拆解总线层级、AMBA 家族与双维度指标

### 1. 三级片上总线架构与 AMBA 成员速查

| 总线层级 / 协议 | 代表实现（S32K / TC377） | 物理特征与带宽/延迟定位 | 挂载典型组件 |
| --- | --- | --- | --- |
| **核内紧耦合端口** | Cortex-M7 `ITCM`/`DTCM`；TC377 `PSPR`/`DSPR` 私有端口 | **同频单周期直达**、无交叉仲裁冲突、确定性极高 | 栈、CSA、硬实时 ISR、核心控制变量 |
| **高速系统互联（Crossbar）** | ARM **AHB / AHB-Lite / AXI**；TC377 **SRI**（Shared Resource Interconnect） | 多主控并发交叉、支持 Burst 突发与流水线（AXI 支持读写通道分离与 Outstanding） | CPU 主口、DMA 引擎、Flash 控制器、共享 SRAM（`DLMU`） |
| **低速外设总线（经 Bridge）** | ARM **APB**（经 AHB2APB 桥）；TC377 **SPB**（System Peripheral Bus） | 精简两拍协议、低功耗、不支持复杂突发，**单次访问延迟明显更高** | `PORT`、`ADC`、`LPUART`、`CAN`、`Timer` 等配置寄存器（SFR） |

### 2. 总线仲裁策略与“带宽 vs 延迟”工程取舍

- **固定优先级仲裁**：高优先级主设备永远插队成功（实时性确定，但若大流量 DMA 优先级高于 CPU，可能把 CPU 饿死）。
- **轮转仲裁（Round-Robin）**：大家轮流用，绝对不会饿死，但最坏等待延迟随当前活跃主设备数膨胀，抖动较大。
- **时分 / 加权仲裁（TDMA / Weighted）**：结合固定配额与轮转，兼顾可分析性与公平性，现代复杂汽车域控 SoC 普遍采用。

> [!NOTE]
> **区分“高带宽”与“低延迟”**：
> **带宽（Bandwidth ≈ 频率 × 位宽 × 突发效率）**决定每秒能倒腾多少 MB（适合以太网/CAN 大帧、高速 ADC 波形、日志黑匣子）；**延迟（Latency）**决定发出单个读请求后几纳秒能拿到结果（适合软件读外设标志位、触发紧急刹车输出）。AXI 总线带宽惊人但桥接层级深时单次冷读延迟未必比简单 AHB 低——**永远按业务诉求选路，不要把高精度周期中断里高频轮询的标志放到跨多层桥的慢外设上！**

### 3. CPU 循环搬运 vs DMA + 描述符链式搬运

| 对比维度 | CPU 循环搬运（`memcpy`） | 简单寄存器 DMA | 描述符链式 DMA（TCD / TCS） |
| --- | --- | --- | --- |
| **取指与译码消耗** | 每搬一次取一轮指令，占满 CPU 流水线 | **零取指** | **零取指** |
| **总线事务效率** | 标量零散单字访问居多 | 硬件连续突发（Burst） | 硬件突发 + **Scatter-Gather 散列聚集** |
| **中断打扰频率** | 100% 占用 CPU | 每小段结束均需中断由 CPU 重装参数 | **多段自动串链衔接**，CPU“配置一次、睡到收尾” |
| **典型车规应用** | `< 16～32 B` 的极短结构体拷贝（开 DMA 启动反而不划算） | 单缓冲定长外设收发 | 环形 ADC 采样（半满/全满双中断）、多通道 SPI 分组 MCAL 队列 |

---

## 三、双平台 DMA 机制与寄存器概念全表（S32K eDMA vs TC377 DMA）

### 1. DMA 核心概念字段跨平台映射表

> **说明**：下表对齐两颗主流车规 MCU 的设计概念；实际工程中通道数、触发源编码与位号**一律以对应型号 RM/UM 手册与 CMSIS/iLLD 头文件为准**。

| 通用概念字段 | 核心作用 | S32K（eDMA + DMAMUX） | TC377（`MODULE_DMA`：64 通道 / 双 Move Engine `ME0`/`ME1`） |
| --- | --- | --- | --- |
| **源 / 目的基址** | 指定搬运起止物理地址 | `TCD.SADDR` / `TCD.DADDR` | 通道 `TCS` 中的 `SADR` / `DADR` |
| **每次传输宽度** | 每次总线节拍搬 8/16/32/64/128 bit | `TCD.ATTR[SSIZE / DSIZE]` | 通道控制字段 `CHCFGR.CHDW`（数据宽度） |
| **小循环（单次触发量）** | 来一次外设事件脉冲搬几个字节 | **`TCD.NBYTES`**（Minor Loop 字节数） | 每次 DMA 请求搬运步数（`BLKM` / 单次事务设置） |
| **大循环（总迭代数）** | 攒够多少次脉冲才算一轮完工 | **`TCD.CITER` / `TCD.BITER`**（Major Loop；**初始值必须相等**） | `CHCFGR.TREL`（Transfer Reload 计数） |
| **地址偏移与自动回卷** | 搬外设寄存器固定不变（`0`）、搬内存自增（`+N`）、结束倒带回环形起点 | `SOFF`/`DOFF` + `SLAST`/`DLAST_SGA` | `ADICR`（源/目的增量方向、环形缓冲环绕位宽） |
| **请求点火路由** | 把几十上百个外设请求线连到特定通道 | **`DMAMUX` 通道配置 `CHCFGn`**（选 `SOURCE` + 置 `ENBL`） | 外设中断节点 **`SRC_xxx`** 置 `TOS=DMA`、`SRPN=DMA通道号` |
| **完成通知与硬件链式** | 触发半满/全满中断 + 自动切换下一份提单 | `TCD.CSR`（`INTHALF`/`INTMAJOR`/`ESG` 分散聚集指针） | `TCS` 的 **`SHADR`**（影子链表/双缓冲切换）+ `SRC_DMACHx` |

### 2. S32K eDMA 双层循环物理直觉（高频重灾区）

很多工程师刚配 S32K eDMA 时把 `NBYTES` 和 `CITER` 填反——记住这张“**小步快跑 vs 大步收网**”模型：

- **Minor Loop（`NBYTES`）**：外设拉 **1 次** DMA 请求（例如 ADC 转换完 1 个通道出 2 字节结果，或 LPUART 收到 1 个字节）时，DMA **一口气搬走多少字节**。如果 LPUART 每收 1 字节发一次脉冲，而你错配了 `NBYTES = 64, CITER = 1`，那第 1 个字节刚进门，DMA 就会一口气连读 64 次同一个 `DATA` 寄存器，抓回来 63 个重复垃圾！正确配法是 **`NBYTES = 1`（或 2），`CITER = BITER = 64`**。
- **Major Loop（`CITER` / `BITER`）**：总共等待 **64 次**外设请求、完成 64 轮 Minor Loop 后，大循环归零，硬件自动触发 **`INTMAJOR` 中断**、执行 `DLAST`（比如 `-64` 倒回缓冲起点形成环形缓冲）、并用 `BITER` 自动重装 `CITER` 准备下一轮！

> [!WARNING]
> **S32K eDMA 两项必踩校验陷阱**：
> 1. **初始化时 `CITER` 与 `BITER` 必须绝对相等（包含 `ELINK` 链接位！）**：当 Major Loop 减到 `0` 时，硬件靠把 `BITER` 拷回 `CITER` 实现重装；一旦二者不一致，写使能瞬间直接触发 eDMA 配置错误中断（`EDMA->ES` Error Status 置位，通道纹丝不动）。
> 2. **在有 D-Cache 的平台（如 S32K3 M7）上，DMA 缓冲必须放进 Non-Cacheable 区或按 32B 对齐执行 Clean/Invalidate**——否则你配对了一切总线参数，CPU 读到的还是 Cache 里的陈年旧值（详见 [03-Cache与MPU](03-Cache与MPU.md)）。

---

## 四、四步渐进式实战代码（从经典踩坑到工业级双缓冲流式架构）

按“**① 反面教材踩坑 → ② 规范的 S32K DMAMUX + eDMA 外设流初始化 → ③ 半满/全满乒乓双缓冲零丢包消费 → ④ 总线错误监控与防冲突隔离**”四步递进：

```c
#include "Std_Types.h"

/* ============================================================================
 * 第 1 步（反面教材）：DMAMUX 未配、NBYTES/CITER 搞反、M7 漏 Cache 对齐
 * ============================================================================ */
void Bad_DmaSetup(void)
{
    /* 坑 A：只配了 eDMA TCD 忘了开 DMAMUX->CHCFG[0] 的 SOURCE 和 ENBL，通道永远等不到脉冲！ */
    /* 坑 B：UART 按字节触发接收 64B 帧，却误设 NBYTES=64, CITER=1，第一字节到来就读爆 FIFO！ */
    /* 坑 C：缓冲放在默认 Write-Back SRAM 且未 32B 对齐，在 S32K3 上收进旧帧并误伤相邻变量！ */
}

/* ============================================================================
 * 第 2 步（标准外设→内存流初始化）：DMAMUX 先关再配 + TCD 双循环 + 自动倒带回卷
 * ============================================================================ */
#define ADC_RING_SAMPLES     (64u)   /* 必须为偶数以便半满中断均分；总字节 128B 刚好是 32B 的 4 倍！ */

/* 放在 Non-Cacheable 段（如 S32K3 .mcal_bss_no_cacheable），且强制 32B 对齐兼顾突发与缓存行 */
__attribute__((section(".mcal_bss_no_cacheable"), aligned(32)))
static volatile uint16 g_adcDmaRingBuf[ADC_RING_SAMPLES];

void Safe_AdcEdmaInit(uint32 adcResultRegAddr, uint8 dmamuxSourceId)
{
    /* 1. 配置 DMAMUX（规范顺序：先禁用通道 -> 写触发源 -> 使能通道，防切换瞬间毛刺误触发） */
    DMAMUX->CHCFG[0] = 0u;
    DMAMUX->CHCFG[0] = (uint8)(DMAMUX_CHCFG_SOURCE(dmamuxSourceId) | DMAMUX_CHCFG_ENBL_Msk);

    /* 2. 先清除该通道残留完成/错误标志，关闭请求闸门 */
    DMA->CERQ = DMA_CERQ_CERQ(0u);
    DMA->CINT = DMA_CINT_CINT(0u);
    DMA->CERR = DMA_CERR_CERR(0u);

    /* 3. 编写 TCD[0] 提单：每次 ADC 触发搬 1 个 uint16（2B），共搬 64 次后倒带回起点 */
    DMA->TCD[0].SADDR = adcResultRegAddr;                /* 源：ADC 数据寄存器固定物理地址 */
    DMA->TCD[0].SOFF  = 0;                               /* 源地址读完不自增 */
    DMA->TCD[0].ATTR  = DMA_TCD_ATTR_SSIZE(1u) |         /* SSIZE=1 → 16-bit (2B) */
                        DMA_TCD_ATTR_DSIZE(1u);          /* DSIZE=1 → 16-bit (2B) */
    DMA->TCD[0].NBYTES_MLNO = 2u;                        /* Minor Loop：每次触发搬 2B */
    DMA->TCD[0].SLAST = 0;                               /* 源端大循环结束无需回卷 */

    DMA->TCD[0].DADDR = (uint32)g_adcDmaRingBuf;         /* 目的：对齐且非缓存的环形数组 */
    DMA->TCD[0].DOFF  = 2;                               /* 每次写完目的指针前进 2B */
    DMA->TCD[0].DLAST_SGA = -(int32)(sizeof(g_adcDmaRingBuf)); /* 大循环结束倒回 buf[0]！ */

    /* CITER 与 BITER 必须初始化成完全一致的 64（ELINK=0） */
    DMA->TCD[0].BITER_ELINKNO = ADC_RING_SAMPLES;
    DMA->TCD[0].CITER_ELINKNO = ADC_RING_SAMPLES;

    /* 开启 半满(INTHALF) 与 全满(INTMAJOR) 双中断，实现乒乓无锁流水线 */
    DMA->TCD[0].CSR = DMA_TCD_CSR_INTHALF_Msk | DMA_TCD_CSR_INTMAJOR_Msk;

    /* 4. 内存屏障确保 TCD 写完落盘，再使能 eDMA 硬件请求（ERQ） */
    __DSB();
    DMA->SERQ = DMA_SERQ_SERQ(0u);
}

/* ============================================================================
 * 第 3 步（乒乓双缓冲流式中断）：CPU 处理闲置半区时，DMA 同步写另一半区，零丢包！
 * ============================================================================ */
void DMA0_IRQHandler(void)
{
    /* 先读取当前硬件 CITER 还剩多少次（判断刚跨过半满点还是刚归零/重装完成点） */
    uint16 remaining = (uint16)(DMA->TCD[0].CITER_ELINKNO & 0x7FFFu);

    /* 务必尽早清除 DMA 中断标志（CINT），否则退出 ISR 立刻重入死循环！ */
    DMA->CINT = DMA_CINT_CINT(0u);

    if (remaining == (ADC_RING_SAMPLES / 2u))
    {
        /* 刚搬完前半区 [0..31]，DMA 正往后半区 [32..63] 写 → CPU 安全消费前半区 */
        App_ProcessAdcHalf((const volatile uint16 *)&g_adcDmaRingBuf[0], ADC_RING_SAMPLES / 2u);
    }
    else
    {
        /* 大循环结束已自动倒带并重装回 64，刚搬完后半区 [32..63]，DMA 正写前半区 → 消费后半区 */
        App_ProcessAdcHalf((const volatile uint16 *)&g_adcDmaRingBuf[ADC_RING_SAMPLES / 2u],
                           ADC_RING_SAMPLES / 2u);
    }
}

/* ============================================================================
 * 第 4 步（系统级总线防冲突与错误监控）：定期巡检 eDMA 错误状态寄存器 ES
 * ============================================================================ */
boolean Safe_CheckDmaBusHealth(void)
{
    /* 若出现总线错误（SBE/DBE）、配置不匹配（CITER/BITER 错误）或地址对齐违例，DMA->ES.VLD 会置 1 */
    if ((DMA->ES & DMA_ES_VLD_Msk) != 0u)
    {
        /* 记录错误通道号 DMA_ES.ERRCHN 与错误位（SAE/DAE/NCE/SGE/SBE/DBE），上报安全监控 */
        DMA->CERR = DMA_CERR_CAEI_Msk; /* 清除所有通道错误标记并执行降级恢复 */
        return FALSE;
    }
    return TRUE;
}
```

> [!CAUTION]
> **高实时工程不可忽视的三条总线与 DMA 红线**：
> 1. **禁止让“非对齐地址”踩进突发 DMA 通道**：例如用 `DSIZE = 2`（4 字节传输）或 Burst 模式往奇数地址/非 4 字节对齐地址搬运，轻则被总线桥拆成碎拍性能腰斩，重则直接触发 eDMA `DAE/SAE`（目的/源地址对齐错误）停摆！
> 2. **控制单次搬运突发长度与从设备分离（错峰分库）**：在 ADAS/电驱控制器里，把高速 DMA 缓冲区放到与 CPU 高频栈/代码**物理分离的 SRAM Bank 或 `DLMU`** 上，让 Crossbar 交叉开关真正做到双路并行零冲突；切忌把几 KB 的图形/日志 DMA 缓冲与电机控制热数据挤在同一块单口 SRAM 里抢道。
> 3. **微秒级小包（几个字节）别硬上 DMA**：写一套 TCD 寄存器、等 DMAMUX 握手、进出中断上下文保存的固定开销可能高达几十甚至上百周期——搬 `< 16 B` 数据时，CPU 直接 `LDR/STR` 往往比调动 DMA 更快更简单！

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. 配完 eDMA 忘开 `DMAMUX`** | TCD 全对但通道一直等不到点火脉冲，“配置全对就是死活不动” | 检查触发链三道关：**外设 DMA 请求使能 + `DMAMUX.ENBL` 与 `SOURCE` + `DMA->SERQ`** |
| **2. 混淆 `NBYTES` 与 `CITER`** | 外设每字节触发 1 次，误把整包长度填进 `NBYTES`，第一字节就一口气连续空读外设 FIFO | 单次脉冲搬运量填 **`NBYTES`**，总脉冲次数填 **`CITER = BITER`** |
| **3. `CITER` 与 `BITER` 不一致** | 忘记给 `BITER` 赋相同初值（或一边开了 `ELINK` 另一边没开），一使能就报配置错 | 把 `CITER` 和 `BITER` 封装成宏同时赋值，并开启 `DMA_ES` 错误中断监控 |
| **4. 缓冲地址/长度未对齐** | 用 32-bit 宽度或 Burst 搬运未按 4B/32B 对齐的缓冲，引发 eDMA `SAE/DAE` 错误停摆 | 缓冲区强制 **`__attribute__((aligned(32)))`**（同时满足 Burst 与 Cache Line） |
| **5. 进 ISR 忘清 `CINT` 标志** | 处理完半满/全满回调却没写 `DMA->CINT`，退出中断立即重入，系统假死 | 进 DMA ISR 第一步（读取完状态后）立即清 **`DMA->CINT`**（TC377 清对应 `SRC`/`CHCSR`） |
| **6. 无视总线仲裁引发 CPU 抖动** | 大流量 GTM/以太网/ADC DMA 与 CPU 高频任务同抢一块共享 SRAM，任务 WCET 超标 | 物理分库：CPU 热变量放本核 **`DSPR`/`DTCM`**，DMA 走独立 SRAM Bank 或 `DLMU` |
| **7. TC377 外设触发忘改 `TOS`** | 在 TC377 上配完 `MODULE_DMA` 通道却把触发外设的 `SRC_xxx.TOS` 留在了 `CPU0`，请求进了 CPU 而不是 DMA | 务必将触发源 `SRC_xxx` 配置为 **`TOS = DMA`、`SRPN = 对应 DMA 通道号`** |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：同样是把 1 KB 数据从外设/数组搬到 RAM，为什么 DMA 的效率和系统收益远超 CPU 写 `for` 循环 `memcpy`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **零取指开销**：CPU 循环搬运每搬一个字都要消耗流水线去取指、译码、更新地址指针、判循环与分支跳转；DMA 全部由纯硬件状态机（地址自增 + 计数）完成，零取指。
2. **突发传输（Burst）效率**：DMA 一次仲裁后连续传出多拍数据，摊薄了总线地址相位和仲裁等待开销。
3. **CPU 并行解放**：搬运期间 CPU 核可完全去执行控制算法或进入低功耗睡眠，仅在大循环结束时用中断叫醒收尾；唯一代价是若访问同一从设备时存在“周期窃取（Cycle Stealing）”的总线竞争。

</details>

**Q2：什么是总线突发传输（Burst）？“高带宽”和“低延迟”有什么区别，各在汽车 ECU 哪类场景最关键？**

<details>
<summary>点击展开参考答案与解析</summary>

- **突发传输（Burst）**：总线主控只申请一次仲裁、发送一次起始地址，紧接着连续读写多个相邻地址的数据节拍（如 INCR4/INCR8），极大抬高了有效载荷占比。
- **带宽 vs 延迟**：**带宽**是单位时间吞吐上限（MB/s），决定采集波形、CAN/以太网大帧、标定刷写等大块搬运速度；**延迟**是单次请求从发出到返回的响应时间（ns/周期），决定高频电机中断里读一次 ADC 状态寄存器或发一次刹车指令的快慢。两者独立，高吞吐长流水总线单次冷访问延迟未必最低。

</details>

**Q3：在 S32K 平台上，eDMA 的 `DMAMUX`、`NBYTES`（Minor Loop）与 `CITER`/`BITER`（Major Loop）之间是什么协作关系？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`DMAMUX`**：外设请求路由器，负责把全片众多外设脉冲（如 `ADC0_COCO`、`LPUART1_RX`）多路复用绑定到有限的 eDMA 通道上。
- **Minor Loop（`NBYTES`）**：eDMA 通道每收到 **1 次** 有效触发脉冲时，连续搬运的字节数（比如一次扫 2 字节 ADC 结果）。
- **Major Loop（`CITER` / `BITER`）**：一共累计响应多少次触发才算完整一轮；`CITER` 每完成一次 Minor Loop 减 1，减到 `0` 时触发完成中断并自动从 `BITER` 重装回初值，同时执行 `DLAST` 倒回缓冲起点形成环形循环。

</details>

**Q4：为什么双核/高负载系统里经常出现“软件什么都没改，加了一路高速 DMA 后电机控制任务执行时间突然抖动变大”？怎么定位与根治？**

<details>
<summary>点击展开参考答案与解析</summary>

这是典型的**系统总线矩阵（Crossbar）从设备争用与周期窃取**现象：新增的高速 DMA 与 CPU 正在频繁访问同一块共享 SRAM Bank（或跨同一个外设桥），总线仲裁器迫使 CPU 在加载数据或取指时插入额外等待周期（Wait States），拉长了任务 WCET。
- **根治措施**：① **存储分库隔离**——把高频控制任务的栈和热变量放进核私有的 `DSPR`/`DTCM`（不经共享 Crossbar），把 DMA 缓冲放到另一块独立 SRAM Bank 或 `DLMU`；② 合理调整交叉开关的 Master 优先级与突发节拍限制，防止高流量 DMA 长期霸占通道。

</details>

**Q5：S32K 的 eDMA 与英飞凌 TC377 的 `MODULE_DMA` 在硬件触发路由与并发架构上有何主要差异？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **触发路由**：S32K 依靠专门的 **`DMAMUX`** 硬件外设把外设请求静态选通给 eDMA 通道；TC377 没有独立 DMAMUX，而是直接利用统一的中断服务节点 **`SRC_xxx`**，把路由目标 `TOS` 设为 `DMA`、`SRPN` 填成目标 DMA 通道号（`0～63`）即可直接点火。
2. **并发与链表**：TC377 全片 `MODULE_DMA` 的 64 条通道共享内部 **2 个并发 Move Engine（`ME0`/`ME1`）**，通过 `TCS` 中的 `SHADR` 影子地址实现硬件链式双缓冲；S32K eDMA 则是通过内存中的 `TCD` 描述符配合 `DLAST_SGA` 指针完成散列-聚集（Scatter-Gather）链式衔接。

</details>

---

## 七、延伸

- [03-Cache与MPU](03-Cache与MPU.md)：DMA 一致性问题的另一半
- [05-存储层次](05-存储层次.md)：DMA 缓冲放哪个存储区最划算
- [01-寄存器模型](01-寄存器模型.md)：SFR 与寄存器访问模型
- [TC377平台](../TC377平台/README.md) / [S32K平台](../../1-L1基础/S32K平台/README.md)：平台专区
- [上级目录](../README.md)
- 工程深入场景：ADAS 域控上 ADC 高速流 + 多路 CAN DMA + GTM 同跑，CPU 访问共享 SRAM 偶发卡顿、任务抖动超标——定位到最后不是软件问题，是总线仲裁与分区规划问题；按本篇思路把各主设备缓冲迁回各自本地 RAM/错峰搬运，抖动收窄，这类"系统性性能问题"是总线知识真正的用武之地。
