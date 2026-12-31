#include "foc_ctrl.h"
#include "clarke_park.h"

static void reset_runtime_states(foc_ctrl_t *ctx)
{
    ctx->pwm_enabled        = 0u;
    ctx->i_abc_prev         = (foc_abc_t){0, 0, 0};
    ctx->i_abc_fb           = (foc_abc_t){0, 0, 0};
    ctx->i_ab_fb            = (foc_ab_t){0, 0};
    ctx->i_dq_fb            = (foc_dq_t){0, 0};
    ctx->ref_idq            = (foc_dq_t){0, 0};
    ctx->ref_idq_ramp       = (foc_dq_t){0, 0};
    ctx->v_dq               = (foc_dq_t){0, 0};
    ctx->v_ab               = (foc_ab_t){0, 0};
    ctx->theta_use          = 0;
    ctx->vdq_limited        = 0u;
    ctx->align_cnt          = 0u;
    ctx->if_cnt             = 0u;
    ctx->if_erpm_q15        = 0;
    ctx->if_theta           = 0;
    ctx->otc_theta_err_q24  = 0;
    ctx->otc_err_prev       = 0;
    ctx->otc_err_deb_cnt    = 0u;
    ctx->otc_ready          = 0u;
    ctx->weak_ang           = 0;
    ctx->vbus_damp_q15      = 0;
    ctx->spd_ramp_erpm      = 0;
    ctx->spd_ref_out_erpm   = 0;
    ctx->pwr_lim_last_erpm  = 0;
    ctx->pwr_lim_integ      = 0;
    ctx->ref_trq_ff_q15     = ctx->cfg.iq_max_q15;
    ctx->ibus_trim_q15      = 0;
    ctx->ref_trq_max_q15    = ctx->cfg.iq_max_q15;
    ctx->is_mag_q15         = 0;
    ctx->est_pwr_mw         = 0;
    ctx->est_ibus_ma        = 0;
    ctx->ibus_lpf_ma        = 0;
    ctx->oc_deb_cnt         = 0u;
    ctx->sw_oc_latched      = 0u;
    ctx->stall_deb_cnt      = 0u;
    ctx->stall_latched      = 0u;

    iq_pi24_reset(&ctx->pi_id);
    iq_pi24_reset(&ctx->pi_iq);
    iq_pi24_reset(&ctx->pi_spd);
    iq_pi24_reset(&ctx->pi_fw);
    iq_lpf16_reset(&ctx->is_lpf);
    iq_lpf16_reset(&ctx->spd_lpf);
    iq_lpf16_reset(&ctx->vbus_lpf);
    flux_obs_reset(&ctx->obs);
    svpwm_1r_calc((foc_ab_t){0, 0}, 1415, 328, &ctx->svpwm);
}

static void latch_fault_snapshot(foc_ctrl_t *ctx)
{
    if ((ctx->faults.word != 0u) && (ctx->snapshot.locked == 0u)) {
        ctx->snapshot.locked        = 1u;
        ctx->snapshot.ctrl_state    = (uint8_t)ctx->ctrl_sta;
        ctx->snapshot.dloop_state   = (uint8_t)ctx->dloop_sta;
        ctx->snapshot.fault_word    = ctx->faults.word;
        ctx->snapshot.vbus_0p01v    = ctx->vbus_0p01v;
        ctx->snapshot.ibus_ma       = ctx->ibus_lpf_ma;
        ctx->snapshot.ref_spd_rpm   = ctx->cmd_spd_rpm;
        ctx->snapshot.fb_spd_rpm    = ctx->spd_fb_rpm;
        ctx->snapshot.ref_id        = ctx->ref_idq.d;
        ctx->snapshot.ref_iq        = ctx->ref_idq.q;
        ctx->snapshot.fb_id         = ctx->i_dq_fb.d;
        ctx->snapshot.fb_iq         = ctx->i_dq_fb.q;
        ctx->snapshot.ref_vd        = ctx->v_dq.d;
        ctx->snapshot.ref_vq        = ctx->v_dq.q;
        ctx->snapshot.oc_deb_cnt    = ctx->oc_deb_cnt;
        ctx->snapshot.stall_deb_cnt = ctx->stall_deb_cnt;
    }
}

void foc_ctrl_default_cfg(foc_ctrl_cfg_t *cfg)
{
    cfg->pole_pairs        = 3u;
    cfg->pwm_freq_hz       = 10000u;
    cfg->rs_mohm           = 45u;
    cfg->ls_uh             = 45u;
    cfg->i_base_ma         = 50000; /* 50 A 满量程 */

    cfg->align_dly_ticks   = 50u;
    cfg->start_cur_q15     = FOC_IQ15(0.28); /* 14 A 强拖启动电流 */
    cfg->if_start_rpm      = 250;
    cfg->if_end_rpm        = 800;
    cfg->if_acc_erpm_s     = 6000;           /* 约 275 ms 从 250 rpm 拉到 800 rpm */
    cfg->otc_spd_rpm       = 600;
    cfg->otc_err_max       = 2800;           /* 约 15.4 deg */
    cfg->otc_timeout_ticks = 6000u;
    cfg->otc_blend_step    = 35;

    cfg->spd_max_rpm       = 8000;
    cfg->spd_ramp_rpm_ms   = 4;
    cfg->iq_max_q15        = FOC_IQ15(0.85); /* 42.5 A */
    cfg->sw_oc_set_q15     = FOC_IQ15(0.90); /* 45 A */
    cfg->sw_oc_rst_q15     = FOC_IQ15(0.82); /* 41 A */
    cfg->sw_oc_deb_ms      = 30u;
    cfg->stall_spd_min_rpm = 350;
    cfg->stall_cur_min_q15 = FOC_IQ15(0.65); /* 32.5 A */
    cfg->stall_deb_ms      = 500u;

    cfg->pwr_limit_mw      = 220000;         /* 220 W */
    cfg->ibus_limit_ma     = 18500;          /* 18.5 A */
    cfg->pump_low_spd_rpm  = 1000;
    cfg->pwr_ff_k          = 14;
    cfg->ibus_trim_max_q15 = 6000;

    cfg->mtpa_lead_ang     = 0;
    cfg->fw_ang_max        = 2730;           /* 最大弱磁追加 15 deg */
}

void foc_ctrl_init(foc_ctrl_t *ctx, const foc_ctrl_cfg_t *cfg)
{
    flux_obs_cfg_t obs_cfg;

    ctx->cfg             = *cfg;
    ctx->ctrl_sta        = FOC_CTRL_READY;
    ctx->dloop_sta       = FOC_DLOOP_READY;
    ctx->faults.word     = 0u;
    ctx->snapshot        = (foc_snapshot_t){0};
    ctx->cmd_on          = 0u;
    ctx->cmd_clear_fault = 0u;
    ctx->cmd_spd_rpm     = 0;
    ctx->vbus_0p01v      = 1350u;
    ctx->last_vbus_0p01v = 1350;

    /* 电流环 PI（10 kHz） */
    ctx->pi_id = (iq_pi24_t){
        .kp = FOC_IQ24(0.35), .ki = FOC_IQ24(0.020),
        .kp_max = FOC_IQ24(0.45), .ki_max = FOC_IQ24(0.85), .out_max = FOC_IQ24(0.95)
    };
    ctx->pi_iq = (iq_pi24_t){
        .kp = FOC_IQ24(0.35), .ki = FOC_IQ24(0.020),
        .kp_max = FOC_IQ24(0.45), .ki_max = FOC_IQ24(0.85), .out_max = FOC_IQ24(0.95)
    };

    /* 速度环 PI（1 kHz，输入电转速差 eRPM << 9 -> 输出 Iq_ref Q15） */
    ctx->pi_spd = (iq_pi24_t){
        .kp = FOC_IQ24(1.4), .ki = FOC_IQ24(0.035),
        .kp_max = FOC_IQ24(0.45), .ki_max = FOC_IQ24(0.85), .out_max = FOC_IQ24(0.95)
    };

    /* 弱磁电压裕度 PI */
    ctx->pi_fw = (iq_pi24_t){
        .kp = FOC_IQ24(0.015), .ki = FOC_IQ24(0.002),
        .kp_max = FOC_IQ24(0.10), .ki_max = FOC_IQ24(0.10), .out_max = FOC_IQ24(0.12)
    };

    iq_lpf16_init(&ctx->is_lpf, 1638);   /* alpha ≈ 0.05 */
    iq_lpf16_init(&ctx->spd_lpf, 3277);  /* alpha ≈ 0.10 */
    iq_lpf16_init(&ctx->vbus_lpf, 3277);

    obs_cfg.pwm_freq_hz     = cfg->pwm_freq_hz;
    obs_cfg.rs_mohm         = cfg->rs_mohm;
    obs_cfg.ls_uh           = cfg->ls_uh;
    obs_cfg.ls_min_uh       = (uint16_t)((cfg->ls_uh * 7u) / 10u);
    obs_cfg.ls_max_uh       = (uint16_t)((cfg->ls_uh * 12u) / 10u);
    obs_cfg.i_base_ma       = cfg->i_base_ma;
    obs_cfg.pll_kp_q15      = 2400u;
    obs_cfg.spd_lpf_alpha   = 1024u;
    obs_cfg.angle_diff_step = 8u;
    flux_obs_init(&ctx->obs, &obs_cfg);

    reset_runtime_states(ctx);
}

void foc_ctrl_inject_hw_fault(foc_ctrl_t *ctx, uint32_t fault_mask)
{
    ctx->faults.word |= fault_mask;
    if (ctx->faults.word != 0u) {
        ctx->pwm_enabled = 0u;
        ctx->dloop_sta   = FOC_DLOOP_FAULT;
        ctx->ctrl_sta    = FOC_CTRL_FAULT;
        latch_fault_snapshot(ctx);
    }
}

void foc_ctrl_step_hf(foc_ctrl_t *ctx, iq15_t adc_i0, iq15_t adc_i1, uint16_t vbus_0p01v)
{
    int32_t acc_step_q15;
    int32_t end_erpm;

    ctx->vbus_0p01v = vbus_0p01v;

    /* 1) 单电阻重构三相电流并做 Clarke/Park */
    if (ctx->pwm_enabled != 0u) {
        ctx->i_abc_fb = svpwm_1r_reconstruct(
            adc_i0, adc_i1, ctx->svpwm.samp0, ctx->svpwm.samp1, &ctx->i_abc_prev);
        ctx->i_abc_prev = ctx->i_abc_fb;
    } else {
        ctx->i_abc_fb = (foc_abc_t){0, 0, 0};
    }

    ctx->i_ab_fb = foc_clarke(ctx->i_abc_fb);

    /* 2) 运行磁链观测器提取电角度与转速（运行态使能） */
    if ((ctx->dloop_sta == FOC_DLOOP_IF_RAMP) ||
        (ctx->dloop_sta == FOC_DLOOP_OTC_BLEND) ||
        (ctx->dloop_sta == FOC_DLOOP_FOC_RUN)) {
        flux_obs_step(&ctx->obs, ctx->v_ab, ctx->i_ab_fb, vbus_0p01v);
    } else {
        flux_obs_reset(&ctx->obs);
    }

    /* 3) 内环启动与闭环状态机 */
    if (ctx->faults.word != 0u) {
        ctx->dloop_sta   = FOC_DLOOP_FAULT;
        ctx->pwm_enabled = 0u;
    }

    switch (ctx->dloop_sta) {
        case FOC_DLOOP_INIT:
        case FOC_DLOOP_READY:
            ctx->pwm_enabled = 0u;
            ctx->otc_ready   = 0u;
            if ((ctx->faults.word == 0u) && (ctx->cmd_on != 0u) && (ctx->cmd_spd_rpm != 0)) {
                ctx->dloop_sta   = FOC_DLOOP_ALIGN_DLY;
                ctx->align_cnt   = 0u;
                ctx->pwm_enabled = 1u;
            }
            break;

        case FOC_DLOOP_ALIGN_DLY:
            if (ctx->cmd_on == 0u) {
                ctx->dloop_sta = FOC_DLOOP_STOP;
            } else {
                int8_t dir = iq_sign_i32((int32_t)ctx->cmd_spd_rpm);
                ctx->ref_idq.d = 0;
                ctx->ref_idq.q = iq_ramp_i16(
                    (iq15_t)(ctx->cfg.start_cur_q15 * dir), ctx->ref_idq.q, 40);
                ctx->theta_use = 0;
                ctx->align_cnt++;
                if ((ctx->align_cnt >= ctx->cfg.align_dly_ticks) &&
                    (iq_abs_i32(ctx->ref_idq.q) >= ctx->cfg.start_cur_q15)) {
                    ctx->dloop_sta       = FOC_DLOOP_IF_RAMP;
                    ctx->if_cnt          = 0u;
                    ctx->otc_err_deb_cnt = 0u;
                    ctx->if_theta        = 0;
                    ctx->if_erpm_q15     = ((int32_t)ctx->cfg.if_start_rpm *
                                            (int32_t)ctx->cfg.pole_pairs * dir) << 15;
                }
            }
            break;

        case FOC_DLOOP_IF_RAMP:
            if (ctx->cmd_on == 0u) {
                ctx->dloop_sta = FOC_DLOOP_STOP;
            } else {
                int8_t dir = iq_sign_i32(ctx->if_erpm_q15);
                if (dir == 0) {
                    dir = iq_sign_i32((int32_t)ctx->cmd_spd_rpm);
                }
                end_erpm     = (int32_t)ctx->cfg.if_end_rpm * (int32_t)ctx->cfg.pole_pairs * dir;
                acc_step_q15 = ((int32_t)ctx->cfg.if_acc_erpm_s << 15) / (int32_t)ctx->cfg.pwm_freq_hz;
                ctx->if_erpm_q15 = iq_ramp_i32(end_erpm << 15, ctx->if_erpm_q15, acc_step_q15);

                /* 虚拟角度积分：dtheta = (erpm / 60) / pwm_freq_hz * 65536 */
                {
                    int32_t erpm_now = ctx->if_erpm_q15 >> 15;
                    int16_t step_ang = (int16_t)(((int64_t)erpm_now * 65536LL) /
                                                 (60LL * (int64_t)ctx->cfg.pwm_freq_hz));
                    ctx->if_theta  = iq_angle_add(ctx->if_theta, step_ang);
                    ctx->theta_use = ctx->if_theta;
                }

                /* 当加速达到目标转速，校验观测器跟踪是否与虚拟轴同步收敛 */
                if ((ctx->if_erpm_q15 >> 15) == end_erpm) {
                    angle_q15_t err = iq_angle_diff(ctx->obs.theta_est, ctx->theta_use);
                    angle_q15_t derr = iq_angle_diff(err, ctx->otc_err_prev);
                    ctx->otc_err_prev = err;
                    if (iq_abs_i32((int32_t)derr) < 400) {
                        if (ctx->otc_err_deb_cnt < 50u) {
                            ctx->otc_err_deb_cnt++;
                        }
                    } else {
                        ctx->otc_err_deb_cnt = 0u;
                    }

                    ctx->if_cnt++;
                    if (((iq_abs_i32(ctx->obs.elec_rpm) >
                          ((int32_t)ctx->cfg.otc_spd_rpm * (int32_t)ctx->cfg.pole_pairs)) &&
                         (ctx->otc_err_deb_cnt >= 50u) && (ctx->if_cnt >= 200u)) ||
                        (ctx->if_cnt > ctx->cfg.otc_timeout_ticks)) {
                        /* 记录虚拟角到观测角偏差，进入 Otc 斜坡融切阶段 */
                        ctx->otc_theta_err_q24 = ((int32_t)err) << FOC_IQ24_TO_15_SH;
                        ctx->dloop_sta         = FOC_DLOOP_OTC_BLEND;
                        ctx->otc_ready         = 1u;
                    }
                }
            }
            break;

        case FOC_DLOOP_OTC_BLEND:
            if (ctx->cmd_on == 0u) {
                ctx->dloop_sta = FOC_DLOOP_STOP;
            } else {
                int32_t step_q24 = ((int32_t)ctx->cfg.otc_blend_step) << FOC_IQ24_TO_15_SH;
                ctx->otc_ready = 1u;
                ctx->ref_idq.d = 0;
                ctx->ref_idq.q = (iq15_t)(ctx->pi_spd.output >> FOC_IQ24_TO_15_SH);
                ctx->otc_theta_err_q24 = iq_ramp_i32(0, ctx->otc_theta_err_q24, step_q24);
                ctx->theta_use = iq_angle_diff(
                    ctx->obs.theta_est,
                    (angle_q15_t)(ctx->otc_theta_err_q24 >> FOC_IQ24_TO_15_SH));
                if (iq_abs_i32(ctx->otc_theta_err_q24) <= step_q24) {
                    ctx->dloop_sta = FOC_DLOOP_FOC_RUN;
                }
            }
            break;

        case FOC_DLOOP_FOC_RUN:
            if (ctx->cmd_on == 0u) {
                ctx->dloop_sta = FOC_DLOOP_STOP;
            } else {
                int32_t iq_cmd = ctx->pi_spd.output >> FOC_IQ24_TO_15_SH;
                iq_cmd = iq_clamp_i32(iq_cmd, -(int32_t)ctx->ref_trq_max_q15, (int32_t)ctx->ref_trq_max_q15);
                {
                    angle_q15_t lead = (ctx->cfg.mtpa_lead_ang > ctx->weak_ang) ?
                                       ctx->cfg.mtpa_lead_ang : ctx->weak_ang;
                    foc_sincos_t sc = iq_sincos_q15(lead);
                    ctx->ref_idq.q  = (iq15_t)((iq_cmd * (int32_t)sc.cos_val) >> FOC_IQ15_SHIFT);
                    ctx->ref_idq.d  = (iq15_t)(-((iq_abs_i32(iq_cmd) * (int32_t)sc.sin_val) >> FOC_IQ15_SHIFT));
                }
                ctx->theta_use = ctx->obs.theta_est;
            }
            break;

        case FOC_DLOOP_STOP:
            ctx->ref_idq.d = iq_ramp_i16(0, ctx->ref_idq.d, 60);
            ctx->ref_idq.q = iq_ramp_i16(0, ctx->ref_idq.q, 60);
            if ((iq_abs_i32(ctx->ref_idq.d) < 20) && (iq_abs_i32(ctx->ref_idq.q) < 20)) {
                ctx->pwm_enabled = 0u;
                ctx->dloop_sta   = FOC_DLOOP_READY;
                ctx->otc_ready   = 0u;
            }
            break;

        case FOC_DLOOP_FAULT:
        default:
            ctx->pwm_enabled = 0u;
            ctx->ref_idq     = (foc_dq_t){0, 0};
            ctx->v_dq        = (foc_dq_t){0, 0};
            break;
    }

    /* 4) Park 变换获取实际 Id/Iq 反馈 */
    ctx->i_dq_fb = foc_park(ctx->i_ab_fb, ctx->theta_use);

    /* 5) 母线电压突变瞬态抑制系数计算 */
    {
        int32_t v_err = (int32_t)ctx->last_vbus_0p01v - (int32_t)vbus_0p01v;
        if (iq_abs_i32(v_err) > 40) { /* 阶跃 > 0.4 V 时短暂压低占空比倍率抑制冲击 */
            ctx->vbus_damp_q15 = FOC_IQ15(0.15);
        } else {
            ctx->vbus_damp_q15 = iq_ramp_i16(0, ctx->vbus_damp_q15, 25);
        }
        ctx->last_vbus_0p01v = (iq15_t)vbus_0p01v;
    }

    /* 6) Id/Iq 电流环 PI + 弱磁 + 电压圆限幅 + 反 Park + 单电阻移相 SVPWM */
    if (ctx->pwm_enabled != 0u) {
        if ((ctx->vdq_limited != 0u) && (iq_abs_i32(ctx->ref_idq.q) < iq_abs_i32(ctx->i_dq_fb.q))) {
            ctx->ref_idq_ramp.q = iq_ramp_i16(0, ctx->ref_idq_ramp.q, 80);
        } else {
            ctx->ref_idq_ramp.q = iq_ramp_i16(ctx->ref_idq.q, ctx->ref_idq_ramp.q, 160);
        }
        ctx->ref_idq_ramp.d = iq_ramp_i16(ctx->ref_idq.d, ctx->ref_idq_ramp.d, 160);

        ctx->v_dq.d = (iq15_t)(iq_pi24_step(&ctx->pi_id,
                                            ((iq24_t)ctx->ref_idq_ramp.d) << FOC_IQ24_TO_15_SH,
                                            ((iq24_t)ctx->i_dq_fb.d) << FOC_IQ24_TO_15_SH) >> FOC_IQ24_TO_15_SH);
        ctx->v_dq.q = (iq15_t)(iq_pi24_step(&ctx->pi_iq,
                                            ((iq24_t)ctx->ref_idq_ramp.q) << FOC_IQ24_TO_15_SH,
                                            ((iq24_t)ctx->i_dq_fb.q) << FOC_IQ24_TO_15_SH) >> FOC_IQ24_TO_15_SH);

        /* 弱磁电压裕度计算（修正版：统一 Q 尺度比较，避免 Q24/Q15 混比） */
        {
            int32_t v_sq    = (int32_t)(((int64_t)ctx->v_dq.d * ctx->v_dq.d +
                                         (int64_t)ctx->v_dq.q * ctx->v_dq.q) >> FOC_IQ15_SHIFT);
            int32_t us_over = (int32_t)FOC_IQ15(0.92) - v_sq;
            iq24_t fw_out   = iq_pi24_step(&ctx->pi_fw, 0, ((iq24_t)us_over) << FOC_IQ24_TO_15_SH);
            int32_t fw_q15  = iq_clamp_i32((int32_t)(fw_out >> FOC_IQ24_TO_15_SH), 0, (int32_t)ctx->cfg.fw_ang_max);
            iq24_t mtpa_q24 = ((iq24_t)ctx->cfg.mtpa_lead_ang) << FOC_IQ24_TO_15_SH;
            if (ctx->pi_fw.comp_ki < mtpa_q24) {
                ctx->pi_fw.comp_ki = mtpa_q24;
            }
            ctx->weak_ang = (angle_q15_t)fw_q15;
        }

        /* 电压瞬态衰减 + 圆限幅 */
        {
            int32_t scale = FOC_IQ15_MAX - (int32_t)ctx->vbus_damp_q15;
            foc_dq_t v_out;
            v_out.d = (iq15_t)(((int32_t)ctx->v_dq.d * scale) >> FOC_IQ15_SHIFT);
            v_out.q = (iq15_t)(((int32_t)ctx->v_dq.q * scale) >> FOC_IQ15_SHIFT);
            v_out   = iq_circle_limit(v_out, (iq15_t)FOC_IQ15(0.98), &ctx->vdq_limited);
            ctx->v_ab = foc_inv_park(v_out, ctx->theta_use);
            svpwm_1r_calc(ctx->v_ab, 1415, 328, &ctx->svpwm);
        }
    } else {
        ctx->v_dq = (foc_dq_t){0, 0};
        ctx->v_ab = (foc_ab_t){0, 0};
        svpwm_1r_calc(ctx->v_ab, 1415, 328, &ctx->svpwm);
    }
}

/* 转速层 + 转矩层双层限功/限流（1 kHz） */
static void update_pump_power_and_ibus_limit(foc_ctrl_t *ctx, int16_t spd_target_erpm)
{
    int32_t low_erpm  = (int32_t)ctx->cfg.pump_low_spd_rpm * (int32_t)ctx->cfg.pole_pairs;
    int32_t err_pwr   = (ctx->cfg.pwr_limit_mw - ctx->est_pwr_mw) / 100; /* 单位 0.1 W */
    int32_t err_cur   = (((ctx->cfg.ibus_limit_ma - ctx->ibus_lpf_ma) * (int32_t)ctx->vbus_0p01v) / 100) / 100;
    int32_t err_0p1w  = (err_cur < err_pwr) ? err_cur : err_pwr;
    int32_t abs_target = iq_abs_i32((int32_t)spd_target_erpm);
    int8_t  dir        = iq_sign_i32((int32_t)spd_target_erpm);
    int32_t spd_mag;
    int32_t delta;

    if (abs_target <= low_erpm) {
        ctx->spd_ref_out_erpm  = spd_target_erpm;
        ctx->pwr_lim_last_erpm = abs_target;
        ctx->pwr_lim_integ     = 0;
    } else {
        spd_mag = (int32_t)ctx->pwr_lim_last_erpm;
        if (spd_mag < low_erpm) {
            spd_mag = abs_target;
        }
        ctx->pwr_lim_integ = iq_clamp_i32(ctx->pwr_lim_integ + err_0p1w, -4000, 4000);
        delta = ((err_0p1w * 4) / 100) + ((ctx->pwr_lim_integ * 1) / 500);
        delta = iq_clamp_i32(delta, -6, 6);

        spd_mag += delta;
        if ((spd_mag < low_erpm) || (spd_mag > abs_target)) {
            ctx->pwr_lim_integ = 0;
        }
        spd_mag = iq_clamp_i32(spd_mag, low_erpm, abs_target);
        ctx->pwr_lim_last_erpm = (int16_t)spd_mag;
        ctx->spd_ref_out_erpm  = (int16_t)(spd_mag * dir);
    }

    /* (1) 前馈转矩上限: Iq_max ∝ Vbus / omega，在标称转速下不卡死 */
    {
        int32_t spd_abs = iq_abs_i32((int32_t)ctx->obs.elec_rpm);
        int32_t spd_nom = (int32_t)ctx->cfg.spd_max_rpm * (int32_t)ctx->cfg.pole_pairs;
        int32_t spd_flr = low_erpm;
        int64_t ff64;
        int32_t vbus_filt = (int32_t)iq_lpf16_step(&ctx->vbus_lpf, (int16_t)ctx->vbus_0p01v);
        int32_t err_i;
        int32_t lim_new;

        if (spd_abs < spd_flr) {
            spd_abs = spd_flr;
        }
        ff64 = ((int64_t)ctx->cfg.pwr_ff_k * (int64_t)vbus_filt * (int64_t)spd_nom) / (int64_t)spd_abs;
        ctx->ref_trq_ff_q15 = (iq15_t)iq_clamp_i32((int32_t)ff64, 0, (int32_t)ctx->cfg.iq_max_q15);

        /* (2) 慢速母线电流闭环负修调：超限立即压低，未超限缓慢释放 */
        err_i = ctx->ibus_lpf_ma - ctx->cfg.ibus_limit_ma;
        if (err_i > 0) {
            ctx->ibus_trim_q15 = (iq15_t)((int32_t)ctx->ibus_trim_q15 - ((err_i * 150) >> 10));
        } else {
            ctx->ibus_trim_q15 = (iq15_t)((int32_t)ctx->ibus_trim_q15 + 25);
        }
        ctx->ibus_trim_q15 = iq_clamp_i16(ctx->ibus_trim_q15, (int16_t)(-ctx->cfg.ibus_trim_max_q15), 0);

        /* (3) 合成上限：收紧方向立即生效，放开方向走斜坡避免电压恢复冲击 */
        lim_new = iq_clamp_i32((int32_t)ctx->ref_trq_ff_q15 + (int32_t)ctx->ibus_trim_q15,
                               1000, (int32_t)ctx->cfg.iq_max_q15);
        if (lim_new < (int32_t)ctx->ref_trq_max_q15) {
            ctx->ref_trq_max_q15 = (iq15_t)lim_new;
        } else {
            ctx->ref_trq_max_q15 = iq_ramp_i16((iq15_t)lim_new, ctx->ref_trq_max_q15, 60);
        }
    }
}

void foc_ctrl_step_lf(foc_ctrl_t *ctx)
{
    /* 1) 计算合成电流 Is 与滤波转速 */
    {
        int32_t sq   = (int32_t)ctx->i_dq_fb.d * (int32_t)ctx->i_dq_fb.d +
                       (int32_t)ctx->i_dq_fb.q * (int32_t)ctx->i_dq_fb.q;
        int16_t is   = (int16_t)(iq_sqrt_i32(sq) * iq_sign_i32((int32_t)ctx->i_dq_fb.q));
        ctx->is_mag_q15 = iq_lpf16_step(&ctx->is_lpf, is);
    }
    ctx->spd_fb_rpm = iq_lpf16_step(
        &ctx->spd_lpf, (int16_t)(ctx->obs.elec_rpm / (int16_t)ctx->cfg.pole_pairs));

    /* 2) 估算电磁功率 (mW) 与母线电流 (mA) */
    if (ctx->pwm_enabled != 0u) {
        int32_t vphase_max_mv = (((int32_t)ctx->vbus_0p01v * 10) * FOC_IQ15_INVSQRT3) >> FOC_IQ15_SHIFT;
        int32_t vd_mv = ((int32_t)ctx->v_dq.d * vphase_max_mv) >> FOC_IQ15_SHIFT;
        int32_t vq_mv = ((int32_t)ctx->v_dq.q * vphase_max_mv) >> FOC_IQ15_SHIFT;
        int32_t id_ma = (int32_t)(((int64_t)ctx->i_dq_fb.d * (int64_t)ctx->cfg.i_base_ma) >> FOC_IQ15_SHIFT);
        int32_t iq_ma = (int32_t)(((int64_t)ctx->i_dq_fb.q * (int64_t)ctx->cfg.i_base_ma) >> FOC_IQ15_SHIFT);

        /* P_elec = 1.5 * (Vd*Id + Vq*Iq) -> 10^-6 W = uW，再除以 1000 得 mW，加约 8% 逆变损 */
        int64_t p_mw = ((3LL * ((int64_t)vd_mv * id_ma + (int64_t)vq_mv * iq_ma)) / 2000LL);
        if (p_mw < 0) {
            p_mw = 0;
        }
        ctx->est_pwr_mw  = (int32_t)((p_mw * 108LL) / 100LL);
        ctx->est_ibus_ma = (ctx->vbus_0p01v > 100u) ?
                           (int32_t)((int64_t)ctx->est_pwr_mw * 100LL / (int64_t)ctx->vbus_0p01v) : 0;
        ctx->ibus_lpf_ma = (ctx->ibus_lpf_ma * 7 + ctx->est_ibus_ma) >> 3;
    } else {
        ctx->est_pwr_mw  = 0;
        ctx->est_ibus_ma = 0;
        ctx->ibus_lpf_ma = 0;
    }

    /* 3) 软件过流滞回消抖 */
    {
        int32_t is_abs = iq_abs_i32((int32_t)ctx->is_mag_q15);
        if (is_abs > (int32_t)ctx->cfg.sw_oc_set_q15) {
            if (ctx->oc_deb_cnt >= ctx->cfg.sw_oc_deb_ms) {
                ctx->sw_oc_latched = 1u;
                ctx->faults.bits.sw_oc = 1u;
            } else {
                ctx->oc_deb_cnt++;
            }
        } else if (is_abs < (int32_t)ctx->cfg.sw_oc_rst_q15) {
            if (ctx->oc_deb_cnt > 0u) {
                ctx->oc_deb_cnt--;
            }
            if (ctx->oc_deb_cnt < (ctx->cfg.sw_oc_deb_ms >> 1)) {
                ctx->sw_oc_latched = 0u;
            }
        }
    }

    /* 4) 外环主状态机与速度环 */
    if (ctx->faults.word != 0u) {
        ctx->ctrl_sta = FOC_CTRL_FAULT;
        latch_fault_snapshot(ctx);
    }

    switch (ctx->ctrl_sta) {
        case FOC_CTRL_INIT:
        case FOC_CTRL_READY:
            if ((ctx->faults.word == 0u) && (ctx->cmd_on != 0u) && (ctx->cmd_spd_rpm != 0)) {
                ctx->ctrl_sta = FOC_CTRL_OPEN_LOOP;
                ctx->spd_ramp_erpm = (int16_t)(iq_sign_i32((int32_t)ctx->cmd_spd_rpm) *
                                               ctx->cfg.if_end_rpm * (int16_t)ctx->cfg.pole_pairs);
            }
            break;

        case FOC_CTRL_OPEN_LOOP:
            if (ctx->cmd_on == 0u) {
                ctx->ctrl_sta = FOC_CTRL_STOP;
            } else {
                int8_t dir = iq_sign_i32((int32_t)ctx->cmd_spd_rpm);
                /* 在开环段预装载速度环积分器 = 启动电流，保证切入闭环瞬态无冲击 */
                if (ctx->otc_ready == 0u) {
                    ctx->pi_spd.comp_ki = (iq24_t)(((int32_t)ctx->cfg.start_cur_q15 * dir) << FOC_IQ24_TO_15_SH);
                    ctx->pi_spd.output  = ctx->pi_spd.comp_ki;
                } else {
                    iq_pi24_step(&ctx->pi_spd,
                                 ((iq24_t)ctx->spd_ramp_erpm) << FOC_IQ24_TO_15_SH,
                                 ((iq24_t)ctx->obs.elec_rpm) << FOC_IQ24_TO_15_SH);
                    if (ctx->dloop_sta == FOC_DLOOP_FOC_RUN) {
                        ctx->ctrl_sta = FOC_CTRL_RUN;
                    }
                }
            }
            break;

        case FOC_CTRL_RUN:
            if (ctx->cmd_on == 0u) {
                ctx->ctrl_sta = FOC_CTRL_STOP;
            } else {
                int16_t target_rpm = iq_clamp_i16(ctx->cmd_spd_rpm,
                                                  (int16_t)(-ctx->cfg.spd_max_rpm),
                                                  ctx->cfg.spd_max_rpm);
                int16_t target_erpm = (int16_t)(target_rpm * (int16_t)ctx->cfg.pole_pairs);
                int16_t step_erpm   = (int16_t)(ctx->cfg.spd_ramp_rpm_ms * (int16_t)ctx->cfg.pole_pairs);

                /* 堵转检查 */
                if ((iq_abs_i32((int32_t)ctx->spd_fb_rpm) < (int32_t)ctx->cfg.stall_spd_min_rpm) &&
                    (iq_abs_i32((int32_t)ctx->is_mag_q15) > (int32_t)ctx->cfg.stall_cur_min_q15)) {
                    if (ctx->stall_deb_cnt >= ctx->cfg.stall_deb_ms) {
                        ctx->stall_latched     = 1u;
                        ctx->faults.bits.stall = 1u;
                        ctx->ctrl_sta          = FOC_CTRL_FAULT;
                        latch_fault_snapshot(ctx);
                        break;
                    }
                    ctx->stall_deb_cnt++;
                } else if (ctx->stall_deb_cnt > 0u) {
                    ctx->stall_deb_cnt--;
                }

                ctx->spd_ramp_erpm = iq_ramp_i16(target_erpm, ctx->spd_ramp_erpm, step_erpm);
                update_pump_power_and_ibus_limit(ctx, ctx->spd_ramp_erpm);

                {
                    iq24_t spd_out = iq_pi24_step(&ctx->pi_spd,
                                                  ((iq24_t)ctx->spd_ref_out_erpm) << FOC_IQ24_TO_15_SH,
                                                  ((iq24_t)ctx->obs.elec_rpm) << FOC_IQ24_TO_15_SH);
                    /* 外部动态限幅（带反算抗积分饱和） */
                    iq15_t clamped = iq_pi24_clamp_backcalc(&ctx->pi_spd, spd_out, ctx->ref_trq_max_q15);
                    ctx->pi_spd.output = ((iq24_t)clamped) << FOC_IQ24_TO_15_SH;
                }
            }
            break;

        case FOC_CTRL_STOP:
            if (ctx->dloop_sta == FOC_DLOOP_READY) {
                reset_runtime_states(ctx);
                ctx->ctrl_sta = FOC_CTRL_READY;
            }
            break;

        case FOC_CTRL_FAULT:
            latch_fault_snapshot(ctx);
            if ((ctx->cmd_on == 0u) && (ctx->cmd_clear_fault != 0u)) {
                ctx->faults.word     = 0u;
                ctx->snapshot.locked = 0u;
                reset_runtime_states(ctx);
                ctx->dloop_sta = FOC_DLOOP_READY;
                ctx->ctrl_sta  = FOC_CTRL_READY;
            }
            break;

        default:
            break;
    }
}
