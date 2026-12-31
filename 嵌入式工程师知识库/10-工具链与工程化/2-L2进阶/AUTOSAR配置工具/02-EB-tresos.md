# 02-EB-tresos

> 一句话定位：Elektrobit 家的独立 Eclipse 系 AUTOSAR 配置生成器——插件式模块管理 + 向导式填参 + 命令行批处理生成，NXP S32K（加载 RTD/MCAL 插件）与 Infineon AURIX MCAL 的配置主力。
> 等级：L2 ｜ 前置：[01-从敲下编译到烧进板子-工具链全景](../../00-入门导读/01-从敲下编译到烧进板子-工具链全景.md)

## 原理

EB tresos Studio 的骨架是**Eclipse + 插件**：每个 BSW 模块（Com、PduR、CanIf、EcuC……）是一个插件，插件自带三样东西——**schema（参数定义与约束）、编辑器（向导式界面）、Generator（生成模板）**。装了哪个模块插件，才能配哪个模块；Import 工程时缺插件就是第一个报错点。

配置的存储与展现分离：**磁盘上原生配置存储为 `config/<Module>.xdm`（XML Data Model，ARXML 为导入/导出或跨工具交换格式），界面上是向导表单**。校验通过后 Generator 按模板批量吐 C 代码——和 DaVinci 是同一类"图纸机"（对照 [DaVinci-Configurator](01-DaVinci-Configurator.md)），差别在生态：**EB tresos Studio** 是 Elektrobit 独立的 Eclipse IDE（并非 S32DS 菜单一键调起；S32DS 内置的是 **S32 Configuration Tools (S32CT)**），通过加载 NXP RTD/MCAL 插件或 EB BSW 插件完成配置与代码生成，产出代码再交由 S32DS 或命令行构建系统编译。

![EB tresos：插件式配置与双模式生成](../../_assets/svg/AUTOSAR配置工具-02-EB-tresos-01.svg)

两个关键直觉：**GUI 和命令行跑的是同一套核心**（GUI 里干的一切，命令行都能复现，CI 才接得进去）；**原生按模块拆分为独立 `.xdm` 文件（`config/<Module>.xdm`）**，跨工具交互时通过 ARXML 导入/导出，diff 与多人协作天然按模块分块。

## 详解

### 1. 插件式模块管理

| 操作 | 在哪 | 直觉 |
|---|---|---|
| Import 工程 | File → Import | 把已有 ECU 配置工程拉进来；缺模块插件先装 |
| 模块使能/关闭 | 工程属性 → Modules | 裁剪 BSW：不用 SecOC 就整个关掉，不生成代码 |
| 加模块 | 同上勾选 | 勾上后在 `config/` 下生成对应 `<Module>.xdm` 默认配置 |
| 插件版本核对 | Help → About / 模块属性 | schema 版本与配置文件版本对不上=报错源头 |

### 2. 向导式参数编辑

- 每个模块打开是**向导页签**：先 Overview（模块状态、Validation 入口、Generator 入口），再按章节展开容器树；
- 表格里改参数，红叉即时校验（值域），黄叹号是跨模块 Warning；
- 与 DaVinci 同一棵"容器树"底层模型，概念见 [容器与参数](../../../07-AUTOSAR架构/2-L2进阶/方法论与ARXML/02-容器与参数.md)；
- **Calculate/Validate 按钮**：改动跨模块后先跑一次校验再生成，别跳步。

### 3. Generator 批量生成

- 单模块生成：模块 Overview → Generate；全工程生成：工程右键 → Generate（多模块按依赖顺序批量跑）；
- 生成目录在工程属性里配（Output/Generated 目录），**生成物不手改**的原则两家工具通用；
- 生成日志逐模块列出文件清单，失败模块的报错要回到 Validation 列表定位。

### 4. 命令行模式（CI 的钥匙）

| 事项 | 说明 |
|---|---|
| 入口 | `tresos_cmd.bat`（Windows；批处理模式，不弹 GUI） |
| 典型命令 | 导入 workspace→ 打开工程→ 计算→ 校验→ 生成，一条脚本串完 |
| 用途 | 夜间构建自动重生成 MCAL/BSW 代码，保证库里的 `.xdm`/ARXML 配置与代码一致 |
| 注意 | 命令行对插件版本、workspace 路径敏感，CI 机器要装同版本工具+插件 |

> [!TIP]
> **CI 批处理门禁黄金流水线**：用 `tresos_cmd.bat`（Linux 下 `tresos_cmd.sh`）依次串联 `import` → `calculate` → `validate` → `generate`，并将 `validate` 返回的非 0 退出码直接设为 CI 失败门禁——确保代码仓中的 `.xdm`/ARXML 永远处于“可校验、可重新生成”状态。

### 5. 与 S32DS/NXP S32K 的协作关系

- **区分 S32CT 与 EB tresos**：S32DS（NXP 的 Eclipse 系 IDE）内置的是 **S32 Configuration Tools (S32CT)**；而 **EB tresos Studio** 是 Elektrobit 独立的 Eclipse IDE，需单独安装并加载 NXP RTD/MCAL 插件，并非 S32DS 菜单一键调起；
- S32K 的 AUTOSAR MCAL（NXP RTD）与 EB BSW 配置均在 EB tresos Studio 中以 `config/<Module>.xdm` 维护并生成代码，再将生成目录接入 S32DS 工程或 Make/CMake 编译、调试与烧录，工具与插件版本须按发行说明配套；
- TC377 阵营 BSW 常用 DaVinci（见上一篇），而 TC377 AURIX MCAL 官方配置器同样依赖 EB tresos；双平台工程师的肌肉记忆：**换平台换的是工具皮肤，不变的是"配置（.xdm/ARXML）→校验→生成→编译"四拍**。

## 实操/配置

### 1. 从零打开一个 S32K BSW 工程

1. 独立安装 EB tresos Studio + NXP S32K 的 RTD/MCAL（及 BSW）插件包（版本按 NXP 发行说明与 S32DS 配套）；
2. `File → Import` 导入工程（或从模板新建），缺插件的报错先按提示补齐；
3. 工程属性 → Modules：核对需要的模块都勾了（Com/PduR/CanIf/EcuC/OS…）；
4. 逐模块向导里填参 → 点 Validate；
5. `右键工程 → Generate`，看输出日志 0 error；
6. 将生成目录纳入 S32DS 工程或命令行构建系统编译。

### 2. 命令行批量生成（供 CI）

| 步骤 | 动作 | 要点 |
|---|---|---|
| 1 | 写批处理脚本调 `tresos_cmd.bat` | 固定 workspace 与工程路径 |
| 2 | import/clean 工程配置 | 从版本库拉最新 `config/*.xdm`（及接口 ARXML） |
| 3 | calculate + validate | 非 0 退出码即失败，CI 拦截 |
| 4 | generate 全工程 | 生成物时间戳写日志 |
| 5 | 触发下游编译 | 与构建系统（Make/CMake）串接 |

### 3. 校验错误定位三板斧

1. **看 Validation 列表第一行**：后面的错误多是第一条的连坐，修完第一条再刷新；
2. **双击错误跳容器**：跳到具体参数位置，对照 schema 描述看值域；
3. **跨模块引用错**（如 PduR 找不到 CanIf 的 Pdu）：先到被引用模块确认定义存在，再回来刷校验。

> [!CAUTION]
> **裁剪掉模块后必须清旧生成目录**：在 `Modules` 中取消勾选某模块后，若不清理输出目录直接增量 Generate，残留的旧 `*_Cfg.c`/`*_PBcfg.c` 仍会被 Makefile/S32DS 编进工程引发符号冲突或运行时异常。批处理脚本与本地切换前务必先清空输出目录再 Generate。

## 易错点与陷阱

1. **现象：Import 后整个工程红、模块打不开。原因：CI/同事机器缺对应模块插件，或插件版本低于配置 schema 版本。对策：工程 README 固定插件清单与版本；Import 报错信息里看缺哪个模块，装齐再开。**
2. **现象：GUI 里生成成功，CI 命令行报错。原因：命令行环境的 workspace、插件、路径与 GUI 不一致。对策：CI 机器照 GUI 机器配一整套同版本；脚本里先校验插件版本再生成。**
3. **现象：模块勾掉了，编译还报它的符号。原因：生成物没清理，旧代码还躺在输出目录参与编译。对策：重新 Generate 前清输出目录，或在工程属性里配覆盖策略；构建脚本加 clean 步骤。**
4. **现象：改完参数 Validate 绿，板上行为没变。原因：忘了 Generate，或 S32DS 侧增量编译没带上新生成物。对策：Validate→Generate→重编三连拍固化；核对生成文件时间戳与 map。**
5. **现象：校验报几十条错不知从哪下手。原因：上游数据（通讯矩阵/MCAL）变更引发的连坐错。对策：只修"源头类"错误（缺定义/非法值），刷一次再看剩余；一次只动一个模块。**
6. **现象：工具升级后工程满屏 warning。原因：schema 版本升级带来的默认值/新校验规则变化。对策：升级单独开分支做迁移，跑全量校验对比报告，别混在功能改动里提交。**

## 面试高频题

**Q1：EB tresos 怎么接入 CI/自动化构建？**

<details>
<summary>点击展开参考答案与解析</summary>

答：用 `tresos_cmd.bat` 批处理模式：脚本串"导入工程→校验→生成"，非零退出码即失败；生成产物交给下游构建系统编译。关键是 CI 机器装与开发机同版本的工具与模块插件，并把原生 `config/*.xdm`（及导入/导出的 ARXML）作为唯一配置源码进版本库。

</details>

**Q2：tresos 的"模块插件"机制解决什么问题？**

<details>
<summary>点击展开参考答案与解析</summary>

答：解耦与裁剪——每个 BSW 模块的参数定义（schema）、编辑界面、生成模板封装成插件，按需安装启停；不用整个 BSW 全家桶铺开，工程里只配用到的模块，生成的代码也只含用到的部分，RAM/Flash 与维护面都可控。

</details>

**Q3：S32DS 和 EB tresos 是什么关系？**

<details>
<summary>点击展开参考答案与解析</summary>

答：独立工具、分工协作——S32DS 是 NXP 的 IDE（编译/调试/烧录，其内置的是 **S32 Configuration Tools (S32CT)**，而非 tresos）；**EB tresos Studio** 是 Elektrobit 独立的 Eclipse IDE，通过加载 NXP RTD/MCAL（及 BSW）插件完成 AUTOSAR 配置与代码生成，生成产物再交由 S32DS 或命令行构建系统编译。

</details>

**Q4：校验通过但运行时配置没生效，怎么排查？**

<details>
<summary>点击展开参考答案与解析</summary>

答：沿生成链路查四点：Generate 是否真的跑了（输出目录时间戳）→ 生成物是否参与编译（构建日志/map 里找符号）→ 烧的映像是不是最新（.hex 时间戳）→ 运行时读配置生效点（如 Com 周期在总线上实测）。任何一拍断了都是"看起来改了"。

</details>

## 延伸

- [DaVinci-Configurator](01-DaVinci-Configurator.md)——Vector 阵营同位工具，双平台对照着看；
- [配置diff-review](03-配置diff-review.md)——tresos 自带 Compare 的正确用法；
- [ECU配置结构](../../../07-AUTOSAR架构/2-L2进阶/方法论与ARXML/01-ECU配置结构.md)——模块/容器/参数的底层模型；
- [通讯矩阵ARXML](../../../05-汽车网络通讯/1-L1基础/通讯数据库/03-通讯矩阵ARXML.md)——Com/PduR 配置的上游输入；
- [脚本索引](../辅助脚本沉淀/01-脚本索引.md)——ARXML 批处理与报表脚本沉淀目录。
