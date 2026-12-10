# 安全分析入门

> 上级目录：[11-功能安全与信息安全](../../README.md)
> 主等级：L1→L2

## 定位

安全分析方法双支柱——自顶向下的 **FTA 故障树**（最小割集与 FIT/PMHF 概率计算）与自底向上的 **FMEA/FMEDA 量化度量**（AIAG-VDA AP、SPFM/LFM/PMHF 算账与 DFA 共因/级联检查），帮助嵌入式工程师看懂安全分析报告、认领基本事件与 AoU 落地对策。

## 计划笔记

- [x] 01-FTA-故障树入门.md
- [x] 02-FMEA与FMEDA量化度量.md

## 已完成

| 笔记 | 等级 | 一句话 |
|---|---|---|
| [01-FTA-故障树入门.md](01-FTA-故障树入门.md) | 【L1】 | 自顶向下"为什么会坏"的树：IEC 61025 符号、最小割集布尔推导、与/或门 FIT 与 PMHF 概率算账、SW-FTA 联动。 |
| [02-FMEA与FMEDA量化度量.md](02-FMEA与FMEDA量化度量.md) | 【L1→L2】 | DFMEA/SFMEA/AP 到 ISO 26262-5 定量 FMEDA：5 模块 ECU 完整 SPFM/LFM/PMHF 核算、DC 速查与 DFA（CCF/CF）清单。 |

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
