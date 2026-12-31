# 01-无感磁链观测器与PLL角度跟踪

> 一句话定位：拆解如何用自适应截止频率 LPF 磁链观测器绕开纯积分直流漂移死穴，并结合动态电感/相移同步补偿、环形缓冲测速与前馈一阶 PLL 实现全速域高精度无感角度跟踪。
> 等级：L2 ｜ 前置：[03-无FPU定点数学IQMath与坐标变换](../../1-L1基础/电机物理与基础/03-无FPU定点数学IQMath与坐标变换.md)、[01-SVPWM原理与双边移相单电阻重构](../SVPWM与单电阻采样/01-SVPWM原理与双边移相单电阻重构.md)

> [!TIP]
> **30 秒建立核心直觉**：
> 静止系下反电势对时间积分就是定子磁链，减去 $L_s i_{\alpha\beta}$ 就是转子永磁体磁链——用 `atan2` 一求夹角就是转子位置，听起来像物理课本一样完美。
> **现实中的两大拦路虎**：① 电流传感器哪怕只有几毫安零偏或电阻略微温漂，纯积分 $1/s$ 在几秒内就会积分饱和发散；② 单步相邻采样点求角度差分算出的是“锯齿台阶速度”，直接丢进速度环会让电机剧烈抖动。
> 解法是把纯积分换成**截止频率跟随电角速度自适应变化的 LPF**（兼顾去漂移和可控相移），再配 **16 点多步环形缓冲测速 + 带速度前馈的一阶 PLL**。

---

## 一、从纯积分发散到自适应 LPF 磁链观测器

在静止 $\alpha\text{-}\beta$ 坐标系中，PMSM 的定子磁链方程为：

$$\psi_{s,\alpha\beta} = \int (u_{\alpha\beta} - R_s i_{\alpha\beta})\,dt, \qquad \psi_{r,\alpha\beta} = \psi_{s,\alpha\beta} - L_s i_{\alpha\beta} = \psi_f \begin{bmatrix}\cos\theta_e \\ \sin\theta_e\end{bmatrix}$$

实际代码里，若直接累加 $\psi_s[k] = \psi_s[k-1] + (u - R_s i) T_s$，任何直流小偏移都会导致输出直线飘向无穷大。工程上将其替换为截止角频率为 $\omega_c$ 的一阶低通滤波器：

$$\hat{\psi}_s(s) = \frac{1}{s + \omega_c} (u_{\alpha\beta} - R_s i_{\alpha\beta})$$

这里有一个核心频域权衡：**$\omega_c$ 写死成常数行不行？**
- 若 $\omega_c$ 设太大（比如 $200\text{ Hz}$），在低速 $40\text{ Hz}$ 时相位超前和幅值衰减极大；
- 若 $\omega_c$ 设太小（比如 $3\text{ Hz}$），高速加减速瞬间产生的直流暂态偏置需要几百毫秒才衰减完，电机直接失步。

因此采用 **自适应截止频率 $\omega_c = \text{clamp}(k \cdot |\hat{\omega}_e|,\;\omega_{\min},\;\omega_{\max})$**（完整信号流见下图）：

![自适应截止频率 LPF 磁链观测器与前馈 PLL 信号流](../../_assets/svg/16-电机控制-自适应LPF磁链观测器与PLL框图-01.svg)

### 固定比率 $k$ 带来的数学红利（对应 `flux_obs.c`）

取 $\omega_c = 0.20\,|\hat{\omega}_e|$ 时（并在低速下限钳位防除零），稳态复频域响应变为：

$$\frac{1}{j\omega_e + \omega_c} = \frac{1}{\sqrt{\omega_e^2 + \omega_c^2}} \angle \left(-90^\circ + \arctan\frac{\omega_c}{\omega_e}\right)$$

由此直接推导出两条工程精修措施（见 [flux_obs.c](../../examples/foc_ref_c11/flux_obs.c)）：
1. **动态电感缩放补偿**：由于一阶 LPF 使定子磁链幅值按 $\frac{|\omega_e|}{\sqrt{\omega_e^2 + \omega_c^2}}$ 轻微收缩，若不按同一比例同步微调电感项 $L_{\text{eff}} = L_s \cdot \frac{|\omega_e|}{\sqrt{\omega_e^2 + \omega_c^2}}$，大电流负载下算出的转子磁链矢量就会产生静态角度偏差。
2. **已知相位超前精确回扣**：正转时一阶 LPF 引入固定约 $\Delta\varphi = +\arctan(\omega_c / |\omega_e|) \approx +11.3^\circ$ 的超前相角（反转时符号相反），因此求得 $\theta_0 = \text{atan2}(\hat{\psi}_{r\beta}, \hat{\psi}_{r\alpha})$ 后直接减去 $\text{sign}(\hat{\omega}_e) \cdot \Delta\varphi$，即可将稳态角度误差压到 $1^\circ$ 以内！

> [!IMPORTANT]
> **定点量纲闭环巧算（零浮点 nWb 积分）**：
> 在 $10\text{ kHz}$（$T_s = 100\,\mu\text{s}$）节拍下，注意这两个单位换算天然相等：
> - 电压项 $1\text{ mV} \times 100\,\mu\text{s} = 100\,\text{nWb}$；
> - 电感压降项 $1\,\mu\text{H} \times 1\text{ mA} = 1\,\text{nWb}$！
> 把磁链统一用 `int32_t` 以 **nWb** 存储（永磁体典型磁链 $3.2\text{ mWb} = 3,200,000\text{ nWb}$），**注意计算 `(emf_mv * 1000000LL) / pwm_freq_hz` 时中间乘积必须强转 `int64_t`**——因为反电势超过 $2.148\text{ V}$ 时，`2148 * 1000000` 就会击穿 `int32_t` 上限发生有符号溢出翻号，直接导致观测器丢步！

---

## 二、环形缓冲多步测速与带前馈一阶 PLL

拿到包含开关谐波与 `atan2` 量化误差的原始角度 $\theta_{\text{raw}}$ 后，绝不能直接给 Park/InvPark 使用，而要经过测速与锁相环平滑处理：

1. **16 点环形缓冲差分测速**：
   - 若相邻两拍（$100\,\mu\text{s}$）直接差分求转速，在 $3000\text{ rpm}$ 下每拍仅推进 $983\text{ LSB}$；一旦某拍 ADC 抖动带来 $\pm 30\text{ LSB}$ 误差，瞬时算出的转速就会抖动 $\pm 90\text{ rpm}$。
   - 工程上维护一个长度为 16 的环形数组 `angle_buf[16]`，每隔 $N$ 拍（典型 $N = 8$ 或 $16$，即跨度 $0.8 \sim 1.6\text{ ms}$）做一次无符号 16-bit 减法 `delta_theta = theta_raw[k] - theta_raw[k - N]`，把信号跨度放大 $8 \sim 16$ 倍同时平均高频噪声，再经一阶 LPF 输出电转速 `elec_rpm`。
2. **为什么 PLL 必须加“速度前馈”？**
   - 单纯一阶比例锁相环 $\theta_{\text{est}}[k] = \theta_{\text{est}}[k-1] + K_p \cdot (\theta_{\text{raw}} - \theta_{\text{est}})$ 是一个 I 型系统，跟踪斜坡变化的角度（即恒定转速旋转！）在稳态下**必然存在静态相位滞后误差 $\Delta\theta_{\text{lag}} = \frac{\omega_e T_s}{K_p}$**！转速越高，滞后越大，白白把 $q$ 轴转矩浪费到 $d$ 轴去。
   - 加入环形缓冲算出的前馈步长 $\omega_{\text{ff}} = \Delta\theta / N$ 后：
     $$\theta_{\text{est}}[k] = \theta_{\text{est}}[k-1] + \left(\frac{\text{wrap}(\theta_{\text{raw}} - \theta_{\text{est}}) \cdot K_p}{2^{15}}\right) + \omega_{\text{ff}}$$
     前馈项包办了全部恒速角度推进，比例项只负责微调消除残留相位误差，从而在任意稳态转速下实现**零稳态滞后误差**。

---

## 易错点与陷阱

1. **现象**：电机在低速 $800\text{ rpm}$ 时能正常转，但加速跑到 $2200\text{ rpm}$ 左右突然失步堵转。**原因**：在反电势转换为积分增量 `dpsi` 时用了 `int32_t` 乘法 `emf_mv * 1000000`，当反电势爬过 $2.148\text{ V}$ 阈值后发生有符号整数溢出翻正为负，磁链矢量瞬间反向 180°。**对策**：凡涉及 `1e6` 级物理量纲乘除法全部使用 `int64_t` 暂存后再除回，且在 PC 仿真回归中必须覆盖高反电势与额定最高转速工况。
2. **现象**：停机或自由滑行后重新启动时，观测器前几十毫秒报出一个巨大的虚假负转速尖峰。**原因**：重入运行前没有清零 `psi_s`、`angle_buf[16]` 历史队列和 `spd_lpf` 累加器，或者第一次角度差分拿新角度减去了历史队列里的旧残留值。**对策**：每次离开运行态（停机/故障）必须调用 `flux_obs_reset()` 全量复位磁链、缓冲区与滤波器。
3. **现象**：重负载下观测器角度与真实转子位置总是差 $10^\circ \sim 15^\circ$。**原因**：标定的定子电感 $L_s$ 或相电阻 $R_s$ 与电机实际高温值偏差较大，或未补偿 LPF 自身的相移 $\arctan(\omega_c / \omega_e)$。**对策**：先在空载闭环中用示波器对比观测角与三相端电压过零点微调 `Ls` 与补偿角，或在低速大转矩下验证 `Id = 0` 时端电压矢量与理论一致。

## 面试高频题

**Q1：磁链观测器为什么不能用纯积分，改用自适应截止频率 LPF 后带来了什么新问题，又如何补偿？**

<details>
<summary>点击展开参考答案与解析</summary>

1. **为什么不用纯积分**：纯积分器在直流频点增益无穷大，微小的电流采样零偏、PWM 死区非线性或电阻温漂都会被无限累加导致磁链矢量偏移圆心甚至饱和溢出；
2. **自适应 LPF 带来的新问题**：在 $\frac{1}{s + \omega_c}$ 下，如果 $\omega_c$ 固定，低速时相移过大、高速时抗偏置收敛慢；改用 $\omega_c \propto |\omega_e|$ 后，一阶滤波器在工作频点会固定产生**微小的幅值衰减** $\frac{\omega_e}{\sqrt{\omega_e^2 + \omega_c^2}}$ 与**相位超前** $\arctan(\omega_c / \omega_e)$；
3. **补偿方法**：在减去 $L_s i$ 时同步按滤波衰减比缩放等效电感 $L_{\text{eff}}$，并在 `atan2` 求角后按转向减回 $\arctan(\omega_c / |\omega_e|)$，即可兼顾抗漂移与零稳态相移。

</details>

**Q2：观测器已经用 `atan2` 算出了角度，为什么后面还要套一个环形缓冲差分 + 前馈 PLL，而不是直接用 `atan2` 的结果？**

<details>
<summary>点击展开参考答案与解析</summary>

1. 直接对 `atan2` 输出的瞬时角 $\theta_{\text{raw}}$ 做滤波是非常危险的——因为 $\theta_{\text{raw}}$ 在 $\pm\pi$ 处存在 $360^\circ$ 跳变，普通 LPF 会把跳变沿平滑成 $0^\circ$ 造成全圆周乱转；而 PLL 是在**角度差**上运行并通过无符号 16-bit 减法自然跨越 $\pm\pi$；
2. 单步角度差分测速受限于量化噪声和单电阻偶发毛刺，必须用 16 点环形缓冲跨步差分 + LPF 提取平稳电转速；
3. 将测出的步进转速作为前馈 $\omega_{\text{ff}}$ 注入 PLL，可消除纯比例 PLL 跟踪旋转斜坡角度时必然出现的稳态相位滞后。

</details>

## 延伸

- [02-无感启动策略与四层状态机协同](02-无感启动策略与四层状态机协同.md)：看磁链观测器如何在 I/F 强拖末端解锁并平滑接管控制权
- [03-电流环速度环与抗积分饱和](03-电流环速度环与抗积分饱和.md)：观测转速与角度如何闭环驱动外环与内环 PI
- [flux_obs.c](../../examples/foc_ref_c11/flux_obs.c)：对照阅读 nWb 整数定点的自适应 LPF 与前馈 PLL 完整实现
