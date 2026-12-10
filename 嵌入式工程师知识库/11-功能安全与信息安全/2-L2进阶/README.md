# 2-L2进阶

> 上级目录：[11-功能安全与信息安全](../README.md)

## 定位

**机制原理主阵地，Safety 与 Security 双线并行。** Safety 线：E2E保护拆 profile 与 CRC 如何在"报文被干扰"下保住数据完整性，看门狗与监控拆 WdgM 监督实体/检查点与窗口看门狗的"打卡-超时-处置"本质，功能安全软件工程拆 ASIL 分解与 AUTOSAR OS SC4 空间/时间/通信三维 FFI 隔离，MCU芯片安全机制下探 TC377 锁步/BIST/ECC/SMU 与 TLF35584 硬件安全状态闭环；Security 线：ISO-21434概览建立"假设有人要攻击你"的工程视角（威胁分析、安全循环），SecOC 拆 CMAC 与新鲜度值如何防"假报文/重放报文"。本带讲原理与标准要求；模块配置与栈实现互链 [07 区](../../07-AUTOSAR架构/README.md)（WdgM 配置、加密栈），不重复。

- 主标签：**【L2】**（前置：[1-L1基础/ISO-26262基础](../1-L1基础/ISO-26262基础/README.md) 的名词已通；E2E 建议配 [05 区](../../05-汽车网络通讯/README.md) 的 CAN 帧格式基础）
- 何时进：知道 ASIL 是什么、但说不清 E2E 的 CRC/计数器各防哪种失效、不理解 ASIL 分解与 FFI 隔离怎么落地、没想过 SMU 如何联动外部 SBC 切断执行器或 CAN 报文为什么能被伪造；
- 何时离开：能画出 E2E 保护字段布局、解释窗口看门狗防什么、讲清 ASIL 伪分解反例与 OS SC4 三维 FFI、说清 TC377 SMU+TLF35584 闭环以及 SecOC 新鲜度值为什么截断也不失效——即达标。

## 子目录

| 目录 | 主等级 | 定位 |
|---|---|---|
| [E2E保护](E2E保护/README.md) | 【L2】 | profile 与 CRC。 |
| [看门狗与监控](看门狗与监控/README.md) | 【L2】 | WdgM 与窗口看门狗。 |
| [功能安全软件工程](功能安全软件工程/README.md) | 【L2】 | ASIL 分解规则与 DFA 独立性、AUTOSAR OS SC4 空间/时间/通信三维 FFI 与 ProtectionHook 工程实现。 |
| [MCU芯片安全机制](MCU芯片安全机制/README.md) | 【L2→L3】 | TC377 锁步/LBIST/MBIST/ECC、SMU 状态机与 FSP 协议、外部 SBC（TLF35584）硬件安全状态闭环。 |
| [SecOC](SecOC/README.md) | 【L2→L3】 | CMAC 与新鲜度值、配置要点（栈实现在 [07 区加密栈](../../07-AUTOSAR架构/3-L3高级/加密栈/README.md)，两区互链）。 |
| [ISO-21434概览](ISO-21434概览/README.md) | 【L2】 | 汽车信息安全概览。 |

## 读完去向（L3 带 / 跨区）

- 跨界进阶：[3-L3高级/HSM与SHE](../3-L3高级/HSM与SHE/README.md)——CMAC 那把密钥藏在哪：TC377 HSM 与 S32K CSEc；
- 栈实现落地（跨区）：[07 区加密栈](../../07-AUTOSAR架构/3-L3高级/加密栈/README.md)——Csm/CryIf/Crypto 与 SecOC 配置。

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../00-总览/图表规范与模板.md)。
