# 精密矢量微件与硬件符号库（Components Library）

直接复用的标准 SVG 片段（严格遵循 7 色低饱和色板），避免每次画硬件原理图、2D 工程曲线或时序跨度时从零手算坐标导致比例失衡或极性画反。

---

## 1. 高级质感滤镜（柔和微阴影 `<defs>`）

仅挂在**主节点卡片 / 浮动徽章胶囊**（`filter="url(#card-shadow)"`），容器底框与文字不加阴影，保持清爽出版级质感：

```xml
<filter id="card-shadow" x="-6%" y="-8%" width="114%" height="122%">
  <feDropShadow dx="0" dy="2" stdDeviation="2.5" flood-color="#1F3A5F" flood-opacity="0.07"/>
</filter>
```

---

## 2. 硬件原理图标准符号片段（100% 电气拓扑校核）

### 2.1 电阻（水平 / 竖直）
```xml
<!-- 水平电阻：中心 (x, y)，宽 48 高 18 -->
<g transform="translate(200, 180)">
  <line x1="-38" y1="0" x2="-24" y2="0" stroke="#5A6B84" stroke-width="1.8"/>
  <rect x="-24" y="-9" width="48" height="18" rx="3" fill="#FFF2CC" stroke="#BF9000" stroke-width="1.6"/>
  <line x1="24" y1="0" x2="38" y2="0" stroke="#5A6B84" stroke-width="1.8"/>
  <text x="0" y="-14" text-anchor="middle" class="label-yellow" style="font-size:11px;">R = 10 kΩ</text>
</g>
```

### 2.2 电容（竖直去耦 / 滤波电容）
```xml
<!-- 竖直电容：中心 (x, y)，上下引线 -26..+26 -->
<g transform="translate(280, 220)">
  <line x1="0" y1="-26" x2="0" y2="-4" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-14" y1="-4" x2="14" y2="-4" stroke="#2F4B6E" stroke-width="2.4"/>
  <line x1="-14" y1="4" x2="14" y2="4" stroke="#2F4B6E" stroke-width="2.4"/>
  <line x1="0" y1="4" x2="0" y2="26" stroke="#5A6B84" stroke-width="1.8"/>
  <text x="20" y="4" class="label-blue" style="font-size:11px;">C = 100 nF</text>
</g>
```

### 2.3 接地符号（GND 三横线）
```xml
<!-- 顶点在 (0, 0)，向下展开 18px -->
<g transform="translate(280, 250)">
  <line x1="0" y1="0" x2="0" y2="8" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-12" y1="8" x2="12" y2="8" stroke="#5A6B84" stroke-width="2.0"/>
  <line x1="-7" y1="13" x2="7" y2="13" stroke="#5A6B84" stroke-width="1.7"/>
  <line x1="-3" y1="18" x2="3" y2="18" stroke="#5A6B84" stroke-width="1.5"/>
</g>
```

### 2.4 续流二极管 / 肖特基二极管（竖直向上：阴极朝正电源！）
```xml
<!-- 阴极(上横杠) 在 y=-10 接正电源，阳极(下三角底) 在 y=+10 接开关漏极 -->
<g transform="translate(360, 180)">
  <line x1="0" y1="-24" x2="0" y2="-10" stroke="#D9534F" stroke-width="1.8"/>
  <line x1="-10" y1="-10" x2="10" y2="-10" stroke="#A12F2B" stroke-width="2.2"/>
  <polygon points="0,-10 -10,10 10,10" fill="#FCEAEA" stroke="#D9534F" stroke-width="1.6"/>
  <line x1="0" y1="10" x2="0" y2="24" stroke="#D9534F" stroke-width="1.8"/>
  <text x="16" y="4" class="label-red" style="font-size:10.5px;">D1 续流</text>
</g>
```

### 2.5 理想运放三角形（明确标注 `+` 同相 / `−` 反相，防反馈接错）
```xml
<!-- 左底边 x=-26，右输出顶点 x=+30；上输入 y=-14，下输入 y=+14 -->
<g transform="translate(460, 200)">
  <polygon points="-26,-30 -26,30 30,0" fill="#EDF3FA" stroke="#7A96BC" stroke-width="1.8"/>
  <text x="-17" y="-10" class="label-blue" style="font-size:13px;">−</text>
  <text x="-17" y="18" class="label-blue" style="font-size:13px;">+</text>
</g>
```

### 2.6 NMOS 低边开关（`D` 上接负载、`S` 下接地、`G` 左驱动，含内部沟道箭头与体二极管 `S→D` 反偏）
```xml
<g transform="translate(200, 260)">
  <circle cx="0" cy="0" r="26" fill="#FDF0E3" stroke="#E07B39" stroke-width="1.4"/>
  <!-- Gate -->
  <line x1="-40" y1="0" x2="-14" y2="0" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-14" y1="-12" x2="-14" y2="12" stroke="#B3541E" stroke-width="2.2"/>
  <!-- Channel bar + inward arrow (N-ch) + Drain/Source -->
  <line x1="-8" y1="-14" x2="-8" y2="14" stroke="#B3541E" stroke-width="1.8" stroke-dasharray="6,3"/>
  <line x1="-8" y1="-10" x2="8" y2="-10" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="8" y1="-10" x2="8" y2="-34" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-8" y1="10" x2="8" y2="10" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="8" y1="10" x2="8" y2="34" stroke="#5A6B84" stroke-width="1.8"/>
  <!-- Channel arrow pointing left-to-channel (source to body) -->
  <polygon points="-7,0 -1,-4 -1,4" fill="#B3541E"/>
  <line x1="-1" y1="0" x2="8" y2="0" stroke="#5A6B84" stroke-width="1.4"/>
  <line x1="8" y1="0" x2="8" y2="10" stroke="#5A6B84" stroke-width="1.4"/>
  <!-- Body Diode S->D (cathode at D, reverse-biased when V_D > V_S, tied to D/S) -->
  <line x1="8" y1="-10" x2="16" y2="-10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="8" y1="10" x2="16" y2="10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="16" y1="-10" x2="16" y2="10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="12" y1="-4" x2="20" y2="-4" stroke="#A12F2B" stroke-width="1.6"/>
  <polygon points="16,-4 12,4 20,4" fill="#FCEAEA" stroke="#D9534F" stroke-width="1.2"/>
  <text x="-34" y="-6" class="label-orange" style="font-size:10px;">G</text>
  <text x="14" y="-22" class="label-orange" style="font-size:10px;">D</text>
  <text x="14" y="28" class="label-orange" style="font-size:10px;">S</text>
</g>
```

### 2.7 PMOS 高边开关（`S` 上接 `+12V`、`D` 下接负载、`G` 左驱动，体二极管 `D→S` 反偏）
```xml
<g transform="translate(360, 260)">
  <circle cx="0" cy="0" r="26" fill="#EDF3FA" stroke="#7A96BC" stroke-width="1.4"/>
  <!-- Gate -->
  <line x1="-40" y1="0" x2="-14" y2="0" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-14" y1="-12" x2="-14" y2="12" stroke="#2F4B6E" stroke-width="2.2"/>
  <!-- Channel bar + outward arrow (P-ch) + Source(top) / Drain(bottom) -->
  <line x1="-8" y1="-14" x2="-8" y2="14" stroke="#2F4B6E" stroke-width="1.8" stroke-dasharray="6,3"/>
  <line x1="-8" y1="-10" x2="8" y2="-10" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="8" y1="-10" x2="8" y2="-34" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="-8" y1="10" x2="8" y2="10" stroke="#5A6B84" stroke-width="1.8"/>
  <line x1="8" y1="10" x2="8" y2="34" stroke="#5A6B84" stroke-width="1.8"/>
  <!-- P-channel arrow pointing outward -->
  <polygon points="4,0 -2,-4 -2,4" fill="#2F4B6E"/>
  <line x1="-8" y1="0" x2="8" y2="0" stroke="#5A6B84" stroke-width="1.4"/>
  <line x1="8" y1="-10" x2="8" y2="0" stroke="#5A6B84" stroke-width="1.4"/>
  <!-- Body Diode D->S (cathode at S=+12V, reverse-biased when OFF, tied to S/D) -->
  <line x1="8" y1="-10" x2="16" y2="-10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="8" y1="10" x2="16" y2="10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="16" y1="-10" x2="16" y2="10" stroke="#D9534F" stroke-width="1.2"/>
  <line x1="12" y1="-4" x2="20" y2="-4" stroke="#A12F2B" stroke-width="1.6"/>
  <polygon points="16,-4 12,4 20,4" fill="#FCEAEA" stroke="#D9534F" stroke-width="1.2"/>
  <text x="-34" y="-6" class="label-blue" style="font-size:10px;">G</text>
  <text x="14" y="-22" class="label-blue" style="font-size:10px;">S(+12V)</text>
  <text x="14" y="28" class="label-blue" style="font-size:10px;">D(负载)</text>
</g>
```

---

## 3. 工程微件片段（2D 坐标图 / 时序跨度 / 编号徽章）

### 3.1 2D 工程坐标轴 + 阈值阴影区 + 数学精确曲线

> 绘制三相 `120°` 正弦、严格 `90°` `α-β` 正交波、RC 指数充放电或一阶波特图时，**不要手算采样点**，直接运行 `scripts/gen_math_curve.py` 生成数学精确 `<path>` 贴入下方坐标系：
> ```bash
> python <SKILL>/scripts/gen_math_curve.py --preset 3phase --box 80,140,360,160
> python <SKILL>/scripts/gen_math_curve.py --preset quadrature --box 80,140,360,160
> python <SKILL>/scripts/gen_math_curve.py --preset bode_1st --box 80,136,350,184
> ```
```xml
<!-- 坐标原点 (x0=80, y0=320)，宽 380 高 190 -->
<g>
  <!-- 安全/阻带阴影区 -->
  <rect x="260" y="136" width="190" height="184" fill="#FCEAEA" opacity="0.45"/>
  <!-- 浅灰虚线参考网格 -->
  <line x1="80" y1="180" x2="450" y2="180" stroke="#CBD5E1" stroke-width="1" stroke-dasharray="3,3"/>
  <line x1="260" y1="136" x2="260" y2="320" stroke="#BF9000" stroke-width="1.3" stroke-dasharray="4,3"/>
  <!-- X/Y 坐标轴 -->
  <line x1="80" y1="320" x2="462" y2="320" stroke="#5A6B84" stroke-width="1.6" marker-end="url(#arr-slate)"/>
  <line x1="80" y1="320" x2="80" y2="124" stroke="#5A6B84" stroke-width="1.6" marker-end="url(#arr-slate)"/>
  <!-- 平滑曲线（如一阶低通幅频响应） -->
  <path d="M 80 156 L 200 156 C 242 156, 260 172, 286 202 L 430 306" fill="none" stroke="#2F4B6E" stroke-width="2.6" stroke-linecap="round"/>
  <!-- -3dB 截止频率拐点圆点 -->
  <circle cx="260" cy="180" r="4.5" fill="#E07B39" stroke="#FFFFFF" stroke-width="1.4"/>
</g>
```

### 3.2 尺寸 / 时序跨度标注条（`Δt` 双箭头）
```xml
<g>
  <rect x="488" y="177" width="322" height="34" rx="7" fill="#FCEAEA" stroke="#D9534F" stroke-width="1.2" stroke-dasharray="4,3"/>
  <line x1="494" y1="203" x2="804" y2="203" stroke="#D9534F" stroke-width="1.5" marker-start="url(#arr-red)" marker-end="url(#arr-red)"/>
  <text x="649" y="193" text-anchor="middle" class="label-red" style="font-size:11.5px;">Δt_poll：白等跨度</text>
</g>
```

### 3.3 序号圆徽章（用于步骤标号，避免纯字符 `①` 在部分系统字形偏小）
```xml
<g transform="translate(64, 128)">
  <circle cx="0" cy="0" r="10" fill="#2F4B6E"/>
  <text x="0" y="4" text-anchor="middle" fill="#FFFFFF" font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, Segoe UI, sans-serif" font-size="11" font-weight="700">1</text>
</g>
```
