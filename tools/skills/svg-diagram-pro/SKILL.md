---
name: svg-diagram-pro
description: >-
  嵌入式高级静态插图（全开发流程统一 7 色低饱和工程风静态 SVG 与混合 3D 概念 PNG 制图工作坊，常规静态图默认首选）。当为系统、架构、软件（含单模块应用层代码状态机逆向分析）、硬件（原理图/高清数字波形/寄存器位域/2D 工程曲线/电机与物理 3D 剖面概念图）或测试排障编写 Markdown / PPT / 文档静态配图，或需要将文字逻辑、ASCII 字符画、PlantUML、WaveDrom、实拍/手册底图或劣质旧 SVG 升级为统一、美观、零交叉、零插件依赖的静态 SVG / 2× 高清 PNG 时激活。凡用户显式要求独立可交互 HTML 网页图、Explainer 单页交互讲解、Story 演示视频、PR diff 可视化、全仓库 Code Analysis 架构体检（模块耦合/循环依赖/复杂度热点）或点名 archify 时，一律交由 archify-pro 处理，切勿抢触发或同时激活。
---

# 嵌入式高级插图（`svg-diagram-pro` · `v1.4.0`）

为嵌入式与软件工程全开发流程（**系统 / 架构 / 软件 / 硬件 / 测试 / 性能优化 / 变更评审 / 物理概念直觉**）生产**逻辑清晰、色彩统一、零交叉、零插件依赖**的高级静态插图（白底 `#FFFFFF` + 7 色低饱和工程风，覆盖轻量 `.svg` 与 2× 锐利 `.png`）。

> **版本**：`v1.4.0`（2026-12-14，详见 [VERSION](./VERSION)） · 所有辅助脚本与皮肤均自包含于本 Skill 目录（下称 `<SKILL>`），跨任意项目与 Agent 开箱即用，无需外部 `pip` 依赖。新环境可运行 `python <SKILL>/scripts/doctor.py` 一键体检。

---

## 1. 灵魂优先：先解构逻辑内核，再选引擎与骨架（严禁“照字画框”或“为美观牺牲内核”）

> **最高设计准则：颜值服务于逻辑内核，特殊类型特殊处理。** 绝不为了套统一卡片模板而删掉最能说明本质的交互箭头、同刻时间对齐参照或物理连接关系。

落笔前必须完成 3 步信息抽象：
1. **抓住这张图的“灵魂信号”**：先自问读者看这张图最需要一眼看懂什么（是*层级归属*？*同刻延迟差*？*往返交互顺序*？*电气极性*？还是*状态死胡同*？），选定最能放大该信号的构图方式；再提炼 1 句核心结论放进副标题。
2. **确立 1 条主阅读方向**：严格单一主轴（`L→R` 流水/时间轴 或 `T→B` 分层/决策），每张图聚焦 1 个核心主题、容器嵌套 `<= 3` 层。
3. **选定最匹配的出图路线与 10 大构图骨架**（详细骨架几何布局与特殊类型规则见 [references/skeleton-playbook.md](./references/skeleton-playbook.md)）：

| 路线 | 适用场景（10 大全栈骨架） | 产出方式 |
|---|---|---|
| **路线 A：原生手写 7 色 SVG（主力推荐）** | ① 分层/分带系统架构 · ② 控制闭环与信号流水线 · ③ 存储分区/数据结构/位域 · ④ 平面零交叉状态机（含代码逆向 FSM） · ⑥ 横向比例时间轴/双机制时序对比 · ⑦ 硬件原理图与 2D 工程曲线 · ⑧ 多列排障决策树与方案对比矩阵 · ⑨ 耗时瀑布图（启动/抢占剖面） · ⑩ 前后变更对比图（架构/FSM Delta） · ASCII 升级 / 劣质旧图重绘 | 手写 UTF-8 无 BOM 原生 `.svg`，遵循 [references/design-tokens.md](./references/design-tokens.md) |
| **路线 B：PlantUML 7 色皮肤离线渲染** | ⑤ 标准多角色交互时序图（Sequence，参与者 `<= 5`、步数 `<= 14`、无复杂跨列回环） | 写 `.puml` → 运行 [render_puml_svg.py](./scripts/render_puml_svg.py)（自动注入 [puml-theme-studio.iuml](./resources/puml-theme-studio.iuml)）；**熔断规则**：若产出出现交叉线 `>= 1`、瘦长 `h/w > 2.0` 或拥挤，必须切换路线 A 重绘原生 SVG |
| **路线 C：WaveDrom 高清波形 / 位域** | ⑦ 高清数字时序波形（`signal` 模式：时钟/总线/采样点/电平跳变）与 ③ 寄存器/帧位域（`reg` 模式，默认 MSB 在左） | 写 `.json` → 运行 [render_wavedrom_svg.py](./scripts/render_wavedrom_svg.py) `<in.json> <out.svg>` |
| **路线 D：3D 物理底图 + 确定性 SVG 精确叠层（显式按需）** | **仅当用户显式要求** 3D 剖面/实物质感概念图（电机定转子/电磁场/散热堆叠）、给现成手册图/CAD 图/示波器截图加标注，或征得用户同意时启用；日常逻辑/电路/数学曲线默认走路线 A/B/C（零中断） | 详见 [references/hybrid-3d-overlay.md](./references/hybrid-3d-overlay.md)：获取无字正视底图并立即原样复制归位至 `<项目根>/_ai_staging/`（优先宿主生图能力如 `image-generator` / 外部 MCP / 用户底图；均无时降级路线 A 2.5D SVG）→ 写精确 SVG 叠层（参考 [hybrid-overlay-template.svg](./examples/hybrid-overlay-template.svg)）→ 运行 [compose_hybrid_png.py](./scripts/compose_hybrid_png.py) 导出 2× 高清 `.png` |

### 代码逆向出图规范（Code-to-Diagram）
当输入是 C / C++ / Python 源码（如应用层状态机 `switch(state)`、回调表、驱动初始化），**必须阅读 [references/code-to-fsm.md](./references/code-to-fsm.md)**：
- 先抽取「`From | Event | Guard | Action | To | Priority`」六列迁移表，禁止逐行直译；
- 顺手扫描 5 类状态机代码隐患（漏 `default`、过渡态无超时、故障优先级倒挂、不可达态、并发未保护），在图上用红色虚线警示徽章原地标出。

> 精密硬件符号（NMOS/PMOS/续流二极管/运放/GND）与 2D 工程曲线、阴影滤镜、尺寸跨度微件可直接复用 [references/components-library.md](./references/components-library.md)；绘制三相 `120°` 正弦、严格 `90°` `α-β` 正交波、RC 充放电或一阶波特图时直接运行 [gen_math_curve.py](./scripts/gen_math_curve.py) 输出数学精确 `<path>`；各路线少样本参考见 [examples/](./examples/)。

---

## 2. 统一「7 色低饱和工程皮肤」速查

固定画布白底 `#FFFFFF`、标准宽 `1060～1120px`、高 `420～650px`（黄金横向比 `h/w ≈ 0.42～0.62`）、容器浅灰底 `#F7F9FC`（描边 `#AAB8CC`），完整 CSS `<style>` 与 `<defs>` 模板见 [references/design-tokens.md](./references/design-tokens.md)：

| 语义色 | Fill 填充 | Stroke 描边 | Title / 强文字 | 推荐工程语义 |
|---|---|---|---|---|
| **工程蓝** | `#EDF3FA` | `#7A96BC` | `#2F4B6E` | 核心主干、MCU/BSW、常规逻辑处理 |
| **状态绿** | `#EAF4E4` | `#5B9A4D` | `#3F6F35` | 正常态、通过/放行、输出链路、验证闭环 |
| **驱动橙** | `#FDF0E3` | `#E07B39` | `#B3541E` | 硬件外设、功率/驱动级、CANH、外部激励 |
| **协议紫** | `#F0EBFA` | `#7B5FB5` | `#5B3E96` | 协议/配置/ARXML、安全核/HSM、中断与关键服务 |
| **信号黄** | `#FFF2CC` | `#BF9000` | `#8A6100` | 时钟/PLL、校验/分支判断、唤醒源、高亮提示 |
| **告警红** | `#FCEAEA` | `#D9534F` | `#A12F2B` | 故障/Bus-Off/Trap、硬件保护、设计红线警告 |
| **石板灰蓝** | `#F7F9FC` | `#AAB8CC` | `#1F3A5F` / `#5A6B84` | 主标题 `#1F3A5F`、副标题与正交连线 `#5A6B84`、次要说明 `#4A5A72` |

---

## 3. 制图硬红线（避坑要点，详见 [references/pitfalls-and-qa.md](./references/pitfalls-and-qa.md)）

1. **零交叉正交布线与端口均分**：先排平面拓扑再写坐标；同侧多入口间距 `>= 18px` 均分，近正对端口偏差 `<= 12px` 强制拉直共轴；严禁连线横穿无关卡片或压过文字正中，回环统一走外围走廊；`<marker>` 箭头放 `<defs>`。
2. **中英测宽与留白防溢框**：估算文本宽统一按「中文 `1.0 × font-size` + ASCII `0.58 × font-size`」，卡片左右至少留 `24～32px` 内边距；箭头上方文字须给足水平跨度，**绝不把短词挤成两行或压在相邻方框上**。
3. **特殊类型保留内核信号（时序对比铁律）**：对比两种机制的时间响应/延迟/带宽（如轮询 vs 中断、CPU 搬运 vs DMA、阻塞 vs 异步、经典 CAN vs CAN-FD）时，**必须采用上下共享同一横向时间轴 + 贯通垂直事件基准线 `t_event` + 保留真实往返交互箭头 + 同刻延迟跨度对比（`Δt_A` vs `Δt_B`）**，禁止拆成左右两栏而丢失同刻对齐参照。
4. **技术、公式、算例与下标零硬伤（几何过关 ≠ 内容正确）**：硬件图交付前必核拓扑极性（PMOS `S` 接电源且体二极管反偏、续流二极管阴极朝正电源、运放负反馈回反相端、复位按钮与放电二极管并联）；**严禁盲抄旧图/旧笔记文字**，图上每条物理公式必核量纲（如区分磁通量 $\Phi \propto A\cdot I$ 与感应势 $d\Phi/dt \propto A\cdot di/dt$）、每处数值算例必独立手算复核；物理下标一律用 `<tspan baseline-shift="sub">`（不用平铺 ASCII 或 `<tspan dy>` 行内偏移，见 `design-tokens.md §3.1`）；代码/标准图顺箭头做 Reader Check 与源码寄存器/枚举 100% 核对；凡估算或手册典型耗时须标明「示意」。
5. **底部工程总结栏**：复杂系统/电路/决策图在画布底部加一条浅底圆角注脚条，收敛 1～2 条核心公式、参数红线或选型结论，大幅提升“一眼看懂”体验。
6. **Markdown 集成与交付卫生（仅在嵌入文档时适用）**：
   - 纯相对路径嵌入 `![清晰标题](相对路径.svg)`，**不写多余 `> 图源：` 尾注**；
   - UTF-8 无 BOM；原生 SVG 替代旧 PlantUML 时，同步删除伴生 `.puml` 防孤儿告警；
   - 如需粘贴至 PPT / Word / 飞书 / 评审材料，可顺带用 `render_svg_gallery.py --single` 导出高清 `.png`。

---

## 4. 强制闭环验收（一键门禁 + 肉眼过关才算完成）

每产出或翻新一张 SVG，**必须按顺序执行闭环验收**（脚本位于同级目录 [scripts/](./scripts/)，执行时替换为绝对路径 `<SKILL>`）：

```bash
# 首选一键闭环（顺序执行 verify_svg + audit_svg_aesthetics --strict + 导出 PNG，遇首个失败即停）：
#   - 内部 QA 复核（支持 --json 输出结构化回执）：
python <SKILL>/scripts/finalize_svg.py <target.svg> --out-dir <tmp_preview_dir>
#   - 直接贴 PPT / Word / 飞书（去边框无标题 + 2x Retina 锐利导出）：
python <SKILL>/scripts/finalize_svg.py <target.svg> --clean --scale 2 --out-dir <export_dir>

# 批量目录检查或分步排查时，也可单独调用：
python <SKILL>/scripts/verify_svg.py --strict-math <target.svg-or-dir>
python <SKILL>/scripts/audit_svg_aesthetics.py --strict <target.svg-or-dir>
python <SKILL>/scripts/render_svg_gallery.py --gallery <dir> --out-dir <gallery_dir>

# 路线 D 混合 3D 底图 + 确定性 SVG 叠层一键合成 2x Retina PNG：
python <SKILL>/scripts/compose_hybrid_png.py --base <base.jpg|png> --overlay <overlay.svg> --out <final.png> --scale 2 --verify
```

**多模态目视复核、内容终审与修补纪律（不可省略）**：
- 使用 `read_file` 查看导出的 PNG，核对无截断、无溢框、无连线穿卡/压字、无悬空/交叉箭头、重心平衡；**同时独立完成一次「量纲/公式/算例/下标」内容复核**（视觉过关不能替代物理正确性审查）；若无头浏览器不可用，回复中必须如实声明「仅通过静态门禁，未执行目视复核」。
- 修图严禁为凑过审删减语义标签或关键条件；连续 2 轮坐标微调不收敛时直接换骨架重画（详见 [references/pitfalls-and-qa.md](./references/pitfalls-and-qa.md)）；最后清理临时预览 PNG（除非用户需要导出 PNG）。

---

## 5. 版本与维护（SemVer）

- **`v1.4.0`（2026-12-14）**：公式、物理量纲与 3D 锚点质检跃升——沉淀全库 v7 与路线 D D1～D5 实战教训：[verify_svg.py](./scripts/verify_svg.py) 新增 Check 11（拦截 `Φ ∝ di/dt` 量纲错误与 `≤ ~` 冗余运算符，并支持 `--strict-math` 扫描平铺物理下标 / ASCII `>>` / `~数值`）；在 [design-tokens.md](./references/design-tokens.md) §3.1 固化 `<tspan baseline-shift="sub">` 规范（禁用行内 `<tspan dy>` 防堆叠误报）；在 [pitfalls-and-qa.md](./references/pitfalls-and-qa.md) 与 [hybrid-3d-overlay.md](./references/hybrid-3d-overlay.md) 强制前置「独立公式量纲 + 算例手算 + PIL 像素锚点采样」三复核，并升级 [hybrid-overlay-template.svg](./examples/hybrid-overlay-template.svg) 下标示范。
- **`v1.3.1`（2026-12-11）**：调整路线 D 底图归位方式——将 [references/hybrid-3d-overlay.md](./references/hybrid-3d-overlay.md) 后端 1 由同盘移动（`Move-Item` / `mv`）改为原样复制（`Copy-Item` / `cp`）至 `<项目根>/_ai_staging/`，保留会话原图避免破坏对话预览并兼容跨盘/文件占用场景（仍严禁解密或剥离加密头）。
- **`v1.3.0`（2026-12-11）**：高性价比精度与护栏升级——新增零依赖数学曲线生成器 [gen_math_curve.py](./scripts/gen_math_curve.py)（内置三相 `120°`、严格 `90°` 正交波、RC 充放电、一阶波特图及自定义安全公式）；在路线 D 明确“非 3D 需求默认纯 SVG、显式要求或征得同意才调文生图”防误触发护栏；补齐 [waterfall-ecu-boot.svg](./examples/waterfall-ecu-boot.svg)（骨架 ⑨ 标杆）与 [hybrid-overlay-template.svg](./examples/hybrid-overlay-template.svg)（路线 D 叠层模板）。
- **`v1.2.1`（2026-12-11）**：优化路线 D 原始底图落位规范——约定文生图底图出图后立即原样原子移动至 `<项目根>/_ai_staging/` 浅目录（不留存深层会话临时目录、建议 `.gitignore` 忽略、不改变加密状态），便于用户一眼查找与合规处理。
- **`v1.2.0`（2026-12-11）**：新增 **路线 D（3D 物理底图 + 确定性 SVG 精确叠层）**——新增 [compose_hybrid_png.py](./scripts/compose_hybrid_png.py)（魔数识别、base64 内联、SVG 门禁校验、2× 无边框 PNG 合成及 `%TSD-Header-` 加密前置拦截退出码 `3`）与 [references/hybrid-3d-overlay.md](./references/hybrid-3d-overlay.md)（跨 Agent 四级降级链、正视无字底图提示词铁律与电机/FOC 物理校准规范），全面打通 Markdown / PPT / HTML 三端静态插图交付。
- **`v1.1.0`（2026-12-11）**：高命中率与质检闭环升级——新增一键闭环脚本 [finalize_svg.py](./scripts/finalize_svg.py)（含 `--json` 回执）与环境体检 [doctor.py](./scripts/doctor.py)；[audit_svg_aesthetics.py](./scripts/audit_svg_aesthetics.py) 新增「连线穿无关卡片」与「连线压文字」几何检测；构图骨架由 8 大扩充至 **10 大**（新增 ⑨ 耗时瀑布图、⑩ 前后变更对比图）；补充端口均分/共轴拉直规范、修图两轮收敛铁律与源码 Reader Check / 示意实测区分准则。
- **`v1.0.0`（2026-12-11）**：首个正式发版——完整自包含 7 色低饱和工程视觉规范、8 大全栈构图骨架（含共享时间轴对比铁律与代码逆向 FSM 6 列迁移表）、精密硬件符号库、三引擎离线脚本（原生 SVG / PlantUML / WaveDrom `signal` & MSB-Left `reg`）、4 步闭环质检门禁与 2× 高清无边框 PNG 导出。
- **版本升级约定**：修订号（`v1.2.x`）用于脚本缺陷修复与文档勘误；次版本号（`v1.x.0`）用于新增出图路线、构图骨架、硬件符号或新皮肤主题；升级时同步更新 [VERSION](./VERSION) 与本节记录。
