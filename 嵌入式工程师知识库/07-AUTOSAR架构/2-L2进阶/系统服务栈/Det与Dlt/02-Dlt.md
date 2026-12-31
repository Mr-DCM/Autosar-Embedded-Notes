# 02-Dlt

> 一句话定位：Dlt 是 AUTOSAR 的标准化日志协议——分级、带上下文、可远程从诊断口（CAN/以太网）抓取，CANoe/DLT Viewer 连上就能看整车日志，是 printf 调试的正规军版本。
> 等级：L2 ｜ 前置：[01-Det](01-Det.md)

## 原理

### Dlt 的定位：结构化日志管道

printf 是"往串口扔一行文本"；Dlt 是"把日志当数据管道运营"：应用注册 AppID/ContextID，打日志时带级别，经过缓冲、过滤、协议封装，从诊断口输出——**车还在跑、诊断仪还连着，日志实时流出来**。

![Dlt 日志管道：从代码到上位机](../../../_assets/svg/系统服务栈-Det与Dlt-02-Dlt-01.svg)

### 核心 API 与身份体系

- **身份注册（`AUTOSAR_SWS_DiagnosticLogAndTrace`）**：使用 `Dlt_RegisterContext(session_id, app_id, context_id, ...)` 注册应用与上下文标识（注：AUTOSAR CP 标准中由同一接口传入 `AppID` 与 `ContextID`，不同于 GENIVI/COVESA Linux DLT 库的 `DLT_REGISTER_APP` + `DLT_REGISTER_CONTEXT` 分离宏）——`AppID` 粗分模块（如 `PWR`），`ContextID` 细分场景（如 `INIT` / `RUN`）；
- **打日志**：标准 AUTOSAR CP 接口为 `Dlt_SendLogMessage(session_id, &log_info, log_data, length)`（以及传输原始 Trace 数据的 `Dlt_SendTraceMessage`；部分工具链或 AP/GENIVI 封装提供 `Dlt_LogString`/`DLT_LOG` 便捷包装）；
- **级别**（`Dlt_MessageLogLevelType`）：`DLT_LOG_OFF` / `DLT_LOG_FATAL` / `DLT_LOG_ERROR` / `DLT_LOG_WARN` / `DLT_LOG_INFO` / `DLT_LOG_DEBUG` / `DLT_LOG_VERBOSE`——每条日志自带级别，级别过滤由配置与运行时阈值共同决定。

### 与 printf 调试对比

| 维度 | printf/串口 | Dlt |
|---|---|---|
| 硬件依赖 | 专用调试串口线、拆车接探头 | 走诊断口（CAN/以太网），整车状态即可抓 |
| 时序影响 | 阻塞发送常见，拖慢真实时序 | 缓冲+异步发送，可控 |
| 可分级 | 无，全打或全关 | FATAL～VERBOSE 分级，运行时可调 |
| 可过滤 | 无 | 按 AppID/ContextID/level 三维过滤 |
| 远程/多 ECU | 一车一串口 | 诊断网络上一并收集，多 ECU 时间线对齐 |
| 格式 | 裸文本 | 协议帧：ID+级别+时间戳，机器可解析 |
| 裁剪 | 手删代码 | 配置级开关 |

一句话：**printf 是给自己看的草稿纸，Dlt 是给团队和产线看的档案系统**。

> [!TIP]
> **为什么 `AppID`/`ContextID` 强制最多 4 字节 ASCII？**：DLT 协议帧头采用定长 4 字节字段（例如 `"PWR\0"` / `"INIT"`），省去了变长字符串的 `\0` 扫描与长度字节开销，既固定了协议头偏移，又能让 ECU 在本地用一条 `uint32` 整数比较就完成日志级别/ID 过滤。

### 抓取工具一句

上位机用 **DLT Viewer**（GENIVI/COVESA 开源）或 **CANoe**（挂 DLT/DoIP 分析窗）连接 ECU，即可实时查看、按 AppID/Context/级别过滤、离线回放——诊断口里跑的就是标准 DLT 协议帧。

## 详解

**log level 的运行时控制流**：上位机经控制报文（`Dlt_SetLogLevel`）下发"某 Context 只收 WARN 以上"——ECU 内 Dlt 立即按新级别过滤，**被滤掉的日志不打包不发送**，诊断带宽只留给真消息。这是"开着日志跑路试"也能不拖累时序的关键。

**典型配置节奏**：开发版 VERBOSE 全开（配合 Det 钩子输出，见 [01-Det](01-Det.md)）；台架版 INFO；量产版 ERROR/FATAL 常开（关键故障可追溯），DEBUG 类靠开关按需打开。

**与 Det 的配合**：启用 `DetForwardToDlt` 时，Det 上报可自动转发至 `Dlt_DetForwardErrorTrace`（或在 Det 钩子里调 Dlt）输出一条带级别的错误日志——Det 负责"发现"，Dlt 负责"运输"，开发期一条链路打通：BSW 参数错 → `Det_ReportError` → `Dlt_DetForwardErrorTrace` → Dlt ERROR 帧 → CANoe 时间线上一条红。

**缓冲策略与异步发送**：应用调 `Dlt_SendLogMessage` 时只是把负载拷贝进本地环形缓冲；真正的协议封包与外发在 `Dlt_MainFunction` 中经 `PduR`（走 CanTp 或 SoAd/DoIP）异步完成。日志风暴（如循环里误打 VERBOSE）会瞬间撑爆环形缓冲，导致新消息丢弃或覆盖旧消息——打日志前先评估“最坏每秒出现多少次”。

> [!CAUTION]
> **严禁在中断（ISR）或 SpinLock 临界区内调用 Dlt 打日志**：`Dlt_SendLogMessage` 内部需要保护环形缓冲写入指针（非完全无锁/非中断安全，或持锁期触发重入）；在 Cat1/Cat2 ISR 或持多核自旋锁时调用，轻则丢帧撕裂，重则引发优先级反转或自旋死锁。正确姿势是在 ISR 中置位标志/计数，由周期任务代打日志。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `DltApplicationId` | 应用身份 | 每模块一个，最多 4 字节 ASCII | AppID 重号：日志归属混乱 |
| `DltContextId` | 场景细分 | `INIT`/`RUN`/`DIAG`（最多 4 字节） | 一模块一 Context 打天下：没法按场景过滤 |
| `DltDefaultMaxLogLevel` | 默认输出级别上限 | 开发 `DLT_LOG_VERBOSE` / 量产 `DLT_LOG_ERROR` | 默认级别即生效上限，忘调量产留 VERBOSE |
| Dlt 缓冲深度 | 环形缓冲条数 | 按峰值日志率×传输延迟 | 太浅：突发日志丢头几条（恰恰是案发第一条） |
| 传输通道绑定 | 走哪个 PduR/SoAd 通道 | DoIP over Ethernet 常见 | 通道未随诊断栈初始化：起车日志全丢 |
| Dlt use timestamps / ECU ID | 帧内标识 | 开 | 多 ECU 混流时没 ECU ID：分不清谁说的 |
| 运行时控制 | SetLogLevel/GetLogInfo | 支持 | 只会全开全关：白白占满诊断口 |

## 易错点与陷阱

1. **在中断/关键区打日志**：Dlt API 非中断安全（要拿缓冲锁），在 ISR/持 SpinLock 时调用轻则丢日志重则死锁；ISR 里置标志，任务里补打。
2. **循环里打 VERBOSE 忘关**：量产默认级别没调，日志风暴撑爆缓冲+占满诊断口，真错误被淹；默认级别随版本配置走，不靠人记。
3. **缓冲深度不足**：突发故障的头几条（最有价值）被环形覆盖；按最坏日志率×传输窗口估缓冲，或故障场景单独通道。
4. **传输通道初始化时序错**：Dlt 起得比以太网/诊断栈早，启动期日志全丢；启动早期日志走本地缓冲，链路就绪后再冲刷（或接受丢失并记录水位）。
5. **AppID/ContextID 规划随意**：跨团队重号、命名无语义，后期过滤/检索全靠人肉；立项时定命名表并入配置评审。
6. **拿 Dlt 当实时性工具**：异步缓冲意味着日志顺序≈但不严格等于事件顺序，时间戳粒度也有限；精确时序问题用 GPIO/示波器或 OS trace。

## 面试高频题

**Q1：Dlt 和 `printf` 调试的本质区别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

Dlt 是面向整车与产线的标准化结构化日志协议：每条消息携带 4 字节 `AppID`/`ContextID`、日志级别和时间戳，在 ECU 内先过滤后进环形缓冲，再通过诊断总线（CAN/以太网 DoIP）异步输出，支持多 ECU 时间线对齐与运行时动态调级；`printf` 是裸串口文本，常阻塞 CPU、不可分级过滤，且依赖拆车接调试串口线。

</details>

**Q2：Dlt 的级别过滤在哪里生效？为什么开了调试点也不一定会占满诊断口？**

<details>
<summary>点击展开参考答案与解析</summary>

过滤就在 **ECU 内部**的 Dlt 模块入口生效：每条日志先核对 `(AppID, ContextID)` 当前对应的运行时级别阈值（`Dlt_SetLogLevel` 可由上位机在线下发修改）；低于阈值的日志在入口直接返回，既不进缓冲也不做协议封装、更不上总线，从而把诊断带宽留给真正高优先级的错误日志。

</details>

**Q3：Det 和 Dlt 怎么配合形成一条完整的错误追踪链路？**

<details>
<summary>点击展开参考答案与解析</summary>

Det 负责“发现”开发/运行期 API 错误，Dlt 负责“运输”日志：开启 `DetForwardToDlt`（或在 `Det_ErrorHook` 中转发调用 `Dlt_DetForwardErrorTrace`），一旦 BSW 参数或状态检查失败，错误四元组就会立刻被封装成一条 `DLT_LOG_ERROR` 帧异步发往诊断口，直接亮在 CANoe 或 DLT Viewer 的时间线上。

</details>

**Q4：量产版 Dlt 应该如何平衡“可追溯性”与“资源开销”？**

<details>
<summary>点击展开参考答案与解析</summary>

默认输出级别收紧至 `DLT_LOG_ERROR` / `DLT_LOG_FATAL`（保留关键故障追溯能力），`DEBUG` / `VERBOSE` 类默认屏蔽、仅在售后抓障时通过控制报文动态打开；同时按“峰值日志速率 × 传输排空周期”留足环形缓冲深度，并确认 `PduR`/`SoAd` 传输通道随诊断栈同步就绪。

</details>

## 延伸

- [01-Det](01-Det.md)：错误的"发现端"；
- [Hook](../Os/04-Hook.md)：OS 错误接入日志链路的另一入口；
- [通讯服务栈目录](../../通讯服务栈/README.md)：传输通道背后的 PduR/SoAd/诊断栈；
- [AUTOSAR第一课-一座城的分区图](../../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：Dlt 在服务栈中的位置。
