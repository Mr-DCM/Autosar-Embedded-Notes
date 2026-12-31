# 08-AUTOSAR架构

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**核心架构区**：AUTOSAR Classic Platform 分层思想、SWS 规范查法与 ARXML 方法论，深入 OS/SchM 调度、EcuM/BswM/WdgM/Det 系统服务、通讯/内存/IO 协议栈，以及 RTE、多核集成与加密栈。

概念深挖在本区；真实 ECU 项目的配置参数、台架排查链与 454 张工程原图实战见 [22-项目实战/03-AUTOSAR-CP项目手册](../22-项目实战/03-AUTOSAR-CP项目手册/README.md)。

## 项目实践手册

概念深挖在本区，真实 ECU 项目的配置步骤、参数计算、台架排查链与工程原图见：

- [AUTOSAR-CP项目手册](../22-项目实战/03-AUTOSAR-CP项目手册/README.md)（16 章实战索引卡，含工程原图与概念区双向互链）
- 原始学习资料直达：[第 1 章 架构与开发环境总览](../22-项目实战/03-AUTOSAR-CP项目手册/01-AUTOSAR架构与工程搭建.md) ｜ [第 3 章 CAN 通信栈配置](../22-项目实战/03-AUTOSAR-CP项目手册/03-CAN通信栈配置实战.md) ｜ [第 6 章 休眠唤醒与下电时序](../22-项目实战/03-AUTOSAR-CP项目手册/06-休眠唤醒与下电时序排查.md) ｜ [第 10 章 存储管理](../22-项目实战/03-AUTOSAR-CP项目手册/10-存储管理配置.md) ｜ [第 15 章 OS 调度](../22-项目实战/03-AUTOSAR-CP项目手册/15-OS调度配置.md)

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | AUTOSAR第一课-一座城的分区图 |
| [01-架构总览与方法论](01-架构总览与方法论/README.md) | 8 | L1～L3 | 分层架构、Classic-vs-Adaptive、版本演进、如何查SWS 等 |
| [02-OS与调度管理](02-OS与调度管理/README.md) | 7 | L2～L3 | OS-任务与调度、OS-事件与资源、OS-Alarm与ScheduleTable、OS-Hook 等 |
| [03-模式与监控服务](03-模式与监控服务/README.md) | 9 | L1～L2 | EcuM-flex-vs-fixed、EcuM-上下电时序、EcuM-唤醒源、BswM-模式仲裁 等 |
| [04-通讯服务栈](04-通讯服务栈/README.md) | 7 | L2 | Com、PduR、CanSM、LinSM 等 |
| [05-内存与IO栈](05-内存与IO栈/README.md) | 5 | L2 | NvM块管理、写队列与显隐同步、冗余与CRC、MemIf-Fee-Ea 等 |
| [06-RTE](06-RTE/README.md) | 4 | L2→L3 | S-R与C-S端口、Runnable映射、IOC、生成代码解读 |
| [07-多核与加密栈](07-多核与加密栈/README.md) | 5 | L2→L3 | 多核-主从核启动、多核-IOC与核间中断、多核-共享资源保护、Csm-CryIf-Crypto 等 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-AUTOSAR第一课-一座城的分区图](00-入门导读/01-AUTOSAR第一课-一座城的分区图.md)
- **L1 基础（4 篇）**：[01-分层架构](01-架构总览与方法论/01-分层架构.md) · [03-版本演进](01-架构总览与方法论/03-版本演进.md) · [04-如何查SWS](01-架构总览与方法论/04-如何查SWS.md) · [08-Det](03-模式与监控服务/08-Det.md)
- **L2 进阶（41 篇）**：[02-Classic-vs-Adaptive](01-架构总览与方法论/02-Classic-vs-Adaptive.md) · [05-ECU配置结构](01-架构总览与方法论/05-ECU配置结构.md) · [06-容器与参数](01-架构总览与方法论/06-容器与参数.md) · [07-ARXML手读](01-架构总览与方法论/07-ARXML手读.md) · [08-diff-review技巧](01-架构总览与方法论/08-diff-review技巧.md) · [01-OS-任务与调度](02-OS与调度管理/01-OS-任务与调度.md) · [02-OS-事件与资源](02-OS与调度管理/02-OS-事件与资源.md) · [03-OS-Alarm与ScheduleTable](02-OS与调度管理/03-OS-Alarm与ScheduleTable.md) · [04-OS-Hook](02-OS与调度管理/04-OS-Hook.md) · [05-OS-多核OS](02-OS与调度管理/05-OS-多核OS.md) · [06-SchM调度表](02-OS与调度管理/06-SchM调度表.md) · [07-Runnable到Task映射](02-OS与调度管理/07-Runnable到Task映射.md) · [01-EcuM-flex-vs-fixed](03-模式与监控服务/01-EcuM-flex-vs-fixed.md) · [02-EcuM-上下电时序](03-模式与监控服务/02-EcuM-上下电时序.md) · [03-EcuM-唤醒源](03-模式与监控服务/03-EcuM-唤醒源.md) · [04-BswM-模式仲裁](03-模式与监控服务/04-BswM-模式仲裁.md) · [05-BswM-规则配置](03-模式与监控服务/05-BswM-规则配置.md) · [06-WdgM-监督实体与checkpoint](03-模式与监控服务/06-WdgM-监督实体与checkpoint.md) · [07-WdgM-失效响应](03-模式与监控服务/07-WdgM-失效响应.md) · [09-Dlt](03-模式与监控服务/09-Dlt.md) · [01-Com](04-通讯服务栈/01-Com.md) · [02-PduR](04-通讯服务栈/02-PduR.md) · [03-CanSM](04-通讯服务栈/03-CanSM.md) · [04-LinSM](04-通讯服务栈/04-LinSM.md) · [05-CanNm-LinNm](04-通讯服务栈/05-CanNm-LinNm.md) · [06-CanIf-LinIf](04-通讯服务栈/06-CanIf-LinIf.md) · [07-CanTrcv](04-通讯服务栈/07-CanTrcv.md) · [01-NvM块管理](05-内存与IO栈/01-NvM块管理.md) · [02-写队列与显隐同步](05-内存与IO栈/02-写队列与显隐同步.md) · [03-冗余与CRC](05-内存与IO栈/03-冗余与CRC.md) · [04-MemIf-Fee-Ea](05-内存与IO栈/04-MemIf-Fee-Ea.md) · [05-IoHwAb设计](05-内存与IO栈/05-IoHwAb设计.md) · [01-S-R与C-S端口](06-RTE/01-S-R与C-S端口.md) · [02-Runnable映射](06-RTE/02-Runnable映射.md) · [03-IOC](06-RTE/03-IOC.md) · [04-生成代码解读](06-RTE/04-生成代码解读.md) · [01-多核-主从核启动](07-多核与加密栈/01-多核-主从核启动.md) · [02-多核-IOC与核间中断](07-多核与加密栈/02-多核-IOC与核间中断.md) · [03-多核-共享资源保护](07-多核与加密栈/03-多核-共享资源保护.md) · [04-Csm-CryIf-Crypto](07-多核与加密栈/04-Csm-CryIf-Crypto.md) · [05-SecOC配置](07-多核与加密栈/05-SecOC配置.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
