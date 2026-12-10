# 02-PduR

> 一句话定位：栈内的邮政分拣中心——一张静态路由表决定每个 PDU 从哪来、到哪去，自己不产生也不修改数据；Com/CanTp/Dcm/CanIf 之间所有转接都查它，配漏一行就单向断流。
> 等级：L2 ｜ 前置：[01-Com](01-Com.md)

## 原理

### 典型路由路径一图

![PduR 路由全景：查表转发，不管内容](../../_assets/svg/通讯服务栈-02-PduR-01.svg)

记住一句话：**PduR 只做三件事——收、查表、发**。上行（RxIndication/TxConfirmation）同样查表，只是方向反过来。

![多帧应用报文路由配置实例：普通 Com 通路与 CanTp + CDD 通路的收发对照](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch03-12.svg)

> 图：对比普通单帧报文经 Com 打包/解包与多帧应用报文经 CanTp 分段+CDD 路由的 PduR 分拣差异（来源：[《AutoSAR CP开发学习资料》第3章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-3-章-CAN-通信栈配置)）

![双 CAN 多帧诊断报文路由拓扑架构（Tester ↔ Main Node ↔ Sub Node）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-1.png)

> 图：展示跨 CAN1/CAN2 网关场景中经 CanTp+PduR+CDD 透传多帧诊断请求、回 NRC 0x78 及回传响应的拓扑全貌（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

### 路由表长什么样（配置走查）

| Source（谁给的） | Dest（发给谁） | 说明 |
|---|---|---|
| ComTxPdu_EngData | CanIfTxPdu_EngData | 信号报文：Com→CanIf |
| CanTpRxPdu_UDS | DcmRxPdu_UDS | 诊断多帧：CanTp→Dcm |
| DcmTxPdu_UDS | CanTpTxPdu_UDS | 诊断响应：Dcm→CanTp |
| `CanIfRxPdu_GW` | `CanIfTxPdu_GW`（另一路 CAN） | PDU 网关：整包转发到另一网段（不经 Com） |

每条路由 = 一个 **PduRDestPdu** 配置：PduRDestPduId（目标侧句柄，编译期编号）+ PduRSourcePduRef（源模块的 PDU 引用）+ PduRDestPduRef（目标模块的 PDU 引用）。运行时 PduR 收到带源句柄的调用 → 查表 → 用目标句柄调下一层。

### 为什么所有 PDU 都要过 PduR

1. **统一收口**：Com 不需要知道底下是 CAN、LIN 还是 ETH——换总线只改路由表与目标层，Com 配置不动；
2. **多目标天然支持**：一源多目标（诊断同时上 CAN 与 ETH）只是表里多两行；
3. **网关能力内建**：跨网段转发、信号网关（SigGW）/PDU 网关都以 PduR 为枢纽；
4. **工具可全自动生成**：配置即拓扑，diff 审查一眼看全流向。

## 详解

**PDU 网关 vs 信号网关（一句话）**：PDU 网关整包搬运、不改布局（A 网段的 PDU 原样发到 B 网段，可换 ID）；信号网关（经 SigGW/RTE）可把 A 报文的信号拆出来重组进 B 报文的任意位置——前者快而笨，后者灵活而贵。

**TP 的 on-the-fly 转发**：PDU 网关转发诊断多帧时，PduR 可逐段转发（on-the-fly）而不必整包重组缓存，代价是要配转发方向的流控参数与超时；分段缓存方案的 RAM 占用则按最大诊断报文长预留。

**TxConfirmation 反向链**：CanIf_TxConfirmation → 查表 → PduR_CanIfTxConfirmation → Com_TxConfirmation。Com 靠它结束一次 DIRECT 发送的 repetitions 计数与 MDT 计时——**确认链断掉，Com 的事件模式会"发一次就停"**。

**ComIPdu→DestPduId 的编号真相**：应用拿到的 Tx PDU 句柄其实是 PduR 生成的 PduRDestPduId 表项（Com 的 ComTxIPdu 句柄与之绑定）。所以删改任何一个 PDU 都会引起整批 ID 重排——**手动维护的 ID 常量是事故源**，必须每次生成后核对。

![LinRouteHdlr 跨路 LIN 路由的函数调用链（RxIndication / TriggerTransmit / TxConfirmation）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch07-15.svg)

> 图：实证 PduR 在非 Com 通路中如何通过 Routing Path 串联 LinIf_RxIndication、TriggerTransmit 与 TxConfirmation 三个方向（来源：[《AutoSAR CP开发学习资料》第7章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-7-章-LIN-通信)）

## 配置层

| 配置项 | 含义 | 典型值 | 易错点 |
|---|---|---|---|
| PduRDestPduId | 目标侧句柄（编译期） | 工具自动编号 | 手写常量与重排后的表不符 |
| PduRSourcePduRef | 源 PDU 引用 | Com/CanTp/Dcm 的 PDU | 源引用漏配→该 PDU 无处可去 |
| PduRDestPduRef | 目标 PDU 引用 | CanIf/LinIf/Com 的 PDU | 目标指错模块→发到另一网段 |
| `PduRDestPduDataProvision` | 转发触发模式（`PDUR_DIRECT` / `PDUR_TRIGGERTRANSMIT`） | 正常 `DIRECT`，NM UserData 用 `TRIGGERTRANSMIT` | 目标侧配置与上下层能力不匹配→无法触发取数 |
| `PduRTpThreshold` / TP 流控参数 | on-the-fly 转发阈值与流控 | 按诊断 TP 字节阈值配 | 忘配→网关诊断多帧行为异常 |
| PduRConfigurationId | 整表版本标识 | 递增 | 与生成代码不同步 |

![PduRBswModules 中 Com 使能 Triggertransmit 开关](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-47.png)

> 图：演示 NM User Data 触发式填充链（CanNm→PduR_CanNmTriggerTransmit→Com_TriggerTransmit）所需的 PduR 上层模块能力开关（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![PduRDestPdu 配置 TX NM 触发式路由（PDUR_TRIGGERTRANSMIT）](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch06-48.png)

> 图：展示 Dest Pdu Data Provision 设为 PDUR_TRIGGERTRANSMIT 及使能 Transmission Confirmation 的工程配置（来源：[《AutoSAR CP开发学习资料》第6章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-6-章-休眠唤醒与下电时序)）

![PduRBswModules 注册 Cdd 模块：必选 Transport Protocol 与 Upper Module](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-20.png)

> 图：将自定义 CDD 接入 TP 路由时，必须在 PduRBswModules 同时勾选 Transport Protocol 与 Upper Module（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

## 易错点与陷阱

1. **单向断流、无任何报错**：路由表里漏配该 PDU 的 PduRDestPdu——PduR 直接丢弃（多数实现只在 DevErrorDetect 打开时报 DET），现象是"Com 信号正常、总线无帧"或"总线有帧、应用收不到"；对策：用矩阵生成路由表，生成后 grep 每个新增 PDU 的源/目标两个引用。
2. **网关目标 ID 映射错误**：目标帧的 CanId 由 `PduRDestPduRef` 指向的下游 `CanIfTxPduCfg` 决定，若错绑到与目标网段已有报文冲突的 `CanIfTxPduCfg`——现象是仲裁冲突/数据串台；对策：跨网段转发在目标侧独立分配 `CanIfTxPduCfg`。
3. **网关诊断多帧卡死**：on-the-fly 转发方向没配流控/超时，或目标侧 CanTp 的缓冲不足——现象是单帧诊断通、多帧停在某一分段；对策：核对两侧 CanTp N_BS/N_CR 超时与转发参数。
4. **事件报文只发一次**：CanIf 侧 TxConfirmation 链路（CanIf→PduR→Com）没接通（CanIf confirmation 未使能/路由表只配了 Tx 没配确认方向），Com 的 repetitions 计数与 MDT 永远不推进；对策：抓 Com_TxConfirmation 是否被调（见 [06-CanIf-LinIf](06-CanIf-LinIf.md)）。
5. **删 PDU 后 ID 全体错位**：PduRDestPduId 是表内序号，任何增删都会重排，手写 switch-case/常量表没同步——现象是"某些报文发成了别的内容"；对策：ID 常量一律生成，禁止手抄。

![CddPduRUpperLayerTxPdu 手动调整 PduR Upper Layer Handle Id](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/assets/ch16-62.png)

> 图：实证新增 Tx PDU 时必须手动核对并调整 Handle Id，防止与已有上层 TxPdu 冲突导致路由错包（来源：[《AutoSAR CP开发学习资料》第16章](../../../../AutoSAR%20CP开发学习资料_2026_12_04.html#第-16-章-诊断报文路由配置)）

## 面试高频题

- **Q：为什么 AUTOSAR 里所有 PDU 都必须过 PduR，哪怕只有一条通路？**
  A：统一收口——上层模块与底层通信类型解耦（换总线只改路由表），一源多目标与网关能力天然内建，且整网流向可由配置工具静态审查。
- **Q：PduR 收到一帧后的处理流程？**
  A：分通信接口（IF）与传输协议（TP）两条链路：① 普通 IF 报文：`CanIf_RxIndication` 带源句柄调 `PduR_CanIfRxIndication` → PduR 查路由表得一/多个目标 → 逐个调目标接口（`Com_RxIndication` / `IpduM_RxIndication` / 另一网段 `CanIf_Transmit`）；② 诊断等 TP 报文：`CanIf` **直接调 `CanTp_RxIndication`**（不经 PduR），再由 `CanTp` 经 `PduR_CanTpStartOfReception` / `PduR_CanTpCopyRxData` / `PduR_CanTpRxIndication` 上报 PduR 并路由给 `Dcm`（或目标 TP 模块）。PduR 不看内容、不缓存（TP/网关 FIFO 转发除外）。
- **Q：PDU 网关和信号网关的区别？**
  A：PDU 网关在 PduR 层整包搬运不改布局、可逐段转发，低延迟低开销；信号网关经 SigGW/RTE 拆包重组，信号可任意映射到不同布局的目标报文，适合矩阵差异大的两个网段。
- **Q：TxConfirmation 为什么也要过 PduR？**
  A：发送方（Com/Dcm）只持有 PduR 分发的句柄，确认回调需要同样的查表反向映射回源模块，链路：CanIf_TxConfirmation→PduR→Com_TxConfirmation/Dcm 流控。

## 延伸

- [01-Com](01-Com.md)：路由表上游的信号世界；
- [06-CanIf-LinIf](06-CanIf-LinIf.md)：路由表下游的接口层与确认链；
- [CanTp 分段 15765-2](../../../05-汽车网络通讯/2-L2进阶/传输层/01-CanTp分段15765-2.md)：TP 转发涉及的分段与流控语义；
- [CanDrv 接口契约](../../../04-MCAL与外设驱动/2-L2进阶/CanDrv与LinDrv/01-CanDrv接口契约.md)：PduR 之后到硬件的最后一跳；
- [分层架构](../../1-L1基础/架构总览/01-分层架构.md)：为什么中间要留一层"纯转发"。
