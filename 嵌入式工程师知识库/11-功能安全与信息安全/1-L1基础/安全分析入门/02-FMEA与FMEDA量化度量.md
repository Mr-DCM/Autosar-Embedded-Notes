# 02-FMEA与FMEDA量化度量

> 等级：L1→L2 ｜ 前置：[01-ASIL与安全机制](../ISO-26262基础/01-ASIL与安全机制.md)、[01-FTA-故障树入门](01-FTA-故障树入门.md)
> 一句话定位：从 AIAG-VDA 2019 DFMEA/SFMEA（AP 优先级）一路打通到 **ISO 26262-5 定量 FMEDA**——亲手算完一台 5 模块 ASIL D ECU 的 **SPFM / LFM / PMHF**，再配齐 **诊断覆盖率 DC 速查表** 与 **DFA（CCF/CF）独立性检查清单**。

## 核心概念

### 1. DFMEA vs SFMEA vs PFMEA vs FMEDA：四张表各干什么

工程里动辄听人说"做个 FMEA"，其实它们面向的层级、输入和输出完全不同：

| 分析方法 | 英文全称 | 分析对象与层级 | 定性 / 定量 | 核心评价指标 | 主要责任人 |
|---|---|---|---|---|---|
| **DFMEA** | Design FMEA | 系统/硬件/结构设计缺陷（引脚短路、接插件脱落、热设计不足） | 定性为主 | **AP（Action Priority：H / M / L）**（AIAG-VDA 2019） | 系统 / 硬件 / 结构工程师 |
| **SFMEA** | Software FMEA | 软件架构与模块失效（变量溢出、状态机死锁、任务丢拍、队列满） | 定性 | AP + 对应安全机制（WdgM/E2E/MPU/防御性编程） | 嵌入式软件架构师 / BSW / 应用工程师 |
| **PFMEA** | Process FMEA | 制造、贴片、下线烧录、装配工艺缺陷（虚焊、错料、刷错版本） | 定性 | AP + 产线防呆/EOL 检测工位 | 工艺 / 制造质量工程师 |
| **FMEDA** | Failure Modes, Effects, and Diagnostic Analysis | **硬件随机失效率（FIT）**、安全机制**诊断覆盖率（DC）**与硬件架构度量 | **严格定量** | **SPFM（%）/ LFM（%）/ PMHF（FIT）**（ISO 26262-5） | 硬件安全工程师 / 功能安全工程师 |

#### AIAG-VDA 2019 重大变革：为什么用 AP（行动优先级）淘汰老版 RPN？

老版 FMEA 用 **RPN = S × O × D**（严重度 × 发生度 × 探测度，满分 1000）并拍一个阈值（如 RPN > 100 才整改），存在致命盲区：
- **盲区案例**：故障 A 为 `S=9, O=2, D=2`（致命伤害，但偶尔发生且容易测出），`RPN = 36`；故障 B 为 `S=3, O=3, D=4`（轻微异响），`RPN = 36`。按旧 RPN 两者同级甚至都低于 100 被放行，导致**高严重度风险被低分掩盖**！
- **AIAG-VDA 2019 7 步法**：规划准备 → 结构分析 → 功能分析 → 失效分析 → 风险分析 → 优化 → 结果文件化。改用 **AP（High / Medium / Low）查表逻辑**：**优先看 S，其次看 O，最后看 D**——只要 S 极高（9～10）且 O 不极低，即使 D 很低也可能直接标为 **AP = H（高优先级，必须采取措施或书面论证）**。

---

### 2. ISO 26262-5 硬件故障分类与三大度量公式

FMEDA 的核心工作，是把 ECU 中每个电子元件（MCU、内存、电源 SBC、收发器、功率管、阻容）的硬件随机失效率 $\lambda$（单位 FIT，$1\text{ FIT} = 10^{-9}\text{ /h}$，来源如 IEC TR 62380 / SN 29500 / 芯片 Safety Manual），按故障是否违背安全目标以及安全机制的诊断覆盖率（DC）拆解为五桶：

![FMEDA 故障分类与量化度量链路](../../_assets/svg/安全分析入门-02-FMEDA与DFA度量-01.svg)

1. **安全故障 $\lambda_{\text{S}}$（Safe Fault）**：既不单独也不组合违背安全目标（如非安全指示灯开路）。不计入安全相关分母。
2. **安全相关失效率 $\lambda_{\text{SR}} = \lambda_{\text{total}} - \lambda_{\text{S}}$**：SPFM 的分母。
3. **单点故障 $\lambda_{\text{SPF}}$ & 残余故障 $\lambda_{\text{RF}}$**：
   - 无安全机制覆盖的单点失效模式 → 全额计入 $\lambda_{\text{SPF}}$；
   - 有安全机制覆盖（覆盖率 $\text{DC}_{\text{SPF}}$）的单点失效模式 → 漏网部分计入 $\lambda_{\text{RF}} = \lambda \cdot (1 - \text{DC}_{\text{SPF}})$，被拦截部分 $\lambda \cdot \text{DC}_{\text{SPF}}$ 转化为**双点故障（DPF）**（仅当安全机制也同时坏了才会违背 SG）。
4. **可探测/可感知双点故障 $\lambda_{\text{MPF,DP}}$ & 潜伏双点故障 $\lambda_{\text{MPF,L}}$**：
   - 双点故障中，被第二检测机制（开机 BIST / 周期巡检，覆盖率 $\text{DC}_{\text{MPF}}$）暴露或被驾驶员感知的部分 → $\lambda_{\text{MPF,DP}}$；
   - 未被检出而静默潜伏等待第二故障的部分 → $\lambda_{\text{MPF,L}} = \lambda_{\text{DPF}} \cdot (1 - \text{DC}_{\text{MPF}})$。

> [!NOTE]
> **ISO 26262-5:2018 Annex C & Part 10 Clause 8 严谨口径说明**：在标准严格推导中，PMHF 双点项里的潜伏失效率 $\lambda_{\text{SM,lat}}$ **严格来自安全机制（Safety Mechanism）自身的潜伏失效率**（与被保护功能单元 $\lambda_{\text{IF}}$ 构成独立失效对，按 Part 10 Clause 8 Pattern 1～4 展开），而不是“功能单元失效率 × 自身 $\lambda_{\text{MPF,L}}$”。下文 5 模块单行教学表及 C11 核算骨架为便于快速手算，将每个模块所配套安全机制的潜伏失效率折叠计入该行的 $\lambda_{\text{MPF,L}}$ 作为简化工程近似；实际在 Medini/APIS/Isograph 做正式量产 FMEDA 时，须将功能单元（IF）与安全机制（SM）拆行独立建模并按 Pattern 1～4 配对计算。

#### 三大核心公式与 ISO 26262-5:2018 ASIL B / C / D 目标值

$$\text{SPFM} = 1 - \frac{\sum \lambda_{\text{SPF}} + \sum \lambda_{\text{RF}}}{\sum \lambda_{\text{SR}}}$$

$$\text{LFM} = 1 - \frac{\sum \lambda_{\text{MPF,L}}}{\sum \lambda_{\text{SR}} - \sum \lambda_{\text{SPF}} - \sum \lambda_{\text{RF}}}$$

$$\text{PMHF} \approx \sum \lambda_{\text{SPF}} + \sum \lambda_{\text{RF}} + \sum \left(\lambda_{\text{elem}} \cdot \lambda_{\text{SM,lat}} \cdot T_{\text{life}}\right)$$

| 硬件架构度量指标（ISO 26262-5 Clause 8 & 9） | **ASIL B** | **ASIL C** | **ASIL D** | 工程一句话直觉 |
|---|---|---|---|---|
| **SPFM**（单点故障度量） | **≥ 90%** | **≥ 97%** | **≥ 99%** | 至少 99% 的安全相关单点故障必须被安全机制拦住 |
| **LFM**（潜伏故障度量） | **≥ 60%** | **≥ 80%** | **≥ 90%** | 至少 90% 的双点潜伏故障必须在 MPFDI 内通过自检暴露 |
| **PMHF**（每小时随机硬件失效概率） | **< 100 FIT**（$10^{-7}\text{ /h}$） | **< 100 FIT**（$10^{-7}\text{ /h}$） | **< 10 FIT**（$10^{-8}\text{ /h}$） | 整机随机硬件违背 SG 的失效率红线（ASIL A 无强制定量目标） |

---

## 详解

### 1. 完整算账实战：一台 5 模块 ASIL D 电机控制 ECU 的 FMEDA

下面以一台典型的 **AURIX TC377 + TLF35584** 电机控制 ECU（任务寿命 $T_{\text{life}} = 8000\text{ h}$）为例，完整算一遍**初版暴露问题 → 针对性优化达标**的真实过程！

#### ① 初版计算表（注意门极驱动里藏着 `0.40 FIT` 未保护单点引脚！）

| ECU 硬件模块 | $\lambda_{\text{total}}$ (FIT) | $\lambda_{\text{S}}$ | $\lambda_{\text{SR}}$ | 未保护 $\lambda_{\text{SPF}}$ | 受保护安全相关 $\lambda_{\text{prot}}$ | 单点机制 & $\text{DC}_{\text{SPF}}$ | 残余 $\lambda_{\text{RF}}$ | 潜伏检测 & $\text{DC}_{\text{MPF}}$ | $\lambda_{\text{MPF,DP}}$ | 潜伏 $\lambda_{\text{MPF,L}}$ |
|---|---|---|---|---|---|---|---|---|---|---|
| **1. MCU Core**（TC377 CPU0/1） | 45.0 | 5.0 | 40.0 | 0.00 | 40.0 | Lockstep（99%） | 0.400 | 上下电 LBIST（90%） | 35.640 | 3.960 |
| **2. Flash / RAM** | 30.0 | 6.0 | 24.0 | 0.00 | 24.0 | ECC SECDED（99%） | 0.240 | 上下电 MBIST（95%） | 22.572 | 1.188 |
| **3. Power SBC**（TLF35584） | 25.0 | 5.0 | 20.0 | 0.00 | 20.0 | OV/UV + Wdg（99%） | 0.200 | 启动 BIST（90%） | 17.820 | 1.980 |
| **4. CAN Transceiver** | 18.0 | 8.0 | 10.0 | 0.00 | 10.0 | E2E P05 + 超时（99%） | 0.100 | 回环/状态巡检（90%） | 8.910 | 0.990 |
| **5. Gate Driver & MOSFET** | 32.0 | 6.0 | 26.0 | **0.40** | 25.6 | Desat + SS1（99%） | 0.256 | 上电关断测试（90%） | 22.810 | 2.534 |
| **初版合计** | **150.0** | **30.0** | **120.0** | **0.40** | **119.6** | — | **1.196** | — | **107.752** | **10.652** |

代入公式核算初版指标：
- $\text{SPFM} = 1 - \dfrac{0.40 + 1.196}{120.0} = 1 - \dfrac{1.596}{120.0} =$ **`98.67%`** → **FAIL ASIL D（< 99.0%）！**
- $\text{LFM} = 1 - \dfrac{10.652}{120.0 - 0.40 - 1.196} = 1 - \dfrac{10.652}{118.404} =$ **`91.00%`** → PASS（≥ 90.0%）
- $\text{PMHF} = 0.400 + 1.196 + \underbrace{0.00241}_{\sum \lambda_{\text{prot}}\lambda_{\text{MPF,L}}\cdot 10^{-9}\cdot 8000\text{（单行折叠近似）}} =$ **`1.598 FIT`** → PASS（< 10 FIT）

> [!CAUTION]
> **三项指标一票否决教训**：初版 PMHF 只有 1.60 FIT（远优于 10 FIT 红线），但仅仅因为 Gate Driver 漏掉了一颗 `0.40 FIT` 的无覆盖使能电阻，就把整板 SPFM 拖到 `98.67%` 导致 ASIL D 审核不通过！**SPFM、LFM、PMHF 必须同时达标**，任何一项不达标都要打回重改。

#### ② 整改优化后复算

两项低成本硬/软件协同整改：① 用 TLF35584 独立第二关断路径 `SS2` + 相电流回读覆盖 Gate Driver 那 `0.40 FIT`（$\text{DC}_{\text{SPF}} = 99\%$，消灭全部未保护 SPF）；② 对 Flash/RAM 开启 ECC SECDED + 周期 SRAM Scrubbing（将 $\text{DC}_{\text{SPF}}$ 提升至 `99.5%`，$\lambda_{\text{RF}}$ 从 0.240 降至 0.120 FIT）：

- 新合计：$\sum \lambda_{\text{SPF}} = 0.00$，$\sum \lambda_{\text{RF}} = 0.400 + 0.120 + 0.200 + 0.100 + 0.260 = 1.080\text{ FIT}$，$\sum \lambda_{\text{MPF,L}} = 10.698\text{ FIT}$。
- **新 $\text{SPFM} = 1 - \dfrac{1.080}{120.0} = 99.10\%$（PASS ≥ 99%！）**
- **新 $\text{LFM} = 1 - \dfrac{10.698}{120.0 - 1.080} = 91.00\%$（PASS ≥ 90%！）**
- **新 $\text{PMHF} = 1.080 + 0.00243 = 1.082\text{ FIT}$（PASS < 10 FIT！）**

---

### 2. 典型安全机制诊断覆盖率（DC）参考表（ISO 26262-5 Annex D）

ISO 26262-5 附录 D 将诊断覆盖率分为 **Low（60%）/ Medium（90%）/ High（99%）** 三档。写 FMEDA 或评审芯片安全手册时，必须核对所选机制能否撑起宣称的 DC：

| 硬件子模块 | Low（～60%） | Medium（～90%） | High（～99%） |
|---|---|---|---|
| **CPU 核心运算** | 软件指令自检（简版） | 外部问答式看门狗 + 软件多样化计算 | **硬件双核锁步（Lockstep）+ 上下电 LBIST** |
| **易失性内存（SRAM）** | 奇偶校验（Parity） | March 算法开机自检 / 软校验 | **硬件 ECC（SECDED）+ MBIST + 地址奇偶校验** |
| **非易失性内存（Flash）** | 简易求和校验（Checksum） | 单字 CRC-16 周期校验 | **硬件 ECC + 全段 CRC-32/双区冗余 + 地址校验** |
| **时钟系统（Clock）** | 无独立监控 | 内部看门狗粗略对比 | **独立时钟监控单元（如 TC377 CCU 监控 / 外部独立晶振 SBC 窗口看门狗）** |
| **供电电源（Power）** | 简易欠压复位（POR） | 内部带隙电压监测 | **外部独立监控 SBC（如 TLF35584 独立参考源 OV/UV 窗口监控 + FSP/SS1/SS2）** |
| **ADC 模拟采集** | 量程上下限检查 | 内部参考电压点周期采样验证 | **双独立 ADC 通道交叉比对 + 多路复用器参考点自检** |
| **通信总线（CAN/Eth）** | 硬件 CAN CRC-15（仅防物理层误码） | 超时监控 + 帧计数 | **端到端保护 AUTOSAR E2E（CRC + Counter + DataID + 超时状态机）** |

> [!WARNING]
> **DC = 99% 不是白拿的免费午餐**：芯片 Safety Manual 中给出的 High（99%）诊断覆盖率，全部绑定了严格的使用假设（AoU）——例如开启硬件 Lockstep/ECC、配置 SMU 告警通道并联动外部 SBC 关断、按规定周期运行 LBIST/MBIST。如果软件为了省资源或抢启动时间关掉其中任一环节，FMEDA 中对应机制的 DC 必须降档重算。

---

### 3. 相关失效分析 DFA（ISO 26262-9 Clause 7）检查清单

只要架构里用了**冗余（如双传感器、主备核）**、**ASIL 分解（如 D → B(D)+B(D)）** 或 **混合 ASIL 共核（QM 与 ASIL D 共存）**，就必须做 **DFA（Dependent Failure Analysis）**，排查两类破坏独立性的杀手：

- **共因失效（CCF，Common-Cause Failure）**：**同一个根本原因**同时击穿两个本应独立的通道（例如共电源拉低、共晶振停振、共芯片过热）。
- **级联失效（CF，Cascading Failure）**：**元素 A 失效后向下传导**引发元素 B 失效（例如 QM 任务野指针踩坏 ASIL D 栈空间、高优先级死循环饿死 WdgM）。

#### 工程级 DFA 必查 7 维度清单

| # | 耦合维度 | 类型 | 典型踩坑场景 | 架构与软硬件防护对策 |
|---|---|---|---|---|
| 1 | **供电电源（Power）** | CCF | 主核 MCU 与外部监控看门狗共用同一颗 LDO，过压一锅端 | 独立供电轨 + TLF35584 独立带隙基准监控 + 过压钳位与独立关断引脚 |
| 2 | **时钟源（Clock）** | CCF | MCU 主时钟与监控定时器共用同一晶振，晶振漂移 50% 双方同步变慢 | 监控侧采用独立 RC 振荡器 / 外部 SBC 独立时钟（异构时钟源交叉校验） |
| 3 | **共地与热/机械（GND/Thermal）** | CCF | 双通道扭矩传感器的 PCB 走线紧贴并共一个接地点，断地双路同飘 | PCB 物理分离布线、独立滤波地与接插件防单点短接（Pin-to-Pin FMEA） |
| 4 | **电磁干扰（EMI/ESD）** | CCF | 强干扰同时翻转双路模拟信号且滤波参数完全相同 | 硬件差分布线 + 双路反相编码（如 SENT/SPC 互补斜率） |
| 5 | **共享工具链与算法（Compiler/SW）** | CCF | ASIL 分解的 `B(D)+B(D)` 两套代码用同一套算法、同一编译器同选项编译 | 监控通道采用**简化异构物理模型**（如扭矩-电流查表 vs 完整 FOC 算法），或独立编译配置 |
| 6 | **共享内存与外设（RAM/DMA/Flash）** | CF | QM 任务数组越界写穿 ASIL 变量；DMA 配置错写坏安全缓冲区 | 开启 **AUTOSAR OS SC3/SC4 + MPU 内存分区**、Linker 脚本硬隔离、安全写操作启用写保护（TC377 Safety Endinit） |
| 7 | **共享 CPU 与中断（OS/ISR）** | CF | QM 通信中断风暴占满 CPU，导致 5 ms 安全任务错过 FTTI 与 WdgM 喂狗 | 配置 OS **时间保护（Execution Time / Inter-Arrival Rate Protection）** + 中断优先级严格分层 + 独立核隔离 |

---

## 实操：C11 代码骨架（FMEDA SPFM / LFM / PMHF 自动核算器）

下面的自包含 C11 代码把上文 5 模块 ECU 的初版与优化后核算公式直接代码化，便于嵌入 CI/自动化校验工具验证硬件 FMEDA 表格：

```c
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    double lam_total_fit;  /* 模块总失效率 (FIT) */
    double lam_safe_fit;   /* 安全故障失效率 λ_S (FIT) */
    double lam_spf_fit;    /* 无覆盖单点故障 λ_SPF (FIT) */
    double dc_spf;         /* 单点安全机制诊断覆盖率 [0.0..1.0] */
    double dc_mpf;         /* 潜伏故障检测覆盖率 [0.0..1.0] */
} FmedaBlock_t;

typedef struct {
    double spfm_pct;       /* SPFM (%) */
    double lfm_pct;        /* LFM (%) */
    double pmhf_fit;       /* PMHF (FIT) */
    bool   pass_asil_d;    /* SPFM >= 99%, LFM >= 90%, PMHF < 10 FIT */
} FmedaSummary_t;

FmedaSummary_t Fmeda_ComputeMetrics(const FmedaBlock_t *blocks,
                                    uint32_t count,
                                    double t_life_hours)
{
    FmedaSummary_t out = { 0.0, 0.0, 0.0, false };
    if ((blocks == NULL) || (count == 0u) || (t_life_hours <= 0.0)) {
        return out;
    }

    double sum_sr      = 0.0;
    double sum_spf     = 0.0;
    double sum_rf      = 0.0;
    double sum_mpf_lat = 0.0;
    double sum_dpf_pmhf = 0.0;

    for (uint32_t i = 0u; i < count; i++) {
        /* 严格校验失效率非负且覆盖率位于 [0.0, 1.0]（同时拦截 NaN） */
        if ((!(blocks[i].lam_total_fit >= 0.0)) ||
            (!(blocks[i].lam_safe_fit  >= 0.0)) ||
            (!(blocks[i].lam_spf_fit   >= 0.0)) ||
            (!((blocks[i].dc_spf >= 0.0) && (blocks[i].dc_spf <= 1.0))) ||
            (!((blocks[i].dc_mpf >= 0.0) && (blocks[i].dc_mpf <= 1.0)))) {
            return out; /* 输入参数越界，直接返回未通过 */
        }

        double lam_sr = blocks[i].lam_total_fit - blocks[i].lam_safe_fit;
        if (lam_sr < blocks[i].lam_spf_fit) {
            return out; /* 输入数据非法，直接返回未通过 */
        }
        double lam_prot    = lam_sr - blocks[i].lam_spf_fit;
        double lam_rf      = lam_prot * (1.0 - blocks[i].dc_spf);
        double lam_dpf     = lam_prot * blocks[i].dc_spf;
        double lam_mpf_lat = lam_dpf  * (1.0 - blocks[i].dc_mpf);

        sum_sr       += lam_sr;
        sum_spf      += blocks[i].lam_spf_fit;
        sum_rf       += lam_rf;
        sum_mpf_lat  += lam_mpf_lat;
        /* 单行折叠简化近似：正式量产 FMEDA 须按 26262-5 Annex C / Part 10 Clause 8 拆行配对 λ_IF 与 λ_SM,lat */
        sum_dpf_pmhf += lam_prot * lam_mpf_lat * 1.0e-9 * t_life_hours;
    }

    if (sum_sr <= 0.0) {
        return out;
    }

    double denom_lfm = sum_sr - sum_spf - sum_rf;
    out.spfm_pct = (1.0 - ((sum_spf + sum_rf) / sum_sr)) * 100.0;
    out.lfm_pct  = (denom_lfm > 0.0) ? ((1.0 - (sum_mpf_lat / denom_lfm)) * 100.0) : 0.0;
    out.pmhf_fit = sum_spf + sum_rf + sum_dpf_pmhf;

    out.pass_asil_d = (out.spfm_pct >= 99.0) &&
                      (out.lfm_pct  >= 90.0) &&
                      (out.pmhf_fit <  10.0);
    return out;
}
```

---

## 易错点与陷阱

| # | 现象 | 根因 | 工程对策 |
|---|---|---|---|
| 1 | **把安全故障 $\lambda_{\text{S}}$ 混进 SPFM 分母灌水** | 分母变大导致 SPFM 虚假偏高，违反 ISO 26262-5 公式定义 | 分母严格使用安全相关失效率 $\sum \lambda_{\text{SR}} = \sum (\lambda_{\text{total}} - \lambda_{\text{S}})$ |
| 2 | **照抄芯片安全手册 DC=99%，却没实现手册里的 AoU** | 芯片商给出 DC=99% 的前提（Assumption of Use）包含软件定期自检、开启 SMU Alarm 响应、外接 SBC | 逐条检查并签收 TC377/S32K3 Safety Manual 的全部 AoU，未实现的机制 DC 必须打折或归零 |
| 3 | **只盯 PMHF < 10 FIT，忽略 SPFM / LFM 未达标** | 选了低 FIT 器件让 PMHF 很容易过关，但漏保护了某个单点引脚导致 SPFM < 99% | 记住三项指标是"与"关系：ASIL D 须同时满足 SPFM ≥ 99%、LFM ≥ 90%、PMHF < 10 FIT |
| 4 | **FMEDA 宣称开机 LBIST 带来 DC_MPF=90%，但软件开机跳过了自检** | 硬件组写 FMEDA、软件组为了省启动时间关掉了 LBIST/MBIST | 硬件 FMEDA 表格中的每一条软件依赖机制，必须同步生成 SSR 下发给 BSW/CDD 团队 |
| 5 | **仍沿用旧版 RPN 阈值做 DFMEA 放行决策** | 导致高严重度（S=9/10）但低频次风险被低 RPN 淹没 | 切换至 AIAG-VDA 2019 **AP（H/M/L）** 评估矩阵，所有 `AP=H` 强制闭环 |
| 6 | **只做 FMEDA 不做 DFA，审核卡在 ASIL 分解/共核论证** | FMEDA 默认各元器件失效相互独立，未考虑共电源/共时钟/共 RAM 耦合 | 同步交付 DFA 报告（覆盖上述 7 大维度），对无法完全隔离的耦合量化引入 β 因子 |

---

## 面试高频题

**Q1：请背出 ISO 26262-5 中 ASIL B / C / D 对 SPFM、LFM、PMHF 的目标值，并解释三者含义。**

<details>
<summary>点击展开参考答案与解析</summary>

ASIL B：`SPFM ≥ 90%`、`LFM ≥ 60%`、`PMHF < 100 FIT`；ASIL C：`SPFM ≥ 97%`、`LFM ≥ 80%`、`PMHF < 100 FIT`；ASIL D：`SPFM ≥ 99%`、`LFM ≥ 90%`、`PMHF < 10 FIT`（$1\text{ FIT} = 10^{-9}\text{ /h}$）。SPFM 衡量抵御单点与残余故障的能力，LFM 衡量通过自检暴露双点潜伏故障的能力，PMHF 是整机随机硬件失效导致违背安全目标的平均每小时概率。

</details>

**Q2：为什么一台 ECU 可能 PMHF 只有 2 FIT（远小于 10 FIT），但 ASIL D 还是过不了？**

<details>
<summary>点击展开参考答案与解析</summary>

因为 ISO 26262-5 要求 **PMHF、SPFM、LFM 三项同时达标**。如果 ECU 总安全相关失效率本身较低（如 120 FIT），即便存在 1.5 FIT 的未保护单点/残余故障，PMHF 仍只有 ～1.5 FIT（远小于 10 FIT），但 SPFM = `1 - 1.5/120 = 98.75% < 99%`，单点故障度量不达标一样无法通过 ASIL D。

</details>

**Q3：AIAG-VDA 2019 版 FMEA 为什么要取消 RPN 改用 AP？**

<details>
<summary>点击展开参考答案与解析</summary>

因为旧版 `RPN = S × O × D` 把三个维度线性相乘，会导致高严重度（如 S=9、致命）乘以低 O/D 后得分低于"低严重度高频次"故障，造成严重安全隐患被忽略；新版 AP（H/M/L）按 `S > O > D` 的分层优先级查表，强制优先处理高严重度风险。

</details>

**Q4：DFA 里共因失效（CCF）和级联失效（CF）有什么区别？嵌入式软件怎么防 CF？**

<details>
<summary>点击展开参考答案与解析</summary>

CCF 是"一因多果"——同一个外部或内部根因（如电源芯片过压、晶振停振）同时击穿两个本应独立的冗余通道；CF 是"多米诺骨牌"——A 模块失效后通过共享资源传导导致 B 模块失效（如 QM 任务写穿 ASIL 内存、高负载饿死看门狗）。嵌入式软件防 CF 的核心三板斧是：**MPU 内存隔离（防空间干扰）+ OS 时间保护/优先级隔离（防时间干扰）+ E2E 校验（防通信干扰）**。

</details>

---

## 延伸

- [01-FTA-故障树入门](01-FTA-故障树入门.md)：自顶向下最小割集与 PMHF 推导，与本篇 FMEDA 互为闭环；
- [01-ASIL与安全机制](../ISO-26262基础/01-ASIL与安全机制.md)：FMEDA 所针对的 ASIL 等级来源与概念链；
- [01-ASIL分解与FFI免于干扰](../../2-L2进阶/功能安全软件工程/01-ASIL分解与FFI免于干扰.md)：DFA 中的级联失效（CF）如何在 AUTOSAR OS + MPU 中落地根治；
- [01-TC377-SMU与芯片级安全闭环](../../2-L2进阶/MCU芯片安全机制/01-TC377-SMU与芯片级安全闭环.md)：FMEDA 表里 TC377 Lockstep / LBIST / MBIST / ECC / TLF35584 各项 99% DC 机制的硬件实现与 AoU 落地。
