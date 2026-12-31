#include "pmsm_sim.h"
#include "iq_math.h"
#include <math.h>

#define SIM_PI 3.14159265358979323846
#define SIM_TWO_PI (2.0 * SIM_PI)
#define SIM_SQRT3 1.7320508075688772

void pmsm_sim_init(pmsm_sim_t *sim, double i_base_a)
{
    sim->pole_pairs   = 3.0;
    sim->rs_ohm       = 0.045;
    sim->ld_h         = 45e-6;
    sim->lq_h         = 45e-6;
    sim->psi_f_wb     = 0.0032;
    sim->inertia_kgm2 = 2.8e-5;
    sim->viscous_b    = 2.0e-5;
    sim->pump_load_k  = 3.2e-7; /* ~0.126 Nm @ 6000 rpm -> ~80 W 轴功 */
    sim->load_base_nm = 0.005;
    sim->i_base_a     = i_base_a;

    sim->id_a         = 0.0;
    sim->iq_a         = 0.0;
    sim->wm_rad_s     = 0.0;
    sim->theta_e_rad  = 0.15; /* 刻意设非零初始位置检验无感同步能力 */
}

static iq15_t pick_phase_current_q15(foc_samp_phase_t p, double ia, double ib, double ic, double i_base_a)
{
    double val = 0.0;
    switch (p) {
        case FOC_SAMP_POS_A: val =  ia; break;
        case FOC_SAMP_POS_B: val =  ib; break;
        case FOC_SAMP_POS_C: val =  ic; break;
        case FOC_SAMP_NEG_A: val = -ia; break;
        case FOC_SAMP_NEG_B: val = -ib; break;
        case FOC_SAMP_NEG_C: val = -ic; break;
        default:             val = 0.0; break;
    }
    return iq_clamp_i16((int32_t)llround((val / i_base_a) * 32767.0), FOC_IQ15_MIN, FOC_IQ15_MAX);
}

void pmsm_sim_step(pmsm_sim_t *sim,
                   double dt_s,
                   foc_ab_t v_ab_q15,
                   double vbus_v,
                   const svpwm_1r_out_t *svpwm,
                   uint8_t pwm_enabled,
                   iq15_t *out_adc_i0,
                   iq15_t *out_adc_i1)
{
    double v_peak = vbus_v / SIM_SQRT3;
    double va = ((double)v_ab_q15.alpha / 32767.0) * v_peak;
    double vb = ((double)v_ab_q15.beta  / 32767.0) * v_peak;
    double c = cos(sim->theta_e_rad);
    double s = sin(sim->theta_e_rad);
    double vd;
    double vq;
    double we = sim->pole_pairs * sim->wm_rad_s;
    double did;
    double diq;
    double te;
    double tl;
    double dwm;
    double i_alpha;
    double i_beta;
    double ia;
    double ib;
    double ic;

    if (pwm_enabled == 0u) {
        /* 封波后快速衰减残余相电流（自由滑行） */
        sim->id_a *= 0.85;
        sim->iq_a *= 0.85;
        vd = 0.0;
        vq = 0.0;
    } else {
        vd =  va * c + vb * s;
        vq = -va * s + vb * c;

        did = (vd - sim->rs_ohm * sim->id_a + we * sim->lq_h * sim->iq_a) / sim->ld_h;
        diq = (vq - sim->rs_ohm * sim->iq_a - we * (sim->ld_h * sim->id_a + sim->psi_f_wb)) / sim->lq_h;

        sim->id_a += did * dt_s;
        sim->iq_a += diq * dt_s;
    }

    /* 电磁转矩与水泵二次方负载动力学 */
    te = 1.5 * sim->pole_pairs *
         (sim->psi_f_wb * sim->iq_a + (sim->ld_h - sim->lq_h) * sim->id_a * sim->iq_a);
    tl = (sim->wm_rad_s >= 0.0 ? 1.0 : -1.0) *
         (sim->load_base_nm + sim->pump_load_k * sim->wm_rad_s * sim->wm_rad_s);
    dwm = (te - tl - sim->viscous_b * sim->wm_rad_s) / sim->inertia_kgm2;

    sim->wm_rad_s += dwm * dt_s;
    if ((pwm_enabled == 0u) && (fabs(sim->wm_rad_s) < 0.5)) {
        sim->wm_rad_s = 0.0;
    }

    sim->theta_e_rad = fmod(sim->theta_e_rad + sim->pole_pairs * sim->wm_rad_s * dt_s, SIM_TWO_PI);
    if (sim->theta_e_rad < 0.0) {
        sim->theta_e_rad += SIM_TWO_PI;
    }

    /* 反 Park / 反 Clarke 得到真实三相物理电流，模拟单电阻触发窗读取 */
    c = cos(sim->theta_e_rad);
    s = sin(sim->theta_e_rad);
    i_alpha = sim->id_a * c - sim->iq_a * s;
    i_beta  = sim->id_a * s + sim->iq_a * c;

    ia = i_alpha;
    ib = -0.5 * i_alpha + (SIM_SQRT3 * 0.5) * i_beta;
    ic = -0.5 * i_alpha - (SIM_SQRT3 * 0.5) * i_beta;

    *out_adc_i0 = pick_phase_current_q15(svpwm->samp0, ia, ib, ic, sim->i_base_a);
    *out_adc_i1 = pick_phase_current_q15(svpwm->samp1, ia, ib, ic, sim->i_base_a);
}

int16_t pmsm_sim_mech_rpm(const pmsm_sim_t *sim)
{
    return (int16_t)llround((sim->wm_rad_s * 60.0) / SIM_TWO_PI);
}
