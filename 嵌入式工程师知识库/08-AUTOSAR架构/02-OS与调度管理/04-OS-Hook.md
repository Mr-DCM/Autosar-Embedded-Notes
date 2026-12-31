# 04-Hook

> 一句话定位：Hook 是 OS 留给集成者的"官方后门"——在 OSEK 五种标准 Hook（启动、停机、切入、切出、错误）基础上，AUTOSAR OS SC2～SC4 还引入了核心安全钩子 `ProtectionHook` 及 OS-Application 级钩子，它们都在受限 OS 上下文里跑，用错上下文就是自爆点。
> 等级：L2 ｜ 前置：[01-任务与调度](01-OS-任务与调度.md)

## 原理

### OSEK 五种标准 Hook 与 AUTOSAR `ProtectionHook` 一览

![OSEK 五种标准 Hook 与 AUTOSAR ProtectionHook 触发位置](../_assets/svg/系统服务栈-Os-04-Hook-01.svg)

| Hook | 所属规范与级别 | 触发时机 | 上下文 | 典型用途 |
|---|---|---|---|---|
| `StartupHook` | OSEK / AUTOSAR（全局 + 可选 OS-Application 级） | `StartOS` 内、**调度器启动前** | OS 启动上下文，中断未开 | 校验复位源、做 OS 管不到的极轻量初始化、启动性能计时 |
| `ShutdownHook` | OSEK / AUTOSAR（全局 + 可选 OS-Application 级） | `ShutdownOS` 内、**调度已停止** | OS 停机上下文 | 记录停机原因、转入 `EcuM_Shutdown` 终位断电/复位、最后一条日志 |
| `PreTaskHook` | OSEK / AUTOSAR | 每次切入任务**前** | 任务级上下文 | 切调试 GPIO、性能打点起点、任务进入 trace |
| `PostTaskHook` | OSEK / AUTOSAR | 每次切出任务**后** | 任务级上下文 | 性能打点终点、任务退出 trace、CPU 占用统计 |
| `ErrorHook` | OSEK / AUTOSAR（全局 + 可选 OS-Application 级） | 任一 OS 服务返回非 `E_OK` **时** | 与出错调用同一上下文 | 集中收口 OS 错误：取服务号/错误码、报 Det、计数 |
| **`ProtectionHook`** | **AUTOSAR OS SC2～SC4 核心安全钩子** | 发生时间保护（执行预算/到达间隔/锁超时）、内存保护违例或非法异常时 | OS 保护异常上下文 | 按 `FatalError` 返回 `ProtectionReturnType` 裁决处置（杀 Task/ISR、杀/重启 OS-Application 或 `PRO_SHUTDOWN`） |

> **OS-Application 级 Hook 补充（SC3/SC4 多分区）**：AUTOSAR OS 允许为每个 OS-Application 单独配置 `StartupHook_<App>`、`ShutdownHook_<App>` 与 `ErrorHook_<App>`，实现各分区故障与启停逻辑隔离；其中 `ProtectionHook` 始终为内核级全局安全钩子。

### 上下文限制：能调什么 API

Hook 不是任务，**不是所有 OS 服务都合法**，非法调用返回 `E_OS_CALLEVEL`（严格依据 `OSEK OS 2.2.3 §13.2.3.1` & `AUTOSAR_SWS_OS Table 7.7.3.2`）：

- **`StartupHook`**：**严禁调用 `ActivateTask()`**（在 `StartupHook` 中调用 `ActivateTask()` 违反上下文规范，直接返回 `E_OS_CALLEVEL`；启动自运行任务必须通过静态配置 **`OsTaskAutostart`** 实现）。仅允许极少数无调度副作用的服务（如 `GetActiveApplicationMode`、`ShutdownOS`、中断开关类等），不可等事件、不可依赖调度器；
- **`ShutdownHook`**：调度器已停，几乎只剩"无副作用"的查询与用户级停机收尾（如 `EcuM_Shutdown`），绝不可调任务/事件类 API；
- **`PreTaskHook` / `PostTaskHook`**：任务级上下文，多数查询类 API（如 `GetTaskID`、`GetTaskState`）可用；**禁止** `TerminateTask` / `ChainTask` / `WaitEvent` 等改变当前任务状态的调度破坏类调用；它们在每次任务切换都执行，必须**短、确定、无业务逻辑**；
- **`ErrorHook`**：与出错调用同上下文（可能是 ISR 级）——只做"取证"：`GetTaskID` / `OSErrorGetServiceId()` / `OSError_*` 宏，然后转发（Det/计数/置全局标志）。注：**OSEK OS 2.2.3 §11.1 与 AUTOSAR SWS_OS 明文禁止 OS 递归调用 `ErrorHook`**（即在 `ErrorHook` 执行期间若内部再次调 OS API 失败，内核会屏蔽二次进入 `ErrorHook`，不会因 `ErrorHook` 递归而爆栈）；但即便不会递归，在 `ErrorHook` 内重试出错调用或乱调受限 API 仍会静默吞掉二次错误并拖长关中断/错误上下文，绝不可取；
- **`ProtectionHook`（SC2～SC4）**：输入 `StatusType FatalError`（如 `E_OS_PROTECTION_TIME` / `E_OS_PROTECTION_MEMORY` / `E_OS_PROTECTION_LOCKED` / `E_OS_PROTECTION_ARRIVAL` / `E_OS_PROTECTION_EXCEPTION`），必须返回合法 `ProtectionReturnType`（`PRO_IGNORE` / `PRO_TERMINATETASKISR` / `PRO_TERMINATEAPPL` / `PRO_TERMINATEAPPL_RESTART` / `PRO_SHUTDOWN`）交给内核执行故障隔离。

> [!CAUTION]
> **Hook 上下文违例必踩的三个坑**：
> 1. **`StartupHook` 里严禁调 `ActivateTask()`**：该阶段调度器尚未启动，调用直接返回 `E_OS_CALLEVEL`，开机自启动任务必须配置静态 **`OsTaskAutostart`**；
> 2. **`PreTaskHook` / `PostTaskHook` 不可调改状态 API**：只能调 `GetTaskID()` 等只读查询；注意在无任务运行（Idle 空闲态）时调用 `GetTaskID` 返回的是 `INVALID_TASK`，使用前需判空/防越界；
> 3. **禁止在 `ErrorHook` 里阻塞或重试**：虽然规范屏蔽了 `ErrorHook` 递归调用，但重试出错 API 会静默吞掉二次错误并拉长内核错误处理窗口。

## 详解

**典型用法一：PreTask/PostTask 性能打点（调试期利器）**

```c
TASK(Task_10ms) { /* 业务 */ TerminateTask(); }

void PreTaskHook(void)
{
    Gpt_StartTimer(TIMER_PROFILE);          /* 或翻转调试 GPIO */
}

void PostTaskHook(void)
{
    /* 也可用 GetTaskID 关联到具体任务，记入 trace 缓冲 */
}
```

任务级切换每次都进 Hook，**发布版务必编译开关裁掉**（见易错点）。调试期用它画任务执行时间线（配逻辑分析仪抓 GPIO），比盯示波器猜高效得多。

**典型用法二：ErrorHook 集中报 Det**

```c
#include "Det.h"
void ErrorHook(StatusType Error)
{
    TaskType tid;
    (void)GetTaskID(&tid);                       /* 出错现场：哪个任务（ISR/Idle 下可能为 INVALID_TASK） */
    (void)Det_ReportError(OS_MODULE_ID, 0U,
        OSErrorGetServiceId(), (uint8)Error);    /* 哪个服务 + 错误码 */
    if ((uint8)Error < OS_ERR_MAX)
    {
        OsErrCount[(uint8)Error]++;              /* 供上位机/日志读，做越界保护 */
    }
}
```

OSErrorGetServiceId() 告诉你**哪个 API 出错**，参数级细节用 OSError_xxx_yyy 宏取——这两个宏是排障时唯一的"黑匣子"，调试器里在 ErrorHook 下断点，一次抓现行。

> [!TIP]
> **`ProtectionHook`（SC2～SC4）的故障隔离梯度与打点裁剪原则**：
> 功能安全项目里，`ProtectionHook` 应按危害等级分级返回——非核心任务超时/越界可返回 `PRO_TERMINATETASKISR` 杀掉故障体或 `PRO_TERMINATEAPPL_RESTART` 重启所属 OS-Application；关键安全分区或非法内存写穿无法收口时直接返回 `PRO_SHUTDOWN` 触发安全关机（切忌随手返回 `PRO_IGNORE`）。调试用的 `PreTaskHook` / `PostTaskHook` 建议统一包在 `#if (OS_PROFILE == STD_ON)` 下，量产版本整段剥离。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `OsStartupHook` | 启用 StartupHook | true | 误调 `ActivateTask`（报 `E_OS_CALLEVEL`）或塞入慢初始化 |
| `OsShutdownHook` | 启用 ShutdownHook | true | 里面调任务类 API 全部非法 |
| `OsPreTaskHook` / `OsPostTaskHook` | 启用任务切换钩子 | 调试期 true / 量产 false | 忘裁剪：每秒数千次切换全多跑钩子 |
| `OsErrorHook` | 启用错误钩子 | true | 钩子里重试出错调用（规范禁递归会静默吞掉二次错） |
| `OsProtectionHook` | 启用安全保护钩子（SC2～SC4） | 功能安全项目 true | 返回值策略未与安全机制对齐（如全返回 `PRO_IGNORE` 等于放弃保护） |
| OsErrorHook 裁剪开关 | 量产可整体去掉 | Det 关时一并关 | 上报通道（Det）已裁而 Hook 还在，白跑 |
| profile 开关（工具链选项） | 生成打点代码 | 仅 DEBUG 配置开 | 发布版误开，时序变慢还查不出原因 |

## 易错点与陷阱

1. **Hook 里调非法 API**：典型是 **`StartupHook` 或 `ShutdownHook` 里调 `ActivateTask`**、`PreTaskHook` 里调 `WaitEvent`——按 SWS 直接返回 `E_OS_CALLEVEL`；启动自运行任务必须走静态 `OsTaskAutostart`，对照 SWS 允许服务表逐条核对。
2. **PreTask/PostTask 忘裁剪**：两钩子每次任务切换都跑，量产还开着 printf 之类，CPU 白烧几个百分点、抖动变大；用编译开关（如 `#if OS_PROFILE`）整段裁。
3. **ErrorHook 里重试业务逻辑**：虽然 OSEK/AUTOSAR OS 规范明文禁止内核递归调用 `ErrorHook`（不会因 Hook 自身递归而爆栈），但在 `ErrorHook` 内重复调出错的 OS API 会导致二次错误被静默吞掉、拖长错误上下文甚至引发死循环；Hook 只做取证转发，恢复/重试逻辑放任务里做。
4. **把业务逻辑塞进 Hook**：Hook 无周期保证、上下文受限，塞通信/诊断逻辑必出幺蛾子；Hook 只做观测与极短收尾。
5. **StartupHook 里开中断/长初始化**：此阶段 OS 调度未启动，长活儿会推迟首个任务几个毫秒级 tick，唤醒类时序敏感项目直接超时；重初始化放 EcuM 阶段，Hook 只留校验级代码。
6. **误以为 ErrorHook 能覆盖一切错误**：它只接 OS 服务的返回错误（E_OS_*），BSW 模块错误走 Det，硬件异常走 Trap/CPU 异常——三条道别混。

## 面试高频题

**Q1：AUTOSAR OS 有哪些核心 Hook？各自的触发时机是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

在 OSEK 五种标准 Hook——`StartupHook`（`StartOS` 内调度器启动前一次）、`ShutdownHook`（`ShutdownOS` 调度停止后一次）、`PreTaskHook` / `PostTaskHook`（每次任务切入/切出时）、`ErrorHook`（OS 服务返回非 `E_OK` 时）——基础上，AUTOSAR OS SC2～SC4 增加了核心全局安全钩子 **`ProtectionHook`**（发生时间保护、内存保护违例或非法 Trap 时触发，返回 `ProtectionReturnType` 裁决隔离或停机），并在 SC3/SC4 支持 OS-Application 分区级的 `StartupHook_<App>` / `ShutdownHook_<App>` / `ErrorHook_<App>`。

</details>

**Q2：`StartupHook` 里能调用 `ActivateTask` 来预热首轮任务吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**不能。** 严格依据 `OSEK OS 2.2.3 §13.2.3.1` 与 `AUTOSAR_SWS_OS Table 7.7.3.2`，`StartupHook` 执行时调度器尚未开启、且上下文受限，调用 `ActivateTask()` 会直接返回 **`E_OS_CALLEVEL`** 并触发 `ErrorHook`。需要上电随 OS 自动激活的任务，必须在配置层静态开启 **`OsTaskAutostart`**（绑定对应的 `AppMode`）。

</details>

**Q3：`ErrorHook` 里怎么定位是哪个 API、什么错误？在里面再调出错的 OS API 会递归爆栈吗？**

<details>
<summary>点击展开参考答案与解析</summary>

调用 `OSErrorGetServiceId()` 获取出错的 OS 服务号（如 `OSServiceId_ActivateTask`），入参 `Error` 即错误码（如 `E_OS_LIMIT`），具体参数可通过 `OSError_<service>_<param>()` 宏取出。按 `OSEK OS 2.2.3 §11.1` 与 `SWS_OS`，内核**明文禁止递归进入 `ErrorHook`**（不会因递归爆栈），但二次错误会被静默屏蔽且拉长错误处理上下文，因此严禁在 `ErrorHook` 中重试原服务，只应取证并报 `Det` 或累加计数器。

</details>

**Q4：`PreTaskHook` 里能调用 `TerminateTask` 或 `WaitEvent` 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

**不能。** `PreTaskHook` / `PostTaskHook` 虽然运行在任务上下文，但处于任务切换保护点中，所有会改变当前任务调度状态的 API（`TerminateTask`、`ChainTask`、`WaitEvent` 等）均属于非法调用，调用会返回 `E_OS_CALLEVEL`。它们仅适合读 `GetTaskID()`、翻调试 GPIO 或记 Trace 时间戳。

</details>

**Q5：量产版本的各类 OS Hook 应该如何配置与裁剪？**

<details>
<summary>点击展开参考答案与解析</summary>

① `PreTaskHook` / `PostTaskHook`：每次任务切换都会高频执行，量产版**务必通过配置开关或 `#if` 编译裁剪关闭**，避免每秒数千次切换白耗 CPU；② `ErrorHook`：配合 `Det` 策略保留轻量故障计数或关闭；③ `StartupHook` / `ShutdownHook`：保留极短的复位源校验与 `EcuM_Shutdown` 终位收尾；④ `ProtectionHook`：功能安全项目（SC2～SC4）量产必须保留，并确保返回值策略与安全状态转换一致。

</details>

## 延伸

- [01-任务与调度](01-OS-任务与调度.md)：任务切换即 Pre/PostTask 的触发源；
- [02-事件与资源](02-OS-事件与资源.md)：E_OS_RESOURCE 等错误码在 ErrorHook 的取证对象；
- [05-多核OS](05-OS-多核OS.md)：每核独立的 Hook，错误上下文按核区分；
- [Det 错误追踪](../03-模式与监控服务/08-Det.md)：ErrorHook 的错误出口；
- [EcuM 上下电时序](../03-模式与监控服务/02-EcuM-上下电时序.md)：Startup/ShutdownHook 在生命周期中的准确位置。
