# 01-ASIL分解与FFI免于干扰

> 等级：L2 ｜ 前置：[01-ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)、[03-开发流程V模型](../../1-L1基础/ISO-26262基础/03-开发流程V模型.md)
> 一句话定位：ASIL 分解是用"独立冗余"换取单通道研发流程降级，FFI（免于干扰）是用"空间 + 时间 + 通信三维硬隔离"让 QM 与 ASIL 软件安全共处同一颗 MCU——没有充分独立性（DFA）的分解都是伪分解，没有 MPU/Timing/IOC 闭环的混部都是埋雷。

> [!TIP]
> **30 秒建立核心直觉**：
> 车控 MCU 里既有几十万行的复杂 QM 代码（UDS 诊断、XCP 标定、总线打包、复杂控制算法），又有几十毫秒性命攸关的 ASIL D 代码（扭矩监控、安全关断）。全按 ASIL D 开发公司会破产，把它们扔进同一块大平层共享内存就是定时炸弹。
> **两大解药分工明确**：**ASIL 分解**是在系统架构上把高风险拆成“两条互相绝不连坐的独立通道”（如主控 `QM(D)` + 监控 `D(D)`）；**FFI（免于干扰）**则是在同一颗芯片内部建起**空间防踩踏（MPU）+ 时间防饿死（Timing Protection）+ 通信禁传指针（IOC/E2E）**三道防爆墙。

---

## 一、先建架构直觉：为什么需要 ASIL 分解？怎样才不算“伪分解”？

在真实车控 ECU 中，按全量 ASIL D 开发所有软件（例如复杂非线性扭矩估算 + 大规模标定/诊断模块）在研发周期和成本上往往不可行。**ASIL 分解（ASIL Decomposition，ISO 26262-9 Clause 5）** 允许把一条高 ASIL 安全需求拆分为两条满足同一安全目标的**冗余安全需求**，并分配到两个**充分独立（Sufficiently Independent）**的架构元素上，从而降低各自遵循的开发流程等级。

### 1. ISO 26262-9:2018 全部合法分解组合

括号内保留原始 ASIL 以维持全周期可追溯性：

| 原始 ASIL | 合法分解方案 | 典型工程落地形态 |
|---|---|---|
| **ASIL D** | `ASIL C(D) + ASIL A(D)` | 主控路径按 C 开发 + 独立监控路径按 A 开发 |
| **ASIL D** | `ASIL B(D) + ASIL B(D)` | 双通道异构算法/双传感器通道交叉比对（如双路踏板/扭矩采集） |
| **ASIL D** | `ASIL D(D) + QM(D)` | 经典 **E-Gas 三层监控架构**：Level 1 复杂功能控制按 QM 开发，Level 2 独立安全监控与关断路径按 ASIL D 开发 |
| **ASIL C** | `ASIL B(C) + ASIL A(C)` | 两个独立中低等级冗余通道协同满足 C |
| **ASIL C** | `ASIL C(C) + QM(C)` | 功能层 QM + 安全监控层 ASIL C |
| **ASIL B** | `ASIL A(B) + ASIL A(B)` | 双路低成本冗余校验满足 B |
| **ASIL B** | `ASIL B(B) + QM(B)` | 功能层 QM + 安全校验层 ASIL B |
| **ASIL A** | `ASIL A(A) + QM(A)` | 功能层 QM + 监控路径 ASIL A |

### 2. 必须牢记的 4 条“不降级”铁律（ISO 26262-9 Clause 5.4）

1. **安全目标与原 ASIL 不变**：分解只发生在 FSR/TSR/HSR/SSR 架构分配阶段，原始安全目标（SG）仍为 ASIL D，括号内 `(D)` 不可省略。
2. **集成测试与安全验证不降级**：两个子元素各自单元测试可按分解后等级执行，但一旦合入系统，**系统/软硬件集成测试与安全目标验证仍必须按原最高 ASIL（如 D）执行**。
3. **硬件架构度量不降级**：芯片与硬件电路整体层面的随机硬件失效指标仍按原始 ASIL 核算（例如 ASIL D 整体仍要求 `SPFM ≥ 99%`、`LFM ≥ 90%`、`PMHF < 10 FIT`；ASIL C 为 `97% / 80% / < 100 FIT`；ASIL B 为 `90% / 60% / < 100 FIT`）。
4. **独立性确认措施（Confirmation Measures）与 DFA 不降级**：验证分解独立性的**相关性失效分析（DFA，Dependent Failure Analysis）**必须按原始最高 ASIL 的独立性级别（如 ASIL D 要求 I3 独立方评审）完成。

### 3. 充分独立性（Sufficient Independence）与四类“伪分解”反例

分解成立的唯一前提是：**不存在能同时击穿两条通道的共因失效（CCF，Common Cause Failure）或一条通道击垮另一条的级联失效（Cascading Failure）**。以下 4 类方案在安全评审中会被直接判定为**伪分解（Invalid Decomposition）**：

| 伪分解反例 | 隐藏的相关性失效（CCF / Cascading） | 合规整改思路 |
|---|---|---|
| 两个 B(D) 通道跑在同一颗非锁步核上，共用时钟与核压 | 单颗 CPU 锁死、时钟停振或供电塌陷会同时摧毁两条通道（CCF） | 选用带锁步核的 ASIL D MCU（如 TC377 CPU0/CPU1）+ 独立监控（如外部 SBC / 独立锁步核），并补齐硬件度量 |
| 功能通道 QM(D) 与监控通道 D(D) 读写同一个全局结构体 | QM 野指针写坏共享结构体直接污染监控判据（级联失效） | 启用 MPU 空间隔离 + 跨分区值拷贝（IOC）+ E2E 校验 |
| 两个 B(D) 采集通道复用同一套未按 D 鉴定的 ADC/SPI 驱动与同一片模拟复用器 | 底层共享驱动卡死或同一 ADC 基准电压漂移导致两路同时输出错误值 | 物理双路独立 ADC 外设与独立基准监控；若共享底层驱动，共享部分必须按最高等级 `ASIL D` 开发 |
| 两条冗余算法复制同一段源码、仅换变量名并由同一编译器同配置编译 | 系统性软件 Bug 或编译器代码生成缺陷同时触发（CCF） | 监控通道采用异构物理模型/独立算法与独立输入（如扭矩查表 + 电流反算），或把主路径升级为高 ASIL |

> [!WARNING]
> **常见审核误区：给同一路信号套一层 E2E ≠ ASIL 分解！**
> E2E 保护只是提升通信链路诊断覆盖率的安全机制；如果发送方与接收方软件本身仍只有单一路径、没有形成独立冗余通道，它**不能**把原本 ASIL D 的功能软件降成 QM。

---

## 二、撕开三维隔离黑盒：空间（MPU）、时间（Timing）与通信（IOC）

当同一颗 MCU 上同时运行 QM（如 UDS 诊断、XCP 标定、DLT 日志、非安全通信）和 ASIL-D（如制动/扭矩控制、E2E、WdgM）软件时，如果不想把整颗芯片的全部代码都按 ASIL D 开发，就必须依据 **ISO 26262-6 Annex D** 证明低 ASIL/QM 要素对高 ASIL 要素满足 **FFI（Freedom from Interference，免于干扰）**。FFI 由**空间、时间、通信**三维隔离与 OS 故障处置共同构成闭环：

![ASIL 混合部署与 FFI 三维隔离架构](../../_assets/svg/功能安全软件工程-01-ASIL分解与FFI隔离-01.svg)

### 1. 空间隔离（Spatial FFI）：AUTOSAR OS SC3/SC4 与 MPU 规划

AUTOSAR CP OS 将安全隔离能力划分为 4 个可扩展等级（Scalability Class）：

| OS 等级 | 空间保护（MPU + OS-App） | 时间保护（Timing Protection） | 典型适用场景 |
|---|---|---|---|
| **SC1** | 无 | 无 | 纯 QM 或全芯片统一按单一 ASIL 开发（无需分区隔离） |
| **SC2** | 无 | 有 | 仅需防止低优先级/长任务耗尽 CPU 时间的场景 |
| **SC3** | **有** | 无 | 需防内存踩踏，时间保护完全交由外部 WdgM/看门狗兜底 |
| **SC4** | **有** | **有** | **混合 ASIL 车控主控标准配置**（同时满足空间 + 时间 FFI） |

在 SC3/SC4 下，软件按安全等级划入不同的 **OS-Application**：

- **Trusted OS-Application（受信任分区）**：运行在处理器特权态（Supervisor Mode），拥有高 ASIL 私有 RAM 与关键外设寄存器（如 PWM、ADC、SMU）写权限；对外暴露受控服务入口 `CallTrustedFunction()`。
- **Non-Trusted OS-Application（非受信任分区）**：运行在用户态（User Mode），受硬件 MPU 严格约束——只能读执行自己的代码区、读写自己的私有 RAM 与任务栈；一旦尝试写安全区 RAM、访问禁用外设或触发栈溢出，CPU 立刻抛出硬件内存保护异常（TriCore MEMPROT Trap / Cortex-M MemManage Fault），在破坏落盘前阻断访问。

**典型 MPU 区域规划矩阵**：

| 内存区域 | Trusted（ASIL-D）权限 | Non-Trusted（QM）权限 | 工程配置要点 |
|---|---|---|---|
| 全局 Flash 代码 `.text` / 常量 `.rodata` | R + X（只读执行） | R + X（或仅本分区代码） | 严禁任何分区具备 Flash 写权限（除 Bootloader/Fls 驱动） |
| ASIL-D 私有 `.data` / `.bss` / 任务栈 | **R + W** | **禁止访问（No Access）** | 按 32 B（或硬件对齐要求）独立成段，前后留 Guard Gap |
| QM 私有 `.data` / `.bss` / 任务栈 | R + W（按需只读检查） | **R + W** | 每个任务栈底配置不可访问 Guard Region 捕获栈溢出 |
| 关键安全外设寄存器（GTM/PWM/SMU/WDT） | **R + W** | **禁止访问** | 防止 QM 误关中断控制器或篡改执行器 PWM 占空比 |
| 跨分区单向共享观测区（可选） | R + W（写方） | **只读（R-only）** | 仅允许低等级读高等级状态；反向传递必须经 IOC/E2E |

**主流车规 MCU 硬件内存保护架构对比（TriCore TC377 vs NXP S32K14x vs NXP S32K3xx）**：

| 对比维度 | Infineon TriCore TC377 MPU | NXP S32K14x SYSMPU（无核内 PMSAv7） | NXP S32K3xx（Cortex-M7 PMSAv7 + XRDC） |
|---|---|---|---|
| 保护区域数 | **18 个数据区 `DPR0..17` + 10 个代码区 `CPR0..9`** | S32K14x **未实现 Cortex-M4F 核内 PMSAv7 MPU**（NXP RM Ch.17），统一由总线级 **SYSMPU** 提供 **8 个 Region**（S32K142/144/146）或 **16 个 Region**（S32K148） | Cortex-M7 核内 **16 个 PMSAv7 Region**（供 CPU）；另配总线级 **XRDC** 管辖全主控域（注：ARMv8-M/M33 则用 PMSAv8） |
| 保护集切换 | 内建 **6 套保护集 `PRS0..5`（TC2xx 为 4 套 `PRS0..3`）**（通过 `PSW.PRS` 与 `DPRE/DPWE/CPXE` 位掩码零开销切区） | 单套 SYSMPU 区域描述符，上下文切换时由 OS 重配相关 Region 权限 | 核内单套 PMSAv7 寄存器，OS 任务切换重配 |
| 地址与粒度对齐 | 起始/结束地址直接按 **8 字节粒度**指定（无 $2^N$ 约束，极其节省 RAM） | 起始/结束地址按 **32 字节粒度**指定（非 PMSAv7 $2^N$ 约束，避免大块 RAM 对齐碎片） | M7 核内 PMSAv7 强制 **$2^N$ 大小且起始地址对齐大小**（支持 8 等分子区屏蔽）；PMSAv8（`RBAR/RLAR`）支持 **32 字节粒度** |
| DMA 总线主控保护 | CPU MPU 不管 DMA！需配合 **SRI Bus Access Enable（`ACCEN`）+ DMA Master Tag** | **SYSMPU 原生覆盖全部总线主控**（按 Bus Master ID 同时管控 CPU、DMA、ENET 等，不依赖核内 MPU） | 核内 MPU 不管 DMA！需配片上 **XRDC（Extended Resource Domain Controller）** 按 Master ID 限制 DMA 访问 |

> [!CAUTION]
> **极高危隐藏旁路：CPU MPU 根本管不住 DMA！**
> 哪怕你把 CPU 内核 MPU 配得滴水不漏，只要允许 QM 分区配置 **DMA、以太网 MAC 或 CAN 控制器** 的目标地址，错误的 DMA 搬运就会直接绕过核内 MPU 把 ASIL-D 私有 RAM 踩烂且**不触发任何核内 MPU Trap**。必须在 TC377 上配 SRI `ACCEN` + DMA Master Tag，或在 S32K3xx 上配片上 `XRDC`，同时把 DMA 控制器写权限收归 Trusted 分区。

### 2. 时间隔离（Temporal FFI）：OS Timing Protection 与参数整定

即使内存完全隔开，如果一个 QM 任务陷入死循环、高频中断风暴（Interrupt Storm）或长时间关中断，高优先级的 ASIL-D 控制任务依然会因“饿死”而错失 FTTI。AUTOSAR OS SC2/SC4 通过 **Timing Protection** 在内核调度层强制执行 5 类硬预算：

| Timing Protection 参数 | 约束对象 | 典型整定基准（工程经验） | 越限错误码 |
|---|---|---|---|
| `OsTaskExecutionBudget` | 单次任务激活累计占用 CPU 时间（不含被抢占时间） | `WCET_measured × (1.3～1.5)` | `E_OS_PROTECTION_TIME` |
| `OsTaskTimeFrame` | 任务/Cat2 ISR 两次连续到达的最小时间间隔 | `T_min_interarrival × 0.8`（防中断风暴） | `E_OS_PROTECTION_ARRIVAL` |
| `OsTaskAllInterruptLockBudget` | `SuspendAllInterrupts()` 最长持续时间 | 严格 ≤ `20～50 μs`（依最高频电机/控制 ISR 延迟预算） | `E_OS_PROTECTION_LOCKED` |
| `OsTaskOsInterruptLockBudget` | `SuspendOSInterrupts()` 最长持续时间 | 严格 ≤ `50～100 μs`（仅影响 Cat2 ISR） | `E_OS_PROTECTION_LOCKED` |
| `OsTaskResourceLockBudget` | 持有 OS `Resource` / 自旋锁的最长时间 | 对应临界区 WCET × `1.3` | `E_OS_PROTECTION_LOCKED` |

> **关键工程提醒**：OS Timing Protection 依赖 OS 自身定时器与内核代码健康；若内核本身或系统时钟失效，它无法自救，因此必须叠加 **WdgM 三监督 + 硬件窗口看门狗 / 外部 SBC** 形成独立时间兜底（见 [01-WdgM与Windowed-WDT](../看门狗与监控/01-WdgM与Windowed-WDT.md)）。

### 3. 通信隔离（Communication FFI）：IOC、E2E 与指针禁传

QM 与 ASIL 分区之间不可避免需要交换数据（例如 QM 接收标定/模式指令发给 ASIL，或 ASIL 上报故障码给 QM 诊断模块）。通信隔离遵循三条工程铁律：

1. **走 IOC（Inter-OS-Application Communicator）值拷贝**：由 OS/RTE 生成的 IOC 服务在内核态把数据从源分区缓冲区**按值拷贝**至目标分区独立缓冲区（支持队列 `Queued` 和最新值 `Unqueued`），双端不共享可写地址。
2. **关键信号叠加 E2E 保护**：当低 ASIL 源端或跨核/跨 ECU 链路不可信时，对报文负载附加 CRC + Counter + DataID（如 E2E Profile 05/11），接收方安全分区在应用入口做合理性检查（Range Check + E2E Check），拒绝陈旧或损坏值。
3. **严禁跨分区传递裸指针，Trusted Function 必检参数**：若 Non-Trusted 代码通过 `CallTrustedFunction()` 请求特权服务并传入数据指针，特权函数必须先调用 `CheckTaskMemoryAccess()` / `CheckISRMemoryAccess()` 校验该指针**完整落入调用方自有可写 RAM 区间**，否则攻击者或跑飞的 QM 代码可借特权函数之手覆写安全 RAM（经典 **Confused Deputy 提权漏洞**）。

---

## 三、渐进式 C11 实战：从“提权踩踏与重启风暴”到“SC4 隔离闭环”

### 第 1 步（反面教材）：Trusted 函数不验指针 + `ProtectionHook` 无上限重启

```c
#include <stddef.h>
#include <stdint.h>

extern uint32_t g_safety_critical_state;

/* 反面教材 A：Trusted Function 运行在特权态，却直接信任 Non-Trusted 传入的指针！
 * 若 QM 跑飞传入 &g_safety_critical_state，特权代码就会亲手帮 QM 覆写受 MPU 保护的安全 RAM！ */
void Bad_TrustedReadTelemetry(uint32_t *qm_out_buf)
{
    if (qm_out_buf != NULL) {
        *qm_out_buf = 0x5A5A5A5Au; /* Confused Deputy 提权漏洞：未调 CheckTaskMemoryAccess！ */
    }
    (void)g_safety_critical_state;
}

/* 反面教材 B：ProtectionHook 对 QM 违规无上限返回 RESTART（或对安全异常返回 PRO_IGNORE） */
uint8_t Bad_ProtectionHook(uint8_t app_id, uint8_t app_qm_id)
{
    if (app_id == app_qm_id) {
        return 3u; /* 无计数上限地 PRO_TERMINATEAPPL_RESTART -> QM 死循环秒崩秒重启，饿死 ASIL-D！ */
    }
    return 0u; /* 对 ASIL 分区违规返回 PRO_IGNORE -> 带病狂奔，直接违背 ISO 26262！ */
}
```

### 第 2 步（AUTOSAR SC4 工程模板）：MemMap 段隔离 + Trusted 边界校验 + 限频 `ProtectionHook`

以下自包含 C11 工程模板展示了三大核心落地环节：① MemMap 物理段隔离宏；② Trusted Function 边界指针合法性校验；③ `ProtectionHook()` 按故障归属分区执行分级处置（QM 限频隔离重启 vs ASIL 致命安全关断）：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* --- AUTOSAR OS SC4 标准类型与错误码精简桩（对齐 AUTOSAR CP R22-11 SWS_Os） --- */
typedef uint8_t  StatusType;
typedef uint16_t ApplicationType;
typedef uint16_t TaskType;
typedef uint32_t AccessType;

#define E_OK                       ((StatusType)0x00U)
#define E_OS_ACCESS                ((StatusType)0x01U)
#define E_OS_PROTECTION_MEMORY     ((StatusType)0x0EU)
#define E_OS_PROTECTION_TIME       ((StatusType)0x0FU)
#define E_OS_PROTECTION_ARRIVAL    ((StatusType)0x10U)
#define E_OS_PROTECTION_LOCKED     ((StatusType)0x11U)
#define E_OS_PROTECTION_EXCEPTION  ((StatusType)0x12U)

typedef enum {
    PRO_IGNORE = 0U,                 /* 安全系统严禁用于关键违规 */
    PRO_TERMINATETASKISR = 1U,       /* 仅终止当前任务/中断 */
    PRO_TERMINATEAPPL = 2U,          /* 永久停用故障 OS-Application */
    PRO_TERMINATEAPPL_RESTART = 3U,  /* 终止并重启故障 OS-Application */
    PRO_SHUTDOWN = 4U                /* 触发 ShutdownOS 进入安全状态 */
} ProtectionReturnType;

#define APP_ASIL_D_CORE   ((ApplicationType)0U)  /* Trusted 分区 */
#define APP_QM_DIAG_COMM  ((ApplicationType)1U)  /* Non-Trusted 分区 */
#define ACCESS_READ_WRITE ((AccessType)0x03U)
#define QM_MAX_RESTARTS   ((uint8_t)3U)          /* 防 QM 重启风暴阈值 */

/* --- 1. MemMap 链接段与 MPU 对齐宏示例（实际项目由 MemMap.h 展开） --- */
#if defined(__GNUC__)
  #define SEC_ASIL_D_VAR  __attribute__((section(".bss.asil_d"), aligned(32)))
  #define SEC_QM_VAR      __attribute__((section(".bss.qm_app"), aligned(32)))
#else
  #define SEC_ASIL_D_VAR
  #define SEC_QM_VAR
#endif

typedef struct {
    uint8_t    qm_restart_cnt;
    StatusType last_fatal_error;
    uint16_t   last_fault_app;
} SafetyFaultLatch_t;

/* 关键安全状态账本放入 ASIL-D 私有 MPU 保护段，QM 分区无写权限 */
static SafetyFaultLatch_t g_safety_latch SEC_ASIL_D_VAR;
/* QM 分区变量放入独立 MPU 保护段 */
static uint32_t g_qm_diag_counter SEC_QM_VAR;

/* OS / 硬件平台桩声明 */
extern ApplicationType GetApplicationID(void);
extern TaskType        GetTaskID_Safe(void);
extern AccessType      CheckTaskMemoryAccess(TaskType task_id, uintptr_t addr, size_t size);
extern void            Safety_TriggerHardwareSafeState(StatusType reason, ApplicationType app);

/* --- 2. Trusted Function 边界校验：防止 QM 借特权函数越权写安全 RAM --- */
StatusType Trusted_ReadSafetyTelemetry(uint32_t *qm_out_buf, size_t buf_len)
{
    if ((qm_out_buf == NULL) || (buf_len < sizeof(uint32_t))) {
        return E_OS_ACCESS;
    }

    /* 强制核验目标地址完整属于当前调用方任务的可写内存区间 */
    TaskType caller = GetTaskID_Safe();
    AccessType perm = CheckTaskMemoryAccess(caller, (uintptr_t)qm_out_buf, buf_len);
    if ((perm & ACCESS_READ_WRITE) != ACCESS_READ_WRITE) {
        /* 拦截非法指针（如指向 ASIL-D RAM 或外设寄存器），防提权破坏 */
        return E_OS_ACCESS;
    }

    /* 校验通过后按值拷贝只读状态，不暴露内部安全结构体地址 */
    *qm_out_buf = (uint32_t)g_safety_latch.qm_restart_cnt;
    (void)g_qm_diag_counter;
    return E_OK;
}

/* --- 3. AUTOSAR OS ProtectionHook：空间/时间违规分级处置闭环 --- */
ProtectionReturnType ProtectionHook(StatusType FatalError)
{
    const ApplicationType fault_app = GetApplicationID();

    g_safety_latch.last_fatal_error = FatalError;
    g_safety_latch.last_fault_app   = fault_app;

    /* 规则 A：凡涉及非 QM（ASIL 安全分区）违规，直接进安全状态并停机 */
    if (fault_app != APP_QM_DIAG_COMM) {
        Safety_TriggerHardwareSafeState(FatalError, fault_app);
        return PRO_SHUTDOWN;
    }

    /* 规则 B：QM 分区触发内存越界、执行超时、锁中断超限或到达风暴 */
    switch (FatalError) {
        case E_OS_PROTECTION_MEMORY:
        case E_OS_PROTECTION_TIME:
        case E_OS_PROTECTION_ARRIVAL:
        case E_OS_PROTECTION_LOCKED:
        case E_OS_PROTECTION_EXCEPTION:
            /* 限频隔离重启 QM 分区，保证 ASIL-D 核心控制任务零中断 */
            if (g_safety_latch.qm_restart_cnt < QM_MAX_RESTARTS) {
                g_safety_latch.qm_restart_cnt++;
                return PRO_TERMINATEAPPL_RESTART;
            }
            /* 若 QM 反复违规（重启风暴风险），永久终止 QM 分区保底实时性 */
            return PRO_TERMINATEAPPL;

        default:
            /* 未知内核级保护异常，保守策略强制安全关机 */
            Safety_TriggerHardwareSafeState(FatalError, fault_app);
            return PRO_SHUTDOWN;
    }
}
```

---

## 四、现场排障与典型踩坑速查表

| 序号 | 现场故障现象 | 底层根因分析 | 工程排查与根治对策 |
|---|---|---|---|
| 1 | QM 标定/通信任务偶发触发 `E_OS_PROTECTION_MEMORY`（MEMPROT / MemManage Trap） | 编译器将未加 `MemMap` 宏的 `static` 全局变量默认归入共享 `.bss`，或 QM 越界访问了未对齐的相邻 ASIL 缓冲区 | 审查 `.map` 链接映射表并启用 CI 自动化段归属检查脚本；为每个 OS-App 私有段设置独立链接段与 32 B 对齐 Guard Gap |
| 2 | 调用 `CallTrustedFunction()` 后系统偶发报 `E_OS_PROTECTION_LOCKED` 复位 | Trusted Function 内部执行了耗时 SPI/Flash 轮询且全程 `SuspendAllInterrupts()`，超出 `AllInterruptLockBudget` | 缩小关中断临界区至纯寄存器/标志位操作（≤ 20 μs）；严禁在 Trusted Function 内做阻塞式 I/O 轮询 |
| 3 | CPU MPU 已开启且配置无误，但 ASIL-D 变量仍被异常改写且**零 MPU Trap** | **DMA / Ethernet MAC / CAN 控制器等总线主控绕过 CPU 内核 MPU**，错误的 DMA 目标地址直接踩坏安全 RAM | 在 TC3xx 上配置 SRI `ACCEN` 与 DMA Master Tag 访问白名单；在 S32K1/S32K3 上分别配置 SYSMPU / XRDC 保护所有总线主控 |
| 4 | ARM Cortex-M（PMSAv7）启用 MPU 后，小数组越界 16 字节竟未触发故障 | PMSAv7 要求 Region 大小为 `2^N` 且起始地址按大小对齐，链接脚本补齐空间落入同一大 Region 内形成"盲区" | 利用 PMSAv7 Sub-region Disable（8 等分细粒度屏蔽）收紧边界；关键栈底增设高优先级 No-Access Guard Region；选型优先考虑支持 8 B/32 B 粒度的架构 |
| 5 | QM 出现空指针死循环后，ASIL-D 控制周期出现严重抖动甚至超时 | `ProtectionHook` 对 QM 无上限返回 `PRO_TERMINATEAPPL_RESTART`，导致 QM 每毫秒崩溃-重启一次形成**重启风暴**抢占内核开销 | 如上文代码所示增加 `QM_MAX_RESTARTS` 限频计数器，超阈值立即切换为 `PRO_TERMINATEAPPL` 永久停用 QM 分区，确保核心安全功能稳态运行 |

> [!TIP]
> **CI 自动化防漏护栏**：最容易破坏 FFI 的不是手写代码，而是第三方标定/诊断协议栈升级时偷偷塞进来一个没包 `#include "MemMap.h"` 的全局变量。在 CI 构建脚本里加一条规则：**解析链接生成的 `.map` 文件，检查只要非白名单静态库的目标文件变量落入默认 `.bss`/`.data` 或 `asil_d` 段，直接红牌阻断编译合并！**

---

## 五、面试高频题（先独立思考，再点开核对解析）

**Q1：把一个 ASIL D 安全需求分解为 `ASIL B(D) + ASIL B(D)` 后，系统集成测试和硬件 SPFM/PMHF 可以降到 ASIL B 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**绝不可以**。ISO 26262-9 明确规定：分解只允许降低**各自独立通道的内部开发流程等级**，括号中的 `(D)` 提醒我们原始安全目标仍是 ASIL D。系统与软硬件集成测试、安全目标验证、硬件架构度量（`SPFM ≥ 99%`、`LFM ≥ 90%`、`PMHF < 10 FIT`）以及独立性 DFA 评审，全部必须维持原最高等级 ASIL D。

</details>

**Q2：同样是“混部”，为什么光有 MPU 空间隔离还不够满足 FFI？**

<details>
<summary>点击展开参考答案与解析</summary>

ISO 26262-6 Annex D 定义的 FFI 包含**空间、时间、通信**三个维度。MPU 只拦得住“乱写内存”（空间干扰）；如果 QM 任务陷入死循环或恶意关中断，它会饿死 ASIL 任务导致超 FTTI（时间干扰）；如果 QM 给 ASIL 发送陈旧、错误或裸指针数据，会诱导 ASIL 做出错误控制决策（通信干扰）。因此必须 **MPU + Timing Protection/WdgM + IOC/E2E** 三管齐下。

</details>

**Q3：为什么说“开启了 CPU MPU 也不代表安全 RAM 绝对安全”？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 CPU MPU 只拦截 CPU 核发起的取指和读写总线事务，**管不住 DMA、以太网 MAC、FlexRay/CAN 控制器等其他总线主控（Bus Master）**。一旦 QM 侧配置了错误的 DMA 目标地址，DMA 可直接绕过 CPU MPU 覆写 ASIL RAM。工程上必须同步启用总线级主控权限隔离（如 TC377 SRI `ACCEN`、S32K3 `XRDC` 或 S32K1 `SYSMPU`），并将 DMA 控制器配置权收归 Trusted 分区。

</details>

**Q4：AUTOSAR OS `ProtectionHook` 收到 `E_OS_PROTECTION_MEMORY` 时，什么时候重启分区、什么时候必须 Shutdown？**

<details>
<summary>点击展开参考答案与解析</summary>

取决于 `GetApplicationID()` 判定的故障归属分区。若故障来自 QM（Non-Trusted）分区且未越过 MPU 污染安全区，可在限频阈值内返回 `PRO_TERMINATEAPPL_RESTART` 隔离重启 QM（超阈值则返回 `PRO_TERMINATEAPPL` 停用防重启风暴），让 ASIL 任务无缝续跑；若故障来自 ASIL（Trusted）安全分区，说明安全软件自身已出现未定义行为，必须锁存上下文、通知 SMU/SBC 并返回 `PRO_SHUTDOWN` 进入硬件安全状态。

</details>

**Q5：Non-Trusted（QM）分区通过 `CallTrustedFunction()` 向 ASIL-D 分区请求服务时，为什么传入的指针必须用 `CheckTaskMemoryAccess()` 验权？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 `CallTrustedFunction()` 会把执行权限临时切入特权态（Supervisor Mode / Trusted 权限集），此时硬件 MPU 会放行对 ASIL-D RAM 和安全外设的读写。如果不校验 QM 传入的指针范围，一个跑飞或恶意的 QM 任务只要把安全变量地址当成“输出缓冲区参数”传进来，特权函数就会替它把安全区改写——这就是经典的 **Confused Deputy（困惑代理人）提权漏洞**。

</details>

---

## 六、延伸

- [01-ASIL与安全机制](../../1-L1基础/ISO-26262基础/01-ASIL与安全机制.md)：回顾 HARA 与安全需求分解链的起点；
- [01-WdgM与Windowed-WDT](../看门狗与监控/01-WdgM与Windowed-WDT.md)：当 OS Timing Protection 无法自救时，WdgM 与外部 SBC 如何作为独立时间兜底；
- [01-TC377-SMU与芯片级安全闭环](../MCU芯片安全机制/01-TC377-SMU与芯片级安全闭环.md)：`ProtectionHook` 触发 `PRO_SHUTDOWN` 后，芯片 SMU 与 TLF35584 如何完成硬件级安全状态闭环；
- [07 区 OS Hook](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/Os/04-Hook.md) 与 [07 区 IOC与核间中断](../../../07-AUTOSAR架构/3-L3高级/多核集成/02-IOC与核间中断.md)：AUTOSAR OS 侧 Hook 回调链与多核 IOC 配置详解；
- [02 区 Lockstep 安全机制](../../../02-芯片与体系结构/3-L3高级/TriCore架构/05-Lockstep安全机制.md)：硬件双核锁步如何支撑芯片级随机硬件失效覆盖率。
