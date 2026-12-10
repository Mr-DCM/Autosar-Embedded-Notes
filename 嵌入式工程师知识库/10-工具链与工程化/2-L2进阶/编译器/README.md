# 编译器

> 上级目录：[2-L2进阶](../../README.md)
> 主等级：L2

## 定位

把 TriCore/Cortex-M 阵营的编译器当"可替换部件"看：TASKING 的流水线与 `.lsl`、GHS/GCC 的定位对照、map 文件分析回答"代码都去哪了"。

## 计划笔记

- [x] 01-TASKING.md
- [x] 02-GHS-GCC.md
- [x] 03-map文件分析.md

## 已完成笔记

| 文件名 | 等级 | 一句话 |
|---|---|---|
| [01-TASKING](01-TASKING.md) | 【L2】 | AURIX 御用编译器：流水线、优化与调试矛盾、`.lsl` 与 MemMap 配合。 |
| [02-GHS-GCC](02-GHS-GCC.md) | 【L2】 | GHS 与 GCC 的定位对照，以及"换编译器换的是什么"。 |
| [03-map文件分析](03-map文件分析.md) | 【L2】 | 链接器装箱单：水位、地址对账、找大户三板斧。 |

---

维护约定：笔记命名 `序号-主题.md`；真实截图放 `_images/`；流程/时序/状态/架构图统一以静态 SVG 存于本区 `_assets/svg/`（PlantUML 源码存 `_assets/puml/`），规范见 [图表规范与模板](../../../00-总览/图表规范与模板.md)。
