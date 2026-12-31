# 02-busoff恢复策略

> 一句话定位：Bus Off 硬件只负责"数够 128 次 11 个隐性位就放你回来"，但什么时候放、放几次、失败了怎么办——是 CanSM 的两级恢复与退避策略说了算，这一篇把软硬件两层恢复掰开对齐。
> 等级：L2 ｜ 前置：[01-错误计数器与状态](01-错误计数器与状态.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 当节点的发送错误计数器 **`TEC ≥ 256`** 时，CAN 控制器硬件会立刻切进 **Bus-Off（总线关闭）** 自断手脚，防止坏节点继续往总线上乱喷显性错误帧。
> 硬件规程规定只需等总线上出现 **`128 × 11` 个连续隐性位**（`500 kbps` 下仅 **`2.816 ms`**）就能复位复活；但在 AUTOSAR 量产车上，软件**偏要人为锁死这个自动复活通道**（如置位 `BOFFREC=1` / 保持 `INIT=1`）——因为硬件故障若在几毫秒内根本没好，让它每隔 2.8 ms 就冲回总线猛撞一顿，只会把全网拖入间歇性崩溃！于是 **`CanSM` 接管导演权**：前几次用 **L1 快恢复（50 ms 量级）** 挽救偶发强干扰，屡战屡败就降速切入 **L2 慢恢复（1000 ms 量级）** 给全网留出喘息空间，沿着 **`CanSM → CanIf → CanDrv / CanTrcv`** 链路受控重启。

---

## 一、先建硬件与状态机直觉：为什么硬件“2.8 ms 就能回”，AUTOSAR 偏要摁住它？

首先要厘清一个极其高频的认知误区：**不是所有报错都会进 Bus-Off**。
- 台架单节点调试时总线上没人回 `ACK`，发送方每次 `TEC +8`，但当 `TEC` 涨到 **`128`（Error Passive）** 后，按照 Bosch CAN 2.0B / ISO 11898-1 Rule 3 Exception 1，仅因缺 `ACK` 报错且被动错误标志期间未见到显性位时，`TEC` **停止累加——单节点永远停在 Error Passive，绝不会进入 Bus-Off**；
- 只有真正发生了**数据/控制/CRC 期间的位错误、TXD 卡显性、两节点同 ID 撞车或严重物理层反射**，`TEC` 才会一路飙升冲破 **`255`（`TEC ≥ 256`）**，触发硬件彻底离网（Bus-Off）。

节点进入 Bus-Off 后会完全静默：不发送报文、不回复 `ACK`、不发错误帧，硬件唯一的动作是监听总线上的 **128 次 11 个连续隐性位**（`128 × 11 = 1408` bit；`500 kbps` 下约 `2.816 ms`，`1 Mbps` 下约 `1.408 ms`）。但芯片对“数满之后怎么办”留了一个关键分叉开关：

| 恢复策略 | 硬件/软件分工 | 典型车规芯片行为与寄存器 | AUTOSAR 工程选择 |
| --- | --- | --- | --- |
| **硬件自动恢复** | 控制器自己数够 `128 × 11` 隐性位后，直接清零 `TEC/REC` 并立刻恢复发送 | NXP S32K FlexCAN：`CTRL1.BOFFREC = 0`（默认自动） | **禁用！** 违背 `[SWS_Can_00274]`，会导致 `CanSM` 与硬件状态错拍 |
| **软件受控恢复** | 硬件进入 Bus-Off 后保持冻结/等待指令；由 `CanSM` 计时到期后显式重启控制器，硬件才开始数 `128 × 11` | S32K FlexCAN：**`CTRL1.BOFFREC = 1`**；TC377 M_CAN：进 Bus-Off 自动锁死 **`CCCR.INIT = 1`**，等软件 `CAN_CS_STARTED` 清 `INIT` | **AUTOSAR 唯一标准方案** |

![AUTOSAR CanSM BusOff 两级恢复流程（对齐 SWS_CanSM）](../../../_assets/svg/CAN-总线错误与恢复-02-busoff恢复策略-01.svg)

`CanSM` 把一次硬件重启拆解为“**先允许接收监听、关断上层发送（`TX_OFFLINE`）等待退避期 → 再放开发送（`ONLINE`）观察稳定窗**”的受控序列：即便硬件其实 `2.8 ms` 就能复位完成，软件依然在 `CANIF_SET_TX_OFFLINE` 状态下把发包阀门牢牢攥住 `BorTimeL1/L2` 再放行，给外部干扰或总线抢占留出干净的隔离窗口。

---

## 二、核心机制拆解：CanSM 两级恢复（L1/L2）、确认判据与整车时序账

### 1. SWS_CanSM 状态机与标准参数算例

按照 AUTOSAR **`SWS_CanSM`** 规范，整个恢复过程由 `CanSM_MainFunction()` 周期推进，没有复杂的指数函数，核心靠**快恢复（L1）+ 慢恢复（L2）**两级时间门控与一个**稳定确认窗（TxEnsured）**协作：

| 标准参数名（`SWS_CanSM`） | 典型示例值 | 工程含义与调度作用 |
| --- | :---: | --- |
| **`CanSMBorTimeL1`** | `50 ms` | **L1 快恢复静默期**：控制器置 `STARTED` 但 `CanIf` 处于 `TX_OFFLINE` 的等待时长，应对瞬时 EMI 掉线（用户几乎无感） |
| **`CanSMBorCounterL1ToL2`** | `3` | **L1 → L2 升级阈值**：连续恢复失败（在确认窗内再次 Bus-Off）达该次数后，从 L1 切换至 L2 |
| **`CanSMBorTimeL2`** | `1000 ms` | **L2 慢恢复周期**：应对持续硬件故障（如线束短路、收发器损坏），拉长间隔防止高频冲击总线 |
| **`CanSMBorTimeTxEnsured`** | `100 ms` | **恢复成功观察窗**：放开 `CANIF_SET_ONLINE` 后，在此窗口内未再触发 Bus-Off 即判定恢复成功 |
| **`CanSMBorTxConfirmationPolling`** | `FALSE / TRUE` | **可选发送确认轮询**：设为 `TRUE` 时，不单靠等待 `TxEnsured` 超时，而要求明确收到驱动 `TxConfirmation`（证明帧已上线且获对端 `ACK`）才判恢复 |
| **`CanSMMainFunctionTimePeriod`** | `10 ms` | `CanSM_MainFunction` 调度步长，所有等待定时器的最小时间分辨率 |

**按上表算一笔整车时序账（集成评审必算）**：
- 每轮 L1 完整周期耗时 ≈ `CanSMBorTimeL1 + CanSMBorTimeTxEnsured = 50 + 100 = 150 ms`；
- 连续 3 轮 L1 均失利升级到 L2，已耗去 **`3 × 150 = 450 ms`**；
- 此后进入 L2，每轮尝试耗时 **`1000 + 100 = 1100 ms`**（累计 2 轮 L2 即已达到 **`2.65 s`**）。
- **关键对齐**：若整车网络管理 `CanNmTimeoutTime` 典型为 **`2.0 s`**，那么当总线持续硬故障超过 2 秒时，**其他正常 ECU 会先判定本节点 NM 超时掉网，而本节点 `CanSM` 仍在 L2 周期重试**！

> [!IMPORTANT]
> **纠偏一条常被误背的“规范伪规则”**：
> 标准 AUTOSAR **`SWS_CanSM` 并不存在“L2 尝试 N 次失败后就永久放弃并自动切回 `NO_COM`”的状态**！只要上层 `ComM` 请求仍保持 `FULL_COMMUNICATION`，`CanSM` 就会在 L2 级别**无限周期重试**，直到总线真正恢复，或上层 `BswM` / `ComM` 依据功能安全策略显式请求切入 `NO_COM`（或触发 ECU 复位）。若 OEM 规范要求 `2^n` 指数退避（如 `10/20/40/80/160 ms`），同样属于集成层或定制 `CanSM` 扩展，对接前必核对 OEM 需求文档。

### 2. 完整跨层调用链：`CanDrv → CanIf → CanSM → CanTrcv / BswM / Dem`

![CanSM 快慢恢复与 TxEnsured 阶段二函数调用链](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch02-14.svg)

> 图：展示 `CanSM_MainFunction` 经两级门控（先切控制器 `STARTED` 并在 `TX_OFFLINE` 等待 `BorTimeL1/L2`，到期后再切 `CANIF_SET_ONLINE`）及 `BorTimeTxEnsured` 稳定观察窗到通知 `BswM/ComM` 恢复 FULL_COM 的完整调用链。注：图中 `CanHL_ModeTransition` 等内部函数属 **Vector MICROSAR 实现示例**，通用 AUTOSAR 标准接口为 `CanIf_SetControllerMode` / `CanIf_SetPduMode`（来源：[《AutoSAR CP开发学习资料》第2章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-2-章-CAN-物理层与总线基础)）

恢复完成后的应用层连锁效应也往往在实车 Trace 中留下清晰指纹（例如 E2E 保护计数器重同步）：

![BusOff 恢复后 E2E Counter 重置 0 的 CANoe Trace 实证](../../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch04-23.png)

> 图：实车 Trace 显示连续 Form Error（BusOff 故障风暴）后节点恢复发送，恢复首帧起 E2E Rolling Counter 重置为 0 并重新递增（来源：[《AutoSAR CP开发学习资料》第4章](../../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-4-章-E2E-端到端保护)）

> [!WARNING]
> **两个极隐蔽的配置陷阱**：
> 1. **开了 `CanSMBorTxConfirmationPolling = TRUE` 却卡死在恢复中**：如果本节点恰好没有配置任何高频周期发送帧（或者在 `TxEnsured` 窗口内恰好没触发 Tx 帧），因为收不到 `TxConfirmation`，即使总线早已修好，`CanSM` 也会永远卡在恢复检查态！必须保证有保底周期帧（如 NM 报文或低频状态帧），否则坚持使用 `CanSMBorTimeTxEnsured` 定时确认机制。
> 2. **`CanTrcv` 收发器状态未协同复位**：部分独立智能收发器（如 TJA1145）发生物理总线故障或局部掉电/TXD Dominant Clamping 锁定后，仅重启 MCU 的 CAN 控制器（`CanIf_SetControllerMode`）并不足以解除收发器侧的 TXD 保护锁；此时需由 `CanSM` / `BswM` 按 `CanSM → CanIf → CanTrcv` 路径检查或切回 `CANTRCV_TRCVMODE_NORMAL` 并清除收发器故障标志。

---

## 三、四步渐进式工程实战：从盲目硬件自愈到 AUTOSAR CanSM + Dem + BswM 闭环

按“**① 裸机错误写法 → ② 禁用硬件自动恢复 → ③ AUTOSAR `CanSM`/`CanIf`/`CanTrcv` 标准联动 → ④ `Dem` + `BswM` 安全降级闭环**”四步推进：

```c
#include "Std_Types.h"

/* ============================================================================
 * 第 1 步（反面教材）：开启硬件自动恢复，或在中断里直接清 INIT 强行上车
 * ============================================================================ */
void Bad_CanBusOffIsr(uint8 ctrlId)
{
    /* 反面做法：ISR 里发现 BusOff 后立刻重启控制器，毫无退避等待！
     * 后果：① 若 CANH/CANL 短接未解除，每 2.8 ms 冲回总线撞一次，全网通信全死；
     *       ② 硬件自行恢复导致 CanDrv 与 CanSM 状态机彻底错拍，ComM 永远不切模式。 */
    Can_SetControllerMode(ctrlId, CAN_CS_STARTED);
}

/* ============================================================================
 * 第 2 步（MCAL 硬件侧前置防线）：关闭自动恢复 + 中断上报 CanIf
 * ============================================================================ */
void CanHw_InitBusOffPolicy(void)
{
    /* S32K FlexCAN: CTRL1[BOFFREC] = 1（禁止硬件自动从 Bus-Off 恢复） */
    /* TC377 M_CAN:  进入 Bus-Off 时硬件自动置 CCCR.INIT = 1 冻结节点，直到软件写 INIT=0 */
}

/* CanDrv 中断检测到硬件 BusOff 标志后，只负责冻结与上报，绝不擅自重启 */
void CanDrv_BusOffIsrHandler(uint8 controllerId)
{
    /* 1. 清除芯片 BusOff 中断挂起标志，确保软件未指令前不发送任何帧 */
    /* 2. 沿标准上行契约上报：CanDrv -> CanIf -> CanSM */
    CanIf_ControllerBusOff(controllerId);
}

/* ============================================================================
 * 第 3 步（AUTOSAR CanSM 核心调度骨架）：SILENT_COM 隔离 + 两级退避 + ONLINE 核验
 * ============================================================================ */
void CanSM_ControllerBusOff(uint8 controllerId)
{
    /* 1. 通知上层切换为 SILENT_COM（停止继续往底层塞发送请求） */
    ComM_BusSM_ModeIndication(controllerId, COMM_SILENT_COMMUNICATION);
    BswM_CanSM_CurrentState(controllerId, CANSM_BSWM_BUS_OFF);

    /* 2. 挂起通信类 DTC（Dem 内部做去抖或立即记 FAILED，视 OEM 规范） */
    Dem_SetEventStatus(DemConf_DemEventParameter_CAN_BUSOFF, DEM_EVENT_STATUS_PREFAILED);

    /* 3. 请求重开控制器准备数 128x11 隐性位，同时锁死 CanIf 发送通路 */
    (void)CanIf_SetControllerMode(controllerId, CAN_CS_STARTED);
    (void)CanIf_SetPduMode(controllerId, CANIF_SET_TX_OFFLINE);
    /* 若配了关联收发器，CanSM 启动/模式序列同步通过 CanIf_SetTrcvMode(trcvId, CANTRCV_TRCVMODE_NORMAL) 确保物理链路就绪 */

    /* 4. 依据当前连续 BusOff 次数装填 BorTimeL1（50ms）或 BorTimeL2（1000ms）定时器 */
}

/* CanSM_MainFunction 周期轮询到达 BorTimeL1/L2 后： */
void CanSM_OnRecoveryTimerExpired(uint8 controllerId)
{
    /* 放行发送通路并开启 BorTimeTxEnsured（100ms）或等待 TxConfirmation */
    (void)CanIf_SetPduMode(controllerId, CANIF_SET_ONLINE);
}

/* 若在 BorTimeTxEnsured 观察窗内平安度过（且若启用轮询确认也已收到 TxConfirmation）： */
void CanSM_OnRecoveryConfirmed(uint8 controllerId)
{
    /* 清零 L1->L2 计数器，恢复 FULL_COM，并将 DTC 置 PASSED（恢复后售后可区分偶发 vs 持续故障） */
    ComM_BusSM_ModeIndication(controllerId, COMM_FULL_COMMUNICATION);
    BswM_CanSM_CurrentState(controllerId, CANSM_BSWM_FULL_COMMUNICATION);
    Dem_SetEventStatus(DemConf_DemEventParameter_CAN_BUSOFF, DEM_EVENT_STATUS_PASSED);
}

/* ============================================================================
 * 第 4 步（BswM / 功能安全降级闭环）：持续 L2 失败超时后的整车保护策略
 * ============================================================================ */
void BswM_HandlePersistentBusOff(boolean l2TimeoutExceeded)
{
    /* 标准 CanSM 不会主动放弃 L2 重试；若整车安全概念要求故障超限后降级/休眠/复位： */
    if (l2TimeoutExceeded != FALSE) {
        /* 例如切入 Limp-Home 安全状态、请求 ComM 释放通道进入 NO_COM 或由 EcuM 安排复位 */
        (void)ComM_RequestComMode(ComMConf_ComMUser_BusOffSafe, COMM_NO_COMMUNICATION);
    }
}
```

> [!CAUTION]
> **两条汽车软件 Bus-Off 红线**：
> 1. **严禁把 Error Passive（`TEC ≥ 128`）误报为 Bus-Off DTC**：Error Passive 节点仍在正常收发只是不再打断总线（甚至单节点台架缺 ACK 就会停在 `TEC=128`）；只有真正进入 `BUSOFF` 档位才能上报通信关闭 DTC（如 `U1000`），且恢复成功后必须置 `PASSED`。
> 2. **严禁在启用 `CanSM` 时遗漏关闭硬件自动恢复**：`BOFFREC=0` 会让底层在 `CanSM` 还没切完 `STARTED → TX_OFFLINE → ONLINE` 时抢先重发，轻则丢失 L1/L2 退避保护、重则导致 `ComM`/`BswM` 模式永久锁死在恢复态。

---

## 四、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. Bus-Off 后总线上“闪进闪出”** | 每几十毫秒就爆一波错误帧把全网拖瘫 | 根因未除且 L1 等待配太短；拉长 `BorTimeL1/L2` 并先抓 Trace 定位物理故障源 |
| **2. `CanSM` 卡在恢复中但节点已在发帧** | CanSM 一直停在 `BUS_OFF` 态不通知 `FULL_COM`，实际上总线上帧在正常跑 | 硬件自动恢复位（如 FlexCAN `BOFFREC=0`）未关，与 CanSM 状态序列错拍 |
| **3. 恢复成功后信号全是失效值** | 帧发出来了，但上层 `Com` 仍保持替代值/死值 | 检查 `CanSM → ComM → BswM → Com` 链路，确保 `FULL_COM` 恢复后重启 Rx Deadline 监控 |
| **4. 误把 Error Passive 当 Bus-Off 上报** | 产线端检 Bus-Off DTC 大量误报，实际只是偶发干扰或单节点上电缺 ACK | `Dem` DTC 只绑 `CanSM_ControllerBusOff`；Error Passive 另作统计或健康指标 |
| **5. Bus-Off 恢复中引发全车 NM 假掉网** | 其他 ECU 误判本节点失联并触发级联通讯丢失 DTC | 对账 `L1` 升级耗时 + `L2` 周期与 `CanNmTimeoutTime`（`2 s`），并与 OEM 确认恢复期 NM 豁免规则 |
| **6. 开轮询确认却长期卡住不恢复** | 启用 `CanSMBorTxConfirmationPolling` 但观察窗内恰好无 Tx 帧，永远等不到确认 | 确保至少有一帧低频周期发送报文，或改用基于 `CanSMBorTimeTxEnsured` 的纯定时确认 |

---

## 五、面试高频题（先独立思考，再点开核对解析）

**Q1：Bus-Off 的硬件恢复条件是什么？既然硬件自己能回网，为什么 AUTOSAR 还要由软件（CanSM）做两级恢复？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **硬件恢复条件**：CAN 控制器离开 Bus-Off 回到 Error Active 并清零 `TEC/REC` 的物理条件是：**在总线上连续检测到 `128` 次 `11` 个连续隐性位**（共 `1408` 位时间，`500 kbps` 下约 `2.816 ms`）。
2. **软件受控价值**：硬件故障（如短路、TXD 卡显性、线束接触不良）不可能在 2.8 ms 内自愈。如果放任硬件自动重启，故障节点会每隔几毫秒冲回总线疯狂制造错误帧，引发全网通信瘫痪。AUTOSAR `[SWS_Can_00274]` 强制禁用硬件自动恢复，改由 `CanSM` 在 **`STARTED + TX_OFFLINE`** 下按 L1/L2 退避等待，并统一协调 `ComM`/`BswM`/`Dem` 模式与故障上报，确保全网安全且有据可查。

</details>

**Q2：请说出 `CanSM` 两级恢复策略的核心参数及其分别的作用，如果 L2 一直恢复不了，CanSM 会自动放弃吗？**

<details>
<summary>点击展开参考答案与解析</summary>

- **核心参数**：
  - `CanSMBorTimeL1`：L1 快恢复等待时长，应对瞬时干扰；
  - `CanSMBorCounterL1ToL2`：连续 L1 恢复失败达到该阈值后升级至 L2；
  - `CanSMBorTimeL2`：L2 慢恢复周期，大幅降低持续故障对总线的重试冲击；
  - `CanSMBorTimeTxEnsured`：切回 `CANIF_SET_ONLINE` 后无新 Bus-Off 的稳定观察窗（可选配 `CanSMBorTxConfirmationPolling` 强制核验真实发送确认）；
  - `CanSMMainFunctionTimePeriod`：`CanSM_MainFunction` 调度周期。
- **是否会主动放弃**：**不会**。按照标准 `SWS_CanSM`，只要上层 `ComM` 仍保持 `FULL_COMMUNICATION` 请求，`CanSM` 就会在 L2 周期上持续重试；只有上层 `ComM`/`BswM` 依据功能安全降级逻辑主动请求 `NO_COM` 或触发 `EcuM` 复位时才会停止重试。

</details>

**Q3：为什么单节点在台架上发报文收不到 ACK，最终只停留在 Error Passive 而不是进 Bus-Off？**

<details>
<summary>点击展开参考答案与解析</summary>

这是 Bosch CAN 2.0B / ISO 11898-1 **Rule 3 Exception 1** 的经典细节：单个节点发不出帧且没人回 `ACK` 时，起初每帧 `TEC +8`，连续 16 帧后 `TEC` 达到 **`128`** 进入 **Error Passive**；进入 Error Passive 后，如果节点继续仅因“未收到显性 ACK”报错误，且在发送 6 位**被动错误标志（隐性）期间未检测到显性位**，`TEC` **不再继续递增**。因此单节点不会进入 Bus-Off（`TEC ≥ 256`），而是停在 Error Passive 不断重发同一帧；直到对端节点接通或开启控制器的自发自收环回测试才会恢复。

</details>

**Q4：Bus-Off 期间与恢复前后，应该怎么联动 `Dem`、CAN 收发器（`CanTrcv`）以及 E2E 模块？**

<details>
<summary>点击展开参考答案与解析</summary>

- **Dem**：在 `CanSM_ControllerBusOff`（或按 OEM 要求升级至 L2）时置 `EVENT_FAILED`/`PREFAILED` 记通信关闭 DTC（如 `U1000`），待 `TxEnsured` 窗口安全度过恢复成功时置 `EVENT_PASSED`，以区分历史闪断与当前永久故障；
- **CanTrcv**：当收发器出现过温保护或 TXD 超时锁定等物理异常时，仅重启 CAN 控制器不够，需经 `CanSM → CanIf → CanTrcv` 路径复位或重设收发器 `NORMAL` 模式；
- **E2E**：Bus-Off 期间 `Com` 停止发送使对端检测到 E2E 超时；恢复 `FULL_COM` 后首帧发出时需确保 Counter 按当前状态重建（或依 OEM 策略重置计数），防止对端误判序列跳变。

</details>

**Q5：为什么实车项目常常需要把 CanSM 的恢复耗时预算与 NM 超时做对表？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 `L1` 升级耗时 = `CanSMBorCounterL1ToL2 × (CanSMBorTimeL1 + CanSMBorTimeTxEnsured)`，再加上每轮 `L2` 周期 `CanSMBorTimeL2 + CanSMBorTimeTxEnsured`。如果 `L1` 参数较大或一旦切入 `L2`（典型 `1 s` 级），恢复总停发时间极易超过网络管理超时（典型 `2 s`），导致全车其他正常 ECU 误以为本节点已经掉电睡眠并触发网络级联报错或停发关联报文。因此必须在通讯栈设计期统算时间轴并明确 OEM 对恢复期内 NM 超时的容忍策略。

</details>

---

## 六、延伸

- [01-错误计数器与状态](01-错误计数器与状态.md)——Bus Off 从哪来：TEC/REC 的记过簿
- [03-排障实录](03-排障实录.md)——三个真实 BusOff/Error Passive 案件的完整复盘
- [CanDrv接口契约](../../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)——BusOff 通知回调在驱动接口的形态
- [从一帧CAN报文说起-车载网络全景](../../../00-入门导读/01-从一帧CAN报文说起-车载网络全景.md)——恢复策略在整个通讯栈里的位置
