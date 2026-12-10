# 方法论与ARXML

> 上级目录：[07-AUTOSAR架构](../../README.md)
> 主等级：L2

## 定位

ECU 配置结构、容器与参数、ARXML 手读、diff review。

## 笔记索引

| 完稿 | 笔记 | 等级 | 前置 | 一句话 |
|---|---|---|---|---|
| ✅ | [01-ECU配置结构](01-ECU配置结构.md) | L2 | [分层架构](../../1-L1基础/架构总览/01-分层架构.md) | EcuC 总集+三级定义模型+Base/Extension/Variant 惯例 |
| ✅ | [02-容器与参数](02-容器与参数.md) | L2 | [01-ECU配置结构](01-ECU配置结构.md) | SHORT-NAME/DEFINITION-REF 语法解剖与 def-ref 配对 |
| ✅ | [03-ARXML手读](03-ARXML手读.md) | L2 | [02-容器与参数](02-容器与参数.md) | 真实配置走读+快速定位三招+手读练习 |
| ✅ | [04-diff-review技巧](04-diff-review技巧.md) | L2 | [03-ARXML手读](03-ARXML手读.md) | 规范化→diff→只看 ECUC 增删改+评审 checklist |

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
