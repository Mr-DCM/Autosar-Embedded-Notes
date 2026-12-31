# 05-Spi

> 上级目录：[05-MCAL与外设驱动](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-SPI时序](01-SPI时序.md) | L2 | 把 SPI 的四根线、四种时钟模式、全双工本质一次讲透，之后读 LPSPI/ASCLIN 手册、配 MCAL Spi 模块时不再靠猜。 |
| 02 | [02-S32K-LPSPI](02-S32K-LPSPI.md) | L2 | 站在 S32K 的 LPSPI 硬件上理解 FIFO、水线、完成标志与片选时序参数，看懂 EB tresos 里那堆 LPSPI 配置项到底在配什么。 |
| 03 | [03-TC377-ASCLIN-SPI](03-TC377-ASCLIN-SPI.md) | L2 | 理清 TC377 上专用 **QSPI（MCAL Spi 主力）** 与 **ASCLIN-SPI（仅 Master 的轻量补充）** 的分工边界，以及 ASCLIN "输入源选择"这个 S32K 上没有的配置坑。 |
| 04 | [04-MCAL配置要点](04-MCAL配置要点.md) | L2 | 拆开 MCAL Spi 最难懂的 Channel→Job→Sequence 三级结构，讲清同步/异步、IB/EB 缓冲与回调纪律，让 EB tresos 里那棵配置树有骨架可抓。 |
