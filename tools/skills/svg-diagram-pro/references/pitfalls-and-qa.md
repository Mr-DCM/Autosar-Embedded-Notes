# 避坑实战库与质检门禁说明（Pitfalls & QA）

沉淀自大量嵌入式工程图表实测制作与多轮视觉回归审计中的高发坑点。

---

## 1. 构图与排版 8 大高发坑

1. **短箭头硬塞长中文 → 压框或挤成两行**：
   - 错：两框间距仅 `36px`，上方放 7 个中文字标签。
   - 对：宁可加宽间距（`>= 文本估宽 + 24px`），或把长说明放入独立浅底胶囊块，保持箭头标签单行利落。
2. **多目标交叉连线（Spaghetti Routing）**：
   - 错：左侧 4 个节点直接斜线连右侧 4 个节点导致 `crossings >= 2`。
   - 对：按目标顺序重排左侧节点，或引入中央**垂直汇流总线（Bus Corridor）**先合流再分流，确保 `audit_svg_aesthetics.py` 报告 `crossings = 0`。
3. **文本右侧/底部被裁切**：
   - 错：`<text>` 靠近 `x=width` 或多行文本超出卡片高度。
   - 对：严格用 `design-tokens.md` §5 测宽公式留足内边距；`verify_svg.py` 会自动拦截超出 `viewBox` 左右边界 `> 4px` 的文本。
4. **层叠顺序（z-order）把箭头盖在卡片下面**：
   - 对：SVG 按文档顺序绘制，应先画背景容器 → 再画节点卡片 → 最后画前景连线与胶囊标签（跨框虚线尤其要放到 `<svg>` 后段）。
5. **同图塞入过多概念导致信息过载**：
   - 对：单张图最多表达 1 个核心主题；元素过多时宁可拆成两张逻辑互补的横向图，也不画 `height > 1100px` 的巨幅长图。
6. **瘦长比例（`h/w > 2.0`）**：
   - 错：6～8 个步骤全竖着一字排开，导致文档里占满两屏。
   - 对：横向排布或 2 行折返排布，将 `h/w` 控制在 `0.42～0.62`。
7. **文字与背景对比度不足**：
   - 对：浅色填充卡上必须使用对应语义深色文字（如蓝卡 `#EDF3FA` 配 `#2F4B6E`，黄卡 `#FFF2CC` 配 `#8A6100`），禁止在黄/绿浅底上用浅灰或纯白字。
8. **为追求“对称美观”而丢失时序/交互内核**：
   - 错：把“轮询 vs 中断”等时序对比图拆成左右两半，并省去 `CPU ↔ 外设` 的往返查询/清标志箭头，导致失去同刻延迟对比的直观性。
   - 对：涉及**时间/延迟对比**必须改为上下共享横向时间轴 + 同一垂直事件基准线 `t_event` 贯通上下 + 保留真实往返交互箭头 + 显式标出 `Δt_A` vs `Δt_B` 跨度。

---

## 2. 硬件拓扑、物理公式与数值正确性红线（交付前必审）

**核心反思：几何/视觉门禁通过 ≠ 物理与工程内容正确。** 交付前必须跳出“搬运笔记文字”惯性，逐项完成以下 4 项独立硬核对：

### A. 物理定律与量纲自证（严禁盲抄旧图/旧笔记）
- 凡图上出现物理关系式，**必须按量纲重新推导一遍**：
  - *真实反面案例（曾漏过一次）*：把“感应电动势”误写成“磁通量 $\Phi \propto A \cdot di/dt$”——磁通量 $\Phi = B \cdot A \propto A \cdot I$，真正与电流变化率成正比的是 **感应势 $d\Phi/dt \propto A \cdot di/dt$**。
- **硬件拓扑极性硬核对**（历史上 5 处 P0 均出自手绘电路画反）：
  - **PMOS 高边开关**：`Source (S)` 接正电源 `+12V`，`Drain (D)` 接负载到地；体二极管阳极在 `D`、阴极在 `S`（关断反偏）；上拉电阻 `Rgs` 接在 `G` 与 `S` 之间。
  - **NMOS 低边开关**：`Drain (D)` 接负载，`Source (S)` 接 `GND`；正常高边 NMOS 驱动须配自举/电荷泵使 $V_G > V_{\text{bat}} + V_{GS(\text{th})}$。
  - **感性负载续流二极管**：并联在电感/线圈两端，**阴极（带杠端）朝正电源**，阳极朝开关漏极/集电极，正常导通时反偏、关断时给感应电动势提供续流通路。
  - **RC + 按键复位电路**：快速放电二极管**并联在充电电阻 $R$ 两端**（阳极接 `nRST`、阴极接 `VCC`），复位按键直接并联在滤波电容 $C$ 两端短接到地（绝不可把二极管串在按键回路里）。
  - **运放负反馈拓扑**：无论同相还是反相放大，反馈电阻 $R_f$ **必须接回反相输入端（`−`）**，输出端不可误连至 `GND`。
  - **R-2R 梯形 DAC**：左端终端电阻 `2R` 接地，`b0 (LSB) → b_{n-1} (MSB)` 依次经串联 `R` 通向梯形输出节点 / 运放输入端，每位支路串 `2R` 经 SPDT 开关切至 `Vref` 或 `GND`。

### B. 算例数值独立手算复核
- 图上每处数字算例必须独立验算并核对单位换算（禁止沿用正文估算圆整导致的矛盾数字），例如：
  - 热阻算例 $T_j = T_a + P \times \theta_{ja} = 85 + 0.17 \times 350 = 144.5℃$（勿写成 $144℃$），$85 + 0.17 \times 125 \approx 106.3℃$（温升 $21.25℃ \approx 21.3℃$）。
  - 开关纹波 $\Delta I_L = (V_{\text{in}} - V_{\text{out}}) \cdot D / (L \cdot f_{\text{sw}})$、地弹 $\Delta V = L_g \cdot di/dt = 10\text{ nH} \times 50\text{ mA/ns} = 0.5\text{ V}$。

### C. 数学下标与运算符排版铁律
- 物理下标一律用 `<tspan baseline-shift="sub" font-size="8.5">`（正文/公式条用 `9`），**禁止用 `<tspan dy="...">` 拼行内下标**（见 `design-tokens.md §3.1`）。
- 禁止 `≤ ~` 冗余符号（如 `≤ ~40 m` 写成 `≤ 40 m`）、ASCII `~0.4 V`（改 `≈ 0.4 V`）或 ASCII `>>`/`<<`（改 `≫`/`≪`）。

---

## 3. PlantUML 与 WaveDrom 避坑

- **PlantUML 隐形白条坑**：皮肤中 `BackgroundColor #FFFFFF` 只能写在 `document { ... }`，绝不可写在 `root { ... }`，否则活动图 `fork` 同步条会变成白底白条隐形（本 Skill 内置的 `resources/puml-theme-studio.iuml` 已根治此问题，并设 `ActivityBarColor #5A6B84`）。
- **PlantUML 活动图反模式**：严禁使用 `detach` / `kill` 与空 `then`/`else` 分支（容易产生断箭与悬空箭头，`verify_svg.py` 会直接拦截）。
- **PlantUML 熔断原则**：状态机、架构网图、多列决策树在 Graphviz 下极易产生交叉线；一旦 `audit_svg_aesthetics.py` 检出 `crossings >= 1` 或 `h/w > 2.0`，立即改用原生 SVG 重绘。
- **WaveDrom 长中文标签防截断**：`scripts/render_wavedrom_svg.py` 已内置自适应周期宽度；但单个节拍内文字仍建议精简在 `<= 8` 个汉字内，长说明改放 `edge` 或 `foot.text`。

---

## 4. 修图防退化与回滚铁律（Bounded Repair）

当脚本门禁或目视复核发现溢框、重叠、交叉或穿卡时，按以下纪律收敛，**严禁为了凑过审而牺牲信息完整性**：
1. **禁止删减语义标签过审**：修溢框/防重叠时严格按「调宽卡片/留白 → 合理分行 → 改走外围走廊/错开端口 → 才精简冗余修饰词」顺序调整；绝不删除关键触发条件、寄存器名、协议字段或往返交互箭头。
2. **两轮收敛熔断**：若某次微调导致交叉数/穿卡数不降反升，立即撤销该次坐标改动；若连续 **2 轮**坐标微调仍未清零交叉/拥挤，**停止死磕像素，直接更换构图骨架**（如单行改双行、左右栏改上下共享轴、PlantUML 熔断切原生 SVG）。
3. **如实声明验证等级**：仅当亲眼通过 `read_file` 复查 PNG 后才可宣称“视觉过关”；若运行环境缺少无头浏览器导致跳过渲染，必须如实说明“已通过静态几何与语义门禁，未执行无头浏览器目视复核”。

---

## 5. 质检脚本门禁解读与常用命令

### 首选一键闭环：`scripts/finalize_svg.py` & `scripts/doctor.py`
- **一键环境体检**（新机器安装后先跑一次，1 秒确认 Python / 打包卫生 / PlantUML / 无头浏览器状态）：
  ```bash
  python <SKILL>/scripts/doctor.py
  ```
- **一键闭环验收**（按序执行 `verify_svg.py` → `audit_svg_aesthetics.py --strict` → 导出预览 PNG，遇首个失败门禁立即停机；支持 `--json` 输出结构化回执）：
  ```bash
  python <SKILL>/scripts/finalize_svg.py path/to/diagram.svg --out-dir ./preview
  python <SKILL>/scripts/finalize_svg.py path/to/diagram.svg --clean --scale 2 --out-dir ./export --json
  ```

### A. `scripts/verify_svg.py`（11 项硬门禁）
1. UTF-8 无 BOM 编码与 XML 语法解析（`xml.etree.ElementTree`）
2. 零 PlantUML/Graphviz 错误文本（`Syntax Error` / `Graphviz` / `Welcome to PlantUML` / `Cannot decode`）
3. UTF-8 解码零 `U+FFFD` 乱码
4. 尺寸与长宽比上限（`width <= 1200`, `height <= 1250`, `h/w <= 2.8`）
5. PlantUML 包围盒碰撞检测（`link_*` 标签不压 `elem_*` 框、标签互不重叠）
6. 非画布隐形纯白元素检测
7. `<text>` 水平与垂直越界 `viewBox` 裁切拦截（支持 `<g transform="translate">` 与多行 `<tspan>`）
8. 原生 SVG 文本溢出所属 `<rect>` 卡片拦截（解析 CSS `<style>` 字号）
9. 原生 SVG 文本互压重叠检测
10. `--check-orphans`：可选全目录扫描孤儿 SVG、孤儿 PUML、残余非模板围栏及 `.puml` 反模式
11. **公式、物理量纲与下标审计（`v1.4.0` 新增）**：拦截已知量纲谬误（如 `磁通量/Φ ... di/dt` 未写成 `dΦ/dt`）与冗余符号（如 `≤ ~`）；提示平铺下标（`Z0`/`Tj`/`fsw`/`Vout` 等）、ASCII `>>`/`<<` 及 `~0.4 V`（传 `--strict-math` 可升级为硬失败）

### B. `scripts/audit_svg_aesthetics.py`（几何路由与美学分级）
- 支持**单文件**或**整目录**扫描，对原生 SVG 与 PlantUML 统一评级（`--strict` 遇线段交叉、连线穿无关卡片、连线压文字或 `h/w > 2.0` 返回退出码 `1`）：
  ```bash
  python <SKILL>/scripts/audit_svg_aesthetics.py --strict path/to/diagram.svg
  python <SKILL>/scripts/audit_svg_aesthetics.py path/to/svg_dir --json report.json
  ```
- 分级口径：`Tier A`（`crossings == 0`、`edge_card_hits == 0`、`text_edge_hits == 0` 且比例舒适）、`Tier B`（轻度超高/单处微瑕）、`Tier C`（交叉 `x >= 2`、连线穿卡、超瘦长或重度拥挤，须重绘）。

### C. `scripts/render_svg_gallery.py`（无头浏览器高清 PNG 渲染）
- 跨平台自动发现 Edge / Chrome / Chromium，支持 QA 复核模式与无边框 2× Retina 纯净导出：
  ```bash
  # 内部 QA 目视复核（带文件名与尺寸标题）
  python <SKILL>/scripts/render_svg_gallery.py --single a.svg b.svg --out-dir ./preview

  # 直接贴 PPT / Word / 飞书（去横幅无边框 + 2x Retina 高清导出）
  python <SKILL>/scripts/render_svg_gallery.py --single --clean --scale 2 a.svg --out-dir ./export

  # 目录批量拼图册（Contact Sheets，每页 12~15 张）
  python <SKILL>/scripts/render_svg_gallery.py --gallery ./docs --per-page 15 --out-dir ./gallery
  ```

### D. `scripts/compose_hybrid_png.py`（路线 D 混合 3D 底图 + SVG 矢量叠层合成）
- 自动按魔数识别 JPEG/PNG/WebP 并以 base64 内联至 SVG，支持 `--verify` 门禁与 `--keep-svg` 留存源稿：
  ```bash
  python <SKILL>/scripts/compose_hybrid_png.py --base base.jpg --overlay overlay.svg --out final.png --scale 2 --verify
  ```
- 若 `--base` 或 `--overlay` 含公司加密头 `%TSD-Header-`，立即打印 `[ENCRYPTED]` 并返回退出码 `3`，绝不静默产出破图。

---

## 6. 文档集成卫生清单（嵌入 Markdown 时）

- 文件编码统一 **UTF-8 无 BOM**。
- Markdown 引用采用纯相对路径 `![清晰图题](relative/path/name.svg)`，不附带 `> 图源：` 冗余行。
- 当用原生 SVG 替换原 PlantUML 生成的 SVG 时，**同步删除对应旧 `.puml`**，避免残留过期源码误导后续维护。
- 正文修改协议字段、枚举值、寄存器名或数值计算后，**必查伴生 SVG 文本是否同步更新**（防止图文打架）。
