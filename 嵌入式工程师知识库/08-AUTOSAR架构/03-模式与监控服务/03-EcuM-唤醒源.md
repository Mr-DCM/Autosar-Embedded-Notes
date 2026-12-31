# 03-唤醒源

> 一句话定位：睡眠不是关机——ECU 靠一张"唤醒源清单+限时校验"的机制决定要不要真醒：总线上真叫我就起，风吹草动（假醒）就接着睡。
> 等级：L2 ｜ 前置：[02-上下电时序](02-EcuM-上下电时序.md)

## 原理

### 唤醒源类型

| 唤醒源 | 硬件信号 | 触发条件 | 典型用途 |
|---|---|---|---|
| CAN 总线唤醒 | CAN 收发器 RXD/WAKE | 总线出现显性位（报文沿） | 网络管理唤醒、诊断唤醒 |
| LIN 总线唤醒 | LIN 控制器唤醒中断 / LIN 收发器 | 检测到 250µs～5ms 显性唤醒脉冲 | 总线唤醒（LIN 主节点被动唤醒/典型工程配置常免 Validation；SWS EcuM 中 `EcuMValidationTimeout` 可按需配置） |
| 局部唤醒引脚 | GPIO 输入沿 | 开关/点火信号电平变化 | KL15、按键、充电枪插入 |
| RTC 定时唤醒 | RTC 中断 | 定时到期 | 周期自检、均衡电池、防盗扫描 |
| （扩展）以太网唤醒 | OPEN Alliance TC10（WUP/WUR 脉冲）或 PHY WoL | 物理层唤醒脉冲 / 特定帧匹配 | DoIP / SOME/IP 服务唤醒 |

共性：**睡眠前必须把唤醒源的中断/检测使能打开**，进低功耗后靠它把 MCU 拽起来——这是 SLEEP 能"醒"的唯一保证。

### 唤醒事件处理流与假醒

![唤醒校验：真醒与假醒的分岔（SWS EcuM 标准链）](../_assets/svg/系统服务栈-EcuM-03-唤醒源-01.svg)

在 AUTOSAR SWS EcuM 中，每个唤醒源的状态都沿着 **`NONE → PENDING → VALIDATED`（真醒）或 `EXPIRED`（假醒）** 推进：硬件唤醒中断触发 `EcuM_SetWakeupEvent` 将对应位推入 `PENDING` 并启动校验窗；窗口内收到合法协议帧（如 NM 报文）后调用 `EcuM_ValidateWakeupEvent` 转为 `VALIDATED`；若超期仍无证据则转为 `EXPIRED`，触发清理回睡。

**假醒（spurious wakeup）的定义**：唤醒事件触发了，但验证不通过（窗口内没有合法理由继续运行）。处理原则就一条：**清理干净，回去睡**——耗电指标就看这段代码写得干不干净。

### 超时验证的定时从哪来

验证窗口 = "唤醒后到合法证据到达"的最坏时间，工程上按两条算：
- CAN 唤醒：本节点 NM 报文周期 + 网络起网时间，一般 **500ms～2s**；
- 引脚唤醒（KL15/开关）：信号本身即证据，窗口可极短甚至直接通过；
- RTC / LIN 唤醒：RTC 定时器到期本身即合法证据，无需再开 Validation 窗口；LIN 检测到 250µs～5ms 显性唤醒脉冲后，在 **LIN 主节点被动唤醒/典型工程配置**中通常将 `EcuMValidationTimeout` 留空/设为 0s（免 Validation 直通），但按 AUTOSAR SWS EcuM 规范 `EcuMValidationTimeout` 仍可按从节点或抗干扰需求按需配置（依据：项目手册第7章，[来源](../../22-项目实战/03-AUTOSAR-CP项目手册/07-LIN通信实战.md)）。
窗口配太短：真唤醒被判假醒，整车"叫不醒"；配太长：每次假醒都白耗几百毫秒的电。

> [!TIP]
> **什么时候配置免 Validation 直通（`EcuMValidationTimeout = 0`）？**
> 当唤醒源本身就是**确定性真实请求**（如硬线 KL15 点火、RTC 定时到期、或已完成显性脉冲检测的 LIN 主节点被动唤醒）时，无需等 CAN NM 报文再二次验证，可将 `EcuMValidationTimeout` 留空/设为 0——`EcuM_SetWakeupEvent` 会直接把事件置为 `VALIDATED`，显著缩短冷启动到首帧发出的时间。同时切记：上电启动完成（`BswM_Init` / `RunToPostRun`）须及时调用 `EcuM_ClearWakeupEvent(ECUM_WKSOURCE_RESET)` 清理默认复位源标志，避免误判。

## 详解

**一次 CAN 唤醒的完整链路（睡眠视角）**：Halt 中收发器进待机仍盯着总线 → 显性位 → 收发器拉 RXD/INT 唤醒 MCU → EcuM 离开 Halt、恢复时钟 → 查唤醒源是 CAN → 起总线（CanTrcv_SetOpMode NORMAL、CanIf 起控制器）→ 验证窗口等 NM 报文 → 收到 → EcuM_ValidateWakeupEvent → 走启动（等效上电但跳过部分初始化）→ BswM 仲裁进 RUN。

**和 NM 的配合**（谁叫醒谁）：网络管理中"本网段该不该醒"由 NM 状态机说了算（收到 NM 报文/自身有网络请求）；EcuM 的校验本质上是在等 NM 给证据。两个机制的衔接详见 [05 区-睡眠与假醒](../../06-汽车网络通讯/05-网络管理/03-睡眠与假醒.md)，收发器级的唤醒电路见 [05 区-唤醒与休眠](../../06-汽车网络通讯/01-CAN与CAN-FD/12-唤醒与休眠.md)。

**排障定位**："睡不醒"查三件事：唤醒源睡眠前有没有使能（漏使能=真睡死）、Halt 后时钟/引脚配置是否丢了、验证窗口是否太短；"假醒耗电"查：回睡路径是否清理了中断标志与总线状态、窗口内有没有做多余初始化。

![本地与总线唤醒入口双链路](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-6.svg)

> 图：对照本地 KL15 走 EcuM 事件当场确认与 NM 报文走 ComM 被动唤醒并汇入 ESH 统一判据（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![KL15本地主动唤醒完整调用链](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-12.svg)

> 图：KL15 经 BswM 规则与 Callout 并行触发 EcuM 内联确认与 ComM/CanNm 置 AWB=1 主动建网全链（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![本地唤醒源检查Callout代码](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-16.png)

> 图：Action_Check_Local_WkSrc 用户 Callout 实现样板，带防重复触发标志触发 EcuM 事件与 ComM 请求（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![LIN被动唤醒完整函数调用链](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch07-16.svg)

> 图：串联 Lin_Isr_TxRx_Internal 到 EcuM_CheckWakeup、LinIf、EcuM_SetWakeupEvent 免验证直通与 ComM/LinSM 唤醒链（来源：[《AutoSAR CP开发学习资料》第7章](../../22-项目实战/03-AUTOSAR-CP项目手册/07-LIN通信实战.md)）

![EcuM_CheckWakeup代码模板](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-24.png)

> 图：Flexible EcuM 下 EcuM_CheckWakeup 调用 EcuM_StartCheckWakeup 与 CanIf_CheckWakeup 检查收发器唤醒事件（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![EcuM_StartWakeupSources代码模板](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-25.png)

> 图：验证启动阶段 EcuM_StartWakeupSources 通过 CanSM_StartWakeupSources 将控制器与收发器切至 Normal（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![EcuM_StopWakeupSources代码模板](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-26.png)

> 图：验证失败回睡阶段 EcuM_StopWakeupSources 通过 CanSM_StopWakeupSources 成对关闭唤醒源（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![EcuM_CheckValidation代码模板](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-29.png)

> 图：EcuM_CheckValidation 按唤醒源位掩码调用 CanIf_CheckValidation 读取 NM 报文验证结果（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `EcuMWakeupSourceId` | 唤醒源整数索引（0～31） | 整数索引 `0..31`（C 代码位掩码 `EcuM_WakeupSourceType` 通过 `1u << Id` 生成，如 `Id=4` 对应 `0x10`） | 混淆 ID 索引与位掩码，或与 CanIf/Trcv 侧唤醒源不对齐 |
| `EcuMValidationTimeout` | 验证超时 | CAN 500ms～2s（高负载可延至 5～10s） | 太短真醒误判、太长假醒耗电 |
| `EcuMCheckWakeupTimeout` / `EcuMComMChannelRef` | 唤醒检查超时与关联的 ComM 通道（及硬件唤醒引脚/收发器通道引用） | 绑定 CanTrcv/LinTrcv/Port 唤醒源与对应 `ComMChannel` | 引脚/收发器唤醒使能漏配，或通道引用错误导致事件进不来 |
| SleepMode 使能的唤醒源集 | Halt 前打开哪些源 | CAN+KL15+RTC | 漏开=对应场景睡死 |
| （Flexible）用户校验代码 | 自定义验证逻辑 | 按 NM 周期定窗口 | Flexible 下配了超时没人执行，形同虚设 |
| EcuM_SetWakeupEvent 通知 | 事件上报路径 | EcuM→BswM 模式仲裁 | 校验结果没通知 BswM，策略层不知情 |

![KL15唤醒源免验证超时配置](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-11.png)

> 图：DaVinci 中 EcuMWakeupSources 本地 KL15 源将 Validation Timeout 留空（0s）以启用免验证直通（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![EcuM唤醒源检查与验证超时配置](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-23.png)

> 图：CAN 总线唤醒源在 EcuMWakeupSources 中配置 Check Wakeup Timeout 与 Validation Timeout（实车高负载可配至 5～10s）（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![EcuM LIN唤醒Check超时配置](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch07-17.png)

> 图：LIN 唤醒源在 EcuMWakeupSources 中仅配 Check Wakeup Timeout（3s），Validation Timeout 留空不配（来源：[《AutoSAR CP开发学习资料》第7章](../../22-项目实战/03-AUTOSAR-CP项目手册/07-LIN通信实战.md)）

![四路LIN EcuM唤醒源掩码配置](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch07-20.png)

> 图：EcuM_Generated_Types.h 中四路 LIN 唤醒源按位掩码 32/64/128/256（bit5～8）生成定义（来源：[《AutoSAR CP开发学习资料》第7章](../../22-项目实战/03-AUTOSAR-CP项目手册/07-LIN通信实战.md)）

## 易错点与陷阱

1. **睡眠前没使能唤醒源**：Halt 后没有任何中断能拽醒 MCU——真"睡死"，只能断电；SLEEP 序列的使能清单要 code review 逐源核对。
2. **验证窗口拍脑袋配**：不按 NM 周期+起网时间算，配 100ms——网络还没来得及发 NM 报文就被判假醒回睡，整车"叫不醒"；窗口=最坏合法证据时间+裕量。
3. **假醒回睡不清现场**：回睡前不清唤醒标志/不关刚起的一半外设——中断风暴或耗电超标；回睡路径要"完整撤销唤醒路径上做过的每一步"。
4. **唤醒源与 NvM/ComM 状态打架**：唤醒校验期间 NvM 还在懒加载、ComM 未就绪就收到报文要求应答——协议超时；启动序列里明确"校验通过后才放行上层"。
5. **引脚唤醒没有消抖**：开关抖动造成连续假醒-回睡循环，电流毛刺+计数器狂涨；引脚类唤醒在验证里加消抖窗口或电平确认。
6. **RTC 唤醒当总线唤醒处理**：RTC 到期是合法理由，还去等 NM 报文——白白等满窗口才起或误判假醒；分类处理，别共用一条校验路径。

![默认RESET唤醒源清理生命线](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-8.svg)

> 图：阐明 EcuM_Init 置位 ECUM_WKSOURCE_RESET 的默认行为，以及为何 BswM_Init 与 RunToPostRun 首句必须清理全部已验证唤醒源（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![PNC版StartWakeupSources替换接口](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-118.png)

> 图：因 CanSM_StartWakeupSources 不兼容 PN 收发器，PNC 项目中改用 CanIf_SetTrcvMode 与 CanIf_SetControllerMode 启动唤醒源（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

![PNC版StopWakeupSources替换接口](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-119.png)

> 图：PNC 场景验证失败回睡时，EcuM_StopWakeupSources 同步改用 CanIf 原生接口将控制器与收发器切回休眠/待机（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

> [!CAUTION]
> **PNC 部分网络与假醒回睡的双重踩坑点**：
> 1. 启用 CAN Partial Networking（如 TJA1145 等 PN 收发器）时，部分厂家的 `CanSM_StartWakeupSources` 并不兼容 PN 唤醒状态机，必须在 `EcuM_StartWakeupSources` / `StopWakeupSources` 中改用 `CanIf_SetTrcvMode` 与 `CanIf_SetControllerMode` 成对启停；
> 2. 假醒回睡执行 `EcuM_StopWakeupSources` 时，务必确认**收发器唤醒标志位（如 WUF/TES 寄存器）与 `PENDING/EXPIRED` 标志已彻底清除**，否则 MCU 刚进 `Halt` 就会立刻被残留的唤醒电平或未清标志再次拽醒，形成死循环耗干蓄电池。

## 面试高频题

**Q1：什么是假醒？EcuM 如何处理假醒并防止静态电流超标？**

<details>
<summary>点击展开参考答案与解析</summary>

假醒指硬件产生了唤醒事件（`PENDING`），但在 `EcuMValidationTimeout` 窗口内始终没有收到合法延续运行的证据（如 CAN 上只是干扰毛刺或非本车 NM 报文）。超时后状态转为 `EXPIRED`，EcuM 调用 `EcuM_StopWakeupSources` 成对关停刚开启的控制器与收发器、清除所有唤醒标志位与中断挂起位，随后调用 `EcuM_GoHalt()` / `EcuM_GoDownHaltPoll()` 重新进入低功耗睡眠，防止持续空耗电。

</details>

**Q2：CAN 总线唤醒的 `EcuMValidationTimeout` 验证超时怎么整定？**

<details>
<summary>点击展开参考答案与解析</summary>

按“唤醒后到合法 NM 报文到达的最坏时间”计算：即总线起网/收发器稳定时间 + 本网段 NM 报文最大周期 + 裕量，工程上通常配 **500ms～2s**（实车高负载或多网段路由场景可放宽至 **5～10s**）；而 KL15 硬线或 RTC 定时器属于自证型唤醒源，通常免验证直通（留空/0s）。

</details>

**Q3：唤醒源必须在什么时机使能？漏使能会有什么现象？**

<details>
<summary>点击展开参考答案与解析</summary>

必须在进入 `SLEEP`/`Halt` **之前**的睡眠准备序列中完成唤醒源使能（含 MCU 引脚中断/WKPU 配置以及 CAN/LIN 收发器切换至带唤醒检测的 `STANDBY`/`SLEEP` 模式）。进入 Halt 后 CPU 与主时钟已停振，全靠预使能的唤醒中断拽醒；一旦漏使能或使能后被其他清理逻辑关掉，ECU 就会彻底“睡死”，只能断电重启。

</details>

**Q4：ECU 被唤醒后为什么不能直接跳进 `RUN`，而必须走一遍唤醒启动与校验序列？**

<details>
<summary>点击展开参考答案与解析</summary>

睡眠前时钟树、外设控制器、收发器以及 OS 调度表都已停用或降功耗。唤醒后必须先恢复基础时钟与外设、经 `EcuM_StartWakeupSources` 起总线、跑完唤醒校验确认不是干扰毛刺，再经 `EcuM_ValidateWakeupEvent` 通知 BswM 仲裁是否进 `RUN`。如果跳过校验直接 `RUN`，不仅每次总线干扰都会误唤醒全车，还会因 ComM/NM 未同步导致通信状态机错乱。

</details>

## 延伸

- [02-上下电时序](02-EcuM-上下电时序.md)：唤醒是 SLEEP 序列的下半场；
- [01-flex-vs-fixed](01-EcuM-flex-vs-fixed.md)：Flexible 下校验代码由用户实现；
- [唤醒与休眠](../../06-汽车网络通讯/01-CAN与CAN-FD/12-唤醒与休眠.md)：收发器级唤醒电路与信号；
- [睡眠与假醒](../../06-汽车网络通讯/05-网络管理/03-睡眠与假醒.md)：网络管理视角的同名概念与协调；
- [BswM 规则配置](05-BswM-规则配置.md)：唤醒结果如何变成模式仲裁的输入。
