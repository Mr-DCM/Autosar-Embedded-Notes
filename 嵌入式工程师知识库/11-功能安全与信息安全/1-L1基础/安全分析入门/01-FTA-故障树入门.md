# 01-FTA-故障树入门

> 等级：L1 ｜ 前置：[01-从一个刹车失灵的故事说起-功能安全全景](../../00-入门导读/01-从一个刹车失灵的故事说起-功能安全全景.md)
> 一句话定位：自顶向下从"整车危害事件"用布尔逻辑门一层层倒推底层故障组合——掌握**最小割集（MCS）布尔化简**、**与门/或门 FIT 与 PMHF 定量计算**，以及 FTA 如何与 FMEDA 及 Part 6 软件安全分析闭环联动。

## 原理

安全分析有两条互补路线：**FMEA/FMEDA 自底向上**（拿着零件/模块逐个问"它坏了会怎样"），**FTA 自顶向下**（拿着违背安全目标的顶事件问"需要哪些底层故障同时或任一发生才会酿成它"）。

FTA（Fault Tree Analysis，依据 IEC 61025 与 ISO 26262-9）的核心逻辑门只有两个：

- **或门（OR）**：任意一个输入成立，输出即成立——**暴露单点风险（SPF）**。
- **与门（AND）**：所有输入同时成立，输出才成立——**体现冗余保护（DPF/MPF）**，但前提是各支路满足独立性（无共因失效 CCF）。

因此看一棵故障树的高手直觉：**越靠近顶事件出现与门，架构冗余越扎实；顶事件下直接挂或门并直通基本事件，就是高危单点故障**。

![车辆意外加速三层故障树（FTA）](../../_assets/svg/安全分析入门-01-FTA-故障树入门-01.svg)

> 图示读法：顶事件"车辆意外加速"由**与门**连接左右两支——必须"扭矩请求异常"**且**"刹车优先失效"同时发生才导致意外加速；左支为**或门**（"双通道踏板同时失效"或"ECU 算错且 E2E 未拦截"），右支为**或门**（"制动信号丢失"或"制动优先逻辑缺陷"）。

---

## 详解

### 1. 标准符号速查（IEC 61025）

| 元素 | 图形特征 | 工程含义 |
|---|---|---|
| **顶事件（Top Event）** | 最顶层矩形 | 对应某条安全目标（SG）的违背事件，由 HARA 输入 |
| **中间事件（Intermediate）** | 中间层矩形 | 仍需继续通过逻辑门展开的系统/子系统异常状态 |
| **基本事件（Basic Event）** | 底部圆圈 | 展开到底层的原子随机硬件故障（带失效率 $\lambda$）或系统性事件 |
| **或门（OR）** | 弧底盾牌 | 布尔加法 $A + B$：任一输入发生即输出 |
| **与门（AND）** | 平底拱顶 | 布尔乘法 $A \cdot B$：全部输入同时发生才输出 |
| **未展开事件（Undeveloped）** | 菱形 | 暂不展开或属外部边界假设的事件（如外部整车电源总成） |
| **转移符号（Transfer）** | 三角形 | 树过大时分页跳转到子故障树 |

---

### 2. 最小割集（MCS）布尔代数推导实例

**最小割集（Minimal Cut Set, MCS）** = 能导致顶事件发生的"最小基本事件集合"（去掉集合中任意一个元素，顶事件即不再发生）。割集所含元素个数称为**阶数（Order）**：
- **1 阶割集（单元素）** = **单点故障（SPF）**，优先级最高，必须优先加安全机制消除；
- **2 阶割集（双元素）** = **双点故障（DPF）**，需检查是否存在共因失效（CCF）并验证潜伏检测间隔（MPFDI）。

#### 布尔化简实战：电子制动扭矩失控树

假设某制动控制模块展开后的逻辑方程为：
- 顶事件 $Top = G_1 + G_2$
- 中间门 $G_1 = A + (B \cdot C)$（$A$ = 单路关断开关故障；$B$ = 主控 MCU 算错；$C$ = 外部监控芯片未拦截）
- 中间门 $G_2 = B \cdot (A + D)$（$D$ = E2E/冗余通道失效）

应用布尔代数**分配律、幂等律（$X \cdot X = X,\; X + X = X$）与吸收律（$X + X \cdot Y = X$）**逐步化简：

1. **展开代入**：
   $$Top = A + (B \cdot C) + B \cdot (A + D) = A + B \cdot C + A \cdot B + B \cdot D$$
2. **吸收冗余项**：由于只要 $A$ 发生顶事件就必然发生，$A \cdot B$ 被 $A$ 吸收（$A + A \cdot B = A$）：
   $$Top = A + B \cdot C + B \cdot D$$
3. **提取全部最小割集（MCS）**：
   - 1 阶最小割集（SPF）：`{A}` —— **单点隐患！**
   - 2 阶最小割集（DPF）：`{B, C}`、`{B, D}` —— 均需两故障凑齐，注意基本事件 $B$ 同时出现在两个 2 阶割集中（属于关键共模节点）。

> [!TIP]
> **5 秒抓故障树重点的工程直觉**：优先扫 **1 阶最小割集**，它往往直接主导整棵树的 PMHF 数量级；对 **2 阶最小割集**，重点盯防同时跨多个割集出现的高频节点（如上例的 $B$）以及各支路之间是否隐含共用电源、时钟或软件区。

---

### 3. 定量概率与 PMHF 计算（FIT 与全寿命 $T_{\text{life}}$）

在汽车硬件定量分析中，失效率单位为 **FIT**（Failures In Time，$1\text{ FIT} = 10^{-9}\text{ /h}$），整车寿命 $T_{\text{life}}$ 典型取 **8000 h**（约 15 年 × 533 h/年；部分商用车或高耐久项目取 5000 h ～ 15000 h）。

当 $\lambda \cdot T \ll 1$ 时，基本事件在寿命内的失效概率 $Q(T) = 1 - e^{-\lambda T} \approx \lambda \cdot T$：

| 逻辑门 | 精确概率公式 | 稀有事件近似（$\lambda T \ll 1$） | 折算平均每小时失效率（PMHF 贡献） |
|---|---|---|---|
| **或门（OR）** | $Q_{\text{OR}} = 1 - \prod (1 - Q_i)$ | $Q_{\text{OR}} \approx \sum Q_i = (\sum \lambda_i) \cdot T_{\text{life}}$ | $\text{PMHF}_{\text{OR}} = \frac{Q_{\text{OR}}}{T_{\text{life}}} \approx \sum \lambda_i$ |
| **与门（AND，双非修复潜伏）** | $Q_{\text{AND}} = Q_1 \cdot Q_2$ | $Q_{\text{AND}} \approx \lambda_1 \lambda_2 T_{\text{life}}^2$ | $\text{PMHF}_{\text{AND}} = \frac{Q_{\text{AND}}}{T_{\text{life}}} \approx \lambda_1 \cdot \lambda_2 \cdot T_{\text{life}}$ |
| **与门（ISO 26262-10 有序/暴露-潜伏模式）** | 见 ISO 26262-10:2018 Clause 8 Pattern 1/2/3 | 若潜伏故障在 $T_{\text{MPFDI}}$ 内周期自检清零，则暴露时长从 $T_{\text{life}}$ 缩至 $T_{\text{MPFDI}}$ | $\text{PMHF}_{\text{DPF}} \approx \lambda_1 \cdot \lambda_{2,\text{lat}} \cdot T_{\text{life}}$（若次序严格约束可带 $0.5$ 系数，保守设计按全乘积取上界） |

#### 算账实例：对比优化前后的 PMHF（目标 ASIL D `< 10 FIT`）

沿用上面的最小割集 $Top = A + B \cdot C + B \cdot D$，设 $T_{\text{life}} = 8000\text{ h}$，各基本事件失效率：
- $\lambda_A = 50\text{ FIT}$，$\lambda_B = 40\text{ FIT}$，$\lambda_C = 30\text{ FIT}$，$\lambda_D = 20\text{ FIT}$。

| 割集 | 类型 | 优化前 PMHF 贡献 | 为 A 增加 DC=99% 安全机制后 | 工程结论 |
|---|---|---|---|---|
| `{A}` | 1 阶（SPF/RF） | $50.00000\text{ FIT}$ | $\lambda_{\text{RF},A} = 50 \times (1 - 0.99) = 0.50000\text{ FIT}$ | **单点割集决定数量级！** |
| `{B, C}` | 2 阶（DPF） | $40 \times 30 \times 10^{-9} \times 8000 = 0.00960\text{ FIT}$ | $0.00960\text{ FIT}$ | 独立冗余把双点风险压低 3 个数量级 |
| `{B, D}` | 2 阶（DPF） | $40 \times 20 \times 10^{-9} \times 8000 = 0.00640\text{ FIT}$ | $0.00640\text{ FIT}$ | 同上（前提：B 与 C/D 无共因失效） |
| **合计 PMHF** | — | **`50.01600 FIT`（超 10 FIT，FAIL！）** | **`0.51600 FIT`（< 10 FIT，PASS！）** | **消除 1 阶割集收益远大于优化 2 阶割集** |

> [!CAUTION]
> **共因失效 $\beta$ 因子陷阱**：若上例中 $B$ 和 $C$ 共用同一个电源芯片（假设共因比例 $\beta = 5\%$），那么原本仅 0.0096 FIT 的与门立刻多出一条 1 阶共因支路 $\lambda_{\text{CCF}} = \beta \cdot \min(\lambda_B, \lambda_C) = 0.05 \times 30 = 1.5\text{ FIT}$，瞬间暴涨 **156 倍**！这就是为什么定量 FTA 必须配对做 **DFA（相关失效分析）**。

---

### 4. FTA 与 FMEDA、Part 6 软件安全分析的联动关系

| 联动对象 | 互补分工 | 工程交汇点 |
|---|---|---|
| **FTA ↔ FMEDA（Part 5）** | FMEDA 自底向上逐元件算 $\lambda_{\text{SPF}} / \lambda_{\text{RF}} / \lambda_{\text{MPF,L}}$ 得 SPFM/LFM；FTA 自顶向下按架构逻辑组合算整机 **PMHF** | FTA 底部基本事件的失效率 $\lambda$ 与诊断覆盖率 DC 直接取自 FMEDA 表格，确保两份报告口径一致 |
| **FTA ↔ 软件安全分析（Part 6）** | 软件无随机失效率（不填 FIT），因此做**定性软件 FTA（Qualitative SW-FTA）** | 从"安全关键输出错误"倒推到软件分区、共享内存、中断抢占、IPC 通信，直接找出破坏 **FFI（免于干扰）** 的单点软件路径 |

> [!WARNING]
> **禁止给软件缺陷硬凑 FIT 失效率**：ISO 26262 认定软件失效属于**系统性失效（Systematic Failure）**而非随机硬件失效，因此不允许在硬件定量 FTA 中给软件模块填 FIT 并宣称“达标”。软件层做 FTA 的核心价值是定性穷举 FFI 干扰路径与时序竞争点，并用 Part 6 流程和 MPU/WdgM/E2E 加固。

---

## 实操：C11 代码骨架（FTA 最小割集 PMHF 量化与精确并集校验）

以下自包含 C11 函数对 `Top = A + B·C + B·D` 计算稀有事件上界与精确容斥并集概率，并自动判定是否满足 ASIL D（`< 10 FIT`）：

```c
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FIT_TO_PER_HOUR   (1.0e-9)
#define ASIL_D_PMHF_LIMIT (10.0) /* FIT */

typedef struct {
    double lam_a_fit;    /* 1 阶割集 {A} 残余失效率 (FIT) */
    double lam_b_fit;    /* 基本事件 B (FIT) */
    double lam_c_fit;    /* 基本事件 C (FIT) */
    double lam_d_fit;    /* 基本事件 D (FIT) */
    double t_life_hours; /* 整车任务寿命 (h)，典型 8000 h */
} FtaInput_t;

typedef struct {
    double pmhf_rare_event_fit; /* 稀有事件近似上界 (FIT) */
    double pmhf_exact_union_fit;/* 精确概率折算 PMHF (FIT) */
    bool   asil_d_pass;
} FtaResult_t;

FtaResult_t Fta_EvaluateExampleTree(const FtaInput_t *in)
{
    FtaResult_t res = { 0.0, 0.0, false };
    if ((in == NULL) || (in->t_life_hours <= 0.0)) {
        return res;
    }

    double t = in->t_life_hours;
    /* 1. 稀有事件近似：PMHF ≈ λ_A + λ_B*λ_C*T + λ_B*λ_D*T */
    double pmhf_bc = in->lam_b_fit * in->lam_c_fit * FIT_TO_PER_HOUR * t;
    double pmhf_bd = in->lam_b_fit * in->lam_d_fit * FIT_TO_PER_HOUR * t;
    res.pmhf_rare_event_fit = in->lam_a_fit + pmhf_bc + pmhf_bd;

    /* 2. 精确独立基本事件不可用度 Q_i = 1 - exp(-λ_i * T) */
    double qa = 1.0 - exp(-in->lam_a_fit * FIT_TO_PER_HOUR * t);
    double qb = 1.0 - exp(-in->lam_b_fit * FIT_TO_PER_HOUR * t);
    double qc = 1.0 - exp(-in->lam_c_fit * FIT_TO_PER_HOUR * t);
    double qd = 1.0 - exp(-in->lam_d_fit * FIT_TO_PER_HOUR * t);

    /* Top = A + B*(C + D)，因 A 与 B*(C+D) 相互独立，先算 Q(C+D) 再精确求并 */
    double q_cd  = qc + qd - (qc * qd);
    double q_bcd = qb * q_cd;
    double q_top = qa + q_bcd - (qa * q_bcd);

    res.pmhf_exact_union_fit = (q_top / t) / FIT_TO_PER_HOUR;
    res.asil_d_pass = (res.pmhf_rare_event_fit < ASIL_D_PMHF_LIMIT);
    return res;
}
```

---

## 易错点与陷阱

| # | 现象 | 根因 | 工程对策 |
|---|---|---|---|
| 1 | **或门下挂一堆"软件 bug"并强行编 FIT 数字** | 混淆随机硬件失效与系统性软件缺陷（ISO 26262 禁止给软件 bug 赋随机失效率） | 硬件 FTA 只放随机硬件失效；软件用**定性 SW-FTA** 找结构隔离漏洞，靠 Part 6 流程消除 bug |
| 2 | **与门两边共用同一个电源轨/晶振却不建模** | 忽略共因失效（CCF），把伪冗余当真独立，算出的 PMHF 虚低百倍 | 必须单独挂共因子树或叠加 β 因子，并通过 DFA 验证物理隔离 |
| 3 | **算完最小割集却不按阶数排优先级** | 团队花精力把 2 阶割集从 0.01 FIT 降到 0.005 FIT，却放着 20 FIT 的 1 阶割集不管 | 永远优先消灭 1 阶割集（SPF）与高残余 RF，再收敛 2 阶割集潜伏时长 |
| 4 | **探测措施只写空话"软件校验保证"** | 审核无法追溯到具体模块、配置参数和覆盖率依据 | 措施栏必须写实：如"E2E Profile 05 + MaxDeltaCounter=2 + 周期 10 ms，DC=99%" |
| 5 | **顶事件写成技术故障而非安全目标违背** | 如把顶事件写成"CAN 通信中断"，脱离了整车危害上下文 | 顶事件必须直接映射 HARA 产出的具体安全目标违背（如"违背 SG-01：非预期加速"） |
| 6 | **FTA 与 FMEDA 两张皮、数字打架** | 系统组画 FTA、硬件组填 FMEDA，基本事件 $\lambda$ 和 DC 各自拍脑袋 | 强制共用同一套元器件失效率基线（如 SN 29500 / IEC TR 62380）与安全机制清单 |

---

## 面试高频题

**Q1：FTA 和 FMEA/FMEDA 的核心区别是什么？为什么项目里两个都要做？**

<details>
<summary>点击展开参考答案与解析</summary>

FTA 是自顶向下（演绎法），从安全目标违背出发用与/或门找故障组合，擅长分析多重故障、冗余架构与系统级 PMHF；FMEA/FMEDA 是自底向上（归纳法），从每个元件失效模式出发查影响与诊断覆盖率，擅长全面排查单点故障并计算 SPFM/LFM。两者一顶一底，互为校验。

</details>

**Q2：什么是最小割集（MCS）？1 阶割集和 2 阶割集在工程上分别意味着什么？**

<details>
<summary>点击展开参考答案与解析</summary>

最小割集是能引起顶事件发生的最小基本事件组合。1 阶割集只有一个基本事件，直接对应**单点故障（SPF）或残余故障（RF）**，对 PMHF 贡献最大，是首要整改对象；2 阶割集对应**双点故障（DPF）**，需要通过 MPFDI 自检压低潜伏时间，并通过 DFA 排除共因失效。

</details>

**Q3：为什么一个 2 阶与门在定量计算时，PMHF 近似公式是 $\lambda_1 \lambda_2 T_{\text{life}}$？**

<details>
<summary>点击展开参考答案与解析</summary>

每个独立基本事件在整车寿命 $T_{\text{life}}$ 内的累积失效概率 $Q_i \approx \lambda_i T_{\text{life}}$；与门要求两者在寿命内同时处于失效态，联合概率 $Q_{\text{AND}} = Q_1 Q_2 \approx \lambda_1 \lambda_2 T_{\text{life}}^2$；将其平摊到每小时即得平均每小时失效率 $\text{PMHF}_{\text{AND}} = Q_{\text{AND}} / T_{\text{life}} = \lambda_1 \lambda_2 T_{\text{life}}$（若存在周期自检且检出修复，则暴露时间可用 $T_{\text{MPFDI}}$ 替代）。

</details>

**Q4：嵌入式软件工程师不画整车硬件故障树，那在项目里什么时候会接触 FTA？**

<details>
<summary>点击展开参考答案与解析</summary>

两个高频场景：① 在**硬件/系统 FTA 评审**中认领挂在自己模块上的安全机制节点（例如 E2E 漏检、WdgM 未触发），核对检测时间是否小于 FTTI、DC 声明是否有配置和代码支撑；② 参与 **Part 6 定性软件 FTA**，排查共享 RAM、共用 ISR、DMA 通道等可能导致 QM 干扰 ASIL 的级联失效路径。

</details>

---

## 延伸

- [02-FMEA与FMEDA量化度量](02-FMEA与FMEDA量化度量.md)：紧接本篇，看自底向上的 FMEDA 如何逐块算清 SPFM / LFM / PMHF 与 DFA 检查清单；
- [02-安全状态与故障-术语四件套](../ISO-26262基础/02-安全状态与故障-术语四件套.md)：割集与单点/残余/潜伏/多点故障及 MPFDI 术语对照；
- [03-开发流程V模型](../ISO-26262基础/03-开发流程V模型.md)：FTA 在 TSC 阶段与软件架构阶段的产物位置；
- [01-ASIL分解与FFI免于干扰](../../2-L2进阶/功能安全软件工程/01-ASIL分解与FFI免于干扰.md)：如何用软件隔离消除定性 SW-FTA 暴露的级联与共因路径。
