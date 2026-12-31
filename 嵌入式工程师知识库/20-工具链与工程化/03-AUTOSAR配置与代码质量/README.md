# 03-AUTOSAR配置与代码质量

> 上级目录：[20-工具链与工程化](../README.md)

## 笔记清单

| 序号 | 笔记 | 等级 | 一句话定位 |
| :---: | --- | :---: | --- |
| 01 | [01-DaVinci-Configurator](01-DaVinci-Configurator.md) | L2 | Vector 家的 BSW 配置代码生成机——把 ARXML 配置"图纸"经图形化编辑、校验后批量吐出 MICROSAR C 代码与 OS 调度骨架，BSW 配置主战场（如 TC377 + Vector MICRO… |
| 02 | [02-EB-tresos](02-EB-tresos.md) | L2 | Elektrobit 家的独立 Eclipse 系 AUTOSAR 配置生成器——插件式模块管理 + 向导式填参 + 命令行批处理生成，NXP S32K（加载 RTD/MCAL 插件）与 Infineon AURI… |
| 03 | [03-配置diff-review](03-配置diff-review.md) | L2 | ARXML 配置改动的评审方法论——为什么文本 diff 没法直接看、怎么用工具 Compare 视图/导出报告做"语义级"比对、以及怎么跟 Git 协作。 |
| 04 | [04-MISRA工具链](04-MISRA工具链.md) | L2 | MISRA-C 从"纸面条目"到"工程门禁"的落地篇——编译器内置检查、专业静态分析器、偏差管理三件套怎么选、怎么接、怎么管，让规范真的拦住代码而不是躺在文档里。 |
| 05 | [05-静态分析](05-静态分析.md) | L2 | 不跑代码、只读代码的"X 光机"——用数据流与规则推理在编译前揪出未初始化、越界、空指针这类"测试难复现、场上必爆炸"的缺陷，并把告警治理成一条只降不升的基线。 |
