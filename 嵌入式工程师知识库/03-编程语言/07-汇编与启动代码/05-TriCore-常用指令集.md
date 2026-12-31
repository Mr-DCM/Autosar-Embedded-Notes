# TriCore 常用指令集：按类认脸

> 一句话定位：把 startup/trap/OS 调度里高频出现的 TriCore（TC377 为 TC1.6.2P，TC2xx 为 TC1.6P）指令按九类认一遍——每类记住"长什么样、什么时候会遇到"，不确定的助记细节查 ISA 手册，不背参数表。
> 等级：L2 ｜ 前置：[01-寄存器与寻址](04-TriCore-寄存器与寻址.md)

> [!TIP]
> **30 秒认全 TriCore 指令三绝招**：① **看后缀译宽度与寄存器组**：`.b/.h/.w/.d` 对应 `1/2/4/8` 字节，`.a` 是地址寄存器操作；② **抓两类最坑认脸指令**：`jl` 是“跳转并链接（不是小于！）”，`jlt` 才是“有符号小于跳”，且移位 `sh/sha` **正数左移、负数右移**；③ **同步原语只有 `dsync`/`isync`**，不存在 PowerPC 的 `msync`。

## 原理

TriCore 指令集先记三条"世界观"：

1. **加载/存储（Load/Store）架构**：只有 `ld/st` 碰内存，算术逻辑全在寄存器之间做——所以读到"运算指令"时不用怀疑，操作数必然已经在寄存器里。
2. **助记符带后缀，后缀先翻译**：`.b/.h/.w/.d` = 操作 1/2/4/8 字节（`.d` 用寄存器对，如 `d1:d0`）；`.a` = 目的为地址寄存器（如 `ld.a`）；`.da` = 地址寄存器对（如 `ld.da`）。先读后缀再读助记符，语义就清楚一半。
3. **比较与条件跳转合一（无 ARM 式 CC 条件码）**：TriCore **没有 `cmp` 指令，PSW 中也不存在 `CC` 条件码域**；条件跳转指令直接带两个操作数完成比较并跳转（如 `jeq d0, d1, label`、`jge.u d0, d1, label`、`jeq.a a0, a1, label`），另有 `jz/jnz` 直接测寄存器是否为 0；若需把比较结果作为布尔值 `0/1` 存入数据寄存器，则使用 `eq`/`lt`/`lt.u` 指令。

![TriCore 常用指令分类地图](../_assets/svg/汇编基础-TriCore汇编-02-常用指令集-01.svg)

### TriCore 九类常用指令速查表

| 类别 | 高频代表指令 | 一句话工程语义与最常现身位置 |
| :--- | :--- | :--- |
| **1. 数据传送与取址** | `movh.a` + `lea`、`ld.w`/`st.w`、`[a4+]` | 构造 32 位全局地址固定先 `movh.a` 再 `lea`；循环靠后增量 `[a4+]` |
| **2. 算术运算** | `add`/`sub`、`addx`/`addc`、`lea [a4]8` | `add` 不置进位；64 位多字加减靠低字 `addx` + 高字 `addc` |
| **3. 逻辑与单 bit** | `and`/`or`/`nand`、`st.t`、`insert`/`extr.u` | `st.t` 绝对位寻址操作外设单 bit，`insert`/`extr.u` 拆装位段 |
| **4. 移位** | `sh`/`sha`、`dextr` | **正数左移、负数右移**（如 `#-28` 右移 28 位）；`sha` 补符号位 |
| **5. 比较跳转** | `jeq`/`jlt`/`jlt.u`/`jz`/`jnz.a` | 两操作数直比带跳转（无 `cmp`/`CC`）；**`jlt` 才是小于** |
| **6. 调用返回** | `call`/`calli`/`jl`/`ret` | `call` 自动存 CSA；`calli a4` 是 C 函数指针调用；`jl` 只存 `A11` |
| **7. 系统调用** | `syscall #const9` | 触发 **Trap Class 6**，硬件将 `const9` 写进 `D15` 作 `TIN` 进 OS |
| **8. 多核原子读改写** | `swap.w`、`swapmsk.w`、`ldmst`、`cmpswap.w` | 地址 `[a4]` 在前，偶奇对 `e0=d1:d0` 传掩码与新值 |
| **9. 同步与开关中断** | `dsync`、`isync`、`enable`/`disable` | `dsync` 等数据完成；`isync` 改 CSFR 后冲刷流水线（无 `msync`） |

> [!CAUTION]
> **TriCore 汇编高频三大认错重灾区**：① 把 `jl func` 当成“小于跳”（真实是 jump-and-link）；② `sh d0, d0, #-4` 忘了负号代表右移；③ 把多核 `swap.w`/`ldmst` 当成无视缓存配置的万能跨核锁（跨核必须遵守 UM 共享段非缓存与原子约束条款）。

## 代码示例/解读

### 1. 数据传送：mov / movh / lea / ld / st

```asm
; ---- 常数与地址的构造 ----
mov    d0, #0x1234        ; d0 = 0x1234：16 位立即数直接装（32 位常数装不进一条指令）
movh   d1, #0x8000        ; d1 高 16 位 ← 立即数，低 16 位清零 → d1 = 0x8000_0000
movh.a a4, #0x7000        ; 地址寄存器版：a4 = 0x7000_0000（构造 32 位地址第一步）
lea    a4, [a4]@los(TAB)  ; 补低 16 位 → a4 = &TAB（"movh.a + lea"两步取地址法）
mov.a  a5, d0             ; 数据寄存器 → 地址寄存器（要当指针用先转 A）
mov.d  d0, a5             ; 地址寄存器 → 数据寄存器（要比较/运算时转回来）

; ---- 访存全家桶：宽度后缀决定步长，.a/.da 决定目的类型 ----
ld.b   d0, [a4]           ; 读 1 字节（寻址模式细节见 01 篇）
ld.h   d0, [a4]           ; 读半字（2 字节）
ld.w   d0, [a4]           ; 读字（4 字节）——最常见
ld.d   d0, [a4]           ; 读双字到寄存器对 d1:d0（64 位数据/long long）
ld.a   a5, [a4]           ; 读 32 位进地址寄存器——取指针、链表遍历的标配
ld.da  a4, [a5]           ; 读双字进地址寄存器对 a5:a4
st.b   [a4], d0           ; 写 1 字节（只动 d0 最低字节）
st.w   [a4], d0           ; 写字
st.d   [a4], d0           ; 写寄存器对 d1:d0
st.a   [a4], a5           ; 把地址寄存器的值存进内存
```

什么时候会遇到：**任何汇编的头两行都是地址构造（movh.a + lea），任何循环里都有 `ld/st` + 后增量 `[a4+]`**。读 startup 的 .data 拷贝循环、读 OS 的队列操作，全是这一类。

### 2. 算术：add / sub / addx / addc / subx / subc

```asm
add    d0, d1, d2         ; d0 = d1 + d2（不更新 PSW.C）
addi   d0, d1, #16        ; 加立即数有专门编码，别看到 addi 愣住
lea    a4, [a4]8          ; 地址寄存器加立即数偏移：指针前进 8 字节（结构体数组遍历；寄存器相加用 add.a a4, a4, a5）
sub    d0, d1, d2         ; d0 = d1 - d2（不更新 PSW.C）
addx   d0, d2, d4         ; 带进位输出的低字加法：更新 PSW.C
addc   d1, d3, d5         ; 带进位输入的高字加法（读 PSW.C）：64 位加法的高 32 位靠它
subx   d0, d2, d4         ; 带借位输出的低字减法：更新 PSW.C
subc   d1, d3, d5         ; 带借位输入的高字减法：多字长减法的配套
; 64 位加减 = 低字 addx/subx（置 PSW.C） + 高字 addc/subc（普通 add/sub 不更新进位标志）
```

什么时候会遇到：指针步进（`lea` / `add.a`）、数组下标计算；`addc/subc` 只在 64 位定点运算、CRC/哈希的手写优化里出现，日常 C 代码编译出来很少见。

### 3. 逻辑与位操作：and / or / xor / nand / 位指令

```asm
and    d0, d0, #0x0F      ; 掩码取低 4 位
or     d0, d0, #0x80      ; 置位某位
xor    d0, d0, d0         ; 清零寄存器的写法之一（不更新任何条件标志）
nand   d0, d1, d2         ; 与非——别的架构少见，TriCore 原生支持
and.t  d0, d1, #3, d2, #5 ; 单比特布尔运算：d0[0] = d1[3] & d2[5]（另有 or.t / xor.t）
st.t   0xF0000010:4, #1   ; 绝对可位寻址区单比特写操作（abs18 窗口：段号+14 位偏移，要求 bits[27:14]==0）
insert d0, d0, d1, #8, #4 ; 把 d1 低 4 位插入 d0[11:8]（另有 extr / extr.u 提取位域）
```

什么时候会遇到：外设寄存器置位/清位（`ldmst` / `st.t`）、位域打包/解包（`insert`/`extr.u`）；`nand` 多出自编译器生成的位运算化简，看到别懵——就是 `~(d1 & d2)`。

### 4. 移位：sh / sha

```asm
sh     d0, d0, #4         ; 逻辑左移 4 位（正数=左移，负数=右移，空位补 0）
sh     d0, d0, #-4        ; 逻辑右移 4 位（负数表示右移）
sha    d0, d0, #-28       ; 算术右移 28 位：补符号位——signed 除 2^n 的标配
sha    d0, d0, d1         ; 移位计数放 d1（正左负右，取低 6 位有符号数 [-32..31]）
dextr  d0, d2, d1, #8     ; 双字跨寄存器拼接提取：从 d2:d1 拼接值中提取 32 位（64 位移位组合用）
; 记法：sh = shift logical（补 0），sha = shift arithmetic（右移补符号）；
;       TriCore 移位方向由移位计数的正负号决定：正左移、负右移。
```

什么时候会遇到：定点数缩放（`* 2^-n` 编译成 sha）、位域拼包（CAN 报文/DLL 信号提取）、除法优化（除以常数被编译成一串移位加减）。

### 5. 比较与跳转：两操作数直接比较跳转（无 cmp/CC）

```asm
; ---- 两操作数直接比较并跳转（TriCore 无 cmp 指令，PSW 也无 CC 条件码） ----
jeq    d0, d1, label      ; d0 == d1 跳转
jne    d0, d1, label      ; d0 != d1 跳转
jge    d0, d1, label      ; 有符号 >=（与 jlt 成对）
jlt    d0, d1, label      ; 有符号 <
jge.u  d0, d1, label      ; 无符号 >=（与 jlt.u 成对）
jlt.u  d0, d1, label      ; 无符号 <
jeq.a  a0, a1, label      ; 地址寄存器比较（另有 jne.a / jz.a / jnz.a）

; ---- 比较结果落寄存器（0 或 1），或直接测零 ----
eq     d2, d0, d1         ; d2 = (d0 == d1) ? 1 : 0（另有 lt / lt.u）
jz     d0, label          ; 直接测 d0 == 0 跳转（循环哨兵、判空）
jnz    d0, label          ; d0 != 0 跳转
j      label              ; 无条件跳转

; ⚠ 注意：jl 不是"小于跳"！jl disp24 是 jump-and-link（见下一节），
;    "有符号小于"的助记符是 jlt。这两个是 TriCore 阅读中最经典的认脸坑。
```

什么时候会遇到：所有循环边界（`jlt`/`jge`/`jlt.u`）、拷贝完成判断（`jz 计数器`）、指针判空（`jz.a`）。读循环先找"谁在改计数器、谁在参与比较跳转"。

### 6. 调用与返回：call 家族与 CSA 的关系

```asm
call   sub_func           ; 返回地址 → A11，Upper Context 自动存入空闲 CSA
                          ; （所以函数开头没有一串压栈指令——硬件干了，见 01 篇）
calla  far_func           ; 32 位绝对地址调用：目标很远（跨段）时用
calli  a4                 ; 间接调用：目标地址在 a4——C 函数指针就编译成它
jl     func               ; 跳转并链接：不带寄存器参数，固定把返回地址存进 A11，不切 CSA
                          ; （跳转表/尾调用/RTOS 切换会见，别当成"小于"）
ret                       ; 从 A11 取返回地址，同时从 CSA 恢复 Upper Context
```

什么时候会遇到：读反汇编时函数边界就靠 `call/ret` 对认；回调注册表初始化一排 `calli`；OS 底层代码里手写 `jl` 挪 PC。**call/ret 与 CSA 的联动**是 TriCore 面试最爱：call 保存 Upper Context（PCXI/PSW/A10～A15、D8～D15）到 CSA（其中返回地址存 A11），ret 反向恢复，A10 栈主要留给局部变量。

### 7. 系统调用与 trap 触发：syscall

```asm
syscall #4                ; 触发 Trap Class 6 (SYS)，硬件将 const9 立即数 #4 写入 D15 作为 TIN，
                          ; 随后经 BTV 向量表跳转到 Class 6 的 OS 系统调用分发入口
debug                     ; 附加一条：主动进入调试模式（断点/调试器插的就是它）
```

什么时候会遇到：AUTOSAR OS 的很多 API（任务激活、关中断进入核互斥区等）在 TriCore 上就编译成 `syscall #const9` 序列（Trap Class 6，而 Class 4 是系统总线与外设错误 `BUS`）；调试时下的软件断点对应 `debug`。trap 分类与处理骨架见 [04-trap入口代码](07-TriCore-trap入口代码.md)。

### 8. 多核原子操作：swap.w / swapmsk.w / ldmst / cmpswap.w

TC377 三个核共享内存，跨核标志位、信号量必须用"读改写不可插队"的原子指令（**地址操作数 `[a4]` 在前**，除 `swap.w` 外其余均使用 64 位偶奇寄存器对 **`E[a]`**，如 `e0 = d1:d0`）：

```asm
swap.w     [a4], d0       ; 原子交换：*a4 ↔ d0 一步完成（单数据寄存器）
                          ; 经典用途：信号量获取——把"占用"值换进去，旧值换出来判断
swapmsk.w  [a4], e0       ; 原子掩码交换（e0=d1:d0）：d1 为写掩码、d0 为新值；旧 *a4 返回进 d0
                          ; 经典用途：跨核事件标志位的 test-and-set / 清位
ldmst      [a4], e0       ; 原子读-改-写（无 .w 后缀，e0=d1:d0）：d1 为掩码、d0 为新值，无返回值
                          ; 经典用途：安全修改外设寄存器指定位域
cmpswap.w  [a4], e0       ; 比较并交换（CAS 原语，e0=d1:d0）：d1 为期望旧值、d0 为新值；
                          ; 若 *a4 == d1 则写入 d0，无论成功与否均将原 *a4 写回 d0
```

什么时候会遇到：OS 的资源锁/核间事件（`swapmsk.w` 最常见）、MCAL 改外设位域（`ldmst`）、无锁队列（`cmpswap.w`）。**单核内它们保证"不被中断/异常插队"；跨核的全局原子性保证条款以芯片 UM 的多核原子章节为准**——写跨核代码前必查。

### 9. 同步与流水线控制：dsync / isync / enable / disable

TriCore 指令集中**不存在 `msync` 指令**（`msync` 属 PowerPC 架构），同步原语仅有 `dsync` 与 `isync`：

```asm
enable                    ; 开全局中断（ICR.IE ← 1）
disable                   ; 关全局中断（ICR.IE ← 0）——临界区、掉电序列第一步
dsync                     ; 数据同步：等此前指令及发出的访存全部完成——上下文切换、关中断/改关键标志前后
isync                     ; 指令同步：冲刷流水线——改完 CSFR（如 BTV/SYSCON/MPU）、自修改代码后必加
nop                       ; 占位/对齐；真延时看指令周期表，别拿 nop 数数
```

什么时候会遇到：OS 调度器与临界区代码（`dsync; disable` 等组合）、内存保护/系统寄存器配置（`mtcr` 之后跟 `isync`）、Trap/上下文切换序列。两条 sync 的精确语义差别以 ISA 手册的 Synchronization 章节为准：简单记 **`dsync` 管指令与数据访存完成、`isync` 管流水线冲刷与重取指**。

## 易错点与陷阱

1. **jl ≠ jlt**：`jl` 是 jump-and-link（跳转并把返回地址存 A11），`jlt` 才是"有符号小于跳"。把 `jl` 当比较读，循环逻辑全反。
2. **用 ARM 思路找 `cmp` 和条件码**：TriCore PSW **没有 CC 条件码**，也无 `cmp` 指令；`jeq d0, d1, label` 与 `jz d0, label` 都直接显式指定源寄存器。只有多精度加减 `addc/subc` 依赖 `PSW.C`（由 `addx/subx` 产生，普通 `add/sub` 不置进位）。
3. **后增量步长跟宽度走**：`ld.b [a4+]` 只 +1，`ld.d [a4+]` +8；宽度后缀写错，指针错位，拷贝/遍历全乱。
4. **原子指令当万能跨核锁**：swap 家族对单核"不可打断"是确定的，跨核原子性另有架构条款；不看 UM 就上多核无锁结构是事故源。
5. **`disable` 关不掉 NMI**：不可屏蔽中断（时钟/电压/lockstep 报警类）不走 `ICR.IE` 位，指望关中断屏蔽 NMI 是方向性错误。
6. **移位正负号方向看反**：TriCore `sh/sha` **正数左移、负数右移**（如 `sha d0, d0, #-28`），与 ARM 习惯完全不同。

## 面试高频题

1. **TriCore 条件跳转与 ARM 有什么本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

TriCore 没有 ARM 式的 `cmp` 指令和 `PSW.CC` 条件码；条件跳转指令直接带两个操作数完成比较与跳转（`jeq/jne/jge/jlt/jge.u/jlt.u/jeq.a`），另有 `jz/jnz` 直接测零；若要把比较结果存成 `0/1`，则用 `eq/lt/lt.u` 写入数据寄存器。

</details>

2. **call/ret 与 CSA 什么关系？为什么 TriCore 函数序言没有压栈指令？**

<details>
<summary>点击展开参考答案与解析</summary>

`call` 硬件自动把 Upper Context（`PCXI`/`PSW`/`A10～A15`/`D8～D15`）存入 `FCX` 指向的空闲 CSA 并链入 `PCXI`，返回地址放 `A11`；`ret` 从 CSA 恢复现场并跳回 `A11`。栈（`A10`）只管局部变量，所以没有 ARM 式 `push/pop` 序言。

</details>

3. **syscall 是干什么的？触发哪类 Trap，参数怎么传？**

<details>
<summary>点击展开参考答案与解析</summary>

`syscall #const9` 触发 **Trap Class 6 (`SYS`)** 进入 OS 的系统调用分发；硬件把 9 位立即数 `const9` 写入 `D15` 作为 TIN（Trap Identification Number），其余业务参数按 ABI 用常规寄存器传递。AUTOSAR OS 的核互斥、任务激活等服务常以 `syscall` 实现。

</details>

4. **TC377 上两个核同时操作一个标志位，汇编层面怎么保证原子？**

<details>
<summary>点击展开参考答案与解析</summary>

用原子读改写指令族（地址在前、`E[a]` 在后）：`swap.w`（整体交换）、`swapmsk.w`（掩码位 test-and-set）、`ldmst`（无返回值的掩码读改写）、`cmpswap.w`（CAS）；单核不可打断由指令语义保证，跨核全局原子性条款以 UM 多核原子章节为准。

</details>

5. **dsync 和 isync 分别什么时候用？有没有 msync？**

<details>
<summary>点击展开参考答案与解析</summary>

TriCore **没有 `msync`**，仅两条同步指令：`dsync` 确保此前所有指令和数据访存完成（上下文切换、原子/共享标志同步前常用）；`isync` 冲刷并重建指令流水线（`mtcr` 改写关键 CSFR 如 BTV/MPU/SYSCON 或自修改代码后必加）。

</details>

6. **`xor d0, d0, d0` 和 `mov d0, #0` 什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

效果都是把 `d0` 清零；TriCore 没有 `CC` 条件码，因此 `xor` 不会更新任何条件标志，仅按需要选择指令（`mov d0, #0` 有 16 位短编码，常汇编为清零首选）。

</details>

## 延伸

- 上一篇：[01-寄存器与寻址](04-TriCore-寄存器与寻址.md)（寻址模式与后缀细节）
- 下一篇：[03-读startup汇编](06-TriCore-读startup汇编.md)（本篇指令的实战现场）
- [04-trap入口代码](07-TriCore-trap入口代码.md)（syscall 的去向）
- [TriCore 架构总览](../../02-芯片与体系结构/04-TriCore与多核架构/README.md)
- [TC377 平台](../../02-芯片与体系结构/05-TC377平台/README.md)
