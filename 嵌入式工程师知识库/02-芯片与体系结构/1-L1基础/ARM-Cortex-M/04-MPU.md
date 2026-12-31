# 04-MPU

> 一句话定位：Cortex-M 的 MPU（Memory Protection Unit）是 PMSA 保护模型——不用 MMU 做虚实地址翻译，只按"编号区域（region）+ 基址 + 2 的幂大小 + 特权/非特权权限"做访问检查；掌握背景区域 PRIVDEFENA、子区域禁用 SRD 与栈溢出守卫用法，是任务隔离的第一步。
> 等级：L1→L2 ｜ 前置：[01-编程模型与寄存器](01-编程模型与寄存器.md)

> [!TIP]
> **30 秒建立核心直觉**：
> Cortex-M 没有 Linux 处理器上那种会“翻译虚拟地址”的 MMU——**地址永远是赤裸裸的物理地址**，但 MPU 在 CPU 与总线之间站了一排“电子安检门（最多 16 个 Region）”。
> 每次 CPU 伸手去取指或读写内存，硬件就在**单周期内**核对三件事：“落进哪个安检门？当前特权级/读写属性允不允许？是不是禁止执行区（XN）？”一旦违规，**不等把数据写坏就当场拦截抛 `MemManage Fault`**。把这扇门放在任务栈底，就是芯片级“秒抓栈溢出”的终极守卫。

---

## 一、先建硬件直觉：为什么 MCU 选择 PMSA（保护）而不是 MMU（翻译）？

应用处理器（Cortex-A）跑 Linux 时需要给每个进程幻化出互不干涉的虚拟地址空间，因此配备了 **MMU（VMSA 模型）**——每次访存都要查多级页表、可能遭遇 TLB Miss 耗时几十甚至上百周期，这在汽车硬实时 MCU 上是完全不可接受的延迟抖动。

因此 Cortex-M 选择了 **PMSA（Protected Memory System Architecture，保护内存系统架构）**：

1. **零地址翻译、零 TLB 抖动**：所有地址自始至终就是真实物理地址。MPU 内部其实就是一组高速并行的范围比较器，访存信号一出门就同步做权限判定，不命中违规则零额外延迟放行。
2. **快失败（Fail-Fast）隔离故障扩散**：没有 MPU 时，任务 A 的野指针或栈溢出会静默踩坏任务 B 的全局变量或 CAN 发送队列，往往几分钟后才在毫不相干的函数里死机（极难复现）；有了 MPU，越权写出的**第一个字节**就会被当场定格在 `MemManage_Handler`，并由 `SCB->MMFAR` 直接指认犯罪现场地址。
3. **只管“CPU 这条腿”，不管外设 DMA**：核内 MPU 紧紧嵌在 CPU 取指与数据端口出口上。**DMA、以太网控制器等其他总线主设备绕过了 CPU 核，因此完全不受核内 MPU 约束**——要管住 DMA 越权，必须上芯片级总线防线（如 S32K1 的 `SYSMPU`、S32K3 的 `XRDC` 或 TC377 的 `ACCEN`）。

下面这张图完整描绘了 CPU 访存从“命中区域判断 → AP 权限检查 → XN 防执行检查 → 背景区域兜底”的全硬件仲裁链路：

![MPU 访问检查流程（特权/非特权 × 区域命中）](../../_assets/svg/ARM-Cortex-M-04-MPU-01.svg)

---

## 二、拆解 ARMv7-M MPU 核心规则：区域约束、权限编码与背景区域

### 1. 区域的四大硬件硬约束

ARMv7-M MPU 通常提供 8 或 16 个编号区域（Region `0～15`，实际数量读取只读寄存器 `MPU_TYPE.DREGION`；注意 **S32K1xx 的 ARM 核内未实现 MPU，即 `DREGION = 0`**，改由总线交叉开关上的 **System MPU (`SYSMPU`)** 承担统一保护）：

1. **大小必须是 2 的幂（`32B～4GB`）**：由 `MPU_RASR.SIZE`（5 bit）编码，计算公式为 **`Size = 2^(SIZE + 1)` 字节**（`SIZE = 4` 对应最小 `32 B`，`SIZE = 15` 对应 `64 KB`，`SIZE < 4` 属架构保留/不可预测）。
2. **基址必须严格对齐到区域大小**：要配一个 `64 KB`（`N = 16`）的区域，其基址 `RBAR.ADDR` 低 16 位必须全为 `0`。因为硬件比较器只对比 `[31:N]` 位，**如果你把一个未按 `64 KB` 对齐的地址塞进去，硬件会静默丢弃低 `N` 位，导致整个保护窗向低地址偏移并吞掉前方的无辜内存！**
3. **子区域禁用 `SRD[15:8]`（抠出非 2 的幂形状）**：当区域大小 **`>= 256 B`（`SIZE >= 7`）** 时，硬件把整个区域均分为 8 个等份子区域；`SRD` 的 `bit0` 对应**最低地址**的那 1/8，`bit7` 对应最高地址的 1/8，某位写 `1` 即表示把该子区域从当前 Region 中“挖空禁用”。例如一个 `64 KB` 区域把 `SRD = 0x80`（禁掉顶部 8 KB），就精确拼出了 **`56 KB`** 的保护区间。
4. **重叠区域按“最高编号优先”仲裁**：若一个地址同时落入 `Region 2` 和 `Region 11`，硬件**只认 `Region 11` 的规则**。工程上正是利用这一规则，先用 `Region 0～3` 铺设大块背景规则，再用高编号 `Region` 给特定任务或栈护栏打补丁/开例外！

### 2. 权限模型（`AP[2:0]`）与禁执行位（`XN`）

| `AP[2:0]` | 特权态（Handler / Thread `nPRIV=0`） | 非特权态（Thread `nPRIV=1`） | 典型工程用途 |
| :---: | :---: | :---: | --- |
| **`000`** | 无访问 | 无访问 | **栈溢出守卫红线区（Guard Region）** / 空指针页拦截 |
| **`001`** | 读写（RW） | 无访问 | OS 内核控制块、DMA 描述符表（防应用任务误改） |
| **`010`** | 读写（RW） | 只读（RO） | 系统配置表、标定参数镜像（任务只能读不能改） |
| **`011`** | 读写（RW） | 读写（RW） | 任务私有 RAM、授权共享 IPC 缓冲区 |
| **`100`** | 保留 | 保留 | 架构保留，严禁使用 |
| **`101`** | 只读（RO） | 无访问 | 内核态只读关键常量 / 固件签名段 |
| **`110`** | 只读（RO） | 只读（RO） | 全局代码区、`.rodata` 常量区 |
| **`111`** | 只读（RO） | 只读（RO） | 已废弃（Deprecated），新工程统一改用 `110` |

- **`XN`（eXecute Never，`RASR[28]`）**：设为 `1` 时，任何模式（即使特权态允许读写的区域）只要尝试从该区取指执行，立即触发 `MemManage Fault (IACCVIOL)`。**把所有 RAM 数据区、任务栈区、外设寄存器区一律设为 `XN = 1`**，能从硬件根部阻断缓冲区溢出注入代码执行。

### 3. 背景区域开关 `PRIVDEFENA`：放行兜底 vs 严格白名单

当 CPU 访问一个**未命中任何已启用 Region** 的地址时，去向完全由 `MPU_CTRL.PRIVDEFENA` 决定：

- **`PRIVDEFENA = 1`（常见 RTOS / 实用模式）**：对**特权态**开放默认的系统地址映射作为兜底（内核/驱动能自由访问外设和全部内存），但**非特权态任务一旦碰触未授权区域照样当场 Fault**。
- **`PRIVDEFENA = 0`（严格白名单模式）**：连特权态也没有兜底——只要没写进 Region 表里的地址（哪怕是系统外设 SFR 或异常栈），一碰就 Fault。只推荐在完全可控的高安全等级微内核上使用。

---

## 三、寄存器全表与双平台对照（Cortex-M vs TriCore）

### 1. ARMv7-M MPU 核心寄存器与关键位域

| 寄存器 | 关键位域 | 工程含义与注意事项 |
| --- | --- | --- |
| **`MPU_TYPE`** | `DREGION[15:8]` | 只读；返回芯片实现的区域数（`0` = 无核内 MPU，例如 S32K1xx） |
| **`MPU_CTRL`** | `ENABLE[0]` | MPU 总使能开关（使能前后须加 `__DSB(); __ISB();`） |
| | `HFNMIENA[1]` | 控制 `HardFault` / `NMI` 期间 MPU 是否继续生效（**复位默认 `0` = 失效**，防止 Fault 处理死循环） |
| | `PRIVDEFENA[2]` | 默认背景区域使能（`1` = 仅特权态可访问未映射默认地址空间） |
| **`MPU_RNR`** | `REGION[7:0]` | 手动选择接下来要读写的 Region 编号（`0～15`） |
| **`MPU_RBAR`** | `ADDR[31:5]`, `VALID[4]`, `REGION[3:0]` | 区域基址（低位按大小对齐）；置 `VALID=1` 可直接携带 `REGION` 号一步定位，免写 `RNR` |
| **`MPU_RASR`** | `XN[28]`, `AP[26:24]`, `TEX[21:19]`, `S[18]`, `C[17]`, `B[16]`, `SRD[15:8]`, `SIZE[5:1]`, `ENABLE[0]` | `SIZE` 编码：`2^(SIZE+1)` 字节；`TEX/S/C/B` 在 Cortex-M7 上直接决定 I/D-Cache 与 Write-Buffer 属性（如 DMA 非缓存区设置） |

> [!NOTE]
> **关于 ARMv8-M（如 Cortex-M33）的演进补充**：ARMv8-M 彻底放弃了 ARMv7-M 让人头疼的“2 的幂大小 + 对齐 + `SRD`”约束，改为类似范围比较的 **`RBAR`（32B 对齐基址）+ `RLAR`（32B 对齐上限）+ `MAIR0/1` 属性表**。如果你目前开发 S32K1/S32K3（M4/M7），依然遵循本文的 ARMv7-M `RBAR/RASR` 规则。

### 2. 同系与跨架构平台对照

| 对比维度 | Cortex-M4（如 S32K1xx） | Cortex-M7（如 S32K3xx） | TriCore TC1.6.2P（如 TC377） |
| --- | --- | --- | --- |
| **核内 MPU 实现** | 可选实现；**S32K1xx 为 `DREGION = 0`**，改用总线交叉开关上的 **`SYSMPU`** | 实现 **16 区 ARMv7-M MPU**（并配合总线端 **`XRDC`** 做主控域隔离） | 核内原生范围式 MPU（`SYSCON.PROTEN` 使能，多达 18 对数据范围 `DPR` + 10 对代码范围 `CPR`） |
| **区域形状约束** | ARM MPU 为 2 的幂；`SYSMPU` 支持任意起止地址描述符 | 2 的幂（`32B～4GB`）+ 对齐 + `SRD` | **上下界地址对**（无需 2 的幂对齐，粒度灵活得多） |
| **RTOS 切换机制** | 软件逐条重写 `RBAR/RASR`（`SYSMPU` 全局生效一般配好即少改） | 上下文切换钩子重写任务专属 Region 组 + `__DSB(); __ISB();` | 支持 **6 套保护寄存器集（`PRS0～5`）**，随任务切换 `PSW.PRS` 硬件秒切 |
| **DMA 约束能力** | 核内 MPU 不管 DMA；S32K1 **`SYSMPU` 可直接约束 DMA** | 核内 MPU 不管 DMA；S32K3 靠 **`XRDC`** 管 DMA/多主控 | 核内 MPU 不管 DMA；TC377 靠总线 **`ACCEN`** 寄存器管主控访问 |
| **违规异常出口** | `MemManage Fault`（或 `SYSMPU` 引发 `BusFault`） | `MemManage Fault`（`SCB->CFSR` + `MMFAR`） | `Memory Protection Trap`（`Trap Class 1`，`TIN` 细分读写/取指越权） |

---

## 四、四步渐进式实战代码（从经典误用到 RTOS/AUTOSAR 实战）

按“**① 反面教材踩坑 → ② CMSIS 栈守卫 + 任务区初始化 → ③ RTOS 上下文切换重配与屏障 → ④ `MemManage_Handler` 现场取证**”四步演进：

```c
#include "Std_Types.h"

extern uint32 __STACK_LIMIT;   /* 链接脚本导出的主/任务栈低地址末端（必须 32B 对齐） */
#define TASK_CODE_BASE         (0x00020000u)
#define SHARED_DMA_BUF_BASE    (0x20400000u)

/* ============================================================================
 * 第 1 步（反面教材）：三个新手必中的 MPU 致命配置错误
 * ============================================================================ */
void Bad_MpuConfig(void)
{
    /* 坑 A：未开启 SCB->SHCSR.MEMFAULTENA！违规后不会进 MemManage_Handler，而是直接升级为 HardFault */
    /* 坑 B：64KB 区域给了非 64KB 对齐的基址 0x20001000，硬件静默截断为 0x20000000，错伤前面 4KB 内存！ */
    /* 坑 C：数据区忘了设 XN=1，且修改 MPU 后未执行 __DSB() / __ISB() 清空预取流水线 */
    ARM_MPU_SetRegion(ARM_MPU_RBAR(0u, 0x20001000u),
                      ARM_MPU_RASR(0u, 0x3u, 0u, 0u, 0u, 0u, 0u, 15u));
    ARM_MPU_Enable(MPU_CTRL_PRIVDEFENA_Msk);
}

/* ============================================================================
 * 第 2 步（规范初始化）：开 MEMFAULTENA + 栈底 32B 禁区守卫 + DMA 非缓存区
 * ============================================================================ */
void Safe_MpuSystemInit(void)
{
    /* 0. 先禁用 MPU（CMSIS 内部自带 __DSB()；重配全表前必先关，避免半生效状态） */
    ARM_MPU_Disable();

    /* 1. 先使能 MemManage 异常入口！否则所有 MPU 违规都只会变身 HardFault 增大排障难度 */
    SCB->SHCSR |= SCB_SHCSR_MEMFAULTENA_Msk;

    /* 2. Region 0：底层兜底或外设/Flash 只读共享代码区（64KB，特权RW/非特权RO，允许执行 XN=0） */
    ARM_MPU_SetRegion(
        ARM_MPU_RBAR(0u, TASK_CODE_BASE),
        ARM_MPU_RASR(0u,                 /* XN=0：允许取指执行 */
                     0x2u,               /* AP=010：特权 RW，非特权 RO */
                     0u, 0u, 1u, 0u,     /* TEX=0,S=0,C=1,B=0：Normal Write-Through */
                     0u,                 /* SRD=0：子区域全使能 */
                     15u));              /* SIZE=15 → 2^16 = 64KB */

    /* 3. Region 1：DMA 共享缓冲区（32KB，Non-Cacheable 且禁止代码执行 XN=1） */
    ARM_MPU_SetRegion(
        ARM_MPU_RBAR(1u, SHARED_DMA_BUF_BASE),
        ARM_MPU_RASR(1u,                 /* XN=1：数据区绝不允许执行指令！ */
                     0x3u,               /* AP=011：特权/非特权均可读写 */
                     1u, 1u, 0u, 0u,     /* TEX=1,S=1,C=0,B=0：Normal Non-Cacheable（M7 DMA 黄金属性） */
                     0u,
                     14u));              /* SIZE=14 → 2^15 = 32KB */

    /* 4. Region 15（最高优先级编号）：任务/主栈底 32B 全禁红线守卫（假设满递减栈向下压） */
    ARM_MPU_SetRegion(
        ARM_MPU_RBAR(15u, (uint32)&__STACK_LIMIT),
        ARM_MPU_RASR(1u,                 /* XN=1 */
                     0x0u,               /* AP=000：特权与非特权全禁读写！第一笔溢出即踩雷 */
                     0u, 0u, 0u, 0u,
                     0u,
                     4u));               /* SIZE=4 → 2^5 = 32B（最小粒度） */

    /* 5. 使能 MPU：开启 PRIVDEFENA（特权内核可访问未映射区）；HFNMIENA 保持 0 防 Fault 内二次死锁 */
    ARM_MPU_Enable(MPU_CTRL_PRIVDEFENA_Msk);
}

/* ============================================================================
 * 第 3 步（RTOS 上下文切换重配）：动态切换非特权任务栈区时必须先关后开 + 屏障同步
 * ============================================================================ */
void Rtos_SwitchTaskMpuRegion(uint32 taskStackBaseAligned, uint32 sizeEncoding)
{
    /* Region 14 专用于当前运行任务的可读写栈区（覆盖在底层大背景之上，但低于 Region 15 守卫） */
    __DMB();
    ARM_MPU_ClrRegion(14u);              /* 先禁用旧区域，再写入新地址与属性 */
    ARM_MPU_SetRegion(
        ARM_MPU_RBAR(14u, taskStackBaseAligned),
        ARM_MPU_RASR(1u, 0x3u, 0u, 0u, 1u, 1u, 0u, (uint8)sizeEncoding));
    __DSB();                             /* 确保新区域规则写入完成 */
    __ISB();                             /* 冲刷流水线，保证切换后的下一条指令已受新权限保护 */
}

/* ============================================================================
 * 第 4 步（AUTOSAR / 工程级取证）：MemManage_Handler 精准区分数据违规与栈压栈异常
 * ============================================================================ */
void MemManage_Handler(void)
{
    uint32 cfsr = SCB->CFSR;

    /* 1. 数据访问违规（如指针写穿栈底 32B 守卫区、或非特权任务越界写内核变量） */
    if ((cfsr & SCB_CFSR_DACCVIOL_Msk) != 0u)
    {
        /* 硬件铁律：读取 MMFAR 前必须检查 MMARVALID == 1！ */
        if ((cfsr & SCB_CFSR_MMARVALID_Msk) != 0u)
        {
            uint32 faultAddr = SCB->MMFAR;
            /* 记录 faultAddr，若落在当前任务 &__STACK_LIMIT～+32B 即可秒定栈溢出 */
            (void)faultAddr;
        }
    }

    /* 2. 中断进栈时碰到了守卫区（MSTKERR）：此时硬件自动压 8 字栈帧失败，MMARVALID 常为 0！ */
    if ((cfsr & SCB_CFSR_MSTKERR_Msk) != 0u)
    {
        /* 直接读取当前 PSP（__get_PSP()）即可定位在哪个任务栈末端耗尽溢出 */
    }

    /* 3. 指令取指违规（IACCVIOL）：如函数指针跑飞跳进设了 XN=1 的 RAM 缓冲区 */
    if ((cfsr & SCB_CFSR_IACCVIOL_Msk) != 0u)
    {
        /* 结合栈上保存的 PC / LR 定位飞往 XN 区的调用链 */
    }

    /* 执行安全停车 / 记录 DEM 故障快照 / 复位，切勿直接 return 返回继续跑 */
    for (;;) { }
}
```

> [!CAUTION]
> **读取 `SCB->MMFAR` 前忘查 `MMARVALID` 是排障经典二次误判源！**
> 当发生 `MSTKERR`（异常进入压栈期间触发 MPU 保护）或与 BusFault 发生并发升级时，处理器硬件不会更新 `MMFAR`（`SCB->CFSR.MMARVALID == 0`），此时 `SCB->MMFAR` 里残留的是**上一次无关故障或复位随机留下的脏地址**！务必先判断 `MMARVALID == 1` 再信任 `MMFAR` 数值。

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. 误信核内 MPU 能管 DMA** | 仅配置了 ARM MPU 却放任 DMA 写错地址，结果照样踩穿系统内存 | 明确核内 MPU 只拦 CPU；DMA 越权靠 **S32K1 `SYSMPU` / S32K3 `XRDC` / TC377 `ACCEN`** |
| **2. 漏开 `MEMFAULTENA`** | 开完 MPU 遇到越权直接跳进 `HardFault_Handler`，排查半天看不出是权限问题 | 使能 MPU 前务必置位 `SCB->SHCSR |= SCB_SHCSR_MEMFAULTENA_Msk` |
| **3. 基址未按区域大小对齐** | 配 `64 KB` 区域填了 `0x20001000`，硬件截断低 16 位变成 `0x20000000` 起效，误伤前段内存 | 所有 Region 基址在链接脚本里强制 `ALIGN(region_size)`，或用高号小区域拼补 |
| **4. 对 `< 256B` 区域用 `SRD`** | 给 `32B`/`64B`/`128B` 区域设非零 `SRD`，违背 ARMv7-M 架构规范（行为未定义） | 仅对 **`>= 256 B`（`SIZE >= 7`）** 的区域使用 `SRD` 子区域屏蔽 |
| **5. `SRD` 比特序左右搞反** | 以为 `bit7` 对应低地址端，结果禁错了首尾 `1/8` 子区域 | 牢记 **`SRD bit0` 对应最低地址 1/8 子区**，`bit7` 对应最高地址 1/8 |
| **6. RAM 函数区错置 `XN=1`** | 把需要搬入 RAM 运行的 Flash 驱动/Bootloader 函数区连带设为 `XN=1`，一跳转即 `IACCVIOL` | 代码运行区（含 RAM 函数段 `.ramfunc`）必须显式配为 **`XN = 0`** |
| **7. 重叠区域误判胜者** | 把任务保护区放 `Region 0`、全局允许区放 `Region 5`，结果高号大区把任务限制全覆盖放行 | 牢记**最高编号优先**：大范围铺底放低号（`0～3`），精细例外/守卫放高号（`12～15`） |
| **8. `HFNMIENA=1` 导致双 Fault** | 开启 `HFNMIENA` 且异常栈或调试串口缓冲也在受限区，进 `HardFault` 时再次触发保护死锁 | 正常工程保持 `HFNMIENA = 0`，仅在经过严格栈区域验证的安全设计中开启 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：MPU 和 MMU 的核心差异是什么？为什么车规 MCU 选择 MPU 而不是 MMU？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **核心差异**：MMU（VMSA 模型）负责**虚拟地址到物理地址的动态翻译** + 页表权限隔离，依赖页表与 TLB 缓存；MPU（PMSA 模型）**不做任何地址翻译**（物理地址直通），仅对固定数量的区域做单周期读写执行权限与缓存属性检查。
2. **MCU 选型原因**：汽车实时控制不需要多进程虚拟空间或磁盘换页，而是要求**微秒级确定性延迟、极低硅片面积功耗、以及裸机/RTOS 下“野指针/栈溢出秒报错”的快失败机制**，MPU 恰好完美契合。

</details>

**Q2：ARMv7-M MPU 对区域大小、基址对齐有什么硬性要求？如何用它保护一个不是 2 的幂（例如 56KB）的内存区？**

<details>
<summary>点击展开参考答案与解析</summary>

- **硬性约束**：区域大小必须为 `2^(SIZE + 1)` 字节（`32B～4GB` 的 2 的幂），且基址 `RBAR.ADDR` 必须对齐到该区域大小自身。
- **拼出 `56 KB` 的做法**：先定义一个 **`64 KB`（`SIZE = 15`）** 并按 `64 KB` 对齐的区域，再配置 **`SRD`（子区域禁用位图，`bits[15:8]`）** 将顶部第 8 个 `8 KB` 子区域禁用（`SRD = 0x80`），即可精确得到 `56 KB` 有效区域；注意 `SRD` 仅在区域大小 `>= 256 B` 时才允许使用。

</details>

**Q3：为什么开启 MPU 后必须注意 `PRIVDEFENA` 与 `HFNMIENA` 两个开关？它们各自默认关闭还是开启？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`PRIVDEFENA`（`MPU_CTRL.bit2`，复位默认 `0`）**：开启（`1`）时，任何未命中已定义区域的访问若发生在**特权态**，可按系统默认内存映射放行（背景兜底）；若保持 `0`，则连特权态也按严格白名单处理，漏配外设地址会立刻触发 `MemManage Fault`。
- **`HFNMIENA`（`MPU_CTRL.bit1`，复位默认 `0`）**：控制 `HardFault` 与 `NMI` 处理期间 MPU 是否继续工作。默认 `0` 表示在这两个最高级紧急异常里自动旁路 MPU，避免异常 handler 自身访存又踩雷导致系统锁死；仅在确认 Fault 处理栈和诊断日志区已绝对放行时才谨慎置 `1`。

</details>

**Q4：如何利用 MPU 实现零 CPU 轮询开销的“栈溢出硬件秒级抓捕”？为什么比 OS 栈水印检查更可靠？**

<details>
<summary>点击展开参考答案与解析</summary>

- **实现方法**：在任务栈增长方向的最末端（Cortex-M 满递减栈的低地址边界 `__STACK_LIMIT` 处预留 32B 对齐区），用最高编号 Region 配置一块 **`32 B`（最小粒度）且 `AP = 000`（特权/非特权全禁读写）、`XN = 1`** 的守卫区（Guard Region）。
- **对比优势**：OS 水印检测只在上下文切换时抽查栈尾魔术字（如 `0xA5A5A5A5`），如果函数在两个调度点之间把栈溢出踩坏了相邻任务变量并悄悄退回，水印甚至抓不到或为时已晚；而 MPU 守卫在溢出触及红线的**第一条写指令当场触发 `MemManage Fault`**，立刻定格保留第一现场栈帧与 `MMFAR`。

</details>

**Q5：为什么说“核内 MPU 管不住 DMA”？在 S32K1、S32K3 和 TC377 上分别用什么硬件机制防止 DMA 越权写坏内存？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 ARM 核内 MPU 位于**CPU 内核的指令/数据接口出口**，而 DMA 控制器是直接挂在系统总线矩阵上的**独立总线主控（Bus Master）**，它的读写事务根本不经过 CPU 内核。
- **S32K1xx**：核内无 ARM MPU（`DREGION = 0`），直接用总线交叉开关上的 **`SYSMPU`** 按总线主控 ID 统一管控 CPU 与 DMA 权限；
- **S32K3xx**：核内 MPU 管 M7 CPU，总线侧靠 **`XRDC`（Extended Resource Domain Controller）** 管控 DMA 及外设主控；
- **TC377**：核内范围式 MPU（`DPR`/`CPR`）管 TriCore 核，总线侧靠各从设备外设/SRAM 上的 **`ACCEN`（Access Enable）** 寄存器按 Master Tag ID 约束 DMA。

</details>

**Q6：Cortex-M MPU 与 TriCore（TC377）的硬件内存保护机制在设计哲学上有何不同？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **区域形状**：Cortex-M（ARMv7-M）按 2 的幂大小 + 基址对齐 + `SRD` 划区；TriCore 采用**显式下界 + 上界地址对**（`DPRx`/`CPRx`），区域大小与起址几乎任意对齐，对车规零散段极友好。
2. **上下文切换效率**：Cortex-M 仅有一套全局区域寄存器，RTOS 切换任务时必须软件逐条重写 `RBAR`/`RASR` 并加屏障；TriCore 内置 **6 套保护寄存器集（`PRS0～5`）**，通过改写 `PSW.PRS` 即可随任务上下文实现**硬件级零重配切换**。

</details>

---

## 七、延伸

- [01-编程模型与寄存器](01-编程模型与寄存器.md)：非特权模式（`CONTROL.nPRIV`）是 MPU 权限模型生效的前提。
- [02-NVIC与中断](02-NVIC与中断.md)：MemManage 与中断异常的优先级关系。
- [异常与Trap](../../3-L3高级/异常与Trap/README.md)：MemManage/BusFault 的 CFSR 位段解读与定位决策树。
- [多核架构](../../3-L3高级/多核架构/README.md)：多主设备（CPU×n+DMA）下"MPU 管不到的总线"如何防。
- [TriCore架构](../../3-L3高级/TriCore架构/README.md)：保护寄存器集的 TriCore 侧展开。
- [S32K平台](../S32K平台/README.md)：S32K1xx（SYSMPU）/ S32K3xx（M7 MPU + XRDC）的具体实现差异。
