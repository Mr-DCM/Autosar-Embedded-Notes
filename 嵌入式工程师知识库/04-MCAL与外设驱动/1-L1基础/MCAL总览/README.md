# MCAL总览

> 上级目录：[1-L1基础](../README.md)
> 主等级：L1→L2

## 定位

MCAL 分层位置、与 iLLD/RTD 的关系、配置生成流程。

## 篇目

| 篇目 | 标签 | 一句话 |
|---|---|---|
| [01-MCAL分层位置.md](01-MCAL分层位置.md) | 【L1→L2】 | MCAL 在 BSW 内部的准确位置、13 个标准模块四组清单、与 CDD 的边界三问。 |
| [02-MCAL-vs-iLLD-vs-RTD.md](02-MCAL-vs-iLLD-vs-RTD.md) | 【L1→L2】 | 标准门面 vs 厂商工具箱：三层 GPIO 代码对照、共存规则与选型表。 |
| [03-配置与生成流程.md](03-配置与生成流程.md) | 【L2】 | tresos 五步流程、生成物解剖、配置三要素与变体策略、报错归因。 |

## 建议图表（静态 SVG）

- component：MCAL 在 AUTOSAR 分层中的位置

> 项目实践见：[第1章 AUTOSAR架构与工程搭建](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/01-AUTOSAR架构与工程搭建.md) · [第12章 MCAL驱动开发实战](../../../12-项目实战/2-L2进阶/AUTOSAR-CP项目手册/12-MCAL驱动开发实战.md)

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
