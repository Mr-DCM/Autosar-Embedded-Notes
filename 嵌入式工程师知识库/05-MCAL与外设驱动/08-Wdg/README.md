# 08-Wdg

> 上级目录：[05-MCAL与外设驱动](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-看门狗原理](01-看门狗原理.md) | L1→L2 | 建立普通看门狗与窗口看门狗的两种直觉，搞懂喂狗序列、独立时钟为什么是功能安全的刚需，为双平台 WDT 和 WdgM 联动打底。 |
| 02 | [02-TC377-WDT](02-TC377-WDT.md) | L2 | 摸清 TC377 的 **4 条看门狗**（`WDTCPU0..2` + `WDTS`）在 `MODULE_SCU` 中的真实寄存器结构（`CON0`/`CON1`/`SR`），吃透 **Password + Mo… |
| 03 | [03-S32K-WDOG](03-S32K-WDOG.md) | L2 | 以 S32K1xx 的 `WDOG_CS`/`TOVAL`/`WIN` 寄存器吃透 **128 kHz LPO_CLK**、128 总线时钟解锁窗口及 `CMD32EN`/`CLK` 坑点，同时厘清 **S32K3… |
| 04 | [04-WdgM联动](04-WdgM联动.md) | L2 | 画清"BSW WdgM 管决策、MCAL Wdg 管喂狗"的两层分工，吃透 Alive/Deadline/Logical 三种监督与 EcuM 启动关闭时的模式切换，从此不再把两个模块混为一谈。 |
