# 设计系统规范（Design Tokens · 白底 7 色低饱和工程风）

本文件固化经过大量嵌入式工程图表实测验证的视觉规范，确保不同场景、不同批次生成的 SVG 具有一致的出版级质感。

---

## 1. 画布尺寸与比例基线

| 场景类型 | 推荐宽 (`width`) | 推荐高 (`height`) | 黄金长宽比 (`h/w`) | 边距 (`margin`) |
|---|---:|---:|---:|---:|
| 标准横向架构 / 流水线 / 对比 / 电路 | `1080`（`1060～1120`） | `440～580` | `0.41～0.54` | 左右 `24px`，上下 `20～24px` |
| 多列排障决策树 / 复杂分层系统 | `1100`（`1080～1120`） | `560～660` | `0.51～0.60` | 左右 `24px`，上下 `20～24px` |
| 紧凑单行链路 / 寄存器位域 | `1040～1080` | `320～440` | `0.30～0.42` | 左右 `24px`，上下 `18～22px` |

- **红线阈值**：`width <= 1200px`，`height <= 1250px`（原生 SVG 尽量 `<= 680px`），严禁生成 `h/w > 2.0` 的细长条图。
- **固定白底**：画布第一层必须放置 `<rect x="0" y="0" width="W" height="H" fill="#FFFFFF"/>`，确保在 GitHub 暗色模式下也能保持清晰白底高对比。

---

## 2. 7 色低饱和语义色板（完整 Hex）

| 色彩名 | 语义角色 | 卡片底色 `fill` | 卡片描边 `stroke` | 标题/深色字 `text` | 浅次级描边（子框） |
|---|---|---|---|---|---|
| **Blue（工程蓝）** | 主干模块、MCU、通用计算与控制流 | `#EDF3FA` | `#7A96BC` | `#2F4B6E` | `#9DB4D1` |
| **Green（状态绿）** | 正常态、输出、放行/通过、验证闭环 | `#EAF4E4` | `#5B9A4D` | `#3F6F35` | `#8EBE82` |
| **Orange（驱动橙）** | 外设/驱动层、功率级、CANH、外部激励 | `#FDF0E3` | `#E07B39` | `#B3541E` | `#E5A272` |
| **Purple（协议紫）** | 协议/配置/ARXML、安全核/HSM、中断与关键服务 | `#F0EBFA` | `#7B5FB5` | `#5B3E96` | `#A994D1` |
| **Yellow（信号黄）** | 时钟/PLL、判断分支、校验/窗口、唤醒源 | `#FFF2CC` | `#BF9000` | `#8A6100` | `#D8B74B` |
| **Red（告警红）** | 故障/Bus-Off/Trap、保护器件、设计红线 | `#FCEAEA` | `#D9534F` | `#A12F2B` | `#E29A97` |
| **Neutral（石板灰蓝）** | 分区底框、连线、标题、正文与注脚 | 容器 `#F7F9FC` / 白卡 `#FFFFFF` | 容器 `#AAB8CC` / 连线 `#5A6B84` | 主标 `#1F3A5F` / 正文 `#3D4E66` / 副标 `#5A6B84` | 网格/虚线 `#CBD5E1` |

> **克制用色原则**：单张图通常主用 **3～5 种语义色** 即可；相邻同层级并列卡片使用不同语义色区分职责，但同一职责/同一信号通道在全图内必须保持同色。

---

## 3. 字体栈、字号阶梯与圆角/线宽

- **字体栈**：
  - 常规中英混排：`"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif`
  - 代码 / 寄存器 / 地址 / 数值：`Consolas, "JetBrains Mono", Menlo, monospace`
- **字号阶梯**：
  - 主标题 `.title`：`18px`（bold，`#1F3A5F`），居中 `y="34"`
  - 副标题 `.subtitle`：`12px`（regular，`#5A6B84`），居中 `y="54"`
  - 区域胶囊标签 / 卡片标题 `.label-*`（如 `.label-blue` / `.label-green`）：`12.5px`（bold，语义深色），胶囊取 `rx="12" height="24"`
  - 卡片正文 `.body`：`11.5px～12px`（regular，`#3D4E66`）
  - 辅助说明 / 箭头注脚 `.muted`：`10.5px～11px`（regular，`#5A6B84`）
- **圆角与线宽**：
  - 大分区外框：`rx="14" stroke-width="1.4"`
  - 标准节点卡片：`rx="10" stroke-width="1.5"`
  - 内部子卡片：`rx="8" stroke-width="1.2"`
  - 胶囊徽标 / 阶段标签：`rx="12" stroke-width="1.2"`
  - 标准连线与箭头：`stroke-width="1.6"`（主干总线/电源轨可加粗至 `2.4～3.0`）

---

## 4. 标准原生 SVG 起始骨架（可直接复用）

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="540" viewBox="0 0 1080 540">
  <defs>
    <style>
      .title { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 18px; font-weight: 700; fill: #1F3A5F; }
      .subtitle { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12px; fill: #5A6B84; }
      .label-blue { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #2F4B6E; }
      .label-green { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #3F6F35; }
      .label-orange { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #B3541E; }
      .label-purple { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #5B3E96; }
      .label-yellow { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #8A6100; }
      .label-red { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 12.5px; font-weight: 700; fill: #A12F2B; }
      .body { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 11.5px; fill: #3D4E66; }
      .muted { font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif; font-size: 11px; fill: #5A6B84; }
      .mono { font-family: Consolas, "JetBrains Mono", Menlo, monospace; font-size: 11px; fill: #2F4B6E; }
    </style>
    <filter id="card-shadow" x="-6%" y="-8%" width="114%" height="122%">
      <feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#1F3A5F" flood-opacity="0.07"/>
    </filter>
    <marker id="arr-slate" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#5A6B84"/>
    </marker>
    <marker id="arr-blue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#7A96BC"/>
    </marker>
    <marker id="arr-green" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#5B9A4D"/>
    </marker>
    <marker id="arr-orange" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#E07B39"/>
    </marker>
    <marker id="arr-purple" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#7B5FB5"/>
    </marker>
    <marker id="arr-yellow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#BF9000"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1 L 9 5 L 1 9 z" fill="#D9534F"/>
    </marker>
  </defs>

  <!-- 1. 白底画布 -->
  <rect x="0" y="0" width="1080" height="540" fill="#FFFFFF"/>

  <!-- 2. 标题区（顶部 0~66px） -->
  <text x="540" y="34" text-anchor="middle" class="title">主标题：清晰概括对象与核心机制</text>
  <text x="540" y="54" text-anchor="middle" class="subtitle">副标题：一句话提炼核心工程结论 · 关键参数或阅读主线</text>

  <!-- 3. 主视觉区（y=70~458） -->
  <rect x="24" y="70" width="1032" height="388" rx="14" fill="#F7F9FC" stroke="#AAB8CC" stroke-width="1.4"/>

  <!-- 4. 底部工程总结栏（y=472~522） -->
  <rect x="24" y="472" width="1032" height="48" rx="10" fill="#EDF3FA" stroke="#7A96BC" stroke-width="1.2"/>
  <text x="540" y="492" text-anchor="middle" class="label-blue">工程要点：核心公式 / 关键约束 / 一句话排障准则</text>
  <text x="540" y="510" text-anchor="middle" class="muted">补充说明：边界条件、版本差异或实测参考值</text>
</svg>
```

---

## 5. 中英字符宽估算与留白公式

为避免中文在 Windows / macOS / Linux 渲染字体略宽导致溢框，计算最小卡片宽时遵循：

$$\text{estWidth} = N_{\text{CJK}} \times \text{fontSize} \times 1.0 + N_{\text{ASCII}} \times \text{fontSize} \times 0.58$$

- **卡片最小宽度** $\ge \max(\text{estWidth}_{\text{each line}}) + 28\text{px}$（单行胶囊标签至少 $+ 24\text{px}$）。
- **箭头旁注最小净距**：若水平箭头上方写标注，两卡片间距 $\ge \text{estWidth}_{\text{label}} + 24\text{px}$，确保单行完整放下、不压两侧边框。
- **高级层次微调**：主节点卡片与浮动胶囊推荐挂 `filter="url(#card-shadow)"`（4%～7% 极轻柔和阴影，见 `<defs>`），外层背景容器与普通文字不加阴影；精密硬件符号与 2D 工程曲线模板见 [components-library.md](./components-library.md)。
