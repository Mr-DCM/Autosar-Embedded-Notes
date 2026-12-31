# 05-多核OS

> 一句话定位：多核 OS 的核心只有三件事——核各自跑一份调度器（任务静态绑定不迁移）、核间互斥换 SpinLock（短平快）、跨核数据走 IOC（OS 内建的基于共享缓冲拷贝与互斥保护的跨核通信通道）。
> 等级：L2→L3 ｜ 前置：[01-任务与调度](01-OS-任务与调度.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多工程师刚上多核（如三核 Aurix TC377）时，脑海里会默认“有一个超级大 OS 统管 Core0～Core2，哪个核闲了就把任务挪过去跑”。**在 AUTOSAR CP 里这是彻底的错觉！**
> 真实的多核 OS 是**“每核一套独立王国（独立调度器 + 就绪队列）+ 一座共享邮局（IOC）+ 几把跨核门锁（Spinlock）”**——任务生在哪个 `OsApplication`/核、死在哪个核，**运行期绝对不迁移**；单核靠抬高优先级抢占（`GetResource`）就能保护共享区，多核由于对方核不看你的优先级，必须换成忙等自旋锁或 OS 内建的值拷贝跨核通道。

---

## 一、先建硬件与调度直觉：为什么 AUTOSAR 多核禁止“任务迁移”，并强制 OS-Application 隔离？

在桌面操作系统（Linux/Windows）里，调度器会把空闲任务动态迁移到负载低的 CPU 核心上，追求平均吞吐量；但在满足 ISO 26262 功能安全与硬实时约束的车规控制器中，**确定性（Predictability）与免干扰（Freedom from Interference）压倒一切**：

1. **WCET 可分析性与缓存亲和性**：如果任务会在 Core0、Core1、Core2 之间跳来跳去，它的栈指针、私有 MPU 权限表、局部 Cache 热数据都必须跨核搬运，最坏执行时间（WCET）根本无法静态计算。因此 AUTOSAR OS 明确规定：**任务在配置期通过 `OsApplication → OsApplicationCoreRef` 静态绑定到物理核，运行期无负载均衡、无迁移**。
2. **OS-Application 隔离边界（安全与权限防火墙）**：
   - 每个物理核上可以挂载多个 `OsApplication`（例如 Core1 上同时运行 `OsApp_QM` 非受信应用与 `OsApp_ASIL_D` 受信应用）；
   - 每个 `OsApplication` 独立拥有自己的 Task、ISR、Alarm、Counter、ScheduleTable 集合以及独立的 **MPU 内存保护分区（Trusted vs Non-Trusted）**；
   - 哪怕一个 Task 只是想跨 `OsApplication` 激活另一个 Task（或访问对方的 Alarm/Counter），也必须在配置中显式勾选 **`OsTaskAccessingApplication`** 授权，否则内核直接拒绝并返回 `E_OS_ACCESS`！此外，当某个 Non-Trusted `OsApplication` 发生内存越界或异常时，OS 可通过 `TerminateApplication()` 单独重启/关闭该隔离分区而不拖垮同核其他安全应用或其他核心。

从单核切换到多核后，有**四条单核直觉会当场翻车**：

| 单核惯性直觉 | 多核真实硬件/OS 行为 | 典型翻车后果 | 正确多核替代方案 |
|---|---|---|---|
| **“全局最高优先级任务一定先跑”** | 每核维护独立优先级空间与就绪队列，Core0 的高优任务和 Core1 的低优任务**物理并行** | 误以为高优任务跑完低优才会读共享数据，产生竞态 | 不靠优先级赌序，必须用 **Spinlock / IOC** 同步 |
| **“用 `GetResource` 就能保护共享区”** | `GetResource` 只抬高**本核**调度天花板，管不到隔壁核同时从总线上读写同一变量 | 另一核照常并发读写，直接出现数据撕裂 | 跨核共享互斥必须换 **Spinlock** |
| **“关中断（`SuspendAllInterrupts`）就万事大吉”** | 关中断只能压住**本核**的中断与抢占，对隔壁核的执行流与中断毫无约束力 | 本核关了中断以为独占，隔壁核 ISR 照样在改数据 | 本核锁方法选 `LOCK_CAT2_INTERRUPTS` **叠加**跨核 Spinlock |
| **“定义个 `volatile` 全局变量跨核直接读写”** | 多核间若无缓存一致性（或无总线原子锁定），读到旧 Cache 行或结构体跨字撕裂 | 偶发“新旧值拼在一起”的幽灵故障，几天复现一次 | 裸 BSW 用 **IOC / Spinlock**；SWC 端口交由 RTE 自动生成 **IOC** |

---

## 二、撕开多核启动黑盒：Core0 主导与 Core0～Core2 全局同步屏障

上电复位时，车规多核芯片并不是所有核心一起乱哄哄跑进 `main()`——通常由**主核 Core0** 率先复位运行，负责早期时钟/内存初始化并依次唤醒从核（以双核为例的典型时序见下图，三核芯片如 TC377 则由 Core0 连续唤醒 Core1 与 Core2）：

![多核启动序列（以双核为例，Core0 为主核）](../_assets/svg/系统服务栈-Os-05-多核OS-01.svg)

在三核（Core0～Core2）等典型 AUTOSAR 多核架构下，启动过程严格依赖**“硬件唤醒 → OS 内建双屏障 → BSW 就绪握手”**四重同步：

1. **硬件复位与早期初始化（Core0 主导）**：仅 Core0 入口率先运行 `EcuM_Init()`，完成时钟、PLL、基础共享 RAM 与内存映射；此时 Core1 / Core2 仍处于复位等待状态。
2. **唤醒从核（`StartCore`）**：Core0 在调用 `StartOS()` **之前**，依次调用 `StartCore(OS_CORE_ID_1, &status)`、`StartCore(OS_CORE_ID_2, &status)` 释放从核。从核进入各自的 `main()`，完成本核栈与早期初始化后，各核分别调用 `StartOS(...)`（按 `[SWS_Os_00608]`，从核通常传入 `DONOTCARE` 或与主核一致的 `AppMode`）。
3. **OS 内建第一道同步屏障（`[SWS_Os_00580]`）**：最先到达 `StartOS()` 的核必须原地等待，**直到 Core0～Core2 所有已启动的核全部进入 `StartOS()`**，OS 才同时放行所有核进入各自配置的 `StartupHook()`。
4. **OS 内建第二道同步屏障（`[SWS_Os_00579]`）**：所有核执行完各自 `StartupHook()` 后再次在屏障处对齐；**全部到达后，各核才同步放开本核任务调度器**，开始运行各自的 `EcuM_StartupTwo` / Init Task。

| 启动阶段 | 同步点 / 屏障位置 | 由谁保证同步 | 典型防坑注意事项 |
|---|---|---|---|
| **阶段 1：`StartOS()` 之前** | Core0 初始化共享硬件/外设 → `StartCore()` | **集成者手写顺序保证** | 切忌 Core0 还没初始化好共享外设/时钟就过早 `StartCore()`，导致从核抢跑踩空 |
| **阶段 2：`StartOS()` 入口屏障** | 全局 `StartupHook` 执行前（`[SWS_Os_00580]`） | **AUTOSAR OS 内建** | 从核 `StartOS()` 若传错冲突的 `AppMode`（未用 `DONOTCARE` 对齐）会直接启动挂死 |
| **阶段 3：`StartupHook` 出口屏障** | 各核任务调度放开前（`[SWS_Os_00579]`） | **AUTOSAR OS 内建** | `StartupHook` 中严禁做依赖其他核调度任务已运行的阻塞等待，否则卡死屏障 |
| **阶段 4：`StartOS()` 之后** | `EcuM_StartupTwo` 多核 BSW 就绪（含 `SchM_Init`/`Rte_Start`） | **集成者核间握手标志** | 从核上的 BSW/SWC 必须通过核间 Ready 握手等待 Core0 主核 BSW（如 Com/NvM/Dem）就绪 |

---

## 三、核间互斥与跨核通信：Spinlock 铁律、IOC 通道与 X-Signal 转发

跨核协作只需要记住两条路：**保独占短锁用 `Spinlock`，跨隔离/跨核传数据用 `IOC`**。

### 1. 核间互斥：Spinlock 的四条铁律

- **原理**：`GetSpinlock(SpinlockId)` 底层基于硬件原子操作（如 TriCore `CMPSWAP.W` / ARM `LDREX/STREX`）尝试抢占锁标记；空闲则拿下继续跑，被其他核占用则**原地忙等（自旋空转消耗 CPU）**直到持有核调 `ReleaseSpinlock()`。
- **铁律 ①（绝对禁止阻塞/调度 API）**：SWS 硬性规定：**持 Spinlock 期间严禁调用 `TerminateTask`、`ChainTask`、`WaitEvent`、`Schedule` 等任何调度/阻塞类 OS API**。试想 Core1 在自旋死等你放锁，你却在持锁后挂起睡眠——两核立刻永久互殴死锁（合规内核会直接返回 `E_OS_SPINLOCK`）！锁区代码**必须控制在几十微秒级内**，先拷贝数据再出锁处理。
- **铁律 ②（锁定本核中断防重入 `OsSpinlockLockMethod`）**：若 Core0 的 Task 持锁期间被 Core0 自己的 Cat2 ISR 打断，且该 ISR 也去抢同一把 Spinlock，就会发生**“同核自旋自锁死”**。因此 Spinlock 往往需配置锁方法（如 `LOCK_CAT2_INTERRUPTS` 或 `LOCK_ALL_INTERRUPTS`），在拿锁同时压住本核中断。
- **铁律 ③（嵌套 Spinlock 必须全局定序 `OsSpinlockSuccessor`）**：多把 Spinlock 嵌套获取时，全工程所有核必须严格按静态配置的单一拓扑顺序获取（如只能 `LockA → LockB`）。若 Core0 拿 `A→B`、Core1 拿 `B→A`，无需天花板协议救场，必发生跨核死锁（内核报错 `E_OS_NESTING_DEADLOCK`）。
- **铁律 ④（Spinlock 与 `Resource` 嵌套必须严格 LIFO）**：按 `[SWS_Os_00690]` / `[SWS_Os_00691]`，若在持有一把 Spinlock 内部又调用了核内 `GetResource()`（或反之），释放时**必须严格遵循后进先出（LIFO）顺序成对释放**，严禁交叉乱序释放（如 `GetSpinlock → GetResource → ReleaseSpinlock` 属于严重违规）。

### 2. 跨核与跨 OS-Application 数据通道：IOC

**IOC（Inter-OS-Application Communicator）** 是 AUTOSAR OS 内建的跨核/跨 `OsApplication`（跨越 MPU 内存保护边界）数据通道：

- **值拷贝语义（Copy-in / Copy-out）与自带保护**：发送方调用 `IocWrite` / `IocSend` 将数据拷贝进 OS 管理的共享内核缓冲或队列；接收方调用 `IocRead` / `IocReceive` 将数据从共享区拷贝到自身私有内存变量中——**OS 自动处理内部互斥与记忆体隔离，用户无需手写共享全局结构与 Spinlock**。
- **两套通信语义**：非队列（Unqueued，last-is-best 覆盖最新值）用 `IocWrite_<Id>` / `IocRead_<Id>`；队列（Queued，FIFO 逐条排队，支持 `1:1` 与 `N:1` 多发送方汇聚）用 `IocSend_<Id>` / `IocReceive_<Id>`。
- **一句分工铁律**：**裸 BSW / CDD 跨核传数优先直配 IOC；SWC 跨核端口则无需关心 IOC，RTE 生成器会自动把跨核 S/R 与 C/S 落成 IOC 调用**（详见 [RTE 目录](../06-RTE/README.md)）。

### 3. 跨核普通 OS API 怎么跑起来的？（以 X-Signal 核间中断为例）

很多同学好奇：我在 Core0 的任务里调用 `ActivateTask(Task_On_Core1)` 或 `SetEvent(...)`，为什么普通 OS API 也能直接激活隔壁核的任务？底层靠的是**无锁请求队列 + 硬件核间中断（如 Vector MICROSAR 的 X-Signal / TriCore `SRC_GPSR`）**：

![X-Signal跨核API转发与应答](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch15-6.svg)

> 图：X-Signal 通过无锁队列、SRC 核间中断与接收核 FunctionTable 查表转发普通 OS API，使 ActivateTask/SetEvent 等天然跨核可用（来源：[《AutoSAR CP开发学习资料》第15章](../../22-项目实战/03-AUTOSAR-CP项目手册/15-OS调度配置.md)）

### 4. 三种同步与通信机制选型速查表

| 对比维度 | 核内 `Resource` | 跨核 `Spinlock` | 跨核/跨区 `IOC` |
|---|---|---|---|
| **适用边界** | 仅限**同一物理核内**多任务/ISR | **跨核**短临界区互斥（如共享硬件寄存器/短结构） | **跨核或跨 `OsApplication`**（有 MPU 隔离时）传递数据 |
| **底层机制** | OSEK 优先级天花板（不忙等） | 硬件原子指令原地自旋（烧 CPU 忙等） | OS 托管的共享缓冲 + Copy-in/Copy-out 值拷贝（自带保护） |
| **阻塞/睡眠限制** | 持锁期间不允许调用等待/调度 API | **严禁**任何调度/阻塞类 OS API（`E_OS_SPINLOCK`） | 仅做拷贝读写，不长时占锁，接收端可轮询或配接收回调 |
| **是否穿透 MPU** | 否（同一隔离区内） | 需共享区域显式授权 | **是**（天生为跨越 Non-Trusted `OsApplication` 内存边界而设计） |
| **工程优先级** | 同核内保护首选 | 仅当数据无法通过 IOC 表达时才手写 | **跨核/跨分区传数绝对首选** |

---

## 四、四步渐进式实战代码（从核间死锁踩坑到 AUTOSAR 安全写法）

```c
#include "Os.h"

/* ============================================================================
 * 第 1 步（反面教材）：拿单核直觉写多核 + 持 Spinlock 调调度 API + 乱序嵌套
 * ============================================================================ */
void Bad_Core0_TaskBody(void)
{
    /* 坑 1：GetResource 对 Core1 完全无效！Core1 照样同时读写 g_SharedCanBuf */
    (void)GetResource(RES_SHARED_BUF);
    g_SharedCanBuf.speed = 120u;
    (void)ReleaseResource(RES_SHARED_BUF);

    /* 坑 2：持 Spinlock 期间调用 WaitEvent / TerminateTask，Core1 自旋等死、直接死锁！ */
    (void)GetSpinlock(SPINLOCK_A);
    (void)GetSpinlock(SPINLOCK_B);        /* 若 Core1 按 B→A 获取，立刻跨核 AB-BA 死锁！ */
    (void)WaitEvent(EV_CAN_TX_DONE);      /* 违规！触发 E_OS_SPINLOCK */
    (void)ReleaseSpinlock(SPINLOCK_A);    /* 坑 3：未按 LIFO 释放且中途已睡眠 */
    (void)ReleaseSpinlock(SPINLOCK_B);
}

/* ============================================================================
 * 第 2 步（Spinlock 安全写法）：全局序 + 压本核中断 + 几十微秒内快进快出 + LIFO
 * ============================================================================ */
void Safe_Spinlock_Update(const CanDiagSnapshot_t *src)
{
    CanDiagSnapshot_t localCopy;

    /* 若需混合 Resource，严格遵守先外后内、先内后外 LIFO 对称释放 */
    if (E_OK == GetSpinlock(SPINLOCK_A))  /* 配置 OsSpinlockLockMethod = LOCK_CAT2_INTERRUPTS */
    {
        if (E_OK == GetSpinlock(SPINLOCK_B)) /* 按全局 OsSpinlockSuccessor 规定：必须 A→B */
        {
            localCopy = *src;             /* 临界区内只做极短内存拷贝（数微秒内完成！） */
            g_SharedSnapshot = localCopy;
            (void)ReleaseSpinlock(SPINLOCK_B); /* 严格 LIFO：先释 B */
        }
        (void)ReleaseSpinlock(SPINLOCK_A);     /* 再释 A */
    }
    /* 出锁后，再执行耗时校验或调用 SetEvent/ActivateTask 等 OS 服务！ */
    (void)SetEvent(Task_Core1_Worker, EV_SNAPSHOT_READY);
}

/* ============================================================================
 * 第 3 步（Core0～Core2 三核启动顺序与握手同步）：主核唤醒 + 双屏障 + BSW 就绪门
 * ============================================================================ */
void Core0_Main_Startup(void)
{
    StatusType st;
    EcuM_Init();                          /* ① Core0 先初始化时钟、共享 RAM 与基础驱动 */

    StartCore(OS_CORE_ID_1, &st);         /* ② 在 StartOS() 之前释放从核 Core1/Core2 */
    StartCore(OS_CORE_ID_2, &st);

    StartOS(OSDEFAULTAPPMODE);            /* ③ 进入 StartOS 内建双屏障：[SWS_Os_00580] & [SWS_Os_00579] */
}

void Core1_And_Core2_Main_Startup(void)
{
    /* 从核仅做本核私有栈/局部初始化，不碰未就绪的共享外设 */
    StartOS(DONOTCARE);                   /* [SWS_Os_00608] 传入 DONOTCARE 与主核 AppMode 对齐 */
}

TASK(Task_Core1_Init)
{
    /* ④ StartOS 放开调度后：等待 Core0 的 EcuM_StartupTwo 完成共享 BSW（Com/NvM/Dem）就绪 */
    while (FALSE == Bsw_IsCore0StartupTwoReady()) {
        /* 或等待 Core0 跨核发送 SetEvent 唤醒 */
    }
    /* 确认握手就绪后，启动 Core1 本地应用调度 */
    (void)TerminateTask();
}

/* ============================================================================
 * 第 4 步（AUTOSAR 隔离与 IOC 终极解）：跨 OS-Application/跨核直接用值拷贝 IOC
 * ============================================================================ */
void Core0_SendMotorData_ViaIoc(uint16 rpm, uint8 status)
{
    /* 无需 Spinlock，也无需穿透 MPU 授权写对方全局变量；OS 内部自动 Copy-in 并保原子一致 */
    (void)IocWrite_IocMotorSpeed(rpm);    /* Unqueued：last-is-best 覆盖最新转速 */
    if (IOC_E_LIMIT == IocSend_IocFaultEvent(status)) {
        /* Queued：队列满时显式记录溢出计数，避免静默丢事件 */
        App_RecordIocOverflow();
    }
}
```

> [!WARNING]
> **四条高危多核编码红线**：
> 1. **持 Spinlock 绝对禁止嵌套阻塞/调度 API**，并且锁内代码执行时间务必控制在几十微秒级（自旋等待烧的是对端核宝贵的 CPU 时间）；
> 2. **跨核/跨 `OsApplication` 激活或发事件，必须配置 `OsTaskAccessingApplication`**，否则跨核 `ActivateTask` / `SetEvent` 返回 `E_OS_ACCESS` 静默失败；
> 3. **禁止在 `StartupHook` 里跨核等待其他 Task**：此时第二道同步屏障 `[SWS_Os_00579]` 尚未放行，没有任何核开启任务调度，等待必死锁；
> 4. **尽量减少高频小信号的跨核交互**：把数据生产者与高频消费者尽量划入同一个核，跨核只留必要的低频汇总结果或模式信号。

---

## 五、配置层关键参数速查表

| 配置项 | 含义与作用 | 典型配置值 | 易错点 |
|---|---|---|---|
| `OsApplication → CoreAssignment` | 将 `OsApplication`（及所属任务/中断）静态绑核 | Com 栈 → Core0，控制算法 → Core1，安全监控 → Core2 | 上线后想临时“挪核均衡负载”=牵动分区/IOC/MPU 的系统级大改 |
| `OsApplication → OsTrusted` | 标记受信/非受信隔离分区（MPU 防护边界） | BSW 多为 `TRUE`；不同 ASIL 应用按需隔离 | Non-Trusted 分区跨区写变量未走 IOC，直接触发 MPU Trap |
| `OsTaskAccessingApplication` | 显式授权哪些外部 `OsApplication` 有权访问该 Task/Event | 允许跨核唤醒源所属的 `OsApplication` | 忘记勾选导致跨核 `ActivateTask` / `SetEvent` 报 `E_OS_ACCESS` |
| `OsSpinlock` | 定义跨核忙等自旋锁实例 | 仅给真正无法通过 IOC 替代的跨核共享区配锁 | 锁粒度过大（多个无关模块共用一把锁），引起跨核长时自旋排队 |
| `OsSpinlockLockMethod` | 持锁时压制本核中断/调度的范围 | `LOCK_CAT2_INTERRUPTS`（最常用）或 `LOCK_ALL_INTERRUPTS` | 配成 `LOCK_NOTHING`：持锁期间本核中断重入抢同一把锁，当场自锁死 |
| `OsSpinlockSuccessor` | 全局允许嵌套获取下一把锁的线性拓扑顺序 | 严格单向线性链（如 `LockA → LockB`） | 两核反序申请两把锁，引发跨核互等死锁（`E_OS_NESTING_DEADLOCK`） |
| `OsIocCommunication` | 定义 IOC 通道两端、语义（Queued/Unqueued）与队列深度 | 队列深度 `1～4`（按最坏突发配） | Queued 通道溢出后返回 `IOC_E_LIMIT`，应用层未检查导致丢事件 |
| `StartCore` 与 `StartOS` 参数 | 从核释放时机与 `AppMode` 参数一致性 | `StartOS()` 前调用 `StartCore()`；从核 `StartOS(DONOTCARE)` | 从核未传 `DONOTCARE` 且与主核 `AppMode` 不匹配（`[SWS_Os_00608]`），卡在屏障 1 |

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 持 Spinlock 调调度 API** | 锁内调用 `WaitEvent`/`TerminateTask`/`Schedule`，返回 `E_OS_SPINLOCK` 或对端核自旋饿死 | 锁内只做纯粹的数据拷贝或标志翻转，先释放锁再调任何 OS API |
| **2. Spinlock 与 Resource 交叉释放** | 获取顺序 `Spinlock → Resource`，释放时先放 `Spinlock` 再放 `Resource`，违反 `[SWS_Os_00690]` | 严格遵循 LIFO 成对嵌套释放原则，通过静态分析/OS Extended Status 拦截 |
| **3. 多把 Spinlock 反序获取** | Core0 拿 `A→B`、Core1 拿 `B→A`，低概率高并发下整车死机、看门狗复位 | 在架构层制定全局锁序号表并在 `OsSpinlockSuccessor` 强制约束 |
| **4. 从核启动抢跑或卡在屏障** | `StartCore` 过早导致从核访问未初始化共享外设；或从核 `StartOS` 参数与主核冲突 | Core0 完成早期共享硬件后才 `StartCore`；从核传 `DONOTCARE`；BSW 用握手门等待 `EcuM_StartupTwo` |
| **5. 跨核访问漏配 `OsTaskAccessingApplication`** | 跨核调用 `ActivateTask`/`SetEvent` 始终不生效，任务像睡死了一样 | 开启 OS `Extended Status` 抓 `E_OS_ACCESS` 返回值，补齐跨核访问授权清单 |
| **6. 裸写 `volatile` 跨核共享结构** | 认为加了 `volatile` 就线程安全，结果出现新旧字段撕裂或 Core 间 Cache 不一致 | 跨核共享数据一律走 IOC（自带保护与拷贝），或置于非缓存区配合 Spinlock |

> [!CAUTION]
> **多核域控/三核 TC377 线上排障指南**：
> 遇到“多核偶发死机 / WdgM 超时复位 / 跨核数据不同步”时，按三步收网：**① 开启 OS `Extended Status` 检查返回值**，第一时间抓取是否出现 `E_OS_SPINLOCK`、`E_OS_NESTING_DEADLOCK` 或 `E_OS_ACCESS`；**② 用 trace（如 Lauterbach / Gliwa T1）量 Spinlock 峰值自旋等待时间与 IOC 队列水位**，看是否存在百微秒级以上锁等待；**③ 核查 TriCore `SRC_GPSR` 核间中断路由与 `STM` 定时器基准**，确认分核中断负载均衡且未发生核间中断丢失。

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：AUTOSAR 多核 OS 为什么不允许任务在运行时动态迁移到空闲核？**

<details>
<summary>点击展开参考答案与解析</summary>

为了换取**硬实时确定性与功能安全可分析性**。如果允许任务在运行期跨核迁移，任务的私有栈、MPU 内存保护分区（`OsApplication` 边界）、缓存亲和性以及跨核调度关系都会变得不可预测，导致最坏执行时间（WCET）无法闭合分析，同时也会打破 ASIL 等级间的免干扰隔离（FFI）。因此 AUTOSAR OS 规定任务在配置期静态绑定到特定 `OsApplication` 与物理核，分核失衡必须通过架构调整重新拆解分配任务解决。

</details>

**Q2：Spinlock 和单核 `Resource` 的本质区别是什么？为什么持 Spinlock 期间严禁调用 `TerminateTask` / `WaitEvent`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **本质区别**：`Resource` 基于 OSEK 优先级天花板协议（PCP），仅对**本核**有效，不忙等（把本核当前优先级抬高到共用者最高级，杜绝第三方抢占）；`Spinlock` 是**跨核**硬件原子锁，由于其他核不受本核优先级调度控制，等待核只能原地**自旋忙等**烧 CPU，直到持有核释放。
2. **禁止调度/阻塞 API 的原因**：当核 A 持锁后如果调用 `WaitEvent` 睡眠或 `TerminateTask` 退出而未释放锁，正在另一颗核心（核 B）上原地自旋等待的线程就会无限空转烧死整个 CPU 核（死锁），且休眠核失去释放时机。因此 SWS 明确禁止持 Spinlock 期间调用任何调度/阻塞类 OS 服务（同时与 `Resource` 嵌套时按 `[SWS_Os_00690]`/`[SWS_Os_00691]` 必须严格 LIFO 释放）。

</details>

**Q3：多核启动时，Core0～Core2 是如何同步的？OS 内建了哪两道同步屏障，哪些地方还需要集成者自己握手？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **主核启动与唤醒**：上电后仅主核 Core0 先运行 `EcuM_Init()` 完成早期硬件与共享内存准备，随后在 `StartOS()` 前调用 `StartCore()` 释放 Core1/Core2 从核；各从核（传 `DONOTCARE` 对齐 `AppMode`，`[SWS_Os_00608]`）与 Core0 各自调用 `StartOS()`。
2. **OS 内建两道同步屏障**：
   - **屏障 1（`[SWS_Os_00580]`）**：在所有已启动核的全局 `StartupHook()` 执行前对齐，先到的核等待所有核都进入 `StartOS()`；
   - **屏障 2（`[SWS_Os_00579]`）**：在所有核执行完 `StartupHook()` 后、正式放开各核调度器之前再次对齐。
3. **需要集成者自己同步的两头**：① `StartOS()` **之前**，Core0 必须确保共享外设/时钟初始化完成后再调 `StartCore()` 防从核抢跑；② `StartOS()` **之后**，各核开启调度后需通过核间握手标志/事件等待 Core0 的 `EcuM_StartupTwo` 完成全局 BSW（如 Com/NvM/Dem）就绪，再放行从核业务。

</details>

**Q4：什么是 `OsApplication`？它在多核架构中起到什么作用？漏配 `OsTaskAccessingApplication` 会发生什么？**

<details>
<summary>点击展开参考答案与解析</summary>

`OsApplication` 是 AUTOSAR OS 中**将任务、ISR、Alarm、ScheduleTable 等对象打包管理并绑定到特定物理核的配置单元**，同时也是**功能安全隔离（Trusted vs Non-Trusted）与 MPU 内存保护的边界**——一个物理核上可以划分多个不同 ASIL 等级的 `OsApplication`，故障时可按分区独立终止/重启而不影响同核或异核其他应用。
当核 A 的某个 `OsApplication` 里的任务尝试跨核或跨分区激活核 B 某个 `OsApplication` 里的任务（`ActivateTask` / `SetEvent`）时，如果目标任务的配置中没有把发起方加入 `OsTaskAccessingApplication` 授权列表，OS 将直接拒绝操作并返回 `E_OS_ACCESS`。

</details>

**Q5：IOC 是什么？它与裸用 Spinlock + 全局变量、以及与 RTE 之间是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

**IOC（Inter-OS-Application Communicator）** 是 AUTOSAR OS 内建的跨核/跨 `OsApplication` 通信通道，采用**值拷贝（Copy-in / Copy-out）**方式跨越 MPU 内存隔离边界（支持 Unqueued `IocWrite`/`IocRead` 覆盖语义，以及 Queued `IocSend`/`IocReceive` 队列语义），内部自带互斥与一致性保护。
- **与手写 Spinlock 相比**：裸 BSW/CDD 跨核传数优先直接配 IOC，无需自己手写共享缓冲区和自旋锁，大大降低死锁与内存撕裂风险；
- **与 RTE 相比**：SWC 之间的跨核 S/R 端口或跨核 C/S 委托，均由 RTE 生成器在底层自动映射并生成 `Ioc*` 调用，应用层 SWC 代码完全无感。

</details>

---

## 八、延伸

- [01-任务与调度](01-OS-任务与调度.md)：每核内的调度基本盘
- [02-事件与资源](02-OS-事件与资源.md)：核内同步机制，跨核失效的边界
- [01-主从核启动](../../02-芯片与体系结构/04-TriCore与多核架构/09-多核-主从核启动.md)：硬件视角的核启动
- [03-核间通讯与共享资源](../../02-芯片与体系结构/04-TriCore与多核架构/11-多核-核间通讯与共享资源.md)：一致性、缓存与共享内存底层
- [RTE 目录](../06-RTE/README.md)：SWC 跨核通信如何落成 IOC
- 工程深入场景：域控制器把 SecOC/PduR 放 Core0、应用算法放 Core1，跨核经 IOC 传 PDU 镜像——排障时先看 SpinLock 峰值占用与 IOC 队列水位，再查分核中断负载均衡；Aurix TC377 还要叠加 STM 时钟与核间中断（`SRC_GPSR`）路由的平台细节。
