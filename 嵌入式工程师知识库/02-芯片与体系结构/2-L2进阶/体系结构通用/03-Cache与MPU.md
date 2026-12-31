# Cache 与 MPU

> 一句话定位：核与慢存储之间的"隐形加速层"和"电子围栏"——Cache 带来性能也带来一致性坑，MPU 在无 MMU 的 MCU 上做内存隔离，两者都是 ECU 上"偶发诡异问题"的高发区。
> 等级：L2→L3 ｜ 前置：[04-MPU](../../1-L1基础/ARM-Cortex-M/04-MPU.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多工程师在从 S32K1（M4）升到 S32K3（M7）或调试 DMA 收发时都会撞上同一堵鬼墙：明明逻辑示波器抓到总线上已经收进了最新报文，CPU 读出来的却总是上一帧旧值；或者改个外设寄存器发现半天没反应。
> **物理根源极简单**：CPU 核跑在几百 MHz，片内 SRAM/Flash 却慢得多，因此核门前摆了一块高速 **Cache（草稿纸）**，而门口的 **MPU** 正是给每片地址贴“**这张纸能不能进草稿纸（Cacheable / Non-Cacheable）**”与“**谁能进出（R/W/X）**”标签的总闸门。DMA 控制器是直接搬运主存的独立外设，它**根本不看 CPU 的草稿纸**——两条腿不同步，就是车规上几乎所有“偶发脏数据/旧帧”的万恶之源。

---

## 一、先建硬件直觉：为什么快门前摆了草稿纸，就会跟 DMA 吵架？

在无 Cache 的低频 MCU（如 Cortex-M4）上，CPU 每次 `LDR` / `STR` 都老老实实穿过总线去敲主存大门，所以 CPU 眼里看到的世界与 DMA 搬运的主存永远是同一份。但在高性能 MCU（如 Cortex-M7 @ 160～320 MHz 或 TriCore TC377 @ 300 MHz）上，主频与 Flash/共享 SRAM 访问延迟差距拉大到十几倍：如果没有 Cache，CPU 大量时间只能干等存储器回应。

于是芯片设计者在核边上引入了 **L1 Cache（I-Cache 指令缓存 + D-Cache 数据缓存）**：它利用**时间局部性**（刚读过的很快还会再读）与**空间局部性**（读一个字节顺手把整条 **32 字节 Cache Line** 一起拽进核内），把慢主存的热点数据复制进核旁草稿纸。**所有灾难就埋在这“隐藏副本”四个字里：**

1. **发送方向（TX 陈旧主存坑）**：CPU 用 **Write-Back（写回）** 策略往 CAN 发送缓冲写了新数据——数据其实还躺在 CPU 的 D-Cache 脏行（Dirty Line）里没来得及写回主存 SRAM！此时触发 DMA 去主存搬运发包，DMA 从主存抓走的竟然是**上一帧留下的旧字节**。
2. **接收方向（RX 陈旧缓存坑）**：DMA 勤勤恳恳把外设新收到的帧直接写进了主存 SRAM，但 CPU 的 D-Cache 里还留着这片地址刚才读过的旧行（Valid）。CPU 再去读缓冲时**直接命中 D-Cache 里的旧副本**，连主存大门都不敲，完美错过硬件已经更新的新数据！
3. **跨行连坐（32 字节 Cache Line 误伤邻里）**：Cache 既不按 1 字节存、也不按 1 字节清，Cortex-M7 与 TriCore TC1.6.2P 的最小管理单位均是一整条 **32 字节 Cache Line**。如果你把 12 字节的 DMA 接收缓冲紧挨着一个普通全局标志位 `g_sysState` 放进同一条 32 字节缓存行，一旦软件调用 `Invalidate` 清空接收缓冲，**同屋住的 `g_sysState` 刚改完还没回写的值会一起灰飞烟灭！**

下面这张 3D 概念图直观对比了经过 D-Cache 缓存的“旧副本错位路径”与通过 MPU 配置 Non-Cacheable / TCM 绕行的一致性安全路径：

![CPU D-Cache、MPU 与 DMA 访存一致性路径（3D 概念图）](../../_assets/png/体系结构通用-03-Cache与MPU-3D-01.png)

把视野再放大到整颗车规芯片，核、MPU、I/D-Cache、紧耦合内存（PSPR/DSPR/ITCM/DTCM）、系统总线与 DMA 之间的完整拓扑如下：

![核—Cache/TCM—总线—DMA—外设的访问路径与保护点](../../_assets/svg/体系结构通用-03-Cache与MPU-01.svg)

---

## 二、撕开硬件黑盒：Cache 写策略、一致性维护与 TCM 免战区

### 1. 写策略：Write-Through vs Write-Back

| 写策略 | 中文名 | CPU 写命中动作 | 主存新鲜度 | 总线压力与典型用途 |
| --- | --- | --- | --- | --- |
| **Write-Through** | 写直达 | **同时写**入 Cache 行与主存（经 Write Buffer） | 主存始终最新，天然不易写脏 | 写流量直接压向慢总线；常用于对写一致敏感但读多写少的配置数据 |
| **Write-Back** | 写回 | **仅写 Cache** 并标 **`Dirty=1`**，仅当该行被换出或显式 Clean 时才刷回主存 | 主存可能长期滞后（含旧值） | 吞吐最高、总线最省；**Cortex-M7 / TC377 等车规 L1 D-Cache 通用首选**，但必须配合软件/MPU 一致性管理 |

配合**写分配（Write-Allocate）**与**写不分配（No-Write-Allocate）**决定“写未命中时要不要顺便把整条 32B Cache Line 读进来”。Write-Back 通常搭配 Write-Allocate，这也意味着**哪怕 CPU 只是给数组赋了一个初值，也可能把整条 32B 行拉进 D-Cache！**

### 2. 一致性三大根源与维护原语（Clean vs Invalidate）

| 一致性维护原语 | 硬件底层到底干了什么 | 工程使用口诀 | 错用后果 |
| --- | --- | --- | --- |
| **Clean（清理 / 刷脏）** | 把 Cache 里 `Dirty=1` 的行**写回主存 SRAM**，清零脏位但行仍 `Valid` | **CPU 写完，准备交给 DMA 发送之前** | 发送侧漏 Clean → DMA 发出上一轮残留旧帧 |
| **Invalidate（失效 / 作废）** | 直接把 Cache 行标记为 **`Valid=0`（丢弃不写回！）**，下次 CPU 读强制重回主存拉取 | **DMA 写入主存完毕，CPU 准备读取之前** | 接收侧漏 Invalidate → CPU 死读 Cache 旧缓存 |
| **Clean & Invalidate** | 先写回脏数据，再整行作废 | 混用区域或切换缓冲区归属权兜底 | 若同 Cache Line 住着非对齐的邻近变量，仍有在 DMA 写入期间发生脏行覆盖的风险 |

> [!TIP]
> **车规一致性的三条铁口诀**：
> 1. **CPU 写 → 给别人（DMA/他核）看之前：先 `Clean`**（并紧跟 `__DSB()`）；
> 2. **别人（DMA/他核）写 → CPU 去读之前：先 `Invalidate`**（并注意缓冲必须按 **32B Cache Line 对齐且占满整数倍行**）；
> 3. **最优工程解不是到处手写 Clean/Invalidate，而是直接通过 MPU 或地址分段把 DMA 共享区划成 `Non-Cacheable`**——不经过草稿纸，就永远不会有两份副本！

### 3. 为什么 TC377 的 DSPR/PSPR 与 M7 的 ITCM/DTCM 天然免受 Cache 之苦？

观察上方拓扑图中的绿色通道：每颗核心私有紧耦合内存（TC377 的 `PSPR`/`DSPR`，Cortex-M7 的 `ITCM`/`DTCM`）**直接挂在内核私有零等待端口上，硬件链路完全不经过 L1 Cache**：

- **零 Miss、零驱逐、零一致隐患**：热点变量放 `DSPR`、高频中断放 `PSPR`/`ITCM`，既享受单周期极速响应，又彻底摆脱 Cache 一致性抖动与计算耗时波动。
- **工程代偿与边界**：TCM 容量金贵（几十到一两百 KB），且在 TC377 上只有访问**本核** DSPR 才算零等待；若 DMA 或其他核心频繁读写某块内存，仍建议放置到共享 `DLMU`/`SRAM` 的非缓存区（详参 [05-存储层次](05-存储层次.md)）。

---

## 三、MPU 在 Cache 与隔离中的双重核心职能 + 双平台对照

很多工程师学完 [04-MPU](../../1-L1基础/ARM-Cortex-M/04-MPU.md) 以为 MPU 只管“能不能读写（AP）和能不能执行（XN）”，其实在带 Cache 的 Cortex-M7 上，**MPU 还握着第二把生杀大权——通过 `TEX/S/C/B` 决定每一段物理地址的“存储属性与缓存策略”**！

### 1. Cortex-M7（ARMv7-M）关键存储类型与 `TEX/S/C/B` 速查

| 存储区域类型 | `TEX / S / C / B` 推荐组合 | 硬件真实行为（M7） | 典型车规归宿 |
| --- | --- | --- | --- |
| **Normal Write-Back**（推荐默认高速区） | `TEX=001, C=1, B=1`（或 `TEX=000, C=1, B=1`） | 允许 I/D-Cache 缓存 + 写回合并，性能最大化 | `.text`、`.data`、`.bss`、普通任务栈 |
| **Normal Non-Cacheable**（DMA 黄金区） | `TEX=001, C=0, B=0`（`S` 可按需设） | **彻底旁路 L1 Cache**，仍允许 CPU 总线合并有序发包，零一致性维护开销 | **DMA 收发缓冲区、多核 IPC 共享环形队列** |
| **Device / Strongly-Ordered**（外设禁区） | `TEX=000, C=0, B=1`（Shared Device）或 `B=0`（SO） | **严禁缓存、严禁乱序合并读写、必须标 `XN=1`** | **所有外设 SFR 寄存器**（若错设成 Cacheable，读状态位永远读到假值！） |

### 2. 双平台硬件体系对照：TC377 vs S32K（M4 / M7）

| 对比维度 | TC377（TriCore `TC1.6.2P`） | S32K（Cortex-M4 / M7） |
| --- | --- | --- |
| **指令缓存（I/P-Cache）** | 每核 **32 KB P-Cache**（2 路组相联，32B 行，缓存 PFlash 取指；`PSPR` 不经过 Cache） | S32K1（M4）无 I-Cache（靠 Flash 预取缓冲）；S32K3（M7）带 L1 I-Cache（32B 行，容量查 RM） |
| **数据缓存（D-Cache）** | 每核 **16 KB D-Cache**（2 路组相联，32B 行；`DSPR` 与 `0xA/0xB` 段完全绕过 Cache） | S32K1（M4）无 D-Cache；S32K3（M7）带 L1 D-Cache（32B 行） |
| **如何划出 Non-Cacheable 区** | **硬件地址分段天然自带双视图**：同一物理存储访问 `0x8/0x9` 段走 Cache，访问 **`0xA/0xB` 段自动绕过 Cache** | 依赖 **MPU `TEX=1, C=0, B=0`** 把指定物理 SRAM 区域（如链接脚本 `.nc_dma_ram`）配置为 Non-Cacheable |
| **核内 MPU 保护模型** | `SYSCON.PROTEN` 使能范围式硬件 MPU（`DPR0..17`/`CPR0..9` + 6 套 `PRS` 上下文保护集） | S32K1 无核内 ARM MPU（用总线 **`SYSMPU`**）；S32K3 带 **16 区 ARM MPU + 总线 `XRDC`** |
| **典型量产工程结论** | 热点任务变量放 `DSPR`，DMA/核间共享缓冲映射或访问至 **`0xA/0xB` 非缓存段** | S32K3 上外设 SFR 配 Device；专门划出对齐的 **Non-Cacheable SRAM 段**专供 eDMA/ENET/FlexCAN DMA |

> [!WARNING]
> **切忌“一刀切关掉全片 D-Cache”或把全片 SRAM 都配成 Non-Cacheable！**
> 遇到 DMA 一致性 Bug 时，新手最冲动的做法就是把 `SCB_DisableDCache()` 一调了事——这等于花 M7 的钱买 M4 的算力，主频算力与滤波算法耗时可能直接暴跌 3～5 倍！正确解法永远是：**仅把 DMA 共享区与多核信箱精确切入 Non-Cacheable 区域**，其余 95% 的任务代码与变量继续享受 Write-Back 极速缓存。

---

## 四、四步渐进式实战代码（从 DMA 鬼影 Bug 到双平台零踩坑工程模板）

按“**① 反面教材复现（为什么偶发旧帧） → ② 软件 Clean/Invalidate + 32B 对齐自救 → ③ M7 MPU 划定专用 Non-Cacheable DMA 段（量产推荐） → ④ TC377 非缓存段视图与屏障联动**”四步展开：

```c
#include "Std_Types.h"

/* ============================================================================
 * 第 1 步（反面教材）：未对齐缓冲 + 漏掉 Clean/Invalidate，S32K3 M7 上必现偶发旧帧
 * ============================================================================ */
static uint8  g_badRxBuf[16];     /* 既没 32B 对齐，又位于默认 Write-Back SRAM 中 */
static uint32 g_unrelatedFlag;    /* 极可能与 g_badRxBuf 挤在同一个 32B Cache Line 里！ */

void Bad_DmaTransferExample(void)
{
    /* 1. 假设 DMA 已把最新 16 字节报文写入 SRAM 中的 g_badRxBuf；
     *    但此前 CPU 碰巧读过 g_badRxBuf[0]，D-Cache 里存着 Valid 旧行！ */
    uint8 firstByte = g_badRxBuf[0]; /* 悲剧：直接命中旧 Cache，根本没看到 DMA 新数据！ */

    /* 2. 哪怕有人事后补了一句 Invalidate，由于没 32B 对齐，整条 32B 行被丢弃，
     *    同行的 g_unrelatedFlag 若刚被修改还没写回，也会被一起抹除丢失！ */
    (void)firstByte;
    (void)g_unrelatedFlag;
}

/* ============================================================================
 * 第 2 步（软件维护补救版）：32B Cache Line 严格对齐与填充 + Clean/Invalidate
 * ============================================================================ */
#define CACHE_LINE_SIZE   (32u)

/* 强制起始地址 32B 对齐，且长度向上凑齐 32B 整数倍，彻底杜绝“跨行连坐”其他变量 */
__attribute__((aligned(CACHE_LINE_SIZE)))
static uint8 g_safeTxBuf[64];

__attribute__((aligned(CACHE_LINE_SIZE)))
static uint8 g_safeRxBuf[64];

void Safe_DmaSoftwareCoherence_Tx(uint32 txBytes)
{
    /* 1. CPU 填充待发送数据到 g_safeTxBuf... */
    /* 2. 启动 DMA 发送前：将 D-Cache 脏行刷回物理 SRAM，确保 DMA 搬走最新数据 */
    SCB_CleanDCache_by_Addr((uint32 *)g_safeTxBuf, (int32)sizeof(g_safeTxBuf));
    __DSB();

    /* 3. 启动外设 DMA TX... */
    (void)txBytes;
}

void Safe_DmaSoftwareCoherence_RxCompleteIsr(void)
{
    /* DMA 完成搬运后、CPU 读取 g_safeRxBuf 之前：作废对应 Cache 行，强迫从 SRAM 读新值 */
    SCB_InvalidateDCache_by_Addr((uint32 *)g_safeRxBuf, (int32)sizeof(g_safeRxBuf));
    __DSB();

    /* 此时再安全解析 g_safeRxBuf[0..N] */
}

/* ============================================================================
 * 第 3 步（量产推荐架构：Linker 段 + MPU Non-Cacheable 区，零运行时维护开销）
 * ============================================================================ */
/* 链接脚本中专门划分按区域大小对齐（如 32KB）的 .mcal_bss_no_cacheable 段：
 *   __NC_DMA_START = 0x20400000; (32KB 对齐) */
__attribute__((section(".mcal_bss_no_cacheable")))
static uint8 g_dmaRingRxBuf[256];

void Safe_MpuSetupNonCacheableDmaRegion(uint32 ncBaseAddr32kAligned)
{
    ARM_MPU_Disable();
    SCB->SHCSR |= SCB_SHCSR_MEMFAULTENA_Msk;

    /* 将 DMA 共享 SRAM 区域设为 Normal Non-Cacheable (TEX=1, C=0, B=0) + 禁止执行 (XN=1) */
    ARM_MPU_SetRegion(
        ARM_MPU_RBAR(2u, ncBaseAddr32kAligned),
        ARM_MPU_RASR(1u,                 /* XN=1：DMA 数据缓冲禁止代码执行 */
                     0x3u,               /* AP=011：Full Access */
                     1u, 1u, 0u, 0u,     /* TEX=1, S=1, C=0, B=0 → Normal Non-Cacheable */
                     0u,
                     14u));              /* SIZE=14 → 32KB */

    ARM_MPU_Enable(MPU_CTRL_PRIVDEFENA_Msk);
    /* 使能前后确保屏障同步，且初始化后建议清理一次全局 Cache 防早期残留脏行 */
    SCB_CleanInvalidateDCache();
}

/* ============================================================================
 * 第 4 步（TC377 双平台对照技巧）：利用 0xA/0xB 非缓存段视图 + __dsync()
 * ============================================================================ */
/* 在 TC377 上，把 DMA/核间共享数据放 DLMU/LMU：
 *   同一物理内存的 0x9000xxxx 视图走 D-Cache，而 0xB000xxxx 视图直接硬件绕过 D-Cache！
 *   链接脚本（.lsl）里直接把 DMA 共享区分配到 0xB000_0000 非缓存段即可免维护。
 *   在向 DMA 移交控制权写入触发寄存器前，务必补 __dsync() 保证共享缓冲写操作已全部落地。 */
```

> [!CAUTION]
> **S32K3（M7）两项高发生产踩坑警告**：
> 1. **开 D-Cache 之前一定要先全片 `SCB_InvalidateDCache()`**！刚上电时 D-Cache Tag RAM 里全是随机垃圾状态，如果不先全片 Invalidate 就直接开 `SCB_EnableDCache()`，CPU 会把随机垃圾当成有效缓存命中，系统秒变玄学随机跑飞（CMSIS `SCB_EnableDCache()` 内部已自带全片 Invalidate，切忌自己手写寄存器开关绕过它）。
> 2. **把外设寄存器或 DMA 描述符配成 Cacheable 是绝对死罪**：外设寄存器读操作有硬件副作用（例如读状态清标志）且会被外设自行改写，必须落在 `Device / Strongly-Ordered`（不可缓存、禁乱序）区间！

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. DMA 收发偶发读到上一帧旧值** | M7 上 DMA 缓冲区开了 Write-Back 却未配非缓存区，也未在收后 `Invalidate`/发前 `Clean` | 优先通过 MPU 把 DMA 专属段配成 `Normal Non-Cacheable`；否则严格执行 **发前 Clean + 收后 Invalidate** |
| **2. 缓冲区未按 32B Cache Line 对齐** | 调用 `InvalidateDCache_by_Addr` 时把共享同一条 32B 行的相邻全局状态变量一并作废回滚 | 凡需要手工 Cache 维护的缓冲区，一律 **`__attribute__((aligned(32)))` 且长度为 32 的倍数** |
| **3. M7 上忽略预测取指（Speculative Linefill）** | CPU 根本没读 DMA RX 缓冲，但 M7 分支预测或顺序预取悄悄把缓冲行拉进了 Cache，DMA 完再读中招 | 最稳方案依然是放 **Non-Cacheable 段**；若必须软件维护，应在 DMA 启动前清理且确保 DMA 完成后再 `Invalidate` 一次 |
| **4. 搬运代码到 RAM 后忘了失效 I-Cache** | Bootloader / OTA 往 RAM/PSPR 拷完新固件直接跳转，M7 的 I-Cache 还存着该地址的旧指令 | 自搬运代码运行前执行 `SCB_CleanDCache_by_Addr`（写穿 D-Cache）+ `SCB_InvalidateICache()` + `__DSB(); __ISB();` |
| **5. 外设地址或背景区误配 Cacheable** | 修改 MPU 默认映射不小心把 `0x4000_0000` 外设区落入 Write-Back 规则，外设轮询死循环 | 外设 SFR 区务必显式锁定为 **`Device` 属性 + `XN = 1`** |
| **6. TC377 混用 `0x9` 与 `0xB` 段访问同一变量** | 核 A 通过 `0x9` 缓存视图读写某变量，核 B 或 DMA 通过 `0xB` 非缓存视图读写同一物理地址，依然不匹配 | 同一共享对象在全工程内**统一只用一种视图**（共享即全走 `0xB` 非缓存段，绝不双视图混用） |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：Write-Through（写直达）和 Write-Back（写回）有什么区别？为什么 Cortex-M7 的 D-Cache 常用 Write-Back，它带来了什么一致性隐患？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **机制区别**：Write-Through 在 CPU 写命中时同步把数据写进 Cache 和主存，主存永远新鲜但总线写流量大；Write-Back 只写 Cache 并标 `Dirty=1`，等行被替换或主动 `Clean` 时才刷回主存，性能高且节省总线带宽。
2. **隐患来源**：Write-Back 导致“**CPU 眼里的新数据滞留在 Cache 里，主存里的还是过时旧值**”。当 DMA 控制器或另一个 CPU 核直接去主存搬运数据（TX）或写入新数据（RX）时，双方看到的根本不是同一份拷贝。

</details>

**Q2：DMA 与 CPU D-Cache 的一致性问题在发送（TX）和接收（RX）两个方向上分别怎么发生、怎么彻底解决？**

<details>
<summary>点击展开参考答案与解析</summary>

- **TX 发送方向**：CPU 填好发送数组后数据还脏在 D-Cache 里，若直接发 DMA，DMA 从主存读走旧值 → 必须在启动 DMA 前调用 **`SCB_CleanDCache_by_Addr()` + `__DSB()`** 把脏行刷入主存。
- **RX 接收方向**：DMA 把新数据写进主存，但 D-Cache 仍缓存着旧行，CPU 读到旧值 → 必须在 DMA 完成且 CPU 读取前调用 **`SCB_InvalidateDCache_by_Addr()` + `__DSB()`** 作废旧行。
- **根本工程解法**：把 DMA 缓冲与描述符放进专门的 **Non-Cacheable 段**（S32K3 通过 MPU `TEX=1, C=0, B=0` 配置，TC377 走 `0xA/0xB` 非缓存段），从硬件路径上彻底免除两套副本。

</details>

**Q3：为什么对未按 32 字节对齐的 DMA 缓冲执行 `SCB_InvalidateDCache_by_Addr()` 极度危险？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 Cortex-M7（及 TC377）的 Cache 最小管理粒度是一整条 **32 字节 Cache Line**。如果 12 字节的 DMA 缓冲与另一个普通的全局变量 `flag` 落在同一条 32 字节 Cache Line 里，当你为消费 DMA 数据而调用 `Invalidate` 作废这整条 32B 行时，**`flag` 刚在 Cache 里被 CPU 修改、尚未写回主存的脏值也会被无情抛弃回滚**，制造比读到旧报文更诡异的“全局变量莫名恢复成旧值”幽灵 Bug！因此软件维护版缓冲必须强制 **`aligned(32)` 且占满 32 字节整数倍**。

</details>

**Q4：同样具备 32 KB P-Cache 和 16 KB D-Cache，为什么在 TC377 上工程师很少感到 Cache 一致性带来的痛苦？**

<details>
<summary>点击展开参考答案与解析</summary>

核心原因有两点架构加持：① 每核私有的 **`DSPR`/`PSPR`（紧耦合内存）硬件上根本不经过 P/D-Cache**，大部分本核栈、局部变量和热点函数直接落在 TCM 上天然零一致性风险；② 对于跨核和 DMA 共享的 `DLMU`/`LMU`，TC377 地址空间在硬件层直接劈成了 **`0x8/0x9`（可缓存视图）** 与 **`0xA/0xB`（非缓存视图）**，链接脚本只需把共享 DMA 缓冲绑到 `0xB` 段即可免去全部手动 Clean/Invalidate 操作。

</details>

**Q5：Bootloader 往 SRAM 搬运了一段代码（如 Flash 擦写算法或 App 升级跳转）后，在带 Cache 的 M7 核上直接跳转执行为什么会出错？该如何收尾？**

<details>
<summary>点击展开参考答案与解析</summary>

有两重哈佛架构与 Cache 隔离坑：① **D-Cache 与 I-Cache 彼此独立**：CPU 刚搬运完的代码可能还脏在 **D-Cache** 里没写到物理 SRAM，而 I-Cache 取指看的是主存；② **I-Cache 可能存有同地址的旧指令**。正确跳转前必须顺序执行：**`SCB_CleanDCache_by_Addr()`（把新指令从 D-Cache 刷进 SRAM）→ `SCB_InvalidateICache()`（清空旧指令缓存）→ `__DSB(); __ISB();`（同步内存与冲刷指令流水线）**，再跳转执行。

</details>

---

## 七、延伸

- [04-总线与DMA](04-总线与DMA.md)：一致性问题的另一端——DMA 引擎怎么工作
- [05-存储层次](05-存储层次.md)：DSPR/PSPR/TCM 在金字塔中的位置
- [01-寄存器模型](01-寄存器模型.md)：fault 之后先看哪些寄存器
- [ARM-Cortex-M](../../1-L1基础/ARM-Cortex-M/README.md)：M4/M7 MPU 细节
- [多核架构](../../3-L3高级/多核架构/README.md)：核间共享与一致性问题
- [上级目录](../README.md)
- 工程深入场景：S32K3（M7 带 D-cache）项目里 CAN 报文经 DMA 收发，台架偶发"收到旧帧/坏帧"——十有八九是收发两侧没做 invalidate/clean；量产前把 DMA 缓冲改设非缓存 MPU 区域，问题消失，这是本篇一致性口诀最常兑现的场景。
