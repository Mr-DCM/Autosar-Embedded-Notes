# 02-S32K-LPSPI

> 一句话定位：站在 S32K 的 LPSPI 硬件上理解 FIFO、水线、完成标志与片选时序参数，看懂 EB tresos 里那堆 LPSPI 配置项到底在配什么。
> 等级：L2 ｜ 前置：[01-SPI时序](01-SPI时序.md)

## 原理

LPSPI（Low Power SPI）是 S32K 全系的 SPI 外设：一个**命令驱动**的控制器——你不是直接拍 SCK，而是往 TX FIFO 写"命令字 + 数据"，命令字里带 CS 选择、帧长、片选保持等属性，硬件按命令自动完成一次传输。

### FIFO 与水线（Watermark）

S32K1 的 LPSPI 有 **TX/RX 各 4 字（32bit）FIFO**。水线是一个可编程阈值：

- TX 水线：FIFO 里的字数 **≤ 水线**时触发 TDF 标志/中断，提醒"该续货了"；
- RX 水线：FIFO 里的字数 **> 水线**时触发 RDF 标志/中断，提醒"该取货了"。

![LPSPI 一次异步传输：水线中断搬运，TCF 判 Job 结束](../../_assets/svg/Spi-02-S32K-LPSPI-01.svg)

### 完成标志的层级直觉

| 标志 | 置位含义 | 用途 |
|---|---|---|
| TDF/RDF | FIFO 需要服务（水线触发） | 中断/DMA 搬数据 |
| FCF / TCF | 帧完成（PCS 释放）/ 传输整体完成（FIFO 空且末位已移出） | MCAL 判单帧/Job 完成 |
| 序列收尾 | Sequence 最后一条 Job 完成 | MCAL 判 Sequence 完成、触发回调 |

直觉：**TDF/RDF 管"搬"，TCF 管"完"**。只看 FIFO 空就宣布结束是新手常见错误——最后一个字可能还在移位器里飞。

> [!TIP]
> **切勿拿 `TX FIFO 空（TDF）` 当传输结束标志**：最后一个字刚进移位寄存器时 `TX FIFO` 已经空了，但 SCK 还在拍最后几位、CS 也还没拉高；此时若提前释放片选或复写缓冲，必然丢末字节。必须等待 **`TCF`（或 MCAL Sequence 完成回调）**。

### 片选时序参数与从器件匹配

LPSPI 的 CS 时序在时钟配置寄存器里由三个延迟控制（名字以 RTD/手册为准，直觉如下）：

| 参数 | 直觉 | 匹配的从机手册量 | 配错的典型后果 |
|---|---|---|---|
| CS 建立（`CCR.PCSSCK`） | CS 拉低 → 首个 SCK 沿的延迟 | t_CSS | 从机还没进入选通态就开拍，首字节错 |
| CS 保持（`CCR.SCKPCS`） | 末个 SCK 沿 → CS 释放的延迟 | t_CSH | 从机没存完最后一位，末字节错 |
| 帧间延迟（`CCR.DBT`） | 两条命令/帧间 SCK 停拍时间 | t_rec / 页写忙间隔 | 连续访问过快，从机内部没转换完 |

配置方法：查从机手册时序表 → 换算成 LPSPI 功能时钟的拍数 → 填进配置工具，让工具生成 CCR 寄存器值；**默认最小值常为 0 拍，高速器件一定要手动给足**。

> [!WARNING]
> **多帧命令防 CS 误释放**：向 NorFlash / SBC 发送"写使能 + 地址 + 数据"这类多字节连续命令时，Job 间的命令字（`TCR`）必须保持 **`CONT = 1`**（连续片选模式），直到最后一个字才清零释放 CS，否则中途 CS 上升沿会直接作废命令。

### MCAL Channel/Sequence 怎么落到 LPSPI

一句话映射：**Channel（一段缓冲+数据宽度）拼进 Job（一条 CS+一组时序参数，≈LPSPI 一条/一组命令字），多个 Job 编排成 Sequence（命令级联）**。EB tresos 里选择 `SpiHwUnit = LPSPI_0` 后，Sequence→Job→Channel 的树最终生成命令字模板与中断/DMA 搬运代码。三级结构的展开见 [04-MCAL配置要点](04-MCAL配置要点.md)。

## 双平台硬件单元对照

| 对照项 | S32K（LPSPI） | TC377（`QSPI0~4` 主力 / `ASCLIN-SPI` 补充） |
|---|---|---|
| FIFO 深度 | TX/RX 各 4×32bit | QSPI：4×32bit FIFO；ASCLIN：TX/RX 各 16B FIFO |
| 水线机制 | 有，寄存器编程阈值 | 有，支持水线中断与 DMA 搬运 |
| 完成判定 | `TCF`（命令完成）+ FIFO 标志 | QSPI：`PT`/`PHASE` 标志；ASCLIN：帧传输完成标志 |
| 片选时序 | `CCR` 寄存器给 CS 建立/保持/帧间延迟 | QSPI：`BACON` 控制字（LEAD/TRAIL/IDLE）；ASCLIN：`FRAMECON` |
| 时钟源 | K1xx 来自 `SCG`/`PCC`；K3xx 来自 `MC_CGM`/`MC_ME` | `fQSPI` / `fASCLIN` 经 CCU 分频（按位/整数分频） |
| 多 CS 支持 | 命令字 PCS 位选多路硬件 CS | QSPI 多路 SLSO 矩阵 / ASCLIN 硬件 SLSO 或 GPIO |

## MCAL 配置要点

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| SpiHwUnit | 绑定哪个 LPSPI 实例 | LpspiHwUnit_0 | 与 Port 引脚复用选的实例不一致，白配 |
| SpiBaudrate | SCK 频率 | ≤从机 f_SCK(max) | 实际频率=功能时钟/整数分频，回读验证 |
| TX/RX 水线 | FIFO 服务阈值 | S32K1 常配 1～2 | 全 0 时中断风暴，最大值反而失去流水线意义 |
| CS 建立/保持参数 | t_CSC/t_AST | 按从机手册拍数 | 默认 0，高速从机首末字节出错 |
| SpiDataWidth | 单字位宽（帧长） | 8/16/32bit | 非 8bit 时上层缓冲类型要匹配 |
| 中断/DMA 使能 | 搬运方式 | 中断为主 | DMA 与水线联合配置，漏一项就卡 FIFO |

## 代码示例

```c
/* MCAL 标准用法：IB 缓冲 + 异步发送（S32K LPSPI，内部按水线中断搬运） */
static uint8 au8TxBuf[4] = {0x9Fu, 0x00u, 0x00u, 0x00u}; /* NorFlash JEDEC-ID 命令 */
static uint8 au8RxBuf[4];

void Read_JedecId(void)
{
    (void)Spi_WriteIB(SpiConf_SpiChannel_Chan_FlashCmd, au8TxBuf); /* 填 TX 缓冲 */
    /* 异步启动：立即返回，数据由 TDF/RDF 水线中断逐字搬运 */
    (void)Spi_AsyncTransmit(SpiConf_SpiSequence_Seq_FlashRead);
}

/* 序列完成回调（对应配置中的 SpiSeqEndNotification，中断上下文执行） */
void Spi_EndFunctionalCall(void)
{
    /* 读回数据：此刻 TCF 已到，CS 已释放，数据可靠 */
    (void)Spi_ReadIB(SpiConf_SpiChannel_Chan_FlashRx, au8RxBuf);
    /* 正确姿势：置事件标志，把解析挪到任务里；别在这里做重活 */
    SetEvent(SpiDone);
}
```

## 易错点与陷阱

1. **FIFO 空就当传输完**：上层判断只看"我写完了"，但移位器还差最后一拍；现象是末字节偶发旧值；对策：等 TCF/完成回调，别自造轮询。
2. **水线配满（=FIFO 深度）**：TX 侧每写满才触发，吞吐骤降还可能下溢；对策：水线留 1～2 字余量，维持流水线。
3. **CS 时序全默认 0**：读 NorFlash 首字节 FF、末字节错；原因是 t_CSS/t_CSH 不满足从机；对策：按手册拍数配 CS 建立/保持。
4. **Job 间 CS 误释放**：命令字没设 CONT/保持，多字节命令被截断；对策：Job 配 CS 保持（软件片选形态），或合入同一 Sequence。
5. **数据宽度与缓冲不匹配**：SpiDataWidth=32 时上层却给 uint8 缓冲；现象是数据错位/截断；对策：宽度、缓冲长度、字节序三查。
6. **中断里做重活**：水线中断里等另一个 SPI、跑长循环，阻塞同优先级中断导致下溢；对策：中断只搬数据置标志，业务逻辑回任务层。

> [!CAUTION]
> **字宽对齐与异步缓冲生命周期红线**：当 `SpiDataWidth` 设为 16/32bit 时，必须使用匹配的 `Spi_DataBufferType` / 对齐缓冲并核对字节序；同时 `Spi_AsyncTransmit()` 使用的 EB（External Buffer）在 Sequence 完成回调到达前**绝对禁止被调用方栈回收或改写**。

## 面试高频题

1. **LPSPI 的水线是干什么的？配大配小各有什么影响？**

<details>
<summary>点击展开参考答案与解析</summary>

FIFO 服务阈值（S32K TX/RX 各 4×32bit FIFO）。配小触发频率高、CPU 开销大但响应延迟低；配大中断少，但若接近满深则留给 ISR 响应的余量小、容易在突发下溢出/下溢；工程上常按水线 1～2 折中。

</details>

2. **TCF 和 FIFO 空标志有什么区别？**

<details>
<summary>点击展开参考答案与解析</summary>

FIFO 空（`TDF`）只说明"待发队列空了"，此时最后一个字仍在移位寄存器中发送；`TCF`（Transfer Complete Flag）则确认"移位器最后一位也发完、CS 已按配置动作"，判断传输结束必须以后者为准。

</details>

3. **MCAL 的 Channel/Job/Sequence 分别对应 LPSPI 什么？**

<details>
<summary>点击展开参考答案与解析</summary>

`Channel` ≈ 一段数据缓冲与帧长/位宽属性；`Job` ≈ 一组共享同一 CS 与时序参数的通道集（对应 LPSPI 命令字 `TCR` + `CCR`）；`Sequence` ≈ 多个 `Job` 的有序级联编排，是 `Spi_AsyncTransmit` 的调度单元。

</details>

4. **为什么读 Flash 要跨多帧保持 CS？**

<details>
<summary>点击展开参考答案与解析</summary>

SPI 从机把 CS 上升沿当成一次命令事务的边界，如果在命令字节和读回数据之间释放 CS，从机状态机立刻复位作废当前指令；因此需要在 Job 中配连续片选保持（对应 LPSPI `TCR.CONT = 1`）。

</details>

## 延伸

- [01-SPI时序](01-SPI时序.md)：CPOL/CPHA 与全双工的地基；
- [04-MCAL配置要点](04-MCAL配置要点.md)：三级结构与同步/异步的完整展开；
- [01-SCG与PCC](../../../02-芯片与体系结构/1-L1基础/S32K平台/时钟系统/01-SCG与PCC.md)：LPSPI 功能时钟从哪分来；
- [01-内核与资源对比](../../../02-芯片与体系结构/1-L1基础/S32K平台/S32K1与S32K3对比/01-内核与资源对比.md)：S32K1 与 S32K3 的 LPSPI 资源差异。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
