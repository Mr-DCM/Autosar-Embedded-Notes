# 03-与CanIf-LinIf集成

> 一句话定位：把"一帧 CAN 从 Com 到总线的全链路时序"、"控制器三态状态机"和"Can_Init→CanIf_Init→STARTED 的铁律顺序"钉成一张挂墙图。
> 等级：L2 ｜ 前置：[01-CanDrv接口契约](01-CanDrv接口契约.md) + [02-LinDrv接口契约](02-LinDrv接口契约.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 很多工程师第一次调 AUTOSAR 通信栈会踩同一个坑：刚调用完 `Can_Init()` 就发报文，或者看到 `Can_Write()` 返回 `E_OK` / `CAN_OK` 就以为帧已经飞上总线了。
> **真实硬件世界完全不同**：一帧 CAN 发送是 **“受理 → 仲裁上线 → 回调确认”三级异步火箭**——`Can_Write()` 成功只表示“把包裹塞进了硬件发件箱”；而控制器模式切换（`STOPPED ↔ STARTED ↔ SLEEP`）也同样是异步状态机，必须等 `CanIf_ControllerModeIndication` 敲章确认后，总线收发闸门才算真正打开。

---

## 一、先建 BSW 与硬件直觉：为什么 CAN 发送是“三级火箭”？

如果把 `Com` 到 CAN 物理总线想象成一个物流站：

- **`Com`（信号打包）**：把应用层传下来的车速、扭矩信号按 DBC 矩阵塞进 8 B/64 B 的 I-PDU 纸箱；
- **`PduR`（路由转发）**：看一眼 I-PDU 编号，决定交由 `CanIf` 发往 CAN 还是交由 `LinIf` 发往 LIN；
- **`CanIf`（接口抽象层）**：把与硬件无关的 `CanTxPduId` 翻译成具体控制器的硬件发送句柄 `Hth`（Hardware Transmit Handle），并检查**控制器模式（是否 `STARTED`）**与**PDU 通路模式（是否 `ONLINE`）**两道闸门；
- **`CanDrv`（MCAL 驱动）**：唯一真正碰芯片寄存器的角色，负责把 ID、DLC 与数据塞进硬件邮箱（Message Buffer / Message RAM）；
- **CAN 控制器（硬件本体）**：在总线上和其它 ECU 抢 ID 仲裁——如果总线正在发更高优先级（ID 更小）的报文，你的帧只能在邮箱里排队等机会。

正因为“软件递交”与“总线抢占”在物理时间上完全解耦，AUTOSAR 把发送拆分成了**互不同步的三级火箭**：

![一次 CAN 发送的完整链路：受理、上线、确认三级火箭](../../_assets/svg/CanDrv与LinDrv-03-与CanIf-LinIf集成-01.svg)

对照上图看清三个关键时点：

1. **① 受理阶段（下行同步调用）**：`Com → PduR → CanIf_Transmit → Can_Write(Hth, PduInfo)`。若硬件邮箱有空位，`CanDrv` 写入报文并立即返回 `E_OK` / `CAN_OK`——**此时报文还没离开芯片引脚**；若邮箱全满，则返回 `CAN_BUSY` 背压信号，上层（`CanIf` TxBuffer 或 `Com` 重发机制）负责缓存/重试。
2. **② 上线阶段（硬件仲裁发送）**：CAN 控制器硬件按标准 CSMA/CR 逐位参与总线仲裁。仲裁胜出后帧才真正发到 CANH/CANL 差分线上并收到其它节点的 ACK。
3. **③ 确认阶段（TX 中断 / 轮询上行回调）**：帧发送完毕并收到 ACK 后，硬件置位 TX 完成标志并释放邮箱，经由 **`CanIf_TxConfirmation → PduR_CanIfTxConfirmation → Com_TxConfirmation`** 一路通知上层“包裹已签收”，同时腾出邮箱接下一帧。

接收路径则是完全对称的镜像：**RX 完成中断（或 `Can_MainFunction_Read`） → `CanIf_RxIndication` → `PduR_CanIfRxIndication` → `Com_RxIndication`**。

---

## 二、控制器状态机与启动铁律：为什么初始化顺序一步不能倒？

理解了发送链路，再看第二张核心图——**控制器为什么不能上电直接收发，而必须设计 `UNINIT → STOPPED ↔ STARTED / SLEEP` 状态机？**

![CanIf / CanDrv 控制器模式状态机](../../_assets/svg/CanDrv与LinDrv-03-与CanIf-LinIf集成-02.svg)

### 1. 状态机的硬件必要性（WHY before HOW）

1. **为什么 `Can_Init()` 之后停在 `STOPPED` 而不是直接 `STARTED`？**
   - 上电复位后处于 **`UNINIT`**，此时芯片 Message RAM 未清零、位时序（波特率）与硬件滤波器还没装入。如果一边配邮箱一边挂在总线上，半成品配置会直接往车内总线发错误帧甚至拖垮整车通信。
   - 因此 `Can_Init()` 完成硬件配置后，**刻意停在 `STOPPED`**（控制器脱离总线，不发也不收）；直到 `CanIf_Init()` 把 `PduId ↔ Hth/Hrh ↔ Controller` 路由映射关系全部建立完毕，才允许请求切入 **`STARTED`**。
2. **`STOPPED` 和 `SLEEP` 到底差在哪？**
   - 两者都不参与总线收发，区别在**低功耗档位与收发器供电**：`STOPPED` 时控制器停摆但外围环境/收发器仍保持供电监听，随时可秒级切回 `STARTED`；`SLEEP` 时联动收发器进入低功耗待机（降低 ECU 静态休眠电流），仅保留物理层唤醒检测电路，可被总线显性脉冲唤醒中断拉回。
   - **规范路径铁律**：休眠前必须先经 `STOPPED` 再进 `SLEEP`；唤醒或重启时也必须经过 `STOPPED` 才能进 `STARTED`，**严禁 `SLEEP` 直跳 `STARTED`**。

### 2. 初始化铁律顺序（CAN 与 LIN 同构）

启动阶段由 `EcuM` / `BswM` 严格按依赖自底向上拉起，顺序一旦倒置就会触发 DET 报错或启动头 100 ms 报文静默丢失：

1. **Mcu / Port 就绪**：CAN/LIN 模块时钟起振、引脚复用（TX/RX）配妥、外部收发器 `EN/STB` 使能引脚拉到正常态；
2. **`Can_Init(&Can_Config)`**：初始化控制器位时序、Message RAM 与 `Hoh`（`Hth`/`Hrh`）硬件对象，控制器停在 **`STOPPED`**；
3. **`CanIf_Init(&CanIf_Config)`**：建立 `PduId ↔ Hoh ↔ Controller` 映射表（此时默认 PDU 通路模式处于 `CANIF_OFFLINE`）；
4. **`Can_SetControllerMode(Ctrl, CAN_CS_STARTED)`**（上层常经 `CanSM → CanIf_SetControllerMode` 触发）：请求控制器上线，**等待 `CanIf_ControllerModeIndication` 确认进入 `STARTED`**；
5. **`CanIf_SetPduMode(Ctrl, CANIF_ONLINE)`**：打开软件 PDU 收发闸门，此后 `Com` / `CanNm` / `Dcm` 的收发才真正合法。

LIN 侧完全同构：**`Lin_Init()` → `LinIf_Init()`（含调度表注册） → `LinIf_ScheduleRequest()` 起表**（帧头与从机响应契约见 [02-LinDrv接口契约](02-LinDrv接口契约.md)）。

> [!WARNING]
> **两大隐形“静默拦路虎”**：
> 1. **模式切换是异步操作**：`Can_SetControllerMode()`（R4.2 枚举为 `CAN_T_START`/`CAN_T_STOP`/`CAN_T_SLEEP`，R4.3+ 为 `CAN_CS_STARTED`/`CAN_CS_STOPPED`/`CAN_CS_SLEEP`）返回 `E_OK` 只代表硬件切换命令已下发（例如 S32K FlexCAN 还在等退出 Freeze 模式、TC377 MCMCAN 还在等节点总线同步），**真正切换生效以 `CanIf_ControllerModeIndication()` 回调到达为准**。
> 2. **忘了开 `CanIf_SetPduMode(CANIF_ONLINE)`**：哪怕控制器已经 `STARTED`，只要 `CanIf` 的 PDU 模式仍停留在初始化默认的 `CANIF_OFFLINE`，所有上行/下行报文都会被静默拦截且不一定会触发显式报错。

---

## 三、双平台硬件对照与集成配置速查

### 1. 双平台硬件单元集成对照

| 对照维度 | TC377（`MCMCAN` 集成） | S32K（`FlexCAN` 集成） |
|---|---|---|
| **上电初始化首步** | 共享 Message RAM 区域划分 + Node 位时序与滤波列表配置 | 清除全部 Mailbox（MB）并解锁控制寄存器（Freeze 模式下配置） |
| **`STARTED` 生效动作** | 清零节点初始化位 `CCCR.INIT` 并挂接 `SRC` 中断节点 | 退出 Freeze 模式进入 Normal 模式，同步 11 个隐性位 |
| **总线唤醒链路** | 唤醒中断 → `EcuM_CheckWakeup` → `CanIf_CheckWakeup` → `Can_CheckWakeup` → `EcuM_SetWakeupEvent` | FlexCAN 唤醒中断 → 同左标准 AUTOSAR 唤醒校验链 |
| **BusOff 上报与恢复** | TEC ≥ 256 触发状态变化 → `CanIf_ControllerBusOff`（由 `CanSM` 计时恢复） | 同左（`BOFF` 中断/轮询上报至 `CanIf_ControllerBusOff`，`CanSM` 驱动快慢恢复） |
| **模式切换延迟根因** | 需等待 `CCCR.INIT` 位硬件同步与总线同步完成 | 需等待 `MCR.FRZACK` / `MCR.LPMACK` 握手位硬件翻转 |
| **与收发器联动** | 通过 `Port`/`Dio` 或 `CanTrcv` 控制收发器 `STB/EN` 引脚 | 同左（带 `CanTrcv` 驱动时由 `CanIf_SetTrcvMode` 协同切换） |

### 2. MCAL 与 CanIf 核心集成契约速查表

| 配置项 / API | 所属层与方向 | 典型配置 / 签名语义 | 高频踩坑点 |
|---|---|---|---|
| **`CanIfCtrlDrvRef`** | CanIf 配置 | 每个 `CanIfCtrlCfg` 绑定 1 个 Can 控制器 | 绑错底层控制器索引：报文从另一路物理 CAN 口发出 |
| **`CanIfInitRefCfgTxPdu`** | CanIf 配置 | `CanTxPduId → Hth` 邮箱映射 | `Hth` 引用悬空或复用过少：高负载时频繁触发 `CAN_BUSY` |
| **`Can_SetControllerMode`** | CanIf → CanDrv | `Can_SetControllerMode(Ctrl, Transition)` | 把返回值当同步完成，不等待 `CanIf_ControllerModeIndication` |
| **`CanIf_ControllerModeIndication`** | CanDrv → CanIf | 硬件模式切换确认回调（上行通知 `CanSM`） | 回调未路由或漏配：`CanSM` 状态机永远卡在启动/唤醒过渡态 |
| **`CanIf_SetPduMode`** | CanSM → CanIf | `ONLINE` / `OFFLINE` / `TX_OFFLINE` | BusOff 恢复或启动后未切 `ONLINE`：收发被 `CanIf` 静默吞掉 |
| **`CanIf_TxConfirmation`** | CanDrv → CanIf | 发送完成回调（多运行于中断或 `MainFunction`） | 在回调内部直接做阻塞重发或重入 `Can_Write`，引发死锁或堆栈溢出 |

在 DaVinci Configurator 集成工程中，部分 PNC 网络管理预检与诊断硬件对象（`Hoh`）映射也在 `Can` 模块侧完成配置：

![DaVinci CanGeneral 勾选 Generic Precopy 配置实例](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-99.png)

> 图：在 `Can -> CanGeneral` 勾选 `Generic Precopy` 以生成 `Appl_GenericPrecopy` 回调，用于在 PNC 局部网络唤醒场景下于 Can 层预检 NM 报文（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![DaVinci CanHardwareObjects 诊断接收邮箱配置实例](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-5.png)

> 图：在 `Can -> CanConfigSet -> CanHardwareObjects` 配置诊断接收硬件对象（`CanHardwareObject_Test_Req_7AA_Rx`，`Id Value=0x7AA`、`Object Type=RECEIVE`）供 `CanIf` HRH 绑定实例（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

> [!TIP]
> **工程联审口诀（Can + CanIf 两张表对照查）**：
> 每次修改通信矩阵或新增诊断帧（如 `0x7AA`），务必同时核对 **`CanHardwareObjects`（邮箱类型 Basic/Full、ID 掩码、DLC）** 与 **`CanIf` 的 `Hrh`/`Hth` 引用表**。两边任何一个句柄或 ID 过滤类型（Standard/Extended）对不上，都会表现为“总线抓得到包，上层 `Com`/`Dcm` 一片安静”。

---

## 四、渐进式实战代码（从启动掉帧坑到 AUTOSAR 级闭环写法）

按“**① 错在哪里 → ② 严格启动序列 → ③ 状态门控 + 异步确认生产级骨架**”三步演进：

```c
#include "Can.h"
#include "CanIf.h"
#include "Com.h"

/* ============================================================================
 * 第 1 步（反面教材）：顺序倒置 + 假定同步生效 + 回调内做重发
 * ============================================================================ */
void Bad_ComStack_StartAndSend(uint16 u16VehSpd)
{
    CanIf_Init(&CanIf_Config);          /* 错①：Can_Init 还没跑，Hoh 映射无根之木 */
    Can_Init(&Can_Config);
    (void)Can_SetControllerMode(0u, CAN_CS_STARTED);
    /* 错②：没等 ControllerModeIndication 且没开 CanIf_SetPduMode(ONLINE) 就立刻发帧，
     * 启动头几十毫秒报文大概率静默丢失！ */
    (void)Com_SendSignal(ComConf_ComSignal_VehSpd, &u16VehSpd);
}

/* ============================================================================
 * 第 2 步（规范初始化骨架）：Mcu/Port → Can_Init → CanIf_Init → STARTED
 * （实际工程由 EcuM/BswM/CanSM 状态机分段编排）
 * ============================================================================ */
static volatile boolean g_bCanCtrlStarted = FALSE;
static volatile boolean g_bTxConfirmed    = FALSE;
static volatile boolean g_bBusOffFlag     = FALSE;

void Good_ComStack_Init(void)
{
    /* 前提：Mcu_Init / Port_Init 与收发器使能引脚已先于此处就绪 */
    Can_Init(&Can_Config);              /* 1. 控制器与 Hoh 就绪，安全停在 STOPPED */
    CanIf_Init(&CanIf_Config);          /* 2. 建立 PduId ↔ Hth/Hrh 映射，PDU 默认 OFFLINE */
    g_bCanCtrlStarted = FALSE;
    /* 3. 请求控制器上线（实际项目由 CanSM 调用 CanIf_SetControllerMode 触发） */
    (void)Can_SetControllerMode(CAN_Ctrl0, CAN_CS_STARTED);
}

/* 由 CanDrv 触发模式确认：真正打开总线通信闸门的合法时机 */
void AppStub_CanIfModeIndication(uint8 ControllerId, Can_ControllerStateType ControllerMode)
{
    if ((ControllerId == CAN_Ctrl0) && (ControllerMode == CAN_CS_STARTED))
    {
        (void)CanIf_SetPduMode(CAN_Ctrl0, CANIF_ONLINE); /* 4. 控制器已上线，正式放行 PDU */
        g_bCanCtrlStarted = TRUE;
    }
}

/* ============================================================================
 * 第 3 步（生产级发送-确认闭环）：状态门控受理 + 轻量中断回调 + 任务层善后
 * ============================================================================ */
void App_SendVehicleSpeed_10ms(uint16 u16VehSpd)
{
    if (g_bCanCtrlStarted != TRUE)
    {
        return;                         /* 门控拦截：未完成上线确认前不盲发 */
    }
    if (g_bBusOffFlag != FALSE)
    {
        /* 交由 CanSM 走快/慢 BusOff 恢复，应用层暂停业务帧避免持续堆满 CAN_BUSY */
        return;
    }
    (void)Com_SendSignal(ComConf_ComSignal_VehSpd, &u16VehSpd);
}

/* 发送完成回调（通常在 TX ISR 上下文）：严禁在此重发或长循环！ */
void PduR_CanIfTxConfirmation(PduIdType CanTxPduId)
{
    (void)CanTxPduId;
    g_bTxConfirmed = TRUE;              /* 仅置事实标志 / 递增确认计数 */
}

/* BusOff 回调（中断或错误轮询上下文）：CanDrv 只报不治，仅置位通知恢复状态机 */
void CanSM_ControllerBusOff(uint8 ControllerId)
{
    if (ControllerId == CAN_Ctrl0)
    {
        g_bBusOffFlag = TRUE;           /* 由 CanSM 任务执行停发 → 等待 → 重启控制器 */
    }
}
```

> [!CAUTION]
> **中断上下文与 BusOff 两条不可碰红线**：
> 1. **严禁在 `TxConfirmation` / `RxIndication` 里直接阻塞等待或递归重发**：在中断模式配置下，这些回调运行在 CAN TX/RX ISR 内部；一旦你在回调里写 `while (Can_Write(...) == CAN_BUSY)` 或跑长解析逻辑，会直接锁死同级/低级中断并引发任务看门狗超时。
> 2. **`CanDrv` 只报错不自动治病**：发生 `BusOff` 时 `CanDrv` 只会上报 `CanIf_ControllerBusOff` 并让控制器脱离总线；如果没有配置 `CanSM` 的 BusOff 快/慢恢复策略（等待恢复窗 → 重新 `STOPPED → STARTED`），总线一旦受干扰挂死就会**永久掉线再也回不来**。

---

## 五、易错点与排障速查表

| 常见陷阱 | 真实故障现象与根因 | 正确工程对策 |
|---|---|---|
| **1. `STARTED` 前抢发报文** | 上电头 100 ms 报文全丢或 `Can_Write` 返回 `NOT_OK` / `BUSY` | 严格固化 `Can_Init → CanIf_Init → STARTED` 顺序，并用 `BswM` 卡住模式确认门控 |
| **2. 把切模式 API 当同步** | `Can_SetControllerMode` 返回后立刻切业务标志，实际硬件尚在退出 Freeze/同步 | 一切逻辑以 `CanIf_ControllerModeIndication` 回调到达为切换完成唯一判据 |
| **3. 忘了开 `CanIf_SetPduMode`** | 控制器已进 `STARTED`，但应用调用发送静默无反应、也不进邮箱 | 启动及 BusOff 恢复序列中确认已调用 `CanIf_SetPduMode(Ctrl, CANIF_ONLINE)` |
| **4. `SLEEP` 未经 `STOPPED` 过渡** | 直接从 `STARTED` 跳 `SLEEP` 或 `SLEEP` 直跳 `STARTED` 失败，收发器电流降不下来 | 严格按 `STARTED → STOPPED → SLEEP` 与 `SLEEP → STOPPED → STARTED` 状态机路径执行 |
| **5. BusOff 后无人恢复** | 总线短接干扰恢复后节点彻底沉默，必须断电重启才恢复 | 必须集成 `CanSM` 并正确配置 BusOff 恢复计数、快/慢恢复定时与 `CanIf_ControllerBusOff` 透传 |
| **6. `LinIf` 起表早于 `Lin_Init`** | 调度表请求被拒或静默无效，从机全员无响应 | 在启动代码模板中强制 `Lin_Init → LinIf_Init → LinIf_ScheduleRequest` 顺序 |

---

## 六、面试高频题（先独立思考，再点开核对解析）

**Q1：从 `Com` 层调用 `Com_SendSignal` 发一个信号到 CAN 总线，中间经过哪些模块？关键异步节点在哪里？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **下行受理链**：`Com`（信号打包成 I-PDU）→ `PduR`（按路由表转发）→ `CanIf`（查 `PduId → Hth` 映射、核验控制器 `STARTED` 与 PDU `ONLINE` 状态、组 `Can_PduType`）→ `CanDrv`（`Can_Write` 写入硬件发送邮箱/FIFO）。
2. **关键异步断点**：`Can_Write` 返回 `E_OK` / `CAN_OK` **仅代表硬件邮箱已受理**；随后 CAN 控制器在总线上自主完成 ID 仲裁并逐位发出帧（第二阶段）；发完并收到 ACK 后触发 TX 中断，经 **`CanIf_TxConfirmation → PduR_CanIfTxConfirmation → Com_TxConfirmation`** 反向通知上层发送真正完成（第三阶段）。

</details>

**Q2：为什么初始化必须严格遵循 `Can_Init → CanIf_Init → SetControllerMode(STARTED)`，倒过来会怎样？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **`Can_Init` 必须在 `CanIf_Init` 之前**：`CanIf` 的路由配置强依赖 `CanDrv` 的控制器与硬件对象（`Hth/Hrh`）初始化就绪；且 `Can_Init` 故意将控制器留在 `STOPPED`，防止尚未配好滤波器与波特率的半成品状态误上总线。
2. **`STARTED` 必须在最后**：控制器未进入 `STARTED` 前调用 `Can_Write` 会被驱动拒收并报 DET/返回 `NOT_OK`；因此倒置顺序轻则导致启动初期报文大面积丢失，重则触发初始化断言失败。

</details>

**Q3：控制器的 `STOPPED` 和 `SLEEP` 有什么本质区别？两者能直接从 `SLEEP` 切回 `STARTED` 吗？**

<details>
<summary>点击展开参考答案与解析</summary>

- **共同点**：处于 `STOPPED` 和 `SLEEP` 时，CAN 控制器都不参与总线收发。
- **核心差异**：`STOPPED` 时控制器停止工作，但外围与收发器仍常保持供电，可随时响应模式切换；`SLEEP` 则联动收发器切入低功耗待机档位（极低静态电流），等待物理层总线显性唤醒脉冲通过 `EcuM_CheckWakeup → CanIf_CheckWakeup → Can_CheckWakeup → EcuM_SetWakeupEvent` 链路拉醒。
- **状态转换约束**：规范路径要求休眠与唤醒都必须以 `STOPPED` 作为中转站，**禁止 `SLEEP` 直接跳回 `STARTED`**。

</details>

**Q4：调用 `Can_Write` 返回 `CAN_OK`（或 `E_OK`）就代表报文已经成功发到总线上了吗？如果返回 `CAN_BUSY` 该怎么处理？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`CAN_OK` 不代表上线**：它只代表帧数据成功写入硬件邮箱；若总线上正有更高优先级（更小 ID）报文持续占用，该帧仍会在邮箱内等待仲裁。真正发送成功必须以 **`CanIf_TxConfirmation`** 回调为准，且发送日志应将“受理成功”和“确认成功”分开记录。
- **`CAN_BUSY` 是背压信号而非硬件错误**：说明该 `Hth` 对应的硬件发送邮箱全满。正确处理方式是启用 `CanIf` 发送缓冲区（TxBuffer）排队等待 `TxConfirmation` 腾出邮箱后重发，或由上层 `Com` 周期/重发机制兜底，切忌在 `Can_Write` 处死等重试。

</details>

**Q5：为什么明明看到控制器已经 `STARTED`、邮箱也没有满，但上层 `Com` 发报文还是没动静？排障时要查哪两个隐蔽开关？**

<details>
<summary>点击展开参考答案与解析</summary>

优先排查两个极易被忽略的开关：
1. **`CanIf` 的 PDU 模式是否仍在 `CANIF_OFFLINE`**：`CanIf_Init` 后 PDU 模式默认为 `OFFLINE`，必须由 `CanSM` 或启动流程调用 `CanIf_SetPduMode(Ctrl, CANIF_ONLINE)`（或 `CANIF_TX_ONLINE`）后才会把上层请求放行给 `Can_Write`。
2. **`CanIf_ControllerModeIndication` 是否被正确路由回 `CanSM`**：若底层回调未接通，`CanSM` 会认为控制器始终停在 `STOPPED`，进而一直不放开 `CanIf_SetPduMode(ONLINE)`。

</details>

---

## 七、延伸

- [01-CanDrv接口契约](01-CanDrv接口契约.md)：`Hth`/`Hoh` 硬件对象契约与 `CAN_BUSY` 背压机制细节；
- [04-中断与轮询模式](04-中断与轮询模式.md)：确认/指示回调背后的中断 vs `MainFunction` 两种搬运模式取舍；
- [01-从一帧CAN报文说起-车载网络全景](../../../05-汽车网络通讯/00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)：总线物理层与帧结构全景；
- [02-中断优先级实践](../../../02-芯片与体系结构/2-L2进阶/TC377平台/中断系统/02-IR路由与多核分配.md)：TX/RX 中断在多核系统中的落位与分配。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
