#include "flux_obs.h"

/*
 * 自适应截止频率 LPF 磁链观测器（10 kHz 默认节拍，纯定点 nWb 量纲）：
 * 1) 量纲闭环：1 mV 电压在 100 us 周期内积分增量恰为 100 nWb；1 uH * 1 mA 恰为 1 nWb；
 * 2) 自适应截止频率：wc 按估算电角速度的 20% 动态调整，低速不至于相移崩坏、高速有效滤除直流偏置；
 * 3) 相位/幅值增益补偿：同步补偿一阶 LPF 在 wc/we 处带来的幅值衰减与超前相角，避免高速角度漂移。
 */
void flux_obs_init(flux_obs_t *obs, const flux_obs_cfg_t *cfg)
{
    obs->cfg = *cfg;
    iq_lpf16_init(&obs->spd_lpf, (int16_t)cfg->spd_lpf_alpha);
    flux_obs_reset(obs);
}

void flux_obs_reset(flux_obs_t *obs)
{
    uint8_t i;
    obs->psi_s_alpha_nwb = 0;
    obs->psi_s_beta_nwb  = 0;
    obs->psi_r_alpha_nwb = 0;
    obs->psi_r_beta_nwb  = 0;
    obs->lpf_lambda_q14  = 80u;
    obs->ls_eff_uh       = obs->cfg.ls_uh;
    obs->theta_raw       = 0;
    obs->theta_est       = 0;
    obs->buf_idx         = 0u;
    obs->elec_rpm        = 0;
    obs->pll_ff_step     = 0;
    for (i = 0u; i < FLUX_OBS_BUF_SIZE; i++) {
        obs->angle_buf[i] = 0;
    }
    iq_lpf16_reset(&obs->spd_lpf);
}

void flux_obs_step(flux_obs_t *obs, foc_ab_t v_ab_q15, foc_ab_t i_ab_q15, uint16_t vbus_0p01v)
{
    /* vbus_0p01v * 10 = mV; 最大线性调制相幅值 = Vbus / sqrt(3) */
    int32_t vphase_max_mv = (((int32_t)vbus_0p01v * 10) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT;
    int32_t u_alpha_mv    = ((int32_t)v_ab_q15.alpha * vphase_max_mv) >> FOC_IQ15_SHIFT;
    int32_t u_beta_mv     = ((int32_t)v_ab_q15.beta  * vphase_max_mv) >> FOC_IQ15_SHIFT;

    int32_t i_alpha_ma    = (int32_t)(((int64_t)i_ab_q15.alpha * (int64_t)obs->cfg.i_base_ma) >> FOC_IQ15_SHIFT);
    int32_t i_beta_ma     = (int32_t)(((int64_t)i_ab_q15.beta  * (int64_t)obs->cfg.i_base_ma) >> FOC_IQ15_SHIFT);

    int32_t erpm_abs      = iq_abs_i32((int32_t)obs->elec_rpm);
    /* wc = 0.20 * |omega_e| = 0.20 * (2*pi/60) * elec_rpm; lambda_q14 = wc / fs * 16384 */
    /* 0.20 * (2*pi/60) * 16384 / 10000 = 0.03431 -> ≈ (erpm * 35) >> 10 */
    int32_t lambda        = (erpm_abs * 35) >> 10;
    int32_t emf_a_mv;
    int32_t emf_b_mv;
    int32_t dpsi_a_nwb;
    int32_t dpsi_b_nwb;
    int32_t gain_inv_q14;
    int32_t we_q14;
    angle_q15_t phase_comp;
    angle_q15_t angle_old;
    angle_q15_t delta_angle;
    int32_t raw_erpm;

    lambda = iq_clamp_i32(lambda, 64, 2400);
    obs->lpf_lambda_q14 = (uint16_t)lambda;

    /* 自适应电感缩放：抵消 LPF 对纯积分幅值的微弱衰减 (we / sqrt(we^2 + wc^2)) */
    we_q14 = (erpm_abs * 172) >> 10; /* 2*pi/60 * 16384 / 10000 = 0.17157 */
    if (we_q14 < 16) {
        we_q14 = 16;
    }
    /* 当 wc = 0.2*we 时，衰减因子约 1 / sqrt(1 + (wc/we)^2) */
    {
        int32_t ratio_q14 = (lambda << 14) / we_q14; /* wc / we */
        int32_t norm2     = (16384 * 16384) + (ratio_q14 * ratio_q14);
        int32_t norm      = iq_sqrt_i32(norm2 >> 4) << 2;
        if (norm < 16384) {
            norm = 16384;
        }
        gain_inv_q14 = (16384 * 16384) / norm; /* we / sqrt(we^2 + wc^2) in Q14 */
        obs->ls_eff_uh = (uint16_t)iq_clamp_i32(
            ((int32_t)obs->cfg.ls_uh * gain_inv_q14) >> 14,
            (int32_t)obs->cfg.ls_min_uh,
            (int32_t)obs->cfg.ls_max_uh);

        /* 同步补偿 LPF 引入的相位超前角 arctan(wc / we) */
        phase_comp = iq_atan2_q15(lambda, we_q14);
    }

    /* 反电势 e = u - Rs * i (单位: mV)，再换算为每周期积分增量 nWb */
    emf_a_mv = u_alpha_mv - (int32_t)(((int64_t)i_alpha_ma * (int64_t)obs->cfg.rs_mohm) / 1000);
    emf_b_mv = u_beta_mv  - (int32_t)(((int64_t)i_beta_ma  * (int64_t)obs->cfg.rs_mohm) / 1000);

    /* Ts = 1e6 / pwm_freq_hz (us); 使用 int64_t 避免 > 2.147 V 反电势时 int32_t 乘法溢出 */
    dpsi_a_nwb = (int32_t)(((int64_t)emf_a_mv * 1000000LL) / (int64_t)obs->cfg.pwm_freq_hz);
    dpsi_b_nwb = (int32_t)(((int64_t)emf_b_mv * 1000000LL) / (int64_t)obs->cfg.pwm_freq_hz);

    /* 定子磁链一阶自适应低通更新：psi_s[k] = (1 - lambda) * psi_s[k-1] + dpsi */
    obs->psi_s_alpha_nwb = (int32_t)((((int64_t)obs->psi_s_alpha_nwb * (16384 - lambda)) >> 14) + dpsi_a_nwb);
    obs->psi_s_beta_nwb  = (int32_t)((((int64_t)obs->psi_s_beta_nwb  * (16384 - lambda)) >> 14) + dpsi_b_nwb);

    /* 转子磁链 = 定子磁链 - Ls_eff * I (1 uH * 1 mA = 1 nWb) */
    obs->psi_r_alpha_nwb = obs->psi_s_alpha_nwb - (int32_t)obs->ls_eff_uh * i_alpha_ma;
    obs->psi_r_beta_nwb  = obs->psi_s_beta_nwb  - (int32_t)obs->ls_eff_uh * i_beta_ma;

    /* 提取原始转子角度并消除 LPF 相移 */
    {
        angle_q15_t raw = iq_atan2_q15(obs->psi_r_beta_nwb >> 4, obs->psi_r_alpha_nwb >> 4);
        int8_t dir = iq_sign_i32((int32_t)obs->elec_rpm);
        if (dir > 0) {
            raw = iq_angle_diff(raw, phase_comp);
        } else if (dir < 0) {
            raw = iq_angle_add(raw, phase_comp);
        }
        obs->theta_raw = raw;
    }

    /* 16 点环形缓冲多步角度差分测速（消除单步量化噪声） */
    obs->buf_idx = (uint8_t)((obs->buf_idx + 1u) & (FLUX_OBS_BUF_SIZE - 1u));
    obs->angle_buf[obs->buf_idx] = obs->theta_raw;
    {
        uint8_t step = obs->cfg.angle_diff_step;
        uint8_t old_idx;
        if (step == 0u || step > FLUX_OBS_BUF_SIZE) {
            step = FLUX_OBS_BUF_SIZE;
        }
        old_idx = (uint8_t)((obs->buf_idx - step) & (FLUX_OBS_BUF_SIZE - 1u));
        angle_old = obs->angle_buf[old_idx];
        delta_angle = iq_angle_diff(obs->theta_raw, angle_old);

        /* elec_rpm = (delta_angle / 65536) * (60 * pwm_freq_hz / step) */
        raw_erpm = (int32_t)(((int64_t)delta_angle * 60LL * (int64_t)obs->cfg.pwm_freq_hz) /
                             ((int64_t)step * 65536LL));
        obs->elec_rpm = iq_lpf16_step(&obs->spd_lpf, (int16_t)iq_clamp_i32(raw_erpm, -32767, 32767));
        obs->pll_ff_step = (int16_t)((int32_t)delta_angle / (int32_t)step);
    }

    /* 带速度前馈的一阶锁相环 PLL：平滑跟踪转子电角度 */
    {
        angle_q15_t err = iq_angle_diff(obs->theta_raw, obs->theta_est);
        int16_t dtheta  = (int16_t)(((int32_t)err * (int32_t)obs->cfg.pll_kp_q15) >> FOC_IQ15_SHIFT)
                          + obs->pll_ff_step;
        obs->theta_est = iq_angle_add(obs->theta_est, dtheta);
    }
}
