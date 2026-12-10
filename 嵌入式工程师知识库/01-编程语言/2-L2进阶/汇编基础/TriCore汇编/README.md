# TriCore汇编

> 上级目录：[01-编程语言](../../../README.md)

## 定位

TC1.6P 寄存器、寻址、常用指令、startup/trap 入口阅读。

## 篇目

| 篇目 | 标签 | 一句话 |
|---|---|---|
| [01-寄存器与寻址.md](01-寄存器与寻址.md) | 【L2】 | 认全 D/A/PC/PSW/PCXI 寄存器和 6 种寻址写法。 |
| [02-常用指令集.md](02-常用指令集.md) | 【L2】 | startup/trap/调度高频指令按九类认：长什么样、何时遇到。 |
| [03-读startup汇编.md](03-读startup汇编.md) | 【L2】 | 以"C 环境建立"为主线拆 startup：SP→CSA→.data→.bss→main。 |
| [04-trap入口代码.md](04-trap入口代码.md) | 【L2→L3】 | BTV 向量、Class 0～7/TIN 分类、崩溃后顺 CSA 挖"死时 PC"。 |

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../../00-总览/图表规范与模板.md)。
