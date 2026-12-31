<p align="center">
  <a href="嵌入式工程师知识库/README.md">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/hero-dark.png">
      <source media="(prefers-color-scheme: light)" srcset=".github/assets/hero-light.png">
      <img alt="Autosar-Embedded-Notes — Automotive Embedded & AUTOSAR CP Knowledge Base" src=".github/assets/hero-light.png" width="100%">
    </picture>
  </a>
</p>

<p align="center">
  面向汽车电子与嵌入式软件工程师的系统化工程知识库 · <strong>Infineon AURIX TC377 &amp; NXP S32K 双平台对照</strong>
</p>

<p align="center">
  <a href="https://github.com/Mr-DCM/Autosar-Embedded-Notes/actions/workflows/check.yml"><img alt="KB Check" src="https://github.com/Mr-DCM/Autosar-Embedded-Notes/actions/workflows/check.yml/badge.svg"></a>
  <a href="https://github.com/Mr-DCM/Autosar-Embedded-Notes/stargazers"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/github/stars/Mr-DCM/Autosar-Embedded-Notes?style=flat&amp;label=Stars&amp;color=21262d&amp;labelColor=161b22"><img alt="GitHub Stars" src="https://img.shields.io/github/stars/Mr-DCM/Autosar-Embedded-Notes?style=flat&amp;label=Stars&amp;color=18181b&amp;labelColor=09090b"></picture></a>
  <a href="嵌入式工程师知识库/README.md"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/475%20Notes-995%20Diagrams-21262d?style=flat&amp;labelColor=161b22"><img alt="475 Notes and 995 Diagrams" src="https://img.shields.io/badge/475%20Notes-995%20Diagrams-18181b?style=flat&amp;labelColor=09090b"></picture></a>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="https://img.shields.io/badge/License-MIT-21262d?style=flat&amp;labelColor=161b22"><img alt="MIT License" src="https://img.shields.io/badge/License-MIT-18181b?style=flat&amp;labelColor=09090b"></picture></a>
</p>

<p align="center">
  <strong><a href="嵌入式工程师知识库/README.md">进入知识库首页</a></strong> ·
  <a href="嵌入式工程师知识库/00-总览/知识地图.md">知识地图</a> ·
  <a href="嵌入式工程师知识库/00-总览/学习路线图.md">学习路线</a> ·
  <a href="嵌入式工程师知识库/22-项目实战/03-AUTOSAR-CP项目手册/README.md">AUTOSAR-CP 项目手册</a> ·
  <a href="嵌入式工程师知识库/31-面试与成长/02-汽车电子面试题库/README.md">面试题库 (128 题)</a>
</p>

---

- **全栈体系化**：覆盖 16 个专业知识域、475 篇结构化笔记（含导读），采用五段号段横向分层与严格三层目录封顶，每域配备「专题导航 + L1～L3 难度爬坡」双视图。
- **双平台硬核对照**：以量产主流 **Infineon TC377（TriCore 多核）** 与 **NXP S32K（ARM Cortex-M）** 双线对照展开硬件原理、寄存器位域、MCAL 配置与量产排障链路。
- **零插件静态图解**：内置 995 张工程可视化图（641 张矢量 SVG + 354 张实战原图与 3D 剖面概念图），GitHub 网页端及任意 Markdown 阅读器开箱即看。
- **可运行、可验证**：附带纯 C11 无感 FOC 闭环仿真库（GCC 实编单测）与 GitHub Actions 自动化门禁，持续保证 0 死链、UTF-8 编码规范与零孤儿图。

## 图解一览

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/showcase-dark.gif">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/showcase-light.gif">
    <img src=".github/assets/showcase-light.gif" alt="3D 工程图解预览：TC377 多核锁步、CAN 拓扑、OTA 双分区回滚、同步 Buck DCDC" width="92%">
  </picture>
</p>

<p align="center">
  直达图解对应专题：
  <a href="嵌入式工程师知识库/02-芯片与体系结构/04-TriCore与多核架构/10-多核-Lockstep.md">TC377 多核锁步与 SMU</a> ·
  <a href="嵌入式工程师知识库/06-汽车网络通讯/01-CAN与CAN-FD/13-终端电阻与拓扑.md">CAN 双绞线与终端拓扑</a> ·
  <a href="嵌入式工程师知识库/07-诊断与标定/06-Bootloader/03-双分区与回滚.md">OTA 双分区与原子回滚</a> ·
  <a href="嵌入式工程师知识库/01-硬件基础/03-功率器件与电源/06-DCDC原理.md">同步 Buck DC-DC 功率级</a>
</p>

## 知识体系导航

| 分层 | 知识域 | 核心主题 |
| :--- | :--- | :--- |
| **总览** | [00-总览](嵌入式工程师知识库/00-总览/README.md) | 知识地图、L0～L3 学习路线、工程术语表与图表规范 |
| **底层基础** | [01-硬件基础](嵌入式工程师知识库/01-硬件基础/README.md) | 电路与上下拉、原理图与最小系统、功率器件与电源、模拟电路、PCB 常识 |
| **底层基础** | [02-芯片与体系结构](嵌入式工程师知识库/02-芯片与体系结构/README.md) | 体系结构与启动、ARM Cortex-M、NXP S32K、TriCore 多核与 TC377 |
| **底层基础** | [03-编程语言](嵌入式工程师知识库/03-编程语言/README.md) | C 语言位操作与指针、寄存器编程、数据结构、MISRA-C、嵌入式 C++ 与汇编 |
| **底层基础** | [04-操作系统](嵌入式工程师知识库/04-操作系统/README.md) | 裸机状态机、RTOS 调度与同步内存、FreeRTOS、OSEK 与嵌入式 Linux |
| **车规核心** | [05-MCAL与外设驱动](嵌入式工程师知识库/05-MCAL与外设驱动/README.md) | MCAL 分层架构与九大外设模块（双平台对照）、DMA 与 CDD 设计方法论 |
| **车规核心** | [06-汽车网络通讯](嵌入式工程师知识库/06-汽车网络通讯/README.md) | CAN/CAN-FD、LIN、DBC/ARXML 数据库、CanTp 传输层、网络管理与车载以太网 |
| **车规核心** | [07-诊断与标定](嵌入式工程师知识库/07-诊断与标定/README.md) | UDS 全服务分档与 OBD、Dcm/Dem、DID/ODX、XCP 标定与 Bootloader |
| **车规核心** | [08-AUTOSAR架构](嵌入式工程师知识库/08-AUTOSAR架构/README.md) | 分层架构与 ARXML、OS/SchM、模式与监控、通讯/内存栈、RTE 与多核加密 |
| **车规核心** | [09-功能安全与信息安全](嵌入式工程师知识库/09-功能安全与信息安全/README.md) | ISO 26262、FTA/FMEDA/FFI、TC377 SMU、E2E/WdgM、ISO 21434 与 HSM/SHE |
| **专业应用** | [10-电机控制与电驱](嵌入式工程师知识库/10-电机控制与电驱/README.md) | 无感 FOC、单电阻 SVPWM、磁链观测器、弱磁与保护、纯 C11 闭环仿真库 |
| **工程实战** | [20-工具链与工程化](嵌入式工程师知识库/20-工具链与工程化/README.md) | IDE/Git、编译器与链接脚本、AUTOSAR 配置质量与 Python ARXML 提效脚本 |
| **工程实战** | [21-调试与测试](嵌入式工程师知识库/21-调试与测试/README.md) | 调试器、CANoe/CAPL 工具、单元测试自动化、排障方法论与踩坑案例库 |
| **工程实战** | [22-项目实战](嵌入式工程师知识库/22-项目实战/README.md) | 练手项目、双平台模板、AUTOSAR-CP 项目手册（16 章/454 原图）与水泵 FOC 实战 |
| **参考成长** | [30-标准与书籍笔记](嵌入式工程师知识库/30-标准与书籍笔记/README.md) | AUTOSAR SWS / ISO 规范笔记、TC377/S32K 手册阅读地图与本地原件台账 |
| **参考成长** | [31-面试与成长](嵌入式工程师知识库/31-面试与成长/README.md) | 手写高频代码题、128 题汽车电子面试题库（全带出处回链）与成长路线 |
| **参考成长** | [32-资源收藏](嵌入式工程师知识库/32-资源收藏/README.md) | 芯片与标准官方下载门户、文献获取渠道、开源项目与精选视频课程 |

## 快速上手

- **底层与驱动补强**：[01-硬件基础](嵌入式工程师知识库/01-硬件基础/README.md) → [05-MCAL与外设驱动](嵌入式工程师知识库/05-MCAL与外设驱动/README.md) → [02-芯片与体系结构](嵌入式工程师知识库/02-芯片与体系结构/README.md)
- **车规通讯与 AUTOSAR 主线**：[06-汽车网络通讯](嵌入式工程师知识库/06-汽车网络通讯/README.md) → [07-诊断与标定](嵌入式工程师知识库/07-诊断与标定/README.md) → [08-AUTOSAR架构](嵌入式工程师知识库/08-AUTOSAR架构/README.md) → [AUTOSAR-CP 项目手册](嵌入式工程师知识库/22-项目实战/03-AUTOSAR-CP项目手册/README.md)
- **面试冲刺与排障速查**：[128 题面试题库](嵌入式工程师知识库/31-面试与成长/02-汽车电子面试题库/README.md) · [踩坑案例库](嵌入式工程师知识库/21-调试与测试/05-踩坑案例库/README.md) · [工程术语表](嵌入式工程师知识库/00-总览/术语表.md)

```console
git clone https://github.com/Mr-DCM/Autosar-Embedded-Notes.git
cd Autosar-Embedded-Notes

# 运行纯 C11 无感 FOC 闭环仿真单元测试（Linux / macOS / WSL / MinGW；Windows 亦可用 build_and_test.ps1）
make -C 嵌入式工程师知识库/10-电机控制与电驱/examples/foc_ref_c11 test

# 本地运行全库健康体检与 SVG/PNG 孤儿资产检查
pwsh ./tools/check.ps1 -SkipLocalHtml
python3 ./tools/verify_svg.py --quiet --check-orphans "嵌入式工程师知识库"
```

---

## 仓库结构

```text
.
├── 嵌入式工程师知识库/                  # 知识库唯一内容根目录（599 md，三层目录封顶）
│   ├── 00-总览/                         # 知识地图、学习路线、术语表、图表规范与质量审核报告
│   ├── 01-硬件基础/                     # 电路、原理图与最小系统、功率器件与电源、模拟电路、PCB
│   ├── 02-芯片与体系结构/               # 体系结构与启动、Cortex-M、S32K、TriCore 多核、TC377、行业版图
│   ├── 03-编程语言/                     # C 位操作/指针/寄存器、数据结构、MISRA-C、C++ 与汇编
│   ├── 04-操作系统/                     # 裸机状态机、RTOS 调度与同步内存、FreeRTOS、OSEK、Linux
│   ├── 05-MCAL与外设驱动/               # MCAL 分层、九大外设双平台实现、DMA 与 CDD 设计方法论
│   ├── 06-汽车网络通讯/                 # CAN/CAN-FD、LIN、DBC/ARXML、传输层、网络管理与以太网
│   ├── 07-诊断与标定/                   # UDS 全服务与 OBD、Dcm/Dem、DID/ODX、XCP 标定与 Bootloader
│   ├── 08-AUTOSAR架构/                  # 分层与 ARXML、OS/SchM、模式监控、通讯/内存栈、RTE、多核加密
│   ├── 09-功能安全与信息安全/           # ISO 26262、FTA/FMEDA/FFI、TC377 SMU、E2E/WdgM、ISO 21434 与 HSM
│   ├── 10-电机控制与电驱/               # 无感 FOC、单电阻 SVPWM、磁链 PLL、弱磁保护与 foc_ref_c11 仿真库
│   ├── 20-工具链与工程化/               # IDE/Git、编译器与构建、AUTOSAR 配置质量与 ARXML 提效脚本
│   ├── 21-调试与测试/                   # 调试器、CANoe/CAPL、单元测试自动化、调试方法论与踩坑案例库
│   ├── 22-项目实战/                     # 练手项目、双平台模板、AUTOSAR-CP 项目手册（16 章/454 原图）与复盘
│   ├── 30-标准与书籍笔记/               # AUTOSAR SWS / ISO 规范笔记、芯片手册阅读地图与本地原件台账
│   ├── 31-面试与成长/                   # 手写代码题、128 题汽车电子面试题库（附出处回链）与成长路线
│   ├── 32-资源收藏/                     # 芯片与标准官方门户、文献获取渠道、开源项目与精选课程
│   ├── 99-归档/                         # 草稿与过时笔记暂存区
│   └── README.md                        # 知识库总导航与维护约定
├── references/                          # 本地参考资料库（标准 PDF、源 HTML 与参考工程；当前已 .gitignore）
├── tools/                               # 工程门禁与渲染工具集
│   ├── check.ps1                        # 全库体检脚本（死链、UTF-8 无 BOM、头部等级行、GFM 防误删线）
│   ├── verify_svg.py                    # 641 张 SVG 合法性及全库 SVG/PNG/PUML 孤儿资产门禁
│   ├── audit_svg_aesthetics.py          # SVG 几何线段零交叉与美学审计工具
│   ├── render_svg_gallery.py            # SVG 批量渲染画廊工具
│   ├── render_wavedrom_svg.py           # WaveDrom 波形渲染脚本
│   ├── puml-theme-kb.iuml               # PlantUML 统一工程主题
│   └── skills/                          # 本地工程化技能插件目录
├── .github/
│   ├── assets/                          # README 深/浅主题 Hero 海报与 25 FPS 3D 图解动图
│   └── workflows/check.yml              # GitHub Actions 自动门禁（文本体检 + SVG 孤儿 + C11 单测）
├── .gitignore
├── LICENSE
└── README.md
```

## 工程治理与门禁

- **目录与骨架约定**：所有笔记严格遵循 `<一级知识域>/<两位专题>/<序号-主题.md>` 三层目录上限；篇首自带 `> 等级：Lx ｜ 前置：...`，图文资源统一托管于各域 `_assets/{svg,png,puml,wavedrom}/`。
- **自动化检查链路**：每次推送至 `main` 自动触发 [check.yml](.github/workflows/check.yml)，依次执行 [check.ps1](tools/check.ps1)、[verify_svg.py](tools/verify_svg.py) 与 `foc_ref_c11` C11 闭环仿真单测；另配有 [audit_svg_aesthetics.py](tools/audit_svg_aesthetics.py) 做几何交叉线审计。
- **原件隔离策略**：大型 PDF/ZIP 标准包、芯片手册与离线参考工程存放于本地 `references/`（当前已由 [.gitignore](.gitignore) 排除），仓库内 [30-标准与书籍笔记/03-本地资料归档索引](嵌入式工程师知识库/30-标准与书籍笔记/03-本地资料归档索引/README.md) 仅维护轻量 Markdown 台账。

## License

本项目基于 [MIT License](LICENSE) 开源。如果这份知识库对你的汽车嵌入式开发或面试准备有所帮助，欢迎点亮右上角 **Star** 支持，或通过 Issue 提出勘误与补充建议。
