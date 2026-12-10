# 11-功能安全与信息安全

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

26262、E2E、SecOC、HSM/SHE 与 21434，按 L1~L3 分带组织——先用一个"概率性刹车助力失效"案例走通 ISO 26262 全流程（HARA→ASIL→安全目标→安全机制→验证），建立"失效可以发生，但不允许演变成伤害"的核心直觉；L1 带吃透标准名词，L2 带逐个拆解机制原理（E2E/WdgM/SecOC/21434），HSM/SHE 双平台硬件安全引擎作为跨界方向点到即止。本区写标准与方法论本质；模块配置与栈实现（WdgM 配置、SecOC 栈、加密栈）在 [07 区](../07-AUTOSAR架构/README.md)，两区互链不重复。

## 四带结构

| 带 | 定位 | 主等级 |
|---|---|---|
| [00-入门导读](00-入门导读/README.md) | 半天入门地图：刹车助力案例走通 26262 驯化流水线 + 机制名词对号入座 + 双支柱（防失效 vs 防攻击）一张图。 | 【L1】 |
| [1-L1基础](1-L1基础/README.md) | 标准名词与安全分析主阵地：ISO-26262基础（ASIL/HARA/术语/FTTI/V模型与TCL）+ 安全分析入门（FTA + FMEA/FMEDA/DFA）。 | 【L1→L2】 |
| [2-L2进阶](2-L2进阶/README.md) | 工程落地主阵地：E2E保护、看门狗与监控、功能安全软件工程（ASIL分解与FFI）、MCU芯片安全机制（TC377 SMU闭环）、SecOC、ISO-21434与TARA。 | 【L2】 |
| [3-L3高级](3-L3高级/README.md) | 跨界进阶：HSM与SHE（TC377 HSM、S32K CSEc），概念+清单为主，点到即止。 | 【L2→L3】 |

## 入门坡道（起读序列）

1. [00-入门导读](00-入门导读/README.md)（1 篇）：刹车助力案例走通 26262 全流程，双支柱分清 Safety 与 Security；
2. [ISO-26262基础](1-L1基础/ISO-26262基础/README.md)：ASIL 分级与安全机制名词先混熟，读得懂安全需求；
3. [安全分析入门](1-L1基础/安全分析入门/README.md)：FTA 最小割集 + FMEA/FMEDA（SPFM/LFM/PMHF）量化与 DFA 共因分析；
4. [看门狗与监控](2-L2进阶/看门狗与监控/README.md) + [E2E保护](2-L2进阶/E2E保护/README.md)：WdgM 三类监督、窗口看门狗与 E2E Profile/SMCheck 实操，最贴近日常 BSW 开发；
5. [功能安全软件工程](2-L2进阶/功能安全软件工程/README.md) + [MCU芯片安全机制](2-L2进阶/MCU芯片安全机制/README.md)：ASIL 分解/FFI（MPU/Timing Protection/`ProtectionHook`）与 TC377 SMU + TLF35584 硬件安全状态闭环；
6. [SecOC](2-L2进阶/SecOC/README.md) + [ISO-21434概览](2-L2进阶/ISO-21434概览/README.md) + [HSM与SHE](3-L3高级/HSM与SHE/README.md)：Security 支线覆盖 TARA 实战、CMAC/新鲜度配置与 TC377 HSM / S32K CSEc 安全启动（栈实现见 [07-AUTOSAR架构/加密栈](../07-AUTOSAR架构/3-L3高级/加密栈/README.md)）。

## 各带子目录明细

### 1-L1基础

| 目录 | 主等级 | 定位 |
|---|---|---|
| [ISO-26262基础](1-L1基础/ISO-26262基础/README.md) | 【L1→L2】 | ASIL 与 HARA 算例、FTTI 时间预算、开发流程 V 模型与 MC/DC/TCL。 |
| [安全分析入门](1-L1基础/安全分析入门/README.md) | 【L1→L2】 | FTA 最小割集与 FIT 算例、FMEA/FMEDA（SPFM/LFM/PMHF）量化度量与 DFA。 |

### 2-L2进阶

| 目录 | 主等级 | 定位 |
|---|---|---|
| [E2E保护](2-L2进阶/E2E保护/README.md) | 【L2】 | Profile 01~22 选型、CRC 与 DataID、`E2E_SMCheck` 状态机与故障注入实操。 |
| [看门狗与监控](2-L2进阶/看门狗与监控/README.md) | 【L2】 | WdgM 三类监督（Alive/Deadline/Logical）、窗口看门狗与 FTTI 排障。 |
| [功能安全软件工程](2-L2进阶/功能安全软件工程/README.md) | 【L2】 | ASIL 分解独立性、空间/时间/通信 FFI 隔离（MPU/Timing/`ProtectionHook`）。 |
| [MCU芯片安全机制](2-L2进阶/MCU芯片安全机制/README.md) | 【L2→L3】 | TC377 Lockstep/LBIST/MBIST/ECC、SMU 报警矩阵与 TLF35584 硬件安全状态闭环。 |
| [SecOC](2-L2进阶/SecOC/README.md) | 【L2→L3】 | CAN-FD SecOC 帧布局、CMAC 与新鲜度同步、FvM 回调与配置排障（栈实现在 [07 区加密栈](../07-AUTOSAR架构/3-L3高级/加密栈/README.md)，两区互链）。 |
| [ISO-21434概览](2-L2进阶/ISO-21434概览/README.md) | 【L2】 | 汽车信息安全全流程、完整 TARA 实战算例、CAL 与 R155/R156 合规。 |

### 3-L3高级

| 目录 | 主等级 | 定位 |
|---|---|---|
| [HSM与SHE](3-L3高级/HSM与SHE/README.md) | 【L2→L3】 | TC377 HSM、S32K CSEc；跨界进阶，概念+清单为主，点到即止。 |

> 归带说明：ISO-26262基础 主等级 L1→L2，归入 1-L1基础 是"归带从主"——ASIL 与机制名词起于 L1 可读，深水篇（安全案例分析）落笔时以头部行为准；SecOC/HSM与SHE 主等级 L2→L3，SecOC 起于 L2（CMAC/新鲜度概念）跟主带进 2-L2进阶，HSM与SHE 作为双平台硬件安全引擎的跨界方向独立成 3-L3高级 带，不作主业深挖。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
标签说明：本区已完成物理分带（00-入门导读/1-L1基础/2-L2进阶/3-L3高级），子目录难度标签为写作规划，笔记落笔时以头部行为准。
