# 05-MCAL与外设驱动

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**P0 补短板区**：AUTOSAR MCAL 驱动分层架构、核心外设模块（Mcu/Port/Dio/Gpt/Icu/Pwm/Adc/Spi/Can/Lin/Fls/Fee/Wdg）、TC377 与 S32K 双平台实现对照、DMA 机制及复杂驱动（CDD）设计方法论。

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | MCAL第一课-从点灯到分层驱动 |
| [01-MCAL总览与分层](01-MCAL总览与分层/README.md) | 5 | L1～L2 | MCAL分层位置、MCAL-vs-iLLD-vs-RTD、配置与生成流程、寄存器到IoHwAb分层 等 |
| [02-Mcu与Port-Dio](02-Mcu与Port-Dio/README.md) | 5 | L1～L2 | Mcu-时钟初始化、Mcu-RAM初始化、Mcu-复位管理、Port配置 等 |
| [03-Gpt-Icu与Pwm](03-Gpt-Icu与Pwm/README.md) | 6 | L1～L3 | Gpt定时器、Icu输入捕获、PWM原理、S32K-eMIOS-FTM 等 |
| [04-Adc](04-Adc/README.md) | 4 | L2 | 原理与转换链路、TC377-EVADC、S32K-ADC-BCTU、MCAL配置要点 |
| [05-Spi](05-Spi/README.md) | 4 | L2 | SPI时序、S32K-LPSPI、TC377-ASCLIN-SPI、MCAL配置要点 |
| [06-CanDrv与LinDrv](06-CanDrv与LinDrv/README.md) | 4 | L2 | CanDrv接口契约、LinDrv接口契约、与CanIf-LinIf集成、中断与轮询模式 |
| [07-Fls与Fee](07-Fls与Fee/README.md) | 3 | L2 | Fls驱动、Fee模拟EEPROM、与NvM链路 |
| [08-Wdg](08-Wdg/README.md) | 4 | L1～L2 | 看门狗原理、TC377-WDT、S32K-WDOG、WdgM联动 |
| [09-DMA专题](09-DMA专题/README.md) | 3 | L2→L3 | DMA原理、TC377-DMA、S32K-eDMA-DMAMUX |
| [10-CDD设计方法论](10-CDD设计方法论/README.md) | 4 | L2 | CDD定位与边界、中断挂接规范、与BSW-OS集成、模板与评审清单 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-MCAL第一课-从点灯到分层驱动](00-入门导读/01-MCAL第一课-从点灯到分层驱动.md)
- **L1 基础（7 篇）**：[01-MCAL分层位置](01-MCAL总览与分层/01-MCAL分层位置.md) · [02-MCAL-vs-iLLD-vs-RTD](01-MCAL总览与分层/02-MCAL-vs-iLLD-vs-RTD.md) · [04-寄存器到IoHwAb分层](01-MCAL总览与分层/04-寄存器到IoHwAb分层.md) · [04-Port配置](02-Mcu与Port-Dio/04-Port配置.md) · [05-Dio接口](02-Mcu与Port-Dio/05-Dio接口.md) · [03-PWM原理](03-Gpt-Icu与Pwm/03-PWM原理.md) · [01-看门狗原理](08-Wdg/01-看门狗原理.md)
- **L2 进阶（35 篇）**：[03-配置与生成流程](01-MCAL总览与分层/03-配置与生成流程.md) · [05-抽象与移植性](01-MCAL总览与分层/05-抽象与移植性.md) · [01-Mcu-时钟初始化](02-Mcu与Port-Dio/01-Mcu-时钟初始化.md) · [02-Mcu-RAM初始化](02-Mcu与Port-Dio/02-Mcu-RAM初始化.md) · [03-Mcu-复位管理](02-Mcu与Port-Dio/03-Mcu-复位管理.md) · [01-Gpt定时器](03-Gpt-Icu与Pwm/01-Gpt定时器.md) · [02-Icu输入捕获](03-Gpt-Icu与Pwm/02-Icu输入捕获.md) · [04-S32K-eMIOS-FTM](03-Gpt-Icu与Pwm/04-S32K-eMIOS-FTM.md) · [05-TC377-GTM](03-Gpt-Icu与Pwm/05-TC377-GTM.md) · [06-PWM-MCAL配置要点](03-Gpt-Icu与Pwm/06-PWM-MCAL配置要点.md) · [01-原理与转换链路](04-Adc/01-原理与转换链路.md) · [02-TC377-EVADC](04-Adc/02-TC377-EVADC.md) · [03-S32K-ADC-BCTU](04-Adc/03-S32K-ADC-BCTU.md) · [04-MCAL配置要点](04-Adc/04-MCAL配置要点.md) · [01-SPI时序](05-Spi/01-SPI时序.md) · [02-S32K-LPSPI](05-Spi/02-S32K-LPSPI.md) · [03-TC377-ASCLIN-SPI](05-Spi/03-TC377-ASCLIN-SPI.md) · [04-MCAL配置要点](05-Spi/04-MCAL配置要点.md) · [01-CanDrv接口契约](06-CanDrv与LinDrv/01-CanDrv接口契约.md) · [02-LinDrv接口契约](06-CanDrv与LinDrv/02-LinDrv接口契约.md) · [03-与CanIf-LinIf集成](06-CanDrv与LinDrv/03-与CanIf-LinIf集成.md) · [04-中断与轮询模式](06-CanDrv与LinDrv/04-中断与轮询模式.md) · [01-Fls驱动](07-Fls与Fee/01-Fls驱动.md) · [02-Fee模拟EEPROM](07-Fls与Fee/02-Fee模拟EEPROM.md) · [03-与NvM链路](07-Fls与Fee/03-与NvM链路.md) · [02-TC377-WDT](08-Wdg/02-TC377-WDT.md) · [03-S32K-WDOG](08-Wdg/03-S32K-WDOG.md) · [04-WdgM联动](08-Wdg/04-WdgM联动.md) · [01-DMA原理](09-DMA专题/01-DMA原理.md) · [02-TC377-DMA](09-DMA专题/02-TC377-DMA.md) · [03-S32K-eDMA-DMAMUX](09-DMA专题/03-S32K-eDMA-DMAMUX.md) · [01-CDD定位与边界](10-CDD设计方法论/01-CDD定位与边界.md) · [02-中断挂接规范](10-CDD设计方法论/02-中断挂接规范.md) · [03-与BSW-OS集成](10-CDD设计方法论/03-与BSW-OS集成.md) · [04-模板与评审清单](10-CDD设计方法论/04-模板与评审清单.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
