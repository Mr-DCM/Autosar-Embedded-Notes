# 07-汇编与启动代码

> 上级目录：[03-编程语言](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-ARM-寄存器与模式](01-ARM-寄存器与模式.md) | L2 | 读懂启动文件、RTOS 上下文切换与 HardFault 现场的第一步——认全 r0～r15、xPSR 三件套、PRIMASK 一族特殊寄存器，以及 Thread/Handler 双模式与 MSP/PSP 的分工（… |
| 02 | [02-ARM-Thumb指令](02-ARM-Thumb指令.md) | L2 | Cortex-M 只有 Thumb/Thumb-2 一种指令集——这篇把工程反汇编里最常撞见的指令一次认全，并给一段"C 代码 → 反汇编逐行注释"的实操，练出看懂 objdump 和调试器反汇编窗口的手感。 |
| 03 | [03-ARM-启动文件startup解读](03-ARM-启动文件startup解读.md) | L2 | 从上电到 `main` 之间那几百行汇编——向量表前两项、Reset_Handler 骨架、weak/alias 兜底机制，以及它们与链接脚本 `.isr_vector`、`LOADADDR` 的配合（以 S32 … |
| 04 | [04-TriCore-寄存器与寻址](04-TriCore-寄存器与寻址.md) | L2 | 读懂 startup 与 trap 代码的第一步——认全 TriCore（TC377 为 TC1.6.2P，TC2xx 为 TC1.6P）的 D/A/PC/PSW/PCXI 寄存器和常见寻址写法。 |
| 05 | [05-TriCore-常用指令集](05-TriCore-常用指令集.md) | L2 | 把 startup/trap/OS 调度里高频出现的 TriCore（TC377 为 TC1.6.2P，TC2xx 为 TC1.6P）指令按九类认一遍——每类记住"长什么样、什么时候会遇到"，不确定的助记细节查 I… |
| 06 | [06-TriCore-读startup汇编](06-TriCore-读startup汇编.md) | L2 | 以"C 环境建立"为主线拆 startup .s——设 SP（A10）→ 全局指针 → CSA 池 → 搬 .data → 清 .bss → 调 main，每一行都知道它在为 C 的哪个前提条件铺路。 |
| 07 | [07-TriCore-trap入口代码](07-TriCore-trap入口代码.md) | L2→L3 | trap 机制全景——BTV 向量基址、Class 0～7 典型分类、每类里的 TIN，trap 处理骨架怎么写，以及崩溃后怎么顺着 CSA 挖出"死时 PC"完成定位。 |
| 08 | [08-启动-TC377启动代码分析](08-启动-TC377启动代码分析.md) | L2 | TC377 上电后程序怎么"活"过来——片上 SSW → 启动模式判定 → BMHD 引导头校验 → 跳用户 Flash startup（cstart）→ main，一条链读完，配"C 环境建立检查清单"收尾。 |
| 09 | [09-启动-S32K启动代码分析](09-启动-S32K启动代码分析.md) | L2 | Cortex-M 复位时硬件自动取向量表装 MSP 与 PC，软件只负责剩下半个 C 环境——Reset_Handler 流程逐段拆解，结尾给 TC377 vs S32K 启动对比表。 |
