# 09-功能安全与信息安全

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**车规双安全支柱**：ISO 26262 基础、FTA/FMEA/FMEDA/DFA 安全分析、ASIL 分解与 FFI 免于干扰、TC377 SMU 硬件安全闭环、E2E 端到端保护与 WdgM 监控；并覆盖 ISO/SAE 21434、SecOC 及 HSM/SHE 硬件安全。

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | 从一个刹车失灵的故事说起-功能安全全景 |
| [01-ISO-26262与安全分析](01-ISO-26262与安全分析/README.md) | 5 | L1～L2 | ASIL与安全机制、安全状态与故障-术语四件套、开发流程V模型、FTA-故障树入门 等 |
| [02-软件安全与MCU闭环](02-软件安全与MCU闭环/README.md) | 6 | L2～L3 | ASIL分解与FFI免于干扰、TC377-SMU与芯片级安全闭环、E2E-profile与CRC、E2E-保护实操与数据ID 等 |
| [03-信息安全与HSM](03-信息安全与HSM/README.md) | 5 | L2～L3 | ISO-21434概览、SecOC-CMAC与新鲜度、SecOC-配置要点、TC377-HSM 等 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-从一个刹车失灵的故事说起-功能安全全景](00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)
- **L1 基础（5 篇）**：[01-ASIL与安全机制](01-ISO-26262与安全分析/01-ASIL与安全机制.md) · [02-安全状态与故障-术语四件套](01-ISO-26262与安全分析/02-安全状态与故障-术语四件套.md) · [03-开发流程V模型](01-ISO-26262与安全分析/03-开发流程V模型.md) · [04-FTA-故障树入门](01-ISO-26262与安全分析/04-FTA-故障树入门.md) · [05-FMEA与FMEDA量化度量](01-ISO-26262与安全分析/05-FMEA与FMEDA量化度量.md)
- **L2 进阶（11 篇）**：[01-ASIL分解与FFI免于干扰](02-软件安全与MCU闭环/01-ASIL分解与FFI免于干扰.md) · [02-TC377-SMU与芯片级安全闭环](02-软件安全与MCU闭环/02-TC377-SMU与芯片级安全闭环.md) · [03-E2E-profile与CRC](02-软件安全与MCU闭环/03-E2E-profile与CRC.md) · [04-E2E-保护实操与数据ID](02-软件安全与MCU闭环/04-E2E-保护实操与数据ID.md) · [05-WdgM与Windowed-WDT](02-软件安全与MCU闭环/05-WdgM与Windowed-WDT.md) · [06-Alive-Supervision与Deadline](02-软件安全与MCU闭环/06-Alive-Supervision与Deadline.md) · [01-ISO-21434概览](03-信息安全与HSM/01-ISO-21434概览.md) · [02-SecOC-CMAC与新鲜度](03-信息安全与HSM/02-SecOC-CMAC与新鲜度.md) · [03-SecOC-配置要点](03-信息安全与HSM/03-SecOC-配置要点.md) · [04-TC377-HSM](03-信息安全与HSM/04-TC377-HSM.md) · [05-S32K-CSEc](03-信息安全与HSM/05-S32K-CSEc.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
