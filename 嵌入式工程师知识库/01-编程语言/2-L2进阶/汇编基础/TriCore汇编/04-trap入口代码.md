# TriCore trap 入口代码与崩溃定位

> 一句话定位：trap 机制全景——BTV 向量基址、Class 0～7 典型分类、每类里的 TIN，trap 处理骨架怎么写，以及崩溃后怎么顺着 CSA 挖出"死时 PC"完成定位。
> 等级：L2→L3 ｜ 前置：[03-读startup汇编](03-读startup汇编.md)

> [!TIP]
> **30 秒记牢 Trap 急救三要素**：**Class（哪个向量槽进来）+ TIN（进门先从 `D15` 抢救存下来！）+ 故障 `PC`（在 Trap 入口硬件放进实时 `A11`，若调用过 `svlcx` 则在 Lower CSA `+0x04`）**；向量槽里必须写 **`j`**（别写 `jl` 破坏 `A11`），可恢复异常返回必须写 **`rslcx; rfe`**（别写 `ret`！）。

## 太长不看

> - 人话直觉：trap 是"某条具体指令出了错"（越权访问、非法指令、syscall……），硬件按 BTV 向量表按 Class（0～7）跳进对应入口，细分号 TIN 放在 D15 里；中断则是"外面来了事件"，异步、走 BIV、带优先级——一句话：trap 错在哪条指令，中断什么时候来事件。
> - 本篇解决：看懂 trap 向量表与 handler 骨架（存 D15 → svlcx 凑齐现场 → 沿 PCXI/CSA 链挖出错时 PC → 存证上报 → rslcx 恢复低上下文 → rfe 返回），以及崩溃后拿 Class/TIN/PC 三个数对照 UM 与 map 文件完成定位的排查清单。
> - 赶时间记住：① handler 第一件事把 D15（TIN）挪走保存，任何指令都可能覆盖它；② trap 返回必须用 rfe 而不是 ret，写反直接二次异常；③ 崩溃定位 = 读 PCXI 找 CSA → 取被中断 PC → 对照 map 文件，CSA 第 0 字的 PCXI 链还能逐层回溯出完整调用链。

## 原理

### trap 与中断的区别（先分家）

| 维度 | trap（同步异常） | 中断（异步事件） |
|---|---|---|
| 触发 | 某条**具体指令**执行出错/主动触发 | 外设/定时事件，与当前指令无关 |
| 向量基址 | **BTV**（Trap Vector Base） | BIV（Interrupt Vector Base） |
| 编号来源 | Class（类别）+ **TIN**（Trap Identification Number，进 D15） | 优先级（`ICR.PIPN`/`CCPN`；进入中断时旧优先级与中断使能存入 `PCXI.PCPN` / `PCXI.PIE`） |
| 典型来源 | 访存违例、非法指令、syscall、NMI | 外设中断、软件中断 |

### 向量机制：BTV + Class

- BTV 是核心特殊寄存器，指向 trap 向量表（工程里常见符号如 `__TRAP_TAB`），**由 startup 早期用 `mtcr` 指令装载并配 `isync`**。
- trap 发生时：硬件按 `BTV + Class × 槽距` 取表项跳转。向量表每个槽位放一条**无条件跳转（如 `j`，绝不能用 `jl`——`jl` 会覆盖硬件刚写入 `A11` 的故障/返回 PC）**，真正干活的 handler 在别处。
- 硬件同时做三件事：**将原上下文的 Upper Context 自动存入空闲 CSA**（`PCXI` 指向它，其中保存的 `A11` 是被中断函数的上一层返回地址）、**将本次 Trap 的故障/返回 PC 写入实时寄存器 `A11`**、**将 TIN 写入 `D15`**。所以 handler 一进门就能从 `D15` 拿到细分号、从实时 `A11`（或 `svlcx` 存入的 Lower Context CSA）拿到出错 PC，再沿 `PCXI` 链逐层回溯。

### Class 0～7 典型分类（TC1.6.2P 官方 8 类分工，精确 TIN 查 UM）

下表对应 TriCore TC1.6.2P 架构定义的 **Trap Class 0～7** 完整分工（各 TIN 细节以所用芯片 UM 的 Trap 章节为准）：

| Class | 架构名称 | 高频场景与典型 TIN（举例） |
|---|---|---|
| 0 | MMU（Memory Management Unit） | 虚拟地址转换/保护（`VAF`/`VAP`；TC377 无 MMU，通常不使用） |
| 1 | 内部保护（Internal Protection） | MPU 越权读/写/取指（`MPR`/`MPW`/`MPX`）、特权级违例（`PRIV`） |
| 2 | 指令错误（Instruction Errors） | 非法/未定义操作码（`IOPC`/`UOPC`）、非法操作数（`OPD`）、未对齐访存（`ALN`）、非法局部地址（`MEM`） |
| 3 | 上下文管理（Context Management） | **CSA 空闲链耗尽（`FCD`）**、调用深度溢出/下溢（`CDO`/`CDU`）、空闲链空（`FCU`）、嵌套错误（`NEST`） |
| 4 | 系统总线与外设错误（System Bus & Peripheral） | 取指/数据总线错误（`PSE`/`DSE`）、异步数据/代码/外设访问错误（`DAE`/`CAE`/`PIE`/`DIE`） |
| 5 | 断言陷阱（Assertion Traps） | 算术溢出断言（`OVF`）、饱和溢出断言（`SOVF`） |
| 6 | 系统调用（System Call） | `syscall #const9` 指令（`SYS`），硬件将 `const9` 写入 D15 作为 TIN（见 02 篇） |
| 7 | 不可屏蔽中断（NMI） | SMU 报警（时钟/电压/ECC/lockstep 失配）或外部 NMI 引脚 |

![TriCore trap 从发生到返回的全流程](../../../_assets/svg/汇编基础-TriCore汇编-04-trap入口代码-01.svg)

> [!CAUTION]
> **Trap Handler 中断层两大直接翻车命令**：
> 1. **在向量表里误写 `jl trap_c4` 或在 Handler 开头不立即备份 `D15`**：`jl` 会当场把硬件刚写入实时 `A11` 的故障指令地址覆写成向量表地址，而任何后继函数调用或指令都可能破坏 `D15` 中的 `TIN` 细分号；
> 2. **把 `rfe` 写错成 `ret`，或在 `Class 7 NMI` 发生后指望靠 `disable` 关掉**：`ret` 直接触发二次 Trap，而 NMI 只能从 SMU 报警源/硬件上找原因！

## 代码示例/解读

### 1. 向量表与 handler 骨架（通用，符号名随工具链）

```asm
; =====================================================================
; trap 向量表：BTV 指向这里；每类一个固定槽位，槽内是一条跳转
; =====================================================================
    .section .traptab, "a"         ; 段名随工具链，链接脚本把它放好并算出 __TRAP_TAB
__TRAP_TAB:
    j   trap_c0                    ; Class 0：MMU（必须用 j 而非 jl，避免破坏实时 A11 中的故障/返回 PC）
    .align 5                       ; （每槽位 32 字节对齐：BTV + Class × 32）
    j   trap_c1                    ; Class 1：内部保护（MPU 越权 / 特权违例）
    .align 5
    j   trap_c2                    ; Class 2：指令错误（非法操作码 / ALN 未对齐）
    .align 5
    j   trap_c3                    ; Class 3：上下文管理（CSA 耗尽 FCD / CDO）
    .align 5
    j   trap_c4                    ; Class 4：系统总线与外设错误（PSE / DSE / PIE）
    .align 5
    j   trap_c5                    ; Class 5：断言陷阱（OVF / SOVF）
    .align 5
    j   trap_c6                    ; Class 6：系统调用（syscall #const9）
    .align 5
    j   trap_c7                    ; Class 7：NMI

; =====================================================================
; handler 骨架（以总线错误 Class 4 为例）：保存 → 取证 → 处置 → 返回
; =====================================================================
trap_c4:
    ; 进门时硬件已做：
    ;   1) 原 Upper Context 存入 CSA（PCXI 指向它，该 CSA 内 A11 为上一层调用者返回地址）
    ;   2) 本次 Trap 的故障/返回 PC 装入实时寄存器 A11
    ;   3) TIN 写入 D15
    mov    d14, d15                ; ① 第一件事：TIN 挪到 d14——后面任何指令都可能覆盖 D15
    svlcx                          ; ② 将 Lower Context（含此时承载故障/返回 PC 的实时 A11）存入 CSA
                                   ;    （可恢复 Trap 返回前，必须成对执行 rslcx 再 rfe！）
    ; ---- ③ 取证：实时 A11（已由 svlcx 保存在新 Lower Context CSA 偏移 +0x04）即故障/返回 PC；
    ;      再沿 PCXI 链回溯 Upper Context CSA 可还原上层调用链（PSW / 调用者 A11）。
    ;      工程里通常封装成 C 内联，配合读 DSTR/DEADD/PIEAR 等故障地址寄存器一并上报。

    ; ---- ④ 处置：这里只做最小工作 ----
    ; 典型策略：写崩溃日志（no-init RAM / DFlash）→ 通知 Os/EcuM →
    ; 看门狗复位或受控下电；绝不在 handler 里 printf/malloc
    ...

    rslcx                          ; ⑤ 成对恢复 Lower Context（恢复实时 A11 返回 PC 及 A2~A7/D0~D7）
    rfe                            ; ⑥ 返回：从 Upper Context CSA 恢复现场，并跳回 A11
                                   ;    （致命错误则不返回，直接走复位路径）
```

### 2. 用 CSA 链还原崩溃调用链（C 概念代码）

```c
/* 崩溃转储：沿 PCXI 链回溯（概念骨架）
 * 注意 PCXI.UL 位区分 CSA 类型：
 * - Lower Context CSA（UL=0，由 svlcx 保存）：偏移 +0x04 为实时 A11（即 Trap 入口时的故障/返回 PC）；
 * - Upper Context CSA（UL=1，由硬件/call 保存）：偏移 +0x04 为 PSW，偏移 +0x0C 为上层调用者返回地址 A11。 */
void crash_dump(void)
{
    uint32_t pcxi = read_pcxi();              /* 读 PCXI 核心特殊寄存器（封装 mfcr） */
    for (int depth = 0; depth < MAX_DEPTH; depth++) {
        const uint32_t *csa = pcxi_to_csa(pcxi); /* PCXS/PCXO 字段 → CSA 地址（位段查 UM） */
        if (is_upper_context(pcxi)) {
            log_write("depth=%d [Upper] PSW=%08x CallerA11=%08x\n",
                      depth, csa[1], csa[3]); /* +0x04=PSW, +0x0C=A11（调用者返回地址） */
        } else {
            log_write("depth=%d [Lower] FaultPC(A11)=%08x\n",
                      depth, csa[1]);         /* +0x04=A11（Trap 入口实时 A11，即故障/返回 PC） */
        }
        pcxi = csa[0];                        /* CSA 第 0 字（+0x00）= 上一层 PCXI，继续回溯 */
        if (is_chain_end(pcxi)) { break; }    /* PCXO/PCXS 全 0 表示链尾 */
    }
    /* 拿着一串 PC 查 map 文件 → 崩溃调用链。等价于 ARM 上的栈回溯。 */
}
```

### 3. 排查清单（现场按序过一遍）

1. **先拿三个数**：Class（哪个向量槽进来的）、TIN（D15 里的细分号）、故障/返回 PC（Trap 入口时硬件装入**实时 `A11`**，执行 `svlcx` 后保存在 Lower Context CSA `+0x04`；而硬件自动保存的 Upper Context CSA 里的 `A11` 是再上一层调用者的返回地址）——Class/TIN 对照 UM 的 trap 表定性质，故障 PC 对 map 文件定位置。
2. **Class 3（上下文管理）**：查 CSA 池大小（map 文件）与深调用/递归；`FCD`（CSA 耗尽）和 `CDO`（调用深度计数 PSW.CDC 超限）都落在此类。
3. **Class 1 / Class 4（内部保护 / 总线外设错误）**：Class 1 核对 MPU 配置表与特权级；Class 4 读 `DSTR`/`DEADD`（数据总线错误地址）查未映射外设/地址或总线访问错误。
4. **Class 2（指令错误）**：怀疑代码区被踩（`IOPC`/`UOPC`）、函数指针野值、跳转表越界；若为 `ALN` 则查未对齐访问（packed 结构体、强转指针）。
5. **Class 6（syscall）**：核对 D15 调用号（`const9`）是否合法——正常 OS 服务还是程序跑飞恰好撞进 `syscall` 编码。
6. **Class 7（NMI）**：查 SMU 报警状态——哪个 alarm 置位（时钟/电压/ECC/lockstep），顺藤摸瓜。
7. **复现性**：偶发往多核竞争、时序、ECC 上想；必现直接从 PC 反查 map，一击命中。
8. **上报通道**：崩溃日志写 no-init RAM / EE，复位前别依赖已损坏的栈；复位策略（立即复位 vs 记录后复位）与功能安全目标对齐。

## 易错点与陷阱

1. **D15 双重身份**：它既是 syscall 调用号寄存器又是 TIN 传递寄存器——handler 不先保存 D15，细分号直接丢。
2. **rfe 与 ret 混用**：`ret` 用于普通函数返回（call 配对）；trap 返回必须 `rfe`（恢复完整异常现场、回到被中断指令流）。写反了直接二次异常。
3. **handler 里干重活**：printf/malloc/大数组操作可能自己再触发 trap（栈已伤、内存已坏），handler 只做"存证 + 上报 + 复位"三件事。
4. **BTV 初始化前的窗口期**：startup 里 BTV 装好之前发生 trap，会跳到未初始化向量 → 二次异常死循环。所以 cstart 尽早设 BTV（与设 SP 同一优先级看待）。
5. **想用 disable 屏蔽 NMI**：Class 7 不可屏蔽，`disable`（清零 `ICR.IE`）对它无效；NMI 的"开关"在 SMU/报警配置层，不在 CPU 中断使能位。
6. **lockstep 视角**：lockstep 核对同时 trap，读现场时按主核（主视角）寄存器取证，别把冗余核的状态当独立信息源。

## 面试高频题

1. **trap 和中断的区别？**

<details>
<summary>点击展开参考答案与解析</summary>

trap 同步、由具体指令触发、经 `BTV` 向量、TIN 进 `D15`；中断异步、由外设事件触发、经 `BIV` 向量、带优先级仲裁。一句话：trap "错在哪条指令"，中断"什么时候来事件"。

</details>

2. **trap 发生时硬件自动做了什么？**

<details>
<summary>点击展开参考答案与解析</summary>

先将被中断前的 Upper Context（`PCXI`/`PSW`/`A10～A15`/`D8～D15`，其中保存的 `A11` 为原函数的调用者返回地址）存入空闲 CSA 并链入 `PCXI`；再将**本次 Trap 的故障/返回 PC 装入实时 `A11`**、将 TIN 写入 `D15`，并将 `PC` 装载为 `BTV + Class × 32`。软件 handler 若执行 `svlcx` 保存 Lower Context（含实时 `A11`），可恢复返回前必须成对执行 `rslcx` 再 `rfe`。

</details>

3. **崩溃后怎么找到出错的那条指令？**

<details>
<summary>点击展开参考答案与解析</summary>

Trap 入口的**实时 `A11`**（执行 `svlcx` 后落入 Lower Context CSA 偏移 `+0x04`）即为故障/返回 PC；再沿 `PCXI` 链向下读 Upper Context CSA（`+0x04` 为 `PSW`、`+0x0C` 为调用者 `A11`），结合总线错误地址寄存器（如 `DEADD`）对照 map 文件即可定位故障指令并还原完整调用链。

</details>

4. **Class 3 里最常见的两种现场崩溃是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

CSA 空闲链耗尽（`FCD`，深调用/递归/CSA 池太小）与调用深度计数超限（`CDO`，`PSW.CDC` 超限抓失控递归）。症状都是"看似栈溢出，其实是上下文耗尽"，扩 CSA 池或减深调用解决。

</details>

5. **syscall 走哪条向量？OS 怎么区分服务？**

<details>
<summary>点击展开参考答案与解析</summary>

**Class 6 (`SYS`)**，经 `BTV` 向量进 OS 的系统调用分发入口；`syscall #const9` 由硬件把 9 位立即数写入 `D15` 作为 TIN（进入 handler 后第一时间保存），其余业务参数按常规 ABI 寄存器传。

</details>

6. **为什么 trap 返回用 rfe 而不是 ret？**

<details>
<summary>点击展开参考答案与解析</summary>

`rfe` 从 CSA 恢复被中断的完整上下文（含 PC/PSW）并返回被中断处；`ret` 只做普通函数级的上下文恢复。trap 是异常流，语义上必须整场还原。

</details>

## 延伸

- 上一篇：[03-读startup汇编](03-读startup汇编.md)（BTV 就在那儿初始化）
- [02-常用指令集](02-常用指令集.md)（syscall/原子/同步指令）
- [TC377 启动代码全链路](../启动代码阅读/01-TC377启动代码分析.md)
- [异常与 Trap](../../../../02-芯片与体系结构/3-L3高级/异常与Trap/README.md)
- [TC377 平台](../../../../02-芯片与体系结构/2-L2进阶/TC377平台/README.md)
- 工程深入场景：产线偶发复位分析、ECC/SMU 报警排查、功能安全崩溃取证——拿到一串崩溃 PC 需要沿 CSA 链回溯完整调用链、并对着 UM 的 Trap 章节核对 TIN 时，才需要真正啃透。
