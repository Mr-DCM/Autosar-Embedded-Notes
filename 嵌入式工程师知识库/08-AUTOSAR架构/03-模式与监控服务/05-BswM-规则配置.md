# 02-规则配置

> 一句话定位：把 BswM 规则拆成"条件列表 + 逻辑表达式 + 动作列表"三段来读，分清 IMMEDIATE 与 DEFERRED 两种执行时机，再走查三个工程实例——从此看别人的规则表不再迷路。
> 等级：L2 ｜ 前置：[01-模式仲裁](04-BswM-模式仲裁.md)

## 原理

### 一条规则的解剖

![规则解剖：以"KL15 OFF 且总线静默→睡眠准备"为例](../_assets/svg/系统服务栈-BswM-02-规则配置-01.svg)

三段各司其职：
- **条件列表（ModeCondition）**：一条 = "某模式源 == 某期望值"，是原子传感器；
- **逻辑表达式（LogicalExpression）**：条件的 AND/OR/NOT 组合，注意 AUTOSAR 表达式一般两级（条件层+表达式层），不写嵌套长链；
- **动作列表（ActionList）**：真/假各一列（假列可选），按序执行的动作集。

### IMMEDIATE vs DEFERRED：执行时机

| 属性 | IMMEDIATE 规则 | DEFERRED（默认）规则 |
|---|---|---|
| 触发 | 模式源**一变**立即在事件上下文评估执行 | 等下一轮 BswM_MainFunction 周期评估 |
| 延迟 | 微秒级 | 最多一个 MainFunction 周期（10～20ms） |
| 上下文 | 调用者上下文（可能在 ISR/模块函数里） | BswM 任务上下文，安全 |
| 适用 | 需即时反应：BusOff 应急、关键降级 | 绝大多数模式切换 |
| 风险 | 动作跑在别人上下文里，必须极短且可重入 | 慢半拍 |

工程直觉：**默认全 DEFERRED，只给"慢半拍会出事"的规则开 IMMEDIATE**，且 IMMEDIATE 动作只做轻量切换（置模式量/开关调度表），重活留给周期规则接力。

> [!WARNING]
> **IMMEDIATE 规则的上下文与重入风险**：`IMMEDIATE` 规则在模式源被调用的上下文**同步立即执行**（可能处于中断 ISR 或 CanSM/ComM 回调内部）。动作列表必须极短且无阻塞——严禁把 `NvM_WriteAll` 或长耗时 RTE 调用塞进 `IMMEDIATE` 分支。

**IMMEDIATE 规则配置实景**（本地唤醒源检测）：在 `ESH_State` 变化时立即触发 `BswMRule_Check_Local_WkSrc`，命中 `WAKEUP/POST_RUN/PREP_SHUTDOWN/WAIT_FOR_NVM` 四态之一即执行 Callout 动作：

![BswM 规则：BswMRule_Check_Local_WkSrc](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-13.png)

> 图：DaVinci 中 `BSWM_IMMEDIATE` 规则绑定 `ESH_State` 触发源与四态或表达式的典型配置（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

## 详解：三条典型规则走查

**例一：CanSM BusOff → 切通讯降级模式**

- 条件：`CANSM_BUSOFF == BUSOFF`（指示源，CanSM 上报事实）；
- 表达式：单条件直通；
- 动作（真）：停发送调度表 / 置内部模式 `COMM_DEGRADED` / 通知应用 SWC 降级（RTE 模式切换）；
- 动作（假）：`CANSM_BUSOFF == NORMAL` 恢复发送调度表、清降级模式；
- 要点：BusOff 恢复由 CanSM 自身重试，BswM 只做**策略层的降级与恢复联动**，不去碰底层恢复。

**例二：NvM Job 完成 → 发事件放行功能**

- 条件：`NVM_JOBRESULT == ALL_DONE`（指示）AND `内部模式 INIT_DONE == FALSE`；
- 动作（真）：置 `INIT_DONE=TRUE` / 起应用调度表 / RTE 通知 SWC"数据就绪"；
- 要点：典型"规则链"——本条动作置的内部模式量，被后续"开业务功能"规则引用；保证 NvM 没落盘前业务不开门。

**例三：KL15 OFF → 请求睡眠准备**

- 条件：`KL15 == OFF`（引脚指示）AND `DIAG_ACTIVE == FALSE` AND `COMM_REQ == NONE`；
- 动作（真）：ComM 释放网络请求→等总线静默（另一条规则接力）→NvM_WriteAll→EcuM 请求 SLEEP；
- 要点：**一整条睡眠策略拆成 2～3 条规则接力**（KL15 裁决→静默确认→执行睡眠），而不是一条巨型规则；每条规则单一职责，评审和排障都容易。

> [!TIP]
> **规则拆分与 ActionList 排序原则**：复杂状态机用 `BswMGenericRequest` 内部模式量串联多条短规则；同一 `ActionList` 内严格遵循 **"先底层机制、后应用通知"**（如先开总线通信或初始化 Dem，再把 RTE 模式切换通知放到列表尾部，防止 SWC 刚收到通知就发帧踩空）。

**例四：诊断 0x28 通信控制双支路分发与真假分支反例**

- 条件：`User_DcmComModeRequest`（来自 Dcm 校验后的 0x28 请求，通信类型×控制类型共 3×4=12 种模式）；
- 支路隔离：应用报文走 `Com_SetIpduGroup`（COM 支路），NM 报文走 `Nm_DisableCommunication / Nm_EnableCommunication`（NM 支路），`28 00 01`（仅使能应用报文）绝不能触发 NM 支路；

![UDS 0x28 服务通信控制原理：Tester→Dcm→BswM→COM/NM 双支路分发](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch05-14.svg)

> 图：Dcm 校验后经 BswM 按 3×4=12 种通信控制模式分流至 COM 与 NM 两条独立支路（来源：[《AutoSAR CP开发学习资料》第5章](../../22-项目实战/03-AUTOSAR-CP项目手册/05-网络管理NM配置与快发.md)）

- 反例警示：DaVinci AutoConfig 默认生成的 NM 规则只在条件里写了 `28 03 02/03` 禁 NM，把其余一切模式（含 `28 00 01`）全扔进 `ActionList_False` 去开 NM——验证了"假分支语义不可偷懒写成兜底开启"，必须拆成显式禁用规则与显式使能规则：

![BswM 既有 NM 规则的检查（Auto Configuration 生成的错误逻辑）](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch05-15.png)

> 图：AutoConfig 生成规则因采用"非关即开"的 False 分支，导致收到 `28 00 01` 时误开 NM 收发（来源：[《AutoSAR CP开发学习资料》第5章](../../22-项目实战/03-AUTOSAR-CP项目手册/05-网络管理NM配置与快发.md)）

## 配置层：规则配置表模板（评审用三列法）

| 规则名 | 条件（表达式） | 动作（真 / 假） |
|---|---|---|
| Rule_CommDegraded | CANSM_BUSOFF==BUSOFF | 真：停 Tx 调度表、置 DEGRADED、RTE 通知；假：恢复 Tx 调度表 |
| Rule_InitDone | NVM_RESULT==ALL_DONE AND INIT_DONE==FALSE | 真：置 INIT_DONE、起 App 调度表；假：— |
| Rule_KL15Off | KL15==OFF AND DIAG==FALSE AND COMM_REQ==NONE | 真：ComM 释放、置 SLEEP_PENDING；假：撤销 SLEEP_PENDING |
| Rule_GoSleep | SLEEP_PENDING==TRUE AND CANSM==SILENT AND NVM_DONE==TRUE | 真：EcuM 请求 SLEEP；假：— |

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `BswMRule`（`BswMRuleExpressionRef` / `BswMRuleInitState` / 真假分支） | 规则绑定表达式+动作列表 | 每规则一表达式，支持 `CONDITION`/`TRIGGERED` | 真假动作列表配反或 `InitState` 漏配 |
| `BswMGenericRequest`（通用/内部模式源） | 由 `BswM_RequestMode` 动作置位的内部模式量 | INIT_DONE 等 | 同一内部模式被两条规则互斥写，打架 |
| `BswMActionList`（顺序） | 动作执行序 | 先发令后通知 | 先通知 SWC 后开总线：SWC 立刻发帧踩空 |
| `BswMAction`（RTE 模式切换/数据发送） | 通知类动作放列表尾部 | 通知类动作放列表尾部 | RTE 动作放在排他区请求前，被阻塞 |
| `BswMModeRequestPort`（`BswMModeInitValue`） | 各模式源初始值 | 与上电实际态一致 | 全默认 0：首轮规则全不触发 |
| 排他区（ExclusiveArea）请求动作 | 切换时保护共享配置 | CanSM 切换场景用 | 忘申请排他区：切换中数据竞争 |

**ActionList 编排与工具生成骨架实景**：DaVinci `Auto Configuration: Ecu State Handling` 生成标准 ESH 状态切换 `ActionList`（如 `ESH_AL_WakeupToRun`），其 `Items` 严格按"停旧定时器→初始化 Dem/开 ComM 通信→起运行定时器→模式切换通知"顺序排列，项目可按需裁剪其中的通道请求动作：

![Ecu State Handling](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-67.png)

> 图：`ESH_AL_WakeupToRun` 动作列表的有序编排骨架及验证被动唤醒时的项目裁剪点（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

## 易错点与陷阱

1. **假分支不配**：规则进入时动作齐全、退出时没人恢复（调度表停了不再起、降级模式清不掉）；评审表强制"真/假两列都过一遍"。
2. **IMMEDIATE 动作干重活**：在 CanSM 调用上下文里跑 NvM 写类长动作，拖垮上层实时性甚至死锁；IMMEDIATE 只置标志，重活交周期规则。
3. **一条规则塞一整个流程**：条件七八个、动作十几条，任何一环不满足全盘不动，排障无从下手；按"裁决→确认→执行"拆链。
4. **动作顺序错**：先 RTE 通知 SWC 再开底层（SWC 立刻发帧而总线未开）；动作列表排序原则：先机制后通知。
5. **规则之间写同一隐含模式量**：两条规则对同一内部模式置不同值且触发次序不定，出现偶发跳变；一个内部量只允许一个写者。
6. **忘配初始值**：首轮评估所有条件取默认，正常流程"看起来配置都对就是不动"；把"上电第一轮应该触发哪些规则"写进集成测试用例。

> [!CAUTION]
> **两条量产高发规则坑**：
> 1. **禁止用 `ActionList_False` 做"非关即开"兜底**：如 UDS `0x28` 若只判 `28 03 02/03` 禁 NM 而把所有其他子模式扔进 `False` 分支去开 NM，会导致收到 `28 00 01`（仅使能应用报文）时误开 NM 收发；必须拆分为显式禁用规则与显式使能规则；
> 2. **核对 `BswMModeInitValue` 与 `BswMRuleInitState`**：初始值全 default `0` 会导致上电首轮规则死等不触发或误触发。

## 面试高频题

- **Q：一条 BswM 规则由哪几部分构成？**

<details>
<summary>点击展开参考答案与解析</summary>

条件列表（模式源 == 期望值的原子条件）→ 逻辑表达式（AND/OR/NOT 组合）→ 真/假两个动作列表（按序执行的动作集）；BswM 在表达式评估结果满足条件/变化时执行对应动作列表。

</details>

- **Q：IMMEDIATE 和 DEFERRED 规则的区别与选择？**

<details>
<summary>点击展开参考答案与解析</summary>

`IMMEDIATE` 在模式源变化的事件上下文立即评估执行（微秒级、上下文受限），`DEFERRED` 等下一轮 `BswM_MainFunction`（周期级、任务上下文）；默认选 `DEFERRED`，只给需要即时反应的关键切换开 `IMMEDIATE` 且动作必须极轻。

</details>

- **Q：举一个 BusOff 相关的规则设计。**

<details>
<summary>点击展开参考答案与解析</summary>

条件 = `CANSM` 指示 `BUSOFF`；真动作：停发送调度表 + 置降级内部模式 + RTE 通知应用；假动作：恢复发送调度表与正常模式；底层 BusOff 恢复由 CanSM 自己重试，BswM 只管策略层联动。

</details>

- **Q：怎么用 BswM 实现"NvM 全部写完才允许睡眠"？**

<details>
<summary>点击展开参考答案与解析</summary>

两条规则接力：睡眠裁决规则（KL15/诊断/通讯条件）置内部模式 `SLEEP_PENDING`；执行规则在 `SLEEP_PENDING` 且 `CANSM == SILENT` 且 `NVM == ALL_DONE` 时才调 EcuM 请求 SLEEP——把"意图"和"条件齐备"拆开，并避免使用 `ActionList_False` 偷懒兜底。

</details>

## 延伸

- [01-模式仲裁](04-BswM-模式仲裁.md)：规则引擎的总模型与信号分类；
- [EcuM 上下电时序](02-EcuM-上下电时序.md)：睡眠执行侧的机制序列；
- [EcuM 唤醒源](03-EcuM-唤醒源.md)：唤醒结果作为规则输入的闭环；
- [通讯服务栈目录](../04-通讯服务栈/README.md)：CanSM/ComM 模式源的机制细节；
- [SchM与调度目录](../02-OS与调度管理/README.md)：动作里"起停调度表"的另一端。
