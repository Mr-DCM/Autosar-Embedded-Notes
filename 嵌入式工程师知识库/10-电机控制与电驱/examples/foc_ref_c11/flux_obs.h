#ifndef FLUX_OBS_H
#define FLUX_OBS_H

#include "foc_types.h"
#include "iq_math.h"

#define FLUX_OBS_BUF_SIZE (16u)

typedef struct {
    uint16_t    pwm_freq_hz;
    uint16_t    rs_mohm;
    uint16_t    ls_uh;
    uint16_t    ls_min_uh;
    uint16_t    ls_max_uh;
    int32_t     i_base_ma;      /* Q15 满量程对应的相电流 (mA) */
    uint16_t    pll_kp_q15;     /* PLL 比例增益 */
    uint16_t    spd_lpf_alpha;  /* 转速低通系数 */
    uint8_t     angle_diff_step;/* 环形缓冲差分步长 (<= 16) */
} flux_obs_cfg_t;

typedef struct {
    flux_obs_cfg_t cfg;
    int32_t        psi_s_alpha_nwb;
    int32_t        psi_s_beta_nwb;
    int32_t        psi_r_alpha_nwb;
    int32_t        psi_r_beta_nwb;
    uint16_t       lpf_lambda_q14;  /* 自适应截止系数 wc * Ts (Q14) */
    uint16_t       ls_eff_uh;       /* 经动态滤波增益校准后的等效电感 */
    angle_q15_t    theta_raw;
    angle_q15_t    theta_est;
    angle_q15_t    angle_buf[FLUX_OBS_BUF_SIZE];
    uint8_t        buf_idx;
    iq_lpf16_t     spd_lpf;
    int16_t        elec_rpm;        /* 电转速 (机械 rpm * 极对数) */
    int16_t        pll_ff_step;     /* 速度前馈步长 */
} flux_obs_t;

void flux_obs_init(flux_obs_t *obs, const flux_obs_cfg_t *cfg);
void flux_obs_reset(flux_obs_t *obs);
void flux_obs_step(flux_obs_t *obs, foc_ab_t v_ab_q15, foc_ab_t i_ab_q15, uint16_t vbus_0p01v);

#endif /* FLUX_OBS_H */
