# 20-工具链与工程化

> 上级目录：[嵌入式工程师知识库](../README.md)

## 定位

**工程生产力中心**：IDE（ADS/S32DS/VSCode）、Git 与 ARXML 版本管理、TASKING/GHS/GCC 编译器与构建系统、DaVinci/EB tresos 配置与静态代码质量工具链，并统一沉淀 Python 处理 ARXML 等提效脚本（原 01 区脚本已合入本域）。

## 专题目录导航

| 专题 | 篇数 | 难度覆盖 | 涵盖主题 |
| --- | :---: | :---: | --- |
| [00-入门导读](00-入门导读/README.md) | 1 | L1 | 从敲下编译到烧进板子-工具链全景 |
| [01-IDE与版本管理](01-IDE与版本管理/README.md) | 6 | L1～L2 | AURIX-Dev-Studio、S32DS、VSCode、Git基础 等 |
| [02-编译器与构建系统](02-编译器与构建系统/README.md) | 5 | L2 | TASKING、GHS-GCC、map文件分析、Makefile 等 |
| [03-AUTOSAR配置与代码质量](03-AUTOSAR配置与代码质量/README.md) | 5 | L2 | DaVinci-Configurator、EB-tresos、配置diff-review、MISRA工具链 等 |
| [04-工程提效脚本](04-工程提效脚本/README.md) | 3 | L2 | Python处理ARXML、常用脚本索引、脚本沉淀规范与索引 |

## 按难度爬坡路线（L1 → L2 → L3）

- **入门导读**：[01-从敲下编译到烧进板子-工具链全景](00-入门导读/01-从敲下编译到烧进板子-工具链全景.md)
- **L1 基础（5 篇）**：[01-AURIX-Dev-Studio](01-IDE与版本管理/01-AURIX-Dev-Studio.md) · [02-S32DS](01-IDE与版本管理/02-S32DS.md) · [03-VSCode](01-IDE与版本管理/03-VSCode.md) · [04-Git基础](01-IDE与版本管理/04-Git基础.md) · [05-分支策略](01-IDE与版本管理/05-分支策略.md)
- **L2 进阶（14 篇）**：[06-ARXML的版本管理](01-IDE与版本管理/06-ARXML的版本管理.md) · [01-TASKING](02-编译器与构建系统/01-TASKING.md) · [02-GHS-GCC](02-编译器与构建系统/02-GHS-GCC.md) · [03-map文件分析](02-编译器与构建系统/03-map文件分析.md) · [04-Makefile](02-编译器与构建系统/04-Makefile.md) · [05-CMake](02-编译器与构建系统/05-CMake.md) · [01-DaVinci-Configurator](03-AUTOSAR配置与代码质量/01-DaVinci-Configurator.md) · [02-EB-tresos](03-AUTOSAR配置与代码质量/02-EB-tresos.md) · [03-配置diff-review](03-AUTOSAR配置与代码质量/03-配置diff-review.md) · [04-MISRA工具链](03-AUTOSAR配置与代码质量/04-MISRA工具链.md) · [05-静态分析](03-AUTOSAR配置与代码质量/05-静态分析.md) · [01-Python处理ARXML](04-工程提效脚本/01-Python处理ARXML.md) · [02-常用脚本索引](04-工程提效脚本/02-常用脚本索引.md) · [03-脚本沉淀规范与索引](04-工程提效脚本/03-脚本沉淀规范与索引.md)
- **L3 高级**：本域高阶工程实践已融入上述 `L2→L3` 进阶篇，不单设深水区。

---

维护约定：笔记命名 `序号-主题.md`；架构/流程/电路图以静态 SVG 存于本区 `_assets/svg/`（3D 剖面 PNG 存 `_assets/png/`），规范见 [图表规范与模板](../00-总览/图表规范与模板.md)。
