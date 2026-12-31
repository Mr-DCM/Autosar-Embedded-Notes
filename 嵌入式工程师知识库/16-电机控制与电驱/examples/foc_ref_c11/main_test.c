#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "foc_ctrl.h"
#include "clarke_park.h"
#include "pmsm_sim.h"

#define TEST_ASSERT(cond, msg)                                                      \
    do {                                                                            \
        if (!(cond)) {                                                              \
            fprintf(stderr, "[FAIL] %s (line %d): %s\n", __func__, __LINE__, msg);  \
            return 1;                                                               \
        }                                                                           \
    } while (0)

static int test_iq_math_and_transforms(void)
{
    int32_t deg;
    for (deg = -180; deg < 180; deg += 5) {
        angle_q15_t th = (angle_q15_t)((deg * 32768) / 180);
        foc_sincos_t sc = iq_sincos_q15(th);
        double rad = ((double)deg) * 3.14159265358979323846 / 180.0;
        double s_err = fabs(((double)sc.sin_val / 32767.0) - sin(rad));
        double c_err = fabs(((double)sc.cos_val / 32767.0) - cos(rad));
        angle_q15_t rec = iq_atan2_q15(sc.sin_val, sc.cos_val);
        int32_t ang_err = iq_abs_i32((int32_t)iq_angle_diff(rec, th));

        TEST_ASSERT(s_err < 0.002, "sin_q15 error too large");
        TEST_ASSERT(c_err < 0.002, "cos_q15 error too large");
        TEST_ASSERT(ang_err <= 80, "atan2_q15 round-trip error > 0.44 deg");

        /* Clarke / Park / InvPark 闭环验证 */
        {
            foc_abc_t abc = {10000, -4000, -6000};
            foc_ab_t  ab1 = foc_clarke(abc);
            foc_dq_t  dq  = foc_park(ab1, th);
            foc_ab_t  ab2 = foc_inv_park(dq, th);
            TEST_ASSERT(iq_abs_i32((int32_t)ab1.alpha - (int32_t)ab2.alpha) <= 4, "inv_park alpha mismatch");
            TEST_ASSERT(iq_abs_i32((int32_t)ab1.beta  - (int32_t)ab2.beta)  <= 4, "inv_park beta mismatch");
        }
    }

    /* 圆限幅模长检查 */
    {
        uint8_t limited = 0u;
        foc_dq_t v_in = {28000, 28000};
        foc_dq_t v_out = iq_circle_limit(v_in, 32000, &limited);
        int64_t mag2 = (int64_t)v_out.d * v_out.d + (int64_t)v_out.q * v_out.q;
        TEST_ASSERT(limited == 1u, "circle limit should flag saturation");
        TEST_ASSERT(mag2 <= (32005LL * 32005LL), "circle limit magnitude exceeded");
    }

    printf("[PASS] test_iq_math_and_transforms\n");
    return 0;
}

static int test_svpwm_1r_shift_window(void)
{
    int32_t deg;
    const iq15_t min_win = 1415;
    const iq15_t mods[2] = {3000, 28000};
    uint8_t m;

    for (m = 0u; m < 2u; m++) {
        for (deg = 0; deg < 360; deg += 3) {
            angle_q15_t th = (angle_q15_t)(((deg - 180) * 32768) / 180);
            foc_sincos_t sc = iq_sincos_q15(th);
            foc_ab_t vab = {
                (iq15_t)(((int32_t)mods[m] * sc.cos_val) >> 15),
                (iq15_t)(((int32_t)mods[m] * sc.sin_val) >> 15)
            };
            svpwm_1r_out_t out;
            svpwm_1r_calc(vab, min_win, 328, &out);

            /* 平均占空比合法性与边沿间隔检查 */
            TEST_ASSERT((out.duty_avg[0] >= 0) && (out.duty_avg[0] <= 32767), "duty_avg[0] out of range");
            TEST_ASSERT((out.duty_avg[1] >= 0) && (out.duty_avg[1] <= 32767), "duty_avg[1] out of range");
            TEST_ASSERT((out.duty_avg[2] >= 0) && (out.duty_avg[2] <= 32767), "duty_avg[2] out of range");
            TEST_ASSERT((out.trig0 >= 0) && (out.trig0 <= 32767), "trig0 out of range");
            TEST_ASSERT((out.trig1 >= 0) && (out.trig1 <= 32767), "trig1 out of range");

            /* 若低调制比(mods=3000)，必须保证能同时采到两相真实电流（非 OLD） */
            if (m == 0u) {
                TEST_ASSERT((out.samp0 >= FOC_SAMP_POS_A) && (out.samp0 <= FOC_SAMP_POS_C),
                            "low modulation samp0 must have valid window after shift");
                TEST_ASSERT((out.samp1 >= FOC_SAMP_NEG_A) && (out.samp1 <= FOC_SAMP_NEG_C),
                            "low modulation samp1 must have valid window after shift");
            }
        }
    }

    printf("[PASS] test_svpwm_1r_shift_window\n");
    return 0;
}

static int test_openloop_to_foc_closedloop(void)
{
    foc_ctrl_cfg_t cfg;
    foc_ctrl_t     ctrl;
    pmsm_sim_t     sim;
    iq15_t         adc_i0 = 0;
    iq15_t         adc_i1 = 0;
    uint32_t       tick;
    const uint32_t total_ticks = 30000u; /* 3.0 秒仿真 @ 10 kHz */

    foc_ctrl_default_cfg(&cfg);
    foc_ctrl_init(&ctrl, &cfg);
    pmsm_sim_init(&sim, (double)cfg.i_base_ma / 1000.0);

    ctrl.cmd_on      = 1u;
    ctrl.cmd_spd_rpm = 3000;

    for (tick = 0u; tick < total_ticks; tick++) {
        foc_ctrl_step_hf(&ctrl, adc_i0, adc_i1, 1350u);
        pmsm_sim_step(&sim, 1.0 / 10000.0, ctrl.v_ab, 13.5, &ctrl.svpwm, ctrl.pwm_enabled, &adc_i0, &adc_i1);
        if ((tick % 10u) == 9u) {
            foc_ctrl_step_lf(&ctrl);
        }
    }

    {
        int16_t sim_rpm = pmsm_sim_mech_rpm(&sim);
        int32_t err_rpm = iq_abs_i32((int32_t)sim_rpm - 3000);
        printf("[INFO] Closed-loop 3000 rpm test: ctrl_sta=%u dloop_sta=%u fault=0x%x sim_rpm=%d fb_rpm=%d err=%d snap(ctrl=%u dloop=%u vbus=%u fb_spd=%d iq_fb=%d is=%d)\n",
               (unsigned)ctrl.ctrl_sta, (unsigned)ctrl.dloop_sta, (unsigned)ctrl.faults.word,
               sim_rpm, ctrl.spd_fb_rpm, err_rpm,
               (unsigned)ctrl.snapshot.ctrl_state, (unsigned)ctrl.snapshot.dloop_state,
               (unsigned)ctrl.snapshot.vbus_0p01v, ctrl.snapshot.fb_spd_rpm,
               ctrl.snapshot.fb_iq, ctrl.is_mag_q15);
        TEST_ASSERT(ctrl.faults.word == 0u, "unexpected fault during startup/run");
        TEST_ASSERT(ctrl.ctrl_sta == FOC_CTRL_RUN, "failed to reach FOC_CTRL_RUN");
        TEST_ASSERT(ctrl.dloop_sta == FOC_DLOOP_FOC_RUN, "failed to reach FOC_DLOOP_FOC_RUN");
        TEST_ASSERT(err_rpm <= 90, "steady-state speed error > 3%");
    }

    printf("[PASS] test_openloop_to_foc_closedloop\n");
    return 0;
}

static int test_pump_power_and_ibus_limit(void)
{
    foc_ctrl_cfg_t cfg;
    foc_ctrl_t     ctrl;
    pmsm_sim_t     sim;
    iq15_t         adc_i0 = 0;
    iq15_t         adc_i1 = 0;
    uint32_t       tick;
    int32_t        max_ibus_after_limit = 0;

    foc_ctrl_default_cfg(&cfg);
    cfg.pwr_limit_mw  = 110000; /* 设 110 W 限制触发高速重载降速限功 */
    cfg.ibus_limit_ma = 9500;   /* 设 9.5 A 母线限流 */
    foc_ctrl_init(&ctrl, &cfg);
    pmsm_sim_init(&sim, (double)cfg.i_base_ma / 1000.0);
    sim.pump_load_k = 6.5e-7;   /* 加大水阻负载 */

    ctrl.cmd_on      = 1u;
    ctrl.cmd_spd_rpm = 6000;

    for (tick = 0u; tick < 45000u; tick++) {
        /* 第 2.5 秒模拟电源电压由 13.5 V 跌落至 10.5 V */
        double vbus_v = (tick < 25000u) ? 13.5 : 10.5;
        uint16_t vbus_0p01v = (uint16_t)(vbus_v * 100.0);

        foc_ctrl_step_hf(&ctrl, adc_i0, adc_i1, vbus_0p01v);
        pmsm_sim_step(&sim, 1.0 / 10000.0, ctrl.v_ab, vbus_v, &ctrl.svpwm, ctrl.pwm_enabled, &adc_i0, &adc_i1);
        if ((tick % 10u) == 9u) {
            foc_ctrl_step_lf(&ctrl);
            if (tick > 35000u && ctrl.ibus_lpf_ma > max_ibus_after_limit) {
                max_ibus_after_limit = ctrl.ibus_lpf_ma;
            }
        }
    }

    printf("[INFO] Power/Ibus limit test @ 10.5V: sim_rpm=%d pwr_mw=%d ibus_ma=%d ref_trq_max=%d\n",
           pmsm_sim_mech_rpm(&sim), ctrl.est_pwr_mw, ctrl.ibus_lpf_ma, ctrl.ref_trq_max_q15);
    TEST_ASSERT(ctrl.faults.word == 0u, "unexpected fault during power limit");
    TEST_ASSERT(ctrl.ctrl_sta == FOC_CTRL_RUN, "must stay in FOC_CTRL_RUN");
    TEST_ASSERT(pmsm_sim_mech_rpm(&sim) < 5800, "power limiter did not derate speed under heavy load");
    TEST_ASSERT(max_ibus_after_limit <= (cfg.ibus_limit_ma + 1500), "ibus exceeded limit tolerance");

    printf("[PASS] test_pump_power_and_ibus_limit\n");
    return 0;
}

static int test_overcurrent_and_fault_snapshot(void)
{
    foc_ctrl_cfg_t cfg;
    foc_ctrl_t     ctrl;
    pmsm_sim_t     sim;
    iq15_t         adc_i0 = 0;
    iq15_t         adc_i1 = 0;
    uint32_t       tick;

    foc_ctrl_default_cfg(&cfg);
    cfg.sw_oc_deb_ms = 5u;
    foc_ctrl_init(&ctrl, &cfg);
    pmsm_sim_init(&sim, (double)cfg.i_base_ma / 1000.0);

    ctrl.cmd_on      = 1u;
    ctrl.cmd_spd_rpm = 2500;

    for (tick = 0u; tick < 15000u; tick++) {
        foc_ctrl_step_hf(&ctrl, adc_i0, adc_i1, 1350u);
        pmsm_sim_step(&sim, 1.0 / 10000.0, ctrl.v_ab, 13.5, &ctrl.svpwm, ctrl.pwm_enabled, &adc_i0, &adc_i1);
        if ((tick % 10u) == 9u) {
            foc_ctrl_step_lf(&ctrl);
        }
    }

    /* 注入同步旋转超标相电流（Iq = 0.98 PU = 49 A > sw_oc_set_q15=45 A）持续至触发软件过流，再多跑 10 ms 验证快照锁定不变 */
    {
        for (tick = 0u; tick < 1200u; tick++) {
            foc_ab_t  ab_inj = foc_inv_park((foc_dq_t){0, FOC_IQ15(0.98)}, ctrl.theta_use);
            int32_t   ia = (int32_t)ab_inj.alpha;
            int32_t   ib = (-(int32_t)ab_inj.alpha + (((int32_t)ab_inj.beta * FOC_IQ15_SQRT3) >> FOC_IQ15_SHIFT)) >> 1;
            int32_t   ic = (-(int32_t)ab_inj.alpha - (((int32_t)ab_inj.beta * FOC_IQ15_SQRT3) >> FOC_IQ15_SHIFT)) >> 1;
            iq15_t    inj0 = 0;
            iq15_t    inj1 = 0;

            switch (ctrl.svpwm.samp0) {
                case FOC_SAMP_POS_A: inj0 = (iq15_t)ia; break;
                case FOC_SAMP_POS_B: inj0 = (iq15_t)ib; break;
                case FOC_SAMP_POS_C: inj0 = (iq15_t)ic; break;
                default: inj0 = (iq15_t)ia; break;
            }
            switch (ctrl.svpwm.samp1) {
                case FOC_SAMP_NEG_A: inj1 = (iq15_t)(-ia); break;
                case FOC_SAMP_NEG_B: inj1 = (iq15_t)(-ib); break;
                case FOC_SAMP_NEG_C: inj1 = (iq15_t)(-ic); break;
                default: inj1 = (iq15_t)(-ic); break;
            }

            foc_ctrl_step_hf(&ctrl, inj0, inj1, 1350u);
            if ((tick % 10u) == 9u) {
                foc_ctrl_step_lf(&ctrl);
            }
        }
        printf("[INFO] Overcurrent test: faults=0x%x is_mag=%d oc_deb=%u snap(locked=%u ctrl=%u ref_iq=%d ref_vq=%d)\n",
               (unsigned)ctrl.faults.word, ctrl.is_mag_q15, (unsigned)ctrl.oc_deb_cnt,
               (unsigned)ctrl.snapshot.locked, (unsigned)ctrl.snapshot.ctrl_state,
               ctrl.snapshot.ref_iq, ctrl.snapshot.ref_vq);
        TEST_ASSERT(ctrl.faults.bits.sw_oc == 1u, "software overcurrent bit should be set");
        TEST_ASSERT(ctrl.ctrl_sta == FOC_CTRL_FAULT, "ctrl_sta must enter FAULT");
        TEST_ASSERT(ctrl.pwm_enabled == 0u, "PWM must be disabled immediately on fault");
        TEST_ASSERT(ctrl.snapshot.locked == 1u, "fault snapshot must be locked");
        TEST_ASSERT(ctrl.snapshot.fault_word == ctrl.faults.word, "snapshot fault_word mismatch");
        /* 校验快照中电流与电压参考对位无误（|ref_iq| 一般 > |ref_id|） */
        TEST_ASSERT(ctrl.snapshot.ref_id != ctrl.snapshot.ref_vd || ctrl.snapshot.ref_iq != ctrl.snapshot.ref_vq,
                    "snapshot field mapping sanity check");
    }

    /* 关机清错恢复验证 */
    ctrl.cmd_on          = 0u;
    ctrl.cmd_clear_fault = 1u;
    for (tick = 0u; tick < 20u; tick++) {
        foc_ctrl_step_lf(&ctrl);
    }
    TEST_ASSERT(ctrl.ctrl_sta == FOC_CTRL_READY, "ctrl_sta should recover to READY after fault clear");
    TEST_ASSERT(ctrl.snapshot.locked == 0u, "snapshot lock should clear after recovery");

    printf("[PASS] test_overcurrent_and_fault_snapshot\n");
    return 0;
}

int main(void)
{
    int failures = 0;
    failures += test_iq_math_and_transforms();
    failures += test_svpwm_1r_shift_window();
    failures += test_openloop_to_foc_closedloop();
    failures += test_pump_power_and_ibus_limit();
    failures += test_overcurrent_and_fault_snapshot();

    if (failures == 0) {
        printf("\nALL 5 FOC_REF_C11 TESTS PASSED.\n");
        return 0;
    }
    return 1;
}
