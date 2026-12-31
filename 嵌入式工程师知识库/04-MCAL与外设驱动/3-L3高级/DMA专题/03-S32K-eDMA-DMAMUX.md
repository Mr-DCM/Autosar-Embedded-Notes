# 03-S32K-eDMA-DMAMUX

> 一句话定位：S32K 的搬运体系是"总台（DMAMUX）+ 搬运队（eDMA）"两层——请求先过总台排线，再由带 TCD 描述符的真 DMA 干活，本篇记住使能路径与两个串口场景即可。
> 等级：L2→L3 ｜ 前置：[01-DMA原理](01-DMA原理.md)

## 太长不看

> - 人话直觉：DMAMUX 是个"请求路由器"，把几十路外设请求排到 eDMA 通道上（**S32K14x 为 16 通道**，S32K11x 仅 4 通道，**S32K3xx 为 32 通道**）；真正搬数据的是 eDMA，每条通道一张 TCD 小表格装着搬运规则。
> - 本篇解决：两层结构怎么理解、一条通道从请求到搬运的使能路径（三步）、LPUART/LPSPI 怎么搭、S32K1 SDK 与 S32K3 RTD 怎么区分。
> - 赶时间记住：①先配 DMAMUX（选源→选通道→使能），再配 eDMA（写 TCD→开中断→使能）；②每条 TCD 只支持单方向搬运，全双工外设（LPUART/LPSPI）须配 TX/RX 两条独立通道；③S32K1 SDK 用 `EDMA_DRV_*`+`PCC`，S32K3 RTD 用 `Dma_Ip_*`（无 PCC），AUTOSAR 工程里常以 CDD/MCAL Mcl 形态封装。

## 原理

### 双层结构：总台 + 搬运队

![S32K eDMA + DMAMUX 双层结构直觉图](../../_assets/svg/DMA专题-03-S32K-eDMA-DMAMUX-01.svg)

两句话记住分工：**DMAMUX 决定"哪路请求用哪条通道"（接线员），eDMA 决定"这条通道怎么搬"（搬运规则在 TCD）**。对比 TC377：TC377 也不是“设计期固化”，而是通过中断路由器（IR）动态配置 `SRC_x.B.TOS = 1 (DMA)` + `SRC_x.B.SRPN = DMA 通道号` 来路由外设请求；S32K 则把这层路由独立成 DMAMUX 外设。

### 通道使能三步路径

1. **配 DMAMUX**：给目标通道写 CHCFG——选择请求源（Source Number）并使能该路由；
2. **配 eDMA**：为该通道填 TCD（源地址、目的地址、搬运宽度、major/minor 计数、步进、完成中断使能）；
3. **使能通道**：置 ERQ（通道请求使能）位，请求一来即开始搬运；完成后按 TCD 配置发中断/自动加载下一 TCD。

> [!TIP]
> **严格使能顺序避免“冷启动纹丝不动/丢首拍”**：按 **“开时钟（K1 `PCC` / K3 `MC_ME`）→ 配 `DMAMUX` → 写全 `TCD` → 置 `ERQ` → 最后开外设侧 DMA 请求输出”** 执行；少开 `DMAMUX` 请求永远排不进 eDMA，先开外设请求则首拍直接丢失。

### 软件生态一句话（注意区分 S32K1 SDK 与 S32K3 RTD）

- **S32K1xx（SDK 生态）**：时钟门控走 **`PCC`**，DMA 驱动 API 为 **`EDMA_DRV_*`**（配合 `DMAMUX`）；
- **S32K3xx（RTD 生态）**：已弃用 `PCC`（改为 `MC_ME`/`MC_CGM`），DMA 底层驱动 API 为 **`Dma_Ip_*`**（MCAL 侧由 `Mcl` 模块管理 eDMA/DMAMUX）；
- 在 AUTOSAR 工程中，DMA 并非标准独立 MCAL 模块，常通过 CDD 或厂商扩展模块（如 NXP `Mcl`）为 LPUART/LPSPI/Adc 提供后台搬运（接入规范见 2-L2进阶/CDD设计方法论）。

### 典型场景（点到即止）

- **LPUART 收发**：收 = 请求源"接收满" → 路由 CHx → TCD（`LPUART->DATA` 固定地址 → RAM 递增）；发 = 请求源"发送空" → 另一条通道（RAM 递增 → `LPUART->DATA`），两条通道配一对，高速串口不再逐字节进中断；
- **LPSPI 全双工收发**：由于单条 eDMA TCD 仅支持单一传输方向（`SADDR → DADDR`），全双工 LPSPI DMA **必须配置两条独立通道**——**TX 通道（RAM → `LPSPI->TDR`，由 TX 空请求触发）** 与 **RX 通道（`LPSPI->RDR` → RAM，由 RX 满请求触发）**，不可用单条 TCD 同时完成收发。

> [!WARNING]
> **区分 S32K1 SDK 与 S32K3 RTD，且全双工必须双通道**：K1（K11x 4ch / K14x 16ch）走 `PCC` + `EDMA_DRV_*`，K3（32ch）已移除 `PCC` 改用 `MC_ME`/`MC_CGM` + `Dma_Ip_*`（MCAL `Mcl`）；无论哪代，单张 `TCD` 只支持单一 `SADDR → DADDR` 方向，切勿试图用单通道完成 `LPSPI` 全双工收发。

## 双平台对照

| 对照维度 | S32K eDMA + DMAMUX | TC377 `MODULE_DMA`（单模块 64 通道） |
|---|---|---|
| 结构 | 单 eDMA（**K14x 16 通道** / K11x 4 通道 / **K3xx 32 通道**）+ 前置 DMAMUX | **1 个 DMA 模块、64 通道（CH0..CH63）、2 个搬运引擎（ME0/ME1）**（TC38x/TC39x 为 128 通道；无 DMA0/DMA1） |
| 路由配置 | 运行期写 DMAMUX `CHCFG` 选源（显式一层） | 运行期经 IR 动态配置 `SRC_x.B.TOS=1(DMA)` + `SRPN=通道号`（绝非固化） |
| 规则载体 | 每通道一张 TCD 描述符 | 每通道寄存器组 / TCS（事务控制集） |
| 链式接力 | TCD 完成后自动加载下一 TCD（scatter-gather） | 通道链接（chaining）/ 阴影寄存器双缓冲 |
| 优先级 | 固定优先级或轮转仲裁 | 通道号硬件固定优先级（号大优先）+ ME0/ME1 双引擎并发 |
| 官方驱动 | S32K1 SDK：`EDMA_DRV_*`；S32K3 RTD：`Dma_Ip_*`（MCAL `Mcl`） | iLLD `IfxDma` 系列 / 英飞凌 MCAL 扩展 `Dma` |
| 常见接入 | CDD / `Mcl` 包装给 LPUART/LPSPI/Adc | CDD / `Dma` 包装给 EVADC/QSPI/ASCLIN/GTM |

一句话记：**两平台的外设→DMA 路由都支持运行期动态配置**——S32K 靠独立的 DMAMUX `CHCFG`，TC377 靠中断路由器 IR 的 `SRC_x`（`TOS=DMA` + `SRPN=通道号`）；在 S32K 上移植最容易踩的就是“忘了配 DMAMUX”以及“混用 K1 16 通道/SDK 与 K3 32 通道/RTD”。

## 配置要点

| 配置项 | 关键字段 / 动作 | 工程约定 | 易错点 |
|---|---|---|---|
| 请求源映射（DMAMUX） | 写 `CHCFG` 选 `Source Number` 并使能 | 源编号严格对照芯片 RM 手册建表 | 凭印象填错源号，或写完忘置使能位 |
| 通道资源表 | S32K14x 16ch / K11x 4ch / S32K3xx 32ch | 全工程统一分配，全双工收发成对分配 | 多 CDD 撞上同一通道互覆盖 |
| TCD 完整性 | 源/目的、位宽、`minor`/`major` 计数、步进、中断 | 关中断窗口内一次写全再开跑 | `minor` 与 `major` 计数概念混用，搬运总量算错 |
| 代际初始化路径 | K1：`PCC`→DMAMUX→`EDMA_DRV_*`；K3：`MC_ME`→`Dma_Ip_Init` | 按平台分代封装或交由 MCAL `Mcl` 管理 | 把 K1 `PCC` / `EDMA_DRV` 代码直接套给 K3 |
| AUTOSAR 接口边界 | 以 CDD 或 `Mcl` 暴露搬运服务 | TCD/CHCFG 细节内聚于驱动层（见 CDD/01、CDD/03） | 上层业务直接操作通道寄存器破坏封装 |

## 代码示例

```c
/* S32K14x SDK 风格伪代码：LPUART0 RX → RAM 环形缓冲（概念级）
 * 注：S32K1xx 使用 PCC 时钟门控与 EDMA_DRV_* / DMAMUX 接口；
 *     S32K3xx RTD 已移除 PCC，对应使用 Dma_Ip_SetLogicChannelTransferList / Dma_Ip_SetLogicChannelCommand */
void CddDma_LpuartRx_Init(void)
{
    /* 1) DMAMUX：把"LPUART0 RX 请求源"路由到 eDMA 通道 0 并使能（具体源号查对应型号 RM） */
    DMAMUX_SetSource(0u, DMAMUX_LPUART0_RX);   /* CH0 ← LPUART0 RX 源 */
    DMAMUX_EnableChannel(0u);

    /* 2) eDMA：为通道 0 填 TCD 工单（单方向：LPUART0->DATA → RAM） */
    edma_channel_config_t tcd = {
        .srcAddr          = (uint32)&LPUART0->DATA,  /* 外设数据寄存器，固定 */
        .destAddr         = (uint32)g_uartRxBuf,      /* RAM，每字节 +1 */
        .srcWidth         = WIDTH_BYTE,
        .destWidth        = WIDTH_BYTE,
        .minorLoopCount   = 1u,                       /* 每请求搬 1 字节 */
        .majorLoopCount   = UART_BUF_SIZE,            /* 攒满整缓冲算一单 */
        .srcStep          = STEP_0,
        .destStep         = STEP_1,
        .intMode          = INT_ON_MAJOR_DONE,        /* 满了才喊 CPU */
    };
    EDMA_DRV_ConfigChannel(0u, &tcd);
    EDMA_DRV_InstallCallback(0u, CddDma_UartRxDone);

    /* 3) 使能通道请求：接线完成，请求一到就搬 */
    EDMA_DRV_StartChannel(0u);
    LPUART_EnableRxDma(LPUART0);              /* 外设侧：开 DMA 请求输出 */
}

/* 完成中断：环形缓冲翻面 + 重挂 */
void CddDma_UartRxDone(void *param)
{
    (void)param;
    EDMA_DRV_ClearIntFlag(0u);
    UartRing_OnHalfFull();                    /* 半满/全满双缓冲交接 */
    EDMA_DRV_SetDestAddr(0u, (uint32)UartRing_NextHalf());
    EDMA_DRV_StartChannel(0u);
}
```

## 易错点与陷阱

1. **现象**：TCD 配得完美，通道纹丝不动。**原因**：忘了配/使能 DMAMUX（请求根本没排到通道）。**对策**：牢记三步路径——MUX 先行；调试先读 CHCFG 确认源号。
2. **现象**：请求源编号抄错，搬的是别的外设的数据。**原因**：Source Number 是手册定死的编号表，凭印象填必错。**对策**：编号表进设计文档，配置评审对表打钩。
3. **现象**：搬运次数忽多忽少。**原因**：minor/major 计数单位搞混（每次请求搬几个 × 共几单）。**对策**：minor=单请求搬运量，major=请求数，两者相乘才是总量，对着 TCD 字段名义理解。
4. **现象**：双缓冲切换后写穿缓冲。**原因**：换目的地址时通道还使能着，新地址没生效就来了新请求。**对策**：停通道→改 TCD→再启动；或用链接 TCD 让硬件自动换。
5. **现象**：外设侧不动，只有 DMA 空等。**原因**：外设的 DMA 请求输出没打开（LPUART 的 DMA 使能位，或 S32K1 的 PCC / S32K3 的 MC_ME 时钟门控没开）。**对策**：使能路径最后一步"外设侧开请求"别漏。
6. **现象**：多 CDD 各配各的通道，偶发互相覆盖。**原因**：没有全工程通道分配表，两个 CDD 用了同一条。**对策**：通道号集中分配、宏定义统一管理（见 CDD/04 模板）。

> [!CAUTION]
> **S32K3xx Cortex-M7 D-Cache 一致性红线**：S32K1xx（Cortex-M4/M0+）无数据 Cache，而 S32K3xx（Cortex-M7）开启 D-Cache 后，eDMA 绕过内核直写 SRAM——若不把 DMA 缓冲放在 **Non-Cacheable MPU 段**（或 TX 前执行 `Cache Clean`、RX 后执行 `Cache Invalidate`），CPU 会持续读到陈旧的 Cache 脏数据。

## 面试高频题

1. **DMAMUX 和 eDMA 各干什么？为什么 S32K 要两层？**

<details>
<summary>点击展开参考答案与解析</summary>

`DMAMUX` 是请求路由器（外设源 → 通道），`eDMA` 是实际搬运引擎（按 `TCD` 规则执行）；两层解耦让有限的 eDMA 通道（S32K11x 4ch / S32K14x 16ch / S32K3xx 32ch）能灵活承接上百路外设请求源，无需硬件写死绑定。

</details>

2. **描述一条通道的完整使能路径。**

<details>
<summary>点击展开参考答案与解析</summary>

开外设时钟（K1 `PCC` / K3 `MC_ME`）→ 配 `DMAMUX` 选定 Source Number 并使能 → 写全 `eDMA TCD`（含步进、计数与中断）→ 置 `ERQ` 使能通道请求 → 最后打开外设侧 DMA 请求输出。

</details>

3. **TCD 是什么？为什么说它是"工单"？**

<details>
<summary>点击展开参考答案与解析</summary>

`TCD`（Transfer Control Descriptor）是每条通道的传输控制描述符，源/目的地址、数据位宽、`minor`/`major` 循环次数、偏移步进与完成后动作（中断/scatter-gather 链接下一 TCD）全部写在里面；CPU 只负责填好交单，eDMA 硬件照单全自动执行。

</details>

4. **LPUART / LPSPI 的 DMA 收发怎么搭？**

<details>
<summary>点击展开参考答案与解析</summary>

单条 `TCD` 仅支持单一传输方向，因此必须成对配置两条独立通道：收（RX 满请求 → 外设 `DATA`/`RDR` 到 RAM）与发（TX 空请求 → RAM 到外设 `DATA`/`TDR`），配合完成中断（或链表 TCD）切换双缓冲；若在 S32K3xx 上开启了 D-Cache，还需保证缓冲位于 Non-Cacheable 区或显式维护 Cache 一致性。

</details>

## 延伸

- [01-DMA原理](01-DMA原理.md)｜[02-TC377-DMA](02-TC377-DMA.md)：概念底座与另一平台实现；
- [NVIC与中断](../../../02-芯片与体系结构/1-L1基础/ARM-Cortex-M/02-NVIC与中断.md)：eDMA 完成中断进入 Cortex-M 的机制背景；
- [SDK与RTD生态对比](../../../02-芯片与体系结构/1-L1基础/S32K平台/S32K1与S32K3对比/02-SDK与RTD生态对比.md)：S32K1 SDK（`EDMA_DRV_*`）与 S32K3 RTD（`Dma_Ip_*`）两代生态对比；
- [CDD定位与边界](../../2-L2进阶/CDD设计方法论/01-CDD定位与边界.md)：DMA 这类非标模块接入 AUTOSAR 的边界划分；
- [环形缓冲区](../../../01-编程语言/2-L2进阶/数据结构与算法-C实现/01-环形缓冲区.md)：DMA 双缓冲交接背后的缓冲区设计。
- 工程深入场景：多路 LPUART + LPSPI 全 DMA 化时的全工程通道分配表与 Cache 一致性预算。