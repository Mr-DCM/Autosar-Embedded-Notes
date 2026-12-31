# 21-调试与测试

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**验证与排障武器库**：TRACE32/JTAG/RTT 调试器、CANoe/CAPL/CANape/CANdela 总线工具、Unity/CppUTest/Tessy 单元测试体系、系统化排障方法论（复位/Trap/BusOff/假醒/NvM），以及一坑一档踩坑案例库。

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | 从一个坏掉的ECU说起-调试全景 |
| [01-调试器](01-调试器/README.md) | 3 | L1→L2 | TRACE32、DAP-JTAG-SWD、串口与RTT |
| [02-总线工具](02-总线工具/README.md) | 4 | L2 | CANoe、CAPL、CANape、CANdela与ODX |
| [03-单元测试与自动化](03-单元测试与自动化/README.md) | 3 | L2 | Unity、CppUTest、Tessy |
| [04-调试方法论](04-调试方法论/README.md) | 5 | L2→L3 | 复位溯源、Trap-HardFault定位、busoff排查、睡眠电流假醒 等 |
| [05-踩坑案例库](05-踩坑案例库/README.md) | 2 | L2 | 一坑一档模板、电机驱动代码审阅六类隐蔽缺陷 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-从一个坏掉的ECU说起-调试全景](00-入门导读/01-从一个坏掉的ECU说起-调试全景.md)
- **L1 基础（3 篇）**：[01-TRACE32](01-调试器/01-TRACE32.md) · [02-DAP-JTAG-SWD](01-调试器/02-DAP-JTAG-SWD.md) · [03-串口与RTT](01-调试器/03-串口与RTT.md)
- **L2 进阶（14 篇）**：[01-CANoe](02-总线工具/01-CANoe.md) · [02-CAPL](02-总线工具/02-CAPL.md) · [03-CANape](02-总线工具/03-CANape.md) · [04-CANdela与ODX](02-总线工具/04-CANdela与ODX.md) · [01-Unity](03-单元测试与自动化/01-Unity.md) · [02-CppUTest](03-单元测试与自动化/02-CppUTest.md) · [03-Tessy](03-单元测试与自动化/03-Tessy.md) · [01-复位溯源](04-调试方法论/01-复位溯源.md) · [02-Trap-HardFault定位](04-调试方法论/02-Trap-HardFault定位.md) · [03-busoff排查](04-调试方法论/03-busoff排查.md) · [04-睡眠电流假醒](04-调试方法论/04-睡眠电流假醒.md) · [05-NvM失效](04-调试方法论/05-NvM失效.md) · [00-一坑一档模板](05-踩坑案例库/00-一坑一档模板.md) · [01-电机驱动代码审阅六类隐蔽缺陷](05-踩坑案例库/01-电机驱动代码审阅六类隐蔽缺陷.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
