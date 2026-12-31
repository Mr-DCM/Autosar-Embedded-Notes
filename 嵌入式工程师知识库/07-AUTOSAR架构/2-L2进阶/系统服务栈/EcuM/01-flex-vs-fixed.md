# 01-flex-vs-fixed

> 一句话定位：EcuM 有两副骨架——Fixed 状态机（EcuM 自己当管家，简单上下电够用）和 Flexible（把 wakeup/sleep 流程还给用户，配 BswM 接管）——现代项目九成选 Flexible。
> 等级：L2 ｜ 前置：[AUTOSAR第一课-一座城的分区图](../../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)

## 原理

### EcuM 的本职：给整个 ECU 定"生活作息"

不管哪种形态，EcuM 都干三件事：**初始化编排（分阶段起栈）、上下电/睡眠序列编排、唤醒事件管理**。两副骨架的差别只在"睡眠与唤醒这段流程由谁主导"。

![Fixed 与 Flexible：睡眠/唤醒流程的主导权差异](../../../_assets/svg/系统服务栈-EcuM-01-flex-vs-fixed-01.svg)

### 逐项对比

| 维度 | Fixed | Flexible |
|---|---|---|
| 状态机主人 | EcuM 内建（STARTUP / WAKEUP / UP(RUN, POST_RUN) / SLEEP / SHUTDOWN） | BswM 与用户代码实现（EcuM 仅提供启动骨架与机制 API） |
| 唤醒源校验 | EcuM 按 `EcuMWakeupSource` 配置内建流程走 | 用户代码/Callout 全权（何时验、验多久、失败回睡） |
| 睡眠入口 | 内建 SLEEP/SHUTDOWN 序列 | 用户决定 Halt/Poll/Reset 与时机 |
| 配置量 | 小（勾唤醒源+超时） | 大（回调、模式请求、与 BswM/ComM 交互全要自己搭） |
| 灵活性/可裁剪 | 差，流程死了 | 高，按整车策略任意编排 |
| 调试难度 | 低（状态可打印） | 高（流程散在用户代码） |
| 适用 | 简单节点：上电即 RUN、下电即断 | 需求复杂的：多睡眠档位、部分网络、快唤醒 |
| 现代主流 | — | ✅ Flexible + BswM 接管 RUN/POST_RUN |

### 为什么主流是 Flexible + BswM

Fixed 的状态机把"什么时候 RUN、什么时候睡"焊死在 EcuM 里；但真实项目的作息是**策略**（KL15 断了但 CAN 还要陪跑 3 秒、诊断激活就不许睡……），这类策略天然属于规则引擎。于是标准分工定型：

- **EcuM（Flexible）管"怎么睡"**：执行 Halt、关时钟、配唤醒源——机制执行者；
- **BswM 管"何时睡/何时醒着"**：模式仲裁与规则（CanSM 状态、KL15、诊断请求）——策略决策者。

交接面：EcuM 在启动完成后通知 BswM（经模式指示接口），由 BswM 接管运行与下电策略。注意 API 归属：`EcuM_RequestRUN` / `EcuM_RequestPOST_RUN` 是 **Fixed EcuM** 的传统请求计数接口（R4.3+ 亦可选用于 Flex RUN Request 协议）；而在典型 Flexible EcuM 工程中，应用/ComM 通过模式请求端口向 **BswM** 表达运行意愿，BswM 裁决后直接调用 **`EcuM_SelectShutdownTarget` + `EcuM_GoDown` / `EcuM_GoHalt` / `EcuM_GoPoll`**（或 R4.3+ `EcuM_GoDownHaltPoll`），最终由 EcuM 调终位 Callout **`EcuM_AL_SwitchOff()`** / **`EcuM_AL_Reset()`** 驱动 ECU 走向目标态。

> [!TIP]
> **分清 `GoDown` / `GoHalt` / `GoPoll` 三条执行路径**：选定 `OFF` 或 `RESET` 目标后，BswM 触发 **`EcuM_GoDown`**（依次通知 BswM/NvM 落盘并最终执行 `SwitchOff`/`Reset`）；选定 `SLEEP` 目标后，若芯片支持中断唤醒停核（主流做法），调 **`EcuM_GoHalt`**（关闭核时钟等待唤醒中断，功耗最低）；若睡眠期间必须周期性轮询特定唤醒源或喂外部独立狗，则调 **`EcuM_GoPoll`**（周期调用 `EcuM_SleepActivity` 轮询，功耗高于 Halt）。

## 详解

**Fixed 的内建状态机速览**（细节见 [02-上下电时序](02-上下电时序.md)）：`STARTUP → WAKEUP → UP（包含 RUN / POST_RUN）→ SHUTDOWN（GO_OFF_ONE / GO_OFF_TWO → RESET / OFF）` 或从 `POST_RUN → SLEEP（GO_SLEEP → SLEEP → WAKEUP）`（注：AUTOSAR SWS EcuM 中**不存在 `HIBERNATE`** 下电目标）。用户可挂的钩子少，换来开箱即用，适合"标准上下电"的小节点（传感器、简单执行器）。

**Flexible 的自由度与代价**：wakeup validation 定时、假醒回睡、MCU 时钟切换节奏全由用户代码掌控——好处是能精确满足整车厂的低功耗指标（如整机睡眠电流、唤醒到首帧时间）；代价是这些代码要自己写对、自己测，且必须和 BswM 规则对齐，否则出现"BswM 想睡、EcuM 还醒着"的打架。

**迁移直觉**：从 Fixed 起步的原型，量产切 Flexible 时，重点改写三处——唤醒校验流程、睡眠准备序列（Halt 前的外设下电清单）、与 BswM 的模式握手；初始化阶段（阶段一/二）两种形态基本一致。

**工具配置视角**：主流生成器（EB tresos / Vector DaVinci）里，Fixed 对应一组固定的 Wakeup/Sleep 配置容器，勾完即生成内建流程；Flexible 则要求把用户实现挂进 EcuM 的回调点（如自定义唤醒处理函数）。切换形态时 ARXML 容器结构不同，**不能靠"关掉几个参数"混过去**，迁移按"删旧容器+按新模板重建"走，避免半新半旧的僵尸配置混进基线。

**上手先辨形**：接手一个工程怎么判断用的哪种骨架？看两点：①生成的 EcuM 代码里有没有内建睡眠状态机（Fixed 会有完整的 SLEEP/唤醒验证流程函数）；②搜唤醒校验逻辑落点——在 EcuM 生成代码里=Fixed，在用户工程（如 EcuM_UserCfg / BswM 模块）里=Flexible。辨错形态，后续排障方向全错。

**Flexible + ESH 排障双槽位对照**：在 Flexible EcuM + DaVinci ESH 工程里，`EcuM_ModuleState` 只有 `STARTUP_ONE / STARTUP_TWO / RUN / GO_OFF_ONE` 四个取值，从 `ESH_WAKEUP` 到 `ESH_WAIT_FOR_NVM` 五个状态全部压在同一个 `RUN` 里。只看 `EcuM_ModuleState` 会误以为卡在 RUN，定位休眠/唤醒问题必须按"①看 `BSWM_GENERIC_ESH_State` → ②看 ESH 四类定时器 → ③看 `Validated/Pending/ShutdownTarget`"三步走：

![EcuM_ModuleState 与 ESH State](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-10.svg)

> 图：Flexible EcuM 下 `EcuM_ModuleState` 在 ESH 五态均显示 `RUN` 的假象与三步定位槽位对照（来源：[《AutoSAR CP开发学习资料》第6章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

> [!WARNING]
> **排障别被 `EcuM_ModuleState == RUN` 误导**：在 Flexible EcuM + BswM ESH 工程里，从唤醒校验、运行到下电写 NvM 的整个窗口内，`EcuM_ModuleState` 始终停在 `RUN`——如果只看它，会误以为“下电命令根本没发出去”。同时迁移工程时切忌在 ARXML 中残留 `EcuMFixedConfiguration` 参数，以免两套配置容器并存导致工具生成逻辑静默失效。

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| `EcuMFixedConfiguration` / `EcuMFlexConfiguration` | Fixed / Flexible 形态配置容器选择 | Flexible | 两套容器混配：Fixed 参数残留无效果还误导 |
| EcuMWakeupSource（见 03 篇） | 唤醒源+校验超时 | CAN 唤醒超时 500ms～2s | Flexible 下超时只是给你用的建议值，得自己实现 |
| EcuMSleepMode（Halt/Poll） | 睡眠档位定义 | MCU Halt + 唤醒源开 | 配了 Poll 却没周期任务跑，白耗电 |
| EcuMComM / 与 ComM 联动 | 睡眠时通知总线状态机 | 关联 ComM 最小模式 | 忘联动：总线没睡 ECU 先睡，NM 假醒连环炸 |
| BswM 模式请求端口 | EcuM→BswM 的 RUN/POST_RUN 指示 | 挂到 BswM 规则 | Flexible 下忘了把主导权交 BswM，两套逻辑打架 |
| EcuMGeneral/EcuMMainFunctionPeriod | 主函数周期 | 10～20ms | 周期过长：唤醒校验/超时粒度变粗 |

## 易错点与陷阱

1. **形态混配**：工程从模板拷来 Fixed 残留（`EcuMFixedConfiguration` / 固定校验配置），又按 Flexible 写代码——内建流程不生效，唤醒行为"看起来配了却没跑"；切形态时清理另一套参数。
2. **Flexible 下以为 EcuM 还管唤醒校验**：配置了 WakeupSource 就以为校验自动做——Flexible 里校验代码是你的；现象是假醒不复位回睡、耗电超标。
3. **RUN 主导权交接缺失**：EcuM 进 RUN 后没有通知 BswM/没人发模式请求，系统停在"半初始化"状态（总线开不了）；必须在启动序列末尾触发首次模式仲裁。
4. **睡眠档位与外设下电清单不一致**：配了 Halt 但某外设（如 CAN 收发器）没进待机，睡眠电流超标；Halt 前清单逐外设核对。
5. **忽视 NvM 写完再睡**：睡眠序列里没等 NvM 全部落盘就 Halt，掉电丢数据；POST_RUN/SHUTDOWN 序列要含 NvM 完成等待。

## 面试高频题

**Q1：Fixed 和 Flexible EcuM 的本质区别是什么？**

<details>
<summary>点击展开参考答案与解析</summary>

核心差异在**运行期与睡眠/唤醒流程的主导权**：Fixed EcuM 内建了完整状态机（`STARTUP / WAKEUP / UP(RUN, POST_RUN) / SLEEP / SHUTDOWN`），配置少但流程固化；Flexible EcuM 仅保留启动骨架与休眠/关机执行原语（`GoDown`/`GoHalt`/`GoPoll`），把“何时运行、何时验证唤醒、何时睡眠”的策略主导权完全交还给 BswM 与用户 Callout。两者的初始化前半段（阶段一/二）基本一致。

</details>

**Q2：为什么现代车规项目九成以上选择 Flexible EcuM？**

<details>
<summary>点击展开参考答案与解析</summary>

现代整车低功耗需求（多睡眠档位、CAN Partial Networking 部分网络、KL15 断开后延时陪跑、诊断/OTA 激活阻止下电、快唤醒直通等）本质上是**复杂策略仲裁问题**，必须交给规则引擎 BswM 处理；Flexible EcuM 恰好实现了“BswM 管策略决策 + EcuM 管底层执行”的干净解耦。

</details>

**Q3：Flexible 架构下，EcuM 和 BswM 之间是如何分工与交接的？**

<details>
<summary>点击展开参考答案与解析</summary>

**BswM 管“何时”**（收集 ComM、KL15、诊断等模式请求并按规则表仲裁）；**EcuM 管“怎么执行”**（分阶段起栈、调用 `EcuM_GoDown`/`EcuM_GoHalt`/`EcuM_GoPoll` 落盘停核并切掉电/复位 Callout）。启动完成时 EcuM 通过模式指示通知 BswM 接管运行仲裁，下电时 BswM 裁决后调用 `EcuM_SelectShutdownTarget` 与 `EcuM_GoDown*` 交回 EcuM 收尾。

</details>

**Q4：Fixed 与 Flexible 两种形态下，唤醒校验（Wakeup Validation）分别由谁驱动？**

<details>
<summary>点击展开参考答案与解析</summary>

Fixed 形态下由 **EcuM 内建校验流程**自动推进：按 `EcuMWakeupSource` 中配好的 `EcuMValidationTimeout` 启动计时，超时前未收齐合法证据便自动回睡；Flexible 形态下则由**用户代码 / BswM 规则 + EcuM Callout**（如 `EcuM_CheckWakeup`、`EcuM_StartWakeupSources`、`EcuM_CheckValidation`、`EcuM_StopWakeupSources`）全权编排验证窗口与假醒回睡路径。

</details>

## 延伸

- [02-上下电时序](02-上下电时序.md)：启动/下电序列的逐步展开；
- [03-唤醒源](03-唤醒源.md)：唤醒类型与假醒校验细节；
- [BswM 模式仲裁](../BswM/01-模式仲裁.md)：策略侧的规则引擎；
- [睡眠与假醒](../../../../05-汽车网络通讯/2-L2进阶/网络管理/03-睡眠与假醒.md)：网络管理侧的睡眠协调；
- [AUTOSAR第一课-一座城的分区图](../../../00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)：EcuM 在服务栈中的位置。
