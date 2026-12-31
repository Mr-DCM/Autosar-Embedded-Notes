# 01-模式仲裁

> 一句话定位：BswM 是一个没有自己状态的纯规则引擎——收模式信号、算逻辑表达式、放动作列表，全 ECU 的"何时开何机关"策略都浓缩在它的规则集里。
> 等级：L2 ｜ 前置：[AUTOSAR第一课-一座城的分区图](../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多初学者以为 BswM 像 EcuM 一样自带“初始化 → 运行 → 休眠”的状态机——**恰恰相反，BswM 自己没有任何状态**。
> 把它想象成 ECU 调度中心的一块**“纯布尔逻辑布告栏”**：各模块与 SWC 主动把最新状态**推（Push）**到 `ModeRequestPort` 缓存槽里；BswM 只干三件事——**读快照（Condition）→ 算布尔（LogicalExpression）→ 发命令（ActionList）**。**机制（EcuM）有状态，策略（BswM）无状态**。

---

## 一、先建架构直觉：为什么 BswM 采用“无状态 + Push 推模式”，而不是自己轮询？

整车上下电、网络降级、NvM 落盘放行，本质上都是**跨模块的组合策略**：比如“只有当 `KL15 == OFF` **且** `总线静默` **且** `NvM 写完` 时，才请求 EcuM 下电”。如果把这些判断硬编码进 `EcuM`、`CanSM` 或某几个 SWC 的 `if-else` 里，整车策略每改一版就要改好几个模块源码，彻底破坏 AUTOSAR 的分层解耦。

于是 AUTOSAR 抽出了 **BswM（BSW Mode Manager）**：**它只握策略表，不干具体活、不存自身状态机**。更关键的是，BswM 与外部模块之间采用**全 Push（主动推送）语义**，而不是让 BswM 在 `BswM_MainFunction()` 里挨个去轮询各模块“你现在什么状态”：

1. **零跨模块读取耦合**：BSW 模块状态改变或 SWC 发起诉求时，主动调 `BswM_*_CurrentState()` / `BswM_RequestMode()` 把值推入 BswM 的 `ModeRequestPort` 缓存区；`BswM_MainFunction()` 评估规则时只读本地缓存快照，评估耗时确定（`O(1)` 读端口）。
2. **支持微秒级即时响应（IMMEDIATE）**：因为值是由源头“推”进来的，源头写入的那一瞬间就能顺手触发 `IMMEDIATE` 规则（如 BusOff 瞬间切降级）；如果靠周期轮询，根本抓不住事件边沿。
3. **严格区分“意图（Request）”与“事实（Indication）”**：两者都由源主动推给 BswM，但语义截然不同——**请求是“点菜”，指示是“菜好了没”**。

| 对比维度 | 模式请求（Mode Request，推“意图”） | 模式指示（Mode Indication，推“事实”） |
|---|---|---|
| **推入语义** | 源主动推给 BswM：“我**希望**切到某模式”，缓存在 `ModeRequestPort` | BSW 模块/RTE 主动推给 BswM：“我**已经**处于某状态”，缓存在 `ModeRequestPort` |
| **典型发起方** | SWC（通过 RTE 模式请求端口）、ComM/Dcm（`BswM_RequestMode`） | CanSM（BusOff/正常）、NvM（Job 结果）、EcuM（`RUN`/`POST_RUN`）、LinSM |
| **典型 API / 端口** | `BswM_RequestMode(user, mode)` / SWC `R-Port` 写入 | `BswM_CanSM_CurrentState()` / `BswM_EcuM_CurrentState()` / `BswM_NvM_CurrentJobMode()` |
| **规则中的角色** | 触发条件中的“需求开关”（如 `SWC_POWER_MODE == SLEEP_REQ`） | 触发条件中的“前置门禁”（如 `CANSM_BUSOFF == NO_COM` 且 `NVM == ALL_DONE`） |
| **工程示例** | 诊断会话激活 → 向 BswM 请求 `FULL_POWER` | NvM 多块写完 → 向 BswM 指示 `NVM_REQ_OK` |

---

## 二、撕开规则引擎黑盒：条件 → 逻辑表达式 → 动作列表

把 BswM 的内部拆开，它就是一条**“三段式布尔流水线”**：

![BswM 规则引擎：条件 → 逻辑表达式 → 动作列表](../_assets/svg/系统服务栈-BswM-01-模式仲裁-01.svg)

1. **第一段：`ModeCondition`（原子条件）**：绑定一个 `ModeRequestPort` 缓存槽，只做单值比对（如 `EcuM_State == POST_RUN`），输出 `TRUE` 或 `FALSE`。**核心铁律：每个端口必须配 `BswMModeInitValue`（上电初始值）**——否则在源头第一次推值进来之前，条件取默认假或未定义初值，导致上电首轮仲裁整条失效。
2. **第二段：`LogicalExpression`（逻辑表达式）**：把 `2～4` 个原子条件用 `AND / OR / NOT` 组合成最终布尔判定。也可引用 BswM 自己动作修改的“内部模式量（`BswMGenericRequest`）”形成规则链。
3. **第三段：`BswMRule` 与 `ActionList`（动作编排）**：规则绑定表达式后，按评估时机（`DEFERRED` 周期评估 / `IMMEDIATE` 即时评估）和触发策略（`CONDITION` 电平触发 / `TRIGGERED` 边沿触发）决定是否执行 `True ActionList` 或 `False ActionList`。

在一轮典型的周期调度 `BswM_MainFunction()`（典型周期 `10～20 ms`）中，`DEFERRED` 规则的评估流程如下：

![BswM_MainFunction：一轮 DEFERRED 规则评估](../_assets/svg/系统服务栈-BswM-01-模式仲裁-02.svg)

> [!IMPORTANT]
> **极易踩坑的一组开关：`CONDITION` vs `TRIGGERED`**：
> - `CONDITION`（电平/状态触发）：只要本轮表达式结果为真（或假）且配置了对应 `ActionList`，**每轮 `BswM_MainFunction` 都会执行一次动作列表**（适合幂等动作，如周期维持开关或计数器）；
> - `TRIGGERED`（边沿/跳变触发）：只有当本轮评估结果**与上一轮历史结果发生跳变**（如 `FALSE → TRUE`）时才执行一次动作列表（适合 `NvM_WriteAll()`、切调度表、`EcuM_SelectShutdownTarget()` 等**绝不能每 10 ms 重复发一次**的一次性命令！）。

### 信号源全景：谁在给 BswM 推信号？

- **SWC 经 RTE 推送**：应用组件通过模式请求端口（Request）参与仲裁，或读取 BswM 经 RTE 发出的模式切换通知（`ModeSwitch`）。
- **BSW 模块直连推送**：`CanSM`（总线通信状态）、`ComM`（用户通信需求）、`NvM`（读写 Job 完成结果）、`EcuM`（系统生命周期状态）、`Dcm`（诊断会话/0x28 通信控制请求）等直接调 BswM 指示/请求接口。
- **内部软开关规则链**：规则 A 的动作列表通过 `BswM_RequestMode` 修改一个内部虚拟模式源（如置 `SLEEP_PENDING = TRUE`），供规则 B 作为输入条件，把复杂长流程拆成清晰的多级接力链。

---

## 三、机制与策略的闭环：EcuM 协作与 Flexible EcuM + ESH 实战

理解 BswM 必须与 [EcuM/02-上下电时序](02-EcuM-上下电时序.md) 联动起来看——**EcuM 状态既是 BswM 的输入，也是 BswM 动作的输出**：

1. **上电交棒**：EcuM 完成启动序列进入 `RUN` 状态后，主动调用 `BswM_EcuM_CurrentState(ECUM_STATE_APP_RUN)` 推给 BswM；BswM 首轮仲裁命中“开机规则”，派发动作：启动 SchM 调度表、开 ComM 通信、通过 RTE 通知 SWC 进入正常态。
2. **下电收尾**：KL15 从 ON→OFF 后，EcuM 进 `POST_RUN` 并推送给 BswM；BswM 周期评估发现 `ECUM_STATE == POST_RUN && CANSM == SILENT && DIAG == INACTIVE` 成立，触发下电准备动作列表：停应用发送调度表 → 调 `NvM_WriteAll()` → 等 NvM 推回 `NVM_REQ_OK` → 请求 `EcuM_GoDownHaltPoll()` 真正落睡。

在工程实战中（如基于 Flexible EcuM 与 ESH 的量产配置），`BswM_MainFunction()` 往往按序号顺序仲裁 `0～8` 号 `DeferredRules`（含自定义的本地唤醒检测规则），并且采用**“同周期先仲裁入队 `PENDING`、周期末统一执行”**的严谨机制：

![ESH Rule 仲裁与状态切换](../../22-项目实战/03-AUTOSAR-CP项目手册/assets/ch06-1.svg)

> 图：Flexible EcuM 下 `BswM_MainFunction` 顺序仲裁 0～8 号 DeferredRules、周期末统一执行 ActionList 及嵌套再仲裁机制（来源：[《AutoSAR CP开发学习资料》第6章](../../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md)）

观察上图可以解释一个经典线上现象——**为什么模式切换在波形上看经常“晚 1～2 拍”**：
- 规则仲裁阶段只把命中且空闲（`IDLE`）的 `ActionList` 标记为 `PENDING`，此时并未执行动作，后续排队的 Rule 看到的仍是旧状态快照；
- 到周期末尾 `BswM_ExecuteActionLists(PENDING)` 才统一执行，若两个规则在同一周期同时命中也只推进一格状态；且 `ModeNotification` 经 RTE 回写通常在下一周期生效；
- 面对需要“瞬间连续跳转”的场景（如 `ExitRun → RunToPostRunNested`），BswM 靠 `ActionList` 内嵌调用 `BswM_Action_RuleHandler()` 进行**嵌套再仲裁**，同时在 `BswM_MainFunction` 内递减 `NvM_WriteAllTimer`、`WakeupEventValidationTimer` 等 ESH 定时器。

> [!WARNING]
> **动作列表（ActionList）里严禁夹带“长耗时业务逻辑”**：
> BswM 是总调度官，不是干活的工人——每个 Action 都应该只是“发一条令”（调接口、切调度表、置模式量、发 RTE 通知）。如果在动作回调里直接跑几十毫秒的轮询等待或复杂计算，会直接把整个 `BswM_MainFunction` 所在的高优/周期任务卡死，导致其他所有模式仲裁延迟雪崩！

---

## 四、四步渐进式实战：从踩坑设计到 AUTOSAR 标准模式仲裁

下面用“KL15 断电后等待总线静默与 NvM 落盘再休眠”这一最经典的整车场景，演示从常见反面教材到 AUTOSAR 级工程实践的四步演进：

```c
/* ============================================================================
 * 第 1 步（反面教材）：意图当事实 + 只配真分支 + 动作里干慢活
 * ============================================================================ */
void Bad_PowerOff_Action(void)
{
    /* 坑 1：只看到 SWC 请求睡眠（意图），没等 CanSM 静默与 NvM 写完（事实）就直接切模式！ */
    /* 坑 2：在 ActionList 回调里死等 NvM 落盘，直接卡死 BswM_MainFunction 几十毫秒！ */
    NvM_WriteAll();
    while (NvM_GetStatus() == NVM_REQ_PENDING) { /* 卡死周期任务！ */ }

    /* 坑 3：缺少 False 分支恢复逻辑，一旦睡眠中途 KL15 重新拉高（假醒），调度表永远起不来 */
    EcuM_GoDownHaltPoll(callerId);
}

/* ============================================================================
 * 第 2 步（正确 Push 接入）：各源头只推模式快照，绝不由 BswM 反向轮询
 * ============================================================================ */
/* ① BSW 模块状态变化时主动向 BswM 推送“事实”（Indication） */
void CanSM_ControllerBusOff_Callback(...)
{
    BswM_CanSM_CurrentState(networkId, CANSM_BSWM_BUS_OFF); /* 推入 ModeRequestPort */
}
void NvM_MultiBlockCallback(uint8 ServiceId, NvM_RequestResultType JobResult)
{
    BswM_NvM_CurrentJobMode(ServiceId, JobResult);          /* 推入 NvM 完成事实 */
}
/* ② SWC / ComM 需要模式切换时主动推送“意图”（Request） */
void SwcPowerMgr_RequestSleep(void)
{
    (void)Rte_Write_ppPowerReq_Mode(POWER_REQ_SLEEP);       /* 经 RTE 转调 BswM_RequestMode */
}

/* ============================================================================
 * 第 3 步（规则拆链 + TRIGGERED + 双分支）：把“裁决”与“执行”拆成接力规则
 * ============================================================================ */
/* Rule_1 [DEFERRED / TRIGGERED]：裁决是否进入下电准备（允许中途打断撤回） */
/*   Expression: (KL15 == OFF) AND (SWC_PWR_REQ == SLEEP_REQ) AND (DIAG_ACTIVE == FALSE) */
void AL_Rule1_True_EnterPrepShutdown(void)
{
    ComM_RequestComMode(COMM_USER_0, COMM_NO_COMMUNICATION); /* 发令释放网络 */
    SchM_Switch_AppTx_Stop();                                /* 停应用发送调度表 */
    NvM_WriteAll();                                          /* TRIGGERED 触发：只发一次写盘请求！ */
    BswM_RequestMode(BSWM_USER_INTERNAL_SLEEP, SLEEP_PENDING);
}
void AL_Rule1_False_RecoverRun(void)                         /* 关键：配齐 False 分支！KL15 重开立刻恢复 */
{
    BswM_RequestMode(BSWM_USER_INTERNAL_SLEEP, SLEEP_ABORTED);
    SchM_Switch_AppTx_Start();
    ComM_RequestComMode(COMM_USER_0, COMM_FULL_COMMUNICATION);
}

/* ============================================================================
 * 第 4 步（AUTOSAR 生产级闭环）：门禁条件全部 Push 齐备后再执行终态动作
 * ============================================================================ */
/* Rule_2 [DEFERRED / TRIGGERED]：事实全部齐备才交棒给 EcuM 物理休眠 */
/*   Expression: (INTERNAL_SLEEP == SLEEP_PENDING) AND (CANSM == NO_COM) AND (NVM_JOB == NVM_REQ_OK) */
void AL_Rule2_True_GoSleep(void)
{
    /* 编排顺序纪律：先机制、后通知 */
    (void)EcuM_SelectShutdownTarget(ECUM_SHUTDOWN_TARGET_SLEEP, 0u);
    (void)Rte_Switch_ppEcuMode_Mode(RTE_MODE_EcuMode_SLEEP); /* 通知置于尾部，防 SWC 踩空 */
    (void)EcuM_GoDownHaltPoll(ECUM_MODULE_ID);
}
```

> [!CAUTION]
> **规则评审三条高压红线**：
> 1. **禁止“真分支开、假分支不管”**：只要 `True ActionList` 停了调度表、禁了通信或置了降级标志，评审表必须强制核对 `False ActionList`（或对应的显式恢复规则）是否把系统完好切回正常态；
> 2. **警惕“非关闭即开启”的兜底 False 分支陷阱**：类似诊断 `0x28` 通信控制等多档位场景，绝不能只判断 `28 03 02` 禁用 NM 就把其余所有模式全扔进 `False` 分支去开启 NM，否则 `28 00 01` 也会误开 NM——多档位互斥动作必须拆成**显式使能规则 + 显式禁用规则**（见 [02-规则配置](05-BswM-规则配置.md)）；
> 3. **所有 `ModeRequestPort` 必配 `BswMModeInitValue`**：上电第一拍部分外设/SWC 还没来得及 Push，若漏配初值会导致开机规则卡死。

---

## 五、配置层核心参数速查表

| 配置项 | 含义与作用 | 典型配置值 | 极易踩坑点 |
|---|---|---|---|
| `BswMModeRequestPort` | 模式输入槽，缓存外部推入的 Request / Indication | 按源逐个定义枚举 | 把 Request 与 Indication 端口类型配反 |
| `BswMModeInitValue` | 模式请求端口在上电首次 Push 前的默认初值 | 与硬件/系统上电初态一致 | 漏配或全默认 `0`：首轮规则集全部沉默 |
| `BswMModeCondition` | 单条原子布尔条件（端口值 vs 期望值） | `CANSM_BUSOFF == BUS_OFF` | 枚举值写死，上游源模块增加新档位未联动 |
| `BswMLogicalExpression` | 原子条件的 `AND / OR / NOT` 布尔组合 | `2～4` 个条件组合 | 写超长嵌套表达式，代码评审难以穷举真值表 |
| `BswMRule` | 规则本体（绑定表达式、触发策略、真/假动作列表） | `DEFERRED` + `TRIGGERED` / `CONDITION` | 需要单次触发的命令误配为 `CONDITION` 导致每周期狂调 |
| `BswMAction` / `ActionList` | 原子动作与有序动作编排列表 | 调 CanSM/EcuM/SchM/RTE 切换 | 动作顺序写反（先通知 SWC 再开总线，导致 SWC 发帧踩空） |
| `BswMMainFunctionPeriod` | `BswM_MainFunction()` 周期评估间隔 | `10～20 ms` | 周期配得过长导致模式响应迟钝 |

---

## 六、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
|---|---|---|
| **1. 请求当指示用** | 拿“SWC 请求睡眠”直接当“SWC 已清理完毕并停止发送”裁决，导致帧发半截断电或 NvM 写坏 | 把“意图裁决（Request）”与“事实确认（Indication）”拆成两级规则接力 |
| **2. 条件初值缺失** | 上电初期部分源还未调用 Push API，端口为默认值假，导致通信与调度规则首轮全部不开 | 每个 `ModeRequestPort` 必配 `BswMModeInitValue` 并纳入上电第一拍单元测试 |
| **3. 只配真分支动作** | 进入降级/休眠时停掉了发送调度表，异常退出或取消休眠时无对应恢复动作，功能永久挂死 | 评审清单强制检查真/假双列，多档位控制则拆为显式独立规则 |
| **4. 误将 `NvM_WriteAll` 挂在 `CONDITION` 规则** | 每 `10 ms` 评估一次都为真，于是每周期重复发起多块写盘或状态切换请求 | 一次性指令类动作（写盘、切目标态）一律配为 `TRIGGERED` 边沿触发 |
| **5. 规则间隐性依赖未排序** | 规则 B 依赖规则 A 动作置位的内部模式量，但 `BswMRule` 顺序未控好，导致偶发慢一拍甚至首轮失效 | 梳理规则依赖拓扑并显式指定评估顺序，或利用嵌套再仲裁机制 |
| **6. `IMMEDIATE` 动作过重** | 在中断/CanSM 调用上下文直接执行耗时的 `IMMEDIATE` 动作列表，拉高 ISR/通信栈抖动 | 默认全用 `DEFERRED`；`IMMEDIATE` 仅置标志或极轻开关，重活交给周期规则 |

> [!CAUTION]
> **线上休眠/唤醒疑难排障第一眼看哪里？**
> 当出现“KL15 关了但 ECU 不休眠”或“唤醒后总线没开”时，**别猜逻辑，直接在调试器里 Watch BswM 的 `ModeRequestPort` 缓存数组（各个模式的当前快照值）**：一眼就能看出到底是**某个模块根本没把状态 Push 给 BswM**，还是**BswM 已经收到全部正确快照但规则表达式/ActionList 编排有误**。

---

## 七、面试高频题（先独立思考，再点开核对解析）

**Q1：BswM 的本质是什么？为什么说它“没有状态”？**

<details>
<summary>点击展开参考答案与解析</summary>

BswM 是一个**纯无状态规则引擎**，核心流水线为 `ModeCondition → LogicalExpression → ActionList`。它自身不维护任何状态机，“当前系统处于什么模式”只是各外部源（SWC、CanSM、EcuM、NvM 等）推送到 `ModeRequestPort` 中的取值快照。每当事件触发（`IMMEDIATE`）或 `BswM_MainFunction()` 周期调度（`DEFERRED`）到来时，BswM 仅根据当前输入快照重新计算布尔表达式并派发对应动作列表。

</details>

**Q2：模式请求（Mode Request）和模式指示（Mode Indication）的区别是什么？BswM 是主动去查还是被动接收？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **交互方式（均为 Push 语义）**：两者均由外部源**主动推送（Push）**给 BswM，缓存在 `ModeRequestPort` 中供规则读取——BswM **不会**在 `BswM_MainFunction()` 里主动轮询各模块查询状态。
2. **核心语义区别**：
   - **模式请求（Request）**代表**“意图”**（源主动表达希望切换的目标模式，如 SWC 通过 RTE 或 ComM 调用 `BswM_RequestMode()` 请求进入休眠或全通信）；
   - **模式指示（Indication）**代表**“既成事实”**（BSW 模块或 RTE 主动向 BswM 推送当前已处于的状态，如 `BswM_CanSM_CurrentState()` 通知 BusOff、`BswM_EcuM_CurrentState()` 通知 `RUN/POST_RUN`、`BswM_NvM_CurrentJobMode()` 通知写盘结果）。
3. **工程协同**：规则常常表现为“有人点菜（Request）且 前置门禁菜已好（Indication）→ 上菜（执行切换 ActionList）”。

</details>

**Q3：BswM 和 EcuM 是如何分工协作完成上下电闭环的？**

<details>
<summary>点击展开参考答案与解析</summary>

一句话分工：**机制（EcuM）有状态，策略（BswM）无状态**。
- **上电阶段**：EcuM 按固定机制序列完成底层与 BSW 初始化进入 `RUN` 后，主动推送 `BswM_EcuM_CurrentState(ECUM_STATE_APP_RUN)`；BswM 首轮规则仲裁决定启动哪些 SchM 调度表、打开哪条 ComM 通道并通知 SWC；
- **下电阶段**：条件满足进入 `POST_RUN` 后，BswM 评估整车下电策略（KL15、诊断状态、总线静默、NvM 落盘完成），随后在动作列表里调用 `EcuM_SelectShutdownTarget()` / `EcuM_GoDownHaltPoll()` 向 EcuM 发出下电执行指令——**EcuM 状态既是 BswM 的输入，也是 BswM 动作的输出**。

</details>

**Q4：配置 `BswMRule` 时，`CONDITION` 与 `TRIGGERED` 两种触发类型、以及 `DEFERRED` 与 `IMMEDIATE` 两种执行方式分别在什么场景下选用？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **`CONDITION` vs `TRIGGERED`**：`CONDITION` 只要表达式结果成立，每轮评估都会重复执行 ActionList（仅适用于幂等状态维持类动作）；`TRIGGERED` 仅在评估结果相比上一轮发生跳变时执行一次（如调用 `NvM_WriteAll()`、起停调度表、发睡眠请求等一次性动作必须选它）。
2. **`DEFERRED` vs `IMMEDIATE`**：`DEFERRED` 在 `BswM_MainFunction` 任务上下文中周期（`10～20 ms`）统一评估，安全可控，作为工程默认选择；`IMMEDIATE` 在模式源 Push 写入的事件上下文立即评估执行（微秒级响应），仅用于 BusOff 应急停发、本地唤醒瞬时锁存等“慢一拍会出事”的场景，且动作列表必须极短且可重入。

</details>

**Q5：为什么在 Flexible EcuM + ESH 工程中，模式切换动作有时在总线/波形上看起来会“晚 1～2 拍”？**

<details>
<summary>点击展开参考答案与解析</summary>

原因有二：① `BswM_MainFunction()` 对 `0～8` 号 `DeferredRules` 采用“逐条仲裁先将 `ActionList` 队列置 `PENDING`，周期末尾再统一 `BswM_ExecuteActionLists()`”的机制——仲裁阶段后面的 Rule 看到的仍是旧状态快照，且同周期多个规则命中通常只推进一格状态；② 动作列表中涉及通知 SWC 的 `ModeNotification` 需要通过 RTE 在后续周期回写完成，因此客观上存在 `1～2` 个 `BswM_MainFunction` 周期的延迟（若需同周期连跳，需使用嵌套再仲裁 `BswM_Action_RuleHandler()`）。

</details>

---

## 八、延伸

- [02-规则配置](05-BswM-规则配置.md)：把规则拆开看的三段解剖与四个工程实例（含 0x28 诊断分流反例）
- [EcuM 上下电时序](02-EcuM-上下电时序.md)：交棒与请求的完整闭环
- [通讯服务栈目录](../04-通讯服务栈/README.md)：CanSM/ComM 这些模式源的大本营
- [睡眠与假醒](../../06-汽车网络通讯/05-网络管理/03-睡眠与假醒.md)：睡眠策略里 BswM 与 NM 的接力
- [AUTOSAR第一课-一座城的分区图](../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：BswM 在服务栈中的位置
