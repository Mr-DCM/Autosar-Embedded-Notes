# 02-AUTOSAR-NM状态机

> 一句话定位：把 CanNm 的"三模式三状态"画成一张能背下来的图——网络管理的配置项 90% 都是在给这张图的每条边定时间。
> 等级：L2 ｜ 前置：[01-OSEK-NM](01-OSEK-NM.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 整车熄火下电后，几十颗 ECU 怎么协调“谁先睡、谁还在工作、什么时候全网同时闭眼”？
> 早期 OSEK NM 靠“全网建一个逻辑环传令牌”，一旦有个节点拔插或坏掉，建环排错就非常脆弱；**AUTOSAR `CanNm` 直接换成极简的“无主民主投票制”**：每个想干活的节点周期喊一句 **`NM 报文`（我还醒着！）**；不想干活的节点就闭嘴听别人喊（`Ready Sleep`）；直到全网**最后一个干活的也闭嘴**，大家同时读秒 **`CanNmTimeoutTime`（典型 `2 s`）→ 进 `Prepare Bus-Sleep` 再静默缓冲 `CanNmWaitBusSleepTime`（`750 ms`）→ 全车同一节奏落睡 `Bus-Sleep`**！

---

## 一、先建架构直觉：无主节点的“民主广播”，三模式三状态各管什么？

AUTOSAR NM 彻底抛弃了中心主节点与逻辑令牌环，所有 ECU 运行着**完全对称的“Keep-Alive 保活定时器 + 五态迁移机”**。只要总线上还有任意 1 帧别人的 NM 报文到达，本节点的保活定时器就会被重置刷新；只有全网所有节点都释放网络需求并停止广播 NM 报文，共同超时才会把全网平滑带入休眠。

![CanNm 状态机官方迁移图（Network Mode 三子态 + Bus-Sleep/Prepare Bus-Sleep）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-3.png)

> 图：CanNm 官方五态状态迁移图，完整标出各迁移边的触发事件、条件与动作（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

![CanNm 状态机结构速览](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-4.svg)

> 图：CanNm 三模式三状态结构速览，标明主被动进 RMS 的发包差异及 Com active 区间（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

把 **三大模式（Modes）** 和 Network Mode 内部的 **三大子状态（States）** 的通信权限排成一张表，90% 的调度逻辑就一目了然了：

| 宏观模式 | 内部子状态 | 应用报文（`Com`）收发 | NM 报文发送 | 过期超时 `CanNmTimeoutTime` 行为 | 核心角色一句话 |
| --- | --- | :---: | :---: | --- | --- |
| **Bus-Sleep Mode (`BSM`)** | — | ✘ 停收停发 | ✘ 不发 | 定时器关闭 | **深睡省电**：通道通知下电，MCU 可睡，靠收发器硬件监听总线唤醒 |
| **Network Mode** | **`Repeat Message State (RMS)`** | ✔ 正常通信 | **✔ 周期广播** | **仅重启定时器 + 报 DET**（**绝不跳 PBSM！**） | **醒来点名缓冲**：刚上电/被唤醒或收到 RMR=1 时刷一阵 NM，确保全网相互看见 |
| **Network Mode** | **`Normal Operation State (NOS)`** | ✔ 正常通信 | **✔ 周期广播** | **仅重启定时器 + 报 DET**（**绝不跳 PBSM！**） | **本节点主动需要总线**：自己还要干活，继续定时喊“别睡” |
| **Network Mode** | **`Ready Sleep State (RSS)`** | ✔ 正常通信 | **✘ 停止发送** | **超时直接迁出到 `PBSM`！** | **本节点不想干了但还在旁听**：如果别人都还在喊，就继续陪着收发；没人喊才开始倒数退场 |
| **Prepare Bus-Sleep Mode (`PBSM`)** | — | ✘ `Com` 停止通信 | ✘ 不发 | 改为倒数 **`CanNmWaitBusSleepTime`** | **临睡前最后缓冲窗**：不再发包但再等几百毫秒，防止在途尾帧/延迟唤醒导致不同步 |

---

## 二、核心机制拆解：RMS 快发差异、NM PDU / CBV 与五态精确迁移表

### 1. Repeat Message State（RMS）的三重价值与两项极易混淆的快发参数

RMS 看似是进入 `NOS/RSS` 前“多等的一站”，实际上它解决了分布式系统醒来时最棘手的三大问题：① **唤醒抗抖**（刚上电时收发器/时钟/总线可能尚未稳定，快刷确保全网看见）；② **互相发现**（迟醒节点能靠彼此的 RMS 广播对齐网络视图）；③ **全网重同步**（任何节点主动发 `RMR = 1` 可把全网从 `NOS/RSS` 拉回 `RMS` 重新点名，见下文实测图）。

工程上**务必精准区分两个名字极其相似的 SWS 快发参数**：

| 参数 / 位域 | AUTOSAR SWS 依据 | 精确触发条件与行为边界 |
| --- | --- | --- |
| **`CanNmImmediateNmTransmissions > 0` + `CanNmImmediateNmCycleTime`** | `SWS_CanNm_00334` | 当本节点**主动唤醒**从 `BSM` 或 `PBSM` 迁入 `RMS` 时，**跳过 `CanNmMsgCycleOffset`** 错峰等待，立即按较短的 `CanNmImmediateNmCycleTime`（如 `10～20 ms`）连发 `N` 帧 NM PDU，随后恢复 `CanNmMsgCycleTime` |
| **`CanNmImmediateRestartEnabled`** | `SWS_CanNm_00122` | **仅作用于 `PBSM` 态**！当节点正处于 `Prepare Bus-Sleep Mode` 时收到网络请求（`CanNm_NetworkRequest`），异步**立即重发 1 帧 NM PDU** 并迁回 `RMS`，不等待常规周期 |
| **常规 / 被动进 RMS（`CanNmMsgCycleOffset`）** | 常规机制 | 若为被动唤醒（收到总线 NM 报文）或未开立即快发，进 `RMS` 后需先等自身节点的 `CanNmMsgCycleOffset` 错峰偏移，再按 `CanNmMsgCycleTime` 发送（见下图 `ch05-5.png`） |

![RMS 常规发送行为：Msg Cycle Offset 后按周期发](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-5.png)

> 图：被动唤醒或常规进入 RMS 后先等待 `Msg Cycle Offset` 错峰，再按 `Msg Cycle Time` 周期发包（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

### 2. NM 报文布局与 CBV 位定义（AUTOSAR R20-11）

NM 报文典型 `DLC = 8`（CAN ID 通常在 OEM 指定网段内，如 `0x400～0x4FF`，等于基地址 `+ Source Node ID`）：

![NM PDU 布局：Byte0=SNI、Byte1=CBV、Byte2～n=User Data](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-1.png)

> 图：AUTOSAR NM PDU 三段字节布局，SNI 与 CBV 字节位置可配，其余字节为 User Data（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

![Control Bit Vector 位定义（Vector CanNm TR 官方表）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch05-2.png)

> 图：Vector CanNm TR 官方 CBV 控制位向量定义，各位生效取决于对应特性开关是否使能（来源：[《AutoSAR CP开发学习资料》第5章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)）

| Byte / Bit 位置 | 字段名称 | 工程语义与极易混淆的细节 |
| --- | --- | --- |
| `Byte0`（可配） | **`SNI`（Source Node ID）** | 节点唯一身份标识（`0x00～0xFF`，由 OEM 分配，严禁冲突） |
| `Byte1.Bit0` | **`RMR`（Repeat Message Request）** | **`1` = 主动请求全网重同步进入 `RMS`**。**纠偏：并非每次进 RMS 都自动置 `1`**，而是在 `NOS`/`RSS` 态主动调用 `CanNm_RepeatMessageRequest()` 时置 `1`（依据：项目手册第 5 章，[来源](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-5-章-网络管理)） |
| `Byte1.Bit1` | **`PNSR`（PN Shutdown Request）** | 部分网络（Partial Networking）PNC 同步关闭请求位 |
| `Byte1.Bit3` | **`NM Coordinator Sleep Ready`** | 跨多网段 NM 协调器用于同步推进睡眠 |
| `Byte1.Bit4` | **`AWB`（Active Wakeup Bit）** | **`1` = 主动唤醒**（本节点功能/KL15/本地开关触发）；**`0` = 被动唤醒**（被总线报文叫醒） |
| `Byte1.Bit6` | **`CRI / PNI`（Partial Network Info）** | `1` = 表明 `User Data`（典型 `Byte2～7`）中携带有效 PNC 位图（详见 [04-部分网络](04-部分网络.md)） |
| `Byte2～7` | **`User Data`** | 若开启 PN 则放 PNC 请求位图；否则放 OEM 自定义唤醒原因码或填 `0x00` |

![Node Detection 测试结果（RMR 触发全网回 RMS）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-75.png)

> 图：CANoe 实测 Trace 显示节点发出 `01 41`（CBV Bit0 RMR=1）后，触发全网节点（如 `33 40`）重同步回 RMS（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

### 3. 五态完整迁移触发条件全表

| 当前状态 | 目标状态 | 触发条件 | 核心驱动定时器 / API |
| --- | --- | --- | --- |
| `Bus-Sleep Mode` | `RMS` | 本地调用 `CanNm_NetworkRequest`（主动唤醒）或收到 NM 报文（被动唤醒经 `CanNm_RxIndication`） | 通知 `Nm_NetworkMode()`；主动且配立即快发时触发 `ImmediateNm` |
| `RMS` | `NOS` | `RMS` 定时器到期 **且** 当前存在网络请求 | **`CanNmRepeatMessageTime`** |
| `RMS` | `RSS` | `RMS` 定时器到期 **且** 无网络请求（已 `NetworkRelease`） | **`CanNmRepeatMessageTime`** |
| `NOS` | `RMS` | 收到总线上其他节点 `RMR = 1` 的 NM 报文，或本地调用 `CanNm_RepeatMessageRequest()` | 重置 `RMS` 定时器 |
| `NOS` | `RSS` | 本地不再需要通信，调用 `CanNm_NetworkRelease()`（停止自发 NM 报文） | — |
| `RSS` | `NOS` | 本地再次产生通信需求，调用 `CanNm_NetworkRequest()` | 立即恢复 NM 报文发送 |
| **仅 `RSS`** | **`PBSM`** | **NM-Timeout 到期**：在 `CanNmTimeoutTime` 内未收到（也未发送）任何 NM 报文 | **`CanNmTimeoutTime`** |
| `PBSM` | `RMS` | 总线突然又收到 NM 报文，或本地再次调用 `CanNm_NetworkRequest()` | 通知 `Nm_NetworkMode()` |
| `PBSM` | `BSM` | 等待总线静默缓冲期到期，无新 NM 报文亦无网络请求 | **`CanNmWaitBusSleepTime`** → 触发 `Nm_BusSleepMode()` |

> [!WARNING]
> **一条必考且最容易弄混的状态机细节**：
> **`CanNmTimeoutTime` 定时器在 `RMS` 和 `NOS` 态下一样在运行（每收/发 NM 帧刷新），但在这两个状态下即使超时了，状态机也【绝对不会】跳去 `PBSM`！** `RMS`/`NOS` 下 NM-Timeout 到期的标准行为仅仅是“**重装定时器 + 触发 DET 错误 `CANNM_E_NETWORK_TIMEOUT`**”（说明可能总线发不出/硬件异常）。**唯有处于 `Ready Sleep State (RSS)` 时，NM-Timeout 到期才会真正将状态机推进 `Prepare Bus-Sleep Mode`！**

---

## 三、四步渐进式工程实战：CanNm 核心配置与上下电睡眠联动链

### 1. CanNm 配置四件套 + 关键工程属性表

| 配置项 | 含义与归属 | 典型参考值 | 常见配置踩坑 |
| --- | --- | :---: | --- |
| **`CanNmTimeoutTime`** | 仅 `RSS` 态无任何 NM 报文进 `PBSM` 的判定窗 | `2000 ms` | 未 ≥ 数倍周期，或不同 ECU 不一致导致震荡 |
| **`CanNmRepeatMessageTime`** | `RMS` 停留时长 | `1600 ms` | 过短导致唤醒不同步，过长导致唤醒后持续刷屏 |
| **`CanNmWaitBusSleepTime`** | `PBSM` 落睡前的最后缓冲窗 | `750 ms`（常见 `500～2000 ms`） | 各 ECU 不一致导致有的睡了有的还醒着，暗电流超标 |
| **`CanNmMsgCycleTime`** | Network 态 NM 周期发送间隔 | `100 ms`（常见 `100/200/390 ms`） | 跨 ECU 不一致或与 `TimeoutTime` 比值太小易丢帧误睡 |
| **`CanNmNodeId`** | 本节点 `SNI`（0x00～0xFF） | OEM 唯一分配 | 两颗 ECU 配成同一个 Node ID 直接互相认错报文 |
| **NM 报文 CAN ID（归属 `CanIf`）** | **`CanIf` Tx/Rx PDU CAN ID**（非 `SWS_CanNm` 参数） | `0x400～0x4FF` | 误在 CanNm 里找 CAN ID 字段，或与诊断/应用 ID 撞车 |
| **`CanNmPassiveModeEnabled`** | 被动节点：只收 NM 维持醒着但不发 NM | `FALSE`（特殊监听节点 `TRUE`） | 业务 ECU 误开成 `TRUE`，该节点永不发 NM 导致全网误睡 |
| **`CanNmActiveWakeupBitEnabled`** | 主动唤醒时将 `CBV.Bit4 (AWB)` 置 `1` | `TRUE` | 漏开此开关导致整车电源测试无法追踪谁主动唤醒总线 |
| **`CanNmPnEnabled`** | 是否开启部分网络 PNC 位图过滤 | 按项目（详见 [04-部分网络](04-部分网络.md)） | 未开启却带 PNC 字节，导致全局唤醒或休眠失效 |
| **`CanNmMainFunctionPeriod`** | `CanNm_MainFunction()` 轮询周期 | `10～20 ms` | 周期过大导致实际超时被网格化偏差一整拍 |

### 2. 四步渐进式代码与 AUTOSAR 休眠唤醒链路（`ComM ↔ Nm ↔ CanNm ↔ BswM ↔ EcuM`）

```c
#include "Std_Types.h"

/* ============================================================================
 * 第 1 步（反面教材）：应用层绕开 ComM 直接死锁 CanNm_NetworkRequest()
 * ============================================================================ */
void Bad_AppKeepAwake(void)
{
    /* 反面做法①：SWC 直接调底层 CanNm_NetworkRequest()，绕过 ComM 用户仲裁统计！
     * 后果：ComM 以为没人用总线了，或者调试代码残留忘记调用 Release，导致整车永久不休眠（静态电流超标）！ */
    (void)CanNm_NetworkRequest(0u);
}

/* ============================================================================
 * 第 2 步（规范唤醒与请求路径）：应用通过 ComM User 请求 FULL_COM → Nm → CanNm
 * ============================================================================ */
void App_ManageNetworkDemand(boolean needBusActive)
{
    if (needBusActive != FALSE) {
        /* 1. 合法路径：应用/BswM 只对 ComM 提出通信请求（ComM 内部做多用户计数仲裁） */
        /* 2. ComM 进而触发 Nm_NetworkRequest() → CanNm_NetworkRequest()：
         *    - 若当前在 BSM/PBSM：主动唤醒进入 RMS，置位 AWB=1，并按 ImmediateNm 快速连发；
         *    - 若当前在 RSS：立刻切回 NOS 重新广播 NM PDU。 */
        (void)ComM_RequestComMode(ComMConf_ComMUser_AppCtrl, COMM_FULL_COMMUNICATION);
    } else {
        /* 3. 本模块干完活后释放通道：若所有 ComMUser 均释放，ComM 调 Nm_NetworkRelease() →
         *    CanNm_NetworkRelease()，节点由 NOS 退回 RSS（停发 NM 报文，开始静候全网收工）。 */
        (void)ComM_RequestComMode(ComMConf_ComMUser_AppCtrl, COMM_NO_COMMUNICATION);
    }
}

/* ============================================================================
 * 第 3 步（被动唤醒与诊断唤醒闭环）：总线来帧 → CanTrcv/CanIf → EcuM → ComM
 * ============================================================================ */
/*
 * 物理总线上一帧 NM 报文（或任意有效唤醒帧）到达处于 Sleep 模式的收发器：
 *   CanTrcv 触发 INH/唤醒中断 → EcuM_CheckWakeup() 校验有效唤醒源 →
 *   EcuM_SetWakeupEvent() → BswM / ComM_EcuM_WakeUpIndication() →
 *   CanNm 被动拉入 RMS（注意：此时 CBV.Bit4 AWB=0 表示被动唤醒，不抢风头！）
 */

/* ============================================================================
 * 第 4 步（全网落睡 BswM/EcuM 下电回调链）：CanNm → Nm → ComM → CanSM/CanTrcv → EcuM
 * ============================================================================ */
/* 当节点处于 RSS 且 CanNmTimeoutTime 到期 → 进入 PBSM → WaitBusSleepTime 到期： */
void CanNm_OnWaitBusSleepExpired(NetworkHandleType nmChannelHandle)
{
    /* 1. CanNm 状态切入 Bus-Sleep Mode，调用标准回调链向上汇报： */
    Nm_BusSleepMode(nmChannelHandle);
    /*    Nm 内部转发调用：ComM_Nm_BusSleepMode(nmChannelHandle)
     *    ComM 确认释放通道后命令 CanSM_RequestComMode(COMM_NO_COMMUNICATION) →
     *    CanSM 停止 CanDrv 控制器、将 CanTrcv 置入 STANDBY/SLEEP 监听模式 →
     *    BswM 确认所有通道落睡、NvM_WriteAll 落盘完毕 → EcuM 执行 GoSleep/MCU 下电！ */
}
```

> [!CAUTION]
> **两条整车下电测试绝对红线**：
> 1. **严禁全网不同 ECU 的四件套超时参数各自拍脑袋**：只要节点 A 的 `CanNmTimeoutTime` 配 `1.5 s` 而节点 B 配 `2.0 s`，在 B 停发后 A 提前进 `PBSM` 但 B 或其它节点尾包/错峰再刷过来又把 A 拽回 `RMS`，整个车辆总线在休眠前就会反复出现**“睡-醒-睡”乒乓震荡**！必须严格对齐 OEM 参数表；
> 2. **量产前必须审查所有的 `ComM_RequestComMode(FULL_COM)` 与诊断 `TesterPresent` 保持条件**：任何一处遗漏释放（Release）、外设引脚电平假唤醒或调试残留请求，都会让该 ECU 死卡在 `NOS`，一个人拉着全车几十个模块通宵不睡，直接把 12V 蓄电池放亏电！

---

## 四、易错点与陷阱速查表

| 常见陷阱 | 真实触发场景与后果 | 正确避坑做法 |
| --- | --- | --- |
| **1. 超时与等待参数全网不统一** | 各节点进入 `PBSM`/`BSM` 时间错拍，互相拉醒造成总线睡眠震荡或尾电流超标 | 四件套参数以 OEM 通信矩阵为唯一基准，集成测试阶段抓全网同步落睡时间差 |
| **2. 把 `RSS` 状态当成“已经休眠”** | 一看到 `CanNm_NetworkRelease()` 就提前关闭 ADC/通信外设，导致新请求延迟超标 | 牢记 `RSS` 仍在 `Network Mode`，`Com` 收发照常运行，仅停发 NM 报文 |
| **3. 混淆 `ImmediateNm` 与 `ImmediateRestart`** | 期望从 `BSM` 主动唤醒连发 3 帧却配了 `CanNmImmediateRestartEnabled` | 从 `BSM`/`PBSM` 快发连发靠 `CanNmImmediateNmTransmissions > 0`；`ImmediateRestart` 仅管 `PBSM` 异步发首帧 |
| **4. 网关漏转发跨网段 NM 报文** | A 网段还在工作，B 网段看不到 A 的 NM 报文自行超时休眠（或反向拖死） | 跨网段需明确网关路由规则或部署 NM Coordinator 协调多网段同步睡醒 |
| **5. 误解 `CBV.Bit0 (RMR)` 的置位时机** | 测试用例以为只要进 `RMS` 就必发 `RMR=1`，抓包发现居然是 `0` | 只有主动调用 `CanNm_RepeatMessageRequest()` 时 `RMR` 才置 `1`；常规/唤醒进 `RMS` 时 `RMR=0` |
| **6. 主函数周期量化导致时间漂移** | `CanNmMainFunctionPeriod = 20 ms` 时参数微调 `5 ms` 完全不生效 | 按调度周期对齐定时器网格，并核对实测超时误差是否满足 OEM 容差（典型 `±10%`） |

---

## 五、面试高频题（先独立思考，再点开核对解析）

**Q1：AUTOSAR NM 的“三模式、三状态”分别是什么？哪几个状态下节点会发送 NM 报文、哪几个状态下 `Com` 报文正常通信？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **三大模式与三大子状态**：
   - **Bus-Sleep Mode（`BSM`）**：总线睡眠态；
   - **Prepare Bus-Sleep Mode（`PBSM`）**：预睡眠缓冲态；
   - **Network Mode（网络模式）**：包含三个子状态——**`Repeat Message State (RMS)`**、**`Normal Operation State (NOS)`**、**`Ready Sleep State (RSS)`**。
2. **通信权限边界**：
   - **应用层 `Com` 报文**：整个 `Network Mode`（即 **`RMS`、`NOS`、`RSS` 三者全部**）均保持正常收发；`PBSM` 与 `BSM` 停止 `Com` 通信。
   - **NM 管理报文**：仅在 **`RMS` 和 `NOS`** 下主动周期发送；进入 `RSS` 后停止自发 NM 报文（但继续接收）。

</details>

**Q2：既然有了 `NOS` 和 `RSS`，为什么 AUTOSAR NM 一定要设计一个看似多余的 `Repeat Message State (RMS)`？**

<details>
<summary>点击展开参考答案与解析</summary>

`RMS` 承担了分布式无主网络唤醒时的**点名同步缓冲**职责：
1. **唤醒稳定性兜底**：刚唤醒上电瞬间硬件与总线未完全就绪，通过 `RMS` 周期发包（及可选 `ImmediateNm` 快发）确保全网每颗节点都能可靠收到“我醒了”；
2. **相互发现**：新上线或唤醒较慢的 ECU 通过监听别人的 `RMS` 报文快速对齐当前总线活跃态势；
3. **强制重同步**：当有节点在 `NOS`/`RSS` 态主动调用 `CanNm_RepeatMessageRequest()` 发出 **`CBV.Bit0 (RMR=1)`** 时，全网所有收到该报文的节点都会被重新拉回 `RMS` 重新点名确认，避免个别节点状态漂移。

</details>

**Q3：节点怎么判断“全网所有 ECU 都准备好了，可以一起进睡眠”？为什么 `NOS` 态下 `CanNmTimeoutTime` 到期不会跳进 `PBSM`？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **全网共睡机制**：AUTOSAR NM 没有中央控制器也没有“同意睡眠确认帧”，而是**超时推断**——所有想工作的节点都在喊 NM 报文，每个节点自己只要不想工作就通过 `CanNm_NetworkRelease()` 退入 `RSS` 闭嘴。当全网最后一颗节点也进入 `RSS` 后，总线上彻底再无 NM 报文出现，全网所有节点同步数满 **`CanNmTimeoutTime`** 一起进入 `PBSM`，再等 **`CanNmWaitBusSleepTime`** 后同步跌入 `Bus-Sleep Mode`。
2. **`NOS` 不跳 `PBSM` 的原因**：处于 `NOS` 态表明**本节点自身还强烈要求保持总线通信**（尚未调用 `NetworkRelease`），哪怕物理总线临时异常没收到自己的 TxConfirmation 或其他节点的帧，本节点也绝不应该在自己还需要通信时擅自退网——因此标准规定在 `RMS` 和 `NOS` 下 NM-Timeout 到期仅重载定时器并向 `DET` 报错，**仅在 `RSS` 态下超时才迁往 `PBSM`**。

</details>

**Q4：请解释 `CBV`（Control Bit Vector）中的 `AWB` 位和 `RMR` 位分别有什么工程用途？**

<details>
<summary>点击展开参考答案与解析</summary>

- **`AWB`（Bit4，Active Wakeup Bit）**：`1` 表示本节点属于**主动唤醒**（由本地功能信号、KL15 点火或传感器中断唤醒总线），`0` 表示被总线上其他节点的报文**被动唤醒**。整车静态电流超标或半夜“幽灵唤醒”排障时，靠 CANoe 抓取首帧 NM 报文的 `AWB=1` 就能一秒锁定“是谁半夜把车叫醒的”。
- **`RMR`（Bit0，Repeat Message Request）**：在 `NOS`/`RSS` 下主动调用 `CanNm_RepeatMessageRequest()` 时置 `1`，用于在诊断/节点在线检测（Node Detection）场景中把全网活跃节点拉回 `RMS` 报出各自节点 ID。注意常规/唤醒进 `RMS` 时 `RMR` 默认保持 `0`。

</details>

**Q5：请辨析 `CanNmImmediateNmTransmissions` 与 `CanNmImmediateRestartEnabled` 这两个参数的区别。**

<details>
<summary>点击展开参考答案与解析</summary>

- **`CanNmImmediateNmTransmissions > 0`**（配合 `CanNmImmediateNmCycleTime`，依据 `SWS_CanNm_00334`）：用于从 `BSM` 或 `PBSM` **主动唤醒进入 `RMS`** 时，跳过 `CanNmMsgCycleOffset` 延迟，立刻以极短周期连续快发 N 帧 NM PDU，增强抗干扰与快速建网能力；
- **`CanNmImmediateRestartEnabled`**（依据 `SWS_CanNm_00122`）：仅针对**处于 `Prepare Bus-Sleep Mode (PBSM)`** 期间突然再次收到 `CanNm_NetworkRequest()` 的场景，允许节点异步立即抢发 1 帧 NM PDU 并拉回 `RMS`，防止临睡边缘与其它即将关断的节点失步。

</details>

---

## 六、延伸

- [01-OSEK-NM](01-OSEK-NM.md)：这套状态机在替谁还债；
- [03-睡眠与假醒](03-睡眠与假醒.md)：BusSleep 之后 MCU 如何真正低功耗、假醒如何排查；
- [04-部分网络](04-部分网络.md)：User Data 字节的 PNC 位图与更细粒度的睡眠；
- [01-CanTp分段15765-2](../传输层/01-CanTp分段15765-2.md)：唤醒后总线上的另一类常客——诊断多帧；
- [EcuM](../../../07-AUTOSAR架构/2-L2进阶/系统服务栈/EcuM/02-上下电时序.md)：CanNm 只管"总线上睡"，整机睡眠的导演是 EcuM。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
