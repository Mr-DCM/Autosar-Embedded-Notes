# 01-OSEK内核

> 一句话定位：汽车工业给"单核 MCU 上的硬实时"定下的静态内核标准——固定优先级抢占 + 资源天花板 + Alarm/Counter 模型，一切编译期定死，是 AUTOSAR OS 的直系祖先。
> 等级：L2 ｜ 前置：[01-前后台系统](../../1-L1基础/裸机与状态机编程/01-前后台系统.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 刚从 FreeRTOS 转战车规 OSEK / AUTOSAR OS 的工程师，最不习惯的三件事往往是：**① 源码里找不到 `xTaskCreate()`（所有任务和锁在编译期用 OIL/ARXML 写死）；② 任务函数末尾不能 `return`（必须调用 `TerminateTask()`）；③ 没有同优先级时间片轮转（同级任务纯 FIFO 排队，谁不让谁后面就饿死）**。
> **背后的核心哲学极简单**：把一切“运行时动态分配与查找”全部消灭在编译期，换取 **几 KB RAM 就能跑的确定性内存占用** + **数学可证明的最坏响应时间（WCRT）**——这正是车规功能安全 ISO 26262 的核心根基！

---

## 一、先建静态内核直觉：为什么车规要“反动态”？

1993 年起由德国汽车工业联合制定的 **OSEK/VDX**（德语“车内电子开放系统及其接口”缩写），最初为了解决一个极其苛刻的工程命题：**如何在片上仅有几 KB RAM 的单核车载 MCU 上，构建出时序绝对可证明、认证可审计的硬实时操作系统？**

OSEK 给出的答案是**彻底静态化**：任务个数、优先级、栈空间、事件掩码、资源天花板、Alarm 定时器全部在编译前的配置文件（**OIL**, OSEK Implementation Language）里写死，生成器直接编译成静态 ROM 常量表和固定 RAM 池——**运行期没有 `malloc`、没有任务动态创建销毁、没有任何内存碎片风险**。

### OSEK/VDX 三大伴生标准与四大内核要素

| OSEK/VDX 体系分工 | 一句话职责 | 演进到 AUTOSAR CP 后的对应物 |
| --- | --- | --- |
| **OSEK OS** | 管 CPU 上谁在跑（任务调度、事件、资源、Alarm/Counter） | **AUTOSAR OS**（直接向后兼容扩展 SC1～SC4） |
| **OSEK COM** | 管任务间与 ECU 间按消息机制通信（信号打包/传输模式） | **AUTOSAR COM + RTE** 承接 |
| **OSEK NM** | 管网络节点间的协同睡眠与唤醒状态机 | **AUTOSAR Nm / ComM** 方向 |

OSEK OS 内核由**四大静态要素**撑起：

1. **Task（任务）**：固定优先级抢占调度。按 OSEK OS 2.2.3 §4.6 规范，**不支持同优先级时间片轮转**——同优先级就绪任务严格按 **FIFO 顺序**依次执行，直到当前任务终止（`TerminateTask`）或阻塞（`WaitEvent`）或被更高优先级抢占。
2. **Event（事件）**：专属于扩展任务的二进制掩码位（每任务一组 bit），通过 `SetEvent` / `WaitEvent` / `ClearEvent` 实现单播阻塞同步。
3. **Resource（资源）**：基于立即优先级天花板协议（IPCP）的互斥保护机制（`GetResource` / `ReleaseResource`）。
4. **Alarm / Counter（闹钟与计数器）**：时间触发引擎（硬件/软件 Counter 递增，Alarm 到期触发动作）。

---

## 二、撕开内核机制：任务类别、天花板协议与三层临界区

### 1. 基本任务 vs 扩展任务，以及一致性类别（BCC / ECC）

OSEK 按“任务能否等待阻塞”把任务劈成两类，并据此划分出四个可裁剪的**一致性类别（Conformance Class）**：

| 对比维度 | 基本任务（Basic Task） | 扩展任务（Extended Task） |
| --- | --- | --- |
| **状态集合** | `Suspended` → `Ready` ⇄ `Running`（**无 `Waiting` 态**） | `Suspended` → `Ready` ⇄ `Running` → **`Waiting`** |
| **能否调 `WaitEvent()`** | **绝对禁止**（调用报错 `E_OS_ACCESS`） | **允许**，可挂起等待事件掩码 |
| **栈分配与内存开销** | 跑完才结束，允许多个基本任务**静态共享同一条栈** | 挂起期间局部变量必须保留，**必须人手一条独立栈** |
| **典型业务场景** | 10 ms 周期采样、控制计算、MainFunction（跑完即 `TerminateTask`） | 诊断会话、网络管理等事件驱动长流程（`for(;;)` + `WaitEvent`） |

- **`BCC1` / `BCC2`（Basic Conformance Class）**：**仅含基本任务、完全不支持事件（`0` 事件）**。`BCC1` 限制每优先级最多 `1` 个任务且每任务最多 `1` 个挂起激活请求；`BCC2` 放宽为允许同优先级多任务以及基本任务多次激活排队。
- **`ECC1` / `ECC2`（Extended Conformance Class）**：**支持扩展任务与事件机制**。`ECC1` 限制每优先级 `1` 个任务且基本任务仅 `1` 次激活；`ECC2` 支持同优先级多任务以及基本任务多次激活排队（注意：规范强制**扩展任务永远只能有 `1` 次激活请求**）。

### 2. 立即优先级天花板协议（IPCP）：一招同时防反转与防死锁

![立即优先级天花板协议（IPCP）：既防反转也防死锁](../../_assets/svg/OSEK与AUTOSAR-OS-01-OSEK内核-01.svg)

OSEK 在配置期就为每个 `Resource` 算好静态**天花板优先级 = 所有会使用该资源的任务中的最高优先级**：

- **防优先级反转**：TaskL 调用 `GetResource(ResCan)` 的瞬间，OS 直接将其运行优先级抬升到天花板高度（`>=` 所有潜在竞争者，如 TaskH）。因此任何中优先级任务都无法插队，TaskL 迅速退出临界区并 `ReleaseResource(ResCan)` 回落；
- **防死锁**：TaskL 拿锁时已顶到天花板，且规范强制**持资源期间禁止调用 `WaitEvent` / `TerminateTask`**、嵌套获取必须严格按 LIFO 释放，单核下等待图根本成不了环！

### 3. 核心易混辨析：`RES_SCHEDULER`（`STANDARD`）vs 关中断原语

在 OSEK / AUTOSAR OS 中，保护临界区有不同层级的原语，**千万别把 `RES_SCHEDULER` 当成“关中断”，也别忽视关中断本身对任务调度的屏蔽效应**：

| 临界区原语 | 规范类型归属 | 是否阻塞任务抢占 | 是否屏蔽 Cat2 中断 | 是否屏蔽 Cat1 中断 | 典型适用场景 |
| --- | --- | --- | --- | --- | --- |
| **`GetResource(ResID)`** | 用户定义 `STANDARD` 资源 | **是**（升至访问者天花板，含更低竞争者） | 仅当资源关联了 Cat2 ISR 时屏蔽对应等级 | **否** | 多任务 / Cat2 ISR 间共享结构体或外设总线 |
| **`GetResource(RES_SCHEDULER)`** | **系统预置 `STANDARD` 资源**（非 `INTERNAL`） | **是**（天花板 = 系统最高任务优先级，等效锁调度器） | **否**（Cat2 ISR 照常进入） | **否** | 保护非重入标准库、短段禁止任务切走的逻辑 |
| **`SuspendOSInterrupts()`** | OS 关中断原语（支持嵌套计数） | **是**（关 OS 中断期间屏蔽调度点，禁止任务抢占） | **是**（屏蔽 Tick 与所有 Cat2 ISR） | **否**（Cat1 仍可触发） | 任务与 Cat2 ISR 共享的微秒级短缓冲读写 |
| **`SuspendAllInterrupts()`** | OS 全局关中断原语（支持嵌套计数） | **是**（全关中断期间屏蔽调度点，禁止任务抢占） | **是** | **是** | 连 Cat1 ISR 也必须挡住的极短原子操作 |

> [!IMPORTANT]
> **必须牢记的两条 OSEK 机制事实**：
> 1. **`RES_SCHEDULER` 是预置的标准资源（`STANDARD`），不是内部资源（`INTERNAL`）**——内部资源由调度器在任务进入/退出 `Running` 时自动开关，**不可**作为参数传给 `GetResource()`；而 `RES_SCHEDULER` 需要显式成对调用 `GetResource(RES_SCHEDULER)` / `ReleaseResource(RES_SCHEDULER)`，它只挡任务级抢占，不挡任何硬件中断。
> 2. **`SuspendOSInterrupts()` 和 `SuspendAllInterrupts()` 不仅关中断，在挂起期间同样会阻塞 OS 调度点、禁止任务抢占**；且在挂起窗口内，**严禁调用除嵌套 `Suspend/Resume` 之外的任何其他 OS 系统服务**（如 `ActivateTask`、`GetResource` 等）！

### 4. Alarm / Counter 与“没有自由的 `main`”

- **Counter & Alarm**：`Counter` 是计数器（常由硬件定时器 Tick 驱动），`Alarm` 绑定到某个 `Counter` 上设定到期值与周期。**OSEK 2.2.3** 标准规定 Alarm 到期动作三选一：**① `ActivateTask`（激活任务）** / **② `SetEvent`（设置事件）** / **③ `AlarmCallback`（直接调用回调函数）**；而 **AUTOSAR OS** 在此基础上新增了第 4 种动作：**④ `IncrementCounter`（级联驱动另一个软件 Counter）**（这正是 [时间片轮询](../../1-L1基础/裸机与状态机编程/02-时间片轮询.md) 的标准化形态）。
- **控制权反转**：OSEK 程序从 `main()` 里调完硬件底层初始化后一脚踏入 **`StartOS(AppMode)`**，从此永不返回（除非致命故障进 `ShutdownOS()`）——**没有 `main()` 里的 `while(1)` 大循环，调度器接管一切**！

---

## 三、OSEK OS vs FreeRTOS 深度对比与选型红线

| 对比维度 | OSEK / AUTOSAR OS | FreeRTOS |
| --- | --- | --- |
| **对象创建方式** | 编译期 OIL / ARXML 静态声明，运行期禁止动态创建 | 运行时 `xTaskCreate()` 动态创建（也支持 `xTaskCreateStatic`） |
| **同级任务调度** | 固定优先级抢占，**严格 FIFO 排队，无时间片轮转**（OSEK §4.6） | 固定优先级抢占 + 可选同优先级时间片轮转（`configUSE_TIME_SLICING`） |
| **互斥与防死锁** | `Resource` 立即天花板协议（**既防反转又防死锁**） | `Mutex` 优先级继承（只防反转，**不防死锁**） |
| **时间触发原语** | `Alarm` / `Counter`（静态到期动作，AUTOSAR 扩展 `ScheduleTable`） | `vTaskDelay()` / `vTaskDelayUntil()` / 软件定时器 |
| **内存与认证成本** | **无堆、无碎片、可裁剪至几 KB RAM**，ISO 26262 / ASPICE 天然友好 | 默认带动态堆（`heap_1～heap_5`），功能安全认证需 SafeRTOS 商业包装 |
| **API 调用风格** | 静态句柄/ID + `StatusType` 返回码（`E_OK` / `E_OS_LIMIT` 等） | 动态句柄 + `BaseType_t`（`pdPASS` / `pdFAIL`） |

> 本目录聚焦内核原理与标准本质；关于“在具体 AUTOSAR 工具链里怎么配 Task / Alarm / Hook”，请配套阅读 [07-AUTOSAR架构/系统服务栈/Os](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/Os/README.md)。

> [!WARNING]
> **从裸机 / FreeRTOS 切换过来的两大致命思维惯性**：
> 1. **绝对不要在基本任务结尾写 `return;`**！基本任务的函数体跑到底部如果直接返回，堆栈指针与任务状态机直接错乱（现代内核通常立刻捕获 `E_OS_MISSINGEND` 跳入 `ErrorHook` 或直接跑飞）。所有基本任务必须以 **`TerminateTask()`** 或 **`ChainTask(NextTask)`** 作为唯一合法出口。
> 2. **绝不要依赖“同优先级任务会均分 CPU”**：如果你把两个任务都配成优先级 `5`，先就绪的任务只要不结束不挂起，第二个任务**永远也轮不到跑**——OSEK 规范刻意去掉了时间片轮转以确保确定性。

---

## 四、四步渐进式实战代码（从踩坑到规范级 OSEK 任务编写）

按“**① 三大典型反面写法 → ② 扩展任务标准事件循环 → ③ 四层临界区选型实战 → ④ 规范周期基本任务 + `ErrorHook`**”四步递进：

```c
#include "Os.h"

/* ============================================================================
 * 第 1 步（反面教材）：基本任务直接 return + 漏释放 Resource + 错调 WaitEvent
 * ============================================================================ */
TASK(Bad_BasicTask_10ms)
{
    (void)GetResource(Res_CanBuf);
    if (!CanHw_IsReady()) {
        /* 漏洞 1：提前 return 漏掉 ReleaseResource，且基本任务结尾禁止 return（触发 E_OS_MISSINGEND）！ */
        return;
    }

    /* 漏洞 2：基本任务（BCC1/BCC2）没有 Waiting 态，调用 WaitEvent 直接返回 E_OS_ACCESS！ */
    (void)WaitEvent(EV_RX_DONE);

    (void)ReleaseResource(Res_CanBuf);
    /* 缺失 TerminateTask()！ */
}

/* ============================================================================
 * 第 2 步（扩展任务标准骨架）：ECC1/ECC2 下的“取、清、干、睡”事件驱动循环
 * ============================================================================ */
TASK(Safe_ExtendedTask_Diag)
{
    EventMaskType activeEvents = 0u;

    /* 扩展任务常驻循环，从不 TerminateTask()，由内核在 WaitEvent 处挂起保留独立栈 */
    for (;;) {
        /* 1. 睡：若 Mask 中所有位均未置位，任务进入 Waiting 态让出 CPU */
        (void)WaitEvent(EV_DIAG_REQ | EV_DIAG_TIMEOUT);

        /* 2. 取：读出当前被置位的所有事件位 */
        (void)GetEvent(Safe_ExtendedTask_Diag, &activeEvents);

        /* 3. 清：必须先清除已读取的事件位，再去处理业务！防止处理途中新到达的同位事件被误清丢失 */
        (void)ClearEvent(activeEvents);

        /* 4. 干：按位分发处理，慢活避免长时间持锁 */
        if ((activeEvents & EV_DIAG_REQ) != 0u) {
            Diag_ProcessRequest();
        }
        if ((activeEvents & EV_DIAG_TIMEOUT) != 0u) {
            Diag_HandleSessionTimeout();
        }
    }
}

/* ============================================================================
 * 第 3 步（三层临界区精选题实战）：按对手精准选型，不乱关全局中断
 * ============================================================================ */
void Safe_CriticalSection_Showcase(void)
{
    /* 场景 A：任务间共享 CAN 缓存 -> 用标准资源 IPCP 天花板（只挡关联竞争者，防反转+防死锁） */
    if (GetResource(Res_CanBuf) == E_OK) {
        CanBuf_UpdateTxFrame();
        (void)ReleaseResource(Res_CanBuf);
    }

    /* 场景 B：调用短小的非重入库函数，仅需防任务切换但绝不挡中断 -> 用 RES_SCHEDULER（STANDARD 资源） */
    if (GetResource(RES_SCHEDULER) == E_OK) {
        LegacyStr_CopyFast();
        (void)ReleaseResource(RES_SCHEDULER);
    }

    /* 场景 C：与 Cat2 ISR 共享极短指针/队列 -> 用 SuspendOSInterrupts（挡 Cat2 并阻止任务抢占，Cat1 照常跑） */
    SuspendOSInterrupts();
    SharedRing_AdvanceTailPtr();  /* 严禁在此窗口内调 ActivateTask / GetResource 等 OS API！ */
    ResumeOSInterrupts();

    /* 场景 D：与 Cat1 裸中断共享极短计数 -> 用 SuspendAllInterrupts（挡 Cat1+Cat2+任务抢占） */
    SuspendAllInterrupts();
    PwmSafety_ClearFaultLatch();
    ResumeAllInterrupts();
}

/* ============================================================================
 * 第 4 步（完整基本任务工程模板 + ErrorHook 故障溯源）
 * ============================================================================ */
TASK(Safe_BasicTask_10ms)
{
    CanFrameType rxFrame;

    /* 无参数、无返回值；严格成对保护共享数据 */
    if (GetResource(Res_CanBuf) == E_OK) {
        CanIf_ReadRxData(&rxFrame);
        (void)ReleaseResource(Res_CanBuf);
    }

    App_ControlStep10ms(&rxFrame);

    /* 唯一合法出口：结束当前实例并触发重调度（若想紧接着切给后续基本任务，可改用 ChainTask(NextTask)） */
    (void)TerminateTask();
}

/* 捕获 E_OS_LIMIT / E_OS_RESOURCE / E_OS_CALLEVEL 等运行时违例 */
void ErrorHook(StatusType Error)
{
    OSServiceIdType serviceId = OSErrorGetServiceId();
    Diag_RecordOsFault(serviceId, Error);
}
```

---

## 五、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与故障现象 | 工程避坑对策 |
| --- | --- | --- |
| **1. 基本任务用 `return` 替代 `TerminateTask()`** | 任务跑完一轮后系统跑飞或触发 `E_OS_MISSINGEND` 进 `ErrorHook` | 任务末尾必须用 `TerminateTask()` 或 `ChainTask()` 结束；打开静态/编译器检查 |
| **2. 在基本任务里调 `WaitEvent()`** | 运行立即返回 `E_OS_ACCESS` 且从不等待 | `BCC1`/`BCC2` 基本任务没有 `Waiting` 态；有阻塞需求须改配扩展任务（`ECC1`/`ECC2`） |
| **3. 早退漏调 `ReleaseResource()`** | 高优先级任务随机被低优先级卡住数百微秒甚至几毫秒 | 资源作用域严守单一出口或成对宏包裹，并用静态分析检查配对 |
| **4. 连续两次 `ActivateTask()` 却只跑了一次** | 报 `E_OS_LIMIT` 后请求被丢弃 | `BCC1` 每任务最多 `1` 个激活请求；需要排队须升级到 `BCC2`/`ECC2` 并配大 `OsTaskActivation` |
| **5. 在 ISR 里调用任务级 API（如 `TerminateTask`）** | 系统返回 `E_OS_CALLEVEL` 报错 | OSEK 对各 API 的调用上下文（Task / Cat1 / Cat2 / Hook）有严格矩阵；Cat2 只能用许可集（如 `SetEvent`、`ActivateTask`） |
| **6. 手改任务优先级后忘记重算天花板** | 加了 `GetResource` 共享数据依然出现偶发撕裂或反转 | 资源天花板必须 `>=` 所有访问该资源的任务最高优先级；一律由配置工具自动生成 |

> [!CAUTION]
> **事件消费与资源释放的两条高压红线**：
> 1. **扩展任务必须坚持“先 `GetEvent`、紧接着 `ClearEvent`、最后处理业务”**：如果把 `ClearEvent` 放到业务处理完之后才清，处理期间 ISR 新置位的同一事件 bit 会被误清掉，导致静默丢帧/丢响应！
> 2. **严禁在持有 `Resource` 或调用 `SuspendOSInterrupts()` / `SuspendAllInterrupts()` 期间调用任何阻塞 API（如 `WaitEvent`）或提前 `return` 漏释放**，否则轻则立即报 `E_OS_RESOURCE` / `E_OS_CALLEVEL`，重则全系统优先级被压死、看门狗复位。

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：OSEK OS 为什么禁止动态创建任务，且刻意砍掉同优先级时间片轮转？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **禁止动态创建的三大原因**：① **确定性**：任务、栈与资源全部在 OIL/ARXML 中静态声明，系统最坏响应时间（WCRT）可在开发期通过数学公式精确证明；② **零堆碎片**：省去 `malloc/free` 与堆内存碎片风险，几 KB RAM 就能精确分配；③ **认证友好**：对象数量和行为边界完全闭合，极易满足 ISO 26262 功能安全审计。
2. **砍掉同优先级时间片轮转（OSEK §4.6）**：时间片切换会引入非必要的上下文切换抖动与不可预测的缓存破坏，在硬实时车控场景下应通过合理拉开任务优先级梯度并严格 FIFO 执行来确保最坏周期确定性。

</details>

**Q2：OSEK 的立即优先级天花板协议（IPCP）是如何一举同时防止“优先级反转”和“死锁”的？**

<details>
<summary>点击展开参考答案与解析</summary>

- **防优先级反转**：编译期把资源天花板静态设为“所有潜在访问者的最高优先级”。任务拿到资源的瞬间优先级直接顶到天花板，任何可能参与反转的中优先级第三方都抢占不进来，临界区瞬间跑完释放。
- **防死锁**：死锁成立需要多方各自拿着一把锁去互等；但在单核 OSEK 下，先拿到第一把资源的任务优先级已直接升到天花板，再加上规范强制**持资源期间禁止调用 `WaitEvent` 等阻塞服务、嵌套必须严格 LIFO 释放**，其他共享这批资源的任务根本调度不上 CPU，循环等待图在结构上无法形成。

</details>

**Q3：基本任务（Basic Task）与扩展任务（Extended Task）有什么核心差异？`BCC1/BCC2/ECC1/ECC2` 怎么理解？**

<details>
<summary>点击展开参考答案与解析</summary>

- **任务差异**：基本任务无 `Waiting` 态，跑完就调用 `TerminateTask()` 退出，多个基本任务可静态共享同一块栈省 RAM；扩展任务可调用 `WaitEvent()` 挂起进入 `Waiting` 态等待事件位，挂起时现场必须完整保存在内存中，故必须分配独立私有栈（且仅允许 1 次激活）。
- **一致性类别（Conformance Class）**：`B/E` 代表是否支持扩展任务与事件（`BCC1/BCC2` 为 `0` 事件）；`1/2` 代表调度排队复杂度（`1` = 每优先级仅 `1` 个任务且基本任务最多 `1` 次激活；`2` = 允许同优先级多任务 FIFO 排队及基本任务多次激活排队）。

</details>

**Q4：`SuspendOSInterrupts()`、`SuspendAllInterrupts()` 和 `GetResource(RES_SCHEDULER)` 在阻挡范围上有何本质区别？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`RES_SCHEDULER`**：系统预置的 **`STANDARD` 标准资源（并非 `INTERNAL` 内部资源）**，天花板等于系统最高任务优先级；`GetResource(RES_SCHEDULER)` **仅阻止一切任务级抢占，Category 1 与 Category 2 硬件中断均照常响应**。
- **`SuspendOSInterrupts()`**：关闭 OS 托管的 Category 2 中断（含 Tick），**同时在挂起窗口期间阻塞调度点、禁止任务抢占**；但 Category 1 裸中断不受影响。
- **`SuspendAllInterrupts()`**：关闭所有可屏蔽硬件中断（Cat1 + Cat2），**同时阻塞调度点、禁止任务抢占**。注意在后两者的关中断窗口内，禁止调用其他 OS 系统服务。

</details>

**Q5：OSEK COM 和 OSEK NM 分别管什么？和 OSEK OS 怎么协同？**

<details>
<summary>点击展开参考答案与解析</summary>

三者共同组成 OSEK/VDX 汽车电子标准族：**OSEK OS** 负责单核任务调度、事件/资源同步与 Alarm/Counter 定时；**OSEK COM** 提供统一的消息通信抽象（涵盖同 ECU 任务间与跨 ECU 总线信号打包传输）；**OSEK NM** 定义网络节点间的协同睡眠与唤醒状态机（保证整车总线同步醒来或共同入睡）。在后续 AUTOSAR CP 体系中，它们分别演进为 AUTOSAR OS、COM/RTE 与 Nm/ComM 模块。

</details>

---

## 七、延伸

- [02-AUTOSAR-OS扩展](02-AUTOSAR-OS扩展.md)：下一代怎么在 OSEK 之上加多核与分区；
- [任务与调度（07区配置篇）](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/Os/01-任务与调度.md)：同样的概念，换到集成工具里怎么落地配置；
- [事件与资源（07区配置篇）](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/Os/02-事件与资源.md)：Event/Resource 的 ECU 配置实操；
- [FreeRTOS](../FreeRTOS/README.md)：开源世界的镜像，对照着看静态与动态两种哲学；
- [调度模型（通用原理）](../../1-L1基础/RTOS通用原理/任务调度原理/README.md)：抢占调度与响应时间分析的通用理论。
