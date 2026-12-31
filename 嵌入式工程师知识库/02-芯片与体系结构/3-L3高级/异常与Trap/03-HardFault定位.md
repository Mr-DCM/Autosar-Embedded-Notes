# Cortex-M HardFault 定位

> 一句话定位：HardFault 是 Cortex-M 的"总闸"异常——入栈帧给你出错 PC，CFSR 三组位域给你"哪种错"，BFAR/MMFAR 给你"错在哪"；三样凑齐，十分钟的定位流程胜过两小时瞎猜。
> 等级：L3 ｜ 前置：[02-NVIC与中断](../../1-L1基础/ARM-Cortex-M/02-NVIC与中断.md)

## 太长不看

- **人话直觉**：HardFault 是"总闸"——分错误没使能时异常升级到它（但 `CFSR` 仍会忠实记录具体细分标志！）；栈帧里的 PC 是案发现场地址，CFSR 三组位域回答"哪种错"，BFAR/MMFAR 回答"错在哪"。
- **本篇解决**：HardFault 之后十分钟内该看哪些寄存器？分错误未使能升级到 HardFault 时如何继续细分排查？
- **赶时间记住 3 条**：
  1. 依据 `EXC_RETURN[2]`（`TST LR, #4`）区分 MSP/PSP 后取栈帧 `SP+0x18` 的出错 PC，拿去 map/addr2line 反查源码行；
  2. 即使 `SHCSR` 未使能分错误导致升级到 HardFault（`HFSR.FORCED=1`），**硬件仍会置位 `CFSR` 并锁存 `MMFAR`/`BFAR`**；在 `SHCSR` 中使能分错误的作用是让其进入各自独立 Handler 而非升级；
  3. handler 只做"存五元组 + 停机等复位"——跑复杂 C 逻辑会二次异常直接 LOCKUP。

ARM 寄存器/模式背景见 [01 区 ARM 汇编](../../../01-编程语言/2-L2进阶/汇编基础/ARM汇编/README.md)；S32K 复位与 LOCKUP 的关系见 [../启动流程/02-S32K复位流程](../../2-L2进阶/启动流程/02-S32K复位流程.md)；TriCore 侧对照方法见 [02-Trap定位方法](02-Trap定位方法.md)。

## 原理

### 自动压栈：硬件替你保存的第一现场

进入 HardFault 时，若使用标准 MSP/PSP 栈，硬件自动压入 8 个字（异常栈帧）：

| 栈内位置 | 内容 |
|---|---|
| SP+0x00 | R0 |
| SP+0x04 | R1 |
| SP+0x08 | R2 |
| SP+0x0C | R3 |
| SP+0x10 | R12 |
| SP+0x14 | LR（返回地址） |
| SP+0x18 | **PC（出错指令地址）** |
| SP+0x1C | xPSR |

拿到 PC → map/addr2line 反查源码行；LR 常指向调用者，是"谁调进来的"线索。（只要 `CONTROL.FPCA == 1`，即使开启了 FPU 惰性压栈 `FPCCR.LSPEN == 1`，硬件在入栈时仍会分配完整的 FPU 扩展栈帧空间 `EXC_RETURN[4] == 0`，仅延迟对 `S0..S15`/`FPSCR` 的实际写入，细则查 ARMv7-M ARM。）

### CFSR：三组错误状态位域

SCB 的 CFSR（Configurable Fault Status Register）由三段组成（**位定义以 ARMv7-M ARM 与芯片 RM 为准**）：

| 分组 | 报告对象 | 典型触发 |
|---|---|---|
| MMFSR（低 8 位） | MemManage 错 | 访问 MPU 禁止区域、执行 XN 区域 |
| BFSR（中 8 位） | BusFault 错 | 总线错误：访问未挂外设/错误地址、非法取指 |
| UFSR（高 16 位） | UsageFault 错 | **未定义指令、除零（若使能）、非对齐（若使能）** |

配套两个错误地址寄存器（有效时配合 CFSR 中的 VALID 位判读）：

| 寄存器 | 内容 | 何时有效 |
|---|---|---|
| MMFAR | MemManage 出错的访问地址 | MMFSR 相应 VALID 位为 1 |
| BFAR | BusFault 出错的访问地址 | BFSR 相应 VALID 位为 1 |

### 升级机制：为什么"没开分错误"全是 HardFault

MemManage/BusFault/UsageFault 若**未使能**（`SHCSR` 相应 ENABLE 位为 0），触发时直接**升级（escalate）为 HardFault**，`HFSR.FORCED` 置 1 标记"这是升级来的"。**重要事实：即使未使能 `SHCSR` 导致升级到 HardFault，硬件依然会如实置位 `CFSR`（`MMFSR`/`BFSR`/`UFSR`）对应细分标志，并在有效时锁存 `MMFAR`/`BFAR`**；开启 `SHCSR` 的意义在于进入各自的独立 Handler（便于分层处置），而不是“不开就读不到 `CFSR`”。

![HardFault 定位决策](../../_assets/svg/异常与Trap-03-HardFault定位-01.svg)

> [!TIP]
> **排障必知硬件事实**：即使量产/开发工程未使能 `SHCSR` 里的分错误开关导致异常升级到 HardFault（`HFSR.FORCED=1`），**硬件仍会忠实置位 `CFSR`（`MMFSR`/`BFSR`/`UFSR`）并在 VALID 有效时锁存 `MMFAR`/`BFAR`**——无需重编固件就能直接查清精确错误子类型！

### 三个典型触发

- **除零**：UDIV/SDIV 除数为 0，DIV_0_TRP 使能时 UsageFault，否则结果填 0（静默）；
- **未对齐**：`LDR`/`STR` 等访问未对齐地址在 `UNALIGN_TRP` 使能时触发 UsageFault；而 `LDM`/`STM`/`LDRD`/`STRD`/`PUSH`/`POP` 等多字/双字指令的非对齐访问**无视 `UNALIGN_TRP` 恒触发 UsageFault**；
- **未定义指令**：跳进数据区/损坏代码执行——等价 TriCore 的野指针函数调用场景。

## 寄存器与位表

| 寄存器 | 位置（概念） | 作用 | 备注 |
|---|---|---|---|
| SCB->CFSR | SCB 固定偏移（查 ARMv7-M） | 三组错误状态位域 | 位定义以 ARM/RM 为准 |
| SCB->HFSR | SCB 固定偏移 | HardFault 状态（FORCED/VECTTBL） | FORCED=升级标记 |
| SCB->BFAR | SCB 固定偏移 | BusFault 错误地址 | 配合 VALID 位 |
| SCB->MMFAR | SCB 固定偏移 | MemManage 错误地址 | 配合 VALID 位 |
| SCB->SHCSR | SCB 固定偏移 | 使能分错误/系统异常 | 开发期建议使能三fault |

## 双平台对照（与 TriCore trap 排查）

| 排查要素 | Cortex-M（S32K） | TriCore（TC377） |
|---|---|---|
| 第一现场 | 自动压栈帧（R0-R3/R12/LR/PC/xPSR） | Upper Context 存入 CSA |
| 错误原因细分 | CFSR 位域（MM/BF/UF） | Class + TIN（D15） |
| 错误地址 | MMFAR/BFAR 直读 | 依触发类型从现场寄存器推断 |
| 出错 PC 反查 | 栈帧 SP+0x18 → addr2line | 上下文 PC → map/工具反查 |
| 调用栈重建 | 压栈帧 + FP/LR 链 | PCXI 遍历 CSA 链 |
| 升级机制 | 分错误未使能 → HardFault（FORCED） | 分级在 Class/TIN 内部，无"升级"概念 |
| 最后一道 | HardFault 内再错 → LOCKUP | 严重硬件错误走 NMI 链路 |

## 代码/实操

**HardFault handler 取证骨架**（示意，编译器相关细节以工具链文档为准）：

```c
typedef struct { uint32 r0, r1, r2, r3, r12, lr, pc, xpsr; } Frame_T;

/* 汇编入口先用 TST LR, #4 判 EXC_RETURN[2]：0=取 MSP，非0=取 PSP，再传入 C 处理函数 */
void HardFault_Handler_C(Frame_T *f)
{
    uint32 cfsr  = SCB->CFSR;
    uint32 hfsr  = SCB->HFSR;
    uint32 bfar  = ((cfsr & SCB_CFSR_BFARVALID_Msk) != 0u) ? SCB->BFAR  : 0u;
    uint32 mmfar = ((cfsr & SCB_CFSR_MMARVALID_Msk) != 0u) ? SCB->MMFAR : 0u;
    /* 五元组入 NoInit：f->pc + cfsr + hfsr + bfar + mmfar */
    for (;;) { /* 等看门狗/复位，复位后上报 DTC */ }
}
```

**Keil 实操步骤清单**：

1. Debug 会话挂 HardFault_Handler 断点（或直接在异常窗口 HardFault 处右键 halt）；
2. 停下后看 Call Stack + LR 定位被异常打断的上下文；
3. 打开 Peripherals → System Viewer → SCB，读 CFSR/HFSR/BFAR/MMFAR；
4. 若已飞走：用 handler 保存的 PC 值在 map/Disassembly 窗口跳转定位。

**TRACE32 实操步骤清单**：

1. 断点挂 HardFault 入口（`Break.Set <HardFault向量地址>`）；
2. 停下后先看 `LR`（`EXC_RETURN[2]`：0 为 `MSP`，1 为 `PSP`），再 `d.dump <msp() 或 psp()>++0x20` 解压栈帧，取 `+0x18` 的 PC；
3. `d.l <PC> -20 ++40` 反看出错指令及前后文；
4. `per.dump SCB` 或直接读 CFSR/BFAR 地址，对位域表归因；
5. 源码级：把 PC 抄回 ELF，用 addr2line（`arm-none-eabi-addr2line -e app.elf <pc>`）得到文件行号。

> [!CAUTION]
> **HardFault 取证四条现场红线**：
> 1. **Handler 禁跑复杂 C 逻辑**：异常里再触发异常会直接进 **LOCKUP**，彻底失去取证窗口；
> 2. **读 `BFAR`/`MMFAR` 前先查 `BFARVALID`/`MMARVALID`**：VALID 位为 0 时里面全是陈旧垃圾值；
> 3. **`CFSR` 属于写 1 清零（W1C）**：若未及时清除，下次排障会读到上次残留的混合状态位；
> 4. **连同 `xPSR` 一并留存**：函数指针跳转漏置最低位会导致 **`EPSR.T == 0`**（Thumb 状态丢失），单看 `PC` 极难发现！

## 易错点与陷阱

- **在 handler 里跑复杂 C 逻辑**：二次异常直接 LOCKUP，取证窗口消失——handler 只做"存五元组 + 停机等复位"。
- **误以为"不开 SHCSR 分错误就读不到 CFSR 细分标志"**：即使 `SHCSR` 未使能分错误而升级到 HardFault，**`CFSR` 依然会记录完整的 `MMFSR`/`BFSR`/`UFSR` 错误标志**（且有效时锁存 `MMFAR`/`BFAR`）；使能 `SHCSR` 只是为了进入独立 Handler 而非升级进 HardFault。
- **CFSR 读后不清**：CFSR 为写 1 清除（查 ARM），不清除会污染下一次判读。
- **BFAR/MMFAR 无脑信**：先看对应 VALID 位，无效时内容是旧值。
- **把 xPSR 里的 EPSR 丢了**：Thumb 状态位（EPSR.T）为 0 也是经典死法（BLX 跳转地址最低位错），xPSR 要一并留存。
- **开发期 HardFault 统计混入测试注入**：注入类测试要在日志里打标记，别污染量产复位原因统计（见 [../启动流程/02-S32K复位流程](../../2-L2进阶/启动流程/02-S32K复位流程.md)）。

## 面试高频题

**Q1：HardFault 入栈帧有哪些内容？PC 在哪？**

<details>
<summary>点击展开参考答案与解析</summary>

标准硬件自动压栈 8 个字：`R0`、`R1`、`R2`、`R3`、`R12`、`LR`、`PC`、`xPSR`；出错 **`PC` 位于 `SP + 0x18`**（具体用 `MSP` 还是 `PSP` 需先用 `TST LR, #4` 检查 `EXC_RETURN[2]`），拿到后即可直接反查出错指令。

</details>

**Q2：CFSR 的三段分别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

低 8 位为 **`MMFSR`**（MemManage 错误），中 8 位为 **`BFSR`**（BusFault 错误），高 16 位为 **`UFSR`**（UsageFault 错误），根据置位的 bit 即可对号入座判断具体故障类型。

</details>

**Q3：为什么很多 BusFault 最后显示成 HardFault？**

<details>
<summary>点击展开参考答案与解析</summary>

分错误（MemManage/BusFault/UsageFault）在 `SHCSR` 中默认未使能时，硬件自动将异常**升级（escalate）**到 HardFault 并置位 `HFSR.FORCED = 1`；不过硬件仍会如实记录 `CFSR` 位域。开发期使能 `SHCSR` 对应位的作用是让它们进入各自独立 Handler，便于分层拦截处置。

</details>

**Q4：BFAR 和 MMFAR 什么时候可信？**

<details>
<summary>点击展开参考答案与解析</summary>

只有当 `CFSR` 中对应的 `BFARVALID`（位 15）或 `MMARVALID`（位 7）为 1 时才可信；读完故障信息后按规范对状态寄存器写 1 清除（W1C），以免污染后续诊断。

</details>

**Q5：除零一定触发异常吗？**

<details>
<summary>点击展开参考答案与解析</summary>

不一定：默认情况下 `SCB->CCR.DIV_0_TRP` 为 0，除零后硬件静默返回结果 0 而不报错；只有显式置位 `DIV_0_TRP` 才会触发 `UsageFault`。“静默错误”危害极大，车规工程开发期建议打开 `DIV_0_TRP` 与 `UNALIGN_TRP`。

</details>

**Q6：Cortex-M 与 TriCore 排查异常的最大差异是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

Cortex-M 依赖**硬件压栈帧（`SP+0x18`）+ `CFSR` 位域 + 专用 `MMFAR`/`BFAR` 地址寄存器**取证；TriCore 依赖 **硬件 CSA 链表（`PCXI`）+ Class（0～7）+ `D15`（TIN）+ `A11` 故障 PC** 取证，错误地址需依故障类别从对应现场寄存器推断。

</details>

## 延伸

- ARM 模式与寄存器背景：[01 区 ARM 汇编](../../../01-编程语言/2-L2进阶/汇编基础/ARM汇编/README.md)
- S32K 复位原因与 LOCKUP：[../启动流程/02-S32K复位流程](../../2-L2进阶/启动流程/02-S32K复位流程.md)
- TriCore 侧对照：[01-TC377-Trap分类与TIN](01-TC377-Trap分类与TIN.md)、[02-Trap定位方法](02-Trap定位方法.md)
- 启动文件中向量表与栈初始化（压栈帧能用的前提）：[ARM汇编/03-启动文件startup解读](../../../01-编程语言/2-L2进阶/汇编基础/ARM汇编/03-启动文件startup解读.md)
- 工程深入场景：量产车偶发"跑着跑着复位"，返厂只捞到一段 CAN 报文——靠 CFSR/HFSR 解码+压栈帧栈回溯，从肇事地址反查到数组越界那一行；台架千次不复现，现场留痕机制才是救命稻草。